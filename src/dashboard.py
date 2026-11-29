"""Gera o painel do pipeline (outputs/dashboard.html), com quatro partes:
  1. Funil de qualidade: o que foi lido, removido, rejeitado e carregado (lido do log da execução)
  2. Antes × depois: linhas brutas lado a lado com o registro limpo no data warehouse
  3. Indicadores do negócio a partir do modelo estrela
  4. Console SQL sobre o warehouse.db, rodando no navegador (sql.js)

Uso:  python src/dashboard.py   (depois de rodar o pipeline)
"""
import base64
import re
import sqlite3
from pathlib import Path

import pandas as pd

from painel import gerar

RAIZ = Path(__file__).resolve().parents[1]
DB = RAIZ / "data" / "warehouse.db"

CONSULTAS = [
    ("Receita por categoria e trimestre",
     "SELECT d.ano, d.trimestre, p.categoria,\n       ROUND(SUM(f.valor_total), 2) AS receita\nFROM fato_vendas f\n"
     "JOIN dim_data d    ON d.data = f.data_pedido\nJOIN dim_produto p ON p.cod_produto = f.cod_produto\n"
     "WHERE f.status = 'pago'\nGROUP BY 1, 2, 3\nORDER BY 1, 2, receita DESC;"),
    ("Top 10 clientes (pedidos pagos)",
     "SELECT c.nome, c.uf, COUNT(*) AS pedidos, ROUND(SUM(f.valor_total), 2) AS total\nFROM fato_vendas f\n"
     "JOIN dim_cliente c USING (cliente_id)\nWHERE f.status = 'pago'\nGROUP BY c.cliente_id\nORDER BY total DESC\nLIMIT 10;"),
    ("Vendas por dia da semana",
     "SELECT d.dia_semana, COUNT(*) AS pedidos, ROUND(AVG(f.valor_total), 2) AS ticket_medio\nFROM fato_vendas f\n"
     "JOIN dim_data d ON d.data = f.data_pedido\nGROUP BY d.dia_semana\nORDER BY pedidos DESC;"),
    ("Taxa de cancelamento por produto",
     "SELECT p.descricao,\n       COUNT(*) AS pedidos,\n       ROUND(100.0 * SUM(f.status = 'cancelado') / COUNT(*), 1) AS pct_cancelado\n"
     "FROM fato_vendas f\nJOIN dim_produto p USING (cod_produto)\nGROUP BY p.descricao\nORDER BY pct_cancelado DESC;"),
    ("View pronta: vendas mensais", "SELECT * FROM vw_vendas_mensais ORDER BY ano, mes, receita DESC;"),
]


def ler_log():
    texto = (RAIZ / "outputs" / "pipeline.log").read_text(encoding="utf-8")
    num = lambda pad: int(re.findall(pad, texto)[-1])
    return {"lidos": num(r"pedidos\s+(\d+) registros"), "duplicatas": num(r"(\d+) duplicatas removidas"),
            "cliente_inexistente": num(r"cliente inexistente\s+(\d+)"), "valor_ausente": num(r"valor ausente\s+(\d+)"),
            "emails_invalidos": num(r"inválido.*?: (\d+)"), "carregados": num(r"fato_vendas\s+(\d+) linhas"),
            "tempo": re.findall(r"concluído em ([\d.]+)s", texto)[-1]}


def main():
    log = ler_log()
    con = sqlite3.connect(DB)
    fato = pd.read_sql("SELECT f.*, p.categoria, p.descricao, c.uf FROM fato_vendas f JOIN dim_produto p USING (cod_produto) "
                       "JOIN dim_cliente c USING (cliente_id)", con)
    esquema = {t: [r[1] for r in con.execute(f"PRAGMA table_info({t})")] for t in ["fato_vendas", "dim_cliente", "dim_produto", "dim_data"]}
    con.close()

    bruto = pd.read_csv(RAIZ / "data" / "raw" / "pedidos.csv", dtype=str)
    rejeitados = pd.read_csv(RAIZ / "outputs" / "rejeitados" / "pedidos_rejeitados.csv", dtype=str).fillna("")
    exemplos = (bruto[bruto.pedido.astype(int).isin(fato.pedido_id)]
                .loc[lambda d: ~d.data_pedido.str.match(r"\d{4}-") | (d.status != d.status.str.lower())]
                .drop_duplicates("pedido").sample(8, random_state=4))
    limpos = fato.set_index("pedido_id").loc[exemplos.pedido.astype(int)].reset_index()

    dados = {
        "log": log, "db": base64.b64encode(DB.read_bytes()).decode(), "esquema": esquema,
        "consultas": [{"nome": n, "sql": s} for n, s in CONSULTAS],
        "fato": fato[["data_pedido", "categoria", "uf", "status", "valor_total"]].values.tolist(),
        "rejeitados": rejeitados[["pedido", "data_pedido", "cliente_id", "cod_produto", "valor_total", "motivo"]].values.tolist(),
        "antes": exemplos[["pedido", "data_pedido", "valor_total", "status"]].values.tolist(),
        "depois": limpos[["pedido_id", "data_pedido", "valor_total", "status"]].values.tolist(),
    }

    css = """
.estrela{display:grid;grid-template-columns:1fr auto 1fr;grid-template-rows:auto auto;gap:10px 18px;align-items:center;font-size:.8rem}
.tab{border:1px solid var(--line);border-radius:8px;overflow:hidden;background:var(--bg)}
.tab b{display:block;padding:5px 9px;background:var(--hover);border-bottom:1px solid var(--line)}
.tab.fato b{background:var(--accent);color:#fff}
.tab span{display:block;padding:1px 9px;color:var(--text2);font-family:ui-monospace,Consolas,monospace}
.tab span:last-child{padding-bottom:6px}
.antes-depois td{font-family:ui-monospace,Consolas,monospace;font-size:.8rem}
.antes-depois .sujo{color:var(--crit)}
textarea.codigo{width:100%;min-height:150px;font-size:.85rem;padding:10px}
.barra{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0}
"""
    corpo = """
<section class="kpis" id="kpis"></section>
<div class="grade">
  <div class="cartao"><h2>Funil de qualidade dos pedidos</h2><p class="nota">Do arquivo bruto ao data warehouse</p>
    <div class="area-grafico"><canvas id="g-funil"></canvas></div></div>
  <div class="cartao"><h2>Modelo estrela carregado</h2><p class="nota">Fato no centro, dimensões em volta</p><div id="estrela"></div></div>
  <div class="cartao largo"><h2>Antes × depois</h2><p class="nota">Mesmo pedido no CSV bruto e no warehouse: datas em 3 formatos, moeda como texto e status sem padrão viram tipos limpos.</p>
    <div class="tabela-wrap antes-depois" id="antes-depois"></div></div>
  <div class="cartao largo"><h2>Pedidos rejeitados</h2><p class="nota">Nada some em silêncio: cada linha rejeitada vai para um CSV com o motivo.</p>
    <div class="filtros" style="position:static;margin:0 0 8px"><label>Motivo<select id="f-motivo"></select></label></div>
    <div class="tabela-wrap" id="t-rej"></div></div>
</div>
<h2 style="margin:26px 0 8px">O que o warehouse responde</h2>
<div class="filtros"><label>Status<select id="f-status"></select></label><label>UF<select id="f-uf"></select></label></div>
<div class="grade">
  <div class="cartao largo"><h2>Receita mensal por categoria</h2><div class="area-grafico"><canvas id="g-mensal"></canvas></div></div>
  <div class="cartao largo"><h2>Console SQL do warehouse</h2><p class="nota">O banco roda no seu navegador. Escolha uma consulta ou escreva a sua (Ctrl+Enter executa).</p>
    <div class="barra"><select id="consulta"></select><button class="botao primario" id="rodar">▶ Executar</button><span class="dica" id="status">Carregando SQLite…</span></div>
    <textarea class="codigo" id="sql" spellcheck="false"></textarea>
    <p class="dica" id="erro" style="color:var(--crit)"></p>
    <div class="tabela-wrap" id="resultado"></div></div>
</div>"""

    script = r"""
const L = D.log;
const validos = L.lidos - L.duplicatas;
kpis("#kpis", [
  { rotulo: "Pedidos lidos", valor: nf(L.lidos), nota: "CSV bruto" },
  { rotulo: "Duplicatas removidas", valor: nf(L.duplicatas) },
  { rotulo: "Rejeitados", valor: nf(L.cliente_inexistente + L.valor_ausente), nota: pct(100 * (L.cliente_inexistente + L.valor_ausente) / validos) + " dos únicos" },
  { rotulo: "Carregados no warehouse", valor: nf(L.carregados), nota: `pipeline em ${nf(+L.tempo, 2)} s` },
  { rotulo: "E-mails inválidos", valor: nf(L.emails_invalidos), nota: "mantidos e sinalizados" },
]);
const etapas = [["Lidos", L.lidos], ["Após remover duplicatas", validos], ["Com cliente válido", validos - L.cliente_inexistente], ["Com valor válido (carregados)", L.carregados]];
grafico("g-funil", { type: "bar", data: { labels: etapas.map((e) => e[0]), datasets: [{ data: etapas.map((e) => e[1]), backgroundColor: SERIES()[0] }] },
  options: { indexAxis: "y", plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `${nf(c.raw)} pedidos (${pct(100 * c.raw / L.lidos)})` } } },
    scales: { x: { beginAtZero: true }, y: { grid: { display: false } } } } });

const tab = (n, cls = "") => `<div class="tab ${cls}"><b>${n}</b>${D.esquema[n].map((c) => `<span>${esc(c)}</span>`).join("")}</div>`;
$("#estrela").innerHTML = `<div class="estrela"><div>${tab("dim_cliente")}</div><div style="grid-row:1/3;grid-column:2">${tab("fato_vendas", "fato")}</div>
  <div>${tab("dim_produto")}</div><div>${tab("dim_data")}</div><div class="dica">Integridade referencial verificada a cada carga.</div></div>`;

const ad = D.antes.map((a, i) => ({ pedido: a[0], data_bruta: a[1], data_limpa: D.depois[i][1], valor_bruto: a[2], valor_limpo: D.depois[i][2], status_bruto: a[3], status_limpo: D.depois[i][3] }));
tabela("#antes-depois", [{ chave: "pedido", rotulo: "Pedido" },
  { chave: "data_bruta", rotulo: "Data (bruto)", html: (l) => `<span class="sujo">${esc(l.data_bruta)}</span>` }, { chave: "data_limpa", rotulo: "→ data" },
  { chave: "valor_bruto", rotulo: "Valor (bruto)", html: (l) => `<span class="sujo">${esc(l.valor_bruto)}</span>` }, { chave: "valor_limpo", rotulo: "→ REAL", num: true, fmt: (v) => v.toFixed(2) },
  { chave: "status_bruto", rotulo: "Status (bruto)", html: (l) => `<span class="sujo">${esc(l.status_bruto)}</span>` }, { chave: "status_limpo", rotulo: "→ status" }], ad);

const motivos = [...new Set(D.rejeitados.map((r) => r[5]))];
opcoes("#f-motivo", motivos);
function rej() { const m = $("#f-motivo").value;
  tabela("#t-rej", ["pedido", "data_pedido", "cliente_id", "cod_produto", "valor_total"].map((c) => ({ chave: c, rotulo: c })).concat([{ chave: "motivo", rotulo: "motivo", html: (l) => selo(l.motivo, "--crit") }]),
    D.rejeitados.filter((r) => !m || r[5] === m).map((r) => ({ pedido: r[0], data_pedido: r[1], cliente_id: r[2], cod_produto: r[3], valor_total: r[4] || "(vazio)", motivo: r[5] }))); }
$("#f-motivo").addEventListener("change", rej); rej();

const [DT, CAT, UF, ST, VAL] = [0, 1, 2, 3, 4];
opcoes("#f-status", [...new Set(D.fato.map((f) => f[ST]))].sort()); $("#f-status").value = "pago";
opcoes("#f-uf", [...new Set(D.fato.map((f) => f[UF]))].sort());
function negocio() {
  const st = $("#f-status").value, uf = $("#f-uf").value, s = SERIES();
  const fs = D.fato.filter((f) => (!st || f[ST] === st) && (!uf || f[UF] === uf));
  const meses = [...new Set(D.fato.map((f) => f[DT].slice(0, 7)))].sort(), cats = [...new Set(D.fato.map((f) => f[CAT]))].sort();
  grafico("g-mensal", { type: "bar", data: { labels: meses.map((m) => m.slice(5) + "/" + m.slice(2, 4)), datasets: cats.map((c, i) => ({ label: c, backgroundColor: s[i],
      data: meses.map((m) => soma(fs.filter((f) => f[CAT] === c && f[DT].startsWith(m)), (f) => f[VAL])), borderColor: cor("--surface"), borderWidth: { top: 2 } })) },
    options: { scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, ...eixoBRL } },
      plugins: { tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${brl(c.raw)}` } } } } });
}
$$("#f-status, #f-uf").forEach((e) => e.addEventListener("change", negocio)); negocio();

let db;
$("#consulta").innerHTML = D.consultas.map((c, i) => `<option value="${i}">${esc(c.nome)}</option>`).join("");
$("#consulta").addEventListener("change", () => { $("#sql").value = D.consultas[$("#consulta").value].sql; rodar(); });
$("#rodar").addEventListener("click", rodar);
$("#sql").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); rodar(); } });
function rodar() {
  if (!db) return; $("#erro").textContent = "";
  try { const r = db.exec($("#sql").value).at(-1);
    if (!r) { $("#resultado").innerHTML = ""; $("#status").textContent = "Sem linhas retornadas"; return; }
    $("#resultado")._estado = null;
    tabela("#resultado", r.columns.map((c) => ({ chave: c, rotulo: c, num: typeof r.values[0]?.[r.columns.indexOf(c)] === "number", fmt: (v) => (typeof v === "number" ? nf(v, Number.isInteger(v) ? 0 : 2) : v ?? "NULL") })),
      r.values.map((v) => Object.fromEntries(r.columns.map((c, i) => [c, v[i]]))));
    $("#status").textContent = `${nf(r.values.length)} linha${r.values.length === 1 ? "" : "s"}`;
  } catch (e) { $("#erro").textContent = e.message; }
}
initSqlJs({ locateFile: (f) => `https://cdnjs.cloudflare.com/ajax/libs/sql.js/1.10.3/${f}` }).then((SQL) => {
  db = new SQL.Database(Uint8Array.from(atob(D.db), (c) => c.charCodeAt(0)));
  $("#status").textContent = "Pronto"; $("#consulta").dispatchEvent(new Event("change"));
}).catch((e) => ($("#status").textContent = "Não foi possível carregar o SQLite: " + e.message));
"""
    destino = gerar(RAIZ / "outputs" / "dashboard.html", "Pipeline ETL: painel de qualidade e warehouse",
                    "Da origem suja (CSV e JSON) ao modelo estrela: veja o que o pipeline limpou, o que rejeitou e por quê, "
                    "e consulte o data warehouse com SQL direto no navegador.",
                    dados, corpo, script, libs=("chart", "sql"), repo="08-pipeline-etl-dados", css_extra=css)
    print(f"Painel salvo em {destino} ({destino.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
