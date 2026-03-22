# ══════════════════════════════════════════════════════════════
# database/queries.py
# All SQL queries in one place — organized by domain
# Every DB operation in the app calls a function from here.
# To change any query: edit only this file.
# ══════════════════════════════════════════════════════════════

import json
import logging
from datetime import datetime, timedelta
from database.connection import execute_query, execute_many
from config.settings import CACHE_TTL_POPULAR

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# SECTION 1 — USER QUERIES
# ─────────────────────────────────────────────────────────────

def create_user(username: str, email: str, password_hash: str, region: str = 'IN') -> int:
    """
    Creates a new user account.
    Returns: new user's id, or raises exception if email/username taken.
    """
    sql = """
        INSERT INTO users (username, email, password_hash, region)
        VALUES (%s, %s, %s, %s)
    """
    return execute_query(sql, (username, email.lower(), password_hash, region))


def get_user_by_email(email: str) -> dict:
    """
    Fetches a user row by email.
    Returns: dict with user fields, or None if not found.
    """
    sql = """
        SELECT id, username, email, password_hash, region,
               created_at, last_login, is_active
        FROM users
        WHERE email = %s AND is_active = 1
        LIMIT 1
    """
    return execute_query(sql, (email.lower(),), fetch='one')


def get_user_by_id(user_id: int) -> dict:
    """Fetches a user row by ID."""
    sql = """
        SELECT id, username, email, region, created_at, last_login
        FROM users
        WHERE id = %s AND is_active = 1
        LIMIT 1
    """
    return execute_query(sql, (user_id,), fetch='one')


def get_user_by_username(username: str) -> dict:
    """Fetches a user row by username."""
    sql = """
        SELECT id, username, email, region, created_at
        FROM users
        WHERE LOWER(username) = LOWER(%s) AND is_active = 1
        LIMIT 1
    """
    return execute_query(sql, (username,), fetch='one')


def update_last_login(user_id: int) -> None:
    """Updates last_login timestamp."""
    sql = "UPDATE users SET last_login = NOW() WHERE id = %s"
    execute_query(sql, (user_id,))


def update_user_region(user_id: int, region: str) -> None:
    """Updates a user's preferred region."""
    sql = "UPDATE users SET region = %s WHERE id = %s"
    execute_query(sql, (region, user_id))


def email_exists(email: str) -> bool:
    """Returns True if the email is already registered."""
    sql = "SELECT COUNT(*) as cnt FROM users WHERE email = %s"
    result = execute_query(sql, (email.lower(),), fetch='one')
    return result['cnt'] > 0 if result else False


def username_exists(username: str) -> bool:
    """Returns True if the username is already taken."""
    sql = "SELECT COUNT(*) as cnt FROM users WHERE username = %s"
    result = execute_query(sql, (username,), fetch='one')
    return result['cnt'] > 0 if result else False


# ─────────────────────────────────────────────────────────────
# SECTION 2 — USER STATS QUERIES (liked / disliked / watched)
# ─────────────────────────────────────────────────────────────

def add_user_stat(user_id: int, action: str, title: str,
                  tmdb_id: int = None, media_type: str = 'movie') -> bool:
    """
    Adds a liked/disliked/watched entry for a user.
    Silently ignores if the entry already exists.
    Returns True on success.
    """
    sql = """
        INSERT IGNORE INTO user_stats (user_id, action, title, tmdb_id, media_type)
        VALUES (%s, %s, %s, %s, %s)
    """
    execute_query(sql, (user_id, action, title, tmdb_id, media_type))
    _update_profile_counts(user_id)
    return True


def remove_user_stat(user_id: int, action: str, title: str) -> bool:
    """
    Removes a liked/disliked/watched entry.
    Returns True if a row was deleted.
    """
    sql = """
        DELETE FROM user_stats
        WHERE user_id = %s AND action = %s AND title = %s
    """
    execute_query(sql, (user_id, action, title))
    _update_profile_counts(user_id)
    return True


def get_user_stats(user_id: int) -> dict:
    """
    Returns all stats for a user.
    Returns: {
        'liked':    ['Title1', 'Title2', ...],
        'disliked': [...],
        'watched':  [...],
    }
    """
    sql = """
        SELECT action, title
        FROM user_stats
        WHERE user_id = %s
        ORDER BY created_at ASC
    """
    rows = execute_query(sql, (user_id,), fetch='all') or []

    result = {'liked': [], 'disliked': [], 'watched': []}
    for row in rows:
        action = row['action']
        if action in result:
            result[action].append(row['title'])
    return result


def get_user_stat_titles(user_id: int, action: str) -> list:
    """Returns just the title list for a specific action."""
    sql = """
        SELECT title FROM user_stats
        WHERE user_id = %s AND action = %s
        ORDER BY created_at ASC
    """
    rows = execute_query(sql, (user_id, action), fetch='all') or []
    return [r['title'] for r in rows]


def title_in_stats(user_id: int, action: str, title: str) -> bool:
    """Checks if a specific title is in the user's stats for a given action."""
    sql = """
        SELECT COUNT(*) as cnt FROM user_stats
        WHERE user_id = %s AND action = %s AND title = %s
    """
    result = execute_query(sql, (user_id, action, title), fetch='one')
    return result['cnt'] > 0 if result else False


# ─────────────────────────────────────────────────────────────
# SECTION 3 — WATCHLIST QUERIES
# ─────────────────────────────────────────────────────────────

def add_to_watchlist(user_id: int, title: str,
                     tmdb_id: int = None, media_type: str = 'movie') -> bool:
    """
    Adds a title to the user's watchlist.
    Silently ignores if already in the list.
    """
    sql = """
        INSERT IGNORE INTO user_watchlist (user_id, title, tmdb_id, media_type)
        VALUES (%s, %s, %s, %s)
    """
    execute_query(sql, (user_id, title, tmdb_id, media_type))
    return True


def remove_from_watchlist(user_id: int, title: str) -> bool:
    """Removes a title from the user's watchlist."""
    sql = """
        DELETE FROM user_watchlist
        WHERE user_id = %s AND title = %s
    """
    execute_query(sql, (user_id, title))
    return True


def get_watchlist(user_id: int) -> list:
    """
    Returns the user's full watchlist.
    Returns: list of dicts with title, tmdb_id, media_type, added_at
    """
    sql = """
        SELECT title, tmdb_id, media_type, added_at
        FROM user_watchlist
        WHERE user_id = %s
        ORDER BY added_at DESC
    """
    return execute_query(sql, (user_id,), fetch='all') or []


def get_watchlist_titles(user_id: int) -> list:
    """Returns just the title strings from the watchlist."""
    rows = get_watchlist(user_id)
    return [r['title'] for r in rows]


def title_in_watchlist(user_id: int, title: str) -> bool:
    """Checks if a title is in the user's watchlist."""
    sql = """
        SELECT COUNT(*) as cnt FROM user_watchlist
        WHERE user_id = %s AND title = %s
    """
    result = execute_query(sql, (user_id, title), fetch='one')
    return result['cnt'] > 0 if result else False


def clear_watchlist(user_id: int) -> None:
    """Removes all titles from a user's watchlist."""
    execute_query("DELETE FROM user_watchlist WHERE user_id = %s", (user_id,))


# ─────────────────────────────────────────────────────────────
# SECTION 4 — USER PROFILE QUERIES
# ─────────────────────────────────────────────────────────────

def get_user_profile(user_id: int) -> dict:
    """
    Returns the user's taste profile.
    Returns: dict with all profile fields, or a fresh default profile.
    """
    sql = """
        SELECT user_id, liked_genres, disliked_genres,
               top_liked_genres, top_disliked_genres,
               preferred_media, preferred_year_from, preferred_year_to,
               avg_rating_pref, taste_summary,
               total_liked, total_disliked, total_watched,
               last_updated
        FROM user_profile
        WHERE user_id = %s
        LIMIT 1
    """
    row = execute_query(sql, (user_id,), fetch='one')

    if not row:
        return _default_profile(user_id)

    # Parse JSON fields back to Python dicts/lists
    for field in ['liked_genres', 'disliked_genres', 'top_liked_genres', 'top_disliked_genres']:
        if isinstance(row.get(field), str):
            try:
                row[field] = json.loads(row[field])
            except (json.JSONDecodeError, TypeError):
                row[field] = {} if 'genres' in field and 'top' not in field else []

    return row


def save_user_profile(user_id: int, profile: dict) -> None:
    """
    Inserts or updates the user's taste profile.
    Uses INSERT ... ON DUPLICATE KEY UPDATE for upsert behaviour.
    """
    sql = """
        INSERT INTO user_profile (
            user_id, liked_genres, disliked_genres,
            top_liked_genres, top_disliked_genres,
            preferred_media, preferred_year_from, preferred_year_to,
            avg_rating_pref, taste_summary,
            total_liked, total_disliked, total_watched
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            liked_genres        = VALUES(liked_genres),
            disliked_genres     = VALUES(disliked_genres),
            top_liked_genres    = VALUES(top_liked_genres),
            top_disliked_genres = VALUES(top_disliked_genres),
            preferred_media     = VALUES(preferred_media),
            preferred_year_from = VALUES(preferred_year_from),
            preferred_year_to   = VALUES(preferred_year_to),
            avg_rating_pref     = VALUES(avg_rating_pref),
            taste_summary       = VALUES(taste_summary),
            total_liked         = VALUES(total_liked),
            total_disliked      = VALUES(total_disliked),
            total_watched       = VALUES(total_watched),
            last_updated        = NOW()
    """

    def to_json(val):
        if val is None: return None
        if isinstance(val, str): return val
        return json.dumps(val, ensure_ascii=False)

    execute_query(sql, (
        user_id,
        to_json(profile.get('liked_genres')),
        to_json(profile.get('disliked_genres')),
        to_json(profile.get('top_liked_genres')),
        to_json(profile.get('top_disliked_genres')),
        profile.get('preferred_media', 'both'),
        profile.get('preferred_year_from', 1990),
        profile.get('preferred_year_to', 2026),
        float(profile.get('avg_rating_pref', 6.0)),
        profile.get('taste_summary'),
        int(profile.get('total_liked', 0)),
        int(profile.get('total_disliked', 0)),
        int(profile.get('total_watched', 0)),
    ))


def update_taste_summary(user_id: int, summary: str) -> None:
    """Updates just the AI taste summary string."""
    sql = """
        UPDATE user_profile
        SET taste_summary = %s, last_updated = NOW()
        WHERE user_id = %s
    """
    execute_query(sql, (summary, user_id))


def _default_profile(user_id: int) -> dict:
    """Returns a blank profile for a new user."""
    return {
        'user_id':             user_id,
        'liked_genres':        {},
        'disliked_genres':     {},
        'top_liked_genres':    [],
        'top_disliked_genres': [],
        'preferred_media':     'both',
        'preferred_year_from': 1990,
        'preferred_year_to':   2026,
        'avg_rating_pref':     6.0,
        'taste_summary':       None,
        'total_liked':         0,
        'total_disliked':      0,
        'total_watched':       0,
        'last_updated':        None,
    }


def _update_profile_counts(user_id: int) -> None:
    """Recomputes and saves the count fields in user_profile after a stat change."""
    sql = """
        SELECT action, COUNT(*) as cnt
        FROM user_stats
        WHERE user_id = %s
        GROUP BY action
    """
    rows = execute_query(sql, (user_id,), fetch='all') or []
    counts = {'liked': 0, 'disliked': 0, 'watched': 0}
    for row in rows:
        counts[row['action']] = row['cnt']

    update_sql = """
        INSERT INTO user_profile (user_id, total_liked, total_disliked, total_watched)
        VALUES (%s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            total_liked    = VALUES(total_liked),
            total_disliked = VALUES(total_disliked),
            total_watched  = VALUES(total_watched),
            last_updated   = NOW()
    """
    execute_query(update_sql, (user_id, counts['liked'], counts['disliked'], counts['watched']))


# ─────────────────────────────────────────────────────────────
# SECTION 5 — TMDB CACHE QUERIES
# ─────────────────────────────────────────────────────────────

def get_cached_response(cache_key: str) -> dict:
    """
    Returns a cached TMDB response if it exists and hasn't expired.
    Returns: parsed dict, or None if cache miss/expired.
    """
    sql = """
        SELECT response FROM tmdb_cache
        WHERE cache_key = %s AND expires_at > NOW()
        LIMIT 1
    """
    row = execute_query(sql, (cache_key,), fetch='one')
    if not row:
        return None
    try:
        return json.loads(row['response'])
    except (json.JSONDecodeError, TypeError):
        return None


def set_cached_response(cache_key: str, response_data: dict, ttl_seconds: int = None) -> None:
    """
    Stores a TMDB API response in cache.
    Uses INSERT ... ON DUPLICATE KEY UPDATE for upsert.
    """
    if ttl_seconds is None:
        ttl_seconds = CACHE_TTL_POPULAR

    expires_at = datetime.now() + timedelta(seconds=ttl_seconds)
    response_json = json.dumps(response_data, ensure_ascii=False)

    sql = """
        INSERT INTO tmdb_cache (cache_key, response, expires_at)
        VALUES (%s, %s, %s)
        ON DUPLICATE KEY UPDATE
            response   = VALUES(response),
            expires_at = VALUES(expires_at),
            created_at = NOW()
    """
    try:
        execute_query(sql, (cache_key, response_json, expires_at))
    except Exception as e:
        # Cache failures are non-fatal — just log and continue
        logger.warning('Cache write failed for key %s: %s', cache_key[:80], str(e))


def purge_expired_cache() -> int:
    """
    Deletes all expired cache entries.
    Call this periodically (e.g. on app startup).
    Returns: number of rows deleted.
    """
    sql = "DELETE FROM tmdb_cache WHERE expires_at < NOW()"
    execute_query(sql)

    count_sql = "SELECT ROW_COUNT() as cnt"
    result = execute_query(count_sql, fetch='one')
    deleted = result['cnt'] if result else 0
    logger.info('Purged %d expired cache entries', deleted)
    return deleted


def get_cache_stats() -> dict:
    """Returns cache usage stats for monitoring."""
    sql = """
        SELECT
            COUNT(*) as total_entries,
            SUM(CASE WHEN expires_at > NOW() THEN 1 ELSE 0 END) as valid_entries,
            SUM(CASE WHEN expires_at <= NOW() THEN 1 ELSE 0 END) as expired_entries,
            SUM(LENGTH(response)) / 1024 / 1024 as total_size_mb
        FROM tmdb_cache
    """
    return execute_query(sql, fetch='one') or {}


# ─────────────────────────────────────────────────────────────
# SECTION 6 — ADMIN / STATS QUERIES
# Useful for monitoring and dashboard
# ─────────────────────────────────────────────────────────────

def get_app_stats() -> dict:
    """Returns high-level app usage stats."""
    stats = {}

    stats['total_users'] = (execute_query(
        "SELECT COUNT(*) as cnt FROM users WHERE is_active=1", fetch='one'
    ) or {}).get('cnt', 0)

    stats['total_watchlist_entries'] = (execute_query(
        "SELECT COUNT(*) as cnt FROM user_watchlist", fetch='one'
    ) or {}).get('cnt', 0)

    stats['total_liked'] = (execute_query(
        "SELECT COUNT(*) as cnt FROM user_stats WHERE action='liked'", fetch='one'
    ) or {}).get('cnt', 0)

    stats['total_watched'] = (execute_query(
        "SELECT COUNT(*) as cnt FROM user_stats WHERE action='watched'", fetch='one'
    ) or {}).get('cnt', 0)

    cache = get_cache_stats()
    stats['cache_entries'] = cache.get('valid_entries', 0)
    stats['cache_size_mb'] = round(float(cache.get('total_size_mb') or 0), 2)

    return stats

