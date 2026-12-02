"""Build the star-schema data warehouse (v2) from the cleaned CSV files.

Three data marts on one SQLite database:
  * Sales          -> Fact_Sales          (grain: one product line of an order)
  * Data Quality   -> Fact_Daily_Quality  (grain: one day of the pipeline)
  * Books Catalog  -> Fact_Book_Catalog   (grain: one scraped book)

Run `Data After cleaning/clean_data.py` first, then:
    python "Data Warehouse/build_dwh.py"
"""

from __future__ import annotations

import argparse
import logging
import sqlite3
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger("ver2.build_dwh")

HERE = Path(__file__).resolve().parent
UNKNOWN_DATE_KEY = 0
SHIPPED_STATUSES = {"Shipped", "Delivered"}
# Egypt weekend = Friday + Saturday
WEEKEND_DAYS = {"Friday", "Saturday"}


# --------------------------------------------------------------------------- dimensions
def build_dim_date(dates: pd.Series) -> pd.DataFrame:
    """Continuous calendar from min to max of `dates` plus the Unknown member (key 0)."""
    start, end = pd.to_datetime(dates.min()), pd.to_datetime(dates.max())
    cal = pd.DataFrame({"full_date": pd.date_range(start, end, freq="D")})
    cal["date_key"] = cal["full_date"].dt.strftime("%Y%m%d").astype(int)
    cal["day"] = cal["full_date"].dt.day
    cal["day_name"] = cal["full_date"].dt.day_name()
    cal["week_of_year"] = cal["full_date"].dt.isocalendar().week.astype(int)
    cal["month"] = cal["full_date"].dt.month
    cal["month_name"] = cal["full_date"].dt.month_name()
    cal["quarter"] = cal["full_date"].dt.quarter
    cal["year"] = cal["full_date"].dt.year
    cal["is_weekend"] = cal["day_name"].isin(WEEKEND_DAYS).astype(int)
    cal["full_date"] = cal["full_date"].dt.strftime("%Y-%m-%d")

    unknown = pd.DataFrame([{
        "date_key": UNKNOWN_DATE_KEY, "full_date": None, "day": None, "day_name": "Unknown",
        "week_of_year": None, "month": None, "month_name": "Unknown", "quarter": None,
        "year": None, "is_weekend": None,
    }])
    cols = ["date_key", "full_date", "day", "day_name", "week_of_year", "month",
            "month_name", "quarter", "year", "is_weekend"]
    out = pd.concat([unknown, cal[cols]], ignore_index=True)
    for c in ("day", "week_of_year", "month", "quarter", "year", "is_weekend"):
        out[c] = out[c].astype("Int64")
    return out


def build_dim_customer(customers: pd.DataFrame) -> pd.DataFrame:
    dim = customers.sort_values("Customer_ID").reset_index(drop=True).rename(columns={
        "Customer_ID": "customer_id", "Customer_Name": "customer_name",
        "Region": "region", "Customer_Segment": "customer_segment"})
    dim.insert(0, "customer_key", range(1, len(dim) + 1))
    return dim


def build_dim_product(products: pd.DataFrame) -> pd.DataFrame:
    dim = products.sort_values("Product_ID").reset_index(drop=True).rename(columns={
        "Product_ID": "product_id", "Product_Name": "product_name", "Category": "category",
        "Unit_Cost": "unit_cost", "Current_Stock": "current_stock",
        "Reorder_Level": "reorder_level", "Stock_Alert": "stock_alert",
        "Units_Below_Reorder": "units_below_reorder"})
    dim.insert(0, "product_key", range(1, len(dim) + 1))
    return dim


def build_dim_status(statuses: pd.Series) -> pd.DataFrame:
    values = sorted(statuses.dropna().unique())
    dim = pd.DataFrame({"order_status": values})
    dim.insert(0, "status_key", range(1, len(dim) + 1))
    dim["is_shipped"] = dim["order_status"].isin(SHIPPED_STATUSES).astype(int)
    dim["is_cancelled"] = (dim["order_status"] == "Cancelled").astype(int)
    return dim


def build_dim_payment(methods: pd.Series) -> pd.DataFrame:
    values = sorted(methods.dropna().unique())
    dim = pd.DataFrame({"payment_method": values})
    dim.insert(0, "payment_key", range(1, len(dim) + 1))
    dim["is_cash"] = (dim["payment_method"] == "Cash").astype(int)
    return dim


# --------------------------------------------------------------------------- facts
def date_to_key(series: pd.Series) -> pd.Series:
    """YYYYMMDD integer key; missing dates map to the Unknown member (0)."""
    parsed = pd.to_datetime(series, errors="coerce")
    return parsed.dt.strftime("%Y%m%d").astype("Float64").fillna(UNKNOWN_DATE_KEY).astype(int)


def build_fact_sales(
    orders: pd.DataFrame,
    dim_customer: pd.DataFrame,
    dim_product: pd.DataFrame,
    dim_status: pd.DataFrame,
    dim_payment: pd.DataFrame,
) -> pd.DataFrame:
    """Surrogate-key lookup; every cleaned order line becomes exactly one fact row."""
    f = orders.copy()
    f = f.merge(dim_customer[["customer_key", "customer_id"]], left_on="Customer_ID", right_on="customer_id", how="left")
    f = f.merge(dim_product[["product_key", "product_id"]], left_on="Product_ID", right_on="product_id", how="left")
    f = f.merge(dim_status[["status_key", "order_status"]], left_on="Order_Status", right_on="order_status", how="left")
    f = f.merge(dim_payment[["payment_key", "payment_method"]], left_on="Payment_Method", right_on="payment_method", how="left")

    key_cols = ["customer_key", "product_key", "status_key", "payment_key"]
    if f[key_cols].isna().any().any():
        raise ValueError("Orphan foreign key while building Fact_Sales")

    out = pd.DataFrame({
        "order_id": f["Order_ID"],
        "source_dataset": f["Source_Dataset"],
        "customer_key": f["customer_key"].astype(int),
        "product_key": f["product_key"].astype(int),
        "order_date_key": date_to_key(f["Order_Date"]),
        "ship_date_key": date_to_key(f["Ship_Date"]),
        "status_key": f["status_key"].astype(int),
        "payment_key": f["payment_key"].astype(int),
        "quantity": f["Quantity"].astype(int),
        "gross_revenue": f["Gross_Revenue"],
        "net_revenue": f["Net_Revenue"],
        "line_cost": f["Line_Cost"],
        "line_profit": f["Line_Profit"],
        "shipping_cost": f["Shipping_Cost"],
        "unit_price": f["Unit_Price"],
        "discount": f["Discount"],
        "delivery_days": f["Delivery_Days"].astype("Int64"),
        "is_imputed": f["Is_Imputed"].astype(bool).astype(int),
        "status_conflict": f["Order_Status_Conflict"].astype(bool).astype(int),
    })
    out = out.sort_values(["order_date_key", "order_id", "product_key"]).reset_index(drop=True)
    out.insert(0, "sales_key", range(1, len(out) + 1))
    return out


def build_fact_daily_quality(previous: pd.DataFrame, current: pd.DataFrame) -> pd.DataFrame:
    prev = previous.copy()
    prev["source"] = "previous_days_summary"
    cur = current.copy()
    cur["source"] = "pipeline"
    both = pd.concat([prev, cur], ignore_index=True)
    if both["Date"].duplicated().any():
        raise ValueError("A day appears in both previous_days_summary and daily_metrics_report")
    out = pd.DataFrame({
        "date_key": date_to_key(both["Date"]),
        "record_count": both["Record_Count"].astype(int),
        "total_orders": both["Total_Orders"].astype(int),
        "total_sales": both["Total_Sales"].astype(float),
        "rejected_records": both["Rejected_Records"].astype(int),
        "valid_records_rate": both["Valid_Records_Rate"].astype(float),
        "missing_rate": both["Missing_Rate"].astype(float),
        "duplicate_rate": both["Duplicate_Rate"].astype(float),
        "source": both["source"],
    })
    return out.sort_values("date_key").reset_index(drop=True)


def build_book_tables(books: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return (Dim_Book, Dim_Book_Category, Fact_Book_Catalog)."""
    cats = pd.DataFrame({"category_name": sorted(books["Category"].dropna().unique())})
    cats.insert(0, "category_key", range(1, len(cats) + 1))

    b = books.sort_values("UPC").reset_index(drop=True)
    dim_book = pd.DataFrame({
        "book_key": range(1, len(b) + 1),
        "upc": b["UPC"], "title": b["Title"],
        "product_url": b["Product_URL"], "image_url": b["Image_URL"],
    })
    f = b.merge(cats, left_on="Category", right_on="category_name", how="left")
    fact = pd.DataFrame({
        "catalog_key": range(1, len(f) + 1),
        "book_key": dim_book["book_key"].values,
        "category_key": f["category_key"].astype(int).values,
        "rating": f["Rating"].astype(int).values,
        "price_excl_tax": f["Price_Excl_Tax"].astype(float).values,
        "price_incl_tax": f["Price_Incl_Tax"].astype(float).values,
        "tax": f["Tax"].astype(float).values,
        "stock_quantity": f["Stock_Quantity"].astype("Int64").values,
        "num_reviews": f["Num_Reviews"].astype(int).values,
        "in_stock": f["In_Stock"].astype(bool).astype(int).values,
    })
    return dim_book, cats, fact


# --------------------------------------------------------------------------- checks / load
def run_integrity_checks(tables: dict[str, pd.DataFrame], orders: pd.DataFrame) -> pd.DataFrame:
    """Return a table of named checks; raises if any check fails."""
    fs = tables["Fact_Sales"]
    checks = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "passed": bool(ok), "detail": detail})

    add("Fact_Sales rows == cleaned order rows", len(fs) == len(orders), f"{len(fs)} vs {len(orders)}")
    add("Fact_Sales grain unique (order_id, product_key)",
        not fs.duplicated(["order_id", "product_key"]).any(), "no duplicate lines")
    add("Net revenue reconciles with cleaned data",
        abs(fs["net_revenue"].sum() - orders["Net_Revenue"].sum()) < 0.01,
        f"{fs['net_revenue'].sum():,.2f} vs {orders['Net_Revenue'].sum():,.2f}")
    add("Line profit reconciles with cleaned data",
        abs(fs["line_profit"].sum() - orders["Line_Profit"].sum()) < 0.01,
        f"{fs['line_profit'].sum():,.2f} vs {orders['Line_Profit'].sum():,.2f}")

    date_keys = set(tables["Dim_Date"]["date_key"])
    for col in ("order_date_key", "ship_date_key"):
        add(f"Fact_Sales.{col} found in Dim_Date", set(fs[col]).issubset(date_keys), "no orphan dates")
    add("Fact_Daily_Quality dates found in Dim_Date",
        set(tables["Fact_Daily_Quality"]["date_key"]).issubset(date_keys), "no orphan dates")
    for fk, dim, pk in (("customer_key", "Dim_Customer", "customer_key"),
                        ("product_key", "Dim_Product", "product_key"),
                        ("status_key", "Dim_Order_Status", "status_key"),
                        ("payment_key", "Dim_Payment_Method", "payment_key")):
        add(f"Fact_Sales.{fk} found in {dim}", set(fs[fk]).issubset(set(tables[dim][pk])), "no orphan keys")
    add("Not-shipped lines point to Unknown date and NULL delivery_days",
        bool(((fs["ship_date_key"] == UNKNOWN_DATE_KEY) == fs["delivery_days"].isna()).all()), "consistent")
    fb = tables["Fact_Book_Catalog"]
    add("Fact_Book_Catalog keys found in dimensions",
        set(fb["book_key"]).issubset(set(tables["Dim_Book"]["book_key"]))
        and set(fb["category_key"]).issubset(set(tables["Dim_Book_Category"]["category_key"])), "no orphan keys")

    report = pd.DataFrame(checks)
    failed = report[~report["passed"]]
    if not failed.empty:
        raise AssertionError(f"Integrity checks failed:\n{failed.to_string(index=False)}")
    return report


def load_sqlite(db_path: Path, schema_sql: str, tables: dict[str, pd.DataFrame]) -> None:
    """Create the schema from schema.sql, then load every table (dimensions first)."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    order = ["Dim_Date", "Dim_Customer", "Dim_Product", "Dim_Order_Status", "Dim_Payment_Method",
             "Dim_Book_Category", "Dim_Book", "Fact_Sales", "Fact_Daily_Quality", "Fact_Book_Catalog"]
    with sqlite3.connect(db_path) as conn:
        conn.executescript(schema_sql)
        for name in order:
            df = tables[name].astype(object).where(tables[name].notna(), None)
            cols = ", ".join(df.columns)
            marks = ", ".join("?" for _ in df.columns)
            conn.executemany(f"INSERT INTO {name} ({cols}) VALUES ({marks})", df.itertuples(index=False, name=None))
        bad = conn.execute("PRAGMA foreign_key_check").fetchall()
        if bad:
            raise AssertionError(f"SQLite foreign_key_check found {len(bad)} violations")


def build_warehouse(clean_dir: Path, books_csv: Path, out_dir: Path, db_name: str = "warehouse.db") -> pd.DataFrame:
    """Full build: read cleaned data -> dimensions/facts -> checks -> CSV + SQLite."""
    orders = pd.read_csv(clean_dir / "all_orders_enriched.csv")
    customers = pd.read_csv(clean_dir / "customers_master_cleaned.csv")
    products = pd.read_csv(clean_dir / "products_master_cleaned.csv")
    previous = pd.read_csv(clean_dir / "previous_days_summary_cleaned.csv")
    current = pd.read_csv(clean_dir / "daily_metrics_report.csv")
    books = pd.read_csv(books_csv)

    dim_customer = build_dim_customer(customers)
    dim_product = build_dim_product(products)
    dim_status = build_dim_status(orders["Order_Status"])
    dim_payment = build_dim_payment(orders["Payment_Method"])

    all_dates = pd.concat([orders["Order_Date"], orders["Ship_Date"], previous["Date"], current["Date"]]).dropna()
    dim_date = build_dim_date(all_dates)

    fact_sales = build_fact_sales(orders, dim_customer, dim_product, dim_status, dim_payment)
    fact_quality = build_fact_daily_quality(previous, current)
    dim_book, dim_book_cat, fact_books = build_book_tables(books)

    tables = {
        "Dim_Date": dim_date, "Dim_Customer": dim_customer, "Dim_Product": dim_product,
        "Dim_Order_Status": dim_status, "Dim_Payment_Method": dim_payment,
        "Dim_Book_Category": dim_book_cat, "Dim_Book": dim_book,
        "Fact_Sales": fact_sales, "Fact_Daily_Quality": fact_quality, "Fact_Book_Catalog": fact_books,
    }
    checks = run_integrity_checks(tables, orders)

    csv_dir = out_dir / "dwh_csv"
    csv_dir.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(csv_dir / f"{name}.csv", index=False)
    checks.to_csv(out_dir / "integrity_checks.csv", index=False)

    schema_sql = (HERE / "schema.sql").read_text(encoding="utf-8")
    load_sqlite(out_dir / db_name, schema_sql, tables)

    summary = pd.DataFrame([{"table": n, "rows": len(df), "columns": df.shape[1]} for n, df in tables.items()])
    summary.to_csv(out_dir / "warehouse_summary.csv", index=False)
    logger.info("Warehouse built: %s", out_dir / db_name)
    return summary


def build_arg_parser() -> argparse.ArgumentParser:
    root = HERE.parent
    p = argparse.ArgumentParser(description="Build the v2 star-schema data warehouse")
    p.add_argument("--input-dir", type=Path, default=root / "Data After cleaning", help="Folder with cleaned CSVs")
    p.add_argument("--books-csv", type=Path, default=root / "Scraping Books" / "books.csv")
    p.add_argument("--output-dir", type=Path, default=HERE, help="Where warehouse.db and dwh_csv/ are written")
    p.add_argument("--db-name", default="warehouse.db")
    return p


def main(argv: Optional[list[str]] = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s", datefmt="%H:%M:%S")
    args = build_arg_parser().parse_args(argv)
    summary = build_warehouse(args.input_dir, args.books_csv, args.output_dir, args.db_name)
    print("=== Data Warehouse Summary ===")
    print(summary.to_string(index=False))
    checks = pd.read_csv(args.output_dir / "integrity_checks.csv")
    print(f"\nIntegrity checks passed: {int(checks['passed'].sum())}/{len(checks)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
