# Moodreel

Pick a language and a mood, get five films worth watching tonight, and see where they stream in the US.

I was bored and wanted to create a movie recommendation app, so I built this with the help of Claude.

![Moodreel](docs/screenshot.png)

## Features
- Moods with two directions (lean into it, or change it), genres, top rated, and "For you" from your likes
- Ask in plain words: "light-hearted Adam Sandler comedies", "sci-fi like Inception", or "feeling low, want something funny"
- Filters: release era, runtime, your streaming services, family friendly
- Details sheet with trailer, cast, director, age rating and every streaming option
- Watchlist, likes and skips saved only in the browser

## Stack
- Python 3.11+, FastAPI, plain HTML/CSS/JS (no build step)
- [TMDB](https://www.themoviedb.org/settings/api) for films, trailers and streaming data (JustWatch), free
- [OMDb](https://www.omdbapi.com/apikey.aspx) for IMDb, Rotten Tomatoes and Metacritic ratings, free tier
- Any OpenAI-compatible endpoint for an open-weight model, e.g. Groq's free `openai/gpt-oss-120b`, or Ollama locally.
  Groq's free tier allows about 100 requests a day per model, so quick jobs use a second model (`LLM_FAST_MODEL`).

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
