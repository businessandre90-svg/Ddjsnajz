"""Flask app serving the cleaning companies map."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from flask import Flask, jsonify, render_template, request

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "companies.db"

app = Flask(__name__)


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS companies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                siren TEXT UNIQUE,
                name TEXT NOT NULL,
                phone TEXT,
                city TEXT,
                postal_code TEXT,
                region TEXT,
                address TEXT,
                latitude REAL,
                longitude REAL,
                website TEXT,
                source TEXT,
                scraped_at TEXT
            )
            """
        )
        conn.commit()


def seed_if_empty() -> None:
    seed_path = BASE_DIR / "data" / "seed.json"
    if not seed_path.exists():
        return
    with get_db() as conn:
        count = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
        if count > 0:
            return
        seed = json.loads(seed_path.read_text(encoding="utf-8"))
        for row in seed:
            conn.execute(
                """
                INSERT OR IGNORE INTO companies
                (siren, name, phone, city, postal_code, region, address, latitude, longitude, website, source, scraped_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row.get("siren"),
                    row.get("name"),
                    row.get("phone"),
                    row.get("city"),
                    row.get("postal_code"),
                    row.get("region"),
                    row.get("address"),
                    row.get("latitude"),
                    row.get("longitude"),
                    row.get("website"),
                    row.get("source", "seed"),
                    row.get("scraped_at"),
                ),
            )
        conn.commit()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/companies")
def list_companies():
    """Return cleaning companies, optionally filtered.

    Query params:
        region  – région name (e.g. "Île-de-France")
        no_site – if "1", only companies without a website (default: 1)
        q       – text search on name / city
        limit   – max rows (default 2000)
    """
    region = request.args.get("region")
    no_site = request.args.get("no_site", "1") == "1"
    q = request.args.get("q", "").strip()
    limit = int(request.args.get("limit", 2000))

    sql = "SELECT * FROM companies WHERE 1=1"
    params: list = []
    if no_site:
        sql += " AND (website IS NULL OR website = '')"
    if region and region.lower() != "toutes":
        sql += " AND region = ?"
        params.append(region)
    if q:
        sql += " AND (name LIKE ? OR city LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%"])
    sql += " ORDER BY scraped_at DESC LIMIT ?"
    params.append(limit)

    with get_db() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

    return jsonify({"count": len(rows), "companies": rows})


@app.route("/api/stats")
def stats():
    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
        no_site = conn.execute(
            "SELECT COUNT(*) FROM companies WHERE website IS NULL OR website = ''"
        ).fetchone()[0]
        by_region = [
            dict(r)
            for r in conn.execute(
                "SELECT region, COUNT(*) AS n FROM companies "
                "WHERE website IS NULL OR website = '' "
                "GROUP BY region ORDER BY n DESC"
            ).fetchall()
        ]
    return jsonify({"total": total, "no_site": no_site, "by_region": by_region})


@app.route("/api/regions")
def regions():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT DISTINCT region FROM companies WHERE region IS NOT NULL ORDER BY region"
        ).fetchall()
    return jsonify([r["region"] for r in rows])


if __name__ == "__main__":
    init_db()
    seed_if_empty()
    app.run(host="0.0.0.0", port=5000, debug=True)
