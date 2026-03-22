# ══════════════════════════════════════════════════════════════
# pages/hidden_gems.py
# Hidden Gems — high rated, low popularity titles
# ══════════════════════════════════════════════════════════════

import streamlit as st
import pandas as pd
from services import ai_service, user_service, tmdb_service
from components.cards import render_cards, personalise_toggle
from utils.helpers import get_user_id
from config.settings import ALL_GENRES, GENRE_ID_MAP


def show() -> None:
    st.markdown('## 💎 Hidden Gems')
    st.markdown(
        '**High rated · Low popularity** — Unsung masterpieces hiding in plain sight. '
        'Each click shows fresh gems.'
    )
    st.info(
        '💡 **How it works:** We search for titles with high ratings (7.0+) '
        'but low popularity scores — the ones most people have never heard of.'
    )

    user_id = get_user_id()
    profile = user_service.get_full_profile(user_id)
    is_on   = personalise_toggle('gems', profile)

    c1, c2 = st.columns(2)
    with c1:
        genre = st.selectbox('Genre', ['All'] + ALL_GENRES)
    with c2:
        media = st.selectbox('Type', ['All', '🎬 Movies', '📺 Shows'])

    c3, c4 = st.columns(2)
    with c3:
        min_r = st.slider('Min rating', 6.0, 9.5, 7.0, 0.5)
    with c4:
        max_pop = st.slider('Max popularity', 1.0, 100.0, 30.0, 1.0,
                            help='Lower = more obscure')

    yr_range  = st.slider('Year range', 1900, 2026, (1990, 2026))
    n_results = st.slider('Number of gems', 4, 20, 8)

    if st.button('💎 Find Hidden Gems', type='primary'):
        genre_id = GENRE_ID_MAP.get(genre) if genre != 'All' else None
        with st.spinner('💎 Searching for hidden gems...'):
            medias = ['movie', 'tv'] if media == 'All' else ['tv' if '📺' in media else 'movie']
            rows   = []
            seen   = set()
            for m in medias:
                items = tmdb_service.fetch_hidden_gems(m, min_r, max_pop, genre_id)
                for item in items:
                    row = tmdb_service.build_row(item, m)
                    t   = row.get('title', '')
                    if t in seen: continue
                    try:
                        y = int(row['year'])
                        if not (yr_range[0] <= y <= yr_range[1]): continue
                    except (ValueError, TypeError):
                        continue
                    seen.add(t)
                    rows.append(row)

            if not rows:
                st.info('No gems found — try adjusting your filters.')
                return

            rdf = pd.DataFrame(rows).drop_duplicates('tmdb_id').sample(frac=1).head(n_results).reset_index(drop=True)
            ctx  = user_service.get_profile_context(user_id) if is_on else ''
            note = ai_service.hidden_gem_pick(rdf.head(5).to_dict('records'), ctx)

        st.success('💎 ' + note)
        render_cards(rdf, '💎 Hidden Gems · High rated · Low popularity')
