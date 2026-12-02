-- Q1. Net revenue and profit by month and region (Sales mart, 2 joins + Dim_Date)
SELECT d.year, d.month_name, c.region,
       COUNT(DISTINCT f.order_id)      AS orders,
       ROUND(SUM(f.net_revenue), 2)    AS net_revenue,
       ROUND(SUM(f.line_profit), 2)    AS profit
FROM Fact_Sales f
JOIN Dim_Date     d ON d.date_key     = f.order_date_key
JOIN Dim_Customer c ON c.customer_key = f.customer_key
WHERE f.status_key NOT IN (SELECT status_key FROM Dim_Order_Status WHERE is_cancelled = 1)
GROUP BY d.year, d.month, d.month_name, c.region
ORDER BY d.year, d.month, net_revenue DESC;

-- Q2. Top products by profit, with stock alert
SELECT p.product_name, p.category, p.stock_alert,
       SUM(f.quantity)              AS units,
       ROUND(SUM(f.net_revenue), 2) AS net_revenue,
       ROUND(SUM(f.line_profit), 2) AS profit
FROM Fact_Sales f
JOIN Dim_Product p ON p.product_key = f.product_key
GROUP BY p.product_key
ORDER BY profit DESC
LIMIT 10;

-- Q3. Average delivery days by region (non-additive measure: AVG, never SUM; NULLs ignored)
SELECT c.region, ROUND(AVG(f.delivery_days), 2) AS avg_delivery_days, COUNT(f.delivery_days) AS shipped_lines
FROM Fact_Sales f
JOIN Dim_Customer c ON c.customer_key = f.customer_key
GROUP BY c.region
ORDER BY avg_delivery_days;

-- Q4. Revenue by payment method and order status
SELECT pm.payment_method, s.order_status, ROUND(SUM(f.net_revenue), 2) AS net_revenue
FROM Fact_Sales f
JOIN Dim_Payment_Method pm ON pm.payment_key = f.payment_key
JOIN Dim_Order_Status   s  ON s.status_key   = f.status_key
GROUP BY pm.payment_method, s.order_status
ORDER BY pm.payment_method, net_revenue DESC;

-- Q5. Conformed Dim_Date: Sales mart next to Data Quality mart (summarise each fact FIRST, then join)
WITH sales AS (
    SELECT order_date_key AS date_key, ROUND(SUM(net_revenue), 2) AS sales_net_revenue
    FROM Fact_Sales GROUP BY order_date_key
), quality AS (
    SELECT date_key, valid_records_rate, rejected_records FROM Fact_Daily_Quality
)
SELECT d.full_date, d.day_name, s.sales_net_revenue, q.valid_records_rate, q.rejected_records
FROM Dim_Date d
JOIN sales   s ON s.date_key = d.date_key
JOIN quality q ON q.date_key = d.date_key
ORDER BY d.full_date
LIMIT 10;

-- Q6. Books Catalog mart: categories with highest average rating (at least 20 books)
SELECT c.category_name, COUNT(*) AS books, ROUND(AVG(f.rating), 2) AS avg_rating,
       ROUND(AVG(f.price_incl_tax), 2) AS avg_price
FROM Fact_Book_Catalog f
JOIN Dim_Book_Category c ON c.category_key = f.category_key
GROUP BY c.category_key
HAVING COUNT(*) >= 20
ORDER BY avg_rating DESC;
