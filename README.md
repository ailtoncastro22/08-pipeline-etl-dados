# 🔁 Pipeline ETL: de dados sujos a um Data Warehouse

🇧🇷 Português · [🇺🇸 English](README.en.md)

Pipeline que **extrai** dados de 3 fontes em formatos diferentes, **limpa e valida** cada registro e **carrega** em um data warehouse SQLite com **modelo estrela**, pronto para BI. Tem logs, rastreio de rejeitados, checagem de integridade e **testes automatizados**.

![Receita por categoria](outputs/receita_por_categoria.png)

## 🖥️ Demo interativa
**[Abrir a demo →](https://ailtoncastro22.github.io/demos/etl.html)**: funil de qualidade, antes × depois das linhas limpas, rejeitados com motivo e console SQL sobre o data warehouse.

Para gerar localmente: `python src/dashboard.py` cria [`outputs/dashboard.html`](outputs/dashboard.html), um HTML autocontido que abre direto no navegador.

## 🏗️ Arquitetura
```mermaid
flowchart LR
    subgraph Extração
        A[pedidos.csv<br/>ERP]
        B[clientes.json<br/>API]
        C[produtos.csv<br/>cadastro]
    end
    subgraph Transformação
        D[Limpeza<br/>datas, moeda, texto]
        E{Validação}
    end
    subgraph Carga
        F[(warehouse.db<br/>modelo estrela)]
        G[rejeitados/*.csv]
    end
    A & B & C --> D --> E
    E -- válidos --> F
    E -- inválidos + motivo --> G
    F --> H[vw_vendas_mensais<br/>→ BI / dashboards]
```

## 🧹 Problemas tratados
| Fonte | Problema real | Tratamento |
|---|---|---|
| pedidos.csv | Datas em 3 formatos (`2025-03-07`, `07/03/2025`, `07-03-2025`) | Parser multi-formato |
| pedidos.csv | Valores como texto `"R$ 1.234,56"` | Conversão para número |
| pedidos.csv | 60 linhas duplicadas da exportação | Deduplicação por `pedido` |
| pedidos.csv | Status inconsistente (`PAGO`, `pago`, `Pago `) | Normalização |
| pedidos.csv | Pedidos de clientes que não existem (147) e sem valor (15) | Rejeitados com motivo |
| clientes.json | JSON aninhado (`dados_pessoais.nome`) | `json_normalize` |
| clientes.json | UF minúscula, nomes em CAIXA ALTA | Padronização |
| clientes.json | E-mails inválidos (14) | Mantidos, mas sinalizados em `email_valido` |
| produtos.csv | Separador `;` e espaços extras | Leitura configurada + `strip` |

## ⭐ Modelo estrela
```mermaid
erDiagram
    fato_vendas }o--|| dim_cliente : cliente_id
    fato_vendas }o--|| dim_produto : cod_produto
    fato_vendas }o--|| dim_data : data_pedido
    fato_vendas {
        int pedido_id PK
        date data_pedido FK
        int cliente_id FK
        text cod_produto FK
        int quantidade
        real valor_total
        text status
    }
```

## 📈 Resultado de uma execução ([`outputs/pipeline.log`](outputs/pipeline.log))
```
EXTRAÇÃO       pedidos 3060 | clientes 400 | produtos 15
TRANSFORMAÇÃO  60 duplicatas removidas | 147 sem cliente | 15 sem valor | 14 e-mails sinalizados
CARGA          dim_cliente 400 | dim_produto 15 | dim_data 365 | fato_vendas 2838
✔ integridade referencial OK — concluído em < 1s
```

## ✅ Testes
```bash
pytest -q
# 13 passed
```
As funções de transformação são **puras** (sem leitura/escrita de arquivos), o que permite testá-las isoladamente: conversão de moeda, datas, normalização de clientes, deduplicação e regras de rejeição.

## ▶️ Como rodar
```bash
pip install -r requirements.txt
python src/gerar_fontes.py     # cria as fontes "sujas" em data/raw
python -m src.etl.pipeline     # roda o ETL
pytest -q                      # roda os testes
```

## 🛠️ Tecnologias
Python · pandas · SQLite · SQL (DDL, views) · pytest · logging · Modelagem dimensional
