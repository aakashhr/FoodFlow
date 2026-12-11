"""Database helpers: connection, (re)build, and the SQL query bank."""
import os
import re
import sqlite3
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = ROOT / "sql"
DEFAULT_DB = ROOT / "data" / "foodflow.db"
BUILD_FILES = ["01_schema.sql", "02_seed_data.sql", "03_indexes.sql", "04_views.sql", "05_triggers.sql"]


def db_path() -> Path:
    return Path(os.environ.get("FOODFLOW_DB", DEFAULT_DB))


def connect(path=None, readonly=False) -> sqlite3.Connection:
    path = Path(path or db_path())
    if readonly:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
    else:
        conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def build_database(path=None, files=None, verbose=True) -> Path:
    """Create a fresh database by running the numbered SQL files in order."""
    path = Path(path or db_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(path)
    for name in files or BUILD_FILES:
        t0 = time.perf_counter()
        conn.executescript((SQL_DIR / name).read_text(encoding="utf-8"))
        if verbose:
            print(f"  ran {name:<24} {1000 * (time.perf_counter() - t0):8.1f} ms")
    conn.execute("ANALYZE")
    conn.commit()
    conn.close()
    return path


# ---------------------------------------------------------------------------
# Query bank: parses sql/06_analysis_queries.sql
# ---------------------------------------------------------------------------
_META = re.compile(r"^--\s*@(\w+):\s*(.*)$")


def load_queries(path=None):
    text = Path(path or SQL_DIR / "06_analysis_queries.sql").read_text(encoding="utf-8")
    blocks = re.split(r"(?m)^(?=--\s*@id:)", text)[1:]
    queries = []
    for block in blocks:
        meta, sql_lines = {}, []
        for line in block.splitlines():
            m = _META.match(line)
            if m and not sql_lines:
                meta[m.group(1)] = m.group(2).strip()
            elif line.strip() or sql_lines:
                sql_lines.append(line)
        sql = "\n".join(sql_lines).strip().rstrip(";").strip()
        chart = None
        if meta.get("chart"):
            kind, x, ys = meta["chart"].split("|")
            chart = {"type": kind, "x": x, "y": ys.split(",")}
        queries.append({"id": meta["id"], "title": meta.get("title", ""), "question": meta.get("question", ""),
                        "concepts": meta.get("concepts", ""), "chart": chart, "sql": sql})
    return queries


def run_query(conn, sql, params=(), limit=1000):
    t0 = time.perf_counter()
    cur = conn.execute(sql, params)
    cols = [d[0] for d in cur.description] if cur.description else []
    rows = [list(r) for r in cur.fetchmany(limit)]
    ms = (time.perf_counter() - t0) * 1000
    return {"columns": cols, "rows": rows, "ms": round(ms, 2), "truncated": len(rows) == limit}
