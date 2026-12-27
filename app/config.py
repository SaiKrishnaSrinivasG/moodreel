import os

from dotenv import load_dotenv

load_dotenv()

TMDB_API_KEY = os.getenv("TMDB_API_KEY", "")
OMDB_API_KEY = os.getenv("OMDB_API_KEY", "")

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "").rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")

RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "20"))
HEAVY_PER_MIN = int(os.getenv("HEAVY_PER_MIN", "6"))
TRUST_PROXY = os.getenv("TRUST_PROXY", "") == "1"
LLM_FAST_MODEL = os.getenv("LLM_FAST_MODEL", "")
LLM_REASONING = os.getenv("LLM_REASONING", "low")
