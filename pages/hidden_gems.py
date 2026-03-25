# ══════════════════════════════════════════════════════════════
# pages/hidden_gems.py — FIXED
# Results stored in session_state — survive button click reruns
# ══════════════════════════════════════════════════════════════

import streamlit as st
import pandas as pd
from services import ai_service, user_service, tmdb_service
from components.cards import render_cards, personalise_toggle
from utils.helpers import get_user_id
from config.settings import ALL_GENRES, GENRE_ID_MAP


def show() -> None:
    st.markdown('## 💎 Hidden Gems')
    st.markdown('**High rated · Low popularity** — Each click shows fresh gems.')
    st.info('💡 We find titles with high ratings (7.0+) but low popularity — the ones most people have never heard of.')

    user_id = get_user_id()
    profile = user_service.get_full_profile(user_id)
    is_on   = personalise_toggle('gems', profile)

    c1, c2 = st.columns(2)
    with c1: genre = st.selectbox('Genre', ['All'] + ALL_GENRES, key='gem_genre')
    with c2: media = st.selectbox('Type', ['All', '🎬 Movies', '📺 Shows'], key='gem_media')

    c3, c4 = st.columns(2)
    with c3: min_r   = st.slider('Min rating', 6.0, 9.5, 7.0, 0.5, key='gem_rating')
    with c4: max_pop = st.slider('Max popularity', 1.0, 100.0, 30.0, 1.0,
                                  key='gem_pop', help='Lower = more obscure')

    yr_range  = st.slider('Year range', 1900, 2026, (1990, 2026), key='gem_years')
    n_results = st.slider('Number of gems', 4, 20, 8, key='gem_n')

    if st.button('💎 Find Hidden Gems', type='primary', key='btn_gems'):
        genre_id = GENRE_ID_MAP.get(genre) if genre != 'All' else None
        with st.spinner('💎 Searching for hidden gems...'):
            medias = ['movie', 'tv'] if media == 'All' else \
                     ['tv' if '📺' in media else 'movie']
            rows = []
            seen = set()
            for m in medias:
                items = tmdb_service.fetch_hidden_gems(m, min_r, max_pop, genre_id)
                for item in items:
                    row = tmdb_service.build_row(item, m)
                    t   = row.get('title', '')
                    if t in seen:
                        continue
                    try:
                        y = int(row['year'])
                        if not (yr_range[0] <= y <= yr_range[1]):
                            continue
                    except (ValueError, TypeError):
                        continue
                    seen.add(t)
                    rows.append(row)

            if rows:
                rdf  = (pd.DataFrame(rows)
                        .drop_duplicates('tmdb_id')
                        .sample(frac=1)
                        .head(n_results)
                        .reset_index(drop=True))
                note = ''
                try:
                    ctx  = user_service.get_profile_context(user_id) if is_on else ''
                    note = ai_service.hidden_gem_pick(rdf.head(5).to_dict('records'), ctx)
                except Exception:
                    note = ''
                st.session_state['gems_results'] = {'df': rdf, 'note': note}
            else:
                st.session_state['gems_results'] = None

    # Always render from session_state — survives button click reruns
    d = st.session_state.get('gems_results')
    if d is not None:
        if d.get('note'):
            st.success('💎 ' + d['note'])
        render_cards(
            d['df'],
            '💎 Hidden Gems · High rated · Low popularity',
            key_context='hidden_gems'
        )
    elif d is None and 'gems_results' in st.session_state:
        st.info('No gems found — try adjusting your filters.')
