"""End-to-end tests of the Flask web app using its test client."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_tmp = tempfile.TemporaryDirectory()
os.environ["FOODFLOW_DB"] = str(Path(_tmp.name) / "app_test.db")

from foodflow import db  # noqa: E402

db.build_database(verbose=False)
import app as webapp  # noqa: E402


class TestWebApp(unittest.TestCase):
    def setUp(self):
        webapp.app.config["TESTING"] = True
        self.client = webapp.app.test_client()

    def login(self, customer_id=5):
        self.client.get(f"/login?as={customer_id}")

    def test_pages_load(self):
        for url in ["/", "/?q=biryani", "/?cuisine=2&sort=rating", "/restaurant/1", "/login", "/admin",
                    "/analytics", "/sql", "/schema", "/track/1"]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_checkout_requires_login(self):
        r = self.client.get("/checkout")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])

    def test_place_track_advance_and_review(self):
        self.login(5)
        conn = db.connect()
        addr = conn.execute("SELECT address_id FROM addresses WHERE customer_id = 5 LIMIT 1").fetchone()[0]
        rest = conn.execute("SELECT restaurant_id FROM restaurants WHERE opens_at = '00:00'").fetchone()[0]
        items = [r[0] for r in conn.execute("SELECT item_id FROM menu_items WHERE restaurant_id = ? "
                                            "AND is_available = 1 LIMIT 2", (rest,))]
        conn.close()
        body = {"restaurant_id": rest, "address_id": addr, "items": [{"item_id": i, "qty": 1} for i in items],
                "payment_method": "UPI"}
        q = self.client.post("/api/quote", json=body).get_json()
        r = self.client.post("/api/orders", json=body)
        self.assertEqual(r.status_code, 201, r.get_json())
        oid = r.get_json()["order_id"]

        o = self.client.get(f"/api/orders/{oid}").get_json()
        self.assertEqual(o["status"], "PLACED")
        self.assertAlmostEqual(o["total"], q["total"], places=2)

        statuses = [self.client.post(f"/api/orders/{oid}/advance").get_json()["status"] for _ in range(4)]
        self.assertEqual(statuses, ["CONFIRMED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"])
        self.assertEqual(self.client.post(f"/api/orders/{oid}/advance").status_code, 400)

        r = self.client.post(f"/api/orders/{oid}/review", json={"food_rating": 4, "delivery_rating": 5})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.client.post(f"/api/orders/{oid}/review",
                                          json={"food_rating": 4, "delivery_rating": 5}).status_code, 400)

    def test_cart_from_two_restaurants_rejected(self):
        self.login(5)
        conn = db.connect()
        addr = conn.execute("SELECT address_id FROM addresses WHERE customer_id = 5 LIMIT 1").fetchone()[0]
        a = conn.execute("SELECT item_id FROM menu_items WHERE restaurant_id = 1 LIMIT 1").fetchone()[0]
        b = conn.execute("SELECT item_id FROM menu_items WHERE restaurant_id = 2 LIMIT 1").fetchone()[0]
        conn.close()
        r = self.client.post("/api/quote", json={"restaurant_id": 1, "address_id": addr,
                                                 "items": [{"item_id": a, "qty": 1}, {"item_id": b, "qty": 1}]})
        self.assertEqual(r.status_code, 400)

    def test_signup_creates_customer_and_address(self):
        r = self.client.post("/login", data={"action": "register", "full_name": "Test User",
                                             "email": "test.user@example.com", "phone": "9000000001",
                                             "line1": "1 Test Street", "area_id": 1})
        self.assertEqual(r.status_code, 302)
        conn = db.connect()
        cid = conn.execute("SELECT customer_id FROM customers WHERE email = 'test.user@example.com'").fetchone()[0]
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM addresses WHERE customer_id = ?", (cid,)).fetchone()[0], 1)
        conn.close()

    def test_sql_lab_runs_bank_and_blocks_writes(self):
        r = self.client.get("/api/sql/Q01").get_json()
        self.assertEqual(r["columns"][0], "hour")
        ok = self.client.post("/api/sql/run", json={"sql": "SELECT COUNT(*) AS n FROM orders"})
        self.assertEqual(ok.status_code, 200)
        for bad in ["DELETE FROM orders", "SELECT 1; DROP TABLE orders", "UPDATE orders SET status='X'"]:
            with self.subTest(sql=bad):
                self.assertEqual(self.client.post("/api/sql/run", json={"sql": bad}).status_code, 400)

    def test_admin_board_and_autopilot(self):
        d = self.client.get("/api/admin/board").get_json()
        self.assertIn("orders", d)
        self.assertIn("kpi", d)
        self.assertEqual(self.client.post("/api/admin/autopilot").status_code, 200)


if __name__ == "__main__":
    unittest.main()
