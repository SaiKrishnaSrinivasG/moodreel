import asyncio
import re
import time
from collections import Counter, defaultdict, deque
from itertools import zip_longest
from pathlib import Path
from typing import NamedTuple, Optional

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, llm, tmdb
from .catalog import (CRISIS, DIRECTORS, ERAS, GENRES, LANGUAGES, MOODS, RUNTIMES, SERVICES, SUPPORT_MOODS,
                      SUPPORT_NOTE, SUPPORT_URL, TONES)

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
_hits = defaultdict(deque)
Page = Query(1, ge=1, le=5)
Skip = Query("", max_length=800)
SUPPORT = {"text": SUPPORT_NOTE, "url": SUPPORT_URL}
NAME = re.compile(r"^[^\W\d_][\w .'-]{1,59}$")
WORD = re.compile(r"^[a-z0-9][a-z0-9 '-]{1,29}$")


class Filters(NamedTuple):
    released: tuple
    runtime: Optional[int]
    services: list
    family: bool


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' https://image.tmdb.org; "
        "frame-src https://www.youtube-nocookie.com; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
    if request.url.scheme == "https" or (config.TRUST_PROXY and request.headers.get("x-forwarded-proto") == "https"):
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return resp


@app.exception_handler(httpx.HTTPError)
async def upstream_down(request: Request, exc: httpx.HTTPError):
    return JSONResponse({"detail": "Movie database is unavailable right now."}, status_code=502)


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if config.TRUST_PROXY and forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limit(request: Request, bucket: str = "default"):
    limit = config.HEAVY_PER_MIN if bucket == "heavy" else config.RATE_LIMIT_PER_MIN
    now, q = time.time(), _hits[(client_ip(request), bucket)]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, "Too many requests. Give it a minute.")
    q.append(now)
    if len(_hits) > 10000:
        for key in [k for k, v in _hits.items() if not v or now - v[-1] > 60]:
            del _hits[key]
    if not config.TMDB_API_KEY:
        raise HTTPException(503, "Server is missing TMDB_API_KEY.")


def guard(request: Request, language: str, era: str, length: str, services: str, family: bool,
          bucket: str = "default") -> Filters:
    rate_limit(request, bucket)
    keys = [s for s in services.split(",") if s]
    if language not in LANGUAGES:
        raise HTTPException(400, "Unknown language.")
    if era not in ERAS or length not in RUNTIMES:
        raise HTTPException(400, "Unknown filter.")
    if len(keys) > len(SERVICES) or any(k not in SERVICES for k in keys):
        raise HTTPException(400, "Unknown streaming service.")
    names = [n for k in keys for n in SERVICES[k][1]]
    return Filters(ERAS[era][1:], RUNTIMES[length][1], names, family)


def in_range(movie: dict, released: tuple) -> bool:
    year = movie.get("year", "")
    if not year:
        return released == (None, None)
    return (not released[0] or year >= released[0][:4]) and (not released[1] or year <= released[1][:4])


def parse_ids(raw: str, limit: int) -> list:
    return [int(p) for p in raw.split(",") if p.strip().isdigit()][-limit:]


async def find(client, language: str, genres: list, exclude: list, page: int, f: Filters, min_votes: int = 0) -> list:
    if f.family:
        exclude = exclude + ["horror"]
    providers = await tmdb.provider_ids(client, f.services) if f.services else []
    if f.services and not providers:
        return []
    return await tmdb.discover(client, language, [GENRES[g] for g in genres], [GENRES[g] for g in exclude], page,
                               min_votes=min_votes, released=f.released, max_runtime=f.runtime, providers=providers)


async def screen(client, movies: list, f: Filters, careful: bool = False) -> list:
    """Check each film's details for what TMDB search can't do reliably: age rating, dark themes,
    runtime and streaming services."""
    if not movies or not (f.family or careful or f.runtime or f.services):
        return movies
    infos = await asyncio.gather(*(tmdb.details(client, m["id"]) for m in movies))
    keep = []
    for m, d in zip(movies, infos):
        if (f.family and tmdb.is_mature(d)) or (careful and tmdb.is_dark(d)):
            continue
        if (f.runtime and (d.get("runtime") or 0) > f.runtime) or (f.services and not tmdb.streams_on(d, f.services)):
            continue
        keep.append(m)
    return keep


async def curate(client, viewer: str, candidates: list, support: bool = False) -> dict:
    result = await llm.pick(client, viewer, candidates, 5) if candidates else None
    by_id = {c["id"]: c for c in candidates}
    if result:
        picks, similar = result
        top = [dict(by_id[i], why=why) for i, why in picks]
        also_try = [by_id[i] for i in similar]
    else:
        top = [dict(c, why=None) for c in candidates[:5]]
        also_try = candidates[5:9]
    await asyncio.gather(*(tmdb.enrich(client, m) for m in top))
    return {"picks": top, "also_try": also_try, "support": SUPPORT if support else None, "curated": bool(result)}


async def gather(client, f: Filters, careful: bool, seen: set, fetch, page: int, want: int = 9) -> list:
    """Fetch and screen result pages until there are enough candidates. Filters that cut deep
    (short runtimes, one service) read up to three pages."""
    pages = 3 if (f.family or careful or f.runtime or f.services) else 1
    out, ids = [], set()
    for p in range((page - 1) * pages + 1, page * pages + 1):
        found = [m for m in await fetch(p) if m["id"] not in seen and m["id"] not in ids]
        if not found:
            break
        kept = await screen(client, found, f, careful)
        out += kept
        ids |= {m["id"] for m in found}
        if len(out) >= want:
            break
    return out[:20]


def describe(f: Filters) -> str:
    parts = []
    if f.family:
        parts.append("family-friendly only")
    if f.runtime:
        parts.append(f"under {f.runtime} minutes")
    return f" ({', '.join(parts)})" if parts else ""


@app.get("/api/options")
def options():
    return {
        "languages": LANGUAGES,
        "genres": sorted(GENRES),
        "eras": {k: v[0] for k, v in ERAS.items()},
        "runtimes": {k: v[0] for k, v in RUNTIMES.items()},
        "services": {k: v[0] for k, v in SERVICES.items()},
        "moods": {k: {"label": m["label"], "match": m["match"]["label"], "flip": m["flip"]["label"]}
                  for k, m in MOODS.items()},
    }


@app.get("/api/recommend")
async def recommend(request: Request, language: str, mood: Optional[str] = None, direction: str = "flip",
                    genre: Optional[str] = Query(None, max_length=60), era: str = "any", length: str = "any",
                    services: str = Query("", max_length=120), family: bool = False,
                    page: int = Page, skip: str = Skip):
    f = guard(request, language, era, length, services, family)
    if mood:
        if mood not in MOODS or direction not in ("match", "flip"):
            raise HTTPException(400, "Unknown mood or direction.")
        spec = MOODS[mood][direction]
        genres, exclude = spec["genres"], spec.get("exclude", [])
        viewer = f"feeling {MOODS[mood]['label'].lower()}, wants: {spec['label']}; {LANGUAGES[language]} films"
    elif genre and len(genre.split(",")) <= 3 and all(g in GENRES for g in genre.split(",")):
        genres, exclude = genre.split(","), []
        viewer = f"wants {' or '.join(genres)} films in {LANGUAGES[language]}"
    else:
        raise HTTPException(400, "Pick a mood or a genre.")

    careful = mood in SUPPORT_MOODS
    seen = set(parse_ids(skip, 100))
    async with httpx.AsyncClient(timeout=10) as client:
        candidates = await gather(client, f, careful, seen,
                                  lambda p: find(client, language, genres, exclude, p, f), page)
        return await curate(client, viewer + describe(f), candidates, careful)


@app.get("/api/top")
async def top_rated(request: Request, language: str, era: str = "any", length: str = "any",
                    services: str = Query("", max_length=120), family: bool = False,
                    page: int = Page, skip: str = Skip):
    f = guard(request, language, era, length, services, family, bucket="heavy")
    seen = set(parse_ids(skip, 100))
    async with httpx.AsyncClient(timeout=10) as client:
        votes = 1000 if language == "en" else 80
        pool = (await gather(client, f, False, seen, lambda p: find(client, language, [], [], p, f, votes), page))[:15]
        await asyncio.gather(*(tmdb.enrich(client, m) for m in pool))
    for m in pool:
        m["score"], m["sources"] = tmdb.combined_score(m)
    pool.sort(key=lambda m: (m["sources"] >= 2, m["score"]), reverse=True)
    return {"picks": pool[:5], "also_try": pool[5:9], "support": None, "curated": False}


@app.get("/api/for-you")
async def for_you(request: Request, language: str, liked: str = Query(..., max_length=200), era: str = "any",
                  length: str = "any", services: str = Query("", max_length=120), family: bool = False,
                  skip: str = Skip):
    f = guard(request, language, era, length, services, family)
    liked_ids = parse_ids(liked, 5)
    if not liked_ids:
        raise HTTPException(400, "Like a few films first.")
    seen = set(liked_ids) | set(parse_ids(skip, 100))

    async with httpx.AsyncClient(timeout=10) as client:
        lists = await asyncio.gather(*(tmdb.recommendations(client, i) for i in liked_ids))
        counts, pool = Counter(), {}
        for m in (m for lst in lists for m in lst if m["id"] not in seen and in_range(m, f.released)):
            counts[m["id"]] += 1
            pool[m["id"]] = m
        ranked = sorted(pool.values(), key=lambda m: (counts[m["id"]], m["tmdb_rating"] or 0), reverse=True)
        same = [m for m in ranked if m["language"] == language]
        candidates = (same if len(same) >= 5 else same + [m for m in ranked if m["language"] != language])[:20]
        candidates = await screen(client, candidates, f)
        viewer = f"recommended from films they loved before; prefers {LANGUAGES[language]} films"
        return await curate(client, viewer + describe(f), candidates)


def parse_plan(raw: dict) -> dict:
    """Keep only plan values that match the fixed lists or safe name patterns."""
    def strings(key, pattern, limit, lower=False):
        items = raw.get(key) if isinstance(raw.get(key), list) else []
        clean = [str(x).strip().lower() if lower else str(x).strip() for x in items]
        return [x for x in clean if pattern.match(x)][:limit]

    similar = str(raw.get("similar_to") or "").strip()
    safe_title = 0 < len(similar) <= 60 and similar.isprintable() and not set(similar) & set("<>{}[]`")
    return {
        "people": strings("people", NAME, 3),
        "genres": [g for g in strings("genres", WORD, 3, lower=True) if g in GENRES],
        "keywords": strings("keywords", WORD, 3, lower=True),
        "similar_to": similar if safe_title else None,
        "language": raw.get("language") if raw.get("language") in LANGUAGES else None,
        "era": raw.get("era") if raw.get("era") in ERAS and raw.get("era") != "any" else None,
        "tone": raw.get("tone") if raw.get("tone") in TONES else "any",
        "mood": raw.get("mood") if raw.get("mood") in MOODS else None,
        "direction": raw.get("direction") if raw.get("direction") in ("match", "flip") else "flip",
    }


def is_empty(plan: dict) -> bool:
    return not any(plan[k] for k in ("people", "genres", "keywords", "similar_to", "mood")) and plan["tone"] == "any"


def plan_summary(plan: dict) -> str:
    parts = []
    if plan["mood"]:
        mood = MOODS[plan["mood"]]
        parts.append(f"{mood['label']}, {mood[plan['direction']]['label'].lower()}")
    if plan["tone"] != "any":
        parts.append(plan["tone"].capitalize())
    if plan["genres"]:
        parts.append(" or ".join(plan["genres"]))
    if plan["people"]:
        parts.append("with " + ", ".join(plan["people"]))
    if plan["keywords"]:
        parts.append("about " + ", ".join(plan["keywords"]))
    if plan["similar_to"]:
        parts.append(f"like {plan['similar_to']}")
    if plan["language"]:
        parts.append(LANGUAGES[plan["language"]])
    if plan["era"]:
        parts.append(ERAS[plan["era"]][0])
    return " · ".join(parts) or "Popular picks"


@app.get("/api/ask")
async def ask(request: Request, text: str = Query(..., min_length=3, max_length=200), language: str = "en",
              era: str = "any", length: str = "any", services: str = Query("", max_length=120), family: bool = False,
              page: int = Page, skip: str = Skip):
    """Free-text request. The model only fills a search plan; TMDB finds the films; the curator
    sees the validated plan, never the raw text."""
    f = guard(request, language, era, length, services, family, bucket="heavy")
    if re.search(CRISIS, text, re.IGNORECASE):
        return {"picks": [], "also_try": [], "support": SUPPORT, "curated": False, "understood": None}

    async with httpx.AsyncClient(timeout=10) as client:
        choices = {"genres": sorted(GENRES), "languages": LANGUAGES, "eras": [k for k in ERAS if k != "any"], "tones": TONES,
                   "moods": {k: [m["label"], m["match"]["label"], m["flip"]["label"]] for k, m in MOODS.items()}}
        raw = await llm.plan(client, text, choices)
        if raw is None:
            raise HTTPException(422, "Couldn't read that request. Try rephrasing, or pick a mood instead.")
        if raw.get("crisis") is True:
            return {"picks": [], "also_try": [], "support": SUPPORT, "curated": False, "understood": None}
        if raw.get("off_topic") is True:
            raise HTTPException(422, "Ask for films, like 'light-hearted Adam Sandler comedies'.")

        plan = parse_plan(raw)
        if is_empty(plan) and config.LLM_FAST_MODEL:
            retry = await llm.plan(client, text, choices, fast=False)
            plan = parse_plan(retry) if retry and not retry.get("off_topic") else plan
        if is_empty(plan):
            raise HTTPException(422, "Couldn't pin that down. Try naming a genre, an actor or a film you liked.")
        careful = plan["mood"] in SUPPORT_MOODS
        if plan["mood"] and not (plan["genres"] or plan["people"] or plan["similar_to"]):
            spec = MOODS[plan["mood"]][plan["direction"]]
            plan_genres, mood_exclude = spec["genres"][:3], spec.get("exclude", [])
        else:
            plan_genres, mood_exclude = plan["genres"], []
        if plan["era"]:
            f = f._replace(released=ERAS[plan["era"]][1:])
        lang = plan["language"] or (None if plan["people"] or plan["similar_to"] else language)
        people = [i for i in await asyncio.gather(*(tmdb.search_id(client, "person", n) for n in plan["people"])) if i]
        keywords = [i for i in await asyncio.gather(*(tmdb.search_id(client, "keyword", k) for k in plan["keywords"])) if i]
        seen = set(parse_ids(skip, 100))

        if plan["similar_to"]:
            source = await tmdb.search_id(client, "movie", plan["similar_to"])
            seen.add(source)
            pool = [m for m in (await tmdb.recommendations(client, source) if source else [])
                    if m["id"] not in seen and in_range(m, f.released)]
            candidates = (await screen(client, pool, f, careful))[:20]
        else:
            candidates = []
            genre_ids = [GENRES[g] for g in plan_genres]
            exclude = [GENRES[g] for g in mood_exclude + (["horror"] if f.family else [])]
            providers = await tmdb.provider_ids(client, f.services) if f.services else []
            attempts = [(keywords, genre_ids)]
            if keywords:
                attempts.append(([], genre_ids))
            if genre_ids and people:
                attempts.append(([], []))
            for kw, gs in attempts:
                found = await tmdb.discover(client, lang, gs, exclude, page, min_votes=50 if people else 0,
                                            released=f.released, max_runtime=f.runtime, providers=providers,
                                            people=people, keywords=kw)
                kept = await screen(client, [m for m in found if m["id"] not in seen], f, careful)
                candidates = kept if len(kept) > len(candidates) else candidates
                if len(candidates) >= 5:
                    break

        viewer = f"asked for: {plan_summary(plan)}" + describe(f)
        result = await curate(client, viewer, candidates[:20], careful)
    result["understood"] = plan_summary(plan)
    return result


@app.get("/api/wall")
async def wall(request: Request):
    rate_limit(request)
    async with httpx.AsyncClient(timeout=10) as client:
        lists = await asyncio.gather(*(tmdb.director_posters(client, n) for n in DIRECTORS))
    return {"posters": [p for group in zip_longest(*lists) for p in group if p]}


app.mount("/", StaticFiles(directory=Path(__file__).parent.parent / "static", html=True), name="static")
