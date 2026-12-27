# Moodreel

Pick a language and a mood, get five films worth watching tonight, and see where they stream in the US.

I was bored and wanted to create a movie recommendation app, so I built this with the help of Claude.

![Moodreel](docs/screenshot.png)

## Features
- Ask in plain words: "light-hearted Adam Sandler comedies", "sci-fi like Inception", "mindfuck movies", or "feeling low, want something funny"
- Moods with two directions (lean into it, or change it), genres, top rated, and "For you" from your likes
- Filters: release era, runtime, your streaming services, family friendly
- Details sheet with trailer, cast, director, age rating and every streaming option
- Watchlist, likes and skips saved only in the browser

## Data sources

All free tiers. Keys stay on the server in `.env`; the browser never sees them.

| Source | What it gives us | Endpoints used | Key |
|---|---|---|---|
| [TMDB](https://developer.themoviedb.org) | Film search, posters, synopses, genres, cast, crew, age ratings, trailers, keywords, recommendations | `/discover/movie`, `/movie/{id}` (with `external_ids`, `release_dates`, `videos`, `credits`, `keywords`, `watch/providers`), `/movie/{id}/recommendations`, `/search/person`, `/search/keyword`, `/search/movie`, `/person/{id}/movie_credits`, `/watch/providers/movie` | `TMDB_API_KEY` |
| [JustWatch](https://www.justwatch.com) via TMDB | Where each film streams, rents or sells in the US | Comes inside TMDB's `watch/providers` | none |
| [OMDb](https://www.omdbapi.com) | IMDb rating, Rotten Tomatoes and Metacritic scores | `/?i={imdb_id}` | `OMDB_API_KEY` |
| [YouTube](https://www.youtube.com) | Trailers, played in the privacy-enhanced `youtube-nocookie.com` player | Video ids come from TMDB `videos` | none |
| [Groq](https://console.groq.com) (or any OpenAI-compatible host) | Open-weight models: `openai/gpt-oss-120b` curates picks, `openai/gpt-oss-20b` reads Ask requests | `/chat/completions` with JSON mode | `LLM_API_KEY` |

Groq's free tier allows about 100 requests a day per model, which is why quick jobs go to a second model. Swap in Ollama (`http://localhost:11434/v1`) or OpenRouter by changing three lines in `.env`. Without a model the app still works and ranks by rating.

## How it works

```
browser (static HTML/CSS/JS)
   │  GET /api/recommend | /api/ask | /api/top | /api/for-you
   ▼
FastAPI ── validate input against catalog.py ── rate limit
   │
   ├─ 1. find      TMDB discover: language, genres, era, runtime, services
   ├─ 2. screen    re-check each film's details: age rating, dark themes, runtime, services
   ├─ 3. curate    model picks 5 + "same vibe" from those candidates only
   └─ 4. enrich    ratings (OMDb), trailer, cast, streaming (TMDB)
```

**Ask** adds a step before `find`: the small model turns the text into a search plan (people, genres, keywords, a "similar to" title, language, era, tone, or a mood). `parse_plan` throws out anything that isn't on a fixed list or doesn't match a strict pattern. Names become TMDB ids, "similar to" uses TMDB's recommendations, and the search loosens itself (drop keywords, then genres) when too few films match.

**For you** merges TMDB recommendations for the last five films you liked and ranks the ones that show up most often.

**Top rated** averages IMDb, Rotten Tomatoes, Metacritic and TMDB onto one 0 to 10 score.

## Code layout

| File | Role |
|---|---|
| `app/catalog.py` | Every fixed choice: languages, genres, moods and their two directions, eras, runtimes, streaming services, safety lists, poster-wall directors |
| `app/tmdb.py` | TMDB and OMDb calls, one cached `details` request per film, parsers for ratings, trailers and providers |
| `app/llm.py` | Model calls: search plans and curation, JSON mode, output validation, one-hour cache |
| `app/main.py` | Routes, input validation, filters, safety screening, rate limits, security headers |
| `static/` | Single page in plain JS, no framework or build step. Self-hosted Instrument Serif font |
| `tests/test_api.py` | 41 tests with every outside service mocked |

## Safety

- **The model never invents films.** It can only choose ids from the list TMDB returned, and its answers are checked against that list.
- **Typed text never reaches the curator.** Only the validated search plan does, so instructions hidden in a request have nothing to act on.
- **Care for low moods.** If someone says they feel low, lonely or anxious, films tagged with suicide or self-harm are filtered out and a helpline link appears. Crisis wording skips the model and goes straight to support.
- **Family friendly** drops R, NC-17 and Indian A-rated films, plus horror. TMDB's adult flag is always off.
- **Web hardening.** Strict Content-Security-Policy, all outside text rendered as plain text, only `https://` links, per-visitor rate limits with a tighter limit for the costly endpoints.
- **Privacy.** Likes, skips and the watchlist live in the browser's local storage. The server only ever sees bare movie ids.

## Run locally
```
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env   # add your keys
uvicorn app.main:app --reload
```
Open http://localhost:8000.

## Check
```
pytest -q
pip-audit -r requirements.txt
```

## Deploying
- Serve over HTTPS behind a reverse proxy. Run without `--reload`:
  `uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --workers 2`
- Set `TRUST_PROXY=1` only when that proxy is yours, so rate limits see real visitor addresses.
- Keep `.env` out of git and regenerate any key that has been shared.
- Credits for TMDB, JustWatch and OMDb live in the About dialog and must stay visible.
