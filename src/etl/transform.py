"""Funções de transformação puras (sem I/O) — fáceis de testar."""
import math
import re

import pandas as pd

EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+\.[\w.-]+$")
UFS_VALIDAS = {"AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA", "PB", "PR",
               "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO"}


def parse_moeda_brl(valor) -> float | None:
    """'R$ 1.234,56' -> 1234.56 ; vazio/None/lixo/inf/nan -> None (o pedido é rejeitado como 'valor ausente').

    Nunca lança exceção: um único registro sujo não pode abortar a carga inteira."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    texto = str(valor).replace("R$", "").replace(" ", "").strip()
    if not texto:
        return None
    try:
        numero = float(texto.replace(".", "").replace(",", "."))
    except ValueError:
        return None
    return numero if math.isfinite(numero) else None


def parse_data(valor: str) -> pd.Timestamp | None:
    """Aceita AAAA-MM-DD, DD/MM/AAAA e DD-MM-AAAA."""
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return pd.to_datetime(valor, format=fmt)
        except (ValueError, TypeError):
            continue
    return None


def normalizar_status(s: str) -> str:
    return str(s).strip().lower()


def transformar_clientes(registros: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Achata o JSON da API e valida. Retorna (válidos, rejeitados)."""
    df = pd.json_normalize(registros)
    df = df.rename(columns={"id": "cliente_id", "dados_pessoais.nome": "nome", "dados_pessoais.email": "email",
                            "endereco.uf": "uf", "criado_em": "data_cadastro"})
    df["nome"] = df["nome"].str.strip().str.title()
    df["uf"] = df["uf"].str.strip().str.upper()
    df["email"] = df["email"].str.strip().str.lower()
    df["data_cadastro"] = pd.to_datetime(df["data_cadastro"], utc=True).dt.date
    df["email_valido"] = df["email"].apply(lambda e: bool(EMAIL_RE.match(e)))
    invalidos = ~df["uf"].isin(UFS_VALIDAS)
    rejeitados = df[invalidos].assign(motivo="UF inválida")
    validos = df[~invalidos][["cliente_id", "nome", "email", "email_valido", "uf", "data_cadastro"]]
    return validos.reset_index(drop=True), rejeitados


def transformar_produtos(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in ("cod_produto", "descricao", "categoria"):
        df[c] = df[c].astype(str).str.strip()
    df["preco"] = df["preco"].astype(float)
    return df


def transformar_pedidos(df: pd.DataFrame, clientes_ids: set, produtos_ids: set) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Limpa e valida pedidos. Retorna (válidos, rejeitados com motivo)."""
    df = df.drop_duplicates(subset="pedido").copy()
    df["data_pedido"] = df["data_pedido"].apply(parse_data)
    df["valor_total"] = df["valor_total"].apply(parse_moeda_brl)
    df["status"] = df["status"].apply(normalizar_status)

    regras = [
        ("data inválida", lambda d: d["data_pedido"].isna()),
        ("valor ausente", lambda d: d["valor_total"].isna()),
        ("quantidade inválida", lambda d: ~(d["qtd"] > 0)),
        ("cliente inexistente", lambda d: ~d["cliente_id"].isin(clientes_ids)),
        ("produto inexistente", lambda d: ~d["cod_produto"].isin(produtos_ids)),
    ]
    rejeitados = []
    for motivo, regra in regras:
        mask = regra(df)
        rejeitados.append(df[mask].assign(motivo=motivo))
        df = df[~mask]
    df = df.rename(columns={"pedido": "pedido_id", "qtd": "quantidade"})
    df["data_pedido"] = pd.to_datetime(df["data_pedido"]).dt.date
    return df.reset_index(drop=True), pd.concat(rejeitados, ignore_index=True)
