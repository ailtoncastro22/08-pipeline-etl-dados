import pandas as pd
import pytest

from src.etl.transform import (normalizar_status, parse_data, parse_moeda_brl, transformar_clientes,
                               transformar_pedidos)


@pytest.mark.parametrize("entrada, esperado", [
    ("R$ 1.234,56", 1234.56),
    ("R$ 89,90", 89.90),
    ("12,00", 12.0),
    ("", None),
    (None, None),
    (float("nan"), None),
])
def test_parse_moeda_brl(entrada, esperado):
    assert parse_moeda_brl(entrada) == esperado


@pytest.mark.parametrize("entrada", ["2025-03-07", "07/03/2025", "07-03-2025"])
def test_parse_data_formatos(entrada):
    assert parse_data(entrada) == pd.Timestamp("2025-03-07")


def test_parse_data_invalida():
    assert parse_data("31/02/2025") is None
    assert parse_data("ontem") is None


def test_normalizar_status():
    assert normalizar_status(" PAGO ") == "pago"


def test_transformar_clientes_normaliza_e_valida():
    registros = [
        {"id": 1, "dados_pessoais": {"nome": "MARIA SILVA", "email": "Maria@Email.com"},
         "endereco": {"uf": "sp"}, "criado_em": "2024-05-01T10:00:00Z"},
        {"id": 2, "dados_pessoais": {"nome": "joão", "email": "semarroba.com"},
         "endereco": {"uf": "RJ"}, "criado_em": "2024-05-02T10:00:00Z"},
        {"id": 3, "dados_pessoais": {"nome": "X", "email": "x@x.com"},
         "endereco": {"uf": "ZZ"}, "criado_em": "2024-05-03T10:00:00Z"},
    ]
    validos, rejeitados = transformar_clientes(registros)
    assert list(validos.cliente_id) == [1, 2]
    assert validos.loc[0, "nome"] == "Maria Silva"
    assert validos.loc[0, "uf"] == "SP"
    assert validos.loc[0, "email"] == "maria@email.com"
    assert list(validos.email_valido) == [True, False]
    assert rejeitados.iloc[0].motivo == "UF inválida"


def test_transformar_pedidos_remove_duplicatas_e_rejeita_invalidos():
    df = pd.DataFrame({
        "pedido":      [1, 1, 2, 3, 4, 5],
        "data_pedido": ["2025-01-10", "2025-01-10", "10/01/2025", "data?", "2025-01-10", "2025-01-10"],
        "cliente_id":  [10, 10, 10, 10, 99, 10],
        "cod_produto": ["P1", "P1", "P1", "P1", "P1", "P1"],
        "qtd":         [1, 1, 2, 1, 1, 0],
        "valor_total": ["R$ 10,00", "R$ 10,00", "R$ 20,00", "R$ 5,00", "R$ 5,00", "R$ 5,00"],
        "status":      ["PAGO", "PAGO", "Pago ", "pago", "pago", "pago"],
    })
    validos, rejeitados = transformar_pedidos(df, clientes_ids={10}, produtos_ids={"P1"})
    assert list(validos.pedido_id) == [1, 2]
    assert validos.valor_total.sum() == pytest.approx(30.0)
    assert set(validos.status) == {"pago"}
    assert dict(zip(rejeitados.pedido, rejeitados.motivo)) == {
        3: "data inválida", 4: "cliente inexistente", 5: "quantidade inválida"}
