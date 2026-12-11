"""
(Re)builds data/foodflow.db from the SQL files, then places a few "live"
orders through the real application logic so the Live board has something
to show.

    python scripts/build_db.py               # normal build
    python scripts/build_db.py --no-live     # historical data only
"""
import argparse
import random
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from foodflow import db, services  # noqa: E402


def seed_live_orders(conn, n=8, seed=7):
    rng = random.Random(seed)
    customers = [r[0] for r in conn.execute("SELECT customer_id FROM customers ORDER BY customer_id LIMIT 60")]
    rests = [r[0] for r in conn.execute("SELECT restaurant_id FROM restaurants")]
    created = []
    for k in range(n):
        cid = rng.choice(customers)
        addr = conn.execute("SELECT address_id FROM addresses WHERE customer_id = ? AND is_default = 1",
                            (cid,)).fetchone()[0]
        rid = rng.choice(rests)
        items = [r[0] for r in conn.execute(
            "SELECT item_id FROM menu_items WHERE restaurant_id = ? AND is_available = 1", (rid,))]
        basket = [{"item_id": i, "qty": rng.choice([1, 1, 2])} for i in rng.sample(items, k=min(3, len(items)))]
        when = services.now() - timedelta(minutes=(n - k) * 4)
        oid = services.place_order(conn, cid, rid, addr, basket, rng.choice(["UPI", "Card", "COD"]),
                                   when=when, check_open=False)
        for _ in range(rng.choice([0, 0, 1, 2, 3])):  # spread across the board columns
            services.advance_order(conn, oid)
        created.append(oid)
    return created


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-live", action="store_true")
    args = ap.parse_args()
    print(f"Building {db.db_path()}")
    db.build_database()
    conn = db.connect()
    if not args.no_live:
        ids = seed_live_orders(conn)
        print(f"  placed {len(ids)} live demo orders: #{ids[0]}..#{ids[-1]}")
    for t in ["customers", "restaurants", "menu_items", "orders", "order_items", "payments", "reviews"]:
        print(f"  {t:<12} {conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]:>7,} rows")
    print("Done.")


if __name__ == "__main__":
    main()
