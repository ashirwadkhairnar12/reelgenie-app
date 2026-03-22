# ══════════════════════════════════════════════════════════════
# services/user_service.py — FIXED login_user
# Accepts email OR username as identifier
# All other functions unchanged
# ══════════════════════════════════════════════════════════════

import logging
import bcrypt
from database import queries
from services.recommender import engine
from config.settings import REGIONS

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# SECTION 1 — AUTHENTICATION
# ─────────────────────────────────────────────────────────────

def register_user(username: str, email: str,
                  password: str, region: str = 'IN') -> dict:
    if len(username) < 3:
        return {'ok': False, 'error': 'Username must be at least 3 characters.'}
    if len(password) < 8:
        return {'ok': False, 'error': 'Password must be at least 8 characters.'}
    if '@' not in email:
        return {'ok': False, 'error': 'Invalid email address.'}
    if queries.email_exists(email):
        return {'ok': False, 'error': 'This email is already registered.'}
    if queries.username_exists(username):
        return {'ok': False, 'error': 'This username is already taken.'}

    password_hash = bcrypt.hashpw(
        password.encode('utf-8'), bcrypt.gensalt()
    ).decode('utf-8')

    try:
        user_id = queries.create_user(username, email, password_hash, region)
        queries.save_user_profile(user_id, _default_profile())
        logger.info('New user registered: %s (id=%d)', username, user_id)
        return {'ok': True, 'user_id': user_id}
    except Exception as e:
        logger.error('Registration failed: %s', str(e))
        return {'ok': False, 'error': 'Registration failed. Please try again.'}


def login_user(identifier: str, password: str) -> dict:
    """
    Logs in a user by email OR username.

    identifier: can be 'user@email.com' or 'username'
    Returns: {'ok': True, 'user': {...}} or {'ok': False, 'error': str}
    """
    # Detect if identifier is email or username
    if '@' in identifier:
        user = queries.get_user_by_email(identifier.lower())
        not_found_msg = 'No account found with this email.'
    else:
        user = queries.get_user_by_username(identifier)
        not_found_msg = 'No account found with this username.'

    if not user:
        return {'ok': False, 'error': not_found_msg}

    # Verify password
    try:
        password_match = bcrypt.checkpw(
            password.encode('utf-8'),
            user['password_hash'].encode('utf-8')
        )
    except Exception:
        return {'ok': False, 'error': 'Password verification failed. Please try again.'}

    if not password_match:
        return {'ok': False, 'error': 'Incorrect password.'}

    queries.update_last_login(user['id'])
    user.pop('password_hash', None)
    logger.info('User logged in: %s (id=%d)', user['username'], user['id'])
    return {'ok': True, 'user': user}


# ─────────────────────────────────────────────────────────────
# SECTION 2 — STATS ACTIONS
# ─────────────────────────────────────────────────────────────

def toggle_liked(user_id: int, title: str,
                 tmdb_id: int = None, media_type: str = 'movie') -> dict:
    already = queries.title_in_stats(user_id, 'liked', title)
    if already:
        queries.remove_user_stat(user_id, 'liked', title)
        _rebuild_profile(user_id)
        return {'action': 'removed', 'liked': False}
    else:
        if queries.title_in_stats(user_id, 'disliked', title):
            queries.remove_user_stat(user_id, 'disliked', title)
        queries.add_user_stat(user_id, 'liked', title, tmdb_id, media_type)
        _rebuild_profile(user_id)
        return {'action': 'added', 'liked': True}


def toggle_disliked(user_id: int, title: str,
                    tmdb_id: int = None, media_type: str = 'movie') -> dict:
    already = queries.title_in_stats(user_id, 'disliked', title)
    if already:
        queries.remove_user_stat(user_id, 'disliked', title)
        _rebuild_profile(user_id)
        return {'action': 'removed', 'disliked': False}
    else:
        if queries.title_in_stats(user_id, 'liked', title):
            queries.remove_user_stat(user_id, 'liked', title)
        queries.add_user_stat(user_id, 'disliked', title, tmdb_id, media_type)
        _rebuild_profile(user_id)
        return {'action': 'added', 'disliked': True}


def toggle_watched(user_id: int, title: str,
                   tmdb_id: int = None, media_type: str = 'movie') -> dict:
    already = queries.title_in_stats(user_id, 'watched', title)
    if already:
        queries.remove_user_stat(user_id, 'watched', title)
        return {'action': 'removed', 'watched': False}
    else:
        queries.add_user_stat(user_id, 'watched', title, tmdb_id, media_type)
        return {'action': 'added', 'watched': True}


def toggle_watchlist(user_id: int, title: str,
                     tmdb_id: int = None, media_type: str = 'movie') -> dict:
    in_list = queries.title_in_watchlist(user_id, title)
    if in_list:
        queries.remove_from_watchlist(user_id, title)
        return {'action': 'removed', 'in_watchlist': False}
    else:
        queries.add_to_watchlist(user_id, title, tmdb_id, media_type)
        return {'action': 'added', 'in_watchlist': True}


def get_title_states(user_id: int, title: str) -> dict:
    return {
        'liked':        queries.title_in_stats(user_id, 'liked', title),
        'disliked':     queries.title_in_stats(user_id, 'disliked', title),
        'watched':      queries.title_in_stats(user_id, 'watched', title),
        'in_watchlist': queries.title_in_watchlist(user_id, title),
    }


# ─────────────────────────────────────────────────────────────
# SECTION 3 — PROFILE BUILDER
# ─────────────────────────────────────────────────────────────

def get_full_profile(user_id: int) -> dict:
    return queries.get_user_profile(user_id)


def _rebuild_profile(user_id: int) -> None:
    try:
        stats   = queries.get_user_stats(user_id)
        profile = _compute_profile(user_id, stats)
        queries.save_user_profile(user_id, profile)
    except Exception as e:
        logger.error('Profile rebuild failed for user %d: %s', user_id, str(e))


def _compute_profile(user_id: int, stats: dict) -> dict:
    liked_genres    = {}
    disliked_genres = {}
    liked_years     = []
    liked_ratings   = []
    media_counts    = {'movie': 0, 'tv': 0}

    for title in stats.get('liked', []):
        row = _find_in_dataset(title)
        if row is None: continue
        for genre in (row.get('genres_list') or []):
            liked_genres[genre] = liked_genres.get(genre, 0) + 1
        try: liked_years.append(int(row.get('year', 0)))
        except (ValueError, TypeError): pass
        liked_ratings.append(float(row.get('rating', 0)))
        m = row.get('media', 'movie')
        media_counts[m] = media_counts.get(m, 0) + 1

    watchlist = queries.get_watchlist_titles(user_id)
    for title in watchlist:
        row = _find_in_dataset(title)
        if row is None: continue
        for genre in (row.get('genres_list') or []):
            liked_genres[genre] = liked_genres.get(genre, 0) + 0.5

    for title in stats.get('disliked', []):
        row = _find_in_dataset(title)
        if row is None: continue
        for genre in (row.get('genres_list') or []):
            disliked_genres[genre] = disliked_genres.get(genre, 0) + 1

    avg_rating  = round(sum(liked_ratings) / len(liked_ratings), 1) if liked_ratings else 6.0
    year_from   = min(liked_years) if liked_years else 1990
    year_to     = max(liked_years) if liked_years else 2026
    pref_media  = max(media_counts, key=media_counts.get) if any(media_counts.values()) else 'both'
    top_liked   = sorted(liked_genres.items(),    key=lambda x: x[1], reverse=True)
    top_disliked= sorted(disliked_genres.items(), key=lambda x: x[1], reverse=True)

    return {
        'liked_genres':        liked_genres,
        'disliked_genres':     disliked_genres,
        'top_liked_genres':    [g for g, _ in top_liked[:5]],
        'top_disliked_genres': [g for g, _ in top_disliked[:3]],
        'preferred_media':     pref_media,
        'preferred_year_from': year_from,
        'preferred_year_to':   year_to,
        'avg_rating_pref':     avg_rating,
        'total_liked':         len(stats.get('liked', [])),
        'total_disliked':      len(stats.get('disliked', [])),
        'total_watched':       len(stats.get('watched', [])),
    }


def _find_in_dataset(title: str):
    if not engine.is_ready or engine.df is None:
        return None
    matches = engine.df[engine.df['title'].str.lower() == title.lower()]
    if matches.empty:
        matches = engine.df[engine.df['title'].str.lower().str.contains(
            title.lower(), na=False)]
    return matches.iloc[0].to_dict() if not matches.empty else None


def _default_profile() -> dict:
    return {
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
    }


# ─────────────────────────────────────────────────────────────
# SECTION 4 — AI CONTEXT
# ─────────────────────────────────────────────────────────────

def get_profile_context(user_id: int) -> str:
    profile   = get_full_profile(user_id)
    stats     = queries.get_user_stats(user_id)
    watchlist = queries.get_watchlist_titles(user_id)

    top_liked    = profile.get('top_liked_genres', [])
    top_disliked = profile.get('top_disliked_genres', [])
    liked_titles = stats.get('liked', [])
    disliked_titles = stats.get('disliked', [])

    if not top_liked and not liked_titles:
        return ''

    lines = []
    if top_liked:       lines.append('Favourite genres: ' + ', '.join(top_liked))
    if top_disliked:    lines.append('Dislikes: ' + ', '.join(top_disliked))
    if liked_titles:    lines.append('Loved: ' + ', '.join(liked_titles[-5:]))
    if disliked_titles: lines.append('Did not enjoy: ' + ', '.join(disliked_titles[-3:]))
    if watchlist:       lines.append('On watchlist: ' + ', '.join(watchlist[-5:]))
    lines.append('Min rating preference: ' + str(profile.get('avg_rating_pref', 6.0)) + '+')
    lines.append('Preferred era: ' + str(profile.get('preferred_year_from', 1990))
                 + '-' + str(profile.get('preferred_year_to', 2026)))
    return '\n'.join(lines)


# ─────────────────────────────────────────────────────────────
# SECTION 5 — ACCOUNT UTILITIES
# ─────────────────────────────────────────────────────────────

def get_user_display(user_id: int) -> dict:
    user = queries.get_user_by_id(user_id)
    if not user: return {}
    stats     = queries.get_user_stats(user_id)
    watchlist = queries.get_watchlist_titles(user_id)
    profile   = get_full_profile(user_id)
    region_info = REGIONS.get(user.get('region', 'IN'), {'label': 'India', 'flag': '🇮🇳'})
    return {
        'id':              user['id'],
        'username':        user['username'],
        'email':           user['email'],
        'region':          user.get('region', 'IN'),
        'region_label':    region_info['label'],
        'region_flag':     region_info['flag'],
        'created_at':      user.get('created_at'),
        'last_login':      user.get('last_login'),
        'liked_count':     len(stats.get('liked', [])),
        'disliked_count':  len(stats.get('disliked', [])),
        'watched_count':   len(stats.get('watched', [])),
        'watchlist_count': len(watchlist),
        'top_genres':      profile.get('top_liked_genres', []),
        'taste_summary':   profile.get('taste_summary'),
    }
