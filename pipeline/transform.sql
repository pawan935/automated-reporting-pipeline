-- Reporting views, rebuilt on every run. Weeks start on Monday.

DROP VIEW IF EXISTS v_orders;
CREATE VIEW v_orders AS
SELECT o.*,
       date(order_date, '-' || ((CAST(strftime('%w', order_date) AS INTEGER) + 6) % 7) || ' days') AS week_start
FROM orders o;

DROP VIEW IF EXISTS v_weekly_kpis;
CREATE VIEW v_weekly_kpis AS
SELECT week_start,
       ROUND(SUM(revenue), 2)                       AS revenue,
       COUNT(*)                                     AS orders,
       SUM(quantity)                                AS units,
       ROUND(SUM(revenue) / COUNT(*), 2)            AS avg_order_value,
       ROUND(AVG(discount), 4)                      AS avg_discount
FROM v_orders
GROUP BY week_start;

DROP VIEW IF EXISTS v_category_week;
CREATE VIEW v_category_week AS
SELECT week_start, category, ROUND(SUM(revenue), 2) AS revenue, SUM(quantity) AS units
FROM v_orders
GROUP BY week_start, category;

DROP VIEW IF EXISTS v_region_week;
CREATE VIEW v_region_week AS
SELECT week_start, region, ROUND(SUM(revenue), 2) AS revenue, COUNT(*) AS orders
FROM v_orders
GROUP BY week_start, region;

DROP VIEW IF EXISTS v_product_week;
CREATE VIEW v_product_week AS
SELECT week_start, product, category, ROUND(SUM(revenue), 2) AS revenue, SUM(quantity) AS units
FROM v_orders
GROUP BY week_start, product, category;
