-- Star-schema DDL (SQLite) for the ver2 e-commerce warehouse.
-- Three data marts: Sales, Data Quality, Books Catalog.
-- Conformed dimension: Dim_Date (Sales + Data Quality).

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------- dimensions
CREATE TABLE Dim_Date (
    date_key     INTEGER PRIMARY KEY,          -- YYYYMMDD, 0 = Unknown member
    full_date    TEXT,                         -- ISO date, NULL for Unknown
    day          INTEGER,
    day_name     TEXT NOT NULL,
    week_of_year INTEGER,
    month        INTEGER,
    month_name   TEXT NOT NULL,
    quarter      INTEGER,
    year         INTEGER,
    is_weekend   INTEGER                       -- 1 = Friday/Saturday (Egypt weekend)
);

CREATE TABLE Dim_Customer (
    customer_key     INTEGER PRIMARY KEY,
    customer_id      TEXT NOT NULL UNIQUE,     -- natural key, e.g. C0001
    customer_name    TEXT NOT NULL,
    region           TEXT NOT NULL,
    customer_segment TEXT NOT NULL
);

CREATE TABLE Dim_Product (
    product_key         INTEGER PRIMARY KEY,
    product_id          TEXT NOT NULL UNIQUE,  -- natural key, e.g. P001
    product_name        TEXT NOT NULL,
    category            TEXT NOT NULL,
    unit_cost           REAL NOT NULL,
    current_stock       INTEGER NOT NULL,
    reorder_level       INTEGER NOT NULL,
    stock_alert         TEXT NOT NULL,
    units_below_reorder INTEGER NOT NULL
);

CREATE TABLE Dim_Order_Status (
    status_key   INTEGER PRIMARY KEY,
    order_status TEXT NOT NULL UNIQUE,
    is_shipped   INTEGER NOT NULL,             -- Shipped / Delivered
    is_cancelled INTEGER NOT NULL
);

CREATE TABLE Dim_Payment_Method (
    payment_key    INTEGER PRIMARY KEY,
    payment_method TEXT NOT NULL UNIQUE,
    is_cash        INTEGER NOT NULL
);

CREATE TABLE Dim_Book_Category (
    category_key  INTEGER PRIMARY KEY,
    category_name TEXT NOT NULL UNIQUE
);

CREATE TABLE Dim_Book (
    book_key  INTEGER PRIMARY KEY,
    upc       TEXT NOT NULL UNIQUE,
    title     TEXT NOT NULL,
    product_url TEXT,
    image_url   TEXT
);

-- ---------------------------------------------------------------- facts
-- Sales mart. Grain: one product line inside one order.
CREATE TABLE Fact_Sales (
    sales_key       INTEGER PRIMARY KEY,
    order_id        TEXT    NOT NULL,          -- degenerate dimension
    source_dataset  TEXT    NOT NULL,          -- degenerate: orders.csv / new_daily_batch.csv
    customer_key    INTEGER NOT NULL REFERENCES Dim_Customer(customer_key),
    product_key     INTEGER NOT NULL REFERENCES Dim_Product(product_key),
    order_date_key  INTEGER NOT NULL REFERENCES Dim_Date(date_key),
    ship_date_key   INTEGER NOT NULL REFERENCES Dim_Date(date_key),   -- 0 = not shipped
    status_key      INTEGER NOT NULL REFERENCES Dim_Order_Status(status_key),
    payment_key     INTEGER NOT NULL REFERENCES Dim_Payment_Method(payment_key),
    quantity        INTEGER NOT NULL,          -- additive
    gross_revenue   REAL    NOT NULL,          -- additive
    net_revenue     REAL    NOT NULL,          -- additive
    line_cost       REAL    NOT NULL,          -- additive
    line_profit     REAL    NOT NULL,          -- additive
    shipping_cost   REAL    NOT NULL,          -- additive
    unit_price      REAL    NOT NULL,          -- non-additive
    discount        REAL    NOT NULL,          -- non-additive (rate)
    delivery_days   INTEGER,                   -- non-additive, NULL when not shipped
    is_imputed      INTEGER NOT NULL,
    status_conflict INTEGER NOT NULL,
    UNIQUE (order_id, product_key)
);

-- Data Quality mart. Grain: one calendar day of the ingestion pipeline.
CREATE TABLE Fact_Daily_Quality (
    date_key            INTEGER PRIMARY KEY REFERENCES Dim_Date(date_key),
    record_count        INTEGER NOT NULL,      -- additive
    total_orders        INTEGER NOT NULL,      -- additive
    total_sales         REAL    NOT NULL,      -- additive
    rejected_records    INTEGER NOT NULL,      -- additive
    valid_records_rate  REAL    NOT NULL,      -- non-additive
    missing_rate        REAL    NOT NULL,      -- non-additive
    duplicate_rate      REAL    NOT NULL,      -- non-additive
    source              TEXT    NOT NULL       -- previous_days_summary / pipeline
);

-- Books Catalog mart. Grain: one scraped book.
CREATE TABLE Fact_Book_Catalog (
    catalog_key     INTEGER PRIMARY KEY,
    book_key        INTEGER NOT NULL UNIQUE REFERENCES Dim_Book(book_key),
    category_key    INTEGER NOT NULL REFERENCES Dim_Book_Category(category_key),
    rating          INTEGER NOT NULL,          -- non-additive, 1..5
    price_excl_tax  REAL    NOT NULL,          -- additive across books, not over time
    price_incl_tax  REAL    NOT NULL,
    tax             REAL    NOT NULL,
    stock_quantity  INTEGER,                   -- additive, NULL if unknown
    num_reviews     INTEGER NOT NULL,          -- additive
    in_stock        INTEGER NOT NULL
);

CREATE INDEX ix_sales_customer ON Fact_Sales(customer_key);
CREATE INDEX ix_sales_product  ON Fact_Sales(product_key);
CREATE INDEX ix_sales_odate    ON Fact_Sales(order_date_key);
CREATE INDEX ix_book_category  ON Fact_Book_Catalog(category_key);
