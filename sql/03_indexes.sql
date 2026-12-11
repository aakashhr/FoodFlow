-- =====================================================================
--  FoodFlow  |  File 03: Indexes
--  Each index is chosen for a real access path used by the app or the
--  analysis queries (see scripts/index_benchmark.py for measurements).
-- =====================================================================

-- Foreign-key lookups (SQLite does NOT index FKs automatically)
CREATE INDEX IF NOT EXISTS idx_addresses_customer    ON addresses(customer_id);
CREATE INDEX IF NOT EXISTS idx_restaurants_area      ON restaurants(area_id);
CREATE INDEX IF NOT EXISTS idx_menu_items_restaurant ON menu_items(restaurant_id, category_id);
CREATE INDEX IF NOT EXISTS idx_order_items_item      ON order_items(item_id);
CREATE INDEX IF NOT EXISTS idx_rc_cuisine            ON restaurant_cuisines(cuisine_id);

-- "My orders" page: orders of one customer, newest first
CREATE INDEX IF NOT EXISTS idx_orders_customer_time   ON orders(customer_id, placed_at DESC);
-- Restaurant reports: orders of one restaurant over time
CREATE INDEX IF NOT EXISTS idx_orders_restaurant_time ON orders(restaurant_id, placed_at);
-- Time-series analytics (peak hours, daily revenue)
CREATE INDEX IF NOT EXISTS idx_orders_placed_at       ON orders(placed_at);
-- Agent leaderboard
CREATE INDEX IF NOT EXISTS idx_orders_agent           ON orders(agent_id);

-- Partial index: the live admin board only ever looks at ACTIVE orders,
-- which are a tiny fraction of the table.
CREATE INDEX IF NOT EXISTS idx_orders_active
    ON orders(status, placed_at)
    WHERE status NOT IN ('DELIVERED','CANCELLED');

-- Tracking page: timeline of one order
CREATE INDEX IF NOT EXISTS idx_history_order ON order_status_history(order_id, changed_at);
