# 🍛 FoodFlow — Online Food Delivery Database

**AMCAT Winter Training, December 2026 · One-Week Analysis Project · Topic: DBMS**

FoodFlow models how a food order flows **customer → restaurant → kitchen → delivery agent → customer's door**.
It has a normalised (3NF) SQL database, 24 analysis queries with joins and window functions, and a working web app
for ordering and live order tracking.

![Home page](docs/screenshots/01_home.png)

---

## What the project covers

| Requirement (from the brief) | Where it is |
|---|---|
| Study how an order flows from customer to restaurant to delivery | [ER diagram](docs/er_diagram.png), status state machine in `order_status_flow`, [report](docs/REPORT.md) |
| Identify entities and normalise to 3NF | `sql/01_schema.sql` — 17 tables, 3NF notes on the **Schema** page and in the report |
| Find peak hours, top restaurants, average delivery time with SQL | `sql/06_analysis_queries.sql` → Q01, Q03, Q05, Q06 (+ 20 more) |
| ER diagram | `docs/er_diagram.png` / `.svg` (drawn from the live schema) |
| 15+ SQL queries with joins and window functions | **24 queries**: RANK, DENSE_RANK, ROW_NUMBER, NTILE, LAG, moving averages, running totals, recursive CTE |
| Small order-tracking app | Flask web app: browse → cart → checkout → **live tracking** → review, plus a restaurant **Live board** |
| Sample data created by the team | `scripts/generate_data.py` → 7,514 orders, 1,200 customers, 32 restaurants (Sep–Nov 2026) |
| Testing and comparison of results | 35 automated tests + an **index benchmark** (with vs without indexes, 75k orders) |

### Extra "advanced" features
- **10 triggers** that enforce business rules inside the database (valid status changes only, no pickup without an agent, items must come from the same restaurant, auto refund on cancel, auto timeline logging…)
- **6 views** that compute derived values (bill totals, delivery minutes, restaurant ratings) so nothing derived is stored
- **11 indexes**, including a *partial index* for active orders — measured up to ~1,500× faster
- **Transactions**: an order, its items and its payment are saved together or not at all
- **SQL Lab** page: run any of the 24 queries in the browser, or type your own (read-only connection)
- **Analytics dashboard** with charts drawn from live SQL — no external chart library, works offline

---

## Tech stack

| Layer | Used |
|---|---|
| Database | **SQLite 3** (SQL standard, window functions) — a single file, no server to install |
| Backend | **Python 3 + Flask** |
| Frontend | HTML, CSS, vanilla JavaScript (no CDN — works without internet during the demo) |
| Editor | **Visual Studio Code** (tasks, run/debug configs and recommended extensions included in `.vscode/`) |

---

## How to run (in VS Code)

1. Install **Python 3.10+** and **VS Code** with the *Python* extension.
2. Open this folder in VS Code (**File → Open Folder…**). Accept the recommended extensions popup.
3. Open the terminal (**View → Terminal**) and run:

**macOS / Linux**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

**Windows (PowerShell)**
```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

4. Open **http://127.0.0.1:5050** in your browser.

> **Windows shortcut:** just double-click `run_foodflow.bat` — it creates the virtual environment, installs Flask, starts the app and opens the browser.

> The database `data/foodflow.db` is already included. To rebuild it from the SQL files at any time:
> `python scripts/build_db.py` (or **Terminal → Run Task → 2. Build database**).
> You can also press **F5** in VS Code and pick *FoodFlow: run web app*.

### Demo in 60 seconds
1. **Log in** → click any *Quick demo login* user.
2. Open a restaurant → **ADD** a few dishes → **Checkout** → tap coupon `FEAST20` → **Place order**.
3. You land on the **tracking page**. Open **Live board** in another tab and click *Confirm → Start cooking → Hand to rider → Mark delivered*. The tracking page updates by itself every 4 seconds.
4. Rate the order, then show **Analytics**, **SQL Lab** and **Schema**.

### Other commands

| Command | What it does |
|---|---|
| `python -m unittest discover -s tests -v` | Runs the 35 tests |
| `python scripts/index_benchmark.py` | Compares query speed with vs without indexes on 75k orders |
| `python scripts/export_results.py` | Saves every query result as CSV in `docs/results/` and charts in `docs/charts/` |
| `python scripts/generate_data.py` | Re-creates the sample data (`sql/02_seed_data.sql`) |
| `python scripts/make_er_diagram.py` | Redraws the ER diagram from the schema (needs Graphviz for PNG/SVG) |

### Running the SQL directly in VS Code
Install the **SQLite** extension (alexcvzz.vscode-sqlite), then right-click `data/foodflow.db` → *Open Database*.
Open `sql/06_analysis_queries.sql`, select one query and choose **Run Selected Query**.
Or in a terminal: `sqlite3 data/foodflow.db < sql/06_analysis_queries.sql`.

---

## Project structure

```
food-delivery-db/
├── app.py                     Flask web app (pages + JSON API)
├── foodflow/
│   ├── db.py                  connection, build, query-bank loader
│   ├── services.py            business logic (ordering, tracking, coupons, agents)
│   └── rules.py               pricing rules: delivery fee, discount, opening hours
├── sql/
│   ├── 01_schema.sql          17 tables, keys, CHECK constraints, status state machine
│   ├── 02_seed_data.sql       generated sample data (7.5k orders)
│   ├── 03_indexes.sql         11 indexes incl. a partial index
│   ├── 04_views.sql           6 views (bill totals, order summary, restaurant stats…)
│   ├── 05_triggers.sql        10 business-rule triggers
│   └── 06_analysis_queries.sql 24 analysis queries
├── scripts/                   build_db, generate_data, index_benchmark, export_results, make_er_diagram
├── templates/ + static/       web pages, CSS, JavaScript (cart, charts)
├── tests/                     35 unittest tests (database + web app)
├── data/foodflow.db           ready-to-use database
└── docs/                      REPORT.md, ER diagram, charts, query results (CSV), screenshots
```

---

## Database design

![ER diagram](docs/er_diagram.png)

**Main entities:** `customers`, `addresses`, `areas`, `restaurants`, `cuisines`, `menu_items`, `menu_categories`,
`orders`, `order_items`, `order_status_history`, `delivery_agents`, `payments`, `coupons`, `reviews`.
Lookup tables `order_statuses` and `order_status_flow` turn the order lifecycle into data:

```
PLACED → CONFIRMED → PREPARING → OUT_FOR_DELIVERY → DELIVERED
   └──────────┴──→ CANCELLED
```

**Why it is in 3NF**
- **1NF** – no lists in a column: many cuisines per restaurant → `restaurant_cuisines`; many dishes per order → `order_items`.
- **2NF** – in `order_items` (key = order_id + item_id), `quantity` and `unit_price` depend on the whole key; the dish name stays in `menu_items`.
- **3NF** – no non-key → non-key dependencies: city/pincode depend on the area → `areas`; the order total depends on its items → computed in `v_order_totals`; restaurant rating → computed from `reviews`.
- `unit_price` and `discount_amount` are a **snapshot of what was paid** (menu prices change later), so they are facts about the order, not duplicates.

---

## The 24 analysis queries

| # | Question | Key SQL |
|---|---|---|
| Q01 | Peak ordering hours | GROUP BY, `SUM() OVER ()`, `RANK()` |
| Q02 | Orders by weekday × meal slot | CASE pivot |
| Q03 | Top 10 restaurants by revenue | CTE, `RANK()`, cumulative % window frame |
| Q04 | Favourite restaurant in each area | `ROW_NUMBER() OVER (PARTITION BY)` |
| Q05 | Avg delivery time per restaurant vs platform | scalar sub-query, `RANK()` |
| Q06 | Delivery time by hour: kitchen vs road | status-history pivot, julianday maths |
| Q07 | Delivery-time quartiles, 45-min promise | `NTILE(4)` |
| Q08 | Daily revenue, 7-day moving average | `AVG() OVER (ROWS 6 PRECEDING)`, running SUM |
| Q09 | Month-over-month growth | `LAG()`, named WINDOW |
| Q10 | Best-selling dish per restaurant | 4-table join, `ROW_NUMBER()` |
| Q11 | Cuisine popularity | join through M:N bridge |
| Q12 | Customer segments by spend | `NTILE(4)`, nested CTEs |
| Q13 | Top customers + favourite restaurant | `DENSE_RANK()`, `ROW_NUMBER()` |
| Q14 | Monthly cohort retention | cohort CTEs, COUNT(DISTINCT CASE) |
| Q15 | Delivery agent leaderboard | multi-join, LEFT JOIN, `RANK()` |
| Q16 | Cancellations and main reason | correlated sub-query, HAVING |
| Q17 | Coupon effectiveness | LEFT JOIN, COALESCE |
| Q18 | Payment method mix and success rate | conditional aggregation |
| Q19 | Pipeline bottlenecks (time per stage) | `LAG() OVER (PARTITION BY order)` |
| Q20 | Low-rated restaurants alert | HAVING with two conditions |
| Q21 | Churn risk customers | `NOT EXISTS` anti-join |
| Q22 | Veg vs non-veg by area | 5-table join |
| Q23 | Dishes ordered together | SELF JOIN (market basket) |
| Q24 | Busiest day hour by hour | `WITH RECURSIVE` |

## Key findings (sample data, Sep–Nov 2026)

- **Peak hours:** 20:00–21:00 and 12:00–13:00. The 7 peak hours carry **62%** of all orders.
- **Delivery time:** 41.7 min on average; **45.6 min at peak vs 35.5 min off-peak**. Kitchen time grows from ~16 to ~22 min and road time from ~19 to ~23 min at peak.
- **Distance matters:** same-area orders arrive in 35.4 min, cross-area orders in 43.1 min.
- **Top restaurants:** Pizza Piazza (₹2.97 L) and Biryani Junction (₹2.91 L) lead revenue; the top 10 (of 32) earn 46% of all revenue.
- **Growth:** orders +15.0% in October and +14.6% in November.
- **Customers:** the top 25% of customers bring **56%** of revenue.
- **Indexes:** point look-ups became **29× to 1,585× faster**; full-table analytics did not benefit (see [benchmark](docs/results/index_benchmark.md)).

Full write-up: **[docs/REPORT.md](docs/REPORT.md)**.

---

## Screenshots

| Menu and cart | Checkout |
|---|---|
| ![](docs/screenshots/03_menu_cart.png) | ![](docs/screenshots/04_checkout.png) |
| **Live tracking** | **Restaurant live board** |
| ![](docs/screenshots/07_tracking_delivered.png) | ![](docs/screenshots/06_live_board.png) |
| **Analytics** | **SQL Lab** |
| ![](docs/screenshots/09_analytics.png) | ![](docs/screenshots/10_sql_lab.png) |

---

## Team

| Member | Role |
|---|---|
| Narendra Babu K C | Database design, SQL analysis, web app |
| *(add name)* | *(role)* |
| *(add name)* | *(role)* |

Alliance University, B.Tech CSE · AMCAT Winter Training 2026
