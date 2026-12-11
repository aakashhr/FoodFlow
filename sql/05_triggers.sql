-- =====================================================================
--  FoodFlow  |  File 05: Triggers (business rules inside the database)
--  Loaded AFTER the historical seed data, so they guard all live
--  operations made by the web app.
-- =====================================================================

DROP TRIGGER IF EXISTS trg_orders_address_owner;
DROP TRIGGER IF EXISTS trg_orders_log_insert;
DROP TRIGGER IF EXISTS trg_orders_valid_transition;
DROP TRIGGER IF EXISTS trg_orders_agent_required;
DROP TRIGGER IF EXISTS trg_orders_log_status;
DROP TRIGGER IF EXISTS trg_orders_delivered;
DROP TRIGGER IF EXISTS trg_orders_cancelled;
DROP TRIGGER IF EXISTS trg_order_items_same_restaurant;
DROP TRIGGER IF EXISTS trg_order_items_locked;
DROP TRIGGER IF EXISTS trg_reviews_only_delivered;

-- R1. An order can only be delivered to an address of the same customer
CREATE TRIGGER trg_orders_address_owner
BEFORE INSERT ON orders
WHEN NOT EXISTS (SELECT 1 FROM addresses
                  WHERE address_id = NEW.address_id
                    AND customer_id = NEW.customer_id)
BEGIN
    SELECT RAISE(ABORT, 'Address does not belong to this customer');
END;

-- R2. Every new order starts its tracking timeline automatically
CREATE TRIGGER trg_orders_log_insert
AFTER INSERT ON orders
BEGIN
    INSERT INTO order_status_history (order_id, status, changed_at, note)
    VALUES (NEW.order_id, NEW.status, NEW.placed_at, 'Order received');
END;

-- R3. Status can only move along order_status_flow (state machine)
CREATE TRIGGER trg_orders_valid_transition
BEFORE UPDATE OF status ON orders
WHEN NEW.status <> OLD.status
 AND NOT EXISTS (SELECT 1 FROM order_status_flow
                  WHERE from_status = OLD.status AND to_status = NEW.status)
BEGIN
    SELECT RAISE(ABORT, 'Invalid status transition');
END;

-- R4. Nobody can go out for delivery without an agent
CREATE TRIGGER trg_orders_agent_required
BEFORE UPDATE OF status ON orders
WHEN NEW.status = 'OUT_FOR_DELIVERY' AND NEW.agent_id IS NULL
BEGIN
    SELECT RAISE(ABORT, 'Assign a delivery agent first');
END;

-- R5. Every status change is written to the tracking timeline
CREATE TRIGGER trg_orders_log_status
AFTER UPDATE OF status ON orders
WHEN NEW.status <> OLD.status
BEGIN
    INSERT INTO order_status_history (order_id, status, changed_at)
    VALUES (NEW.order_id, NEW.status, datetime('now','localtime'));
END;

-- R6. On delivery: stamp delivered_at and collect cash-on-delivery
CREATE TRIGGER trg_orders_delivered
AFTER UPDATE OF status ON orders
WHEN NEW.status = 'DELIVERED' AND OLD.status <> 'DELIVERED'
BEGIN
    UPDATE orders SET delivered_at = datetime('now','localtime')
     WHERE order_id = NEW.order_id;
    UPDATE payments SET status = 'SUCCESS', paid_at = datetime('now','localtime')
     WHERE order_id = NEW.order_id AND method = 'COD' AND status = 'PENDING';
END;

-- R7. On cancellation: refund online payments, void unpaid COD
CREATE TRIGGER trg_orders_cancelled
AFTER UPDATE OF status ON orders
WHEN NEW.status = 'CANCELLED' AND OLD.status <> 'CANCELLED'
BEGIN
    UPDATE payments
       SET status = CASE WHEN status = 'SUCCESS' THEN 'REFUNDED' ELSE 'VOID' END
     WHERE order_id = NEW.order_id;
END;

-- R8. Items in an order must come from that order's restaurant and be available
CREATE TRIGGER trg_order_items_same_restaurant
BEFORE INSERT ON order_items
WHEN NOT EXISTS (SELECT 1 FROM menu_items m
                   JOIN orders o ON o.restaurant_id = m.restaurant_id
                  WHERE m.item_id = NEW.item_id
                    AND o.order_id = NEW.order_id
                    AND m.is_available = 1)
BEGIN
    SELECT RAISE(ABORT, 'Item is not available from this restaurant');
END;

-- R9. Once the kitchen starts, the basket is locked
CREATE TRIGGER trg_order_items_locked
BEFORE INSERT ON order_items
WHEN (SELECT status FROM orders WHERE order_id = NEW.order_id) <> 'PLACED'
BEGIN
    SELECT RAISE(ABORT, 'Order can no longer be modified');
END;

-- R10. Only delivered orders can be reviewed
CREATE TRIGGER trg_reviews_only_delivered
BEFORE INSERT ON reviews
WHEN (SELECT status FROM orders WHERE order_id = NEW.order_id) <> 'DELIVERED'
BEGIN
    SELECT RAISE(ABORT, 'Only delivered orders can be reviewed');
END;
