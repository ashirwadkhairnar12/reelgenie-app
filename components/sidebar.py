# ══════════════════════════════════════════════════════════════
# components/sidebar.py
# Left navigation sidebar — maps buttons to pages
# To add a new page: add one entry to NAV_ITEMS and one file in pages/
# ══════════════════════════════════════════════════════════════

import streamlit as st
from utils.helpers import get_user, get_region_flag, get_region_label, is_logged_in
from services import user_service


# Navigation items — order here = order in sidebar
NAV_ITEMS = [
    ('foryou',   '🎯', 'For You'),
    ('chat',     '💬', 'AI Chat'),
    ('discover', '🔍', 'Discover'),
    ('browse',   '📺', 'Browse'),
    ('gems',     '💎', 'Hidden Gems'),
    ('profile',  '📊', 'My Profile'),
    ('plan',     '📅', 'Watch Plan'),
]


def show_sidebar() -> str:
    """
    Renders the sidebar navigation.
    Returns the currently selected page key.
    """
    with st.sidebar:
        # ── App header ────────────────────────────────────────
        st.markdown(
            '<div style="padding:4px 0 16px">'
            '<div style="font-size:22px;font-weight:700;color:#A89EFF">🎬 ReelGenie</div>'
            '<div style="font-size:11px;color:#555;margin-top:2px">TMDB · Gemini AI · 2026</div>'
            '</div>',
            unsafe_allow_html=True
        )

        st.divider()

        # ── Nav buttons ───────────────────────────────────────
        if 'current_page' not in st.session_state:
            st.session_state['current_page'] = 'foryou'

        for key, icon, label in NAV_ITEMS:
            is_active = st.session_state['current_page'] == key
            btn_type  = 'primary' if is_active else 'secondary'
            if st.button(
                icon + '  ' + label,
                key        = 'nav_' + key,
                use_container_width = True,
                type       = btn_type,
            ):
                st.session_state['current_page'] = key
                st.rerun()

        st.divider()

        # ── User info footer ──────────────────────────────────
        user = get_user()
        if user:
            display = user_service.get_user_display(user['id'])
            liked   = display.get('liked_count', 0)
            flag    = get_region_flag()
            label   = get_region_label()

            st.markdown(
                '<div style="font-size:11px;color:#555;line-height:1.8">'
                + ('👤 ' + user['username'] + '<br/>') +
                (flag + ' ' + label + '<br/>') +
                ('🧬 ' + str(liked) + ' likes · Profile ' + ('active' if liked > 0 else 'empty') + '<br/>') +
                '💾 MySQL sync ON'
                '</div>',
                unsafe_allow_html=True
            )

            st.markdown('<div style="margin-top:8px"></div>', unsafe_allow_html=True)

            if st.button('🚪 Logout', use_container_width=True):
                for key in list(st.session_state.keys()):
                    del st.session_state[key]
                st.rerun()

    return st.session_state.get('current_page', 'foryou')
