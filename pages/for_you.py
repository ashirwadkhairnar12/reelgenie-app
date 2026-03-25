# ══════════════════════════════════════════════════════════════
# pages/for_you.py — FIXED
# AI Summary uses smart_search() — intent aware
# "From 2022" → finds TV show From, not a concert film
# ══════════════════════════════════════════════════════════════

import streamlit as st
from services.recommender import engine
from services import ai_service, user_service, tmdb_service
from services.tmdb_service import fetch_details, fetch_credits, fetch_watch_providers
from components.cards import render_cards, _action_buttons, _make_key
from utils.helpers import (
    get_user_id, get_region, get_region_flag,
    get_region_label, build_ott_section
)
from database import queries


def show() -> None:
    st.markdown('## 🎯 For You')
    user_id = get_user_id()
    profile = user_service.get_full_profile(user_id)
    stats   = queries.get_user_stats(user_id)
    tab_picks, tab_summary = st.tabs(['🎯 My Picks', '📝 AI Movie Summary'])
    with tab_picks:   _show_picks(user_id, profile, stats)
    with tab_summary: _show_ai_summary(user_id, profile)


# ─────────────────────────────────────────────────────────────
# MY PICKS
# ─────────────────────────────────────────────────────────────
def _show_picks(user_id, profile, stats):
    if not profile.get('top_liked_genres'):
        st.info('**Welcome to ReelGenie!** Go to **My Profile → Stats** and like some movies to get personalised picks here.')
        return

    c1, c2 = st.columns([3, 1])
    with c1: n_results = st.slider('Number of picks', 4, 20, 8, key='picks_n')
    with c2: refresh   = st.button('🔄 Refresh', use_container_width=True,
                                   type='primary', key='btn_refresh_picks')

    if refresh or 'foryou_picks' not in st.session_state:
        with st.spinner('🎯 Building your picks...'):
            recs = engine.get_personalised(
                liked_genres    = profile.get('liked_genres', {}),
                disliked_genres = profile.get('disliked_genres', {}),
                liked_titles    = stats.get('liked', []),
                watched_titles  = stats.get('watched', []),
                top_n           = n_results,
                min_rating      = float(profile.get('avg_rating_pref', 6.0)),
                year_from       = int(profile.get('preferred_year_from', 1990)),
                year_to         = int(profile.get('preferred_year_to', 2026)),
            )
            expl = ''
            if recs is not None and not recs.empty:
                try:
                    ctx  = user_service.get_profile_context(user_id)
                    expl = ai_service.explain_recommendations(
                        ', '.join(profile.get('top_liked_genres', [])[:2]),
                        recs.head(3).to_dict('records'), ctx
                    )
                except Exception:
                    expl = ''
            st.session_state['foryou_picks'] = {'df': recs, 'expl': expl}

    d = st.session_state.get('foryou_picks')
    if d:
        recs = d['df']
        if recs is None or (hasattr(recs, 'empty') and recs.empty):
            st.info('Like more movies to get picks!')
            return
        if d.get('expl'):
            with st.expander('🤖 Why these picks?', expanded=False):
                st.markdown(d['expl'])
        render_cards(
            recs,
            '🎯 Picked for You · ' + ', '.join(profile.get('top_liked_genres', [])[:2]),
            key_context='foryou_picks'
        )


# ─────────────────────────────────────────────────────────────
# AI MOVIE SUMMARY
# ─────────────────────────────────────────────────────────────
def _show_ai_summary(user_id, profile):
    st.markdown('Search any movie, show, or franchise for a full AI breakdown.')
    st.caption('Try: From 2022, Lord of the Rings, Oppenheimer, Breaking Bad, KGF')

    c1, c2 = st.columns([4, 1])
    with c1:
        movie_inp = st.text_input(
            'Search',
            placeholder='e.g. From 2022, Lord of the Rings, Breaking Bad...',
            label_visibility='collapsed', key='summary_inp'
        )
    with c2:
        search_btn = st.button('📝 Search', type='primary',
                               use_container_width=True, key='btn_summary')

    if search_btn and movie_inp.strip():
        with st.spinner('Searching "' + movie_inp + '"...'):
            _do_summary_search(user_id, profile, movie_inp.strip())

    _render_summary(user_id)


def _do_summary_search(user_id, profile, query):
    """
    Uses smart_search() so intent is understood:
    - "From 2022" → TV show From (2022), not a concert
    - "Harry Potter" → official collection
    - "Breaking Bad" → TV show
    """
    # Use smart_search for intent-aware results
    search_result = tmdb_service.smart_search(query)
    results       = search_result.get('results', [])
    result_type   = search_result.get('type', 'results')

    # ── Collection found ──────────────────────────────────────
    if result_type == 'collection' and results:
        import pandas as pd
        coll_nm = search_result['collection']['name']
        rows    = results  # already sorted by year
        try:
            ctx  = user_service.get_profile_context(user_id)
            note = ai_service.collection_overview(coll_nm, [r['title'] for r in rows], ctx)
        except Exception:
            note = ''
        st.session_state['foryou_summary'] = {
            'mode':      'collection',
            'coll_name': coll_nm,
            'df':        pd.DataFrame(rows),
            'note':      note,
        }
        return

    # ── Single title — take best result ──────────────────────
    if not results:
        st.session_state['foryou_summary'] = None
        return

    # Pick best result — smart_search already sorted by score
    best    = results[0]
    t_id    = best.get('tmdb_id')
    media   = best.get('media', 'movie')
    t_name  = best.get('title', query)
    t_year  = str(best.get('year', ''))
    t_rat   = float(best.get('rating', 0))
    t_over  = best.get('overview', '')
    t_votes = best.get('vote_count', 0)
    poster  = best.get('poster', '')

    if not t_id:
        st.session_state['foryou_summary'] = None
        return

    with st.spinner('Loading details...'):
        details   = fetch_details(t_id, media)
        credits   = fetch_credits(t_id, media)
        try:
            providers = fetch_watch_providers(t_id, media, region=get_region())
        except Exception:
            providers = {'flatrate': [], 'rent': [], 'buy': [], 'link': '', 'region': get_region()}

    runtime     = details.get('runtime') or (details.get('episode_run_time') or [None])[0]
    genres_list = [g['name'] for g in details.get('genres', [])]
    tagline     = details.get('tagline', '')
    cast        = [c['name'] for c in credits.get('cast', [])[:5]]
    director    = next((c['name'] for c in credits.get('crew', [])
                        if c.get('job') == 'Director'), None)

    with st.spinner('Generating AI summary...'):
        try:
            ctx     = user_service.get_profile_context(user_id)
            summary = ai_service.movie_summary(
                t_name, t_year, t_rat, genres_list,
                t_over, cast, director or '', ctx
            )
        except Exception:
            summary = 'AI summary unavailable — please try again.'

    st.session_state['foryou_summary'] = {
        'mode':      'single',
        'name':      t_name,
        'year':      t_year,
        'rating':    t_rat,
        'votes':     t_votes,
        'media':     media,
        'tmdb_id':   t_id,
        'poster':    poster,
        'runtime':   runtime,
        'genres':    genres_list,
        'tagline':   tagline,
        'cast':      cast,
        'director':  director,
        'overview':  t_over,
        'providers': providers,
        'summary':   summary,
    }


def _render_summary(user_id):
    d = st.session_state.get('foryou_summary')
    if d is None and 'foryou_summary' in st.session_state:
        st.error('Title not found on TMDB.')
        return
    if not d:
        return

    # ── Collection mode ───────────────────────────────────────
    if d.get('mode') == 'collection':
        st.success('📚 Found collection: **' + d['coll_name'] + '**')
        if d.get('note'):
            st.info('🤖 ' + d['note'])
        render_cards(
            d['df'],
            '📚 ' + d['coll_name'] + ' — all films in order',
            max_cards=10,
            key_context='summary_coll'
        )
        return

    # ── Single title ──────────────────────────────────────────
    col_poster, col_info = st.columns([1, 4])

    with col_poster:
        if d.get('poster'):
            img_url = d['poster']
            if not img_url.startswith('http'):
                img_url = 'https://image.tmdb.org/t/p/w185' + img_url
            st.image(img_url)

    with col_info:
        st.markdown('### ' + d['name'])
        meta = ['📅 ' + str(d['year']),
                '⭐ ' + str(d['rating']) + '/10',
                '(' + str(d['votes']) + ' votes)',
                '🎬 Movie' if d['media'] == 'movie' else '📺 Show']
        if d.get('runtime'):
            meta.append('⏱ ' + str(d['runtime']) + ' min')
        st.markdown(' · '.join(meta))
        if d.get('tagline'):  st.markdown('*"' + d['tagline'] + '"*')
        if d.get('genres'):   st.markdown('🎭 ' + ', '.join(d['genres']))
        if d.get('director'): st.markdown('🎬 **Director:** ' + d['director'])
        if d.get('cast'):     st.markdown('👥 **Cast:** ' + ', '.join(d['cast']))
        if d.get('overview'): st.markdown(d['overview'])

    st.markdown('---')
    st.markdown('🌍 **Where to watch** (' + get_region_flag() + ' ' + get_region_label() + ')')
    try:
        if d.get('providers'):
            st.markdown(build_ott_section(d['providers']), unsafe_allow_html=True)
        else:
            st.markdown('📍 OTT data unavailable')
    except Exception:
        st.markdown('📍 OTT data could not be loaded')

    if user_id:
        base_key = _make_key('summary_single', d['name'])
        _action_buttons(d['name'], d.get('tmdb_id'), d['media'],
                        user_id, base_key)

    st.markdown('---')
    if d.get('summary'):
        st.info('🤖 **AI Summary**\n\n' + d['summary'])
