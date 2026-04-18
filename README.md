# Chasseur Propreté

Site qui affiche, sur une carte de France, les **entreprises de nettoyage
sans site web**. Nom, téléphone, ville, région – filtrage par région et
recherche texte.

## ⚠️ Avertissement légal

- **Google Maps / Pages Jaunes interdisent le scraping** dans leurs CGU.
  Scraper ces services peut entraîner le blocage de votre IP et des
  poursuites civiles.
- Ce projet fournit :
  1. **Overpass API (OpenStreetMap)** — source **légale et gratuite** (✅
     recommandée par défaut).
  2. Un scraper Pages Jaunes *best-effort* fourni pour usage éducatif /
     responsable. Il sera bloqué par DataDome dans la plupart des cas ;
     utilisez Overpass pour des résultats fiables à l'échelle de la France.
- Pour Google Maps, utilisez l'**API Places** officielle (payante) — ce
  projet n'y touche pas.
- Respectez toujours le RGPD : les données de contact professionnelles
  peuvent être collectées, mais leur réutilisation commerciale (prospection)
  doit suivre la législation (opt-out, CNIL, etc.).

## Lancer en local

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Peupler la base via OpenStreetMap (recommandé) :
python scraper.py overpass

# ou tenter Pages Jaunes pour une ville :
python scraper.py pagesjaunes --where "Paris" --pages 3

# Démarrer le serveur :
python app.py
```

Puis ouvrir <http://localhost:5000>.

Au premier démarrage, si la base est vide, le fichier `data/seed.json`
(~35 entreprises de démo à travers la France) est inséré pour que
l'interface soit immédiatement utilisable.

## Architecture

```
app.py              Flask + API JSON (/api/companies, /api/regions, /api/stats)
scraper.py          Scrapers Overpass (OSM) et Pages Jaunes
templates/          Page principale
static/css          Style inspiré du visuel fourni
static/js           Logique frontend + Leaflet (carte + markers clusters)
data/seed.json      Données de démonstration
data/companies.db   SQLite (généré, git-ignoré)
```

## Filtres côté API

- `?no_site=1` (défaut) : uniquement les entreprises **sans site web**
- `?region=Île-de-France`
- `?q=paris`
- `?limit=2000`

## Feuille de route

- Ajouter un second scraper via l'API INSEE Sirene (open data) pour
  enrichir avec SIREN / code NAF (8121Z = nettoyage courant des bâtiments).
- Export CSV / prospection par région.
- Authentification + favoris persistants.
