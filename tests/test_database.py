"""Tests for the database layer: integrity, constraints, triggers, views and queries.

Run:  python -m unittest discover -s tests -v
"""
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from foodflow import db, services  # noqa: E402
from foodflow.services import ServiceError  # noqa: E402

WEDNESDAY_LUNCH = datetime(2026, 12, 9, 13, 0)
SATURDAY_LUNCH = datetime(2026, 12, 12, 13, 0)


class DatabaseTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.tmp.name) / "test.db"
        db.build_database(cls.path, verbose=False)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.conn = db.connect(self.path)

    def tearDown(self):
        self.conn.close()

    def one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()[0]

    # helpers -------------------------------------------------------------
    def new_order(self, customer_id=1, restaurant_id=1, payment="UPI", coupon=None, when=WEDNESDAY_LUNCH, qty=1):
        addr = self.one("SELECT address_id FROM addresses WHERE customer_id = ? AND is_default = 1", (customer_id,))
        items = self.conn.execute("SELECT item_id FROM menu_items WHERE restaurant_id = ? AND is_available = 1 "
                                  "ORDER BY price DESC LIMIT 2", (restaurant_id,)).fetchall()
        basket = [{"item_id": r[0], "qty": qty} for r in items]
        return services.place_order(self.conn, customer_id, restaurant_id, addr, basket, payment,
                                    coupon_code=coupon, when=when, check_open=False)


class TestIntegrity(DatabaseTestCase):
    def test_all_tables_have_data(self):
        for t in ["areas", "customers", "addresses", "cuisines", "restaurants", "restaurant_cuisines",
                  "menu_categories", "menu_items", "delivery_agents", "coupons", "orders", "order_items",
                  "order_status_history", "payments", "reviews"]:
            self.assertGreater(self.one(f"SELECT COUNT(*) FROM {t}"), 0, t)

    def test_no_foreign_key_violations(self):
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_payment_amount_equals_bill_total(self):
        bad = self.one("""SELECT COUNT(*) FROM payments p JOIN v_order_totals t ON t.order_id = p.order_id
                          WHERE abs(p.amount - t.total) > 0.005""")
        self.assertEqual(bad, 0)

    def test_every_order_has_items_and_payment(self):
        self.assertEqual(self.one("SELECT COUNT(*) FROM orders WHERE order_id NOT IN (SELECT order_id FROM order_items)"), 0)
        self.assertEqual(self.one("SELECT COUNT(*) FROM orders WHERE order_id NOT IN (SELECT order_id FROM payments)"), 0)

    def test_items_come_from_the_ordered_restaurant(self):
        bad = self.one("""SELECT COUNT(*) FROM order_items oi JOIN orders o ON o.order_id = oi.order_id
                          JOIN menu_items m ON m.item_id = oi.item_id WHERE m.restaurant_id <> o.restaurant_id""")
        self.assertEqual(bad, 0)

    def test_delivered_orders_have_full_timeline(self):
        bad = self.one("""SELECT COUNT(*) FROM orders o WHERE o.status = 'DELIVERED' AND
                          (SELECT COUNT(*) FROM order_status_history h WHERE h.order_id = o.order_id) <> 5""")
        self.assertEqual(bad, 0)
        bad = self.one("""SELECT COUNT(*) FROM orders o JOIN order_status_history h
                            ON h.order_id = o.order_id AND h.status = 'DELIVERED'
                          WHERE o.delivered_at <> h.changed_at""")
        self.assertEqual(bad, 0)

    def test_order_addresses_belong_to_customer(self):
        bad = self.one("""SELECT COUNT(*) FROM orders o JOIN addresses a ON a.address_id = o.address_id
                          WHERE a.customer_id <> o.customer_id""")
        self.assertEqual(bad, 0)

    def test_check_constraints(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("UPDATE menu_items SET price = -5 WHERE item_id = 1")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("INSERT INTO customers (full_name, email, phone) VALUES ('X', 'bad-email', '9999999999')")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("UPDATE reviews SET food_rating = 6 WHERE review_id = 1")
        self.conn.rollback()


class TestTriggers(DatabaseTestCase):
    def test_new_order_starts_timeline(self):
        oid = self.new_order()
        rows = self.conn.execute("SELECT status FROM order_status_history WHERE order_id = ?", (oid,)).fetchall()
        self.assertEqual([r[0] for r in rows], ["PLACED"])

    def test_invalid_status_jump_is_blocked(self):
        oid = self.new_order()
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Invalid status transition"):
            self.conn.execute("UPDATE orders SET status = 'DELIVERED' WHERE order_id = ?", (oid,))
        self.conn.rollback()

    def test_pickup_needs_an_agent(self):
        oid = self.new_order()
        self.conn.execute("UPDATE orders SET status = 'CONFIRMED' WHERE order_id = ?", (oid,))
        self.conn.execute("UPDATE orders SET status = 'PREPARING' WHERE order_id = ?", (oid,))
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Assign a delivery agent"):
            self.conn.execute("UPDATE orders SET status = 'OUT_FOR_DELIVERY' WHERE order_id = ?", (oid,))
        self.conn.rollback()

    def test_address_must_belong_to_customer(self):
        other = self.one("SELECT address_id FROM addresses WHERE customer_id = 2 LIMIT 1")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Address does not belong"):
            self.conn.execute("INSERT INTO orders (customer_id, restaurant_id, address_id) VALUES (1, 1, ?)", (other,))
        self.conn.rollback()

    def test_item_from_other_restaurant_is_blocked(self):
        oid = self.new_order(restaurant_id=1)
        foreign_item = self.one("SELECT item_id FROM menu_items WHERE restaurant_id = 2 LIMIT 1")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "not available from this restaurant"):
            self.conn.execute("INSERT INTO order_items VALUES (?, ?, 1, 100)", (oid, foreign_item))
        self.conn.rollback()

    def test_only_delivered_orders_can_be_reviewed(self):
        oid = self.new_order()
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Only delivered"):
            self.conn.execute("INSERT INTO reviews (order_id, food_rating, delivery_rating) VALUES (?, 5, 5)", (oid,))
        self.conn.rollback()

    def test_full_lifecycle_sets_delivered_and_collects_cod(self):
        oid = self.new_order(payment="COD")
        self.assertEqual(self.one("SELECT status FROM payments WHERE order_id = ?", (oid,)), "PENDING")
        for _ in range(4):
            services.advance_order(self.conn, oid)
        self.assertEqual(self.one("SELECT status FROM orders WHERE order_id = ?", (oid,)), "DELIVERED")
        self.assertIsNotNone(self.one("SELECT delivered_at FROM orders WHERE order_id = ?", (oid,)))
        self.assertIsNotNone(self.one("SELECT agent_id FROM orders WHERE order_id = ?", (oid,)))
        self.assertEqual(self.one("SELECT status FROM payments WHERE order_id = ?", (oid,)), "SUCCESS")
        self.assertEqual(self.one("SELECT COUNT(*) FROM order_status_history WHERE order_id = ?", (oid,)), 5)

    def test_cancel_refunds_online_and_voids_cod(self):
        upi = self.new_order(payment="UPI")
        cod = self.new_order(payment="COD")
        services.cancel_order(self.conn, upi)
        services.cancel_order(self.conn, cod)
        self.assertEqual(self.one("SELECT status FROM payments WHERE order_id = ?", (upi,)), "REFUNDED")
        self.assertEqual(self.one("SELECT status FROM payments WHERE order_id = ?", (cod,)), "VOID")

    def test_cannot_cancel_after_kitchen_starts(self):
        oid = self.new_order()
        services.advance_order(self.conn, oid)
        services.advance_order(self.conn, oid)
        with self.assertRaises(ServiceError):
            services.cancel_order(self.conn, oid)


class TestPricingAndCoupons(DatabaseTestCase):
    def test_quote_matches_database_total(self):
        oid = self.new_order(coupon="LUNCH10", qty=2)
        o = services.order_detail(self.conn, oid)
        addr = self.one("SELECT address_id FROM orders WHERE order_id = ?", (oid,))
        q = services.quote(self.conn, 1, 1, addr, [{"item_id": i["item_id"], "qty": i["quantity"]} for i in o["items"]],
                           "LUNCH10", WEDNESDAY_LUNCH)
        self.assertAlmostEqual(q["total"], o["total"], places=2)
        self.assertGreater(q["discount"], 0)

    def test_welcome_coupon_only_on_first_order(self):
        with self.assertRaisesRegex(ServiceError, "first order"):
            services.validate_coupon(self.conn, "WELCOME50", 500, 1, WEDNESDAY_LUNCH)

    def test_weekend_coupon_rejected_on_weekday(self):
        with self.assertRaisesRegex(ServiceError, "weekends"):
            services.validate_coupon(self.conn, "WEEKEND15", 500, 1, WEDNESDAY_LUNCH)
        _, d = services.validate_coupon(self.conn, "WEEKEND15", 500, 1, SATURDAY_LUNCH)
        self.assertEqual(d, 75)

    def test_minimum_order_and_cap(self):
        with self.assertRaisesRegex(ServiceError, "more to use"):
            services.validate_coupon(self.conn, "FEAST20", 300, 1, WEDNESDAY_LUNCH)
        _, d = services.validate_coupon(self.conn, "FEAST20", 2000, 1, WEDNESDAY_LUNCH)
        self.assertEqual(d, 150)  # 20% of 2000 = 400, capped at 150

    def test_expired_coupon(self):
        with self.assertRaisesRegex(ServiceError, "expired"):
            services.validate_coupon(self.conn, "DIWALI30", 900, 1, WEDNESDAY_LUNCH)

    def test_free_delivery_threshold(self):
        from foodflow import rules
        self.assertEqual(rules.delivery_fee(499, False), 0)
        self.assertEqual(rules.delivery_fee(498, True), 25)
        self.assertEqual(rules.delivery_fee(200, False), 45)

    def test_restaurant_hours_across_midnight(self):
        from foodflow import rules
        self.assertTrue(rules.is_open("12:00", "01:00", datetime(2026, 1, 1, 0, 30)))
        self.assertFalse(rules.is_open("12:00", "01:00", datetime(2026, 1, 1, 9, 0)))
        self.assertTrue(rules.is_open("07:00", "23:00", datetime(2026, 1, 1, 7, 0)))


class TestAnalysisQueries(DatabaseTestCase):
    def test_at_least_15_queries_and_all_run(self):
        queries = db.load_queries()
        self.assertGreaterEqual(len(queries), 15)
        for q in queries:
            with self.subTest(q=q["id"]):
                r = db.run_query(self.conn, q["sql"])
                self.assertTrue(r["rows"], f"{q['id']} returned no rows")

    def test_queries_use_joins_and_window_functions(self):
        text = " ".join(q["sql"].upper() for q in db.load_queries())
        for kw in ["JOIN", "LEFT JOIN", "OVER (", "PARTITION BY", "RANK()", "DENSE_RANK()", "ROW_NUMBER()",
                   "NTILE(", "LAG(", "WITH RECURSIVE", "HAVING", "NOT EXISTS"]:
            self.assertIn(kw, text, kw)

    def test_peak_hours_are_lunch_and_dinner(self):
        q = {x["id"]: x for x in db.load_queries()}["Q01"]
        rows = db.run_query(self.conn, q["sql"])["rows"]
        top3 = [r[0] for r in sorted(rows, key=lambda r: -r[1])[:3]]
        self.assertTrue(all(h[:2] in {"12", "13", "19", "20", "21"} for h in top3), top3)

    def test_revenue_ranks_are_consistent(self):
        q = {x["id"]: x for x in db.load_queries()}["Q03"]
        rows = db.run_query(self.conn, q["sql"])["rows"]
        revenues = [r[4] for r in rows]
        self.assertEqual(revenues, sorted(revenues, reverse=True))
        self.assertEqual([r[0] for r in rows], list(range(1, len(rows) + 1)))


if __name__ == "__main__":
    unittest.main()
