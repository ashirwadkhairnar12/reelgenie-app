# ══════════════════════════════════════════════════════════════
# components/cards.py — SIMPLE AND CORRECT
#
# Approach: DB is always the source of truth.
# On every render, read state from DB for each card.
# On click, write to DB, then st.rerun().
# No session_state for button states at all.
# Widget keys: tmdb_id + page_context (stable, never change)
# ══════════════════════════════════════════════════════════════

import streamlit as st
import hashlib
from utils.helpers import (
    build_ott_section, rating_color,
    media_icon, media_label, truncate, get_user_id
)
from services import user_service
from services.tmdb_service import fetch_watch_providers


def _card_key(tmdb_id, title: str, page_ctx: str, btn: str) -> str:
    """
    Unique widget key per button per card per page context.
    page_ctx differentiates same movie appearing on multiple sections.
    """
    if tmdb_id:
        base = str(tmdb_id)
    else:
        base = hashlib.md5(title.encode()).hexdigest()[:10]
    return page_ctx + '_' + base + '_' + btn


def _make_key(prefix: str, title: str) -> str:
    """Used externally (e.g. for_you.py summary buttons)."""
    raw  = prefix + '||' + title
    h    = hashlib.md5(raw.encode()).hexdigest()[:12]
    safe = ''.join(c for c in title if c.isalnum())[:10]
    return safe + '_' + h


# ─────────────────────────────────────────────────────────────
# SINGLE CARD
# ─────────────────────────────────────────────────────────────
def movie_card(row: dict, show_ott: bool = False,
               page_ctx: str = 'default') -> None:
    user_id  = get_user_id()
    title    = str(row.get('title', ''))
    year     = str(row.get('year', ''))
    rating   = float(row.get('rating', 0))
    media    = str(row.get('media', 'movie'))
    overview = truncate(str(row.get('overview', '')), 160)
    genres   = str(row.get('genres_str', ''))
    poster   = str(row.get('poster_sm', ''))
    tmdb_id  = row.get('tmdb_id')

    col_poster, col_info = st.columns([1, 5])

    with col_poster:
        if poster:
            st.image(poster, width=70)
        else:
            st.markdown(
                '<div style="width:70px;height:100px;background:#2D2B55;'
                'border-radius:6px;display:flex;align-items:center;'
                'justify-content:center;font-size:24px">'
                + media_icon(media) + '</div>',
                unsafe_allow_html=True
            )

    with col_info:
        r_color = rating_color(rating)
        st.markdown(
            '<div style="margin-bottom:2px">'
            '<span style="font-size:15px;font-weight:600;color:#E8E8F0">' + title + '</span>'
            '<span style="color:#888;font-size:12px;margin-left:8px">(' + year + ')</span>'
            '<span style="color:' + r_color + ';font-size:12px;margin-left:8px">⭐ ' + str(rating) + '</span>'
            '<span style="background:#2D2B55;color:#A89EFF;padding:1px 6px;'
            'border-radius:8px;font-size:10px;margin-left:8px">'
            + media_icon(media) + ' ' + media_label(media) + '</span>'
            '</div>',
            unsafe_allow_html=True
        )
        if genres:
            st.markdown(
                '<div style="font-size:11px;color:#666;margin-bottom:4px">'
                + genres + '</div>', unsafe_allow_html=True)
        if overview:
            st.markdown(
                '<div style="font-size:12px;color:#aaa;line-height:1.5;margin-bottom:6px">'
                + overview + '</div>', unsafe_allow_html=True)
        if show_ott and tmdb_id:
            try:
                providers = fetch_watch_providers(tmdb_id, media)
                st.markdown(build_ott_section(providers), unsafe_allow_html=True)
            except Exception:
                pass
        if user_id:
            _action_buttons(title, tmdb_id, media, user_id, page_ctx)

    st.markdown(
        '<hr style="border:none;border-top:1px solid #2D2B55;margin:6px 0"/>',
        unsafe_allow_html=True
    )


# ─────────────────────────────────────────────────────────────
# ACTION BUTTONS
#
# DB is the single source of truth.
# Read state from DB on every render — no caching.
# On click: write to DB → st.rerun() → re-read from DB.
# This is the only pattern that is always correct in Streamlit.
#
# Keys include page_ctx so same movie in two sections
# gets different widget keys — no duplicate key errors.
# ─────────────────────────────────────────────────────────────
def _action_buttons(title: str, tmdb_id, media: str,
                    user_id: int, page_ctx: str = 'default') -> None:

    # Read current state from DB on every render
    try:
        s = user_service.get_title_states(user_id, title)
        liked    = bool(s.get('liked',        False))
        disliked = bool(s.get('disliked',     False))
        in_wl    = bool(s.get('in_watchlist', False))
        watched  = bool(s.get('watched',      False))
    except Exception:
        liked = disliked = in_wl = watched = False

    col1, col2, col3, col4 = st.columns(4)

    # ── LIKE ──────────────────────────────────────────────────
    with col1:
        if st.button(
            '👍 Liked' if liked else '👍 Like',
            key  = _card_key(tmdb_id, title, page_ctx, 'lk'),
            type = 'primary' if liked else 'secondary',
            use_container_width=True
        ):
            try:
                r = user_service.toggle_liked(user_id, title, tmdb_id, media)
                st.toast('👍 Liked!' if r['action'] == 'added' else '↩️ Like removed')
            except Exception as e:
                st.toast('Error: ' + str(e)[:60])
            st.rerun()

    # ── DISLIKE ───────────────────────────────────────────────
    with col2:
        if st.button(
            '👎 Disliked' if disliked else '👎 Dislike',
            key  = _card_key(tmdb_id, title, page_ctx, 'dk'),
            type = 'primary' if disliked else 'secondary',
            use_container_width=True
        ):
            try:
                r = user_service.toggle_disliked(user_id, title, tmdb_id, media)
                st.toast('👎 Disliked' if r['action'] == 'added' else '↩️ Dislike removed')
            except Exception as e:
                st.toast('Error: ' + str(e)[:60])
            st.rerun()

    # ── WATCHLIST ─────────────────────────────────────────────
    with col3:
        if st.button(
            '✅ Watchlist' if in_wl else '＋ Watchlist',
            key  = _card_key(tmdb_id, title, page_ctx, 'wl'),
            type = 'primary' if in_wl else 'secondary',
            use_container_width=True
        ):
            try:
                r = user_service.toggle_watchlist(user_id, title, tmdb_id, media)
                st.toast('📝 Added!' if r['action'] == 'added' else '🗑️ Removed')
            except Exception as e:
                st.toast('Error: ' + str(e)[:60])
            st.rerun()

    # ── WATCHED ───────────────────────────────────────────────
    with col4:
        if st.button(
            '✅ Watched' if watched else '👁️ Watched',
            key  = _card_key(tmdb_id, title, page_ctx, 'wt'),
            type = 'primary' if watched else 'secondary',
            use_container_width=True
        ):
            try:
                r = user_service.toggle_watched(user_id, title, tmdb_id, media)
                st.toast('✅ Watched!' if r['action'] == 'added' else '↩️ Removed')
            except Exception as e:
                st.toast('Error: ' + str(e)[:60])
            st.rerun()


# ─────────────────────────────────────────────────────────────
# CARD LIST RENDERER
# page_ctx passed down to each card for unique widget keys
# ─────────────────────────────────────────────────────────────
def render_cards(results, heading: str = '', show_ott: bool = False,
                 max_cards: int = 10, key_context: str = 'default') -> None:

    if results is None:
        st.info('No results found.')
        return

    rows = (results.head(100).to_dict('records')
            if hasattr(results, 'to_dict')
            else list(results)[:100])

    if not rows:
        st.info('No results found.')
        return

    total     = len(rows)
    per_page  = max_cards
    max_pages = max(1, (total + per_page - 1) // per_page)

    page_key = 'cp_' + key_context[:30]
    if page_key not in st.session_state:
        st.session_state[page_key] = 1

    current_page = max(1, min(st.session_state[page_key], max_pages))
    st.session_state[page_key] = current_page

    start     = (current_page - 1) * per_page
    page_rows = rows[start:start + per_page]

    if heading:
        st.markdown(
            '<div style="font-size:15px;font-weight:600;color:#A89EFF;margin:12px 0 4px">'
            + heading + ' (' + str(total) + ')</div>',
            unsafe_allow_html=True
        )
    if max_pages > 1:
        st.caption('Page ' + str(current_page) + ' of ' + str(max_pages))

    # Pass page_ctx + page number so widget keys include position context
    ctx = key_context + '_pg' + str(current_page)
    for i, row in enumerate(page_rows):
        movie_card(row, show_ott=show_ott, page_ctx=ctx + '_' + str(i))

    if max_pages > 1:
        c1, c2, c3 = st.columns([1, 2, 1])
        with c1:
            if st.button('← Prev', key='prev_' + page_key,
                         disabled=current_page <= 1,
                         use_container_width=True):
                st.session_state[page_key] = current_page - 1
                st.rerun()
        with c2:
            st.markdown(
                '<div style="text-align:center;font-size:12px;color:#666;padding-top:6px">'
                + str(current_page) + ' / ' + str(max_pages) + '</div>',
                unsafe_allow_html=True
            )
        with c3:
            if st.button('Next →', key='next_' + page_key,
                         disabled=current_page >= max_pages,
                         use_container_width=True):
                st.session_state[page_key] = current_page + 1
                st.rerun()


# ─────────────────────────────────────────────────────────────
# PERSONALISE TOGGLE
# ─────────────────────────────────────────────────────────────
def personalise_toggle(section_key: str, profile) -> bool:
    from utils.helpers import personalise_is_on, toggle_personalise
    has_profile = bool(profile and profile.get('top_liked_genres'))
    is_on       = personalise_is_on(section_key)
    col1, col2  = st.columns([2, 5])
    with col1:
        if st.button(
            '🧬 Personalise: ON' if is_on else '🧬 Personalise: OFF',
            key  = 'toggle_' + section_key,
            type = 'primary' if is_on else 'secondary'
        ):
            if not has_profile:
                st.warning('No profile yet — go to My Profile → Stats and like some movies first!')
            else:
                toggle_personalise(section_key)
                st.rerun()
    with col2:
        if is_on and has_profile:
            st.markdown(
                '<span style="font-size:12px;color:#A89EFF">🎯 Filtered to: '
                + ', '.join(profile.get('top_liked_genres', [])[:3]) + '</span>',
                unsafe_allow_html=True)
        elif not has_profile:
            st.markdown(
                '<span style="font-size:12px;color:#666">'
                'Like movies in My Profile to enable personalisation</span>',
                unsafe_allow_html=True)
        else:
            st.markdown(
                '<span style="font-size:12px;color:#555">'
                'Exploring freely — toggle ON to personalise</span>',
                unsafe_allow_html=True)
    return is_on
