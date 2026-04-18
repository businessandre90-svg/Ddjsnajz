"""Cleaning-companies scraper.

Two sources are implemented:

1. ``overpass`` – OpenStreetMap Overpass API. Public, legal, returns nodes
   tagged ``shop=cleaning`` / ``office=cleaning`` / ``craft=cleaning`` etc.
2. ``pagesjaunes`` – best-effort HTML scrape of pagesjaunes.fr. Respect the
   site's ToS; keep rate low and do not hammer.

Usage::

    python scraper.py overpass
    python scraper.py pagesjaunes --where "Paris" --pages 3
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Iterable

import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "companies.db"

UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# Rough region lookup by lat/lon using département prefix on postal codes.
DEPT_TO_REGION = {
    "01": "Auvergne-Rhône-Alpes", "03": "Auvergne-Rhône-Alpes", "07": "Auvergne-Rhône-Alpes",
    "15": "Auvergne-Rhône-Alpes", "26": "Auvergne-Rhône-Alpes", "38": "Auvergne-Rhône-Alpes",
    "42": "Auvergne-Rhône-Alpes", "43": "Auvergne-Rhône-Alpes", "63": "Auvergne-Rhône-Alpes",
    "69": "Auvergne-Rhône-Alpes", "73": "Auvergne-Rhône-Alpes", "74": "Auvergne-Rhône-Alpes",
    "21": "Bourgogne-Franche-Comté", "25": "Bourgogne-Franche-Comté", "39": "Bourgogne-Franche-Comté",
    "58": "Bourgogne-Franche-Comté", "70": "Bourgogne-Franche-Comté", "71": "Bourgogne-Franche-Comté",
    "89": "Bourgogne-Franche-Comté", "90": "Bourgogne-Franche-Comté",
    "22": "Bretagne", "29": "Bretagne", "35": "Bretagne", "56": "Bretagne",
    "18": "Centre-Val de Loire", "28": "Centre-Val de Loire", "36": "Centre-Val de Loire",
    "37": "Centre-Val de Loire", "41": "Centre-Val de Loire", "45": "Centre-Val de Loire",
    "2A": "Corse", "2B": "Corse",
    "08": "Grand Est", "10": "Grand Est", "51": "Grand Est", "52": "Grand Est",
    "54": "Grand Est", "55": "Grand Est", "57": "Grand Est", "67": "Grand Est",
    "68": "Grand Est", "88": "Grand Est",
    "02": "Hauts-de-France", "59": "Hauts-de-France", "60": "Hauts-de-France",
    "62": "Hauts-de-France", "80": "Hauts-de-France",
    "75": "Île-de-France", "77": "Île-de-France", "78": "Île-de-France",
    "91": "Île-de-France", "92": "Île-de-France", "93": "Île-de-France",
    "94": "Île-de-France", "95": "Île-de-France",
    "14": "Normandie", "27": "Normandie", "50": "Normandie", "61": "Normandie", "76": "Normandie",
    "16": "Nouvelle-Aquitaine", "17": "Nouvelle-Aquitaine", "19": "Nouvelle-Aquitaine",
    "23": "Nouvelle-Aquitaine", "24": "Nouvelle-Aquitaine", "33": "Nouvelle-Aquitaine",
    "40": "Nouvelle-Aquitaine", "47": "Nouvelle-Aquitaine", "64": "Nouvelle-Aquitaine",
    "79": "Nouvelle-Aquitaine", "86": "Nouvelle-Aquitaine", "87": "Nouvelle-Aquitaine",
    "09": "Occitanie", "11": "Occitanie", "12": "Occitanie", "30": "Occitanie",
    "31": "Occitanie", "32": "Occitanie", "34": "Occitanie", "46": "Occitanie",
    "48": "Occitanie", "65": "Occitanie", "66": "Occitanie", "81": "Occitanie", "82": "Occitanie",
    "44": "Pays de la Loire", "49": "Pays de la Loire", "53": "Pays de la Loire",
    "72": "Pays de la Loire", "85": "Pays de la Loire",
    "04": "Provence-Alpes-Côte d'Azur", "05": "Provence-Alpes-Côte d'Azur",
    "06": "Provence-Alpes-Côte d'Azur", "13": "Provence-Alpes-Côte d'Azur",
    "83": "Provence-Alpes-Côte d'Azur", "84": "Provence-Alpes-Côte d'Azur",
}


def region_from_postal(postal: str | None) -> str | None:
    if not postal:
        return None
    postal = postal.strip().replace(" ", "")
    if postal.upper().startswith(("2A", "2B")):
        return DEPT_TO_REGION.get(postal[:2].upper())
    return DEPT_TO_REGION.get(postal[:2])


def upsert(conn: sqlite3.Connection, rows: Iterable[dict]) -> int:
    n = 0
    for row in rows:
        try:
            conn.execute(
                """
                INSERT OR IGNORE INTO companies
                (name, phone, city, postal_code, region, address, latitude, longitude, website, source, scraped_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row.get("name"),
                    row.get("phone"),
                    row.get("city"),
                    row.get("postal_code"),
                    row.get("region") or region_from_postal(row.get("postal_code")),
                    row.get("address"),
                    row.get("latitude"),
                    row.get("longitude"),
                    row.get("website"),
                    row.get("source"),
                    row.get("scraped_at") or datetime.utcnow().isoformat(timespec="seconds"),
                ),
            )
            n += conn.total_changes and 1 or 0
        except sqlite3.Error as exc:
            print(f"sqlite error: {exc}", file=sys.stderr)
    conn.commit()
    return n


# ---------------------------------------------------------------------------
# Overpass (OpenStreetMap)
# ---------------------------------------------------------------------------

OVERPASS_QUERY = """
[out:json][timeout:120];
area["ISO3166-1"="FR"][admin_level=2]->.fr;
(
  node["shop"="cleaning"](area.fr);
  node["office"="cleaning"](area.fr);
  node["craft"="cleaning"](area.fr);
  node["amenity"="cleaning"](area.fr);
);
out center tags;
"""


def fetch_overpass() -> list[dict]:
    print("Querying Overpass API…")
    resp = requests.post(
        OVERPASS_URL,
        data={"data": OVERPASS_QUERY},
        headers={"User-Agent": UA},
        timeout=180,
    )
    resp.raise_for_status()
    data = resp.json()
    now = datetime.utcnow().isoformat(timespec="seconds")
    rows = []
    for el in data.get("elements", []):
        tags = el.get("tags", {})
        name = tags.get("name")
        if not name:
            continue
        rows.append(
            {
                "name": name,
                "phone": tags.get("phone") or tags.get("contact:phone"),
                "city": tags.get("addr:city"),
                "postal_code": tags.get("addr:postcode"),
                "address": " ".join(
                    x
                    for x in (tags.get("addr:housenumber"), tags.get("addr:street"))
                    if x
                ) or None,
                "latitude": el.get("lat"),
                "longitude": el.get("lon"),
                "website": tags.get("website") or tags.get("contact:website"),
                "source": "overpass",
                "scraped_at": now,
            }
        )
    print(f"  received {len(rows)} companies")
    return rows


# ---------------------------------------------------------------------------
# Pages Jaunes (best-effort HTML)
# ---------------------------------------------------------------------------

PJ_SEARCH = "https://www.pagesjaunes.fr/annuaire/chercherlespros"


def fetch_pagesjaunes(where: str, pages: int = 3, delay: float = 3.0) -> list[dict]:
    """Scrape Pages Jaunes cleaning company listings for a given location.

    Pages Jaunes has aggressive anti-bot protection (DataDome). This function
    is a best-effort baseline — if the site returns a captcha page, results
    will be empty and you should fall back to Overpass or another source.
    """
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept-Language": "fr-FR,fr;q=0.9"})
    now = datetime.utcnow().isoformat(timespec="seconds")
    out: list[dict] = []

    for page in range(1, pages + 1):
        params = {"quoiqui": "entreprise de nettoyage", "ou": where, "page": page}
        print(f"Pages Jaunes: {where} page {page}")
        try:
            resp = session.get(PJ_SEARCH, params=params, timeout=30)
        except requests.RequestException as exc:
            print(f"  request failed: {exc}", file=sys.stderr)
            break
        if resp.status_code != 200:
            print(f"  HTTP {resp.status_code} — stopping")
            break
        soup = BeautifulSoup(resp.text, "lxml")
        cards = soup.select("li.bi, article.bi")
        if not cards:
            print("  no cards parsed (likely blocked / captcha)")
            break
        for card in cards:
            name_el = card.select_one(".denomination-links, .bi-denomination, h3")
            name = name_el.get_text(strip=True) if name_el else None
            if not name:
                continue
            phone_el = card.select_one(".coord-numero, .number-contact, .bi-contact-tel")
            phone = phone_el.get_text(strip=True) if phone_el else None
            addr_el = card.select_one(".bi-address, .adresse, address")
            address_text = addr_el.get_text(" ", strip=True) if addr_el else ""
            m = re.search(r"(\d{5})\s+([A-Za-zÀ-ÿ'\- ]+)", address_text)
            postal = m.group(1) if m else None
            city = m.group(2).strip() if m else where
            website_el = card.select_one("a[data-pjlb][href*='http']")
            website = website_el["href"] if website_el and website_el.has_attr("href") else None
            out.append(
                {
                    "name": name,
                    "phone": phone,
                    "address": address_text or None,
                    "postal_code": postal,
                    "city": city,
                    "website": website,
                    "source": "pagesjaunes",
                    "scraped_at": now,
                }
            )
        time.sleep(delay)

    print(f"  collected {len(out)} listings")
    return out


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("overpass", help="Fetch from OpenStreetMap Overpass")

    pj = sub.add_parser("pagesjaunes", help="Scrape Pages Jaunes")
    pj.add_argument("--where", required=True, help="City or region, e.g. 'Paris'")
    pj.add_argument("--pages", type=int, default=3)
    pj.add_argument("--delay", type=float, default=3.0)

    args = parser.parse_args()

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS companies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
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
            scraped_at TEXT,
            UNIQUE(name, city, phone)
        )
        """
    )

    if args.cmd == "overpass":
        rows = fetch_overpass()
    else:
        rows = fetch_pagesjaunes(args.where, args.pages, args.delay)

    inserted = upsert(conn, rows)
    print(f"Inserted/updated {inserted} rows (DB: {DB_PATH})")


if __name__ == "__main__":
    main()
