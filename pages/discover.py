# ══════════════════════════════════════════════════════════════
# pages/discover.py — FIXED + SMART SEARCH
# By Title uses keyword/fuzzy search — not exact match
# All results in session_state — button clicks don't clear results
# ══════════════════════════════════════════════════════════════

import streamlit as st
import pandas as pd
import random
from services.recommender import engine
from services import ai_service, user_service, tmdb_service
from components.cards import render_cards, personalise_toggle
from utils.helpers import get_user_id
from config.settings import ALL_GENRES, LANGUAGES, MOOD_MAP, AWARD_KEYWORDS, RUNTIME_OPTS, GENRE_ID_MAP

# ── Guard: clear any stale non-dict session keys ──────────────
for _k in ['disc_genre_res', 'disc_mood_res', 'disc_title_res', 'disc_lang_res',
           'disc_cast_res', 'disc_award_res', 'disc_runtime_res']:
    if _k in st.session_state and not isinstance(st.session_state[_k], dict):
        del st.session_state[_k]


def _safe(key: str):
    val = st.session_state.get(key)
    if isinstance(val, dict): return val
    if val is not None: del st.session_state[key]
    return None


def show() -> None:
    st.markdown('## 🔍 Discover')
    user_id = get_user_id()
    profile = user_service.get_full_profile(user_id)
    is_on   = personalise_toggle('discover', profile)
    tabs    = st.tabs(['🔍 By Title', '🎭 Genre & Mood', '🌐 Language', '🎬 Cast', '🏆 Awards', '⏱️ Runtime'])
    with tabs[0]: _by_title(user_id, profile, is_on)
    with tabs[1]: _genre_mood(user_id, profile, is_on)
    with tabs[2]: _language()
    with tabs[3]: _cast(user_id, profile, is_on)
    with tabs[4]: _awards(user_id, profile, is_on)
    with tabs[5]: _runtime()


# ─────────────────────────────────────────────────────────────
# BY TITLE — smart keyword search
# ─────────────────────────────────────────────────────────────
def _by_title(user_id, profile, is_on):
    st.caption('Search by any keyword, title, theme or franchise name.')

    c1, c2 = st.columns([3, 1])
    with c1:
        title = st.text_input('Search', placeholder='e.g. Harry Potter, space adventure, serial killer...',
                              label_visibility='collapsed', key='disc_title_inp')
    with c2:
        search = st.button('🔍 Search', use_container_width=True, type='primary', key='btn_disc_title')

    c1, c2, c3 = st.columns(3)
    with c1: media      = st.selectbox('Type', ['All', '🎬 Movies', '📺 Shows'], key='disc_media_sel')
    with c2: min_rating = st.slider('Min rating', 0.0, 9.0, 0.0, 0.5, key='disc_rating_sl')
    with c3: n_results  = st.slider('Results', 5, 30, 12, key='disc_n_sl')

    year_from, year_to = st.slider('Year range', 1900, 2026, (1990, 2026), key='disc_years_sl')

    if search and title.strip():
        with st.spinner('Searching for "' + title + '"...'):

            # Use smart_search — finds collections, keywords, fuzzy matches
            result = tmdb_service.smart_search(title, media)
            rows   = result['results']

            # Apply year and rating filters
            filtered = []
            for row in rows:
                if row['rating'] < min_rating: continue
                try:
                    y = int(row['year'])
                    if not (year_from <= y <= year_to): continue
                except (ValueError, TypeError):
                    pass
                filtered.append(row)

            # Also check local TF-IDF engine for additional matches
            tfidf_results = engine.get_by_title(title, top_n=20, min_rating=min_rating,
                                                 media_filter=media,
                                                 year_from=year_from, year_to=year_to)
            if not tfidf_results.empty:
                seen_titles = {r['title'] for r in filtered}
                for _, row in tfidf_results.iterrows():
                    if row['title'] not in seen_titles:
                        filtered.append(row.to_dict())
                        seen_titles.add(row['title'])

            # Profile boost if personalise ON
            if is_on and profile.get('liked_genres') and filtered:
                def boost(r):
                    sc = float(r.get('rating', 5)) / 10
                    for g in (r.get('genres_list') or []):
                        sc += 0.1 * profile['liked_genres'].get(g, 0)
                        sc -= 0.15 * profile.get('disliked_genres', {}).get(g, 0)
                    return sc
                filtered.sort(key=boost, reverse=True)

            filtered = filtered[:n_results]

            # AI explanation
            expl = ''
            if is_on and filtered and profile.get('top_liked_genres'):
                ctx  = user_service.get_profile_context(user_id)
                expl = ai_service.explain_recommendations(title, filtered[:3], ctx)

            # Label based on result type
            if result['type'] == 'collection':
                label = '📚 ' + result['collection']['name']
            elif result['type'] == 'person':
                label = '🎬 Films — ' + (result['person_name'] or title)
            else:
                label = '🔍 Results for "' + title + '"'

            st.session_state['disc_title_res'] = {
                'df':   pd.DataFrame(filtered).drop_duplicates('tmdb_id').reset_index(drop=True) if filtered else pd.DataFrame(),
                'seed': title,
                'expl': expl,
                'label': label,
                'type': result['type'],
            }

    d = _safe('disc_title_res')
    if d:
        t = d.get('type', 'results')
        if t == 'collection':
            st.success('📚 Found official collection — showing all parts in order!')
        elif t == 'person':
            st.info('🎬 Showing filmography')

        if d.get('expl'):
            with st.expander('🤖 Why these?', expanded=False):
                st.markdown(d['expl'])

        if d['df'].empty:
            st.info('No results found. Try different keywords.')
        else:
            render_cards(d['df'], d.get('label', ''))


# ─────────────────────────────────────────────────────────────
# GENRE & MOOD
# ─────────────────────────────────────────────────────────────
def _genre_mood(user_id, profile, is_on):
    t1, t2 = st.tabs(['🎭 By Genre', '🔮 By Mood'])

    with t1:
        default_genre = (profile.get('top_liked_genres', ['Action'])[0]
                         if is_on and profile.get('top_liked_genres') else 'Action')
        default_genre = default_genre if default_genre in ALL_GENRES else 'Action'

        c1, c2 = st.columns(2)
        with c1: genre = st.selectbox('Genre', ALL_GENRES, index=ALL_GENRES.index(default_genre), key='gm_genre_sel')
        with c2: media = st.selectbox('Type', ['All', '🎬 Movies', '📺 Shows'], key='gm_media_sel')

        c3, c4 = st.columns(2)
        with c3: min_r   = st.slider('Min rating', 0.0, 9.0,
                                     float(profile.get('avg_rating_pref', 6.0)) if is_on else 6.0,
                                     0.5, key='gm_rating_sl')
        with c4: sort_by = st.radio('Sort by', ['rating', 'popularity', 'random mix'],
                                    horizontal=True, key='gm_sort_rb')

        yr = st.slider('Year range', 1900, 2026, (1990, 2026), key='gm_years_sl')
        n  = st.slider('Results', 3, 20, 8, key='gm_n_sl')

        if st.button('🔍 Browse Genre', type='primary', key='btn_genre'):
            with st.spinner('Loading...'):
                sort    = 'popularity' if sort_by == 'popularity' else 'rating'
                results = engine.get_by_genre(genre, n, min_r, sort, media, yr[0], yr[1])
                st.session_state['disc_genre_res'] = {'df': results, 'label': '🎭 Top ' + genre}

        d = _safe('disc_genre_res')
        if d and d.get('df') is not None:
            render_cards(d['df'], d['label'])

    with t2:
        c1, c2 = st.columns(2)
        with c1: mood  = st.selectbox('Mood', list(MOOD_MAP.keys()), key='mood_mood_sel')
        with c2: media = st.selectbox('Type', ['All', '🎬 Movies', '📺 Shows'], key='mood_media_sel')

        min_r    = st.slider('Min rating', 0.0, 9.0, 6.5, 0.5, key='mood_rating_sl')
        yr_range = st.slider('Year range', 1900, 2026, (1990, 2026), key='mood_years_sl')

        if st.button('🔮 Find by Mood', type='primary', key='btn_mood'):
            with st.spinner('Loading...'):
                genres = MOOD_MAP[mood]
                frames = [engine.get_by_genre(g, 4, min_r, 'rating', media, yr_range[0], yr_range[1]) for g in genres]
                valid  = [f for f in frames if f is not None and not f.empty]
                if valid:
                    combined = pd.concat(valid).drop_duplicates('tmdb_id').sample(frac=1).head(8).reset_index(drop=True)
                    ctx  = user_service.get_profile_context(user_id) if is_on else ''
                    note = ai_service.mood_note(mood, genres, ctx)
                    st.session_state['disc_mood_res'] = {'df': combined, 'label': '🔮 ' + mood, 'note': note}
                else:
                    st.session_state['disc_mood_res'] = {'df': None, 'label': '', 'note': ''}

        d = _safe('disc_mood_res')
        if d:
            if d.get('df') is not None:
                if d.get('note'): st.info('🤖 ' + d['note'])
                render_cards(d['df'], d['label'])
            else:
                st.info('No results found.')


# ─────────────────────────────────────────────────────────────
# LANGUAGE
# ─────────────────────────────────────────────────────────────
def _language():
    c1, c2 = st.columns(2)
    with c1: lang  = st.selectbox('Language', list(LANGUAGES.keys()), key='lang_lang_sel')
    with c2: media = st.selectbox('Type', ['All', '🎬 Movies', '📺 Shows'], key='lang_media_sel')

    min_r    = st.slider('Min rating', 0.0, 9.0, 6.0, 0.5, key='lang_rating_sl')
    yr_range = st.slider('Year range', 1900, 2026, (2000, 2026), key='lang_years_sl')

    if st.button('🌐 Find', type='primary', key='btn_lang'):
        lang_code = LANGUAGES.get(lang)
        if not lang_code:
            st.error('Select a language.')
            return
        with st.spinner('Searching...'):
            medias = ['movie', 'tv'] if media == 'All' else ['tv' if '📺' in media else 'movie']
            rows = []; seen = set()
            for m in medias:
                items = tmdb_service.fetch_with_variety(
                    'discover/' + m,
                    {'with_original_language': lang_code, 'sort_by': 'popularity.desc', 'vote_count.gte': 20},
                    page_pool=5
                )
                for item in items:
                    row = tmdb_service.build_row(item, m)
                    t   = row.get('title', '')
                    if t in seen: continue
                    if row['rating'] < min_r: continue
                    try:
                        y = int(row['year'])
                        if not (yr_range[0] <= y <= yr_range[1]): continue
                    except (ValueError, TypeError): continue
                    seen.add(t); rows.append(row)

            if rows:
                rdf = pd.DataFrame(rows).drop_duplicates('tmdb_id').sample(frac=1).head(12).reset_index(drop=True)
                st.session_state['disc_lang_res'] = {'df': rdf, 'label': '🌐 ' + lang}
            else:
                st.session_state['disc_lang_res'] = {'df': None, 'label': ''}

    d = _safe('disc_lang_res')
    if d:
        if d.get('df') is not None:
            render_cards(d['df'], d['label'])
        else:
            st.info('No results found.')


# ─────────────────────────────────────────────────────────────
# CAST
# ─────────────────────────────────────────────────────────────
def _cast(user_id, profile, is_on):
    c1, c2 = st.columns([3, 1])
    with c1:
        name = st.text_input('Actor/Director', placeholder='e.g. Leonardo DiCaprio, Christopher Nolan',
                             label_visibility='collapsed', key='cast_name_inp')
    with c2:
        search = st.button('🎬 Search', use_container_width=True, type='primary', key='btn_cast')

    c3, c4 = st.columns(2)
    with c3: media = st.selectbox('Type', ['All', '🎬 Movies', '📺 Shows'], key='cast_media_sel')
    with c4: min_r = st.slider('Min rating', 0.0, 9.0, 6.0, 0.5, key='cast_rating_sl')

    if search and name.strip():
        with st.spinner('Searching "' + name + '"...'):
            results = tmdb_service.fetch_by_cast(name)
            if results:
                rdf = pd.DataFrame([tmdb_service.build_row(i, i.get('media_type', 'movie')) for i in results])
                if '🎬' in media: rdf = rdf[rdf['media'] == 'movie']
                if '📺' in media: rdf = rdf[rdf['media'] == 'tv']
                rdf  = rdf[rdf['rating'] >= min_r].head(12).reset_index(drop=True)
                ctx  = user_service.get_profile_context(user_id) if is_on else ''
                note = ai_service.about_person(name, ctx)
                st.session_state['disc_cast_res'] = {'df': rdf, 'label': '🎬 ' + name, 'note': note}
            else:
                st.session_state['disc_cast_res'] = {'df': None, 'label': '', 'note': ''}

    d = _safe('disc_cast_res')
    if d:
        if d.get('df') is not None:
            if d.get('note'): st.info('🤖 ' + d['note'])
            render_cards(d['df'], d['label'])
        else:
            st.error('No results found.')


# ─────────────────────────────────────────────────────────────
# AWARDS
# ─────────────────────────────────────────────────────────────
def _awards(user_id, profile, is_on):
    c1, c2 = st.columns(2)
    with c1: award    = st.selectbox('Award', list(AWARD_KEYWORDS.keys()), key='award_award_sel')
    with c2: yr_range = st.slider('Year range', 1980, 2026, (2010, 2026), key='award_years_sl')

    if st.button('🏆 Find Winners', type='primary', key='btn_awards'):
        with st.spinner('Searching...'):
            rows = []; seen = set()
            for item in tmdb_service.search_tmdb(AWARD_KEYWORDS[award]):
                row = tmdb_service.build_row(item, item.get('media_type', 'movie'))
                try:
                    y = int(row['year'])
                    if yr_range[0] <= y <= yr_range[1] and row['title'] not in seen:
                        seen.add(row['title']); rows.append(row)
                except (ValueError, TypeError): pass

            for m in ['movie', 'tv']:
                data = tmdb_service.tmdb_get('discover/' + m, {
                    'sort_by': 'vote_average.desc', 'vote_count.gte': 500,
                    'page': random.randint(1, 3)
                })
                for item in data.get('results', []):
                    row = tmdb_service.build_row(item, m)
                    try:
                        y = int(row['year'])
                        if yr_range[0] <= y <= yr_range[1] and row['title'] not in seen:
                            seen.add(row['title']); rows.append(row)
                    except (ValueError, TypeError): pass

            if rows:
                rdf  = pd.DataFrame(rows).drop_duplicates('tmdb_id').sort_values('rating', ascending=False).head(12).reset_index(drop=True)
                ctx  = user_service.get_profile_context(user_id) if is_on else ''
                note = ai_service.award_intro(award, ctx)
                st.session_state['disc_award_res'] = {'df': rdf, 'label': '🏆 ' + award, 'note': note}
            else:
                st.session_state['disc_award_res'] = {'df': None, 'label': '', 'note': ''}

    d = _safe('disc_award_res')
    if d:
        if d.get('df') is not None:
            if d.get('note'): st.info('🏆 ' + d['note'])
            render_cards(d['df'], d['label'])
        else:
            st.info('No results found.')


# ─────────────────────────────────────────────────────────────
# RUNTIME
# ─────────────────────────────────────────────────────────────
def _runtime():
    c1, c2 = st.columns(2)
    with c1: runtime_sel = st.selectbox('Runtime', list(RUNTIME_OPTS.keys()), key='rt_sel_sel')
    with c2: genre       = st.selectbox('Genre', ['All'] + ALL_GENRES, key='rt_genre_sel')

    c3, c4 = st.columns(2)
    with c3: min_r    = st.slider('Min rating', 0.0, 9.0, 7.0, 0.5, key='rt_rating_sl')
    with c4: yr_range = st.slider('Year range', 1900, 2026, (1990, 2026), key='rt_years_sl')

    st.caption('💡 Each click shows fresh results.')

    if st.button('⏱️ Find Movies', type='primary', key='btn_runtime'):
        min_rt, max_rt = RUNTIME_OPTS[runtime_sel]
        with st.spinner('Searching...'):
            params = {
                'sort_by':           'vote_average.desc',
                'vote_count.gte':    50,
                'with_runtime.gte':  min_rt,
                'with_runtime.lte':  max_rt,
                'vote_average.gte':  min_r,
                'primary_release_date.gte': str(yr_range[0]) + '-01-01',
                'primary_release_date.lte': str(yr_range[1]) + '-12-31',
            }
            if genre != 'All' and genre in GENRE_ID_MAP:
                params['with_genres'] = GENRE_ID_MAP[genre]

            results = tmdb_service.fetch_with_variety('discover/movie', params, page_pool=6)
            rows    = [tmdb_service.build_row(i, 'movie') for i in results]
            if rows:
                rdf = (pd.DataFrame(rows).drop_duplicates('tmdb_id')
                       .sort_values('rating', ascending=False).head(40)
                       .sample(frac=1).head(10).reset_index(drop=True))
                st.session_state['disc_runtime_res'] = {'df': rdf, 'label': '⏱️ ' + runtime_sel}
            else:
                st.session_state['disc_runtime_res'] = {'df': None, 'label': ''}

    d = _safe('disc_runtime_res')
    if d:
        if d.get('df') is not None:
            render_cards(d['df'], d['label'])
        else:
            st.info('No results found — try adjusting filters.')
