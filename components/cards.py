# ══════════════════════════════════════════════════════════════
# components/cards.py — FIXED
# Unique keys: uses page + section + index + title hash
# No duplicate key errors across tabs or pages
# ══════════════════════════════════════════════════════════════

import streamlit as st
import hashlib
from utils.helpers import (
    build_ott_section, rating_color,
    media_icon, media_label, truncate, get_user_id
)
from services import user_service
from services.tmdb_service import fetch_watch_providers


def _make_key(prefix: str, title: str) -> str:
    """
    Creates a globally unique key for a card.
    Uses a short hash of the full prefix+title to avoid collisions
    when the same title appears in multiple sections/tabs.
    """
    raw  = prefix + '|' + title
    h    = hashlib.md5(raw.encode()).hexdigest()[:8]
    safe = ''.join(c for c in title if c.isalnum())[:12]
    return safe + '_' + h


def movie_card(row: dict, show_ott: bool = False, key_prefix: str = '') -> None:
    user_id  = get_user_id()
    title    = str(row.get('title', ''))
    year     = str(row.get('year', ''))
    rating   = float(row.get('rating', 0))
    media    = str(row.get('media', 'movie'))
    overview = truncate(str(row.get('overview', '')), 160)
    genres   = str(row.get('genres_str', ''))
    poster   = str(row.get('poster_sm', ''))
    tmdb_id  = row.get('tmdb_id')

    base_key = _make_key(key_prefix, title)

    col_poster, col_info = st.columns([1, 5])

    with col_poster:
        if poster:
            st.image(poster, width=70)
        else:
            st.markdown(
                '<div style="width:70px;height:100px;background:#2D2B55;border-radius:6px;'
                'display:flex;align-items:center;justify-content:center;font-size:24px">'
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
            '<span style="background:#2D2B55;color:#A89EFF;padding:1px 6px;border-radius:8px;'
            'font-size:10px;margin-left:8px">' + media_icon(media) + ' ' + media_label(media) + '</span>'
            '</div>',
            unsafe_allow_html=True
        )
        if genres:
            st.markdown('<div style="font-size:11px;color:#666;margin-bottom:4px">' + genres + '</div>',
                        unsafe_allow_html=True)
        if overview:
            st.markdown('<div style="font-size:12px;color:#aaa;line-height:1.5;margin-bottom:6px">'
                        + overview + '</div>', unsafe_allow_html=True)
        if show_ott and tmdb_id:
            try:
                providers = fetch_watch_providers(tmdb_id, media)
                st.markdown(build_ott_section(providers), unsafe_allow_html=True)
            except Exception:
                pass
        if user_id:
            _action_buttons(title, tmdb_id, media, user_id, base_key)

    st.markdown('<hr style="border:none;border-top:1px solid #2D2B55;margin:6px 0"/>',
                unsafe_allow_html=True)


def _action_buttons(title: str, tmdb_id, media: str,
                    user_id: int, base_key: str) -> None:
    k_liked    = 'st_liked_'    + base_key
    k_disliked = 'st_disliked_' + base_key
    k_wl       = 'st_wl_'       + base_key
    k_watched  = 'st_watched_'  + base_key

    if k_liked not in st.session_state:
        try:
            s = user_service.get_title_states(user_id, title)
            st.session_state[k_liked]    = s.get('liked',        False)
            st.session_state[k_disliked] = s.get('disliked',     False)
            st.session_state[k_wl]       = s.get('in_watchlist', False)
            st.session_state[k_watched]  = s.get('watched',      False)
        except Exception:
            st.session_state[k_liked]    = False
            st.session_state[k_disliked] = False
            st.session_state[k_wl]       = False
            st.session_state[k_watched]  = False

    liked    = st.session_state[k_liked]
    disliked = st.session_state[k_disliked]
    in_wl    = st.session_state[k_wl]
    watched  = st.session_state[k_watched]

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        if st.button('👍 Liked' if liked else '👍 Like',
                     key='b_like_'    + base_key,
                     type='primary' if liked else 'secondary',
                     use_container_width=True):
            try:
                r = user_service.toggle_liked(user_id, title, tmdb_id, media)
                st.session_state[k_liked] = r['liked']
                if r['liked']: st.session_state[k_disliked] = False
                st.toast('👍 Liked!' if r['action'] == 'added' else '↩️ Like removed')
            except Exception as e:
                st.toast('Error: ' + str(e)[:60])

    with col2:
        if st.button('👎 Disliked' if disliked else '👎 Dislike',
                     key='b_dis_'     + base_key,
                     type='primary' if disliked else 'secondary',
                     use_container_width=True):
            try:
                r = user_service.toggle_disliked(user_id, title, tmdb_id, media)
                st.session_state[k_disliked] = r['disliked']
                if r['disliked']: st.session_state[k_liked] = False
                st.toast('👎 Disliked' if r['action'] == 'added' else '↩️ Dislike removed')
            except Exception as e:
                st.toast('Error: ' + str(e)[:60])

    with col3:
        if st.button('✅ Watchlist' if in_wl else '＋ Watchlist',
                     key='b_wl_'      + base_key,
                     type='primary' if in_wl else 'secondary',
                     use_container_width=True):
            try:
                r = user_service.toggle_watchlist(user_id, title, tmdb_id, media)
                st.session_state[k_wl] = r['in_watchlist']
                st.toast('📝 Added!' if r['action'] == 'added' else '🗑️ Removed from watchlist')
            except Exception as e:
                st.toast('Error: ' + str(e)[:60])

    with col4:
        if st.button('✅ Watched' if watched else '👁️ Watched',
                     key='b_wtch_'    + base_key,
                     type='primary' if watched else 'secondary',
                     use_container_width=True):
            try:
                r = user_service.toggle_watched(user_id, title, tmdb_id, media)
                st.session_state[k_watched] = r['watched']
                st.toast('✅ Watched!' if r['action'] == 'added' else '↩️ Removed from watched')
            except Exception as e:
                st.toast('Error: ' + str(e)[:60])


def render_cards(results, heading: str = '', show_ott: bool = False,
                 max_cards: int = 10, page: int = 1, key_context: str = '') -> None:
    """
    Renders movie cards with pagination built in.
    max_cards per page, shows prev/next if more results exist.
    key_context: pass a unique string per section to avoid key collisions.
    """
    if results is None:
        st.info('No results found.')
        return

    rows = (results.head(100).to_dict('records')
            if hasattr(results, 'to_dict')
            else list(results)[:100])

    if not rows:
        st.info('No results found.')
        return

    # Pagination
    per_page  = max_cards
    total     = len(rows)
    max_pages = max(1, (total + per_page - 1) // per_page)

    # Page state key — unique per section
    page_key = 'card_page_' + (key_context or heading[:20].replace(' ', '_'))
    if page_key not in st.session_state:
        st.session_state[page_key] = 1

    current_page = st.session_state[page_key]
    start        = (current_page - 1) * per_page
    page_rows    = rows[start:start + per_page]

    # Header with pagination info
    if heading:
        st.markdown(
            '<div style="font-size:15px;font-weight:600;color:#A89EFF;margin:12px 0 4px">'
            + heading + ' (' + str(total) + ' titles)</div>',
            unsafe_allow_html=True
        )

    if max_pages > 1:
        st.caption('Page ' + str(current_page) + ' of ' + str(max_pages))

    # Render cards
    for i, row in enumerate(page_rows):
        movie_card(row, show_ott=show_ott,
                   key_prefix=key_context + '_p' + str(current_page) + '_' + str(i))

    # Prev / Next buttons
    if max_pages > 1:
        col_prev, col_info, col_next = st.columns([1, 2, 1])
        with col_prev:
            if st.button('← Prev', key='prev_' + page_key,
                         disabled=current_page <= 1, use_container_width=True):
                st.session_state[page_key] = current_page - 1
                st.rerun()
        with col_info:
            st.markdown(
                '<div style="text-align:center;font-size:12px;color:#666;padding-top:6px">'
                + str(current_page) + ' / ' + str(max_pages) + '</div>',
                unsafe_allow_html=True
            )
        with col_next:
            if st.button('Next →', key='next_' + page_key,
                         disabled=current_page >= max_pages, use_container_width=True):
                st.session_state[page_key] = current_page + 1
                st.rerun()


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
            st.markdown('<span style="font-size:12px;color:#A89EFF">🎯 Filtered to: '
                        + ', '.join(profile.get('top_liked_genres', [])[:3]) + '</span>',
                        unsafe_allow_html=True)
        elif not has_profile:
            st.markdown('<span style="font-size:12px;color:#666">Like movies in My Profile to enable personalisation</span>',
                        unsafe_allow_html=True)
        else:
            st.markdown('<span style="font-size:12px;color:#555">Exploring freely — toggle ON to personalise</span>',
                        unsafe_allow_html=True)
    return is_on
