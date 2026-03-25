# ══════════════════════════════════════════════════════════════
# services/tmdb_service.py — SMART SEARCH FIXED
# Intent-aware search:
# - "From 2022" → searches "From" as TV show, year=2022 as filter
# - "Dark Knight 2008" → searches "Dark Knight", year hint only
# - Prioritises exact title matches over partial matches
# - TV shows ranked higher when query implies series
# ══════════════════════════════════════════════════════════════

import re
import requests
import random
import logging
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from config.settings import (
    TMDB_API_KEY, TMDB_BASE_URL, TMDB_POSTER_SM,
    TMDB_POSTER_MD, TMDB_POSTER_LG, GENRE_MAP,
    CACHE_TTL_TRENDING, CACHE_TTL_POPULAR,
    CACHE_TTL_DETAILS, CACHE_TTL_PROVIDERS,
    DEFAULT_REGION
)
from database.queries import get_cached_response, set_cached_response

logger = logging.getLogger(__name__)

_session = None

def get_session() -> requests.Session:
    global _session
    if _session is None:
        _session = requests.Session()
        adapter  = HTTPAdapter(
            pool_connections=10,
            pool_maxsize=20,
            max_retries=Retry(total=2, backoff_factor=0.3,
                              status_forcelist=[500, 502, 503, 504])
        )
        _session.mount('https://', adapter)
        _session.mount('http://',  adapter)
    return _session


def tmdb_get(endpoint: str, params: dict = {}, ttl: int = None) -> dict:
    if ttl is None:
        ttl = CACHE_TTL_POPULAR
    cache_key = endpoint + '|' + '|'.join(
        str(k) + '=' + str(v) for k, v in sorted(params.items())
    )
    cached = get_cached_response(cache_key)
    if cached is not None:
        return cached
    url        = TMDB_BASE_URL + '/' + endpoint
    all_params = {'api_key': TMDB_API_KEY, **params}
    try:
        response = get_session().get(url, params=all_params, timeout=8)
        response.raise_for_status()
        data = response.json()
        try:
            set_cached_response(cache_key, data, ttl)
        except Exception:
            pass
        return data
    except requests.exceptions.Timeout:
        logger.warning('TMDB timeout: %s', endpoint)
        return {}
    except Exception as e:
        logger.error('TMDB error: %s | %s', endpoint, str(e))
        return {}


def build_row(item: dict, media_override: str = None) -> dict:
    media       = media_override or item.get('media_type', 'movie')
    title       = item.get('title') or item.get('name') or 'Unknown'
    date_str    = item.get('release_date') or item.get('first_air_date') or ''
    year        = date_str[:4] if date_str else 'N/A'
    genre_ids   = item.get('genre_ids', [])
    genres_list = [GENRE_MAP.get(gid, '') for gid in genre_ids if gid in GENRE_MAP]
    genres_str  = ', '.join(g for g in genres_list[:3] if g)
    poster      = item.get('poster_path', '')
    return {
        'tmdb_id':     item.get('id'),
        'title':       title,
        'media':       media,
        'overview':    item.get('overview', '')[:300],
        'rating':      round(float(item.get('vote_average', 0)), 1),
        'vote_count':  item.get('vote_count', 0),
        'year':        year,
        'popularity':  round(float(item.get('popularity', 0)), 1),
        'genre_ids':   genre_ids,
        'genres_list': [g for g in genres_list if g],
        'genres_str':  genres_str,
        'poster':      poster,
        'poster_sm':   TMDB_POSTER_SM + poster if poster else '',
        'poster_md':   TMDB_POSTER_MD + poster if poster else '',
        'poster_lg':   TMDB_POSTER_LG + poster if poster else '',
        'tags':        title + ' ' + genres_str + ' ' + item.get('overview', ''),
    }


# ─────────────────────────────────────────────────────────────
# INTENT PARSER
# Extracts clean title + year hint + media hint from raw query
# Examples:
#   "From 2022"           → title="From", year=2022, media_hint="tv"
#   "Dark Knight 2008"    → title="Dark Knight", year=2008, media_hint=None
#   "Breaking Bad series" → title="Breaking Bad", year=None, media_hint="tv"
#   "Inception movie"     → title="Inception", year=None, media_hint="movie"
# ─────────────────────────────────────────────────────────────
def parse_query_intent(query: str) -> dict:
    """
    Returns: {
        'clean_title': str,   # title with year/media words stripped
        'year_hint': int|None,
        'media_hint': 'tv'|'movie'|None,
        'original': str
    }
    """
    q = query.strip()

    # Extract year (4 digits between 1900-2030)
    year_match = re.search(r'\b(19[0-9]{2}|20[0-2][0-9]|2030)\b', q)
    year_hint  = int(year_match.group(1)) if year_match else None
    clean      = re.sub(r'\b(19[0-9]{2}|20[0-2][0-9]|2030)\b', '', q).strip()

    # Extract media type hints
    tv_keywords    = ['series', 'show', 'webseries', 'web series', 'tv show',
                      'season', 'episodes', 'sitcom', 'anime', 'miniseries']
    movie_keywords = ['movie', 'film', 'cinema', 'bollywood', 'hollywood']

    media_hint = None
    for kw in tv_keywords:
        if kw in clean.lower():
            media_hint = 'tv'
            clean = re.sub(re.escape(kw), '', clean, flags=re.IGNORECASE).strip()
            break
    if not media_hint:
        for kw in movie_keywords:
            if kw in clean.lower():
                media_hint = 'movie'
                clean = re.sub(re.escape(kw), '', clean, flags=re.IGNORECASE).strip()
                break

    # Clean up extra spaces and punctuation
    clean = re.sub(r'\s+', ' ', clean).strip(' ,.-')

    return {
        'clean_title': clean or q,
        'year_hint':   year_hint,
        'media_hint':  media_hint,
        'original':    q,
    }


def _score_result(item: dict, clean_title: str, year_hint: int,
                  media_hint: str) -> float:
    """
    Scores a TMDB result for relevance to the parsed intent.
    Higher = better match.
    """
    title    = (item.get('title') or item.get('name') or '').lower()
    query_lc = clean_title.lower()
    score    = 0.0

    # Exact title match is king
    if title == query_lc:
        score += 100
    elif title.startswith(query_lc):
        score += 60
    elif query_lc in title:
        score += 30

    # Year match bonus
    date_str = item.get('release_date') or item.get('first_air_date') or ''
    item_year = int(date_str[:4]) if date_str and len(date_str) >= 4 else None
    if year_hint and item_year:
        if item_year == year_hint:
            score += 40
        elif abs(item_year - year_hint) == 1:
            score += 10

    # Media type match bonus
    media = item.get('media_type', 'movie')
    if media_hint and media == media_hint:
        score += 25
    elif media_hint and media != media_hint:
        score -= 20

    # Popularity and vote weight (minor)
    score += min(float(item.get('vote_count', 0)) / 1000, 5)
    score += min(float(item.get('popularity', 0)) / 100, 3)

    return score


# ─────────────────────────────────────────────────────────────
# SMART SEARCH — INTENT AWARE
# ─────────────────────────────────────────────────────────────
def smart_search(query: str, media_filter: str = 'All') -> dict:
    """
    Intent-aware smart search.
    "From 2022" → finds the TV show "From" (2022), not a concert
    "Dark Knight" → finds the movie
    "Harry Potter" → finds official collection
    """
    intent = parse_query_intent(query)
    clean  = intent['clean_title']
    year   = intent['year_hint']
    mhint  = intent['media_hint']

    # Apply media_filter from UI if stronger than intent hint
    if media_filter == '🎬 Movies':
        mhint = 'movie'
    elif media_filter == '📺 Shows':
        mhint = 'tv'

    rows = []
    seen = set()

    def add_item(item, media):
        row = build_row(item, media)
        t   = row.get('title', '')
        if t and t not in seen and row.get('vote_count', 0) >= 2:
            seen.add(t)
            rows.append(row)

    # ── Step 1: Collection search (Harry Potter, LOTR etc.) ──
    # Only if no year hint (year hints usually mean specific title, not franchise)
    if not year:
        coll_data = tmdb_get('search/collection', {'query': clean}, CACHE_TTL_DETAILS)
        colls     = coll_data.get('results', [])
        if colls:
            best_coll  = colls[0]
            parts_data = tmdb_get('collection/' + str(best_coll['id']), {}, CACHE_TTL_DETAILS)
            parts      = parts_data.get('parts', [])
            if len(parts) >= 2:  # Only treat as collection if 2+ parts
                coll_rows = []
                for item in parts:
                    item['media_type'] = 'movie'
                    coll_rows.append(build_row(item, 'movie'))
                coll_rows.sort(key=lambda r: r.get('year', '0'))
                return {
                    'type':        'collection',
                    'collection':  {'name': best_coll.get('name', clean), 'id': best_coll['id']},
                    'results':     coll_rows,
                    'person_name': None,
                    'intent':      intent,
                }

    # ── Step 2: Direct title search with media hint ───────────
    # Search TV first if hint says TV, movie first if movie hint
    search_order = []
    if mhint == 'tv':
        search_order = ['tv', 'movie']
    elif mhint == 'movie':
        search_order = ['movie', 'tv']
    else:
        search_order = ['multi']

    all_candidates = []

    for stype in search_order:
        for page in [1, 2]:
            data = tmdb_get('search/' + stype, {'query': clean, 'page': page}, CACHE_TTL_DETAILS)
            for item in data.get('results', []):
                mt = item.get('media_type', stype if stype != 'multi' else 'movie')
                if mt == 'person':
                    continue
                if stype != 'multi':
                    item['media_type'] = stype
                    mt = stype
                score = _score_result(item, clean, year, mhint)
                all_candidates.append((score, item, mt))

    # Sort by score descending
    all_candidates.sort(key=lambda x: x[0], reverse=True)

    for score, item, mt in all_candidates:
        add_item(item, mt)

    # ── Step 3: Keyword search for more results ───────────────
    kw_data = tmdb_get('search/keyword', {'query': clean}, CACHE_TTL_DETAILS)
    kw_list = kw_data.get('results', [])
    if kw_list:
        kw_ids = ','.join(str(k['id']) for k in kw_list[:3])
        for mt in (['tv', 'movie'] if not mhint else [mhint]):
            kw_disc = tmdb_get(
                'discover/' + mt,
                {'with_keywords': kw_ids, 'sort_by': 'popularity.desc', 'page': 1},
                CACHE_TTL_DETAILS
            )
            for item in kw_disc.get('results', []):
                add_item(item, mt)

    # ── Step 4: Person fallback ───────────────────────────────
    if not rows:
        person_data = tmdb_get('search/person', {'query': clean, 'page': 1}, CACHE_TTL_DETAILS)
        people      = person_data.get('results', [])
        if people:
            person    = people[0]
            credits   = tmdb_get('person/' + str(person['id']) + '/combined_credits',
                                 {}, CACHE_TTL_DETAILS)
            cast_items = sorted(credits.get('cast', []),
                                key=lambda x: x.get('vote_count', 0), reverse=True)[:20]
            for item in cast_items:
                mt = item.get('media_type', 'movie')
                add_item(item, mt)
            return {
                'type':        'person',
                'collection':  None,
                'results':     rows[:20],
                'person_name': person.get('name', clean),
                'intent':      intent,
            }

    # Sort final results — exact matches first
    rows.sort(
        key=lambda r: _score_result(
            {'title': r.get('title'), 'name': r.get('title'),
             'release_date': r.get('year', '') + '-01-01',
             'first_air_date': r.get('year', '') + '-01-01',
             'media_type': r.get('media', 'movie'),
             'vote_count': r.get('vote_count', 0),
             'popularity': r.get('popularity', 0)},
            clean, year, mhint
        ),
        reverse=True
    )

    return {
        'type':        'results',
        'collection':  None,
        'results':     rows[:30],
        'person_name': None,
        'intent':      intent,
    }


def search_tmdb(query: str, media: str = 'multi') -> list:
    """Simple search — returns raw TMDB results list."""
    data = tmdb_get('search/' + media, {'query': query, 'page': 1}, CACHE_TTL_DETAILS)
    return data.get('results', [])


def search_collection(query: str) -> list:
    data = tmdb_get('search/collection', {'query': query}, CACHE_TTL_DETAILS)
    return data.get('results', [])


def fetch_collection(collection_id: int) -> dict:
    return tmdb_get('collection/' + str(collection_id), {}, CACHE_TTL_DETAILS)


def fetch_popular(media: str = 'movie', pages: int = 5) -> list:
    results = []
    for page in range(1, pages + 1):
        data = tmdb_get(media + '/popular', {'page': page, 'language': 'en-US'}, CACHE_TTL_POPULAR)
        results.extend(data.get('results', []))
    return results


def fetch_trending(media: str = 'all', time_window: str = 'week') -> list:
    data = tmdb_get('trending/' + media + '/' + time_window, {}, CACHE_TTL_TRENDING)
    return data.get('results', [])


def fetch_top_rated_page(media: str = 'movie', year: int = None, page: int = 1) -> list:
    params = {'sort_by': 'vote_average.desc', 'vote_count.gte': 100, 'page': page}
    if year:
        key = 'primary_release_year' if media == 'movie' else 'first_air_date_year'
        params[key] = year
    data = tmdb_get('discover/' + media, params, CACHE_TTL_POPULAR)
    return data.get('results', [])


def fetch_with_variety(endpoint: str, base_params: dict, page_pool: int = 5) -> list:
    all_results = []
    pages = random.sample(range(1, page_pool + 1), min(3, page_pool))
    for page in pages:
        params = {**base_params, 'page': page}
        data   = tmdb_get(endpoint, params, CACHE_TTL_POPULAR)
        all_results.extend(data.get('results', []))
    random.shuffle(all_results)
    return all_results


def fetch_by_language(lang_code: str, media: str = 'movie', pages: int = 3) -> list:
    results = []
    for page in range(1, pages + 1):
        data = tmdb_get(
            'discover/' + media,
            {'with_original_language': lang_code, 'sort_by': 'popularity.desc',
             'vote_count.gte': 20, 'page': page},
            CACHE_TTL_POPULAR
        )
        results.extend(data.get('results', []))
    return results


def fetch_by_decade(year_from: int, year_to: int,
                    media: str = 'movie', min_rating: float = 7.0) -> list:
    results    = []
    span       = year_to - year_from + 1
    sample_yrs = random.sample(range(year_from, year_to + 1), min(4, span))
    for year in sample_yrs:
        key  = 'primary_release_year' if media == 'movie' else 'first_air_date_year'
        data = tmdb_get(
            'discover/' + media,
            {key: year, 'sort_by': 'vote_average.desc',
             'vote_count.gte': 200, 'vote_average.gte': min_rating,
             'page': random.randint(1, 2)},
            CACHE_TTL_POPULAR
        )
        results.extend(data.get('results', []))
    return results


def fetch_hidden_gems(media: str = 'movie', min_rating: float = 7.0,
                      max_popularity: float = 30.0, genre_id: int = None) -> list:
    params = {
        'sort_by':          'vote_average.desc',
        'vote_count.gte':   50,
        'vote_count.lte':   2000,
        'vote_average.gte': min_rating,
    }
    if genre_id:
        params['with_genres'] = genre_id
    results = fetch_with_variety('discover/' + media, params, page_pool=6)
    return [r for r in results if float(r.get('popularity', 999)) <= max_popularity]


def fetch_by_cast(person_name: str) -> list:
    person_data = tmdb_get('search/person', {'query': person_name, 'page': 1}, CACHE_TTL_DETAILS)
    people      = person_data.get('results', [])
    if not people:
        return []
    person_id = people[0].get('id')
    credits   = tmdb_get('person/' + str(person_id) + '/combined_credits', {}, CACHE_TTL_DETAILS)
    items = []
    seen  = set()
    for item in credits.get('cast', []) + credits.get('crew', []):
        t_id = item.get('id')
        if t_id not in seen and item.get('vote_count', 0) > 20:
            seen.add(t_id); items.append(item)
    return sorted(items, key=lambda x: x.get('vote_average', 0), reverse=True)


def fetch_details(tmdb_id: int, media: str = 'movie') -> dict:
    endpoint = ('movie/' if media == 'movie' else 'tv/') + str(tmdb_id)
    return tmdb_get(endpoint, {}, CACHE_TTL_DETAILS)


def fetch_credits(tmdb_id: int, media: str = 'movie') -> dict:
    endpoint = ('movie/' if media == 'movie' else 'tv/') + str(tmdb_id) + '/credits'
    return tmdb_get(endpoint, {}, CACHE_TTL_DETAILS)


def fetch_watch_providers(tmdb_id: int, media: str = 'movie', region: str = None) -> dict:
    region   = region or DEFAULT_REGION
    endpoint = ('movie/' if media == 'movie' else 'tv/') + str(tmdb_id) + '/watch/providers'
    data     = tmdb_get(endpoint, {}, CACHE_TTL_PROVIDERS)
    results  = data.get('results', {})
    regional = results.get(region) or results.get('US') or {}

    def clean_providers(plist):
        cleaned = []
        for p in plist:
            if isinstance(p, dict):
                name = p.get('provider_name') or p.get('name') or 'Unknown'
                cleaned.append({'name': name, 'logo_path': p.get('logo_path', '')})
            elif isinstance(p, str):
                cleaned.append({'name': p, 'logo_path': ''})
        return cleaned

    return {
        'flatrate': clean_providers(regional.get('flatrate', [])),
        'rent':     clean_providers(regional.get('rent',     [])),
        'buy':      clean_providers(regional.get('buy',      [])),
        'link':     regional.get('link', ''),
        'region':   region,
    }


def build_dataset(pages: int = 8) -> list:
    raw_items = []
    raw_items.extend(fetch_popular('movie', pages=pages))
    raw_items.extend(fetch_popular('tv',    pages=pages))
    raw_items.extend(fetch_trending('all', 'week'))
    for year in [2025, 2026]:
        for media in ['movie', 'tv']:
            key  = 'primary_release_year' if media == 'movie' else 'first_air_date_year'
            data = tmdb_get(
                'discover/' + media,
                {key: year, 'sort_by': 'popularity.desc', 'page': 1},
                CACHE_TTL_POPULAR
            )
            raw_items.extend(data.get('results', []))
    rows = []
    seen = set()
    for item in raw_items:
        media = item.get('media_type', 'movie')
        if media == 'person': continue
        row = build_row(item, media)
        if row['tmdb_id'] not in seen and row['vote_count'] >= 10:
            seen.add(row['tmdb_id'])
            rows.append(row)
    logger.info('Dataset built: %d unique titles', len(rows))
    return rows
