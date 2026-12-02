"""Tests for ver2/Data Warehouse/build_dwh.py (star schema build)."""

from __future__ import annotations

import importlib.util
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("build_dwh", ROOT / "Data Warehouse" / "build_dwh.py")
assert SPEC and SPEC.loader
dwh = importlib.util.module_from_spec(SPEC)
sys.modules["build_dwh"] = dwh
SPEC.loader.exec_module(dwh)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("dwh")
    dwh.build_warehouse(ROOT / "Data After cleaning", ROOT / "Scraping Books" / "books.csv", out)
    return out


def q(out: Path, sql: str):
    with sqlite3.connect(out / "warehouse.db") as con:
        return con.execute(sql).fetchall()


def test_dim_date_has_unknown_member_and_is_continuous():
    dim = dwh.build_dim_date(pd.Series(["2025-10-01", "2025-10-05"]))
    assert dim.loc[0, "date_key"] == 0 and dim.loc[0, "day_name"] == "Unknown"
    assert list(dim["date_key"][1:]) == [20251001, 20251002, 20251003, 20251004, 20251005]
    assert dim.loc[dim["full_date"] == "2025-10-03", "is_weekend"].item() == 1  # Friday


def test_date_to_key_maps_missing_to_unknown():
    keys = dwh.date_to_key(pd.Series(["2025-11-02", None, ""]))
    assert list(keys) == [20251102, 0, 0]


def test_row_counts_match_cleaned_data(built):
    orders = pd.read_csv(ROOT / "Data After cleaning" / "all_orders_enriched.csv")
    assert q(built, "SELECT COUNT(*) FROM Fact_Sales")[0][0] == len(orders)
    assert q(built, "SELECT COUNT(*) FROM Dim_Customer")[0][0] == 150
    assert q(built, "SELECT COUNT(*) FROM Dim_Product")[0][0] == 30
    assert q(built, "SELECT COUNT(*) FROM Fact_Book_Catalog")[0][0] == 1000


def test_revenue_reconciles_with_cleaned_data(built):
    orders = pd.read_csv(ROOT / "Data After cleaning" / "all_orders_enriched.csv")
    total = q(built, "SELECT SUM(net_revenue) FROM Fact_Sales")[0][0]
    assert total == pytest.approx(orders["Net_Revenue"].sum(), abs=0.01)


def test_unshipped_lines_use_unknown_date_and_null_delivery(built):
    rows = q(built, "SELECT COUNT(*) FROM Fact_Sales WHERE ship_date_key = 0 AND delivery_days IS NOT NULL")
    assert rows[0][0] == 0
    n = q(built, "SELECT COUNT(*) FROM Fact_Sales WHERE ship_date_key = 0")[0][0]
    assert n == q(built, "SELECT COUNT(*) FROM Fact_Sales WHERE delivery_days IS NULL")[0][0] > 0


def test_foreign_keys_have_no_orphans(built):
    with sqlite3.connect(built / "warehouse.db") as con:
        assert con.execute("PRAGMA foreign_key_check").fetchall() == []


def test_grain_is_unique(built):
    dup = q(built, "SELECT COUNT(*) FROM (SELECT order_id, product_key FROM Fact_Sales "
                   "GROUP BY 1, 2 HAVING COUNT(*) > 1)")
    assert dup[0][0] == 0


def test_integrity_report_all_passed(built):
    checks = pd.read_csv(built / "integrity_checks.csv")
    assert checks["passed"].all()


def test_orphan_customer_raises():
    customers = pd.DataFrame([{"Customer_ID": "C0001", "Customer_Name": "x", "Region": "Cairo", "Customer_Segment": "Gold"}])
    products = pd.DataFrame([{"Product_ID": "P001", "Product_Name": "p", "Category": "Home", "Unit_Cost": 1.0,
                              "Current_Stock": 1, "Reorder_Level": 1, "Stock_Alert": "Healthy", "Units_Below_Reorder": 0}])
    orders = pd.DataFrame([{
        "Source_Dataset": "orders.csv", "Order_ID": "O1", "Order_Date": "2025-10-01", "Ship_Date": None,
        "Customer_ID": "C9999", "Product_ID": "P001", "Quantity": 1, "Unit_Price": 2.0, "Discount": 0.0,
        "Shipping_Cost": 1.0, "Order_Status": "Pending", "Payment_Method": "Cash", "Gross_Revenue": 2.0,
        "Net_Revenue": 2.0, "Line_Cost": 1.0, "Line_Profit": 1.0, "Delivery_Days": None,
        "Is_Imputed": False, "Order_Status_Conflict": False}])
    with pytest.raises(ValueError, match="Orphan"):
        dwh.build_fact_sales(orders, dwh.build_dim_customer(customers), dwh.build_dim_product(products),
                             dwh.build_dim_status(orders["Order_Status"]), dwh.build_dim_payment(orders["Payment_Method"]))
