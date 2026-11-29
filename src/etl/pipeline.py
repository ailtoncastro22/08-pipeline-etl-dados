"""Pipeline ETL: fontes brutas (CSV/JSON) -> limpeza/validação -> data warehouse SQLite (modelo estrela).

Uso:  python -m src.etl.pipeline
"""
import json
import logging
import sqlite3
import time
from pathlib import Path

import pandas as pd

from src.etl.transform import transformar_clientes, transformar_pedidos, transformar_produtos

BASE = Path(__file__).resolve().parents[2]
RAW = BASE / "data" / "raw"
DB = BASE / "data" / "warehouse.db"
REJ = BASE / "outputs" / "rejeitados"
log = logging.getLogger("etl")

DDL = """
DROP VIEW  IF EXISTS vw_vendas_mensais;
DROP TABLE IF EXISTS fato_vendas;
DROP TABLE IF EXISTS dim_cliente;
DROP TABLE IF EXISTS dim_produto;
DROP TABLE IF EXISTS dim_data;
CREATE TABLE dim_cliente (cliente_id INTEGER PRIMARY KEY, nome TEXT, email TEXT, email_valido INTEGER, uf TEXT, data_cadastro DATE);
CREATE TABLE dim_produto (cod_produto TEXT PRIMARY KEY, descricao TEXT, categoria TEXT, preco REAL);
CREATE TABLE dim_data (data DATE PRIMARY KEY, ano INTEGER, mes INTEGER, trimestre INTEGER, dia_semana TEXT);
CREATE TABLE fato_vendas (
    pedido_id INTEGER PRIMARY KEY,
    data_pedido DATE REFERENCES dim_data(data),
    cliente_id INTEGER REFERENCES dim_cliente(cliente_id),
    cod_produto TEXT REFERENCES dim_produto(cod_produto),
    quantidade INTEGER, valor_total REAL, status TEXT
);
CREATE VIEW vw_vendas_mensais AS
SELECT d.ano, d.mes, p.categoria, COUNT(*) AS pedidos, ROUND(SUM(f.valor_total), 2) AS receita
FROM fato_vendas f JOIN dim_data d ON d.data = f.data_pedido JOIN dim_produto p USING (cod_produto)
WHERE f.status = 'pago'
GROUP BY d.ano, d.mes, p.categoria;
"""


def extrair() -> dict:
    log.info("EXTRAÇÃO")
    fontes = {
        "pedidos": pd.read_csv(RAW / "pedidos.csv", dtype={"valor_total": str}),
        "clientes": json.loads((RAW / "clientes.json").read_text(encoding="utf-8"))["data"],
        "produtos": pd.read_csv(RAW / "produtos.csv", sep=";"),
    }
    for nome, f in fontes.items():
        log.info("  %-9s %5d registros", nome, len(f))
    return fontes


def transformar(fontes: dict) -> dict:
    log.info("TRANSFORMAÇÃO")
    clientes, rej_cli = transformar_clientes(fontes["clientes"])
    produtos = transformar_produtos(fontes["produtos"])
    pedidos, rej_ped = transformar_pedidos(fontes["pedidos"], set(clientes.cliente_id), set(produtos.cod_produto))
    datas = pd.DataFrame({"data": pd.to_datetime(sorted(pedidos.data_pedido.unique()))})
    dias = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
    dim_data = datas.assign(ano=datas.data.dt.year, mes=datas.data.dt.month, trimestre=datas.data.dt.quarter,
                            dia_semana=datas.data.dt.day_of_week.map(dict(enumerate(dias))), data=datas.data.dt.date)
    duplicatas = len(fontes["pedidos"]) - fontes["pedidos"].pedido.nunique()
    log.info("  %d duplicatas removidas", duplicatas)
    for motivo, n in rej_ped.motivo.value_counts().items():
        log.info("  pedidos rejeitados: %-20s %d", motivo, n)
    log.info("  clientes com e-mail inválido (mantidos e sinalizados): %d", (~clientes.email_valido).sum())
    return {"dim_cliente": clientes, "dim_produto": produtos, "dim_data": dim_data, "fato_vendas": pedidos,
            "_rejeitados": {"pedidos": rej_ped, "clientes": rej_cli}}


def carregar(tabelas: dict) -> None:
    log.info("CARGA -> %s", DB.name)
    REJ.mkdir(parents=True, exist_ok=True)
    for nome, df in tabelas.pop("_rejeitados").items():
        df.to_csv(REJ / f"{nome}_rejeitados.csv", index=False, encoding="utf-8-sig")
    with sqlite3.connect(DB) as con:
        con.executescript(DDL)  # idempotente: recria o modelo a cada execução
        for nome, df in tabelas.items():
            df.to_sql(nome, con, if_exists="append", index=False)
            log.info("  %-12s %5d linhas", nome, len(df))
        # Checagem de qualidade pós-carga: integridade referencial
        orfaos = con.execute("""SELECT COUNT(*) FROM fato_vendas f LEFT JOIN dim_cliente c USING (cliente_id)
                                WHERE c.cliente_id IS NULL""").fetchone()[0]
        if orfaos:  # if/raise em vez de assert: assert é removido quando o Python roda com -O
            raise ValueError(f"Integridade referencial violada: {orfaos} vendas sem cliente")
        log.info("  ✔ integridade referencial OK")


def grafico_view() -> None:
    """Consome a view do warehouse, como faria um dashboard."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    with sqlite3.connect(DB) as con:
        df = pd.read_sql("SELECT * FROM vw_vendas_mensais", con)
    from src import estilo
    estilo.aplicar()
    tab = df.pivot_table(index="mes", columns="categoria", values="receita", aggfunc="sum").fillna(0)
    tab = tab[tab.sum().sort_values(ascending=False).index]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    ax.stackplot(tab.index, tab.T.values, labels=tab.columns, colors=estilo.PALETA[:len(tab.columns)], alpha=0.92,
                 edgecolor="white", linewidth=0.6)
    ax.set_xticks(tab.index, [estilo.MESES[m - 1] for m in tab.index])
    ax.set_xlim(tab.index.min(), tab.index.max())
    ax.yaxis.set_major_formatter(estilo.fmt_reais("mil"))
    ax.set_title("Receita mensal por categoria em 2025, lida da view vw_vendas_mensais")
    ax.legend(ncol=4, fontsize=8.5, loc="upper left", bbox_to_anchor=(0, -0.08))
    plt.savefig(BASE / "outputs" / "receita_por_categoria.png", dpi=150)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-5s | %(message)s", datefmt="%H:%M:%S",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(BASE / "outputs" / "pipeline.log", mode="w", encoding="utf-8")])
    t0 = time.perf_counter()
    carregar(transformar(extrair()))
    grafico_view()
    log.info("Pipeline concluído em %.2fs", time.perf_counter() - t0)


if __name__ == "__main__":
    (BASE / "outputs").mkdir(exist_ok=True)
    main()
