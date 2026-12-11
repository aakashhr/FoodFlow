# FoodFlow — Online Food Delivery Database
### Analysis Report · AMCAT Winter Training, December 2026 · Final Year (2023 batch)

**Topic:** DBMS · **Project:** Online Food Delivery Database · **Institution:** Alliance University, Bengaluru

---

## 1. Problem

Food delivery apps handle thousands of orders a day. Each order touches many parties — a customer, a restaurant, a
kitchen, a delivery partner and a payment system — and its status changes several times in under an hour.
The goal of this project is to:

1. **Analyse** how an order flows from customer to restaurant to delivery, and identify the entities involved.
2. **Design** a database for it, normalised to **Third Normal Form (3NF)**.
3. **Answer business questions with SQL** — peak hours, top restaurants and average delivery time — using joins and window functions.
4. **Build** a small order-tracking application on top of the database.
5. **Test** the design and **compare** results (with and without indexes).

## 2. Data

All data was created by the team with a Python generator (`scripts/generate_data.py`). It uses a fixed random
seed, so every team member gets the same database and the same query results.

| Table | Rows | Notes |
|---|---:|---|
| areas | 12 | Bengaluru neighbourhoods with pincodes |
| restaurants | 32 | 18 cuisines, different opening hours (some close after midnight) |
| menu_items | 357 | priced per restaurant, veg / non-veg, ~3% sold out |
| customers | 1,200 | 75% existing, 25% join during the study period |
| delivery_agents | 36 | Bike, Scooter, EV, Bicycle |
| orders | 7,514 | 1 Sep – 30 Nov 2026 (91 days) |
| order_items | 15,771 | 1–4 dishes per order |
| order_status_history | 36,771 | one row per status change |
| reviews | 2,970 | about 40% of delivered orders |

**Realism built into the generator:** lunch (12–14 h) and dinner (19–22 h) peaks; 35–40% more orders at weekends;
a Diwali rush in early November; a steady growth trend (about +30% from September to November); heavy and light customers (Pareto distribution);
customers prefer nearby restaurants; kitchens slow down at peak; cross-area deliveries take longer; ~4% of orders
are cancelled and ~1.5% of online payments fail.

## 3. Method

### 3.1 How an order flows

```
Customer ─ browses ─▶ Restaurant menu ─ adds to cart ─▶ Checkout (address, coupon, payment)
   │
   ▼
ORDER PLACED ─▶ CONFIRMED by restaurant ─▶ PREPARING in kitchen ─▶ OUT_FOR_DELIVERY (agent assigned)
                     │                          │                            │
                     └──── CANCELLED ◀──────────┘ (only before cooking)      ▼
                                                                         DELIVERED ─▶ Review
```

Every arrow is stored as a row in `order_status_history`, which gives an exact timeline for every order. The allowed
arrows themselves are stored as data in `order_status_flow`, so the state machine can be changed without changing code.

### 3.2 Entities

**Customer, Address, Area, Restaurant, Cuisine, Menu Category, Menu Item, Order, Order Item, Order Status,
Delivery Agent, Payment, Coupon, Review.**

Relationships: a customer has many addresses; a restaurant serves many cuisines and a cuisine is served by many
restaurants (M:N); a restaurant has many menu items; an order belongs to one customer, one restaurant and one address,
contains many menu items (M:N through `order_items`), has one payment, at most one review, at most one coupon, and is
delivered by at most one agent.

### 3.3 ER diagram

![ER diagram](er_diagram.png)

### 3.4 Normalisation to 3NF

Starting point — one flat "order sheet", as a restaurant might keep it in Excel:

`order_id, customer_name, customer_phone, address, area, city, pincode, restaurant, cuisines, items, prices, quantities, total, agent_name, agent_phone, status, payment_method`

| Step | Problem found | Fix |
|---|---|---|
| **1NF** | `items`, `prices`, `quantities`, `cuisines` hold lists | One row per dish → `order_items`; one row per cuisine → `restaurant_cuisines` |
| **2NF** | In `order_items(order_id, item_id, …)` the dish name and menu price depend only on `item_id` (partial dependency) | Move dish data to `menu_items`; keep only `quantity` and `unit_price` (price paid) |
| **3NF** | `city` and `pincode` depend on `area`, not on the address (transitive); `customer_name` depends on `customer_id`, not the order; `total` depends on the order's items | Create `areas`, `customers`, `restaurants`, `delivery_agents`; compute totals in view `v_order_totals`; compute ratings from `reviews` |

**Deliberate snapshots:** `order_items.unit_price` and `orders.discount_amount` keep the value that was actually
paid. Menu prices and coupon terms change over time, so these are facts about the order, not copies.

### 3.5 Rules enforced inside the database

| Kind | Count | Examples |
|---|---:|---|
| Primary / foreign keys | 17 / 22 | every relationship in the ER diagram |
| CHECK constraints | 34 | price > 0, rating 1–5, phone 10 digits, valid email shape, delivered_at ≥ placed_at |
| Triggers | 10 | only allowed status moves; no pickup without an agent; items must come from the order's restaurant; refund online payments on cancel; collect COD on delivery; only delivered orders can be reviewed |
| Views | 6 | `v_order_totals`, `v_order_summary`, `v_restaurant_stats`, `v_active_orders`, `v_agent_status`, `v_menu_full` |
| Indexes | 11 | composite `(customer_id, placed_at DESC)`, partial index on active orders only |

Placing an order runs in a **single transaction**: the order, its items and its payment are saved together, or —
if any trigger or constraint fails — nothing is saved.

### 3.6 Application

A Flask web app (`app.py`) on top of the database with five areas: **Restaurants** (search, filter by cuisine/area,
sort), **Ordering** (cart, coupons, bill with GST and delivery fee, checkout), **Tracking** (live timeline that refreshes
every 4 s), **Live board** (restaurant / dispatch view that moves orders forward and assigns agents), and
**Analytics + SQL Lab** (charts and all 24 queries running live).

## 4. Results

### 4.1 Peak hours (Q01, Q02)

![Peak hours](charts/peak_hours.png)

| Rank | Hour | Orders | Share |
|---:|---|---:|---:|
| 1 | 20:00 | 842 | 11.2% |
| 2 | 21:00 | 786 | 10.5% |
| 3 | 12:00 | 760 | 10.1% |
| 4 | 13:00 | 744 | 9.9% |
| 5 | 19:00 | 621 | 8.3% |

The 7 peak hours (12–14 h, 19–22 h) carry **61.9%** of all orders. Saturday and Sunday average **100 orders a day**
against **76** on weekdays; dinner is the largest slot on every day of the week.

### 4.2 Average delivery time (Q05, Q06, Q07, Q19)

![Delivery time by hour](charts/delivery_time_by_hour.png)

| Measure | Minutes |
|---|---:|
| Average, all delivered orders | **41.7** |
| Peak hours | 45.6 |
| Off-peak hours | 35.5 |
| Same-area delivery (1,349 orders) | 35.4 |
| Cross-area delivery (6,165 orders) | 43.1 |

Where the time goes (Q19, average per stage): placed → confirmed **2.2 min**, confirmed → preparing **2.0 min**,
preparing → picked up **16.0 min**, picked up → delivered **21.5 min**. At peak, kitchen time rises from about
16 to 22 minutes and road time from about 19 to 23 minutes — **both** the kitchen and the traffic cause the slowdown.

Only **64%** of orders arrive within 45 minutes (Q07); the slowest quartile takes 48–75 minutes. Fastest restaurants:
Juice Junction, Brownie Point and Green Bowl (≈33–35 min, quick-prep menus). Slowest: Hyderabadi House, Tandoor Tales
and Punjabi Dhaba Express (≈50 min, long prep times).

### 4.3 Top restaurants (Q03, Q04, Q10)

![Top restaurants](charts/top_restaurants.png)

| Rank | Restaurant | Area | Orders | Revenue (₹) | Avg order (₹) |
|---:|---|---|---:|---:|---:|
| 1 | Pizza Piazza | HSR Layout | 351 | 2,97,381 | 847 |
| 2 | Biryani Junction | Koramangala | 440 | 2,90,905 | 661 |
| 3 | Midnight Munchies | Koramangala | 354 | 1,80,459 | 510 |
| 4 | Tandoor Tales | Indiranagar | 241 | 1,69,049 | 701 |
| 5 | Nawab's Dum Biryani | BTM Layout | 278 | 1,68,213 | 605 |

Biryani Junction gets the most orders, but Pizza Piazza earns more because its average bill is higher. The top 10
of 32 restaurants earn **46.3%** of revenue. Each area's favourite is usually a local restaurant (Q04), which matches
customers' preference for nearby food.

### 4.4 Revenue trend and growth (Q08, Q09)

![Daily revenue](charts/daily_revenue.png)

| Month | Orders | Revenue (₹) | Active customers | Orders growth | Revenue growth |
|---|---:|---:|---:|---:|---:|
| Sep 2026 | 2,079 | 11,40,032 | 808 | — | — |
| Oct 2026 | 2,391 | 13,54,295 | 832 | +15.0% | +18.8% |
| Nov 2026 | 2,740 | 15,22,343 | 874 | +14.6% | +12.4% |

The 7-day moving average smooths out the weekend spikes and shows steady growth, with the highest point on 8 November, in the
Diwali week (1–10 Nov).

### 4.5 Customers, coupons and payments (Q12, Q14, Q17, Q18)

- **Customer segments (NTILE):** the top 25% of customers bring **55.9%** of revenue; the bottom 25% bring 5.6%.
- **Retention:** 79.7% of September customers ordered again in October.
- **Coupons:** orders with `FEAST20` have an average basket of ₹773 vs ₹509 without a coupon. `WELCOME50` is the most
  expensive coupon in total (₹56,876 of discounts) because every new customer can use it.
- **Payments:** UPI 54.8%, Card 17.9%, COD 17.2%, Wallet 10.0%. Online success rates are 95–96%; failed payments
  become cancelled orders, and the cancellation trigger marks paid orders as REFUNDED automatically.

### 4.6 Quality alerts (Q16, Q20)

Seven restaurants have an average food rating below 3.75 with at least 30 reviews; Midnight Munchies (3.42) and
Shawarma Street (3.43) are the lowest. Shawarma Street also has the highest cancellation rate (8.7%).

## 5. Testing and comparison of results

### 5.1 Automated tests — 35 tests, all passing

`python -m unittest discover -s tests -v`

| Group | What is checked |
|---|---|
| Integrity (8) | every table has data; no foreign-key violations; payment amount = bill total for every order; every order has items and a payment; items come from the ordered restaurant; delivered orders have all 5 timeline rows; CHECK constraints reject bad data |
| Triggers (9) | timeline starts automatically; invalid status jump blocked; pickup without agent blocked; another customer's address blocked; item from another restaurant blocked; review before delivery blocked; COD collected on delivery; refund/void on cancel; no cancel after cooking starts |
| Pricing (7) | app's bill = database view's total; WELCOME50 first order only; weekend-only coupon; minimum order and discount cap; expired coupon; free-delivery threshold; opening hours across midnight |
| Queries (4) | at least 15 queries and all return rows; required SQL features are present; peak hours are lunch/dinner; revenue ranks are consistent |
| Web app (7) | all pages load; login required for checkout; full order → advance ×4 → review flow; mixed-restaurant cart rejected; sign-up; SQL Lab blocks writes; live board |

### 5.2 Comparison: with vs without indexes

The same queries were run on a 10× larger copy of the database (74,368 orders), once without our indexes and once with
them (`scripts/index_benchmark.py`, median time).

![Index benchmark](charts/index_benchmark.png)

| Query | Without (ms) | With (ms) | Speed-up |
|---|---:|---:|---:|
| Customer's order history (My orders) | 2.95 | 0.015 | 197× |
| Live board: active orders only | 4.76 | 0.003 | 1,585× |
| One restaurant's orders in a week | 3.01 | 0.100 | 30× |
| All orders of one day | 3.60 | 0.025 | 144× |
| Delivery agent's trips | 3.07 | 0.106 | 29× |
| Restaurant menu page | 0.010 | 0.008 | 1.2× |
| Who bought dish X | 6.31 | 0.142 | 45× |
| Full analytics query (Q03) | 206 | 247 | 0.8× |

**What this shows:** indexes turn full-table scans into direct look-ups for the app's everyday queries
(EXPLAIN QUERY PLAN changes from `SCAN orders` to `SEARCH orders USING INDEX …`). The **partial index** on active
orders is tiny because only a handful of orders are active at any moment, which makes the live board almost free.
Small tables (menus) gain nothing, and analytics that read the whole table do not benefit at all — the index is
the wrong tool there. Indexes also cost extra work on every insert, so we only created the ones the app actually uses.

### 5.3 Derived values: stored vs computed

Order totals are computed by a view instead of being stored. The test *payment amount = bill total* passes for all
7,514 orders, showing the view and the stored payment never disagree. Computing the bill for all orders takes about
25 ms, so storing it would add a risk of inconsistency for almost no speed gain.

## 6. Conclusions

1. **Plan for two daily peaks.** 62% of orders come in 7 hours. Delivery time rises by about 10 minutes at peak, split
   between kitchen and road. More riders on shift at 12–14 h and 19–22 h and peak-hour prep targets for slow kitchens
   would help most.
2. **Distance is the biggest lever on delivery time.** Same-area orders are ~8 minutes faster. Ranking nearby
   restaurants higher in search improves speed without new staff.
3. **Revenue is concentrated** — in a few restaurants (top 10 = 46%) and a few customers (top 25% = 56%). Loyalty
   offers for the Platinum segment and win-back offers for churn-risk customers (Q21) are good next steps.
4. **Coupons raise basket size** when they have a minimum order (FEAST20). The first-order coupon is costly and
   should be tracked against how many of those customers come back.
5. **Putting rules in the database works.** Triggers, constraints and transactions stopped every invalid operation in
   testing, no matter which page or script sent it.

**Which index to use when:** composite and partial indexes for the app's look-ups; no index for whole-table
analytics; check with `EXPLAIN QUERY PLAN` before adding one.

## 7. Team members and roles

| Member | Role |
|---|---|
| Narendra Babu K C | Database design (ER, normalisation, triggers), SQL analysis, web app |
| *(add name)* | *(e.g. data generation and testing)* |
| *(add name)* | *(e.g. report and presentation)* |

## Appendix — list of queries

Q01 Peak hours · Q02 Weekday × meal slot · Q03 Top restaurants · Q04 Favourite restaurant per area ·
Q05 Delivery time per restaurant · Q06 Kitchen vs road time by hour · Q07 Delivery quartiles ·
Q08 Daily revenue + 7-day average · Q09 Month-over-month growth · Q10 Best dish per restaurant ·
Q11 Cuisine popularity · Q12 Customer segments · Q13 Top customers · Q14 Cohort retention ·
Q15 Agent leaderboard · Q16 Cancellations · Q17 Coupons · Q18 Payments · Q19 Stage bottlenecks ·
Q20 Low-rated restaurants · Q21 Churn risk · Q22 Veg vs non-veg by area · Q23 Dishes ordered together ·
Q24 Busiest day hour by hour (recursive CTE).

Full SQL: `sql/06_analysis_queries.sql` · Results as CSV: `docs/results/`
