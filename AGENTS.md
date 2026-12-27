# AGENTS.md

Guide for coding agents working on Moodreel.

## What it is
A movie recommender. The user picks a language plus a mood (with a "match" or "flip" direction), a genre,
Top rated, or For you, narrows by era, runtime, streaming services and family friendly, and gets 5 films
with ratings, trailer, US streaming options and a "same vibe" row.

## Layout
- `app/catalog.py` every fixed choice: languages, genres, moods, eras, runtimes, services, safety lists,
  poster-wall directors. Add or tune options here, nowhere else.
- `app/tmdb.py` TMDB and OMDb calls, one cached `details` call per film, parsing helpers.
- `app/llm.py` open-weight model calls: turning Ask text into a search plan, and curating candidates. Answers cached.
- `app/main.py` routes, validation, filters, safety screening, rate limits, security headers.
- `static/` plain HTML/CSS/JS, no build step. Self-hosted Instrument Serif font (OFL) in `static/fonts`.

## How Ask works
1. The fast model turns the request into a plan: people, genres, keywords, similar_to, language, era, tone,
   and a mood plus direction when the viewer describes a feeling (mood safety rules then apply).
2. `parse_plan` keeps only valid values. Names resolve to TMDB ids; "similar to" uses TMDB recommendations.
3. Discover runs with the plan, relaxing keywords, then genres, if too few films match. Then the usual screening and curation.

## How a recommendation is made
1. TMDB discover with language, genres, era, runtime and services.
2. `screen` re-checks each film's details: age rating (family), dark themes (low/lonely/anxious moods),
   runtime and services, reading up to three pages when filters cut deep.
3. The model picks 5 plus "similar" from those candidates only. Without a model, rating order is used.
4. Picks are enriched with ratings, trailer, cast and streaming data.

## Rules
- The model only chooses from candidates TMDB returned. It never invents titles. Keep it that way.
- Free text from users goes only to `/api/ask`, where the model fills a search plan. `parse_plan` validates every
  field against `catalog.py` or strict patterns. The raw text never reaches the curator prompt.
- Crisis wording in free text skips the model and shows support first. Keep `CRISIS` and `DARK_THEMES` in place.
- Every request input is validated against `catalog.py`.
- Render all external text with `textContent`, never `innerHTML`. Only `https://` URLs are used in links and images.
- API keys live in `.env` and stay server side. Keep `include_adult=false`.
- Credits for TMDB, JustWatch and OMDb must stay in the About dialog.
- No emojis in the UI. Icons are inline SVG.
- Python 3.11+. Short functions, no comments that restate the code.

## Commands
```
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
pytest -q
pip-audit -r requirements.txt
```
