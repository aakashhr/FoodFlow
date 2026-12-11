-- =====================================================================
--  FoodFlow  |  File 06: Analysis queries  (24 queries)
--  Joins, GROUP BY/HAVING, sub-queries, CTEs (incl. recursive),
--  and window functions: RANK, DENSE_RANK, ROW_NUMBER, NTILE, LAG,
--  SUM/AVG OVER with frames.
--
--  Every query starts with "-- @id:" metadata. The web app's SQL Lab
--  page reads this file, so you can run any query from the browser.
--  You can also run them in VS Code (SQLite extension) one by one.
-- =====================================================================


-- @id: Q01
-- @title: Peak ordering hours
-- @question: At what hours of the day do most orders come in?
-- @concepts: GROUP BY, SUM() OVER () for share, RANK()
-- @chart: bar|hour|orders
SELECT printf('%02d:00', order_hour)                              AS hour,
       COUNT(*)                                                   AS orders,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)          AS pct_of_orders,
       ROUND(AVG(total), 0)                                       AS avg_order_value,
       RANK() OVER (ORDER BY COUNT(*) DESC)                       AS busy_rank
FROM v_order_summary
GROUP BY order_hour
ORDER BY order_hour;


-- @id: Q02
-- @title: Orders by weekday and meal slot
-- @question: Which day and meal time is busiest? (pivot table)
-- @concepts: CASE, conditional aggregation (pivot), strftime
SELECT CASE strftime('%w', placed_at)
            WHEN '1' THEN 'Mon' WHEN '2' THEN 'Tue' WHEN '3' THEN 'Wed'
            WHEN '4' THEN 'Thu' WHEN '5' THEN 'Fri' WHEN '6' THEN 'Sat'
            ELSE 'Sun' END                                  AS weekday,
       SUM(order_hour BETWEEN 6  AND 10)                    AS breakfast_6_11,
       SUM(order_hour BETWEEN 11 AND 15)                    AS lunch_11_16,
       SUM(order_hour BETWEEN 16 AND 18)                    AS snacks_16_19,
       SUM(order_hour BETWEEN 19 AND 22)                    AS dinner_19_23,
       SUM(order_hour = 23 OR order_hour < 6)               AS late_night,
       COUNT(*)                                             AS total_orders
FROM v_order_summary
GROUP BY strftime('%w', placed_at)
ORDER BY (CAST(strftime('%w', placed_at) AS INTEGER) + 6) % 7;


-- @id: Q03
-- @title: Top 10 restaurants by revenue
-- @question: Which restaurants earn the most and how concentrated is revenue?
-- @concepts: CTE, RANK(), share and cumulative % with window frames
-- @chart: hbar|restaurant|revenue
WITH rev AS (
    SELECT restaurant_name, restaurant_area,
           COUNT(*)   AS orders,
           SUM(total) AS revenue,
           AVG(total) AS aov
    FROM v_order_summary
    WHERE status = 'DELIVERED'
    GROUP BY restaurant_id
)
SELECT RANK() OVER (ORDER BY revenue DESC)                                AS rnk,
       restaurant_name                                                     AS restaurant,
       restaurant_area                                                     AS area,
       orders,
       ROUND(revenue, 0)                                                   AS revenue,
       ROUND(aov, 0)                                                       AS avg_order_value,
       ROUND(100.0 * revenue / SUM(revenue) OVER (), 1)                    AS share_pct,
       ROUND(100.0 * SUM(revenue) OVER (ORDER BY revenue DESC
                                        ROWS UNBOUNDED PRECEDING)
                   / SUM(revenue) OVER (), 1)                              AS cumulative_pct
FROM rev
ORDER BY rnk
LIMIT 10;


-- @id: Q04
-- @title: Favourite restaurant in each area
-- @question: Which restaurant do customers in each area order from the most?
-- @concepts: ROW_NUMBER() PARTITION BY, SUM() OVER (PARTITION BY)
WITH x AS (
    SELECT delivery_area, restaurant_name,
           COUNT(*) AS orders,
           ROW_NUMBER() OVER (PARTITION BY delivery_area ORDER BY COUNT(*) DESC) AS rn,
           SUM(COUNT(*)) OVER (PARTITION BY delivery_area)                     AS area_orders
    FROM v_order_summary
    WHERE status = 'DELIVERED'
    GROUP BY delivery_area, restaurant_name
)
SELECT delivery_area                            AS area,
       restaurant_name                          AS top_restaurant,
       orders,
       area_orders,
       ROUND(100.0 * orders / area_orders, 1)   AS share_of_area_pct
FROM x
WHERE rn = 1
ORDER BY area_orders DESC;


-- @id: Q05
-- @title: Average delivery time per restaurant
-- @question: Which restaurants deliver faster or slower than the platform average?
-- @concepts: CTE, scalar sub-query, CASE, RANK()
WITH d AS (
    SELECT restaurant_name, delivery_minutes
    FROM v_order_summary
    WHERE status = 'DELIVERED'
)
SELECT RANK() OVER (ORDER BY AVG(delivery_minutes))                     AS speed_rank,
       restaurant_name                                                  AS restaurant,
       COUNT(*)                                                         AS deliveries,
       ROUND(AVG(delivery_minutes), 1)                                  AS avg_delivery_min,
       ROUND(MIN(delivery_minutes), 1)                                  AS fastest_min,
       ROUND(MAX(delivery_minutes), 1)                                  AS slowest_min,
       ROUND(AVG(delivery_minutes) - (SELECT AVG(delivery_minutes) FROM d), 1) AS vs_platform_min,
       CASE WHEN AVG(delivery_minutes) - (SELECT AVG(delivery_minutes) FROM d) > 4  THEN 'Slow'
            WHEN AVG(delivery_minutes) - (SELECT AVG(delivery_minutes) FROM d) < -4 THEN 'Fast'
            ELSE 'Normal' END                                           AS verdict
FROM d
GROUP BY restaurant_name
ORDER BY avg_delivery_min;


-- @id: Q06
-- @title: Delivery time by hour - kitchen vs road
-- @question: Why are peak-hour deliveries slower - is it the kitchen or the traffic?
-- @concepts: pivot of status history, julianday() date maths, CASE
-- @chart: line|hour|kitchen_min,road_min,total_min
WITH t AS (
    SELECT order_id,
           MAX(CASE WHEN status = 'PLACED'           THEN changed_at END) AS placed,
           MAX(CASE WHEN status = 'OUT_FOR_DELIVERY' THEN changed_at END) AS picked,
           MAX(CASE WHEN status = 'DELIVERED'        THEN changed_at END) AS delivered
    FROM order_status_history
    GROUP BY order_id
)
SELECT printf('%02d:00', CAST(strftime('%H', placed) AS INTEGER))            AS hour,
       COUNT(*)                                                             AS deliveries,
       ROUND(AVG((julianday(picked)    - julianday(placed)) * 1440), 1)     AS kitchen_min,
       ROUND(AVG((julianday(delivered) - julianday(picked)) * 1440), 1)     AS road_min,
       ROUND(AVG((julianday(delivered) - julianday(placed)) * 1440), 1)     AS total_min,
       CASE WHEN CAST(strftime('%H', placed) AS INTEGER) IN (12,13,14,19,20,21,22)
            THEN 'Peak' ELSE 'Off-peak' END                                 AS slot
FROM t
WHERE delivered IS NOT NULL
GROUP BY strftime('%H', placed)
ORDER BY hour;


-- @id: Q07
-- @title: Delivery time quartiles and 45-minute promise
-- @question: How are delivery times spread, and how often do we keep the 45-min promise?
-- @concepts: NTILE(4), aggregate over window result
WITH d AS (
    SELECT delivery_minutes,
           NTILE(4) OVER (ORDER BY delivery_minutes) AS quartile
    FROM v_order_summary
    WHERE status = 'DELIVERED'
)
SELECT 'Q' || quartile                                          AS quartile,
       COUNT(*)                                                 AS orders,
       ROUND(MIN(delivery_minutes), 1)                          AS from_min,
       ROUND(MAX(delivery_minutes), 1)                          AS to_min,
       ROUND(AVG(delivery_minutes), 1)                          AS avg_min,
       ROUND(100.0 * SUM(delivery_minutes <= 45) / COUNT(*), 1) AS within_45_min_pct
FROM d
GROUP BY quartile
ORDER BY quartile;


-- @id: Q08
-- @title: Daily revenue with 7-day moving average
-- @question: How is revenue trending day by day? (complete days only - today is still in progress)
-- @concepts: AVG() OVER (ROWS BETWEEN 6 PRECEDING), running SUM, PARTITION BY month
-- @chart: line|order_date|revenue,revenue_7d_avg
WITH daily AS (
    SELECT order_date, COUNT(*) AS orders, SUM(total) AS revenue
    FROM v_order_summary
    WHERE status = 'DELIVERED'
      AND order_date < date('now', 'localtime')
    GROUP BY order_date
)
SELECT order_date,
       orders,
       ROUND(revenue, 0)                                                        AS revenue,
       ROUND(AVG(revenue) OVER (ORDER BY order_date
                                ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 0)  AS revenue_7d_avg,
       ROUND(SUM(revenue) OVER (PARTITION BY substr(order_date, 1, 7)
                                ORDER BY order_date), 0)                        AS month_to_date,
       ROUND(SUM(revenue) OVER (ORDER BY order_date), 0)                       AS running_total
FROM daily
ORDER BY order_date;


-- @id: Q09
-- @title: Month-over-month growth
-- @question: How much did orders, revenue and active customers grow each month?
-- @concepts: LAG(), named WINDOW clause, COUNT(DISTINCT)
WITH m AS (
    SELECT substr(order_date, 1, 7)    AS month,
           COUNT(*)                    AS orders,
           SUM(total)                  AS revenue,
           COUNT(DISTINCT customer_id) AS active_customers
    FROM v_order_summary
    WHERE status = 'DELIVERED'
    GROUP BY substr(order_date, 1, 7)
)
SELECT month,
       orders,
       ROUND(revenue, 0)                                                         AS revenue,
       active_customers,
       ROUND(revenue / orders, 0)                                                AS avg_order_value,
       ROUND(100.0 * (orders  - LAG(orders)  OVER w) / LAG(orders)  OVER w, 1)    AS orders_growth_pct,
       ROUND(100.0 * (revenue - LAG(revenue) OVER w) / LAG(revenue) OVER w, 1)    AS revenue_growth_pct
FROM m
WINDOW w AS (ORDER BY month)
ORDER BY month;


-- @id: Q10
-- @title: Best-selling dish at every restaurant
-- @question: What is the signature dish of each restaurant?
-- @concepts: 4-table JOIN, ROW_NUMBER() PARTITION BY, SUM(SUM()) OVER
WITH s AS (
    SELECT r.restaurant_id,
           r.name                                            AS restaurant,
           m.name                                            AS dish,
           SUM(oi.quantity)                                  AS qty_sold,
           SUM(oi.quantity * oi.unit_price)                  AS sales,
           ROW_NUMBER() OVER (PARTITION BY r.restaurant_id
                              ORDER BY SUM(oi.quantity) DESC) AS rn,
           SUM(SUM(oi.quantity)) OVER (PARTITION BY r.restaurant_id) AS restaurant_qty
    FROM order_items oi
    JOIN orders      o ON o.order_id      = oi.order_id
    JOIN menu_items  m ON m.item_id       = oi.item_id
    JOIN restaurants r ON r.restaurant_id = m.restaurant_id
    WHERE o.status = 'DELIVERED'
    GROUP BY r.restaurant_id, m.item_id
)
SELECT restaurant, dish, qty_sold, ROUND(sales, 0) AS sales,
       ROUND(100.0 * qty_sold / restaurant_qty, 1) AS pct_of_restaurant_units
FROM s
WHERE rn = 1
ORDER BY qty_sold DESC;


-- @id: Q11
-- @title: Cuisine popularity
-- @question: Which cuisines get the most orders and revenue?
-- @concepts: JOIN through M:N bridge table, share with SUM() OVER ()
-- @chart: bar|cuisine|orders
SELECT cu.name                                             AS cuisine,
       COUNT(DISTINCT s.restaurant_id)                     AS restaurants,
       COUNT(*)                                            AS orders,
       ROUND(SUM(s.total), 0)                              AS revenue,
       ROUND(AVG(s.total), 0)                              AS avg_order_value,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)  AS order_share_pct
FROM v_order_summary s
JOIN restaurant_cuisines rc ON rc.restaurant_id = s.restaurant_id AND rc.is_primary = 1
JOIN cuisines cu            ON cu.cuisine_id    = rc.cuisine_id
WHERE s.status = 'DELIVERED'
GROUP BY cu.cuisine_id
ORDER BY orders DESC;


-- @id: Q12
-- @title: Customer segments by spend
-- @question: How much revenue comes from the top 25% of customers?
-- @concepts: NTILE(4), nested CTEs, SUM(SUM()) OVER ()
WITH c AS (
    SELECT customer_id, COUNT(*) AS orders, SUM(total) AS spend
    FROM v_order_summary
    WHERE status = 'DELIVERED'
    GROUP BY customer_id
),
s AS (
    SELECT c.*, NTILE(4) OVER (ORDER BY spend DESC) AS quartile FROM c
)
SELECT CASE quartile WHEN 1 THEN 'Platinum (top 25%)' WHEN 2 THEN 'Gold'
                     WHEN 3 THEN 'Silver' ELSE 'Bronze (bottom 25%)' END  AS segment,
       COUNT(*)                                                         AS customers,
       ROUND(AVG(orders), 1)                                            AS avg_orders,
       ROUND(AVG(spend), 0)                                             AS avg_spend,
       ROUND(SUM(spend), 0)                                             AS total_spend,
       ROUND(100.0 * SUM(spend) / SUM(SUM(spend)) OVER (), 1)           AS revenue_share_pct
FROM s
GROUP BY quartile
ORDER BY quartile;


-- @id: Q13
-- @title: Top 10 customers and their favourite restaurant
-- @question: Who are our best customers and where do they order most?
-- @concepts: DENSE_RANK(), ROW_NUMBER(), joining two CTEs
WITH spend AS (
    SELECT customer_id, customer_name, COUNT(*) AS orders, SUM(total) AS spend
    FROM v_order_summary WHERE status = 'DELIVERED'
    GROUP BY customer_id
),
fav AS (
    SELECT customer_id, restaurant_name, COUNT(*) AS n,
           ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY COUNT(*) DESC, restaurant_name) AS rn
    FROM v_order_summary WHERE status = 'DELIVERED'
    GROUP BY customer_id, restaurant_name
)
SELECT DENSE_RANK() OVER (ORDER BY s.spend DESC) AS rnk,
       s.customer_name, s.orders, ROUND(s.spend, 0) AS total_spend,
       f.restaurant_name AS favourite_restaurant, f.n AS orders_there
FROM spend s
JOIN fav f ON f.customer_id = s.customer_id AND f.rn = 1
ORDER BY s.spend DESC
LIMIT 10;


-- @id: Q14
-- @title: Monthly cohort retention
-- @question: Of the customers who first ordered in a month, how many came back later?
-- @concepts: cohort analysis, CTEs, month-offset maths, COUNT(DISTINCT CASE)
WITH act AS (
    SELECT DISTINCT customer_id,
           CAST(strftime('%Y', placed_at) AS INTEGER) * 12
         + CAST(strftime('%m', placed_at) AS INTEGER)       AS m
    FROM orders WHERE status = 'DELIVERED'
),
first AS (
    SELECT customer_id, MIN(m) AS cohort_m FROM act GROUP BY customer_id
)
SELECT printf('%d-%02d', (f.cohort_m - 1) / 12, (f.cohort_m - 1) % 12 + 1)         AS cohort,
       COUNT(DISTINCT f.customer_id)                                              AS new_customers,
       COUNT(DISTINCT CASE WHEN a.m = f.cohort_m + 1 THEN a.customer_id END)      AS active_month_1,
       COUNT(DISTINCT CASE WHEN a.m = f.cohort_m + 2 THEN a.customer_id END)      AS active_month_2,
       ROUND(100.0 * COUNT(DISTINCT CASE WHEN a.m = f.cohort_m + 1 THEN a.customer_id END)
                   / COUNT(DISTINCT f.customer_id), 1)                            AS retention_m1_pct
FROM first f
JOIN act a ON a.customer_id = f.customer_id
GROUP BY f.cohort_m
ORDER BY f.cohort_m;


-- @id: Q15
-- @title: Delivery agent leaderboard
-- @question: Which delivery partners are the fastest and best rated?
-- @concepts: multi-JOIN, LEFT JOIN, RANK(), status-history pivot
WITH ride AS (
    SELECT order_id,
           (julianday(MAX(CASE WHEN status = 'DELIVERED' THEN changed_at END))
          - julianday(MAX(CASE WHEN status = 'OUT_FOR_DELIVERY' THEN changed_at END))) * 1440 AS ride_min
    FROM order_status_history
    GROUP BY order_id
)
SELECT RANK() OVER (ORDER BY COUNT(*) DESC)                  AS rnk,
       a.full_name                                           AS agent,
       a.vehicle,
       ar.name                                               AS home_area,
       COUNT(*)                                              AS deliveries,
       ROUND(AVG(rd.ride_min), 1)                            AS avg_ride_min,
       ROUND(100.0 * SUM(rd.ride_min <= 20) / COUNT(*), 1)   AS rides_under_20_min_pct,
       ROUND(AVG(rv.delivery_rating), 2)                     AS avg_delivery_rating
FROM orders o
JOIN delivery_agents a ON a.agent_id   = o.agent_id
JOIN areas          ar ON ar.area_id   = a.home_area_id
JOIN ride           rd ON rd.order_id  = o.order_id
LEFT JOIN reviews   rv ON rv.order_id  = o.order_id
WHERE o.status = 'DELIVERED'
GROUP BY a.agent_id
ORDER BY rnk
LIMIT 15;


-- @id: Q16
-- @title: Cancellations by restaurant and main reason
-- @question: Which restaurants cancel the most orders and why?
-- @concepts: conditional aggregation, correlated sub-query, HAVING
SELECT r.name                                                  AS restaurant,
       COUNT(*)                                                AS orders,
       SUM(o.status = 'CANCELLED')                             AS cancelled,
       ROUND(100.0 * SUM(o.status = 'CANCELLED') / COUNT(*), 1) AS cancel_pct,
       (SELECT h.note
          FROM order_status_history h
          JOIN orders o2 ON o2.order_id = h.order_id
         WHERE o2.restaurant_id = r.restaurant_id AND h.status = 'CANCELLED'
         GROUP BY h.note ORDER BY COUNT(*) DESC LIMIT 1)       AS top_reason
FROM orders o
JOIN restaurants r ON r.restaurant_id = o.restaurant_id
GROUP BY r.restaurant_id
HAVING SUM(o.status = 'CANCELLED') > 0
ORDER BY cancel_pct DESC
LIMIT 10;


-- @id: Q17
-- @title: Coupon effectiveness
-- @question: Do coupons increase basket size, and what do they cost us?
-- @concepts: LEFT JOIN via view, COALESCE, ratio metrics
SELECT COALESCE(coupon_code, 'No coupon')                            AS coupon,
       COUNT(*)                                                      AS orders,
       ROUND(AVG(subtotal), 0)                                       AS avg_basket,
       ROUND(AVG(discount_amount), 0)                                AS avg_discount,
       ROUND(SUM(discount_amount), 0)                                AS total_discount,
       ROUND(SUM(total), 0)                                          AS revenue,
       ROUND(100.0 * SUM(discount_amount) / SUM(subtotal), 1)        AS discount_pct_of_food
FROM v_order_summary
WHERE status = 'DELIVERED'
GROUP BY coupon_code
ORDER BY orders DESC;


-- @id: Q18
-- @title: Payment method mix and success rate
-- @question: How do customers pay, and which methods fail or get refunded?
-- @concepts: conditional aggregation, SUM() OVER () share
-- @chart: bar|method|payments
SELECT method,
       COUNT(*)                                                         AS payments,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)                AS share_pct,
       SUM(status = 'SUCCESS')                                          AS successful,
       SUM(status = 'FAILED')                                           AS failed,
       SUM(status = 'REFUNDED')                                         AS refunded,
       ROUND(100.0 * SUM(status = 'SUCCESS') / COUNT(*), 1)             AS success_pct,
       ROUND(SUM(CASE WHEN status = 'SUCCESS' THEN amount END), 0)      AS collected
FROM payments
GROUP BY method
ORDER BY payments DESC;


-- @id: Q19
-- @title: Order pipeline bottlenecks
-- @question: How long does an order wait at each stage of its journey?
-- @concepts: LAG() OVER (PARTITION BY order ORDER BY time), join to lookup table
WITH h AS (
    SELECT order_id, status, changed_at,
           LAG(status)     OVER (PARTITION BY order_id ORDER BY changed_at) AS prev_status,
           LAG(changed_at) OVER (PARTITION BY order_id ORDER BY changed_at) AS prev_at
    FROM order_status_history
)
SELECT h.prev_status || ' -> ' || h.status                             AS stage,
       COUNT(*)                                                       AS orders,
       ROUND(AVG((julianday(h.changed_at) - julianday(h.prev_at)) * 1440), 1) AS avg_min,
       ROUND(MAX((julianday(h.changed_at) - julianday(h.prev_at)) * 1440), 1) AS max_min
FROM h
JOIN order_statuses s ON s.status = h.status
WHERE h.prev_status IS NOT NULL AND h.status <> 'CANCELLED'
GROUP BY h.prev_status, h.status
ORDER BY MIN(s.seq);


-- @id: Q20
-- @title: Quality alert - low-rated restaurants
-- @question: Which restaurants (with enough reviews) have poor food ratings?
-- @concepts: GROUP BY ... HAVING with multiple conditions
SELECT r.name                                                     AS restaurant,
       COUNT(*)                                                   AS reviews,
       ROUND(AVG(rv.food_rating), 2)                              AS avg_food_rating,
       ROUND(AVG(rv.delivery_rating), 2)                          AS avg_delivery_rating,
       SUM(rv.food_rating <= 2)                                   AS bad_reviews,
       ROUND(100.0 * SUM(rv.food_rating <= 2) / COUNT(*), 1)      AS bad_review_pct
FROM reviews rv
JOIN orders      o ON o.order_id      = rv.order_id
JOIN restaurants r ON r.restaurant_id = o.restaurant_id
GROUP BY r.restaurant_id
HAVING COUNT(*) >= 30 AND AVG(rv.food_rating) < 3.75
ORDER BY avg_food_rating;


-- @id: Q21
-- @title: Churn risk - loyal customers who went quiet
-- @question: Which repeat customers have not ordered in the last 21 days?
-- @concepts: NOT EXISTS anti-join, scalar sub-query, date arithmetic
SELECT c.full_name                                                  AS customer,
       c.phone,
       COUNT(*)                                                     AS lifetime_orders,
       ROUND(SUM(t.total), 0)                                       AS lifetime_spend,
       date(MAX(o.placed_at))                                       AS last_order,
       CAST(julianday((SELECT MAX(placed_at) FROM orders))
          - julianday(MAX(o.placed_at)) AS INTEGER)                 AS days_inactive
FROM customers c
JOIN orders         o ON o.customer_id = c.customer_id AND o.status = 'DELIVERED'
JOIN v_order_totals t ON t.order_id    = o.order_id
WHERE NOT EXISTS (
        SELECT 1 FROM orders o2
         WHERE o2.customer_id = c.customer_id
           AND o2.placed_at >= datetime((SELECT MAX(placed_at) FROM orders), '-21 days'))
GROUP BY c.customer_id
HAVING COUNT(*) >= 5
ORDER BY lifetime_spend DESC
LIMIT 15;


-- @id: Q22
-- @title: Veg vs non-veg by area
-- @question: Which neighbourhoods order the most vegetarian food?
-- @concepts: 5-table JOIN, CASE inside SUM
SELECT ar.name                                                            AS area,
       SUM(CASE WHEN m.is_veg = 1 THEN oi.quantity ELSE 0 END)            AS veg_units,
       SUM(CASE WHEN m.is_veg = 0 THEN oi.quantity ELSE 0 END)            AS non_veg_units,
       ROUND(100.0 * SUM(CASE WHEN m.is_veg = 1 THEN oi.quantity ELSE 0 END)
                   / SUM(oi.quantity), 1)                                 AS veg_pct
FROM order_items oi
JOIN menu_items m  ON m.item_id     = oi.item_id
JOIN orders     o  ON o.order_id    = oi.order_id
JOIN addresses  ad ON ad.address_id = o.address_id
JOIN areas      ar ON ar.area_id    = ad.area_id
WHERE o.status = 'DELIVERED'
GROUP BY ar.area_id
ORDER BY veg_pct DESC;


-- @id: Q23
-- @title: Dishes frequently ordered together
-- @question: Which pairs of dishes are bought together most (for combo offers)?
-- @concepts: SELF JOIN on order_items (market-basket analysis)
SELECT r.name          AS restaurant,
       m1.name         AS dish_a,
       m2.name         AS dish_b,
       COUNT(*)        AS times_together
FROM order_items a
JOIN order_items b  ON b.order_id = a.order_id AND a.item_id < b.item_id
JOIN menu_items  m1 ON m1.item_id = a.item_id
JOIN menu_items  m2 ON m2.item_id = b.item_id
JOIN restaurants r  ON r.restaurant_id = m1.restaurant_id
GROUP BY a.item_id, b.item_id
ORDER BY times_together DESC
LIMIT 15;


-- @id: Q24
-- @title: Hour-by-hour profile of the busiest day
-- @question: On our single busiest day, how did orders build up hour by hour (zero hours included)?
-- @concepts: RECURSIVE CTE to generate hours, LEFT JOIN, running total
WITH RECURSIVE hours(h) AS (
    SELECT 0 UNION ALL SELECT h + 1 FROM hours WHERE h < 23
),
busiest AS (
    SELECT order_date FROM v_order_summary
    GROUP BY order_date ORDER BY COUNT(*) DESC LIMIT 1
),
per_hour AS (
    SELECT order_hour, COUNT(*) AS orders
    FROM v_order_summary
    WHERE order_date = (SELECT order_date FROM busiest)
    GROUP BY order_hour
)
SELECT (SELECT order_date FROM busiest)                     AS day,
       printf('%02d:00', hours.h)                          AS hour,
       COALESCE(p.orders, 0)                               AS orders,
       SUM(COALESCE(p.orders, 0)) OVER (ORDER BY hours.h)  AS cumulative_orders
FROM hours
LEFT JOIN per_hour p ON p.order_hour = hours.h
ORDER BY hours.h;
