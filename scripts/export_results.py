"""
Runs every analysis query and saves the results as CSV files (for the report),
plus PNG charts of the key findings.

    python scripts/export_results.py

Output: docs/results/Q01_peak_ordering_hours.csv ... and docs/charts/*.png
(charts need matplotlib: pip install matplotlib - CSVs work without it)
"""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from foodflow import db  # noqa: E402

BRAND, BLUE, ORANGE, GREY = "#e8492f", "#257de0", "#f47230", "#737983"


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:40]


def export_csv(conn, queries, out):
    out.mkdir(parents=True, exist_ok=True)
    results = {}
    for q in queries:
        r = db.run_query(conn, q["sql"], limit=100000)
        results[q["id"]] = r
        with open(out / f"{q['id']}_{slug(q['title'])}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(r["columns"])
            w.writerows(r["rows"])
        print(f"  {q['id']} {q['title']:<50} {len(r['rows']):>4} rows")
    return results


def charts(results, out):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed - skipping charts (pip install matplotlib)")
        return
    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": "#cfc8c0", "axes.grid": True, "grid.color": "#efe9e3",
                         "axes.axisbelow": True, "figure.dpi": 150})

    def col(r, name):
        i = r["columns"].index(name)
        return [row[i] for row in r["rows"]]

    # 1. Peak hours
    r = results["Q01"]
    fig, ax = plt.subplots(figsize=(8, 3.4))
    ax.bar([h[:2] for h in col(r, "hour")], col(r, "orders"), color=BRAND, width=0.7)
    ax.set_title("Orders by hour of day", loc="left", fontweight="bold")
    ax.set_xlabel("Hour"); ax.set_ylabel("Orders")
    fig.tight_layout(); fig.savefig(out / "peak_hours.png"); plt.close(fig)

    # 2. Kitchen vs road time by hour (stacked)
    r = results["Q06"]
    hours = [h[:2] for h in col(r, "hour")]
    k, rd = col(r, "kitchen_min"), col(r, "road_min")
    fig, ax = plt.subplots(figsize=(8, 3.4))
    ax.bar(hours, k, color=BLUE, width=0.7, label="Kitchen (placed to pick-up)")
    ax.bar(hours, rd, bottom=k, color=ORANGE, width=0.7, label="Road (pick-up to door)")
    ax.set_title("Average delivery time by hour (minutes)", loc="left", fontweight="bold")
    ax.legend(frameon=False, loc="upper left"); ax.set_ylabel("Minutes")
    fig.tight_layout(); fig.savefig(out / "delivery_time_by_hour.png"); plt.close(fig)

    # 3. Daily revenue + 7 day average
    r = results["Q08"]
    days = col(r, "order_date")
    fig, ax = plt.subplots(figsize=(8, 3.4))
    ax.plot(days, col(r, "revenue"), color=BLUE, alpha=0.45, lw=1.2, label="Daily revenue")
    ax.plot(days, col(r, "revenue_7d_avg"), color=ORANGE, lw=2.4, label="7-day moving average")
    ax.set_xticks(days[::14]); ax.set_xticklabels([d[5:] for d in days[::14]])
    ax.set_title("Daily revenue (Rs) - Sep to Nov 2026", loc="left", fontweight="bold")
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout(); fig.savefig(out / "daily_revenue.png"); plt.close(fig)

    # 4. Top restaurants
    r = results["Q03"]
    names, rev = col(r, "restaurant")[::-1], [v / 1000 for v in col(r, "revenue")[::-1]]
    fig, ax = plt.subplots(figsize=(8, 3.8))
    ax.barh(names, rev, color=BRAND, height=0.6)
    for y, v in enumerate(rev):
        ax.text(v + 2, y, f"{v:.0f}k", va="center", fontsize=9, color=GREY)
    ax.set_title("Top 10 restaurants by revenue (Rs thousand)", loc="left", fontweight="bold")
    ax.grid(axis="y", visible=False)
    fig.tight_layout(); fig.savefig(out / "top_restaurants.png"); plt.close(fig)

    # 5. Index benchmark (if available)
    bench = ROOT / "docs" / "results" / "index_benchmark.csv"
    if bench.exists():
        with open(bench, encoding="utf-8") as f:
            rows = [x for x in csv.DictReader(f) if "Full analytics" not in x["query"]]
        fig, ax = plt.subplots(figsize=(8, 3.6))
        labels = [x["query"].split(" (")[0] for x in rows][::-1]
        ax.barh([y + 0.2 for y in range(len(rows))], [float(x["without_ms"]) for x in rows][::-1],
                height=0.4, color=GREY, label="Without indexes")
        ax.barh([y - 0.2 for y in range(len(rows))], [float(x["with_ms"]) for x in rows][::-1],
                height=0.4, color=BLUE, label="With indexes")
        ax.set_yticks(range(len(rows))); ax.set_yticklabels(labels)
        ax.set_xlabel("Median query time (ms)")
        ax.set_title("Index benchmark on 75,000 orders", loc="left", fontweight="bold", pad=24)
        ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2); ax.grid(axis="y", visible=False)
        fig.tight_layout(); fig.savefig(out / "index_benchmark.png"); plt.close(fig)
    print(f"  charts written to {out}")


def main():
    conn = db.connect()
    queries = db.load_queries()
    results = export_csv(conn, queries, ROOT / "docs" / "results")
    charts(results, ROOT / "docs" / "charts")


if __name__ == "__main__":
    main()
