import re
import time
from urllib.parse import quote

import httpx

from . import config
from .catalog import DARK_THEMES, MATURE

TMDB = "https://api.themoviedb.org/3"
OMDB = "https://www.omdbapi.com/"
POSTER = "https://image.tmdb.org/t/p/w342"
THUMB = "https://image.tmdb.org/t/p/w185"
BACKDROP = "https://image.tmdb.org/t/p/w1280"
LOGO = "https://image.tmdb.org/t/p/w92"
SEARCH = {
    "Netflix": "https://www.netflix.com/search?q={q}",
    "Amazon": "https://www.amazon.com/s?k={q}&i=instant-video",
    "Hulu": "https://www.hulu.com/search?q={q}",
    "YouTube": "https://www.youtube.com/results?search_query={q}",
    "Apple TV": "https://tv.apple.com/search?term={q}",
}
YOUTUBE_KEY = re.compile(r"^[A-Za-z0-9_-]{6,20}$")
TTL = 6 * 3600
_cache = {}


async def _get(client: httpx.AsyncClient, url: str, params: dict) -> dict:
    key = url + repr(sorted(params.items()))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    r = await client.get(url, params=params)
    r.raise_for_status()
    data = r.json()
    if len(_cache) > 5000:
        _cache.clear()
    _cache[key] = (time.time(), data)
    return data


def _key() -> dict:
    return {"api_key": config.TMDB_API_KEY}


def _movie(m: dict) -> dict:
    return {
        "id": m["id"],
        "title": m.get("title") or m.get("original_title", ""),
        "language": m.get("original_language", ""),
        "year": (m.get("release_date") or "")[:4],
        "overview": m.get("overview", ""),
        "poster": POSTER + m["poster_path"] if m.get("poster_path") else None,
        "tmdb_rating": m.get("vote_average"),
    }


def _movies(data: dict) -> list:
    return [_movie(m) for m in data.get("results", []) if m.get("overview") and not m.get("adult")]


def provider_matches(name: str, names: list) -> bool:
    return "Channel" not in name and any(name == n or name.startswith(n + " ") for n in names)


async def discover(client, language, genres: list, exclude: list, page: int, min_votes: int = 0,
                   released: tuple = (None, None), max_runtime=None, providers: list = (),
                   people: list = (), keywords: list = ()) -> list:
    params = {
        **_key(),
        "sort_by": "vote_average.desc",
        "vote_count.gte": min_votes or (300 if language in ("en", None) else 40),
        "include_adult": "false",
        "page": page,
    }
    if language:
        params["with_original_language"] = language
    if people:
        params["with_people"] = "|".join(map(str, people))
    if keywords:
        params["with_keywords"] = "|".join(map(str, keywords))
    if genres:
        params["with_genres"] = "|".join(map(str, genres))
    if exclude:
        params["without_genres"] = ",".join(map(str, exclude))
    if released[0]:
        params["primary_release_date.gte"] = released[0]
    if released[1]:
        params["primary_release_date.lte"] = released[1]
    if max_runtime:
        params["with_runtime.lte"] = max_runtime
    if providers:
        params.update({"with_watch_providers": "|".join(map(str, providers)), "watch_region": "US",
                       "with_watch_monetization_types": "flatrate|free|ads"})
    return _movies(await _get(client, f"{TMDB}/discover/movie", params))


async def provider_ids(client, names: list) -> list:
    data = await _get(client, f"{TMDB}/watch/providers/movie", {**_key(), "watch_region": "US"})
    return [p["provider_id"] for p in data.get("results", []) if provider_matches(p.get("provider_name", ""), names)]


async def search_id(client, kind: str, query: str):
    """First TMDB match for a person, keyword or movie name, or None."""
    try:
        data = await _get(client, f"{TMDB}/search/{kind}", {**_key(), "query": query, "include_adult": "false"})
    except (httpx.HTTPError, ValueError):
        return None
    results = data.get("results", [])
    if kind == "movie":
        results = sorted(results[:5], key=lambda m: m.get("vote_count", 0), reverse=True)
    return results[0]["id"] if results else None


async def recommendations(client, movie_id: int) -> list:
    try:
        return _movies(await _get(client, f"{TMDB}/movie/{movie_id}/recommendations", _key()))
    except (httpx.HTTPError, ValueError):
        return []


async def details(client, movie_id: int) -> dict:
    """Everything about one film in a single cached call. Empty dict on failure."""
    params = {**_key(), "append_to_response": "external_ids,release_dates,videos,credits,keywords,watch/providers"}
    try:
        return await _get(client, f"{TMDB}/movie/{movie_id}", params)
    except (httpx.HTTPError, ValueError):
        return {}


def certification(d: dict) -> tuple:
    """(rating, region) from the US release, else the Indian one."""
    by_region = {r.get("iso_3166_1"): r.get("release_dates", []) for r in d.get("release_dates", {}).get("results", [])}
    for region in ("US", "IN"):
        cert = next((x["certification"].strip() for x in by_region.get(region, []) if x.get("certification", "").strip()), None)
        if cert:
            return cert, region
    return None, None


def is_mature(d: dict) -> bool:
    if d.get("adult"):
        return True
    by_region = {r.get("iso_3166_1"): r.get("release_dates", []) for r in d.get("release_dates", {}).get("results", [])}
    return any(x.get("certification", "").strip() in banned
               for region, banned in MATURE.items() for x in by_region.get(region, []))


def is_dark(d: dict) -> bool:
    names = {k.get("name", "").lower() for k in d.get("keywords", {}).get("keywords", [])}
    return bool(names & DARK_THEMES)


def _region(d: dict) -> dict:
    return d.get("watch/providers", {}).get("results", {}).get("US") or {}


def streams_on(d: dict, names: list) -> bool:
    r = _region(d)
    return any(provider_matches(p.get("provider_name", ""), names) for kind in ("flatrate", "free", "ads") for p in r.get(kind, []))


def watch(d: dict, title: str):
    """Where to stream, rent or buy in the US (JustWatch data via TMDB). None when unknown."""
    r = _region(d)
    if not r:
        return None

    def providers(*kinds):
        seen, out = set(), []
        for p in (p for kind in kinds for p in r.get(kind, [])):
            name = p.get("provider_name", "")
            brand = next((k for k in SEARCH if name.startswith(k)), name)
            if brand in seen:
                continue
            seen.add(brand)
            url = SEARCH[brand].format(q=quote(title)) if brand in SEARCH else r.get("link")
            out.append({"name": name, "logo": LOGO + p["logo_path"] if p.get("logo_path") else None, "url": url})
        return out

    return {"link": r.get("link"), "stream": providers("flatrate", "free", "ads"), "rent": providers("rent", "buy")}


def trailer(d: dict):
    videos = [v for v in d.get("videos", {}).get("results", [])
              if v.get("site") == "YouTube" and v.get("type") in ("Trailer", "Teaser") and YOUTUBE_KEY.match(v.get("key", ""))]
    videos.sort(key=lambda v: (v.get("type") != "Trailer", not v.get("official")))
    return videos[0]["key"] if videos else None


async def omdb(client, imdb_id) -> dict:
    """IMDb, Rotten Tomatoes and Metacritic scores. Missing values stay None; never raises."""
    out = {"imdb": None, "rt": None, "metacritic": None}
    if not imdb_id or not config.OMDB_API_KEY:
        return out
    try:
        data = await _get(client, OMDB, {"i": imdb_id, "apikey": config.OMDB_API_KEY})
    except (httpx.HTTPError, ValueError):
        return out
    if data.get("imdbRating") not in (None, "N/A"):
        out["imdb"] = data["imdbRating"]
    for r in data.get("Ratings", []):
        if r.get("Source") == "Rotten Tomatoes":
            out["rt"] = r.get("Value")
        elif r.get("Source") == "Metacritic":
            out["metacritic"] = (r.get("Value") or "").split("/")[0] or None
    return out


async def enrich(client, m: dict) -> dict:
    d = await details(client, m["id"])
    imdb_id = d.get("external_ids", {}).get("imdb_id")
    credits = d.get("credits", {})
    cert, cert_region = certification(d)
    m.update({
        "imdb_id": imdb_id,
        "cert": cert,
        "cert_region": cert_region,
        "runtime": d.get("runtime") or None,
        "genres": [g.get("name", "") for g in d.get("genres", [])],
        "director": next((c.get("name") for c in credits.get("crew", []) if c.get("job") == "Director"), None),
        "cast": [c.get("name", "") for c in credits.get("cast", [])[:5]],
        "backdrop": BACKDROP + d["backdrop_path"] if d.get("backdrop_path") else None,
        "trailer": trailer(d),
        "watch": watch(d, m["title"]),
    })
    m.update(await omdb(client, imdb_id))
    return m


async def director_posters(client, name: str, limit: int = 4) -> list:
    """Posters of films a person directed, most voted first. Empty list on any failure."""
    try:
        people = await _get(client, f"{TMDB}/search/person", {**_key(), "query": name})
        results = people.get("results", [])
        person = next((p for p in results if p.get("known_for_department") == "Directing"), results[0] if results else None)
        if not person:
            return []
        credits = await _get(client, f"{TMDB}/person/{person['id']}/movie_credits", _key())
    except (httpx.HTTPError, ValueError):
        return []
    films = {c["id"]: c for c in credits.get("crew", [])
             if c.get("job") == "Director" and c.get("poster_path") and not c.get("video")
             and not {99, 10402} & set(c.get("genre_ids", []))}
    best = sorted(films.values(), key=lambda c: c.get("vote_count", 0), reverse=True)
    return [{"title": c.get("title", ""), "poster": THUMB + c["poster_path"]} for c in best[:limit]]


def combined_score(m: dict):
    """Average of every available rating on a 0-10 scale. Returns (score, number_of_sources)."""
    parts = []
    for key, scale in (("imdb", 1), ("rt", 10), ("metacritic", 10), ("tmdb_rating", 1)):
        try:
            parts.append(float(str(m.get(key)).rstrip("%")) / scale)
        except ValueError:
            pass
    return (round(sum(parts) / len(parts), 1), len(parts)) if parts else (0, 0)
