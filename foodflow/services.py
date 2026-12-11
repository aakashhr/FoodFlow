"""Business logic of FoodFlow. Every function takes an open sqlite3 connection.

All writes run inside a transaction (``with conn:``) so an error in any step
rolls the whole operation back. Rules that must never be broken (valid status
flow, items from the right restaurant, ...) are also enforced by triggers in
sql/05_triggers.sql, so the database protects itself even from buggy code.
"""
import sqlite3
from datetime import datetime, timedelta

from . import rules


class ServiceError(ValueError):
    """A business-rule violation that should be shown to the user."""


def now() -> datetime:
    return datetime.now().replace(microsecond=0)


def ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _rows(cur):
    return [dict(r) for r in cur.fetchall()]


def _one(cur):
    r = cur.fetchone()
    return dict(r) if r else None


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------
SORTS = {
    "popular": "total_orders DESC",
    "rating": "avg_rating DESC",
    "fastest": "avg_delivery_minutes ASC",
    "cost_low": "cost_for_two ASC",
    "cost_high": "cost_for_two DESC",
}


def list_restaurants(conn, q=None, cuisine_id=None, area_id=None, sort="popular", when=None):
    when = when or now()
    sql = """SELECT s.*, r.area_id FROM v_restaurant_stats s
             JOIN restaurants r ON r.restaurant_id = s.restaurant_id
             WHERE s.is_active = 1"""
    params = []
    if q:
        sql += """ AND (s.name LIKE ? OR s.cuisines LIKE ? OR EXISTS (
                     SELECT 1 FROM menu_items m WHERE m.restaurant_id = s.restaurant_id AND m.name LIKE ?))"""
        params += [f"%{q}%"] * 3
    if cuisine_id:
        sql += " AND EXISTS (SELECT 1 FROM restaurant_cuisines rc WHERE rc.restaurant_id = s.restaurant_id AND rc.cuisine_id = ?)"
        params.append(cuisine_id)
    if area_id:
        sql += " AND r.area_id = ?"
        params.append(area_id)
    sql += " ORDER BY " + SORTS.get(sort, SORTS["popular"])
    rows = _rows(conn.execute(sql, params))
    for r in rows:
        r["is_open"] = rules.is_open(r["opens_at"], r["closes_at"], when)
    rows.sort(key=lambda r: not r["is_open"])  # open restaurants first, stable sort keeps order
    return rows


def get_restaurant(conn, restaurant_id, when=None):
    r = _one(conn.execute("""SELECT s.*, r.area_id, r.address_line, r.phone FROM v_restaurant_stats s
                             JOIN restaurants r ON r.restaurant_id = s.restaurant_id
                             WHERE s.restaurant_id = ?""", (restaurant_id,)))
    if not r:
        return None
    r["is_open"] = rules.is_open(r["opens_at"], r["closes_at"], when or now())
    return r


def get_menu(conn, restaurant_id):
    items = _rows(conn.execute("""
        SELECT m.*, COALESCE(p.sold, 0) AS sold
        FROM v_menu_full m
        LEFT JOIN (SELECT item_id, SUM(quantity) AS sold FROM order_items GROUP BY item_id) p
               ON p.item_id = m.item_id
        WHERE m.restaurant_id = ?
        ORDER BY m.sort_order, sold DESC""", (restaurant_id,)))
    if items:
        cutoff = sorted((i["sold"] for i in items), reverse=True)[min(2, len(items) - 1)]
        for i in items:
            i["bestseller"] = i["sold"] >= cutoff and i["sold"] > 0
    groups = {}
    for it in items:
        groups.setdefault(it["category"], []).append(it)
    return groups


def lookups(conn):
    return {
        "cuisines": _rows(conn.execute("SELECT * FROM cuisines ORDER BY name")),
        "areas": _rows(conn.execute("SELECT * FROM areas ORDER BY name")),
    }


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------
def get_customer(conn, customer_id):
    return _one(conn.execute("SELECT * FROM customers WHERE customer_id = ?", (customer_id,)))


def customer_addresses(conn, customer_id):
    return _rows(conn.execute("""SELECT a.*, ar.name AS area, ar.pincode FROM addresses a
                                 JOIN areas ar ON ar.area_id = a.area_id
                                 WHERE a.customer_id = ? ORDER BY a.is_default DESC, a.address_id""",
                              (customer_id,)))


def demo_customers(conn, limit=8):
    return _rows(conn.execute("""SELECT c.customer_id, c.full_name, c.phone, COUNT(o.order_id) AS orders
                                 FROM customers c LEFT JOIN orders o ON o.customer_id = c.customer_id
                                 GROUP BY c.customer_id ORDER BY orders DESC LIMIT ?""", (limit,)))


def find_customer(conn, phone_or_email):
    v = (phone_or_email or "").strip().lower()
    return _one(conn.execute("SELECT * FROM customers WHERE phone = ? OR lower(email) = ?", (v, v)))


def register_customer(conn, full_name, email, phone, line1, area_id, label="Home"):
    if not full_name or not email or not phone or not line1 or not area_id:
        raise ServiceError("All fields are required")
    try:
        with conn:
            cur = conn.execute("INSERT INTO customers (full_name, email, phone, created_at) VALUES (?,?,?,?)",
                               (full_name.strip(), email.strip().lower(), phone.strip(), ts(now())))
            cid = cur.lastrowid
            conn.execute("INSERT INTO addresses (customer_id, label, line1, area_id, is_default) VALUES (?,?,?,?,1)",
                         (cid, label, line1.strip(), int(area_id)))
        return cid
    except sqlite3.IntegrityError as e:
        msg = str(e)
        if "email" in msg:
            raise ServiceError("This email is already registered (or is not valid)") from e
        if "phone" in msg:
            raise ServiceError("Phone must be 10 digits and not already registered") from e
        raise ServiceError(msg) from e


def add_address(conn, customer_id, label, line1, area_id):
    with conn:
        cur = conn.execute("INSERT INTO addresses (customer_id, label, line1, area_id, is_default) VALUES (?,?,?,?,0)",
                           (customer_id, label, line1, int(area_id)))
    return cur.lastrowid


# ---------------------------------------------------------------------------
# Pricing
# ---------------------------------------------------------------------------
def validate_coupon(conn, code, subtotal, customer_id, when=None):
    when = when or now()
    c = _one(conn.execute("SELECT * FROM coupons WHERE upper(code) = upper(?) AND is_active = 1", (code.strip(),)))
    if not c:
        raise ServiceError("Invalid coupon code")
    day = when.strftime("%Y-%m-%d")
    if not (c["valid_from"] <= day <= c["valid_to"]):
        raise ServiceError(f"{c['code']} has expired")
    if c["weekdays"] and when.strftime("%w") not in c["weekdays"]:
        raise ServiceError(f"{c['code']} is valid on weekends only")
    if subtotal < c["min_order_value"]:
        raise ServiceError(f"Add items worth Rs {c['min_order_value'] - subtotal:.0f} more to use {c['code']}")
    if c["first_order_only"]:
        n = conn.execute("SELECT COUNT(*) FROM orders WHERE customer_id = ? AND status <> 'CANCELLED'",
                         (customer_id,)).fetchone()[0]
        if n:
            raise ServiceError(f"{c['code']} is only for your first order")
    return c, rules.coupon_discount(subtotal, c["discount_pct"], c["max_discount"])


def quote(conn, customer_id, restaurant_id, address_id, items, coupon_code=None, when=None):
    """Price a basket exactly the way v_order_totals will compute it."""
    if not items:
        raise ServiceError("Your cart is empty")
    ids = [int(i["item_id"]) for i in items]
    qty = {int(i["item_id"]): int(i["qty"]) for i in items}
    menu = {r["item_id"]: dict(r) for r in conn.execute(
        f"SELECT * FROM menu_items WHERE item_id IN ({','.join('?' * len(ids))})", ids)}
    lines = []
    for iid in ids:
        m = menu.get(iid)
        if not m or m["restaurant_id"] != int(restaurant_id):
            raise ServiceError("Cart contains an item from another restaurant")
        if not m["is_available"]:
            raise ServiceError(f"{m['name']} is currently unavailable")
        if not 1 <= qty[iid] <= 20:
            raise ServiceError("Quantity must be between 1 and 20")
        lines.append({"item_id": iid, "name": m["name"], "qty": qty[iid], "price": m["price"],
                      "amount": m["price"] * qty[iid], "is_veg": m["is_veg"]})
    subtotal = sum(l["amount"] for l in lines)

    addr = _one(conn.execute("SELECT * FROM addresses WHERE address_id = ? AND customer_id = ?",
                             (address_id, customer_id)))
    if not addr:
        raise ServiceError("Please choose one of your delivery addresses")
    rest_area = conn.execute("SELECT area_id FROM restaurants WHERE restaurant_id = ?",
                             (restaurant_id,)).fetchone()[0]
    fee = rules.delivery_fee(subtotal, addr["area_id"] == rest_area)

    coupon, discount, coupon_error = None, 0, None
    if coupon_code:
        try:
            coupon, discount = validate_coupon(conn, coupon_code, subtotal, customer_id, when)
        except ServiceError as e:
            coupon_error = str(e)
    tax = round((subtotal - discount) * rules.GST_RATE + 1e-9, 2)
    total = round(subtotal - discount + tax + fee, 2)
    return {"lines": lines, "subtotal": subtotal, "discount": discount, "tax": tax, "delivery_fee": fee,
            "total": total, "coupon": coupon["code"] if coupon else None, "coupon_id": coupon["coupon_id"] if coupon else None,
            "coupon_error": coupon_error, "free_delivery_gap": max(0, rules.FREE_DELIVERY_ABOVE - subtotal)}


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------
def place_order(conn, customer_id, restaurant_id, address_id, items, payment_method,
                coupon_code=None, instructions=None, when=None, check_open=True):
    when = when or now()
    rest = get_restaurant(conn, restaurant_id, when)
    if not rest:
        raise ServiceError("Restaurant not found")
    if check_open and not rest["is_open"]:
        raise ServiceError(f"{rest['name']} is closed now (opens {rest['opens_at']})")
    if payment_method not in rules.PAYMENT_METHODS:
        raise ServiceError("Choose a payment method")
    q = quote(conn, customer_id, restaurant_id, address_id, items, coupon_code, when)
    if coupon_code and q["coupon_error"]:
        raise ServiceError(q["coupon_error"])
    try:
        with conn:  # one transaction: order + items + payment
            cur = conn.execute(
                """INSERT INTO orders (customer_id, restaurant_id, address_id, coupon_id, status, placed_at,
                                       delivery_fee, discount_amount, special_instructions)
                   VALUES (?, ?, ?, ?, 'PLACED', ?, ?, ?, ?)""",
                (customer_id, restaurant_id, address_id, q["coupon_id"], ts(when), q["delivery_fee"],
                 q["discount"], (instructions or "").strip() or None))
            oid = cur.lastrowid
            conn.executemany(
                """INSERT INTO order_items (order_id, item_id, quantity, unit_price)
                   SELECT ?, item_id, ?, price FROM menu_items WHERE item_id = ?""",
                [(oid, l["qty"], l["item_id"]) for l in q["lines"]])
            online = payment_method != "COD"
            conn.execute(
                """INSERT INTO payments (order_id, method, amount, status, paid_at, txn_ref)
                   SELECT ?, ?, total, ?, ?, ? FROM v_order_totals WHERE order_id = ?""",
                (oid, payment_method, "SUCCESS" if online else "PENDING", ts(when) if online else None,
                 f"TXN{when.strftime('%y%m%d')}{oid:07d}" if online else None, oid))
        return oid
    except sqlite3.IntegrityError as e:
        raise ServiceError(str(e)) from e


def _set_status(conn, order_id, new_status, note=None):
    try:
        with conn:
            cur = conn.execute("UPDATE orders SET status = ? WHERE order_id = ?", (new_status, order_id))
            if cur.rowcount == 0:
                raise ServiceError("Order not found")
            if note:
                conn.execute("UPDATE order_status_history SET note = ? WHERE order_id = ? AND status = ?",
                             (note, order_id, new_status))
    except sqlite3.IntegrityError as e:  # RAISE(ABORT) from a trigger
        raise ServiceError(str(e)) from e


def free_agents(conn, area_id=None):
    sql = "SELECT * FROM v_agent_status WHERE is_active = 1 AND on_delivery = 0"
    rows = _rows(conn.execute(sql))
    if area_id:
        home = conn.execute("SELECT name FROM areas WHERE area_id = ?", (area_id,)).fetchone()
        rows.sort(key=lambda a: a["home_area"] != (home[0] if home else None))
    return rows


def assign_agent(conn, order_id, agent_id):
    o = _one(conn.execute("SELECT status FROM orders WHERE order_id = ?", (order_id,)))
    if not o:
        raise ServiceError("Order not found")
    if o["status"] not in ("PLACED", "CONFIRMED", "PREPARING"):
        raise ServiceError("Agent can only be assigned before pickup")
    a = _one(conn.execute("SELECT * FROM v_agent_status WHERE agent_id = ?", (agent_id,)))
    if not a or not a["is_active"]:
        raise ServiceError("Agent not available")
    if a["on_delivery"]:
        raise ServiceError(f"{a['full_name']} is already on a delivery")
    with conn:
        conn.execute("UPDATE orders SET agent_id = ? WHERE order_id = ?", (agent_id, order_id))
    return a


def advance_order(conn, order_id):
    """Move an order one step forward. Auto-assigns the nearest free agent at pickup."""
    o = _one(conn.execute("""SELECT o.status, o.agent_id, r.area_id FROM orders o
                             JOIN restaurants r ON r.restaurant_id = o.restaurant_id
                             WHERE o.order_id = ?""", (order_id,)))
    if not o:
        raise ServiceError("Order not found")
    nxt = rules.next_status(o["status"])
    if not nxt:
        raise ServiceError(f"Order is already {o['status'].lower()}")
    if nxt == "OUT_FOR_DELIVERY" and not o["agent_id"]:
        agents = free_agents(conn, o["area_id"])
        if not agents:
            raise ServiceError("No delivery agent is free right now")
        assign_agent(conn, order_id, agents[0]["agent_id"])
    _set_status(conn, order_id, nxt)
    return nxt


def cancel_order(conn, order_id, reason="Customer cancelled"):
    _set_status(conn, order_id, "CANCELLED", reason)


def order_detail(conn, order_id, when=None):
    when = when or now()
    o = _one(conn.execute("SELECT * FROM v_order_summary WHERE order_id = ?", (order_id,)))
    if not o:
        return None
    extra = _one(conn.execute("""SELECT o.special_instructions, a.line1, ar.name AS area, r.avg_prep_minutes,
                                        r.area_id AS rest_area, a.area_id AS cust_area, r.phone AS restaurant_phone,
                                        da.phone AS agent_phone, da.vehicle
                                 FROM orders o JOIN addresses a ON a.address_id = o.address_id
                                 JOIN areas ar ON ar.area_id = a.area_id
                                 JOIN restaurants r ON r.restaurant_id = o.restaurant_id
                                 LEFT JOIN delivery_agents da ON da.agent_id = o.agent_id
                                 WHERE o.order_id = ?""", (order_id,)))
    o.update(extra)
    o["items"] = _rows(conn.execute("""SELECT oi.*, m.name, m.is_veg, oi.quantity * oi.unit_price AS amount
                                       FROM order_items oi JOIN menu_items m ON m.item_id = oi.item_id
                                       WHERE oi.order_id = ?""", (order_id,)))
    hist = _rows(conn.execute("""SELECT h.status, h.changed_at, h.note, s.label FROM order_status_history h
                                 JOIN order_statuses s ON s.status = h.status
                                 WHERE h.order_id = ? ORDER BY h.changed_at, s.seq""", (order_id,)))
    o["history"] = hist
    reached = {h["status"]: h for h in hist}
    labels = dict(conn.execute("SELECT status, label FROM order_statuses").fetchall())
    steps = []
    for st in rules.STATUS_FLOW:
        h = reached.get(st)
        steps.append({"status": st, "label": labels[st], "done": bool(h),
                      "at": h["changed_at"] if h else None, "current": o["status"] == st})
    o["steps"] = steps
    o["review"] = _one(conn.execute("SELECT * FROM reviews WHERE order_id = ?", (order_id,)))
    # ETA = placed + prep time + ride estimate
    placed = datetime.strptime(o["placed_at"], "%Y-%m-%d %H:%M:%S")
    ride = 15 if o["rest_area"] == o["cust_area"] else 25
    eta = placed + timedelta(minutes=o["avg_prep_minutes"] + 5 + ride)
    o["eta"] = ts(eta)
    o["eta_minutes"] = None if o["status"] in rules.FINAL_STATUSES else max(1, int((eta - when).total_seconds() // 60))
    o["can_cancel"] = o["status"] in ("PLACED", "CONFIRMED")
    o["next_status"] = rules.next_status(o["status"])
    return o


def customer_orders(conn, customer_id):
    return _rows(conn.execute("""SELECT s.*, (SELECT group_concat(m.name || ' x' || oi.quantity, ', ')
                                                FROM order_items oi JOIN menu_items m ON m.item_id = oi.item_id
                                               WHERE oi.order_id = s.order_id) AS items_text,
                                        rv.food_rating
                                 FROM v_order_summary s
                                 LEFT JOIN reviews rv ON rv.order_id = s.order_id
                                 WHERE s.customer_id = ? ORDER BY s.placed_at DESC LIMIT 50""", (customer_id,)))


def add_review(conn, order_id, customer_id, food_rating, delivery_rating, comment=None):
    o = _one(conn.execute("SELECT customer_id FROM orders WHERE order_id = ?", (order_id,)))
    if not o or o["customer_id"] != customer_id:
        raise ServiceError("You can only review your own orders")
    try:
        with conn:
            conn.execute("""INSERT INTO reviews (order_id, food_rating, delivery_rating, comment, created_at)
                            VALUES (?,?,?,?,?)""",
                         (order_id, int(food_rating), int(delivery_rating), (comment or "").strip() or None, ts(now())))
    except sqlite3.IntegrityError as e:
        msg = str(e)
        raise ServiceError("This order is already reviewed" if "UNIQUE" in msg else msg) from e


# ---------------------------------------------------------------------------
# Admin / analytics
# ---------------------------------------------------------------------------
def active_orders(conn):
    return _rows(conn.execute("SELECT * FROM v_active_orders ORDER BY placed_at"))


def kpis(conn):
    k = _one(conn.execute("""
        SELECT COUNT(*)                                             AS total_orders,
               SUM(status = 'DELIVERED')                            AS delivered,
               ROUND(SUM(CASE WHEN status = 'DELIVERED' THEN total END), 0) AS revenue,
               ROUND(AVG(CASE WHEN status = 'DELIVERED' THEN total END), 0) AS aov,
               ROUND(AVG(delivery_minutes), 1)                      AS avg_delivery_min,
               ROUND(100.0 * SUM(delivery_minutes <= 45) / SUM(status = 'DELIVERED'), 1) AS on_time_pct,
               ROUND(100.0 * SUM(status = 'CANCELLED') / COUNT(*), 1) AS cancel_pct,
               COUNT(DISTINCT customer_id)                          AS customers
        FROM v_order_summary"""))
    k["avg_rating"] = conn.execute("SELECT ROUND(AVG(food_rating), 2) FROM reviews").fetchone()[0]
    k["restaurants"] = conn.execute("SELECT COUNT(*) FROM restaurants WHERE is_active = 1").fetchone()[0]
    today = now().strftime("%Y-%m-%d")
    t = _one(conn.execute("""SELECT COUNT(*) AS orders_today,
                                    ROUND(COALESCE(SUM(CASE WHEN status <> 'CANCELLED' THEN total END), 0), 0) AS gmv_today,
                                    SUM(status NOT IN ('DELIVERED','CANCELLED')) AS active
                             FROM v_order_summary WHERE order_date = ?""", (today,)))
    k.update({key: (v or 0) for key, v in t.items()})
    return k


def autopilot(conn):
    """Advance every active order by one step (handy for the live demo)."""
    moved = []
    for o in active_orders(conn):
        try:
            moved.append((o["order_id"], advance_order(conn, o["order_id"])))
        except ServiceError:
            pass
    return moved


def schema_info(conn):
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid")]
    out = []
    for t in tables:
        cols = _rows(conn.execute(f"PRAGMA table_info({t})"))
        fks = {f["from"]: f"{f['table']}.{f['to']}" for f in _rows(conn.execute(f"PRAGMA foreign_key_list({t})"))}
        for c in cols:
            c["fk"] = fks.get(c["name"])
        n = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        out.append({"name": t, "columns": cols, "rows": n})
    objects = _rows(conn.execute("""SELECT type, name, tbl_name FROM sqlite_master
                                    WHERE type IN ('view','trigger','index') AND name NOT LIKE 'sqlite_%'
                                    ORDER BY type, name"""))
    return out, objects
