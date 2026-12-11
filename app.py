"""
FoodFlow - Online Food Delivery web app (Flask + SQLite)

Run:   python app.py        then open http://127.0.0.1:5050
"""
import os
import re
import sqlite3
from functools import wraps

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template, request,
                   session, url_for)

from foodflow import db, services
from foodflow.services import ServiceError

app = Flask(__name__)
app.secret_key = os.environ.get("FOODFLOW_SECRET", "foodflow-dev-secret-change-me")
QUERIES = db.load_queries()
QUERY_BY_ID = {q["id"]: q for q in QUERIES}


# ---------------------------------------------------------------------------
# Connection per request
# ---------------------------------------------------------------------------
def get_db():
    if "db" not in g:
        if not db.db_path().exists():
            print("Database not found - building it from sql/*.sql ...")
            db.build_database()
        g.db = db.connect()
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@app.context_processor
def inject_user():
    user = None
    if session.get("customer_id"):
        user = services.get_customer(get_db(), session["customer_id"])
    return {"current_user": user, "nav": request.endpoint}


@app.template_filter("money")
def money(v):
    if v is None:
        return "-"
    return f"₹{v:,.0f}" if float(v).is_integer() else f"₹{v:,.2f}"


@app.template_filter("time")
def short_time(v):
    return v[11:16] if v else ""


@app.template_filter("datetime")
def nice_dt(v):
    if not v:
        return ""
    from datetime import datetime
    d = datetime.strptime(v, "%Y-%m-%d %H:%M:%S")
    return d.strftime("%d %b %Y, %I:%M %p")


def login_required(view):
    @wraps(view)
    def wrapper(*a, **kw):
        if not session.get("customer_id"):
            if request.path.startswith("/api/"):
                return jsonify(error="Please log in first"), 401
            flash("Please log in to continue")
            return redirect(url_for("login", next=request.path))
        return view(*a, **kw)
    return wrapper


@app.errorhandler(ServiceError)
def service_error(e):
    if request.path.startswith("/api/"):
        return jsonify(error=str(e)), 400
    flash(str(e))
    return redirect(request.referrer or url_for("home"))


# ---------------------------------------------------------------------------
# Customer pages
# ---------------------------------------------------------------------------
@app.route("/")
def home():
    conn = get_db()
    f = {"q": request.args.get("q", "").strip(), "cuisine": request.args.get("cuisine", type=int),
         "area": request.args.get("area", type=int), "sort": request.args.get("sort", "popular")}
    rests = services.list_restaurants(conn, f["q"], f["cuisine"], f["area"], f["sort"])
    return render_template("home.html", restaurants=rests, f=f, **services.lookups(conn))


@app.route("/restaurant/<int:rid>")
def restaurant(rid):
    conn = get_db()
    r = services.get_restaurant(conn, rid)
    if not r:
        abort(404)
    reviews = conn.execute("""SELECT rv.*, c.full_name FROM reviews rv
                              JOIN orders o ON o.order_id = rv.order_id
                              JOIN customers c ON c.customer_id = o.customer_id
                              WHERE o.restaurant_id = ? AND rv.comment IS NOT NULL
                              ORDER BY rv.created_at DESC LIMIT 6""", (rid,)).fetchall()
    return render_template("restaurant.html", r=r, menu=services.get_menu(conn, rid), reviews=reviews)


@app.route("/checkout")
@login_required
def checkout():
    conn = get_db()
    coupons = conn.execute("SELECT * FROM coupons WHERE is_active = 1 AND valid_to >= date('now','localtime') "
                           "ORDER BY discount_pct DESC").fetchall()
    return render_template("checkout.html", addresses=services.customer_addresses(conn, session["customer_id"]),
                           coupons=coupons, **services.lookups(conn))


@app.route("/orders")
@login_required
def my_orders():
    return render_template("orders.html", orders=services.customer_orders(get_db(), session["customer_id"]))


@app.route("/track/<int:oid>")
def track(oid):
    o = services.order_detail(get_db(), oid)
    if not o:
        abort(404)
    return render_template("track.html", o=o)


@app.route("/login", methods=["GET", "POST"])
def login():
    conn = get_db()
    if request.method == "POST":
        if request.form.get("action") == "register":
            cid = services.register_customer(conn, request.form.get("full_name"), request.form.get("email"),
                                             request.form.get("phone"), request.form.get("line1"),
                                             request.form.get("area_id"))
            session["customer_id"] = cid
            flash("Welcome to FoodFlow! Use WELCOME50 on your first order.")
        else:
            c = services.find_customer(conn, request.form.get("login"))
            if not c:
                flash("No customer with that phone/email")
                return redirect(url_for("login"))
            session["customer_id"] = c["customer_id"]
        return redirect(request.args.get("next") or url_for("home"))
    if request.args.get("as"):
        session["customer_id"] = int(request.args["as"])
        return redirect(request.args.get("next") or url_for("home"))
    return render_template("login.html", demo=services.demo_customers(conn), **services.lookups(conn))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# ---------------------------------------------------------------------------
# Restaurant / admin pages
# ---------------------------------------------------------------------------
@app.route("/admin")
def admin():
    return render_template("admin.html")


@app.route("/analytics")
def analytics():
    return render_template("analytics.html", kpi=services.kpis(get_db()))


@app.route("/sql")
def sql_lab():
    return render_template("sql_lab.html", queries=QUERIES)


@app.route("/schema")
def schema():
    tables, objects = services.schema_info(get_db())
    return render_template("schema.html", tables=tables, objects=objects)


# ---------------------------------------------------------------------------
# JSON API
# ---------------------------------------------------------------------------
@app.get("/api/restaurants")
def api_restaurants():
    a = request.args
    return jsonify(services.list_restaurants(get_db(), a.get("q"), a.get("cuisine", type=int),
                                             a.get("area", type=int), a.get("sort", "popular")))


@app.post("/api/quote")
@login_required
def api_quote():
    d = request.get_json(force=True)
    return jsonify(services.quote(get_db(), session["customer_id"], d["restaurant_id"], d["address_id"],
                                  d["items"], d.get("coupon")))


@app.post("/api/orders")
@login_required
def api_place_order():
    d = request.get_json(force=True)
    oid = services.place_order(get_db(), session["customer_id"], d["restaurant_id"], d["address_id"], d["items"],
                               d.get("payment_method"), d.get("coupon"), d.get("instructions"))
    return jsonify(order_id=oid, track_url=url_for("track", oid=oid)), 201


@app.post("/api/addresses")
@login_required
def api_add_address():
    d = request.get_json(force=True)
    if not d.get("line1") or not d.get("area_id"):
        raise ServiceError("Address and area are required")
    aid = services.add_address(get_db(), session["customer_id"], d.get("label", "Other"), d["line1"], d["area_id"])
    return jsonify(address_id=aid), 201


@app.get("/api/orders/<int:oid>")
def api_order(oid):
    o = services.order_detail(get_db(), oid)
    return jsonify(o) if o else (jsonify(error="Not found"), 404)


@app.post("/api/orders/<int:oid>/cancel")
def api_cancel(oid):
    d = request.get_json(silent=True) or {}
    services.cancel_order(get_db(), oid, d.get("reason") or "Customer cancelled")
    return jsonify(services.order_detail(get_db(), oid))


@app.post("/api/orders/<int:oid>/advance")
def api_advance(oid):
    status = services.advance_order(get_db(), oid)
    return jsonify(status=status)


@app.post("/api/orders/<int:oid>/assign")
def api_assign(oid):
    a = services.assign_agent(get_db(), oid, int(request.get_json(force=True)["agent_id"]))
    return jsonify(agent=a)


@app.post("/api/orders/<int:oid>/review")
@login_required
def api_review(oid):
    d = request.get_json(force=True)
    services.add_review(get_db(), oid, session["customer_id"], d["food_rating"], d["delivery_rating"],
                        d.get("comment"))
    return jsonify(ok=True), 201


@app.get("/api/admin/board")
def api_board():
    conn = get_db()
    return jsonify(orders=services.active_orders(conn), agents=services.free_agents(conn),
                   kpi=services.kpis(conn))


@app.post("/api/admin/autopilot")
def api_autopilot():
    return jsonify(moved=services.autopilot(get_db()))


@app.get("/api/analytics")
def api_analytics():
    conn = get_db()
    out = {}
    for qid in ["Q01", "Q03", "Q06", "Q08", "Q11", "Q18", "Q19", "Q05"]:
        out[qid] = {**db.run_query(conn, QUERY_BY_ID[qid]["sql"]), "title": QUERY_BY_ID[qid]["title"],
                    "chart": QUERY_BY_ID[qid]["chart"]}
    return jsonify(out)


@app.get("/api/sql/<qid>")
def api_sql(qid):
    q = QUERY_BY_ID.get(qid.upper())
    if not q:
        return jsonify(error="Unknown query"), 404
    return jsonify({**q, **db.run_query(get_db(), q["sql"])})


_READONLY = re.compile(r"^\s*(WITH|SELECT|EXPLAIN|PRAGMA\s+table_info)\b", re.I)


@app.post("/api/sql/run")
def api_sql_run():
    sql = (request.get_json(force=True).get("sql") or "").strip().rstrip(";")
    if not _READONLY.match(sql) or ";" in sql:
        return jsonify(error="Only a single SELECT / WITH / EXPLAIN query is allowed here"), 400
    conn = db.connect(readonly=True)  # opened read-only: writes are impossible
    try:
        return jsonify(db.run_query(conn, sql, limit=500))
    except sqlite3.Error as e:
        return jsonify(error=str(e)), 400
    finally:
        conn.close()


if __name__ == "__main__":
    if not db.db_path().exists():
        print("Building database from sql/*.sql ...")
        db.build_database()
    port = int(os.environ.get("PORT", 5050))
    print(f"\n  FoodFlow is running ->  http://127.0.0.1:{port}\n")
    app.run(host="127.0.0.1", port=port, debug=os.environ.get("FLASK_DEBUG") == "1")
