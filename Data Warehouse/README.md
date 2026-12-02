# Data Warehouse (Star Schema) — ver2

Dimensional model built on top of the cleaned data, following the Kimball steps
(business process → grain → dimensions → facts). Star schema was chosen over snowflake:
the dimensions are tiny (150 customers, 30 products), so normalizing saves almost nothing
and only adds joins.

| Data mart | Fact table | Grain | Rows | Dimensions |
|---|---|---|---|---|
| Sales | `Fact_Sales` | one product line of an order | 1,325 | Customer, Product, Date (order + ship roles), Order_Status, Payment_Method |
| Data Quality | `Fact_Daily_Quality` | one day of the pipeline | 67 | Date (conformed with Sales) |
| Books Catalog | `Fact_Book_Catalog` | one scraped book | 1,000 | Book, Book_Category |

Design decisions
- Surrogate integer keys in every dimension; natural keys kept (`customer_id`, `product_id`, `upc`).
- `Dim_Date` has a continuous calendar (77 days) and an **Unknown member (key 0)**: lines that were not shipped get `ship_date_key = 0` and `delivery_days = NULL` (no row is dropped; `AVG` ignores NULLs).
- Additive measures: quantity, gross/net revenue, line cost/profit, shipping cost. Non-additive: unit price, discount, delivery days, all rates.
- `order_id` is a degenerate dimension. Payment method and status are line-level because the cleaned data has orders whose lines differ in them.
- 13 integrity checks run before loading (row counts, unique grain, orphan keys, revenue/profit reconciliation with the cleaned CSVs).

## Run
```bash
python "Data After cleaning/clean_data.py"        # produces the cleaned CSVs
python "Data Warehouse/build_dwh.py"              # warehouse.db + dwh_csv/ + integrity_checks.csv
python "Data Warehouse/diagrams/draw_diagrams.py" # redraw the diagrams
pytest tests/test_build_dwh.py -v
```
Files: `schema.sql` (DDL), `queries.sql` (6 analytic queries), `diagrams/`, `screenshots/`, `Data_Warehouse_Report.docx`.
