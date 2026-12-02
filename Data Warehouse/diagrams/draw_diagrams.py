"""Draw the star schema (Sales mart) and the three-mart overview with matplotlib."""
from pathlib import Path
import sqlite3
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

HERE = Path(__file__).resolve().parent
DB = HERE.parent / "warehouse.db"
TEAL, ORANGE, GREEN, GREY = "#0f766e", "#c2570c", "#1d6fa5", "#475569"


def columns(table):
    with sqlite3.connect(DB) as con:
        pk = {r[1] for r in con.execute(f"PRAGMA table_info({table})") if r[5]}
        fks = {r[3] for r in con.execute(f"PRAGMA foreign_key_list({table})")}
        return [(r[1], "PK" if r[1] in pk else ("FK" if r[1] in fks else "")) for r in con.execute(f"PRAGMA table_info({table})")]


def box(ax, x, y, w, table, color, max_rows=None, fs=7.2):
    cols = columns(table)
    if max_rows and len(cols) > max_rows:
        cols = cols[:max_rows - 1] + [("…", "")]
    rh, hh = 0.30, 0.42
    h = hh + rh * len(cols)
    ax.add_patch(Rectangle((x, y - h), w, h, fc="white", ec=color, lw=1.4, zorder=2))
    ax.add_patch(Rectangle((x, y - hh), w, hh, fc=color, ec=color, zorder=3))
    ax.text(x + w / 2, y - hh / 2, table, ha="center", va="center", color="white", fontsize=8.5, weight="bold", zorder=4)
    for i, (name, tag) in enumerate(cols):
        yy = y - hh - rh * (i + 0.5)
        ax.text(x + 0.08, yy, tag, fontsize=fs - 1, color=color, weight="bold", va="center", zorder=4)
        ax.text(x + 0.48, yy, name, fontsize=fs, color="#0f172a", va="center", zorder=4)
    return (x, y, w, h)


def anchor(b, side):
    x, y, w, h = b
    return {"l": (x, y - h / 2), "r": (x + w, y - h / 2), "t": (x + w / 2, y), "b": (x + w / 2, y - h)}[side]


def link(ax, a, sa, b, sb, color=GREY):
    (x1, y1), (x2, y2) = anchor(a, sa), anchor(b, sb)
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=color, lw=1.2, shrinkA=0, shrinkB=0), zorder=1)


def star():
    fig, ax = plt.subplots(figsize=(11, 7.4))
    ax.set_xlim(0, 22); ax.set_ylim(0, 14.8); ax.axis("off")
    fact = box(ax, 8.1, 13.6, 5.8, "Fact_Sales", ORANGE)
    dc = box(ax, 0.6, 13.8, 5.2, "Dim_Customer", TEAL)
    dp = box(ax, 0.6, 6.2, 5.2, "Dim_Product", TEAL)
    dd = box(ax, 16.2, 13.8, 5.2, "Dim_Date", TEAL)
    ds = box(ax, 16.2, 5.8, 5.2, "Dim_Order_Status", TEAL)
    dpm = box(ax, 8.9, 3.0, 4.2, "Dim_Payment_Method", TEAL)
    link(ax, fact, "l", dc, "r"); link(ax, fact, "l", dp, "r")
    link(ax, fact, "r", dd, "l"); link(ax, fact, "r", ds, "l"); link(ax, fact, "b", dpm, "t")
    ax.text(0.6, 0.9, "Star schema – Sales mart: Fact_Sales surrounded by five dimensions. Dim_Date is used twice (order date, ship date; key 0 = Unknown).",
            fontsize=8.5, color=GREY)
    ax.text(0.6, 0.35, "PK primary key   FK foreign key   Orange = fact table   Teal = dimension", fontsize=8, color=GREY)
    fig.savefig(HERE / "star_schema_sales.png", dpi=170, bbox_inches="tight", facecolor="white"); plt.close(fig)


def marts():
    fig, ax = plt.subplots(figsize=(11, 6.6))
    ax.set_xlim(0, 22); ax.set_ylim(0, 13); ax.axis("off")
    ax.text(0.3, 12.6, "Data marts and conformed dimension", fontsize=11, weight="bold", color="#0f172a")
    fs = box(ax, 1.0, 11.4, 5.4, "Fact_Sales", ORANGE, max_rows=7)
    fq = box(ax, 8.4, 11.4, 5.4, "Fact_Daily_Quality", GREEN, max_rows=7)
    fb = box(ax, 15.8, 11.4, 5.4, "Fact_Book_Catalog", "#7c3aed", max_rows=7)
    dd = box(ax, 8.4, 6.3, 5.4, "Dim_Date", TEAL, max_rows=5)
    dcu = box(ax, 0.6, 5.6, 3.8, "Dim_Customer", TEAL, max_rows=3)
    dpr = box(ax, 4.7, 5.6, 3.2, "Dim_Product", TEAL, max_rows=3)
    dbk = box(ax, 15.0, 5.6, 2.9, "Dim_Book", "#7c3aed", max_rows=3)
    dbc = box(ax, 18.2, 5.6, 3.7, "Dim_Book_Category", "#7c3aed", max_rows=3)
    link(ax, fs, "b", dd, "l", ORANGE); link(ax, fq, "b", dd, "t", GREEN)
    link(ax, fs, "b", dcu, "t", ORANGE); link(ax, fs, "b", dpr, "t", ORANGE)
    link(ax, fb, "b", dbk, "t", "#7c3aed"); link(ax, fb, "b", dbc, "t", "#7c3aed")
    ax.text(0.3, 1.5, "Sales and Data Quality share Dim_Date (conformed), so both can be read by the same day, month or weekday.\n"
                      "Customer, Product, Order_Status and Payment_Method are used by Sales only. The Books mart is a separate subject area.\n"
                      "(Dim_Order_Status and Dim_Payment_Method are omitted here to keep the figure readable.)", fontsize=8.3, color=GREY, va="top")
    fig.savefig(HERE / "data_marts.png", dpi=170, bbox_inches="tight", facecolor="white"); plt.close(fig)


if __name__ == "__main__":
    star(); marts()
