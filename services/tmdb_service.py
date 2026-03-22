# ══════════════════════════════════════════════════════════════
# services/tmdb_service.py — FIXED + OPTIMISED
# Better search: keyword-based, fuzzy, collection-aware
# LOTR / Harry Potter / franchise detection built in
# ══════════════════════════════════════════════════════════════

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

# ─────────────────────────────────────────────────────────────
# SECTION 1 — SESSION WITH CONNECTION POOLING
# ─────────────────────────────────────────────────────────────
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


# ─────────────────────────────────────────────────────────────
# SECTION 2 — BASE REQUEST WITH CACHE
# ─────────────────────────────────────────────────────────────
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


# ─────────────────────────────────────────────────────────────
# SECTION 3 — ROW BUILDER
# ─────────────────────────────────────────────────────────────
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
# SECTION 4 — SMART KEYWORD SEARCH (FIXED)
# Searches by keyword, finds collections, handles franchises
# ─────────────────────────────────────────────────────────────

def smart_search(query: str, media_filter: str = 'All') -> dict:
    """
    Full smart search — tries multiple strategies in order:
    1. TMDB collection search (finds Lord of the Rings, Harry Potter etc.)
    2. Multi-search (movies + shows)
    3. Keyword search via discover
    4. Person search (returns their filmography)

    Returns: {
        'type': 'collection' | 'results' | 'person',
        'collection': dict or None,
        'results': list of row dicts,
        'person_name': str or None,
    }
    """
    query = query.strip()
    rows  = []
    seen  = set()

    def add_row(item, media):
        row = build_row(item, media)
        t   = row.get('title', '')
        if t and t not in seen and row.get('vote_count', 0) >= 5:
            seen.add(t)
            rows.append(row)

    # ── Strategy 1: Collection search ────────────────────────
    coll_data = tmdb_get('search/collection', {'query': query}, CACHE_TTL_DETAILS)
    colls     = coll_data.get('results', [])
    if colls:
        best_coll  = colls[0]
        parts_data = tmdb_get('collection/' + str(best_coll['id']), {}, CACHE_TTL_DETAILS)
        parts      = parts_data.get('parts', [])
        coll_rows  = []
        for item in parts:
            item['media_type'] = 'movie'
            coll_rows.append(build_row(item, 'movie'))
        if coll_rows:
            coll_rows.sort(key=lambda r: r.get('year', '0'))
            return {
                'type':        'collection',
                'collection':  {'name': best_coll.get('name', query), 'id': best_coll['id']},
                'results':     coll_rows,
                'person_name': None,
            }

    # ── Strategy 2: Multi search ──────────────────────────────
    multi_data = tmdb_get('search/multi', {'query': query, 'page': 1}, CACHE_TTL_DETAILS)
    multi_data2= tmdb_get('search/multi', {'query': query, 'page': 2}, CACHE_TTL_DETAILS)
    all_multi  = multi_data.get('results', []) + multi_data2.get('results', [])

    person_result = None
    for item in all_multi:
        mt = item.get('media_type', '')
        if mt == 'person':
            if not person_result:
                person_result = item
        elif mt in ('movie', 'tv'):
            if media_filter == '🎬 Movies' and mt != 'movie': continue
            if media_filter == '📺 Shows'  and mt != 'tv':    continue
            add_row(item, mt)

    # ── Strategy 3: Keyword/discover search ───────────────────
    # Search by keyword ID for better results
    kw_data = tmdb_get('search/keyword', {'query': query}, CACHE_TTL_DETAILS)
    kw_list = kw_data.get('results', [])
    if kw_list:
        kw_ids = ','.join(str(k['id']) for k in kw_list[:3])
        for media in (['movie', 'tv'] if media_filter == 'All' else
                      ['movie'] if '🎬' in media_filter else ['tv']):
            kw_disc = tmdb_get(
                'discover/' + media,
                {'with_keywords': kw_ids, 'sort_by': 'popularity.desc', 'page': 1},
                CACHE_TTL_DETAILS
            )
            for item in kw_disc.get('results', []):
                add_row(item, media)

    # ── Strategy 4: Movie + TV title search ───────────────────
    for stype in (['movie', 'tv'] if media_filter == 'All' else
                  ['movie'] if '🎬' in media_filter else ['tv']):
        for page in [1, 2]:
            s_data = tmdb_get('search/' + stype, {'query': query, 'page': page}, CACHE_TTL_DETAILS)
            for item in s_data.get('results', []):
                add_row(item, stype)

    # ── If only person found ──────────────────────────────────
    if not rows and person_result:
        credits = tmdb_get(
            'person/' + str(person_result['id']) + '/combined_credits', {},
            CACHE_TTL_DETAILS
        )
        for item in sorted(credits.get('cast', []),
                           key=lambda x: x.get('vote_count', 0), reverse=True)[:20]:
            mt = item.get('media_type', 'movie')
            add_row(item, mt)
        return {
            'type':        'person',
            'collection':  None,
            'results':     rows,
            'person_name': person_result.get('name', query),
        }

    # Sort by popularity then rating
    rows.sort(key=lambda r: (r.get('popularity', 0) * 0.3 + r.get('rating', 0) * 0.7), reverse=True)

    return {
        'type':        'results',
        'collection':  None,
        'results':     rows[:30],
        'person_name': None,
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


# ─────────────────────────────────────────────────────────────
# SECTION 5 — DISCOVERY FUNCTIONS
# ─────────────────────────────────────────────────────────────

def fetch_popular(media: str = 'movie', pages: int = 5) -> list:
    results = []
    for page in range(1, pages + 1):
        data = tmdb_get(media + '/popular', {'page': page, 'language': 'en-US'}, CACHE_TTL_POPULAR)
        results.extend(data.get('results', []))
    return results


def fetch_trending(media: str = 'all', time_window: str = 'week', page: int = 1) -> list:
    """Fetch trending — supports pagination for next/prev."""
    # Trending endpoint doesn't support page param — fetch multiple and slice
    data = tmdb_get('trending/' + media + '/' + time_window, {}, CACHE_TTL_TRENDING)
    results = data.get('results', [])
    # Simulate pagination by slicing
    per_page = 10
    start    = (page - 1) * per_page
    end      = start + per_page
    return results[start:end] if start < len(results) else results[:per_page]


def fetch_top_rated_page(media: str = 'movie', year: int = None, page: int = 1) -> list:
    """Fetch top rated with proper pagination."""
    params = {
        'sort_by':       'vote_average.desc',
        'vote_count.gte': 100,
        'page':           page,
    }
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


# ─────────────────────────────────────────────────────────────
# SECTION 6 — DETAIL FUNCTIONS (with safe provider parsing)
# ─────────────────────────────────────────────────────────────

def fetch_details(tmdb_id: int, media: str = 'movie') -> dict:
    endpoint = ('movie/' if media == 'movie' else 'tv/') + str(tmdb_id)
    return tmdb_get(endpoint, {}, CACHE_TTL_DETAILS)


def fetch_credits(tmdb_id: int, media: str = 'movie') -> dict:
    endpoint = ('movie/' if media == 'movie' else 'tv/') + str(tmdb_id) + '/credits'
    return tmdb_get(endpoint, {}, CACHE_TTL_DETAILS)


def fetch_watch_providers(tmdb_id: int, media: str = 'movie', region: str = None) -> dict:
    """
    FIXED: Safely parses provider data.
    TMDB returns provider_name not name in some responses.
    """
    region   = region or DEFAULT_REGION
    endpoint = ('movie/' if media == 'movie' else 'tv/') + str(tmdb_id) + '/watch/providers'
    data     = tmdb_get(endpoint, {}, CACHE_TTL_PROVIDERS)
    results  = data.get('results', {})
    regional = results.get(region) or results.get('US') or {}

    def clean_providers(plist: list) -> list:
        """Normalise provider list — ensure each item has 'name' key."""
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


# ─────────────────────────────────────────────────────────────
# SECTION 7 — DATASET BUILDER
# ─────────────────────────────────────────────────────────────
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
