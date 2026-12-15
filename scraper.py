import hashlib
import json
import os
import re
from datetime import datetime, timedelta
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/125.0 Mobile Safari/537.36"
}

STYLES_MAP = {
    "sbk": ["sbk", "salsa", "bachata", "kizomba"],
    "rock": ["rock", "jive", "boogie", "swing", "lindy"],
    "salon": ["valse", "salon", "tango", "chacha", "paso", "quickstep"],
}

CITIES = [
    "toulouse", "blagnac", "colomiers", "tournefeuille", "labege",
    "ramonville", "balma", "l'union", "saint-orens", "castanet",
    "cugnaux", "muret", "la salvetat", "aucamville", "portet"
]


def make_event_id(title: str, url: str) -> str:
    norm = re.sub(r"\W+", "", title.lower())[:50] + "|" + url.strip()
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:12]


def load_previous_seen(path: str = "events.json") -> dict[str, str]:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {
            ev["id"]: ev["first_seen"]
            for ev in data.get("events", [])
            if "id" in ev and "first_seen" in ev
        }
    except Exception:
        return {}


def detect_category(text: str) -> tuple[str, str]:
    t = text.lower()
    matched_cats = []
    matched_labels = []
    for cat, keywords in STYLES_MAP.items():
        found = [k.capitalize() for k in keywords if k in t]
        if found:
            matched_cats.append(cat)
            matched_labels.extend(found)
    if not matched_cats:
        return "", ""
    return matched_cats[0], " • ".join(dict.fromkeys(matched_labels))


def scrape_rdvdanse() -> list[dict]:
    url = "https://www.rdvdanse.com/agenda-danse-31-haute-garonne.html"
    results = []
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        for block in soup.select("article, .event, .liste_agenda tr, .agenda-item, li"):
            raw = " ".join(block.get_text(" ", strip=True).split())
            if len(raw) < 25 or len(raw) > 550:
                continue
            if not any(c in raw.lower() for c in CITIES):
                continue
            cat, styles = detect_category(raw)
            if not cat:
                continue
            a = block.find("a", href=True)
            link = urljoin(url, a["href"]) if a else url
            title = a.get_text(" ", strip=True) if a and len(a.get_text(strip=True)) > 5 else raw[:80]
            results.append({
                "title": title,
                "category": cat,
                "styles": styles,
                "date": "À venir (voir annonce)",
                "location": "Toulouse / Haute-Garonne",
                "price": "",
                "details": raw[:280],
                "source": "RDV Danse 31",
                "url": link,
            })
    except Exception as e:
        print(f"[WARN] RDV Danse: {e}")
    return results


def scrape_ouvibrer() -> list[dict]:
    url = "https://www.ouvibrer.com/toulouse/danse"
    results = []
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        for card in soup.select("article, .card, .event-item, .listing-item"):
            raw = " ".join(card.get_text(" ", strip=True).split())
            if len(raw) < 20 or len(raw) > 550:
                continue
            cat, styles = detect_category(raw)
            if not cat:
                continue
            a = card.find("a", href=True)
            link = urljoin(url, a["href"]) if a else url
            heading = card.find(["h2", "h3", "h4"])
            title = heading.get_text(" ", strip=True) if heading else raw[:80]
            results.append({
                "title": title,
                "category": cat,
                "styles": styles,
                "date": "Cette semaine",
                "location": "Toulouse",
                "price": "",
                "details": raw[:280],
                "source": "OuVibrer Toulouse",
                "url": link,
            })
    except Exception as e:
        print(f"[WARN] OuVibrer: {e}")
    return results


def main():
    previous_seen = load_previous_seen()
    now = datetime.now()
    now_iso = now.isoformat(timespec="seconds")

    recurring = [
        {
            "title": "Soirée SBK / Latino — Puerto Habana",
            "category": "sbk",
            "styles": "Salsa • Bachata • Kizomba",
            "date": "Jeudi • 21h30",
            "location": "Puerto Habana, Port Saint-Étienne, Toulouse",
            "price": "Selon soirée",
            "details": "Soirée latino hebdomadaire. Vérifier le thème du jeudi sur leurs réseaux.",
            "source": "Récurrent Toulouse",
            "url": "https://www.rdvdanse.com/agenda-danse-31-haute-garonne.html",
            "is_recurring": True,
        },
        {
            "title": "Soirée Multi-Danses — King Louis Club",
            "category": "rock",
            "styles": "Rock • Jive • Salon • SBK",
            "date": "Vendredi & Samedi • 21h30",
            "location": "La Salvetat-Saint-Gilles",
            "price": "Voir programme",
            "details": "Soirées multi-salles (Rock/Salon et SBK selon programmation).",
            "source": "Récurrent Toulouse",
            "url": "https://www.rdvdanse.com/agenda-danse-31-haute-garonne.html",
            "is_recurring": True,
        },
    ]

    raw_events = scrape_rdvdanse() + scrape_ouvibrer()
    seen_keys = set()
    final_events = []

    for ev in raw_events:
        key = re.sub(r"\W+", "", ev["title"].lower())[:35]
        if not key or key in seen_keys:
            continue
        seen_keys.add(key)

        ev_id = make_event_id(ev["title"], ev["url"])
        first_seen = previous_seen.get(ev_id, now_iso)
        try:
            age = now - datetime.fromisoformat(first_seen)
            is_new = age <= timedelta(hours=48)
        except ValueError:
            is_new = True

        ev["id"] = ev_id
        ev["first_seen"] = first_seen
        ev["is_new"] = is_new
        ev["is_recurring"] = False
        final_events.append(ev)

    final_events.sort(key=lambda x: x["first_seen"], reverse=True)

    for rec in recurring:
        rec["id"] = make_event_id(rec["title"], rec["location"])
        rec["first_seen"] = previous_seen.get(rec["id"], "2026-01-01T00:00:00")
        rec["is_new"] = False
        final_events.append(rec)

    payload = {
        "updated_at": now.strftime("%d/%m/%Y à %H:%M"),
        "events": final_events,
    }

    with open("events.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"OK: {len(final_events)} événements enregistrés")


if __name__ == "__main__":
    main()
