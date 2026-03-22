# ══════════════════════════════════════════════════════════════
# pages/for_you.py — FIXED
# AI Summary: searches collection first — LOTR shows all 3 films
# OTT KeyError fixed via updated helpers.py
# ══════════════════════════════════════════════════════════════

import streamlit as st
from services.recommender import engine
from services import ai_service, user_service, tmdb_service
from services.tmdb_service import fetch_details, fetch_credits, fetch_watch_providers
from components.cards import render_cards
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
        render_cards(recs, '🎯 Picked for You · ' + ', '.join(profile.get('top_liked_genres', [])[:2]),
                     key_context='foryou_picks')


# ─────────────────────────────────────────────────────────────
# AI MOVIE SUMMARY — FIXED
# Searches collection first, then individual title
# Shows ALL movies in a franchise when a collection is found
# ─────────────────────────────────────────────────────────────
def _show_ai_summary(user_id, profile):
    st.markdown('Search any movie, show, or franchise for a full AI breakdown.')
    st.caption('Try: Lord of the Rings, Harry Potter, The Dark Knight, Oppenheimer, KGF')

    c1, c2 = st.columns([4, 1])
    with c1:
        movie_inp = st.text_input(
            'Search', placeholder='e.g. Lord of the Rings, Oppenheimer, KGF...',
            label_visibility='collapsed', key='summary_inp'
        )
    with c2:
        search_btn = st.button('📝 Search', type='primary',
                               use_container_width=True, key='btn_summary')

    if search_btn and movie_inp.strip():
        with st.spinner('Searching "' + movie_inp + '"...'):
            _do_summary_search(user_id, profile, movie_inp.strip())

    # Always render from session_state
    _render_summary()


def _do_summary_search(user_id, profile, query):
    """
    Smart search for AI Summary:
    1. Check if it's a franchise/collection → show all films
    2. Otherwise show single title summary
    """
    # Step 1: Try collection search
    coll_results = tmdb_service.search_collection(query)
    if coll_results:
        coll       = coll_results[0]
        coll_id    = coll['id']
        coll_nm    = coll.get('name', query)
        parts_data = tmdb_service.fetch_collection(coll_id)
        parts      = parts_data.get('parts', [])
        if parts:
            rows = []
            for item in parts:
                item['media_type'] = 'movie'
                rows.append(tmdb_service.build_row(item, 'movie'))
            rows.sort(key=lambda r: r.get('year', '0'))
            ctx  = user_service.get_profile_context(user_id)
            note = ai_service.collection_overview(coll_nm, [r['title'] for r in rows], ctx)
            import pandas as pd
            st.session_state['foryou_summary'] = {
                'mode':       'collection',
                'coll_name':  coll_nm,
                'df':         pd.DataFrame(rows),
                'note':       note,
            }
            return

    # Step 2: Single title search
    results = tmdb_service.search_tmdb(query)
    if not results:
        st.session_state['foryou_summary'] = None
        return

    item    = results[0]
    media   = item.get('media_type', 'movie')
    t_id    = item.get('id')
    t_name  = item.get('title') or item.get('name') or query
    t_year  = (item.get('release_date') or item.get('first_air_date') or '')[:4]
    t_rat   = round(float(item.get('vote_average', 0)), 1)
    t_over  = item.get('overview', '')
    t_votes = item.get('vote_count', 0)
    poster  = item.get('poster_path', '')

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
    director    = next((c['name'] for c in credits.get('crew', []) if c.get('job') == 'Director'), None)

    with st.spinner('Generating AI summary...'):
        try:
            ctx     = user_service.get_profile_context(user_id)
            summary = ai_service.movie_summary(t_name, t_year, t_rat, genres_list,
                                               t_over, cast, director or '', ctx)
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


def _render_summary():
    d = st.session_state.get('foryou_summary')
    if d is None and 'foryou_summary' in st.session_state:
        st.error('Title not found on TMDB.')
        return
    if not d:
        return

    # ── Collection mode — show all films ──────────────────────
    if d.get('mode') == 'collection':
        st.success('📚 Found collection: **' + d['coll_name'] + '**')
        if d.get('note'):
            st.info('🤖 ' + d['note'])
        render_cards(d['df'], '📚 ' + d['coll_name'] + ' — all films in order',
                     max_cards=10, key_context='summary_coll')
        return

    # ── Single title mode ─────────────────────────────────────
    col_poster, col_info = st.columns([1, 4])

    with col_poster:
        if d.get('poster'):
            st.image('https://image.tmdb.org/t/p/w185' + d['poster'])

    with col_info:
        st.markdown('### ' + d['name'])
        meta = ['📅 ' + str(d['year']), '⭐ ' + str(d['rating']) + '/10',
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

    # OTT section — safe rendering
    st.markdown('---')
    st.markdown('🌍 **Where to watch** (' + get_region_flag() + ' ' + get_region_label() + ')')
    try:
        providers = d.get('providers', {})
        if providers:
            st.markdown(build_ott_section(providers), unsafe_allow_html=True)
        else:
            st.markdown('📍 OTT data unavailable')
    except Exception as e:
        st.markdown('📍 OTT data could not be loaded')

    # Action buttons
    from components.cards import _action_buttons
    user_id = get_user_id()
    if user_id:
        _action_buttons(d['name'], d.get('tmdb_id'), d['media'],
                        user_id, key_prefix='summary_single')

    # AI summary
    st.markdown('---')
    if d.get('summary'):
        st.info('🤖 **AI Summary**\n\n' + d['summary'])
