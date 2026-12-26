import asyncio

import pytest
from fastapi.testclient import TestClient

from app import config, llm, main, tmdb


def movie(i, lang="te", rating=7.5):
    return {"id": i, "title": f"Film {i}", "language": lang, "year": "2020", "overview": "x",
            "poster": None, "tmdb_rating": rating}


def detail(cert=None, keywords=(), runtime=100, providers=()):
    return {
        "runtime": runtime,
        "release_dates": {"results": [{"iso_3166_1": "US", "release_dates": [{"certification": cert or ""}]}]},
        "keywords": {"keywords": [{"name": k} for k in keywords]},
        "watch/providers": {"results": {"US": {"flatrate": [{"provider_name": p} for p in providers]}}},
    }


MOVIES = [movie(i) for i in range(1, 16)]
DETAILS = {3: detail(cert="R"), 4: detail(keywords=["Suicide"]), 5: detail(runtime=150, providers=["Netflix"])}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(config, "TMDB_API_KEY", "test")
    monkeypatch.setattr(config, "LLM_BASE_URL", "")
    main._hits.clear()
    calls = {}

    async def discover(*args, **kwargs):
        calls["discover"], calls["discover_args"] = kwargs, args
        return [dict(m) for m in MOVIES]

    async def enrich(_client, m):
        m.update({"imdb_id": f"tt{m['id']}", "imdb": str(5 + m["id"] % 5), "rt": None, "metacritic": None,
                  "watch": {"link": "https://www.themoviedb.org/x", "stream": [], "rent": []}})
        return m

    async def details(_client, movie_id):
        return DETAILS.get(movie_id, detail(providers=["Netflix"]))

    async def recommendations(_client, movie_id):
        return [movie(100), movie(101, "en"), movie(movie_id + 200)] + ([movie(100)] if movie_id == 2 else [])

    async def provider_ids(_client, names):
        return [8] if "Netflix" in names else []

    for name, fn in [("discover", discover), ("enrich", enrich), ("details", details),
                     ("recommendations", recommendations), ("provider_ids", provider_ids)]:
        monkeypatch.setattr(tmdb, name, fn)
    tc = TestClient(main.app)
    tc.calls = calls
    return tc


def get(client, path, **params):
    return client.get(path, params=params)


def ids(data, key="picks"):
    return [m["id"] for m in data[key]]


def test_options(client):
    data = get(client, "/api/options").json()
    assert "te" in data["languages"] and "depressed" in data["moods"] and "netflix" in data["services"]


def test_mood_fallback_without_llm(client):
    data = get(client, "/api/recommend", language="te", mood="happy", direction="flip").json()
    assert ids(data) == [1, 2, 3, 4, 5] and data["picks"][0]["imdb"] == "6"
    assert len(data["also_try"]) == 4 and not data["support"] and not data["curated"]


def test_low_mood_hides_dark_themes_and_shows_support(client):
    data = get(client, "/api/recommend", language="te", mood="depressed", direction="match").json()
    assert 4 not in ids(data) + ids(data, "also_try") and data["support"]


def test_family_friendly_drops_r_rated_and_horror(client):
    data = get(client, "/api/recommend", language="en", genre="comedy", family="true").json()
    assert 3 not in ids(data) + ids(data, "also_try")
    assert 27 in client.calls["discover_args"][3]


def test_filters_reach_tmdb(client):
    get(client, "/api/recommend", language="te", genre="comedy", era="90s", length="2h", services="netflix")
    kw = client.calls["discover"]
    assert kw["released"] == ("1990-01-01", "1999-12-31") and kw["max_runtime"] == 120 and kw["providers"] == [8]


def test_service_with_no_providers_returns_nothing(client):
    data = get(client, "/api/recommend", language="te", genre="comedy", services="aha").json()
    assert data["picks"] == []


def test_skip_hides_seen_films(client):
    data = get(client, "/api/recommend", language="te", genre="comedy", skip="1,2,abc,3").json()
    assert ids(data) == [4, 5, 6, 7, 8]


def test_llm_picks_are_used(client, monkeypatch):
    async def pick(*args):
        return [(9, "fits"), (3, "also fits")], [12]

    monkeypatch.setattr(llm, "pick", pick)
    data = get(client, "/api/recommend", language="en", genre="comedy").json()
    assert ids(data) == [9, 3] and ids(data, "also_try") == [12] and data["curated"]


def test_top_rated_sorts_by_combined_score(client):
    data = get(client, "/api/top", language="te").json()
    scores = [m["score"] for m in data["picks"]]
    assert scores == sorted(scores, reverse=True) and data["picks"][0]["sources"] == 2


def test_for_you_ranks_shared_recommendations(client):
    data = get(client, "/api/for-you", language="te", liked="1,2", skip="201").json()
    assert ids(data)[0] == 100 and 201 not in ids(data) and 1 not in ids(data)


def test_for_you_applies_runtime_and_services(client, monkeypatch):
    async def details(_client, movie_id):
        return detail(runtime=150 if movie_id == 100 else 90, providers=["Netflix"] if movie_id != 202 else [])

    monkeypatch.setattr(tmdb, "details", details)
    data = get(client, "/api/for-you", language="te", liked="1,2", length="2h", services="netflix").json()
    assert 100 not in ids(data) and 202 not in ids(data) and 201 in ids(data)


def test_for_you_needs_likes(client):
    assert get(client, "/api/for-you", language="te", liked="").status_code == 400


def test_interpret_crisis_text_goes_straight_to_support(client, monkeypatch):
    async def interpret(*args):
        raise AssertionError("crisis text must not reach the model")

    monkeypatch.setattr(llm, "interpret", interpret)
    data = get(client, "/api/interpret", text="i want to die honestly").json()
    assert data["support"] and data["mood"] == "depressed" and data["direction"] == "flip"


def test_interpret_maps_text_to_a_mood(client, monkeypatch):
    async def interpret(_client, text, moods):
        return {"mood": "chill", "direction": "match", "crisis": False}

    monkeypatch.setattr(llm, "interpret", interpret)
    assert get(client, "/api/interpret", text="long week, want to unwind").json() == \
        {"mood": "chill", "direction": "match", "support": None}


def test_interpret_without_model_fails_politely(client):
    assert get(client, "/api/interpret", text="meh").status_code == 422


@pytest.mark.parametrize("path,params", [
    ("/api/recommend", {"language": "en", "genre": "comedy,nope"}),
    ("/api/recommend", {"language": "en", "genre": "comedy,horror,drama,war"}),
    ("/api/recommend", {"language": "xx", "genre": "comedy"}),
    ("/api/recommend", {"language": "en", "mood": "nope"}),
    ("/api/recommend", {"language": "en", "mood": "happy", "direction": "sideways"}),
    ("/api/recommend", {"language": "en"}),
    ("/api/recommend", {"language": "en", "genre": "comedy", "page": 99}),
    ("/api/recommend", {"language": "en", "genre": "comedy", "length": "500"}),
    ("/api/recommend", {"language": "en", "genre": "comedy", "services": "netflix,piratebay"}),
    ("/api/top", {"language": "te", "era": "1800s"}),
    ("/api/top", {"language": "en", "skip": "1," * 500}),
    ("/api/interpret", {"text": "x" * 200}),
])
def test_rejects_bad_input(client, path, params):
    assert client.get(path, params=params).status_code in (400, 422)


def test_rate_limit_buckets(client, monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 2)
    monkeypatch.setattr(config, "HEAVY_PER_MIN", 1)
    codes = [get(client, "/api/recommend", language="en", genre="comedy").status_code for _ in range(3)]
    heavy = [get(client, "/api/top", language="en").status_code for _ in range(2)]
    assert codes == [200, 200, 429] and heavy == [200, 429]


def test_proxy_header_only_trusted_when_enabled(client, monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 1)
    spoof = {"x-forwarded-for": "1.2.3.4"}
    assert client.get("/api/wall", headers=spoof).status_code == 200
    assert client.get("/api/wall", headers={"x-forwarded-for": "5.6.7.8"}).status_code == 429


def test_security_headers(client):
    r = client.get("/")
    assert r.status_code == 200
    csp = r.headers["content-security-policy"]
    assert "default-src 'self'" in csp and "frame-src https://www.youtube-nocookie.com" in csp
    assert "permissions-policy" in r.headers


def test_wall(client, monkeypatch):
    async def director_posters(_client, name, limit=4):
        return [{"title": f"{name} {i}", "poster": f"https://image.tmdb.org/{name}{i}.jpg"} for i in range(3)]

    monkeypatch.setattr(tmdb, "director_posters", director_posters)
    posters = get(client, "/api/wall").json()["posters"]
    assert len(posters) == 45 and posters[0]["title"] != posters[1]["title"]


def test_in_range():
    assert main.in_range({"year": "1995"}, ("1990-01-01", "1999-12-31"))
    assert not main.in_range({"year": "2004"}, ("1990-01-01", "1999-12-31"))
    assert main.in_range({"year": "1975"}, (None, "1989-12-31"))
    assert not main.in_range({"year": ""}, ("2020-01-01", None))


def test_detail_helpers():
    d = {"release_dates": {"results": [{"iso_3166_1": "IN", "release_dates": [{"certification": "A"}]}]},
         "videos": {"results": [{"site": "YouTube", "type": "Teaser", "key": "abc123def45"},
                                {"site": "YouTube", "type": "Trailer", "key": "zzz999yyy88", "official": True},
                                {"site": "YouTube", "type": "Trailer", "key": "<script>"}]}}
    assert tmdb.certification(d) == ("A", "IN") and tmdb.is_mature(d)
    assert tmdb.trailer(d) == "zzz999yyy88"
    assert tmdb.provider_matches("Netflix Standard with Ads", ["Netflix"])
    assert not tmdb.provider_matches("HBO Max Amazon Channel", ["HBO Max"])
    assert not tmdb.provider_matches("Netflixxx", ["Netflix"])


def test_watch_providers_parsing():
    d = {"watch/providers": {"results": {"US": {"link": "https://tmdb/watch", "flatrate": [
        {"provider_name": "Netflix", "logo_path": "/n.png"},
        {"provider_name": "Netflix Standard with Ads", "logo_path": "/n2.png"},
        {"provider_name": "Aha", "logo_path": None}],
        "rent": [{"provider_name": "Apple TV", "logo_path": "/a.png"}]}}}}
    w = tmdb.watch(d, "Pelli Choopulu")
    assert [p["name"] for p in w["stream"]] == ["Netflix", "Aha"]
    assert w["stream"][0]["url"] == "https://www.netflix.com/search?q=Pelli%20Choopulu"
    assert w["stream"][1]["url"] == "https://tmdb/watch"
    assert w["rent"][0]["url"].startswith("https://tv.apple.com/search?term=")


def test_combined_score():
    assert tmdb.combined_score({"imdb": "8.0", "rt": "90%", "metacritic": "70", "tmdb_rating": 8.0}) == (8.0, 4)
    assert tmdb.combined_score({"imdb": None, "tmdb_rating": None}) == (0, 0)


class FakeLLM:
    def __init__(self, content):
        self.content, self.calls = content, 0

    async def post(self, *a, **k):
        self.calls += 1
        content = self.content

        class Resp:
            def raise_for_status(self):
                pass

            def json(self):
                return {"choices": [{"message": {"content": content}}]}

        return Resp()


def test_llm_output_is_validated_and_cached(monkeypatch):
    monkeypatch.setattr(config, "LLM_BASE_URL", "http://x")
    monkeypatch.setattr(config, "LLM_MODEL", "m")
    llm._cache.clear()
    fake = FakeLLM('{"picks": [{"id": 999, "why": "made up"}, {"id": 2, "why": "real"}, {"id": 2, "why": "dupe"}, "junk"],'
                   ' "similar": [2, 5, 999, 5, "x", 7]}')
    assert asyncio.run(llm.pick(fake, "viewer", MOVIES, 5)) == ([(2, "real")], [5, 7])
    asyncio.run(llm.pick(fake, "viewer", MOVIES, 5))
    assert fake.calls == 1


def test_runtime_is_double_checked(client):
    data = get(client, "/api/recommend", language="te", genre="comedy", length="2h").json()
    assert 5 not in ids(data) + ids(data, "also_try")


def test_llm_interpret_rejects_unknown_moods(monkeypatch):
    monkeypatch.setattr(config, "LLM_BASE_URL", "http://x")
    monkeypatch.setattr(config, "LLM_MODEL", "m")
    moods = {"chill": ["Chill", "Keep it easy", "Wake me up"]}
    assert asyncio.run(llm.interpret(FakeLLM('{"mood": "hacked", "direction": "match"}'), "t", moods)) is None
    assert asyncio.run(llm.interpret(FakeLLM('{"mood": "chill", "direction": "flip", "crisis": "yes"}'), "t", moods)) == \
        {"mood": "chill", "direction": "flip", "crisis": False}
    assert asyncio.run(llm.interpret(FakeLLM('{"mood": "Chill", "direction": "match"}'), "t", moods))["mood"] == "chill"
