-- =====================================================================
--  FoodFlow  |  File 04: Views
--  Derived values (totals, ratings, delivery time) are computed here
--  instead of being stored, which keeps the base tables in 3NF.
-- =====================================================================

DROP VIEW IF EXISTS v_order_totals;
DROP VIEW IF EXISTS v_order_summary;
DROP VIEW IF EXISTS v_restaurant_stats;
DROP VIEW IF EXISTS v_active_orders;
DROP VIEW IF EXISTS v_agent_status;
DROP VIEW IF EXISTS v_menu_full;

-- Bill of every order. GST = 5% on food after discount.
CREATE VIEW v_order_totals AS
WITH lines AS (
    SELECT order_id,
           SUM(quantity * unit_price) AS subtotal,
           SUM(quantity)              AS item_count
    FROM order_items
    GROUP BY order_id
)
SELECT o.order_id,
       l.item_count,
       ROUND(l.subtotal, 2)                                            AS subtotal,
       o.discount_amount,
       ROUND((l.subtotal - o.discount_amount) * 0.05, 2)               AS tax,
       o.delivery_fee,
       ROUND(l.subtotal - o.discount_amount
             + ROUND((l.subtotal - o.discount_amount) * 0.05, 2)
             + o.delivery_fee, 2)                                      AS total
FROM orders o
JOIN lines  l ON l.order_id = o.order_id;

-- One wide, report-friendly row per order
CREATE VIEW v_order_summary AS
SELECT o.order_id,
       o.placed_at,
       o.delivered_at,
       o.status,
       c.customer_id,
       c.full_name                         AS customer_name,
       r.restaurant_id,
       r.name                              AS restaurant_name,
       ra.name                             AS restaurant_area,
       ca.name                             AS delivery_area,
       a.agent_id,
       a.full_name                         AS agent_name,
       cp.code                             AS coupon_code,
       t.item_count, t.subtotal, t.discount_amount, t.tax, t.delivery_fee, t.total,
       p.method                            AS payment_method,
       p.status                            AS payment_status,
       CASE WHEN o.delivered_at IS NOT NULL
            THEN ROUND((julianday(o.delivered_at) - julianday(o.placed_at)) * 1440, 1)
       END                                 AS delivery_minutes,
       CAST(strftime('%H', o.placed_at) AS INTEGER) AS order_hour,
       date(o.placed_at)                   AS order_date
FROM orders o
JOIN customers       c  ON c.customer_id   = o.customer_id
JOIN restaurants     r  ON r.restaurant_id = o.restaurant_id
JOIN areas           ra ON ra.area_id      = r.area_id
JOIN addresses       ad ON ad.address_id   = o.address_id
JOIN areas           ca ON ca.area_id      = ad.area_id
JOIN v_order_totals  t  ON t.order_id      = o.order_id
LEFT JOIN delivery_agents a  ON a.agent_id  = o.agent_id
LEFT JOIN coupons         cp ON cp.coupon_id = o.coupon_id
LEFT JOIN payments        p  ON p.order_id   = o.order_id;

-- Restaurant scorecard used by the home page and analytics
CREATE VIEW v_restaurant_stats AS
SELECT r.restaurant_id,
       r.name,
       ar.name                                         AS area,
       (SELECT cu.name FROM restaurant_cuisines rc
          JOIN cuisines cu ON cu.cuisine_id = rc.cuisine_id
         WHERE rc.restaurant_id = r.restaurant_id AND rc.is_primary = 1) AS primary_cuisine,
       (SELECT group_concat(cu.name, ', ') FROM restaurant_cuisines rc
          JOIN cuisines cu ON cu.cuisine_id = rc.cuisine_id
         WHERE rc.restaurant_id = r.restaurant_id)                       AS cuisines,
       r.opens_at, r.closes_at, r.avg_prep_minutes, r.cost_for_two, r.is_active,
       COUNT(s.order_id)                                                 AS total_orders,
       SUM(s.status = 'DELIVERED')                                       AS delivered_orders,
       ROUND(COALESCE(SUM(CASE WHEN s.status = 'DELIVERED' THEN s.total END), 0), 2) AS revenue,
       ROUND(AVG(s.delivery_minutes), 1)                                 AS avg_delivery_minutes,
       ROUND(100.0 * SUM(s.status = 'CANCELLED') / NULLIF(COUNT(s.order_id), 0), 1) AS cancel_rate_pct,
       (SELECT ROUND(AVG(rv.food_rating), 2) FROM reviews rv
          JOIN orders o2 ON o2.order_id = rv.order_id
         WHERE o2.restaurant_id = r.restaurant_id)                       AS avg_rating,
       (SELECT COUNT(*) FROM reviews rv
          JOIN orders o2 ON o2.order_id = rv.order_id
         WHERE o2.restaurant_id = r.restaurant_id)                       AS review_count
FROM restaurants r
JOIN areas ar ON ar.area_id = r.area_id
LEFT JOIN v_order_summary s ON s.restaurant_id = r.restaurant_id
GROUP BY r.restaurant_id;

-- Live board: everything not yet finished
CREATE VIEW v_active_orders AS
SELECT s.*,
       ROUND((julianday('now','localtime') - julianday(s.placed_at)) * 1440, 0) AS minutes_since_placed
FROM v_order_summary s
WHERE s.status NOT IN ('DELIVERED','CANCELLED');

-- Which agents are free right now
CREATE VIEW v_agent_status AS
SELECT a.agent_id, a.full_name, a.vehicle, ar.name AS home_area, a.is_active,
       (SELECT COUNT(*) FROM orders o
         WHERE o.agent_id = a.agent_id AND o.status = 'OUT_FOR_DELIVERY') AS on_delivery
FROM delivery_agents a
JOIN areas ar ON ar.area_id = a.home_area_id;

CREATE VIEW v_menu_full AS
SELECT m.item_id, m.restaurant_id, r.name AS restaurant_name,
       mc.name AS category, mc.sort_order, m.name, m.description,
       m.price, m.is_veg, m.is_available
FROM menu_items m
JOIN restaurants     r  ON r.restaurant_id = m.restaurant_id
JOIN menu_categories mc ON mc.category_id  = m.category_id;
