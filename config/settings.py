# ══════════════════════════════════════════════════════════════
# config/settings.py
# Central config — loads from .env, used by all other modules
# To change any setting: edit .env only, never this file
# ══════════════════════════════════════════════════════════════

import os
from dotenv import load_dotenv

# Load .env file
load_dotenv()


# ─────────────────────────────────────────────────────────────
# SECTION 1 — AI / GROQ
# ─────────────────────────────────────────────────────────────
GROQ_API_KEY = os.getenv('GROQ_API_KEY', '')
GROQ_MODEL   = os.getenv('GROQ_MODEL', 'llama-3.3-70b-versatile')

if not GROQ_API_KEY:
    raise EnvironmentError(
        'GROQ_API_KEY is not set. '
        'Add it to your .env file. '
        'Get a free key at https://console.groq.com'
    )




# ─────────────────────────────────────────────────────────────
# SECTION 1 — AI / GEMINI
# ─────────────────────────────────────────────────────────────



GEMINI_API_KEY = ''
GEMINI_MODEL   = ''

# ─────────────────────────────────────────────────────────────
# SECTION 2 — TMDB API
# ─────────────────────────────────────────────────────────────
TMDB_API_KEY    = os.getenv('TMDB_API_KEY', '')
TMDB_BASE_URL   = os.getenv('TMDB_BASE_URL', 'https://api.themoviedb.org/3')
TMDB_IMAGE_BASE = os.getenv('TMDB_IMAGE_BASE', 'https://image.tmdb.org/t/p')

# Image size helpers
TMDB_POSTER_SM  = TMDB_IMAGE_BASE + '/w92'
TMDB_POSTER_MD  = TMDB_IMAGE_BASE + '/w185'
TMDB_POSTER_LG  = TMDB_IMAGE_BASE + '/w342'

if not TMDB_API_KEY:
    raise EnvironmentError(
        'TMDB_API_KEY is not set. '
        'Get a free key at https://www.themoviedb.org/settings/api'
    )


# ─────────────────────────────────────────────────────────────
# SECTION 3 — DATABASE (MySQL)
# ─────────────────────────────────────────────────────────────
DB_HOST     = os.getenv('DB_HOST', 'localhost')
DB_PORT     = int(os.getenv('DB_PORT', 3306))
DB_NAME     = os.getenv('DB_NAME', 'reelgenie')
DB_USER     = os.getenv('DB_USER', 'reelgenie_user')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')

# SQLAlchemy connection string — used by connection.py
# Switching to RDS later = change DB_HOST in .env only
DB_URL = (
    'mysql+mysqlconnector://'
    + DB_USER + ':'
    + DB_PASSWORD + '@'
    + DB_HOST + ':'
    + str(DB_PORT) + '/'
    + DB_NAME
    + '?charset=utf8mb4'
)


# ─────────────────────────────────────────────────────────────
# SECTION 4 — APP SETTINGS
# ─────────────────────────────────────────────────────────────
APP_NAME       = os.getenv('APP_NAME', 'ReelGenie')
APP_ENV        = os.getenv('APP_ENV', 'production')
APP_SECRET_KEY = os.getenv('APP_SECRET_KEY', 'change-me-in-production')
IS_DEV         = APP_ENV == 'development'

# ─────────────────────────────────────────────────────────────
# SECTION 5 — REGION & LANGUAGE
# ─────────────────────────────────────────────────────────────
DEFAULT_REGION   = os.getenv('DEFAULT_REGION', 'IN')
DEFAULT_LANGUAGE = os.getenv('DEFAULT_LANGUAGE', 'en-IN')

# All supported regions with display labels and flags
REGIONS = {
    'IN': {'label': 'India',          'flag': '🇮🇳'},
    'US': {'label': 'United States',  'flag': '🇺🇸'},
    'GB': {'label': 'United Kingdom', 'flag': '🇬🇧'},
    'AU': {'label': 'Australia',      'flag': '🇦🇺'},
    'CA': {'label': 'Canada',         'flag': '🇨🇦'},
    'DE': {'label': 'Germany',        'flag': '🇩🇪'},
    'FR': {'label': 'France',         'flag': '🇫🇷'},
    'JP': {'label': 'Japan',          'flag': '🇯🇵'},
    'KR': {'label': 'South Korea',    'flag': '🇰🇷'},
    'BR': {'label': 'Brazil',         'flag': '🇧🇷'},
}

# All supported languages for language-based discovery
LANGUAGES = {
    '🇮🇳 Hindi':   'hi',
    '🇮🇳 Tamil':   'ta',
    '🇮🇳 Telugu':  'te',
    '🇮🇳 Kannada': 'kn',
    '🇮🇳 Bengali': 'bn',
    '🇬🇧 English': 'en',
    '🇰🇷 Korean':  'ko',
    '🇯🇵 Japanese':'ja',
    '🇪🇸 Spanish': 'es',
    '🇫🇷 French':  'fr',
    '🇩🇪 German':  'de',
    '🇮🇹 Italian': 'it',
    '🇹🇷 Turkish': 'tr',
    '🇧🇷 Portuguese': 'pt',
    '🇨🇳 Chinese': 'zh',
    '🇷🇺 Russian': 'ru',
    '🇦🇪 Arabic':  'ar',
}


# ─────────────────────────────────────────────────────────────
# SECTION 6 — TMDB CONSTANTS
# ─────────────────────────────────────────────────────────────

# Genre ID → Name mapping (TMDB standard IDs)
GENRE_MAP = {
    28:    'Action',       12:  'Adventure',   16:  'Animation',
    35:    'Comedy',       80:  'Crime',        99:  'Documentary',
    18:    'Drama',        10751:'Family',      14:  'Fantasy',
    36:    'History',      27:  'Horror',       10402:'Music',
    9648:  'Mystery',      10749:'Romance',     878: 'Sci-Fi',
    10770: 'TV Movie',     53:  'Thriller',     10752:'War',
    37:    'Western',      10759:'Action & Adventure',
    10762: 'Kids',         10763:'News',        10764:'Reality',
    10765: 'Sci-Fi & Fantasy', 10766:'Soap',   10767:'Talk',
    10768: 'War & Politics',   10759:'Action & Adventure',
}

# Reverse map: Name → ID (for filtering)
GENRE_ID_MAP = {v: k for k, v in GENRE_MAP.items()}

# All genre names for dropdowns
ALL_GENRES = sorted(list(set(GENRE_MAP.values())))

# Mood → genre mapping
MOOD_MAP = {
    '💥 Action-Pumped':    ['Action', 'Adventure', 'Thriller'],
    '😢 Emotional':        ['Drama', 'Romance'],
    '😂 Light & Fun':      ['Comedy', 'Animation', 'Family'],
    '😱 Edge of Seat':     ['Horror', 'Thriller', 'Mystery'],
    '🧠 Mind-Bending':     ['Sci-Fi', 'Mystery', 'Sci-Fi & Fantasy'],
    '✨ Feel-Good':        ['Comedy', 'Romance', 'Family'],
    '🌍 Deep & Meaningful':['Drama', 'Documentary', 'History'],
}

# OTT platform colors for badges
OTT_COLORS = {
    'Netflix':          '#E50914',
    'Prime Video':      '#00A8E1',
    'Disney+':          '#113CCF',
    'Hotstar':          '#1F80E0',
    'Apple TV+':        '#555555',
    'HBO Max':          '#5822B4',
    'Hulu':             '#1CE783',
    'SonyLIV':          '#003087',
    'ZEE5':             '#8B2FC9',
    'MX Player':        '#FF6600',
    'JioCinema':        '#0062FF',
    'Mubi':             '#000000',
    'default':          '#6C63FF',
}

# Runtime filter options
RUNTIME_OPTS = {
    '⚡ Under 90 min':    (1,   89),
    '🎬 90 - 120 min':   (90,  120),
    '🍿 120 - 150 min':  (121, 150),
    '🎭 Epic (150+ min)':(151, 999),
}

# Decade options
DECADES = {
    '📼 70s':   (1970, 1979),
    '🎞️ 80s':   (1980, 1989),
    '📹 90s':   (1990, 1999),
    '🎬 2000s': (2000, 2009),
    '📱 2010s': (2010, 2019),
    '🚀 2020s': (2020, 2026),
}

# Award keyword searches
AWARD_KEYWORDS = {
    '🏆 Oscar Best Picture':  'academy award best picture oscar winner',
    '🎬 Oscar Best Director': 'academy award best director oscar',
    '📺 Emmy Best Drama':     'emmy award outstanding drama series',
    '📺 Emmy Best Comedy':    'emmy award outstanding comedy series',
    '🌍 Golden Globe Film':   'golden globe best motion picture',
    '🎭 Cannes Palme d Or':   'palme dor cannes film festival winner',
}


# ─────────────────────────────────────────────────────────────
# SECTION 7 — CACHE SETTINGS
# ─────────────────────────────────────────────────────────────
# TMDB cache TTL in seconds
CACHE_TTL_TRENDING  = 3600      # 1 hour  — changes daily
CACHE_TTL_POPULAR   = 86400     # 24 hours — changes weekly
CACHE_TTL_DETAILS   = 604800    # 7 days  — rarely changes
CACHE_TTL_PROVIDERS = 86400     # 24 hours — OTT changes occasionally
CACHE_MAX_ENTRIES   = 2000      # max rows in tmdb_cache table


# ─────────────────────────────────────────────────────────────
# SECTION 8 — RECOMMENDER SETTINGS
# ─────────────────────────────────────────────────────────────
TFIDF_MAX_FEATURES  = 10000
TFIDF_NGRAM_RANGE   = (1, 2)
TFIDF_STOP_WORDS    = 'english'
DATASET_PAGES       = 10        # pages of popular content to fetch on startup
MIN_VOTE_COUNT      = 50        # minimum votes for a title to be recommended

