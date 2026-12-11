-- =====================================================================
--  FoodFlow - Online Food Delivery Database
--  File 01: Schema (tables, keys, constraints)   |  Normalised to 3NF
--  Engine : SQLite 3.25+ (window functions)  - runs in VS Code
-- =====================================================================
--  Order flow modelled:
--    Customer -> places Order (from one Restaurant, to one Address)
--    Order    -> contains Order_Items (Menu_Items at the price paid)
--    Order    -> moves through Order_Statuses (logged in history)
--    Order    -> picked up by a Delivery_Agent, paid by a Payment,
--               optionally discounted by a Coupon, rated by a Review
-- =====================================================================

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS reviews;
DROP TABLE IF EXISTS payments;
DROP TABLE IF EXISTS order_status_history;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS order_status_flow;
DROP TABLE IF EXISTS order_statuses;
DROP TABLE IF EXISTS coupons;
DROP TABLE IF EXISTS delivery_agents;
DROP TABLE IF EXISTS menu_items;
DROP TABLE IF EXISTS menu_categories;
DROP TABLE IF EXISTS restaurant_cuisines;
DROP TABLE IF EXISTS restaurants;
DROP TABLE IF EXISTS cuisines;
DROP TABLE IF EXISTS addresses;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS areas;

-- ---------------------------------------------------------------------
-- 1. AREAS  (city and pincode depend on the area, so they live here,
--            not in addresses/restaurants -> removes transitive dependency)
-- ---------------------------------------------------------------------
CREATE TABLE areas (
    area_id   INTEGER PRIMARY KEY,
    name      TEXT    NOT NULL,
    city      TEXT    NOT NULL DEFAULT 'Bengaluru',
    pincode   TEXT    NOT NULL CHECK (length(pincode) = 6),
    UNIQUE (name, city)
);

-- ---------------------------------------------------------------------
-- 2. CUSTOMERS
-- ---------------------------------------------------------------------
CREATE TABLE customers (
    customer_id  INTEGER PRIMARY KEY,
    full_name    TEXT NOT NULL,
    email        TEXT NOT NULL UNIQUE CHECK (email LIKE '%_@_%._%'),
    phone        TEXT NOT NULL UNIQUE CHECK (length(phone) = 10),
    created_at   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- ---------------------------------------------------------------------
-- 3. ADDRESSES  (a customer can save many addresses)
-- ---------------------------------------------------------------------
CREATE TABLE addresses (
    address_id   INTEGER PRIMARY KEY,
    customer_id  INTEGER NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    label        TEXT    NOT NULL CHECK (label IN ('Home','Work','Other')),
    line1        TEXT    NOT NULL,
    area_id      INTEGER NOT NULL REFERENCES areas(area_id),
    is_default   INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0,1))
);

-- ---------------------------------------------------------------------
-- 4. CUISINES and RESTAURANTS  (M:N via restaurant_cuisines)
-- ---------------------------------------------------------------------
CREATE TABLE cuisines (
    cuisine_id  INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE
);

CREATE TABLE restaurants (
    restaurant_id     INTEGER PRIMARY KEY,
    name              TEXT    NOT NULL,
    area_id           INTEGER NOT NULL REFERENCES areas(area_id),
    address_line      TEXT    NOT NULL,
    phone             TEXT    NOT NULL UNIQUE,
    opens_at          TEXT    NOT NULL CHECK (opens_at  GLOB '[0-2][0-9]:[0-5][0-9]'),
    closes_at         TEXT    NOT NULL CHECK (closes_at GLOB '[0-2][0-9]:[0-5][0-9]'),
    avg_prep_minutes  INTEGER NOT NULL CHECK (avg_prep_minutes BETWEEN 5 AND 90),
    cost_for_two      INTEGER NOT NULL CHECK (cost_for_two > 0),
    is_active         INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    created_at        TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE restaurant_cuisines (
    restaurant_id  INTEGER NOT NULL REFERENCES restaurants(restaurant_id) ON DELETE CASCADE,
    cuisine_id     INTEGER NOT NULL REFERENCES cuisines(cuisine_id),
    is_primary     INTEGER NOT NULL DEFAULT 0 CHECK (is_primary IN (0,1)),
    PRIMARY KEY (restaurant_id, cuisine_id)
);

-- ---------------------------------------------------------------------
-- 5. MENU
-- ---------------------------------------------------------------------
CREATE TABLE menu_categories (
    category_id  INTEGER PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE,
    sort_order   INTEGER NOT NULL
);

CREATE TABLE menu_items (
    item_id        INTEGER PRIMARY KEY,
    restaurant_id  INTEGER NOT NULL REFERENCES restaurants(restaurant_id) ON DELETE CASCADE,
    category_id    INTEGER NOT NULL REFERENCES menu_categories(category_id),
    name           TEXT    NOT NULL,
    description    TEXT,
    price          REAL    NOT NULL CHECK (price > 0),
    is_veg         INTEGER NOT NULL CHECK (is_veg IN (0,1)),
    is_available   INTEGER NOT NULL DEFAULT 1 CHECK (is_available IN (0,1)),
    UNIQUE (restaurant_id, name)
);

-- ---------------------------------------------------------------------
-- 6. DELIVERY AGENTS
-- ---------------------------------------------------------------------
CREATE TABLE delivery_agents (
    agent_id      INTEGER PRIMARY KEY,
    full_name     TEXT    NOT NULL,
    phone         TEXT    NOT NULL UNIQUE CHECK (length(phone) = 10),
    vehicle       TEXT    NOT NULL CHECK (vehicle IN ('Bike','Scooter','EV','Bicycle')),
    home_area_id  INTEGER NOT NULL REFERENCES areas(area_id),
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    joined_on     TEXT    NOT NULL
);

-- ---------------------------------------------------------------------
-- 7. COUPONS
-- ---------------------------------------------------------------------
CREATE TABLE coupons (
    coupon_id        INTEGER PRIMARY KEY,
    code             TEXT    NOT NULL UNIQUE,
    description      TEXT    NOT NULL,
    discount_pct     INTEGER NOT NULL CHECK (discount_pct BETWEEN 1 AND 90),
    max_discount     REAL    NOT NULL CHECK (max_discount > 0),
    min_order_value  REAL    NOT NULL DEFAULT 0 CHECK (min_order_value >= 0),
    weekdays         TEXT,            -- e.g. '06' = Sun & Sat only (strftime %w); NULL = every day
    first_order_only INTEGER NOT NULL DEFAULT 0 CHECK (first_order_only IN (0,1)),
    valid_from       TEXT    NOT NULL,
    valid_to         TEXT    NOT NULL,
    is_active        INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    CHECK (valid_to >= valid_from)
);

-- ---------------------------------------------------------------------
-- 8. ORDER STATUS lookup + allowed transitions (state machine as data)
-- ---------------------------------------------------------------------
CREATE TABLE order_statuses (
    status  TEXT    PRIMARY KEY,
    seq     INTEGER NOT NULL UNIQUE,
    label   TEXT    NOT NULL
);

CREATE TABLE order_status_flow (
    from_status  TEXT NOT NULL REFERENCES order_statuses(status),
    to_status    TEXT NOT NULL REFERENCES order_statuses(status),
    PRIMARY KEY (from_status, to_status)
);

-- ---------------------------------------------------------------------
-- 9. ORDERS  (totals are NOT stored - they are derived in v_order_totals,
--             so there is no transitive dependency on order_items)
-- ---------------------------------------------------------------------
CREATE TABLE orders (
    order_id              INTEGER PRIMARY KEY,
    customer_id           INTEGER NOT NULL REFERENCES customers(customer_id),
    restaurant_id         INTEGER NOT NULL REFERENCES restaurants(restaurant_id),
    address_id            INTEGER NOT NULL REFERENCES addresses(address_id),
    agent_id              INTEGER          REFERENCES delivery_agents(agent_id),
    coupon_id             INTEGER          REFERENCES coupons(coupon_id),
    status                TEXT    NOT NULL DEFAULT 'PLACED' REFERENCES order_statuses(status),
    placed_at             TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
    delivered_at          TEXT,
    delivery_fee          REAL    NOT NULL DEFAULT 0 CHECK (delivery_fee >= 0),
    discount_amount       REAL    NOT NULL DEFAULT 0 CHECK (discount_amount >= 0),
    special_instructions  TEXT,
    CHECK (delivered_at IS NULL OR delivered_at >= placed_at),
    CHECK (coupon_id IS NOT NULL OR discount_amount = 0)
);

-- unit_price is the price PAID at order time (menu prices change later),
-- so it depends on the full key (order_id, item_id) -> still 3NF.
CREATE TABLE order_items (
    order_id    INTEGER NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    item_id     INTEGER NOT NULL REFERENCES menu_items(item_id),
    quantity    INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 20),
    unit_price  REAL    NOT NULL CHECK (unit_price > 0),
    PRIMARY KEY (order_id, item_id)
);

CREATE TABLE order_status_history (
    history_id  INTEGER PRIMARY KEY,
    order_id    INTEGER NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    status      TEXT    NOT NULL REFERENCES order_statuses(status),
    changed_at  TEXT    NOT NULL,
    note        TEXT,
    UNIQUE (order_id, status)
);

-- ---------------------------------------------------------------------
-- 10. PAYMENTS (1:1 with orders) and REVIEWS (0..1 per order)
-- ---------------------------------------------------------------------
CREATE TABLE payments (
    payment_id  INTEGER PRIMARY KEY,
    order_id    INTEGER NOT NULL UNIQUE REFERENCES orders(order_id) ON DELETE CASCADE,
    method      TEXT    NOT NULL CHECK (method IN ('UPI','Card','COD','Wallet')),
    amount      REAL    NOT NULL CHECK (amount >= 0),
    status      TEXT    NOT NULL CHECK (status IN ('PENDING','SUCCESS','FAILED','REFUNDED','VOID')),
    paid_at     TEXT,
    txn_ref     TEXT UNIQUE
);

CREATE TABLE reviews (
    review_id        INTEGER PRIMARY KEY,
    order_id         INTEGER NOT NULL UNIQUE REFERENCES orders(order_id) ON DELETE CASCADE,
    food_rating      INTEGER NOT NULL CHECK (food_rating BETWEEN 1 AND 5),
    delivery_rating  INTEGER NOT NULL CHECK (delivery_rating BETWEEN 1 AND 5),
    comment          TEXT,
    created_at       TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);

-- ---------------------------------------------------------------------
-- Reference data that the state machine needs
-- ---------------------------------------------------------------------
INSERT INTO order_statuses (status, seq, label) VALUES
 ('PLACED',           1, 'Order placed'),
 ('CONFIRMED',        2, 'Restaurant confirmed'),
 ('PREPARING',        3, 'Food is being prepared'),
 ('OUT_FOR_DELIVERY', 4, 'Out for delivery'),
 ('DELIVERED',        5, 'Delivered'),
 ('CANCELLED',        9, 'Cancelled');

INSERT INTO order_status_flow (from_status, to_status) VALUES
 ('PLACED',           'CONFIRMED'),
 ('PLACED',           'CANCELLED'),
 ('CONFIRMED',        'PREPARING'),
 ('CONFIRMED',        'CANCELLED'),
 ('PREPARING',        'OUT_FOR_DELIVERY'),
 ('OUT_FOR_DELIVERY', 'DELIVERED');
