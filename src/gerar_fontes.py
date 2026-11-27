"""Gera fontes "sujas" como as do mundo real:
- data/raw/pedidos.csv     exportação de ERP (datas em formatos mistos, valores 'R$ 1.234,56', duplicatas)
- data/raw/clientes.json   resposta de uma API (campos aninhados, UF em minúsculas, e-mails inválidos)
- data/raw/produtos.csv    cadastro de produtos (separador ';', espaços extras)"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

RNG = np.random.default_rng(8)
RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
UFS = ["SP", "RJ", "MG", "PR", "RS", "BA", "SC", "PE"]


def brl(v: float) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)

    produtos = pd.DataFrame({
        "cod_produto": [f"P{i:03d}" for i in range(1, 16)],
        "descricao": [f"  {n}  " for n in ["Cadeira gamer", "Mesa escritório", "Monitor 24", "Teclado", "Mouse",
                                           "Headset", "Webcam", "Luminária", "Suporte notebook", "Hub USB",
                                           "Cabo HDMI", "Mousepad", "Microfone", "SSD 512GB", "Roteador"]],
        "categoria": ["Móveis", "Móveis", "Periféricos", "Periféricos", "Periféricos", "Áudio", "Vídeo", "Móveis",
                      "Acessórios", "Acessórios", "Acessórios", "Acessórios", "Áudio", "Hardware", "Rede"],
        "preco": [1299, 899, 849, 299, 119, 349, 279, 159, 129, 189, 49, 59, 459, 389, 329],
    })
    produtos.to_csv(RAW / "produtos.csv", sep=";", index=False)

    clientes = []
    for i in range(1, 401):
        email = f"cliente{i}@email.com" if RNG.random() > 0.05 else f"cliente{i}email.com"  # 5% inválidos
        uf = RNG.choice(UFS)
        clientes.append({
            "id": i,
            "dados_pessoais": {"nome": f"cliente {i}".upper() if RNG.random() < 0.3 else f"Cliente {i}", "email": email},
            "endereco": {"cidade": "—", "uf": uf.lower() if RNG.random() < 0.4 else uf},
            "criado_em": f"2024-{RNG.integers(1, 13):02d}-{RNG.integers(1, 29):02d}T10:00:00Z",
        })
    (RAW / "clientes.json").write_text(json.dumps({"data": clientes, "total": len(clientes)}, ensure_ascii=False, indent=1),
                                       encoding="utf-8")

    linhas = []
    for pid in range(1, 3001):
        dt = pd.Timestamp("2025-01-01") + pd.Timedelta(days=int(RNG.integers(0, 365)))
        fmt = RNG.choice(["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"])
        prod = produtos.iloc[RNG.integers(0, len(produtos))]
        qtd = int(RNG.integers(1, 4))
        valor = qtd * prod.preco * RNG.uniform(0.9, 1.0)
        linhas.append({
            "pedido": pid, "data_pedido": dt.strftime(fmt), "cliente_id": int(RNG.integers(1, 421)),  # alguns clientes não existem
            "cod_produto": prod.cod_produto, "qtd": qtd, "valor_total": brl(valor),
            "status": RNG.choice(["PAGO", "pago", "Pago ", "CANCELADO", "pendente"], p=[0.5, 0.2, 0.1, 0.12, 0.08]),
        })
    pedidos = pd.DataFrame(linhas)
    pedidos = pd.concat([pedidos, pedidos.sample(60, random_state=1)])  # duplicatas da exportação
    pedidos.loc[pedidos.sample(15, random_state=2).index, "valor_total"] = ""  # valores faltando
    pedidos.to_csv(RAW / "pedidos.csv", index=False)
    print(f"Fontes geradas em {RAW}: {len(pedidos)} linhas de pedidos, {len(clientes)} clientes, {len(produtos)} produtos")


if __name__ == "__main__":
    main()
