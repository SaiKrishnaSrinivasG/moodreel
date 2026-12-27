LANGUAGES = {
    "en": "English",
    "hi": "Hindi",
    "te": "Telugu",
    "ta": "Tamil",
    "ml": "Malayalam",
    "kn": "Kannada",
    "bn": "Bengali",
    "mr": "Marathi",
    "ko": "Korean",
    "ja": "Japanese",
    "es": "Spanish",
    "fr": "French",
}

# key: (label, released on or after, released on or before)
ERAS = {
    "any": ("Any time", None, None),
    "2020s": ("2020s", "2020-01-01", None),
    "2010s": ("2010s", "2010-01-01", "2019-12-31"),
    "2000s": ("2000s", "2000-01-01", "2009-12-31"),
    "90s": ("90s", "1990-01-01", "1999-12-31"),
    "classic": ("Before 1990", None, "1989-12-31"),
}

# TMDB genre ids
GENRES = {
    "action": 28,
    "adventure": 12,
    "animation": 16,
    "comedy": 35,
    "crime": 80,
    "documentary": 99,
    "drama": 18,
    "family": 10751,
    "fantasy": 14,
    "history": 36,
    "horror": 27,
    "music": 10402,
    "mystery": 9648,
    "romance": 10749,
    "scifi": 878,
    "thriller": 53,
    "war": 10752,
}

# Each mood offers two ways to go: "match" leans into the feeling, "flip" pulls the other way.
MOODS = {
    "depressed": {
        "label": "Low",
        "match": {"label": "Go dark: crime, thrillers, horror", "genres": ["crime", "thriller", "horror", "mystery"]},
        "flip": {"label": "Cheer me up", "genres": ["comedy", "family", "animation"],
                 "exclude": ["horror", "thriller", "war", "crime"]},
    },
    "chill": {
        "label": "Chill",
        "match": {"label": "Keep it easy", "genres": ["comedy", "romance", "animation"],
                  "exclude": ["horror", "war", "thriller"]},
        "flip": {"label": "Wake me up", "genres": ["action", "thriller", "adventure"]},
    },
    "happy": {
        "label": "Happy",
        "match": {"label": "Keep the high going", "genres": ["comedy", "adventure", "music", "family"],
                  "exclude": ["horror", "war"]},
        "flip": {"label": "Something deep", "genres": ["drama", "history", "war"]},
    },
    "informative": {
        "label": "Curious",
        "match": {"label": "Teach me something", "genres": ["documentary", "history"]},
        "flip": {"label": "Switch my brain off", "genres": ["comedy", "animation", "action"]},
    },
    "anxious": {
        "label": "Anxious",
        "match": {"label": "Edge of my seat", "genres": ["thriller", "mystery"]},
        "flip": {"label": "Calm me down", "genres": ["family", "animation", "romance"],
                 "exclude": ["horror", "thriller", "war", "crime"]},
    },
    "bored": {
        "label": "Bored",
        "match": {"label": "Mess with my head", "genres": ["scifi", "mystery", "fantasy"]},
        "flip": {"label": "Pure adrenaline", "genres": ["action", "adventure"]},
    },
    "romantic": {
        "label": "Romantic",
        "match": {"label": "Love stories", "genres": ["romance"]},
        "flip": {"label": "Anything but love", "genres": ["action", "scifi", "horror"], "exclude": ["romance"]},
    },
    "angry": {
        "label": "Angry",
        "match": {"label": "Let it out", "genres": ["action", "crime", "war"]},
        "flip": {"label": "Cool me down", "genres": ["comedy", "animation", "family"],
                 "exclude": ["action", "war", "horror"]},
    },
    "lonely": {
        "label": "Lonely",
        "match": {"label": "Feel understood", "genres": ["drama", "romance"]},
        "flip": {"label": "Feel-good company", "genres": ["comedy", "family", "music"],
                 "exclude": ["horror", "war"]},
    },
}

SUPPORT_MOODS = {"depressed", "lonely", "anxious"}
SUPPORT_NOTE = ("If you've been feeling this way for a while, talking to someone can help. "
                "Free, confidential support near you:")
SUPPORT_URL = "https://findahelpline.com"

# Directors known for striking poster art; their best-known films fill the background wall
DIRECTORS = [
    "Quentin Tarantino", "David Fincher", "Christopher Nolan", "Stanley Kubrick", "Denis Villeneuve",
    "Wes Anderson", "Park Chan-wook", "Bong Joon Ho", "Wong Kar-wai", "Alfred Hitchcock",
    "Guillermo del Toro", "Ridley Scott", "Martin Scorsese", "Edgar Wright", "Jordan Peele",
]

# key: (label, max minutes)
RUNTIMES = {"any": ("Any length", None), "2h": ("Under 2 hours", 120), "90m": ("Under 90 min", 90)}

# key: (label, US provider names as TMDB spells them; add-on "Channel" listings are ignored)
SERVICES = {
    "netflix": ("Netflix", ["Netflix"]),
    "prime": ("Prime Video", ["Amazon Prime Video"]),
    "hulu": ("Hulu", ["Hulu"]),
    "disney": ("Disney+", ["Disney Plus"]),
    "max": ("Max", ["Max", "HBO Max"]),
    "apple": ("Apple TV+", ["Apple TV Plus", "Apple TV+"]),
    "peacock": ("Peacock", ["Peacock", "Peacock Premium"]),
    "paramount": ("Paramount+", ["Paramount Plus", "Paramount+"]),
    "sunnxt": ("Sun NXT", ["Sun Nxt"]),
    "aha": ("aha", ["aha"]),
    "zee5": ("ZEE5", ["Zee5", "ZEE5"]),
    "tubi": ("Tubi (free)", ["Tubi TV", "Tubi"]),
}

# Certifications treated as adults-only when "Family friendly" is on
MATURE = {"US": {"R", "NC-17"}, "IN": {"A", "S"}}

# Themes kept out for people who say they feel low, lonely or anxious
DARK_THEMES = {"suicide", "suicide attempt", "suicidal", "self-harm", "self harm", "self-destruction"}

# Free-text mood descriptions that should always surface support first
CRISIS = r"suicid|kill (my ?self|me)|end (it all|my life)|want to die|self[- ]?harm|hurt(ing)? myself|no reason to live"

# Tones the Ask box can request; used only to brief the curator
TONES = ["any", "light", "funny", "feel-good", "romantic", "thoughtful", "dark", "intense", "scary", "action-packed"]
