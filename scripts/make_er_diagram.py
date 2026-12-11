"""
Draws the ER diagram straight from the live database schema (PRAGMA info),
so the picture can never go out of date.

    python scripts/make_er_diagram.py

Writes docs/er_diagram.dot and, if Graphviz `dot` is installed,
docs/er_diagram.svg, docs/er_diagram.png and static/img/er_diagram.svg.
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from foodflow import db  # noqa: E402

GROUPS = {  # colour per business area
    "customers": "#fde8e4", "addresses": "#fde8e4", "areas": "#eef2f7",
    "restaurants": "#fff3dc", "cuisines": "#fff3dc", "restaurant_cuisines": "#fff3dc",
    "menu_items": "#fff3dc", "menu_categories": "#fff3dc",
    "orders": "#e3f0ff", "order_items": "#e3f0ff", "order_status_history": "#e3f0ff",
    "order_statuses": "#e3f0ff", "order_status_flow": "#e3f0ff",
    "payments": "#e4f6ee", "coupons": "#e4f6ee", "reviews": "#e4f6ee", "delivery_agents": "#efe9fb",
}


def build_dot(conn):
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid")]
    out = ['digraph ER {', '  graph [rankdir=LR, splines=true, nodesep=0.45, ranksep=1.1, pad=0.3, '
           'fontname="Helvetica", bgcolor="white"];',
           '  node [shape=plain, fontname="Helvetica", fontsize=10];',
           '  edge [color="#8a8f98", arrowsize=0.8, fontname="Helvetica", fontsize=9];']
    edges = []
    for t in tables:
        cols = conn.execute(f"PRAGMA table_info({t})").fetchall()
        fks = {f[3]: (f[2], f[4]) for f in conn.execute(f"PRAGMA foreign_key_list({t})").fetchall()}
        rows = []
        for c in cols:
            name, ctype, pk = c[1], c[2].lower(), c[5]
            key = "PK" if pk else ""
            if name in fks:
                key = (key + " FK").strip()
            label = f"<b>{name}</b>" if pk else name
            rows.append(f'<tr><td align="left" port="{name}">{f'<font color="#b33a1e">{key}</font>' if key else " "}</td>'
                        f'<td align="left">{label}</td><td align="left"><font color="#7a7f87">{ctype}</font></td></tr>')
        fill = GROUPS.get(t, "#f4f4f4")
        out.append(f'  {t} [label=<<table border="0" cellborder="1" cellspacing="0" cellpadding="4" color="#c9ccd1">'
                   f'<tr><td colspan="3" bgcolor="{fill}"><b>{t}</b></td></tr>{"".join(rows)}</table>>];')
        for col, (ref_table, _ref_col) in fks.items():
            edges.append(f'  {ref_table} -> {t}:{col} [dir=both, arrowtail=teetee, arrowhead=crow];')
    out += sorted(set(edges))
    out.append("}")
    return "\n".join(out)


def main():
    conn = db.connect()
    dot = build_dot(conn)
    docs = ROOT / "docs"
    (docs / "er_diagram.dot").write_text(dot, encoding="utf-8")
    print("wrote docs/er_diagram.dot")
    if not shutil.which("dot"):
        print("Graphviz not installed - paste the .dot file into https://dreampuf.github.io/GraphvizOnline")
        return
    for fmt in ("svg", "png"):
        args = ["dot", f"-T{fmt}", str(docs / "er_diagram.dot"), "-o", str(docs / f"er_diagram.{fmt}")]
        if fmt == "png":
            args.insert(1, "-Gdpi=150")
        subprocess.run(args, check=True)
        print(f"wrote docs/er_diagram.{fmt}")
    img = ROOT / "static" / "img"
    img.mkdir(parents=True, exist_ok=True)
    shutil.copy(docs / "er_diagram.svg", img / "er_diagram.svg")


if __name__ == "__main__":
    main()
