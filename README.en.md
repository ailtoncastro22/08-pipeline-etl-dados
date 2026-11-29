# 🔁 ETL Pipeline: From Dirty Data to a Data Warehouse

[🇧🇷 Português](README.md) · 🇺🇸 English

A pipeline that **extracts** data from 3 sources in different formats, **cleans and validates** every record and **loads** it into a SQLite data warehouse with a **star schema**, ready for BI. It has logs, rejected-row tracking, integrity checks and **automated tests**.

![Revenue by category](outputs/receita_por_categoria.png)

## 🖥️ Interactive demo
**[Open the demo →](https://ailtoncastro22.github.io/demos/etl.html?lang=en)** (in English, with a PT/EN switch): data quality funnel, before × after of cleaned rows, rejected rows with the reason, and a SQL console over the data warehouse.

To build it locally: `python src/dashboard.py` creates [`outputs/dashboard.html`](outputs/dashboard.html), a self-contained HTML file that opens straight in the browser.

## 🏗️ Architecture
```mermaid
flowchart LR
    subgraph Extract
        A[pedidos.csv<br/>ERP orders]
        B[clientes.json<br/>customers API]
        C[produtos.csv<br/>product catalog]
    end
    subgraph Transform
        D[Cleaning<br/>dates, currency, text]
        E{Validation}
    end
    subgraph Load
        F[(warehouse.db<br/>star schema)]
        G[rejeitados/*.csv<br/>rejected rows]
    end
    A & B & C --> D --> E
    E -- valid --> F
    E -- invalid + reason --> G
    F --> H[vw_vendas_mensais<br/>→ BI / dashboards]
```

## 🧹 Issues handled
| Source | Real-world issue | Treatment |
|---|---|---|
| pedidos.csv | Dates in 3 formats (`2025-03-07`, `07/03/2025`, `07-03-2025`) | Multi-format parser |
| pedidos.csv | Amounts stored as text `"R$ 1.234,56"` (Brazilian format) | Conversion to numbers |
| pedidos.csv | 60 duplicated rows from the export | Deduplication by order |
| pedidos.csv | Inconsistent status (`PAGO`, `pago`, `Pago `) | Normalization |
| pedidos.csv | Orders from customers that do not exist (147) and without an amount (15) | Rejected with the reason |
| clientes.json | Nested JSON (`dados_pessoais.nome`) | `json_normalize` |
| clientes.json | Lowercase state codes, names in ALL CAPS | Standardization |
| clientes.json | Invalid emails (14) | Kept, but flagged in `email_valido` |
| produtos.csv | `;` separator and extra spaces | Configured reader + `strip` |

## ⭐ Star schema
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
*fato_vendas = sales fact; dim_cliente, dim_produto, dim_data = customer, product and date dimensions.*

## 📈 Output of one run ([`outputs/pipeline.log`](outputs/pipeline.log), in Portuguese)
```
EXTRACT     orders 3060 | customers 400 | products 15
TRANSFORM   60 duplicates removed | 147 without customer | 15 without amount | 14 emails flagged
LOAD        dim_cliente 400 | dim_produto 15 | dim_data 365 | fato_vendas 2838
✔ referential integrity OK — finished in < 1s
```

## ✅ Tests
```bash
pytest -q
# 13 passed
```
The transformation functions are **pure** (no file reading or writing), so they can be tested in isolation: currency conversion, dates, customer normalization, deduplication and rejection rules.

## ▶️ How to run
```bash
pip install -r requirements.txt
python src/gerar_fontes.py     # creates the "dirty" sources in data/raw
python -m src.etl.pipeline     # runs the ETL
pytest -q                      # runs the tests
```

## 🛠️ Technologies
Python · pandas · SQLite · SQL (DDL, views) · pytest · logging · Dimensional modeling

> The code and the static charts and maps are in Portuguese, the language of the original audience; the interactive demo can be switched to English, and this page summarizes the project in English.
