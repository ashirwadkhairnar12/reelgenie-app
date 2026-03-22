# ══════════════════════════════════════════════════════════════
# utils/helpers.py — FIXED
# Safe OTT provider access — handles missing 'name' key
# ══════════════════════════════════════════════════════════════

import streamlit as st
from config.settings import OTT_COLORS, REGIONS


# ─────────────────────────────────────────────────────────────
# SECTION 1 — OTT BADGE BUILDER
# ─────────────────────────────────────────────────────────────

def ott_badge_html(provider_name: str) -> str:
    color = OTT_COLORS.get(provider_name, OTT_COLORS['default'])
    return (
        '<span style="background:' + color + ';color:white;'
        'padding:2px 8px;border-radius:8px;font-size:11px;'
        'font-weight:600;margin-right:4px;display:inline-block">'
        + provider_name + '</span>'
    )


def build_ott_section(providers: dict) -> str:
    """
    Builds OTT availability HTML block.
    FIXED: safely gets provider name — handles both dict and string providers.
    """
    if not providers:
        return '<span style="font-size:11px;color:#666">📍 OTT data unavailable</span>'

    html = ''

    def get_name(p) -> str:
        """Safely extract provider name from dict or string."""
        if isinstance(p, dict):
            return p.get('provider_name') or p.get('name') or str(p)
        return str(p)

    flatrate = providers.get('flatrate', [])
    rent     = providers.get('rent',     [])
    buy      = providers.get('buy',      [])

    if flatrate:
        badges = ''.join(ott_badge_html(get_name(p)) for p in flatrate)
        html  += '<div style="margin-top:4px"><span style="font-size:11px;color:#aaa;font-weight:600">▶ Stream:</span> ' + badges + '</div>'

    if rent:
        badges = ''.join(ott_badge_html(get_name(p)) for p in rent[:3])
        html  += '<div style="margin-top:3px"><span style="font-size:11px;color:#aaa;font-weight:600">🔖 Rent:</span> ' + badges + '</div>'

    if buy:
        badges = ''.join(ott_badge_html(get_name(p)) for p in buy[:3])
        html  += '<div style="margin-top:3px"><span style="font-size:11px;color:#aaa;font-weight:600">🛒 Buy:</span> ' + badges + '</div>'

    if not html:
        flag  = REGIONS.get(providers.get('region', 'IN'), {}).get('flag', '🌍')
        label = REGIONS.get(providers.get('region', 'IN'), {}).get('label', 'your region')
        html  = '<span style="font-size:11px;color:#666">📍 Not available on streaming in ' + flag + ' ' + label + '</span>'

    if providers.get('link'):
        html += '<div style="margin-top:3px"><a href="' + providers['link'] + '" target="_blank" style="font-size:11px;color:#A89EFF">🔗 All options on TMDB →</a></div>'

    return html


# ─────────────────────────────────────────────────────────────
# SECTION 2 — RATING & TEXT FORMATTERS
# ─────────────────────────────────────────────────────────────

def rating_color(rating: float) -> str:
    if rating >= 8.0: return '#FFD700'
    if rating >= 7.0: return '#5ECC8A'
    if rating >= 6.0: return '#A89EFF'
    return '#888888'


def media_icon(media: str) -> str:
    return '🎬' if media == 'movie' else '📺'


def media_label(media: str) -> str:
    return 'Movie' if media == 'movie' else 'Show'


def truncate(text: str, max_chars: int = 150) -> str:
    if not text: return ''
    return text[:max_chars] + '...' if len(text) > max_chars else text


# ─────────────────────────────────────────────────────────────
# SECTION 3 — SESSION STATE HELPERS
# ─────────────────────────────────────────────────────────────

def get_user() -> dict:
    return st.session_state.get('user')


def get_user_id() -> int:
    user = get_user()
    return user['id'] if user else None


def is_logged_in() -> bool:
    return get_user() is not None


def get_region() -> str:
    user = get_user()
    return user.get('region', 'IN') if user else 'IN'


def get_region_flag() -> str:
    return REGIONS.get(get_region(), {}).get('flag', '🌍')


def get_region_label() -> str:
    return REGIONS.get(get_region(), {}).get('label', 'India')


def init_chat_history(key: str = 'chat_history') -> list:
    if key not in st.session_state:
        st.session_state[key] = []
    return st.session_state[key]


def personalise_is_on(section_key: str) -> bool:
    key = 'personalise_' + section_key
    if key not in st.session_state:
        st.session_state[key] = False
    return st.session_state[key]


def toggle_personalise(section_key: str) -> bool:
    key = 'personalise_' + section_key
    st.session_state[key] = not st.session_state.get(key, False)
    return st.session_state[key]
