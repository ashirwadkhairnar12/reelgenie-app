# ══════════════════════════════════════════════════════════════
# app.py — FINAL FIXED
# ✅ Mobile nav uses st.button — no page reload, no re-login
# ✅ Desktop nav unchanged — sidebar only
# ✅ _action_buttons fix in for_you handled via cards.py
# ══════════════════════════════════════════════════════════════

import streamlit as st
import logging
import hashlib
import time

# ─────────────────────────────────────────────────────────────
# SECTION 1 — PAGE CONFIG
# ─────────────────────────────────────────────────────────────
st.set_page_config(
    page_title            = 'ReelGenie',
    page_icon             = '🎬',
    layout                = 'wide',
    initial_sidebar_state = 'auto',
)

# ─────────────────────────────────────────────────────────────
# SECTION 2 — STYLES
# ─────────────────────────────────────────────────────────────
st.markdown("""
<style>
    [data-testid="stSidebarNav"]    { display: none !important; }
    #MainMenu                       { display: none !important; }
    header[data-testid="stHeader"]  { display: none !important; }
    footer                          { display: none !important; }

    @media (min-width: 769px) {
        [data-testid="collapsedControl"]        { display: none !important; }
        [data-testid="stSidebarCollapseButton"] { display: none !important; }
        button[kind="header"]                   { display: none !important; }
    }

    .main .block-container {
        padding-top: 1.2rem;
        padding-bottom: 2rem;
        max-width: 1200px;
    }
    [data-testid="stSidebar"] {
        background: #0E0E1A;
        border-right: 1px solid #2D2B55;
        min-width: 220px !important;
    }
    .stButton > button {
        border-radius: 8px;
        font-size: 13px;
        transition: all 0.15s ease;
    }
    [data-testid="stMetricValue"] { font-size: 24px; color: #A89EFF; }
    .stTabs [data-baseweb="tab"]  { font-size: 13px; }
    .stTextInput > div > div > input {
        border-radius: 8px;
        border: 1px solid #2D2B55;
    }
    hr { border-color: #2D2B55 !important; }
    [data-testid="stToast"] { bottom: 20px; right: 20px; }

    @media (max-width: 768px) {
        [data-testid="stSidebar"]               { display: none !important; }
        [data-testid="collapsedControl"]        { display: none !important; }
        [data-testid="stSidebarCollapseButton"] { display: none !important; }
        .main .block-container {
            padding: 0.8rem 0.5rem 75px 0.5rem !important;
            max-width: 100% !important;
        }
        .stButton > button      { font-size: 14px !important; min-height: 44px !important; }
        [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; }
        [data-testid="stHorizontalBlock"] > div {
            min-width: 100% !important; flex: 1 1 100% !important;
        }
        .stTabs [data-baseweb="tab-list"] {
            overflow-x: auto !important; flex-wrap: nowrap !important;
            scrollbar-width: none !important;
        }
        .stTabs [data-baseweb="tab-list"]::-webkit-scrollbar { display: none; }
        .stTabs [data-baseweb="tab"] { font-size: 11px !important; white-space: nowrap !important; }
        [data-testid="stMetricValue"] { font-size: 20px !important; }
        [data-testid="stToast"]       { bottom: 80px !important; right: 12px !important; }

        /* Mobile nav bar — fixed bottom */
        section.main > div.block-container + div { padding-bottom: 0 !important; }
    }
</style>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────
# SECTION 3 — LOGGING
# ─────────────────────────────────────────────────────────────
logging.basicConfig(
    level   = logging.INFO,
    format  = '%(asctime)s [%(levelname)s] %(name)s — %(message)s',
    datefmt = '%Y-%m-%d %H:%M:%S',
)
logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# SECTION 4 — SCREEN WIDTH DETECTION
# ─────────────────────────────────────────────────────────────
def get_screen_width() -> int:
    try:
        from streamlit_js_eval import streamlit_js_eval
        w = streamlit_js_eval(js_expressions='window.innerWidth', key='_sw')
        return int(w) if w else 1200
    except Exception:
        return 1200

def is_mobile() -> bool:
    return get_screen_width() <= 768


# ─────────────────────────────────────────────────────────────
# SECTION 5 — SESSION
# ─────────────────────────────────────────────────────────────
SESSION_TTL = 600

def _make_token(user: dict) -> str:
    return hashlib.sha256(
        (str(user['id']) + str(user.get('email', ''))).encode()
    ).hexdigest()[:32]

def save_session(user: dict) -> None:
    st.session_state['user']          = user
    st.session_state['session_token'] = _make_token(user)
    st.session_state['session_time']  = time.time()
    st.session_state['user_id_cache'] = user['id']

def restore_session() -> bool:
    if st.session_state.get('user'):
        st.session_state['session_time'] = time.time()
        return True
    token = st.session_state.get('session_token')
    ts    = st.session_state.get('session_time', 0)
    uid   = st.session_state.get('user_id_cache')
    if not token or not uid: return False
    if time.time() - ts > SESSION_TTL:
        _clear_session(); return False
    try:
        from database import queries
        user = queries.get_user_by_id(uid)
        if user and _make_token(user) == token:
            st.session_state['user']         = user
            st.session_state['session_time'] = time.time()
            return True
    except Exception as e:
        logger.warning('Session restore failed: %s', str(e))
    _clear_session()
    return False

def _clear_session() -> None:
    for key in list(st.session_state.keys()):
        del st.session_state[key]


# ─────────────────────────────────────────────────────────────
# SECTION 6 — STARTUP
# ─────────────────────────────────────────────────────────────
@st.cache_resource(show_spinner='🎬 Starting ReelGenie...')
def startup():
    from database.connection import check_connection
    from database.models import run_migrations
    from services.tmdb_service import build_dataset
    from services.recommender import init_engine
    from database.queries import purge_expired_cache

    results = {'db': False, 'engine': False, 'errors': []}
    health  = check_connection()
    if not health['ok']:
        results['errors'].append('DB: ' + health['message']); return results
    logger.info('DB connected @ %s', health.get('host'))
    migration = run_migrations()
    if not migration['ok']:
        results['errors'].extend(migration['errors']); return results
    results['db'] = True
    try: purge_expired_cache()
    except Exception: pass
    rows = build_dataset(pages=8)
    logger.info('Dataset: %d titles', len(rows))
    if not init_engine(rows):
        results['errors'].append('Engine: TF-IDF build failed'); return results
    results['engine'] = True
    logger.info('Startup complete')
    return results


# ─────────────────────────────────────────────────────────────
# SECTION 7 — MOBILE NAV
# Real st.button elements — no href, no reload, no re-login
# Styled via CSS to look like a fixed bottom nav bar
# ─────────────────────────────────────────────────────────────

NAV_ITEMS = [
    ('foryou',   '🎯', 'For You'),
    ('chat',     '💬', 'Chat'),
    ('discover', '🔍', 'Discover'),
    ('browse',   '📺', 'Browse'),
    ('gems',     '💎', 'Gems'),
    ('profile',  '📊', 'Profile'),
    ('plan',     '📅', 'Plan'),
]

def show_mobile_nav(current_page: str) -> str:
    """
    Renders mobile bottom nav using real Streamlit buttons.
    No href links — no page reload — session stays intact.
    CSS fixes the container to the bottom of the screen.
    Returns new page if tapped, else current_page.
    """
    # Style the nav container
    st.markdown("""
    <style>
    /* Target the last element in main — our nav container */
    section.main div[data-testid="stVerticalBlock"] > div:last-child
        div[data-testid="stHorizontalBlock"] {
        position: fixed !important;
        bottom: 0 !important;
        left: 0 !important;
        right: 0 !important;
        z-index: 99999 !important;
        background: #0E0E1A !important;
        border-top: 1px solid #2D2B55 !important;
        padding: 4px 6px !important;
        padding-bottom: calc(4px + env(safe-area-inset-bottom, 0px)) !important;
        margin: 0 !important;
        gap: 2px !important;
    }
    /* Style each nav button */
    section.main div[data-testid="stVerticalBlock"] > div:last-child
        div[data-testid="stHorizontalBlock"] .stButton > button {
        background: transparent !important;
        border: none !important;
        border-radius: 10px !important;
        padding: 4px 1px !important;
        min-height: 54px !important;
        font-size: 9.5px !important;
        color: #4a4a6a !important;
        display: flex !important;
        flex-direction: column !important;
        align-items: center !important;
        justify-content: center !important;
        line-height: 1.4 !important;
        white-space: pre-wrap !important;
        word-break: break-word !important;
        text-align: center !important;
    }
    section.main div[data-testid="stVerticalBlock"] > div:last-child
        div[data-testid="stHorizontalBlock"] .stButton > button[kind="primary"] {
        color: #A89EFF !important;
        background: rgba(168,158,255,0.12) !important;
    }
    section.main div[data-testid="stVerticalBlock"] > div:last-child
        div[data-testid="stHorizontalBlock"] .stButton > button:active {
        background: rgba(168,158,255,0.2) !important;
    }
    </style>
    """, unsafe_allow_html=True)

    cols    = st.columns(len(NAV_ITEMS))
    clicked = None

    for i, (key, icon, label) in enumerate(NAV_ITEMS):
        with cols[i]:
            if st.button(
                icon + '\n' + label,
                key              = 'mnav_' + key,
                type             = 'primary' if current_page == key else 'secondary',
                use_container_width = True,
            ):
                clicked = key

    return clicked if clicked else current_page


# ─────────────────────────────────────────────────────────────
# SECTION 8 — MAIN
# ─────────────────────────────────────────────────────────────
def main():
    status = startup()

    if status['errors']:
        st.error('⚠️ Startup issues:\n\n' + '\n'.join('- ' + e for e in status['errors']))
        if not status['db']:
            st.markdown(
                '**Database connection failed.** Check:\n'
                '1. MySQL running: `sudo systemctl status mysql`\n'
                '2. `.env` credentials correct'
            )
            st.stop()

    if not restore_session():
        from components.auth import show_auth_page
        show_auth_page()
        st.stop()

    import pages.for_you     as for_you
    import pages.chat        as chat
    import pages.discover    as discover
    import pages.browse      as browse
    import pages.hidden_gems as hidden_gems
    import pages.profile     as profile
    import pages.watch_plan  as watch_plan

    PAGE_MAP = {
        'foryou':   for_you.show,
        'chat':     chat.show,
        'discover': discover.show,
        'browse':   browse.show,
        'gems':     hidden_gems.show,
        'profile':  profile.show,
        'plan':     watch_plan.show,
    }

    # Detect device
    mobile = is_mobile()

    # Get current page
    current_page = st.session_state.get('current_page', 'foryou')

    if mobile:
        # Mobile: no sidebar
        pass
    else:
        # Desktop: sidebar navigation
        from components.sidebar import show_sidebar
        sidebar_page = show_sidebar()
        if sidebar_page != st.session_state.get('last_sidebar_page'):
            st.session_state['current_page']      = sidebar_page
            st.session_state['last_sidebar_page'] = sidebar_page
            current_page = sidebar_page

    current_page = st.session_state.get('current_page', 'foryou')

    # Render page
    PAGE_MAP.get(current_page, for_you.show)()

    # Mobile nav — only rendered on mobile
    # st.button triggers st.rerun() internally — no page reload
    if mobile:
        new_page = show_mobile_nav(current_page)
        if new_page != current_page:
            st.session_state['current_page'] = new_page
            st.rerun()


if __name__ == '__main__':
    main()
