"""Sites d'offres en télétravail mis à jour chaque jour (API publiques, sans clé).

Complète le fil mensuel « Who is hiring » de HN, qui n'a de nouvelles offres
qu'au début de chaque mois. Chaque source renvoie des offres normalisées :
  {url, company, title, location, level, text, published (datetime UTC), apply, source}
Une source en panne est ignorée : les autres continuent.
"""

import html
import re
from datetime import datetime, timezone

import hunter

HIMALAYAS = "https://himalayas.app/jobs/api/search"
JOBICY = "https://jobicy.com/api/v2/remote-jobs"
REMOTIVE = "https://remotive.com/api/remote-jobs"


def _clean(raw):
    text = re.sub(r"<(?:br|p|li)[^>]*>", "\n", raw or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"[ \t]+", " ", html.unescape(text)).strip()


def _dt(value):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc)
    try:
        d = datetime.fromisoformat(str(value).replace("Z", "+00:00").replace(" ", "T"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def himalayas(keyword):
    """Recherche limitée aux offres ouvertes dans le monde entier."""
    out = []
    for page in (1, 2):
        data = hunter.http_get_json(HIMALAYAS, {"q": keyword, "worldwide": "true", "page": page},
                                    timeout=30)
        for j in data.get("jobs", []):
            if j.get("locationRestrictions"):
                continue
            out.append({
                "url": j.get("applicationLink") or j.get("guid"),
                "company": j.get("companyName", ""),
                "title": j.get("title", ""),
                "location": "Monde entier",
                "level": ", ".join(j.get("seniority") or []),
                "text": _clean(j.get("description") or j.get("excerpt")),
                "published": _dt(j.get("pubDate")),
                "apply": j.get("applicationLink") or j.get("guid"),
                "source": "Himalayas",
            })
        if len(data.get("jobs", [])) < 20:
            break
    return out


def jobicy(keyword):
    """« anywhere » = monde entier ; « emea » couvre l'Europe et l'Afrique."""
    out = []
    for geo in ("anywhere", "emea"):
        data = hunter.http_get_json(JOBICY, {"count": 100, "geo": geo, "tag": keyword}, timeout=30)
        for j in data.get("jobs", []):
            out.append({
                "url": j.get("url"),
                "company": j.get("companyName", ""),
                "title": html.unescape(j.get("jobTitle", "")),
                "location": j.get("jobGeo", ""),
                "level": j.get("jobLevel", ""),
                "text": _clean(j.get("jobDescription") or j.get("jobExcerpt")),
                "published": _dt(j.get("pubDate")),
                "apply": j.get("url"),
                "source": "Jobicy",
            })
    return out


def remotive(keyword):
    data = hunter.http_get_json(REMOTIVE, {"search": keyword, "limit": 100}, timeout=30)
    return [{
        "url": j.get("url"),
        "company": j.get("company_name", ""),
        "title": j.get("title", ""),
        "location": j.get("candidate_required_location", ""),
        "level": "",
        "text": _clean(j.get("description")),
        "published": _dt(j.get("publication_date")),
        "apply": j.get("url"),
        "source": "Remotive",
    } for j in data.get("jobs", [])]


SOURCES = (himalayas, jobicy, remotive)


def fetch_all(keywords):
    """Toutes les offres des sources, dédoublonnées par URL."""
    found = {}
    for source in SOURCES:
        for kw in keywords:
            try:
                jobs = source(kw)
            except Exception as e:  # une source en panne ne bloque pas les autres
                hunter.log(f"  {source.__name__} ({kw}) indisponible : {type(e).__name__}")
                continue
            for j in jobs:
                if j["url"]:
                    found.setdefault(j["url"], j)
        hunter.log(f"  {source.__name__} : {sum(1 for j in found.values() if j['source'].lower() == source.__name__)} offres")
    return list(found.values())
