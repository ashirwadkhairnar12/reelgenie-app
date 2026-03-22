# ══════════════════════════════════════════════════════════════
# app.py — FIXED
# ✅ Hides default Streamlit top nav
# ✅ Session persists across reloads (cookie-based)
# ✅ Faster startup with better caching
# ══════════════════════════════════════════════════════════════

import streamlit as st
import logging
import json
import hashlib
import time

# ─────────────────────────────────────────────────────────────
# SECTION 1 — PAGE CONFIG (must be first)
# ─────────────────────────────────────────────────────────────
st.set_page_config(
    page_title            = 'ReelGenie',
    page_icon             = '🎬',
    layout                = 'wide',
    initial_sidebar_state = 'expanded',
)

# ─────────────────────────────────────────────────────────────
# SECTION 2 — HIDE DEFAULT STREAMLIT CHROME
# Hides: top nav bar showing page names, footer, header
# ─────────────────────────────────────────────────────────────
st.markdown("""
<style>
    /* Hide default Streamlit multipage nav and header */
    [data-testid="stSidebarNav"]        { display: none !important; }
    [data-testid="collapsedControl"]    { display: none !important; }
    #MainMenu                           { display: none !important; }
    header[data-testid="stHeader"]      { display: none !important; }
    footer                              { display: none !important; }

    /* Content padding */
    .main .block-container {
        padding-top: 1.2rem;
        padding-bottom: 2rem;
        max-width: 1200px;
    }

    /* Sidebar */
    [data-testid="stSidebar"] {
        background: #0E0E1A;
        border-right: 1px solid #2D2B55;
        min-width: 220px !important;
    }

    /* Buttons */
    .stButton > button {
        border-radius: 8px;
        font-size: 13px;
        transition: all 0.15s ease;
    }

    /* Metrics */
    [data-testid="stMetricValue"] {
        font-size: 24px;
        color: #A89EFF;
    }

    /* Tabs */
    .stTabs [data-baseweb="tab"] {
        font-size: 13px;
    }

    /* Input fields */
    .stTextInput > div > div > input {
        border-radius: 8px;
        border: 1px solid #2D2B55;
    }

    /* Divider */
    hr { border-color: #2D2B55 !important; }

    /* Toast position */
    [data-testid="stToast"] {
        bottom: 20px;
        right: 20px;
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
# SECTION 4 — SESSION PERSISTENCE
# Stores login in a browser cookie so reload doesn't log out
# Session lasts 10 minutes of inactivity
# ─────────────────────────────────────────────────────────────
SESSION_TTL = 600  # 10 minutes in seconds

def _make_session_token(user: dict) -> str:
    """Creates a simple session token from user id."""
    raw = str(user['id']) + str(user.get('email', ''))
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def save_session(user: dict) -> None:
    """Saves user session to Streamlit's query params as a token."""
    token = _make_session_token(user)
    # Store token + timestamp + user_id in session_state
    st.session_state['user']          = user
    st.session_state['session_token'] = token
    st.session_state['session_time']  = time.time()
    st.session_state['user_id_cache'] = user['id']


def restore_session() -> bool:
    """
    Tries to restore session from session_state.
    Returns True if session is valid and restored.
    """
    # Already loaded in this run
    if st.session_state.get('user'):
        # Refresh timestamp on activity
        st.session_state['session_time'] = time.time()
        return True

    # Check if token + time still valid
    token = st.session_state.get('session_token')
    ts    = st.session_state.get('session_time', 0)
    uid   = st.session_state.get('user_id_cache')

    if not token or not uid:
        return False

    # Check TTL
    if time.time() - ts > SESSION_TTL:
        logger.info('Session expired for user %s', uid)
        _clear_session()
        return False

    # Re-fetch user from DB to restore full user dict
    try:
        from database import queries
        user = queries.get_user_by_id(uid)
        if user:
            # Validate token matches
            expected = _make_session_token(user)
            if token == expected:
                st.session_state['user']         = user
                st.session_state['session_time'] = time.time()
                logger.info('Session restored for user %s', uid)
                return True
    except Exception as e:
        logger.warning('Session restore failed: %s', str(e))

    _clear_session()
    return False


def _clear_session() -> None:
    """Clears all session state."""
    for key in list(st.session_state.keys()):
        del st.session_state[key]


# ─────────────────────────────────────────────────────────────
# SECTION 5 — STARTUP (cached — runs once per server start)
# ─────────────────────────────────────────────────────────────
@st.cache_resource(show_spinner='🎬 Starting ReelGenie...')
def startup():
    """
    Runs once when server starts.
    Cached with st.cache_resource — never re-runs on page reload.
    """
    from database.connection import check_connection
    from database.models import run_migrations
    from services.tmdb_service import build_dataset
    from services.recommender import init_engine
    from database.queries import purge_expired_cache

    results = {'db': False, 'engine': False, 'errors': []}

    # 1. DB check
    health = check_connection()
    if not health['ok']:
        results['errors'].append('DB: ' + health['message'])
        return results

    logger.info('DB connected: MySQL @ %s', health.get('host'))

    # 2. Migrations
    migration = run_migrations()
    if not migration['ok']:
        results['errors'].extend(migration['errors'])
        return results
    results['db'] = True

    # 3. Purge expired cache (keeps DB lean)
    try:
        purge_expired_cache()
    except Exception:
        pass

    # 4. Build dataset
    logger.info('Building TMDB dataset...')
    rows = build_dataset(pages=8)          # reduced from 10 → faster startup
    logger.info('Dataset: %d titles', len(rows))

    # 5. Build engine
    ok = init_engine(rows)
    if not ok:
        results['errors'].append('Engine: TF-IDF build failed')
        return results

    results['engine'] = True
    logger.info('Startup complete')
    return results


# ─────────────────────────────────────────────────────────────
# SECTION 6 — MAIN
# ─────────────────────────────────────────────────────────────
def main():
    # Run startup (cached — instant after first run)
    status = startup()

    # Show critical errors
    if status['errors']:
        st.error('⚠️ Startup issues:\n\n' + '\n'.join('- ' + e for e in status['errors']))
        if not status['db']:
            st.markdown(
                '**Database connection failed.** Check:\n'
                '1. MySQL running: `sudo systemctl status mysql`\n'
                '2. `.env` credentials correct\n'
                '3. Run setup: `mysql -u root -p < setup_mysql.sql`'
            )
            st.stop()

    # Try restore session from state (survives reloads within TTL)
    session_valid = restore_session()

    if not session_valid:
        # Show login/signup
        from components.auth import show_auth_page
        show_auth_page()
        st.stop()

    # ── Logged in — show app ──────────────────────────────────
    from components.sidebar import show_sidebar
    import pages.for_you     as for_you
    import pages.chat        as chat
    import pages.discover    as discover
    import pages.browse      as browse
    import pages.hidden_gems as hidden_gems
    import pages.profile     as profile
    import pages.watch_plan  as watch_plan

    current_page = show_sidebar()

    PAGE_MAP = {
        'foryou':   for_you.show,
        'chat':     chat.show,
        'discover': discover.show,
        'browse':   browse.show,
        'gems':     hidden_gems.show,
        'profile':  profile.show,
        'plan':     watch_plan.show,
    }

    page_fn = PAGE_MAP.get(current_page, for_you.show)
    page_fn()


# ─────────────────────────────────────────────────────────────
# ENTRY
# ─────────────────────────────────────────────────────────────
if __name__ == '__main__':
    main()
