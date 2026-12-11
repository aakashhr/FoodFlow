"""
Generates realistic sample data for FoodFlow and writes it as plain SQL
INSERT statements to sql/02_seed_data.sql.

    python scripts/generate_data.py                 # default: 3 months, ~7k orders
    python scripts/generate_data.py --scale 10      # 10x orders (for benchmarks)

The data is deterministic (fixed random seed) so every team member gets
exactly the same database and the same query results.
"""
import argparse
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from foodflow.rules import coupon_discount, delivery_fee, is_open  # noqa: E402

START = date(2026, 9, 1)
END = date(2026, 11, 30)          # 91 days: Sep, Oct, Nov 2026
DIWALI_RUSH = (date(2026, 11, 1), date(2026, 11, 10))

# ----------------------------------------------------------------------------
# Master data
# ----------------------------------------------------------------------------
AREAS = [  # name, pincode, weight of customers living there
    ("Koramangala", "560034", 14), ("Indiranagar", "560038", 11),
    ("HSR Layout", "560102", 12), ("Whitefield", "560066", 10),
    ("Jayanagar", "560041", 8), ("BTM Layout", "560076", 10),
    ("Electronic City", "560100", 9), ("Marathahalli", "560037", 9),
    ("JP Nagar", "560078", 7), ("Malleshwaram", "560003", 5),
    ("Yelahanka", "560064", 4), ("Bellandur", "560103", 8),
]

CATEGORIES = ["Starters", "Mains", "Rice & Biryani", "Breads", "Tiffin",
              "Pizzas & Burgers", "Sides", "Desserts", "Beverages"]

# cuisine -> list of (category, item, base price, is_veg, description)
MENU = {
    "South Indian": [
        ("Tiffin", "Masala Dosa", 90, 1, "Crisp dosa with potato palya, chutney and sambar"),
        ("Tiffin", "Idli Vada", 60, 1, "2 idlis and a medu vada"),
        ("Tiffin", "Rava Idli", 65, 1, "Bengaluru classic with sagu"),
        ("Tiffin", "Set Dosa", 80, 1, "3 soft dosas with veg sagu"),
        ("Tiffin", "Ven Pongal", 75, 1, "Rice and moong dal with pepper and ghee"),
        ("Tiffin", "Onion Uttapam", 95, 1, None),
        ("Mains", "South Indian Meals", 160, 1, "Rice, sambar, rasam, palya, curd"),
        ("Desserts", "Kesari Bath", 50, 1, None),
        ("Beverages", "Filter Coffee", 35, 1, "Strong decoction coffee"),
    ],
    "North Indian": [
        ("Starters", "Paneer Tikka", 240, 1, "Tandoor-grilled cottage cheese"),
        ("Starters", "Chicken Tikka", 280, 0, None),
        ("Starters", "Hara Bhara Kebab", 190, 1, None),
        ("Mains", "Butter Chicken", 320, 0, "Creamy tomato gravy"),
        ("Mains", "Paneer Butter Masala", 260, 1, None),
        ("Mains", "Dal Makhani", 210, 1, "Slow-cooked black dal"),
        ("Mains", "Kadai Chicken", 300, 0, None),
        ("Mains", "Chole Masala", 190, 1, None),
        ("Breads", "Butter Naan", 55, 1, None),
        ("Breads", "Tandoori Roti", 30, 1, None),
        ("Breads", "Garlic Naan", 65, 1, None),
        ("Rice & Biryani", "Jeera Rice", 150, 1, None),
        ("Desserts", "Gulab Jamun", 70, 1, "2 pieces"),
        ("Beverages", "Sweet Lassi", 80, 1, None),
    ],
    "Chinese": [
        ("Starters", "Chilli Chicken", 240, 0, "Indo-Chinese dry"),
        ("Starters", "Gobi Manchurian", 180, 1, None),
        ("Starters", "Crispy Corn", 170, 1, None),
        ("Starters", "Dragon Chicken", 260, 0, None),
        ("Starters", "Chicken Manchow Soup", 140, 0, None),
        ("Mains", "Veg Hakka Noodles", 170, 1, None),
        ("Mains", "Schezwan Noodles", 190, 1, None),
        ("Rice & Biryani", "Chicken Fried Rice", 210, 0, None),
        ("Rice & Biryani", "Veg Fried Rice", 170, 1, None),
    ],
    "Biryani": [
        ("Rice & Biryani", "Chicken Dum Biryani", 280, 0, "Slow-cooked dum biryani"),
        ("Rice & Biryani", "Mutton Biryani", 380, 0, None),
        ("Rice & Biryani", "Veg Biryani", 210, 1, None),
        ("Rice & Biryani", "Egg Biryani", 220, 0, None),
        ("Rice & Biryani", "Paneer Biryani", 250, 1, None),
        ("Starters", "Chicken 65", 230, 0, None),
        ("Sides", "Raita", 40, 1, None),
        ("Sides", "Mirchi ka Salan", 50, 1, None),
        ("Desserts", "Double ka Meetha", 90, 1, None),
    ],
    "Pizza": [
        ("Pizzas & Burgers", "Margherita Pizza", 249, 1, "Classic cheese and tomato"),
        ("Pizzas & Burgers", "Farmhouse Pizza", 349, 1, None),
        ("Pizzas & Burgers", "Pepperoni Pizza", 429, 0, None),
        ("Pizzas & Burgers", "BBQ Chicken Pizza", 449, 0, None),
        ("Pizzas & Burgers", "Paneer Tikka Pizza", 379, 1, None),
        ("Sides", "Garlic Bread", 149, 1, None),
        ("Sides", "Cheesy Dip", 39, 1, None),
        ("Desserts", "Choco Lava Cake", 109, 1, None),
        ("Beverages", "Coke (500 ml)", 60, 1, None),
    ],
    "Burgers": [
        ("Pizzas & Burgers", "Classic Veg Burger", 129, 1, None),
        ("Pizzas & Burgers", "Crispy Chicken Burger", 179, 0, None),
        ("Pizzas & Burgers", "Double Cheese Chicken Burger", 229, 0, None),
        ("Pizzas & Burgers", "Paneer Burger", 159, 1, None),
        ("Sides", "Peri Peri Fries", 119, 1, None),
        ("Sides", "Chicken Nuggets", 159, 0, None),
        ("Beverages", "Cold Coffee", 129, 1, None),
        ("Beverages", "Oreo Shake", 149, 1, None),
    ],
    "Desserts": [
        ("Desserts", "Death by Chocolate", 220, 1, None),
        ("Desserts", "Red Velvet Pastry", 140, 1, None),
        ("Desserts", "Rasmalai", 120, 1, None),
        ("Desserts", "Brownie Sundae", 190, 1, None),
        ("Desserts", "Tiramisu", 240, 1, None),
        ("Desserts", "Gulab Jamun Cheesecake", 210, 1, None),
        ("Beverages", "Hot Chocolate", 150, 1, None),
    ],
    "Cafe": [
        ("Beverages", "Cappuccino", 160, 1, None),
        ("Beverages", "Iced Americano", 170, 1, None),
        ("Beverages", "Masala Chai", 70, 1, None),
        ("Starters", "Cheese Garlic Toast", 150, 1, None),
        ("Mains", "Chicken Club Sandwich", 220, 0, None),
        ("Mains", "Veg Grilled Sandwich", 170, 1, None),
        ("Mains", "Pesto Pasta", 280, 1, None),
        ("Desserts", "Blueberry Muffin", 120, 1, None),
    ],
    "Andhra": [
        ("Mains", "Andhra Chicken Curry", 290, 0, "Fiery Guntur chilli gravy"),
        ("Mains", "Gongura Mutton", 380, 0, None),
        ("Mains", "Andhra Veg Meals", 180, 1, None),
        ("Tiffin", "Pesarattu", 110, 1, None),
        ("Starters", "Kodi Vepudu", 260, 0, None),
        ("Starters", "Guntur Mirchi Bajji", 90, 1, None),
        ("Rice & Biryani", "Gongura Rice", 160, 1, None),
        ("Sides", "Avakaya Pickle", 40, 1, None),
    ],
    "Kerala": [
        ("Mains", "Appam with Veg Stew", 180, 1, None),
        ("Mains", "Chicken Stew", 260, 0, None),
        ("Mains", "Fish Moilee", 320, 0, None),
        ("Mains", "Avial", 150, 1, None),
        ("Breads", "Kerala Parotta", 45, 1, None),
        ("Tiffin", "Puttu Kadala", 140, 1, None),
        ("Rice & Biryani", "Malabar Chicken Biryani", 290, 0, None),
        ("Desserts", "Palada Payasam", 90, 1, None),
    ],
    "Healthy": [
        ("Mains", "Quinoa Salad Bowl", 290, 1, None),
        ("Mains", "Grilled Chicken Bowl", 340, 0, None),
        ("Mains", "Paneer Protein Bowl", 310, 1, None),
        ("Mains", "Millet Khichdi", 220, 1, None),
        ("Starters", "Hummus and Veg Sticks", 200, 1, None),
        ("Beverages", "Green Smoothie", 180, 1, None),
        ("Beverages", "Cold Pressed Juice", 160, 1, None),
    ],
    "Rolls & Wraps": [
        ("Mains", "Chicken Kathi Roll", 160, 0, None),
        ("Mains", "Paneer Tikka Roll", 150, 1, None),
        ("Mains", "Egg Roll", 110, 0, None),
        ("Mains", "Mutton Seekh Roll", 210, 0, None),
        ("Mains", "Falafel Wrap", 170, 1, None),
        ("Sides", "Masala Fries", 99, 1, None),
    ],
    "Italian": [
        ("Mains", "Penne Arrabbiata", 290, 1, None),
        ("Mains", "Spaghetti Aglio Olio", 310, 1, None),
        ("Mains", "Chicken Alfredo Pasta", 360, 0, None),
        ("Mains", "Mushroom Risotto", 380, 1, None),
        ("Mains", "Chicken Lasagna", 420, 0, None),
        ("Starters", "Bruschetta", 220, 1, None),
        ("Desserts", "Panna Cotta", 210, 1, None),
    ],
    "Street Food": [
        ("Starters", "Pani Puri", 60, 1, None),
        ("Starters", "Bhel Puri", 70, 1, None),
        ("Starters", "Dahi Puri", 80, 1, None),
        ("Starters", "Samosa Chaat", 90, 1, None),
        ("Starters", "Vada Pav", 50, 1, None),
        ("Mains", "Pav Bhaji", 120, 1, None),
        ("Beverages", "Cutting Chai", 30, 1, None),
    ],
    "Arabian": [
        ("Mains", "Chicken Shawarma Roll", 140, 0, None),
        ("Mains", "Shawarma Plate", 220, 0, None),
        ("Mains", "Al Faham Chicken (Half)", 380, 0, None),
        ("Mains", "Falafel Plate", 200, 1, None),
        ("Desserts", "Kunafa", 180, 1, None),
        ("Beverages", "Mint Lime", 80, 1, None),
    ],
    "Chettinad": [
        ("Mains", "Chettinad Chicken Curry", 300, 0, None),
        ("Starters", "Pepper Chicken Dry", 270, 0, None),
        ("Mains", "Kothu Parotta", 180, 0, None),
        ("Mains", "Veg Chettinad", 220, 1, None),
        ("Breads", "Parotta", 40, 1, None),
    ],
    "Momos": [
        ("Starters", "Steamed Veg Momos", 120, 1, None),
        ("Starters", "Chicken Momos", 150, 0, None),
        ("Starters", "Fried Chicken Momos", 170, 0, None),
        ("Starters", "Paneer Momos", 140, 1, None),
        ("Mains", "Chicken Thukpa", 180, 0, None),
    ],
    "Juices": [
        ("Beverages", "Watermelon Juice", 90, 1, None),
        ("Beverages", "ABC Juice", 120, 1, None),
        ("Beverages", "Mango Milkshake", 130, 1, None),
        ("Beverages", "Fresh Lime Soda", 70, 1, None),
        ("Beverages", "Avocado Smoothie", 190, 1, None),
        ("Desserts", "Fruit Bowl", 150, 1, None),
    ],
}

# name, area, cuisines (primary first), popularity, prep min, price x, quality, hours
RESTAURANTS = [
    ("Malgudi Tiffins", "Jayanagar", ["South Indian"], 1.6, 12, 1.0, 4.5, "06:30-22:30"),
    ("Udupi Spice House", "Malleshwaram", ["South Indian", "North Indian"], 1.1, 14, 1.0, 4.3, "07:00-22:30"),
    ("Idli Factory", "HSR Layout", ["South Indian"], 1.0, 10, 0.95, 4.1, "06:30-22:00"),
    ("Biryani Junction", "Koramangala", ["Biryani", "North Indian"], 2.4, 22, 1.05, 4.4, "11:00-23:59"),
    ("Nawab's Dum Biryani", "BTM Layout", ["Biryani"], 1.9, 20, 0.95, 4.2, "11:00-23:30"),
    ("Hyderabadi House", "Marathahalli", ["Biryani", "Andhra"], 1.5, 24, 1.0, 3.9, "11:30-23:30"),
    ("Tandoor Tales", "Indiranagar", ["North Indian", "Chinese"], 1.4, 25, 1.15, 4.2, "11:30-23:30"),
    ("Punjabi Dhaba Express", "Whitefield", ["North Indian"], 1.2, 22, 1.0, 3.8, "11:00-23:00"),
    ("Thali Tales", "JP Nagar", ["North Indian", "South Indian"], 0.9, 18, 0.95, 4.0, "11:00-22:30"),
    ("Dragon Wok", "Koramangala", ["Chinese"], 1.3, 16, 1.0, 4.0, "12:00-23:30"),
    ("Noodle Theory", "Bellandur", ["Chinese", "Momos"], 1.1, 15, 1.05, 3.7, "12:00-23:30"),
    ("Wok & Roll", "Electronic City", ["Chinese", "Rolls & Wraps"], 1.2, 15, 0.9, 3.6, "11:00-02:00"),
    ("Pizza Piazza", "HSR Layout", ["Pizza", "Italian"], 1.7, 18, 1.0, 4.1, "11:00-01:00"),
    ("Slice of Napoli", "Indiranagar", ["Pizza", "Italian"], 1.0, 20, 1.2, 4.6, "12:00-23:30"),
    ("Burger Barn", "Whitefield", ["Burgers"], 1.5, 12, 1.0, 3.9, "11:00-02:00"),
    ("Bun & Patty Co.", "Koramangala", ["Burgers", "Desserts"], 1.2, 12, 1.05, 4.2, "11:00-23:59"),
    ("Sweet Truths", "Indiranagar", ["Desserts"], 1.0, 8, 1.0, 4.5, "10:00-23:59"),
    ("Brownie Point", "BTM Layout", ["Desserts", "Cafe"], 0.8, 8, 0.95, 4.0, "10:00-23:30"),
    ("Cafe Mocha Lane", "Jayanagar", ["Cafe", "Italian"], 0.9, 12, 1.1, 4.3, "08:00-23:00"),
    ("Andhra Ruchulu Mess", "Marathahalli", ["Andhra"], 1.3, 15, 0.95, 4.3, "11:00-23:00"),
    ("Kerala Kitchen", "Bellandur", ["Kerala"], 1.0, 18, 1.0, 4.4, "07:30-22:30"),
    ("Coastal Curry Co.", "Electronic City", ["Kerala", "Chettinad"], 0.9, 20, 1.05, 3.8, "11:00-23:00"),
    ("Chettinad Corner", "BTM Layout", ["Chettinad", "South Indian"], 1.0, 18, 1.0, 4.1, "07:00-23:00"),
    ("Green Bowl", "HSR Layout", ["Healthy", "Juices"], 0.9, 10, 1.15, 4.4, "07:00-22:00"),
    ("Roll Republic", "Marathahalli", ["Rolls & Wraps", "Arabian"], 1.3, 10, 0.95, 3.9, "11:00-01:00"),
    ("Shawarma Street", "Electronic City", ["Arabian", "Rolls & Wraps"], 1.4, 12, 0.9, 3.5, "12:00-02:00"),
    ("Chaat Corner", "Malleshwaram", ["Street Food"], 0.9, 8, 0.9, 4.2, "10:00-22:00"),
    ("Momo Mantra", "Yelahanka", ["Momos", "Chinese"], 0.8, 12, 0.9, 4.0, "11:00-23:00"),
    ("The Pasta Co.", "Whitefield", ["Italian", "Cafe"], 0.8, 20, 1.15, 3.7, "11:30-23:00"),
    ("Juice Junction", "JP Nagar", ["Juices", "Desserts"], 0.7, 6, 0.9, 4.2, "07:00-23:00"),
    ("Midnight Munchies", "Koramangala", ["Burgers", "Rolls & Wraps", "Chinese"], 1.1, 14, 1.0, 3.4, "00:00-23:59"),
    ("Dosa Darbar", "Electronic City", ["South Indian"], 1.2, 12, 0.9, 4.0, "06:30-23:00"),
]

FIRST = ["Aarav", "Vivaan", "Aditya", "Arjun", "Sai", "Rohan", "Karthik", "Rahul", "Nikhil", "Pranav",
         "Varun", "Akash", "Harsha", "Manoj", "Suresh", "Kiran", "Abhishek", "Yash", "Tejas", "Siddharth",
         "Ananya", "Diya", "Aisha", "Priya", "Sneha", "Kavya", "Meghana", "Divya", "Pooja", "Shreya",
         "Nandini", "Ishita", "Lakshmi", "Bhavana", "Ritika", "Swathi", "Deepika", "Neha", "Aditi", "Keerthana",
         "Mohammed", "Imran", "Fatima", "Zoya", "John", "Maria", "Ravi", "Ganesh", "Lavanya", "Chaitra"]
LAST = ["Sharma", "Reddy", "Rao", "Gowda", "Iyer", "Nair", "Menon", "Shetty", "Kumar", "Patel",
        "Singh", "Verma", "Naidu", "Hegde", "Kulkarni", "Joshi", "Pillai", "Khan", "Das", "Bhat",
        "Murthy", "Prasad", "Agarwal", "Chowdary", "Fernandes"]

STREETS = ["1st Main Road", "2nd Cross", "5th Block", "100 Feet Road", "Outer Ring Road", "9th Main",
           "Service Road", "Church Street", "Temple Road", "Park View Layout", "Lake Road", "27th Cross"]
APARTMENTS = ["Prestige Lakeside", "Sobha Dream Acres", "Brigade Millennium", "Purva Riviera",
              "Mantri Espana", "Salarpuria Greenage", "Shriram Signia", "Independent House", "PG Hostel",
              "Godrej Woodsman", "Adarsh Palm", "Nitesh Columbus"]

COUPONS = [
    # code, desc, pct, max, min, weekdays, first_only, from, to
    ("WELCOME50", "50% off your first order", 50, 100, 149, None, 1, "2026-01-01", "2026-12-31"),
    ("FEAST20", "20% off on orders above 399", 20, 150, 399, None, 0, "2026-09-01", "2027-03-31"),
    ("WEEKEND15", "15% off on weekends", 15, 120, 299, "06", 0, "2026-09-01", "2027-03-31"),
    ("LUNCH10", "10% off, any time", 10, 60, 199, None, 0, "2026-09-01", "2027-03-31"),
    ("DIWALI30", "Diwali special - 30% off", 30, 200, 499, None, 0, "2026-10-25", "2026-11-10"),
]

COMMENTS = {
    5: ["Excellent food, will order again!", "Super tasty and hot", "Loved it", "Best in the area",
        "Perfect portion and taste", None, None],
    4: ["Good food, slightly late", "Tasty, packaging could be better", "Nice", None, None],
    3: ["Average taste", "Food was cold", "Okay for the price", None],
    2: ["Too oily", "Quantity was less", "Not fresh"],
    1: ["Very bad experience", "Wrong item delivered", "Food was stale"],
}

HOUR_WEIGHTS = {0: 2, 1: 1, 2: 0.4, 6: 0.3, 7: 1.5, 8: 3, 9: 3.5, 10: 2.5, 11: 4, 12: 9, 13: 10,
                14: 6, 15: 3, 16: 3.5, 17: 4, 18: 5, 19: 8, 20: 11, 21: 10, 22: 6, 23: 3.5}
PEAK_HOURS = {12, 13, 14, 19, 20, 21, 22}
MAIN_CATS = {"Mains", "Rice & Biryani", "Tiffin", "Pizzas & Burgers"}
ADDON_W = {"Starters": 1.3, "Breads": 1.4, "Sides": 0.9, "Desserts": 0.6, "Beverages": 0.8,
           "Mains": 0.7, "Rice & Biryani": 0.5, "Tiffin": 0.8, "Pizzas & Burgers": 0.6}


def q(v):
    """SQL literal."""
    if v is None:
        return "NULL"
    if isinstance(v, (int, float)):
        return repr(round(v, 2)) if isinstance(v, float) else str(v)
    return "'" + str(v).replace("'", "''") + "'"


def fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


class SqlWriter:
    def __init__(self):
        self.parts = []

    def comment(self, text):
        self.parts.append(f"\n-- {text}\n")

    def insert(self, table, cols, rows, chunk=400):
        for i in range(0, len(rows), chunk):
            body = ",\n".join("(" + ", ".join(q(v) for v in r) + ")" for r in rows[i:i + chunk])
            self.parts.append(f"INSERT INTO {table} ({', '.join(cols)}) VALUES\n{body};\n")

    def raw(self, sql):
        self.parts.append(sql + "\n")

    def text(self):
        return "".join(self.parts)


def generate(scale: float = 1.0, seed: int = 2026) -> str:
    rng = random.Random(seed)
    w = SqlWriter()
    w.raw("-- =====================================================================")
    w.raw("--  FoodFlow  |  File 02: Seed data (generated by scripts/generate_data.py)")
    w.raw(f"--  Period {START} to {END}, scale={scale}, seed={seed}. Do not edit by hand.")
    w.raw("-- =====================================================================")
    w.raw("PRAGMA foreign_keys = ON;\nBEGIN TRANSACTION;")

    # ---------------- areas
    area_id = {name: i + 1 for i, (name, _, _) in enumerate(AREAS)}
    w.comment("Areas")
    w.insert("areas", ["area_id", "name", "city", "pincode"],
             [(area_id[n], n, "Bengaluru", p) for n, p, _ in AREAS])

    # ---------------- cuisines / categories
    cuisines = list(MENU.keys())
    cuisine_id = {c: i + 1 for i, c in enumerate(cuisines)}
    w.comment("Cuisines and menu categories")
    w.insert("cuisines", ["cuisine_id", "name"], [(cuisine_id[c], c) for c in cuisines])
    cat_id = {c: i + 1 for i, c in enumerate(CATEGORIES)}
    w.insert("menu_categories", ["category_id", "name", "sort_order"],
             [(cat_id[c], c, i + 1) for i, c in enumerate(CATEGORIES)])

    # ---------------- restaurants + menu
    rest_rows, rc_rows, item_rows = [], [], []
    restaurants = []   # dicts used by the simulation
    item_id = 0
    for rid, (name, area, cus, pop, prep, px, quality, hours) in enumerate(RESTAURANTS, start=1):
        opens, closes = hours.split("-")
        menu = []
        seen = set()
        for ci, c in enumerate(cus):
            options = MENU[c][:] if ci == 0 else rng.sample(MENU[c], k=min(len(MENU[c]), rng.randint(3, 5)))
            for cat, iname, price, veg, desc in options:
                if iname in seen:
                    continue
                seen.add(iname)
                item_id += 1
                p = max(20, int(round(price * px * rng.uniform(0.92, 1.08) / 5.0)) * 5)
                avail = 0 if rng.random() < 0.03 else 1
                item_rows.append((item_id, rid, cat_id[cat], iname, desc, float(p), veg, avail))
                menu.append({"id": item_id, "price": p, "cat": cat, "veg": veg, "avail": avail,
                             "appeal": rng.lognormvariate(0, 0.6) * (2.5 if ci == 0 else 1.0)})
        cost_for_two = int(round(sum(m["price"] for m in menu) / len(menu) * 2.2 / 50.0)) * 50
        rest_rows.append((rid, name, area_id[area], f"{rng.randint(1, 250)}, {rng.choice(STREETS)}, {area}",
                          f"080{rng.randint(2000000, 9999999)}", opens, closes, prep, cost_for_two, 1,
                          "2026-01-15 10:00:00"))
        for ci, c in enumerate(cus):
            rc_rows.append((rid, cuisine_id[c], 1 if ci == 0 else 0))
        restaurants.append({"id": rid, "area": area_id[area], "pop": pop, "prep": prep, "quality": quality,
                            "opens": opens, "closes": closes,
                            "menu": [m for m in menu if m["avail"]]})
    w.comment("Restaurants, cuisines served and menus")
    w.insert("restaurants", ["restaurant_id", "name", "area_id", "address_line", "phone", "opens_at",
                             "closes_at", "avg_prep_minutes", "cost_for_two", "is_active", "created_at"], rest_rows)
    w.insert("restaurant_cuisines", ["restaurant_id", "cuisine_id", "is_primary"], rc_rows)
    w.insert("menu_items", ["item_id", "restaurant_id", "category_id", "name", "description", "price",
                            "is_veg", "is_available"], item_rows)

    # ---------------- customers + addresses
    n_customers = int(1200 * max(1, scale ** 0.5))
    cust_rows, addr_rows, customers = [], [], []
    used_emails, used_phones = set(), set()
    area_names = [a[0] for a in AREAS]
    area_w = [a[2] for a in AREAS]
    addr_id = 0
    for cid in range(1, n_customers + 1):
        fn, ln = rng.choice(FIRST), rng.choice(LAST)
        base = f"{fn}.{ln}".lower()
        email = f"{base}{cid}@{rng.choice(['gmail.com', 'yahoo.in', 'outlook.com'])}"
        phone = str(rng.choice([6, 7, 8, 9])) + "".join(str(rng.randint(0, 9)) for _ in range(9))
        while phone in used_phones:
            phone = str(rng.choice([7, 8, 9])) + "".join(str(rng.randint(0, 9)) for _ in range(9))
        used_phones.add(phone)
        used_emails.add(email)
        # 75% joined before the study window, 25% join during it (cohort analysis)
        if rng.random() < 0.75:
            joined = datetime(2026, 1, 1) + timedelta(days=rng.randint(0, 240), minutes=rng.randint(0, 1439))
        else:
            joined = datetime.combine(START, datetime.min.time()) + timedelta(
                days=rng.randint(0, (END - START).days - 3), minutes=rng.randint(0, 1439))
        cust_rows.append((cid, f"{fn} {ln}", email, phone, fmt(joined)))
        home = rng.choices(area_names, weights=area_w)[0]
        addrs = []
        addr_id += 1
        addr_rows.append((addr_id, cid, "Home", f"Flat {rng.randint(1, 40)}{rng.choice('ABCD')}, "
                          f"{rng.choice(APARTMENTS)}, {rng.choice(STREETS)}", area_id[home], 1))
        addrs.append((addr_id, area_id[home]))
        if rng.random() < 0.45:
            work = rng.choices(area_names, weights=area_w)[0]
            addr_id += 1
            addr_rows.append((addr_id, cid, "Work", f"Tower {rng.randint(1, 9)}, Tech Park, "
                              f"{rng.choice(STREETS)}", area_id[work], 0))
            addrs.append((addr_id, area_id[work]))
        # activity level (heavy-tailed), churn date, veg preference
        activity = min(rng.paretovariate(1.8), 8)
        churn = None
        if rng.random() < 0.18:
            churn = START + timedelta(days=rng.randint(15, (END - START).days - 10))
        customers.append({"id": cid, "joined": joined.date(), "addrs": addrs, "activity": activity,
                          "churn": churn, "veg": rng.random() < 0.25, "orders": 0})
    w.comment("Customers and saved addresses")
    w.insert("customers", ["customer_id", "full_name", "email", "phone", "created_at"], cust_rows)
    w.insert("addresses", ["address_id", "customer_id", "label", "line1", "area_id", "is_default"], addr_rows)

    # ---------------- delivery agents
    agent_rows, agents_by_area = [], {}
    for aid in range(1, 37):
        home = rng.choice(area_names)
        phone = "9" + "".join(str(rng.randint(0, 9)) for _ in range(9))
        while phone in used_phones:
            phone = "9" + "".join(str(rng.randint(0, 9)) for _ in range(9))
        used_phones.add(phone)
        vehicle = rng.choices(["Bike", "Scooter", "EV", "Bicycle"], weights=[50, 25, 20, 5])[0]
        agent_rows.append((aid, f"{rng.choice(FIRST[:20] + FIRST[40:])} {rng.choice(LAST)}", phone, vehicle,
                           area_id[home], 1, str(date(2025, 6, 1) + timedelta(days=rng.randint(0, 420)))))
        agents_by_area.setdefault(area_id[home], []).append((aid, rng.gauss(0, 2.5)))
    all_agents = [(r[0], 0) for r in agent_rows]
    agent_skill = {}
    for lst in agents_by_area.values():
        for aid, sk in lst:
            agent_skill[aid] = sk
    w.comment("Delivery agents")
    w.insert("delivery_agents", ["agent_id", "full_name", "phone", "vehicle", "home_area_id", "is_active",
                                 "joined_on"], agent_rows)

    # ---------------- coupons
    w.comment("Coupons")
    w.insert("coupons", ["coupon_id", "code", "description", "discount_pct", "max_discount", "min_order_value",
                         "weekdays", "first_order_only", "valid_from", "valid_to", "is_active"],
             [(i + 1, c[0], c[1], c[2], float(c[3]), float(c[4]), c[5], c[6], c[7], c[8], 1)
              for i, c in enumerate(COUPONS)])

    # ---------------- orders simulation
    order_rows, item_rows2, hist_rows, pay_rows, review_rows = [], [], [], [], []
    oid = 0
    hours = list(HOUR_WEIGHTS.keys())
    hour_w = list(HOUR_WEIGHTS.values())
    day = START
    n_days = (END - START).days + 1
    while day <= END:
        dow = day.weekday()  # 0=Mon
        factor = {4: 1.15, 5: 1.35, 6: 1.4}.get(dow, 1.0)
        trend = 1 + 0.30 * (day - START).days / n_days
        if DIWALI_RUSH[0] <= day <= DIWALI_RUSH[1]:
            factor *= 1.3
        n_orders = int(62 * scale * factor * trend * rng.uniform(0.85, 1.15))
        eligible = [c for c in customers if c["joined"] <= day and (c["churn"] is None or day <= c["churn"])]
        elig_w = [c["activity"] for c in eligible]
        for _ in range(n_orders):
            hour = rng.choices(hours, weights=hour_w)[0]
            placed = datetime(day.year, day.month, day.day, hour, rng.randint(0, 59), rng.randint(0, 59))
            cust = rng.choices(eligible, weights=elig_w)[0]
            addr_id_, addr_area = rng.choice(cust["addrs"]) if hour in range(10, 18) else cust["addrs"][0]
            open_r = [r for r in restaurants if is_open(r["opens"], r["closes"], placed)]
            if not open_r:
                continue
            rw = [r["pop"] * (2.2 if r["area"] == addr_area else 1.0) for r in open_r]
            rest = rng.choices(open_r, weights=rw)[0]
            menu = rest["menu"]
            if cust["veg"]:
                menu = [m for m in menu if m["veg"]] or menu

            def wt(m):  # dish appeal x customer taste
                return m["appeal"] * (3.5 if (not cust["veg"] and not m["veg"]) else 1.0)
            mains = [m for m in menu if m["cat"] in MAIN_CATS] or menu
            picks = [rng.choices(mains, weights=[wt(m) for m in mains])[0]]
            extras = [m for m in menu if m is not picks[0]]
            n_extra = min(len(extras), rng.choices([0, 1, 2, 3], weights=[30, 38, 22, 10])[0])
            while len(picks) < n_extra + 1 and extras:
                e = rng.choices(extras, weights=[wt(m) * ADDON_W.get(m["cat"], 1.0) for m in extras])[0]
                picks.append(e)
                extras.remove(e)
            k = len(picks)
            lines = [(m["id"], rng.choices([1, 2, 3], weights=[72, 21, 7])[0], m["price"]) for m in picks]
            subtotal = sum(qn * p for _, qn, p in lines)

            # coupon
            coupon_id, discount = None, 0
            is_first = cust["orders"] == 0
            diwali = date(2026, 10, 25) <= day <= date(2026, 11, 10)
            if is_first and subtotal >= 149 and rng.random() < 0.6:
                coupon_id, discount = 1, coupon_discount(subtotal, 50, 100)
            elif rng.random() < (0.32 if diwali else 0.14):
                options = []
                for idx, c in enumerate(COUPONS[1:], start=2):
                    if subtotal < c[4] or not (c[7] <= str(day) <= c[8]):
                        continue
                    if c[5] and str((dow + 1) % 7) not in c[5]:
                        continue
                    options.append((idx, c))
                if options:
                    idx, c = rng.choice(options)
                    coupon_id, discount = idx, coupon_discount(subtotal, c[2], c[3])
            fee = delivery_fee(subtotal, rest["area"] == addr_area)

            oid += 1
            cust["orders"] += 1
            method = rng.choices(["UPI", "Card", "COD", "Wallet"], weights=[55, 18, 17, 10])[0]
            peak = hour in PEAK_HOURS
            t = placed
            history = [("PLACED", t, "Order received")]
            status, agent, delivered = "PLACED", None, None
            cancel_p = 0.025 + max(0, 4.0 - rest["quality"]) * 0.03
            pay_failed = method != "COD" and rng.random() < 0.015
            if pay_failed:
                t += timedelta(minutes=rng.randint(1, 3))
                history.append(("CANCELLED", t, "Payment failed"))
                status = "CANCELLED"
            elif rng.random() < cancel_p:
                if rng.random() < 0.5:
                    t += timedelta(minutes=rng.randint(1, 4))
                    history.append(("CONFIRMED", t, None))
                t += timedelta(minutes=rng.randint(2, 9))
                history.append(("CANCELLED", t, rng.choice(["Restaurant too busy", "Customer cancelled",
                                                            "Item out of stock"])))
                status = "CANCELLED"
            else:
                t += timedelta(minutes=rng.uniform(0.5, 4))
                history.append(("CONFIRMED", t, None))
                t += timedelta(minutes=rng.uniform(1, 3))
                history.append(("PREPARING", t, None))
                prep = max(4, rng.gauss(rest["prep"] * 0.8, 3)) + (max(0, rng.gauss(5, 2.5)) if peak else 0)
                prep += 1.5 * max(0, k - 2)
                t += timedelta(minutes=prep)
                local = [a for a, _ in agents_by_area.get(rest["area"], [])]
                agent = rng.choice(local) if local and rng.random() < 0.75 else rng.choice(all_agents)[0]
                history.append(("OUT_FOR_DELIVERY", t, None))
                travel = (max(6, rng.gauss(11, 3)) if rest["area"] == addr_area
                          else max(10, rng.gauss(19, 5)))
                if peak:
                    travel += max(0, rng.gauss(4, 2))
                if dow >= 5 and hour >= 19:
                    travel += max(0, rng.gauss(3, 2))
                travel += agent_skill.get(agent, 0)
                t += timedelta(minutes=max(5, travel))
                history.append(("DELIVERED", t, None))
                status, delivered = "DELIVERED", t

            order_rows.append((oid, cust["id"], rest["id"], addr_id_, agent, coupon_id, status, fmt(placed),
                               fmt(delivered) if delivered else None, float(fee), float(discount), None))
            for item, qn, p in lines:
                item_rows2.append((oid, item, qn, float(p)))
            for st, ts, note in history:
                hist_rows.append((oid, st, fmt(ts), note))

            # payment (amount is filled from the bill formula at the end of this file)
            if method == "COD":
                pstat = "SUCCESS" if status == "DELIVERED" else "VOID"
                paid = fmt(delivered) if delivered else None
                ref = None
            else:
                pstat = "FAILED" if pay_failed else ("REFUNDED" if status == "CANCELLED" else "SUCCESS")
                paid = None if pay_failed else fmt(placed + timedelta(seconds=20))
                ref = f"TXN{day.strftime('%y%m%d')}{oid:07d}"
            pay_rows.append((oid, oid, method, 0.0, pstat, paid, ref))

            # review
            if status == "DELIVERED" and rng.random() < 0.42:
                mins = (delivered - placed).total_seconds() / 60
                food = max(1, min(5, round(rng.gauss(rest["quality"], 0.85))))
                dmean = 4.7 if mins < 30 else 4.1 if mins < 45 else 3.2 if mins < 60 else 2.4
                deliv = max(1, min(5, round(rng.gauss(dmean, 0.7))))
                review_rows.append((oid, food, deliv, rng.choice(COMMENTS[food]),
                                    fmt(delivered + timedelta(minutes=rng.randint(10, 600)))))
        day += timedelta(days=1)

    w.comment(f"Orders ({len(order_rows)})")
    w.insert("orders", ["order_id", "customer_id", "restaurant_id", "address_id", "agent_id", "coupon_id",
                        "status", "placed_at", "delivered_at", "delivery_fee", "discount_amount",
                        "special_instructions"], order_rows)
    w.comment(f"Order items ({len(item_rows2)})")
    w.insert("order_items", ["order_id", "item_id", "quantity", "unit_price"], item_rows2)
    w.comment(f"Order status history ({len(hist_rows)})")
    w.insert("order_status_history", ["order_id", "status", "changed_at", "note"], hist_rows)
    w.comment(f"Payments ({len(pay_rows)})")
    w.insert("payments", ["payment_id", "order_id", "method", "amount", "status", "paid_at", "txn_ref"], pay_rows)
    w.comment(f"Reviews ({len(review_rows)})")
    w.insert("reviews", ["order_id", "food_rating", "delivery_rating", "comment", "created_at"], review_rows)

    w.comment("Payment amount = bill total (same formula as view v_order_totals)")
    w.raw("""UPDATE payments SET amount = (
    SELECT ROUND(t.sub - o.discount_amount + ROUND((t.sub - o.discount_amount) * 0.05, 2) + o.delivery_fee, 2)
      FROM orders o
      JOIN (SELECT order_id, SUM(quantity * unit_price) AS sub FROM order_items GROUP BY order_id) t
        ON t.order_id = o.order_id
     WHERE o.order_id = payments.order_id);""")
    w.raw("COMMIT;")
    stats = (f"restaurants={len(rest_rows)} items={len(item_rows)} customers={len(cust_rows)} "
             f"agents={len(agent_rows)} orders={len(order_rows)} order_items={len(item_rows2)} "
             f"reviews={len(review_rows)}")
    return w.text(), stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scale", type=float, default=1.0, help="multiply the number of orders")
    ap.add_argument("--out", default=str(ROOT / "sql" / "02_seed_data.sql"))
    args = ap.parse_args()
    sql, stats = generate(args.scale)
    Path(args.out).write_text(sql, encoding="utf-8")
    print(f"Wrote {args.out}\n{stats}")


if __name__ == "__main__":
    main()
