# ══════════════════════════════════════════════════════════════
# pages/browse.py — FIXED
# Pagination buttons ONLY below cards (inside render_cards)
# No duplicate prev/next above results
# ══════════════════════════════════════════════════════════════

import streamlit as st
import pandas as pd
from services import ai_service, user_service, tmdb_service
from components.cards import render_cards, personalise_toggle
from utils.helpers import get_user_id, get_region
from config.settings import DECADES


def show() -> None:
    st.markdown('## 📺 Browse')
    user_id = get_user_id()
    profile = user_service.get_full_profile(user_id)
    is_on   = personalise_toggle('browse', profile)
    tabs    = st.tabs(['🔥 Trending', '🌟 Top Rated', '🔔 Coming Soon', '🕰️ Decades', '📚 Collections'])
    with tabs[0]: _trending(user_id, profile, is_on)
    with tabs[1]: _top_rated()
    with tabs[2]: _coming_soon()
    with tabs[3]: _decades()
    with tabs[4]: _collections(user_id, profile, is_on)


def _safe(key: str):
    val = st.session_state.get(key)
    if isinstance(val, dict): return val
    if val is not None: del st.session_state[key]
    return None


# ─────────────────────────────────────────────────────────────
# TRENDING
# Load button only — pagination handled inside render_cards
# ─────────────────────────────────────────────────────────────
def _trending(user_id, profile, is_on):
    media = st.selectbox('Type', ['All', '🎬 Movies', '📺 Shows'], key='tr_media')

    if st.button('🔥 Load / Refresh Trending', type='primary',
                 key='btn_trending', use_container_width=True):
        with st.spinner('Fetching trending...'):
            raw  = tmdb_service.fetch_trending('all', 'week')
            raw2 = tmdb_service.fetch_trending('all', 'day')
            all_items = raw + raw2
            seen = set(); items = []
            for item in all_items:
                tid = item.get('id')
                if tid not in seen: seen.add(tid); items.append(item)

            # Supplement with discover for more variety
            for m in (['movie', 'tv'] if media == 'All' else
                      ['movie'] if '🎬' in media else ['tv']):
                for pg in [1, 2]:
                    data = tmdb_service.tmdb_get(
                        'discover/' + m,
                        {'sort_by': 'popularity.desc', 'page': pg},
                        tmdb_service.CACHE_TTL_TRENDING
                    )
                    for item in data.get('results', []):
                        item['media_type'] = m
                        tid = item.get('id')
                        if tid not in seen: seen.add(tid); items.append(item)

            rows = []
            for item in items:
                m = item.get('media_type', 'movie')
                if media == '🎬 Movies' and m != 'movie': continue
                if media == '📺 Shows'  and m != 'tv':    continue
                rows.append(tmdb_service.build_row(item, m))

            note = ''
            if rows and is_on and profile.get('top_liked_genres'):
                try:
                    ctx  = user_service.get_profile_context(user_id)
                    note = ai_service.trending_pick(
                        pd.DataFrame(rows[:5]).to_dict('records'), ctx)
                except Exception: note = ''

            if rows:
                rdf = pd.DataFrame(rows).drop_duplicates('tmdb_id').reset_index(drop=True)
                st.session_state['br_trending'] = {'df': rdf, 'note': note}
                # Reset page counter so we start at page 1
                st.session_state['card_page_br_trending'] = 1
            else:
                st.session_state['br_trending'] = None

    d = _safe('br_trending')
    if d:
        if d.get('note'): st.info('🤖 ' + d['note'])
        # render_cards handles prev/next internally — shows below last card
        render_cards(d['df'], '🔥 Trending', max_cards=10, key_context='br_trending')
    elif d is None and 'br_trending' in st.session_state:
        st.info('No results.')


# ─────────────────────────────────────────────────────────────
# TOP RATED
# ─────────────────────────────────────────────────────────────
def _top_rated():
    c1, c2 = st.columns(2)
    with c1: year_sel = st.selectbox('Year', ['Both', '2026', '2025', 'All time'], key='top_year')
    with c2: media    = st.selectbox('Type', ['All', '🎬 Movies', '📺 Shows'], key='top_media')

    if st.button('🌟 Load / Refresh Top Rated', type='primary',
                 key='btn_top', use_container_width=True):
        with st.spinner('Loading...'):
            years  = ([2025, 2026]    if year_sel == 'Both' else
                       [int(year_sel)] if year_sel.isdigit() else [None])
            medias = (['movie', 'tv'] if media == 'All' else
                       ['tv']          if '📺' in media else ['movie'])
            rows = []; seen = set()
            # Fetch multiple pages for enough content
            for year in years:
                for m in medias:
                    for pg in [1, 2, 3]:
                        results = tmdb_service.fetch_top_rated_page(m, year if year else None, pg)
                        for item in results:
                            row = tmdb_service.build_row(item, m)
                            if row['title'] not in seen:
                                seen.add(row['title']); rows.append(row)

            if rows:
                rdf   = (pd.DataFrame(rows).drop_duplicates('tmdb_id')
                         .sort_values('rating', ascending=False)
                         .head(60).reset_index(drop=True))
                label = ('🌟 Top Rated' +
                         (' ' + year_sel if year_sel != 'All time' else ' — All Time'))
                st.session_state['br_top'] = {'df': rdf, 'label': label}
                st.session_state['card_page_br_top'] = 1
            else:
                st.session_state['br_top'] = None

    d = _safe('br_top')
    if d:
        render_cards(d['df'], d['label'], max_cards=10, key_context='br_top')
    elif d is None and 'br_top' in st.session_state:
        st.info('No results.')


# ─────────────────────────────────────────────────────────────
# COMING SOON
# ─────────────────────────────────────────────────────────────
def _coming_soon():
    from datetime import date
    c1, c2 = st.columns(2)
    with c1: media  = st.selectbox('Type', ['🎬 Movies', '📺 Shows'], key='cs_media')
    with c2: region = get_region()

    if st.button('🔔 Load / Refresh Coming Soon', type='primary',
                 key='btn_coming', use_container_width=True):
        with st.spinner('Loading...'):
            m    = 'tv' if '📺' in media else 'movie'
            rows = []
            seen = set()
            # Fetch multiple pages for pagination content
            for pg in [1, 2, 3]:
                data = tmdb_service.tmdb_get('discover/' + m, {
                    'primary_release_date.gte': date.today().strftime('%Y-%m-%d'),
                    'sort_by': 'popularity.desc',
                    'page': pg, 'region': region,
                })
                for item in data.get('results', []):
                    row = tmdb_service.build_row(item, m)
                    if row['title'] not in seen:
                        seen.add(row['title']); rows.append(row)
            if rows:
                rdf = (pd.DataFrame(rows).drop_duplicates('tmdb_id')
                       .sort_values('popularity', ascending=False)
                       .head(60).reset_index(drop=True))
                st.session_state['br_coming'] = {'df': rdf}
                st.session_state['card_page_br_coming'] = 1
            else:
                st.session_state['br_coming'] = None

    d = _safe('br_coming')
    if d:
        render_cards(d['df'], '🔔 Coming Soon', max_cards=10, key_context='br_coming')
    elif d is None and 'br_coming' in st.session_state:
        st.info('No upcoming titles found.')


# ─────────────────────────────────────────────────────────────
# DECADES
# ─────────────────────────────────────────────────────────────
def _decades():
    c1, c2 = st.columns(2)
    with c1: decade = st.selectbox('Decade', list(DECADES.keys()), key='dec_decade')
    with c2: media  = st.selectbox('Type', ['All', '🎬 Movies', '📺 Shows'], key='dec_media')
    min_r = st.slider('Min rating', 0.0, 9.0, 7.0, 0.5, key='dec_rating')

    if st.button('🕰️ Explore Decade', type='primary', key='btn_decade'):
        yr_from, yr_to = DECADES[decade]
        with st.spinner('Loading...'):
            medias = ['movie', 'tv'] if media == 'All' else ['tv' if '📺' in media else 'movie']
            rows = []; seen = set()
            for m in medias:
                items = tmdb_service.fetch_by_decade(yr_from, yr_to, m, min_r)
                for item in items:
                    row = tmdb_service.build_row(item, m)
                    if row['title'] not in seen:
                        seen.add(row['title']); rows.append(row)
            if rows:
                rdf   = (pd.DataFrame(rows).drop_duplicates('tmdb_id')
                         .sort_values('rating', ascending=False)
                         .head(40).reset_index(drop=True))
                label = '🕰️ Best of ' + decade + ' (' + str(yr_from) + '-' + str(yr_to) + ')'
                st.session_state['br_decade'] = {'df': rdf, 'label': label}
                st.session_state['card_page_br_decade'] = 1
            else:
                st.session_state['br_decade'] = None

    d = _safe('br_decade')
    if d:
        render_cards(d['df'], d['label'], max_cards=10, key_context='br_decade')
    elif d is None and 'br_decade' in st.session_state:
        st.info('No results.')


# ─────────────────────────────────────────────────────────────
# COLLECTIONS
# ─────────────────────────────────────────────────────────────
def _collections(user_id, profile, is_on):
    st.markdown('Search any franchise — detects official collections automatically.')
    st.caption('Try: Avengers, KGF, Lord of the Rings, Harry Potter, Baahubali, John Wick')

    c1, c2 = st.columns([4, 1])
    with c1:
        query = st.text_input('Franchise name',
                              placeholder='e.g. Lord of the Rings, KGF...',
                              label_visibility='collapsed', key='col_query')
    with c2:
        search = st.button('🎬 Find', use_container_width=True,
                           type='primary', key='btn_col')

    if search and query.strip():
        with st.spinner('Searching "' + query + '"...'):
            result = tmdb_service.smart_search(query)
            rows   = result['results']
            if not rows:
                st.session_state['br_col'] = None
            else:
                rdf = pd.DataFrame(rows).drop_duplicates('tmdb_id').reset_index(drop=True)
                ctx = user_service.get_profile_context(user_id) if is_on else ''
                note = ''
                try:
                    if result['type'] == 'collection':
                        note = ai_service.collection_overview(
                            result['collection']['name'], rdf['title'].tolist(), ctx)
                    elif result['type'] == 'person':
                        note = ai_service.about_person(result['person_name'] or query, ctx)
                    else:
                        note = ai_service.collection_overview(
                            query, rdf['title'].tolist()[:8], ctx)
                except Exception: note = ''

                label = (
                    '📚 ' + result['collection']['name'] + ' — ' + str(len(rdf)) + ' films in order'
                    if result['type'] == 'collection' else
                    '🎬 Films — ' + (result['person_name'] or query)
                    if result['type'] == 'person' else
                    '🔍 Results for "' + query + '"'
                )
                st.session_state['br_col'] = {
                    'df': rdf, 'note': note,
                    'type': result['type'], 'label': label,
                }
                st.session_state['card_page_br_col'] = 1

    d = _safe('br_col')
    if d:
        t = d.get('type', 'results')
        if t == 'collection': st.success('📚 Found official collection!')
        elif t == 'person':   st.info('🎬 Showing filmography')
        else:                 st.info('🔍 Search results')
        if d.get('note'): st.info('🤖 ' + d['note'])
        render_cards(d['df'], d['label'], max_cards=10, key_context='br_col')
    elif d is None and 'br_col' in st.session_state:
        st.error('No results found.')
