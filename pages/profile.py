# ══════════════════════════════════════════════════════════════
# pages/profile.py
# My Profile — Taste DNA, Stats, Watchlist, Feedback Re-Ranker
# ══════════════════════════════════════════════════════════════

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
from services import ai_service, user_service
from services.recommender import engine
from components.cards import render_cards
from utils.helpers import get_user_id, get_user, get_region_flag, get_region_label
from database import queries


def show() -> None:
    st.markdown('## 📊 My Profile')
    st.markdown('All data syncs automatically to MySQL.')

    user_id = get_user_id()

    tabs = st.tabs(['🧬 Taste DNA', '📊 Stats', '📝 Watchlist', '👍 Feedback'])

    with tabs[0]: _taste_dna(user_id)
    with tabs[1]: _stats(user_id)
    with tabs[2]: _watchlist(user_id)
    with tabs[3]: _feedback(user_id)


# ── Taste DNA ────────────────────────────────────────────────
def _taste_dna(user_id: int) -> None:
    profile = user_service.get_full_profile(user_id)
    display = user_service.get_user_display(user_id)

    # Stats row
    c1, c2, c3, c4 = st.columns(4)
    c1.metric('👍 Liked',     display.get('liked_count', 0))
    c2.metric('👎 Disliked',  display.get('disliked_count', 0))
    c3.metric('📝 Watchlist', display.get('watchlist_count', 0))
    c4.metric('✅ Watched',   display.get('watched_count', 0))

    top_genres = profile.get('top_liked_genres', [])
    liked_genres = profile.get('liked_genres', {})

    if not top_genres:
        st.info('No taste profile yet! Like some movies in the **Stats** tab to build your Taste DNA.')
        return

    # Genre bars
    st.markdown('#### 🎭 Your genre preferences')
    if liked_genres:
        sorted_g = sorted(liked_genres.items(), key=lambda x: x[1], reverse=True)[:8]
        genre_names = [g for g, _ in sorted_g]
        genre_vals  = [v for _, v in sorted_g]
        max_val     = max(genre_vals) if genre_vals else 1
        pcts        = [round(v / max_val * 100) for v in genre_vals]

        fig = go.Figure(go.Bar(
            x=pcts, y=genre_names,
            orientation='h',
            marker_color='#6C63FF',
            text=[str(p) + '%' for p in pcts],
            textposition='outside',
        ))
        fig.update_layout(
            height=300, margin=dict(l=0, r=40, t=10, b=10),
            paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
            font=dict(color='#ccc'), xaxis=dict(showgrid=False, visible=False),
            yaxis=dict(autorange='reversed'),
        )
        st.plotly_chart(fig, use_container_width=True)

    # Disliked genres
    top_disliked = profile.get('top_disliked_genres', [])
    if top_disliked:
        st.markdown('#### 🚫 Not your thing')
        cols = st.columns(len(top_disliked))
        for i, g in enumerate(top_disliked):
            cols[i].markdown(
                '<span style="background:#3A1A1A;color:#E57373;padding:4px 12px;'
                'border-radius:12px;font-size:13px">' + g + '</span>',
                unsafe_allow_html=True
            )

    # Taste summary
    st.markdown('---')
    existing_summary = profile.get('taste_summary')
    if existing_summary:
        st.markdown('#### 🤖 Your AI taste summary')
        st.markdown('*"' + existing_summary + '"*')

    c1, c2 = st.columns(2)
    with c1:
        if st.button('✨ Generate AI Summary', type='primary'):
            with st.spinner('Generating...'):
                stats    = queries.get_user_stats(user_id)
                summary  = ai_service.taste_profile_summary(
                    stats.get('liked', []),
                    stats.get('disliked', []),
                    stats.get('watched', []),
                )
                queries.update_taste_summary(user_id, summary)
            st.success('🤖 ' + summary)
            st.rerun()
    with c2:
        if st.button('🔄 Refresh DNA'):
            st.rerun()


# ── Stats ────────────────────────────────────────────────────
def _stats(user_id: int) -> None:
    st.markdown('Every like/dislike updates your global taste profile instantly.')

    c1, c2, c3 = st.columns(3)

    with c1:
        st.markdown('**✅ Mark as watched**')
        watched_inp = st.text_input('Title', placeholder='Movie or show name', key='watched_inp', label_visibility='collapsed')
        if st.button('✅ Add watched', key='add_watched'):
            if watched_inp.strip():
                user_service.toggle_watched(user_id, watched_inp.strip())
                st.toast('✅ Marked as watched!')
                st.rerun()

    with c2:
        st.markdown('**👍 Like a title**')
        liked_inp = st.text_input('Title', placeholder='Movie or show name', key='liked_inp', label_visibility='collapsed')
        if st.button('👍 Add liked', key='add_liked', type='primary'):
            if liked_inp.strip():
                user_service.toggle_liked(user_id, liked_inp.strip())
                st.toast('👍 Liked! Taste profile updated.')
                st.rerun()

    with c3:
        st.markdown('**👎 Dislike a title**')
        disliked_inp = st.text_input('Title', placeholder='Movie or show name', key='disliked_inp', label_visibility='collapsed')
        if st.button('👎 Add disliked', key='add_disliked'):
            if disliked_inp.strip():
                user_service.toggle_disliked(user_id, disliked_inp.strip())
                st.toast('👎 Disliked! Taste profile updated.')
                st.rerun()

    # Charts
    stats = queries.get_user_stats(user_id)
    if not any([stats['watched'], stats['liked'], stats['disliked']]):
        st.info('No activity yet — add some titles above!')
        return

    if st.button('📊 Show Charts'):
        _render_charts(stats, user_id)

    # Lists
    with st.expander('📋 View all activity'):
        st.markdown('**👍 Liked (' + str(len(stats['liked'])) + '):**')
        st.write(', '.join(stats['liked'][-10:]) or 'None')
        st.markdown('**👎 Disliked (' + str(len(stats['disliked'])) + '):**')
        st.write(', '.join(stats['disliked'][-10:]) or 'None')
        st.markdown('**✅ Watched (' + str(len(stats['watched'])) + '):**')
        st.write(', '.join(stats['watched'][-10:]) or 'None')


def _render_charts(stats: dict, user_id: int) -> None:
    c1, c2, c3 = st.columns(3)

    with c1:
        fig = go.Figure(go.Bar(
            x=['Watched', 'Liked', 'Disliked'],
            y=[len(stats['watched']), len(stats['liked']), len(stats['disliked'])],
            marker_color=['#6C63FF', '#2E8B57', '#E50914'],
        ))
        fig.update_layout(title='Activity', height=250, margin=dict(l=0,r=0,t=30,b=0),
                          paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                          font=dict(color='#ccc'))
        st.plotly_chart(fig, use_container_width=True)

    with c2:
        liked_genres = []
        for t in stats['liked']:
            if engine.is_ready and engine.df is not None:
                rows = engine.df[engine.df['title'].str.lower() == t.lower()]
                if not rows.empty:
                    liked_genres.extend(rows.iloc[0]['genres_list'][:2])

        if liked_genres:
            gs = pd.Series(liked_genres).value_counts().head(6)
            fig = px.bar(x=gs.values, y=gs.index, orientation='h',
                         color_discrete_sequence=['#6C63FF'])
            fig.update_layout(title='Liked Genres', height=250, margin=dict(l=0,r=0,t=30,b=0),
                              paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                              font=dict(color='#ccc'), yaxis=dict(autorange='reversed'))
            st.plotly_chart(fig, use_container_width=True)

    with c3:
        w_movies = 0
        if engine.is_ready and engine.df is not None:
            for t in stats['watched']:
                rows = engine.df[engine.df['title'].str.lower() == t.lower()]
                if not rows.empty and rows.iloc[0]['media'] == 'movie':
                    w_movies += 1
        w_shows = len(stats['watched']) - w_movies

        if w_movies + w_shows > 0:
            fig = go.Figure(go.Pie(
                labels=['🎬 Movies', '📺 Shows'],
                values=[max(w_movies, 0.001), max(w_shows, 0.001)],
                marker_colors=['#6C63FF', '#FF6584'],
            ))
            fig.update_layout(title='Movies vs Shows', height=250, margin=dict(l=0,r=0,t=30,b=0),
                              paper_bgcolor='rgba(0,0,0,0)', font=dict(color='#ccc'))
            st.plotly_chart(fig, use_container_width=True)

    # AI taste bullets
    stats_data = queries.get_user_stats(user_id)
    if stats_data['liked']:
        with st.expander('🤖 AI Taste Analysis'):
            with st.spinner('Analysing...'):
                analysis = ai_service.taste_profile_bullets(stats_data['liked'], stats_data['disliked'])
            st.markdown(analysis)


# ── Watchlist ────────────────────────────────────────────────
def _watchlist(user_id: int) -> None:
    watchlist_rows = queries.get_watchlist(user_id)
    titles         = [r['title'] for r in watchlist_rows]

    c1, c2 = st.columns([4, 1])
    with c1:
        add_title = st.text_input('Add to watchlist', placeholder='Movie or show name',
                                  label_visibility='collapsed')
    with c2:
        if st.button('➕ Add', type='primary', use_container_width=True):
            if add_title.strip():
                queries.add_to_watchlist(user_id, add_title.strip())
                st.toast('📝 Added "' + add_title.strip() + '"!')
                st.rerun()

    if not titles:
        st.info('Your watchlist is empty. Add titles above!')
        return

    # Display watchlist
    st.markdown('#### 📝 Your Watchlist (' + str(len(titles)) + ' titles)')
    for i, row in enumerate(watchlist_rows):
        col_title, col_remove = st.columns([5, 1])
        with col_title:
            st.markdown(str(i+1) + '. ' + row['title'])
        with col_remove:
            if st.button('✕', key='wl_remove_' + str(i)):
                queries.remove_from_watchlist(user_id, row['title'])
                st.toast('Removed "' + row['title'] + '"')
                st.rerun()

    if st.button('🗑️ Clear all'):
        queries.clear_watchlist(user_id)
        st.toast('Watchlist cleared')
        st.rerun()

    # AI suggestions
    st.markdown('---')
    if st.button('🤖 Get AI Suggestions based on watchlist', type='primary'):
        with st.spinner('Asking AI...'):
            profile_ctx = user_service.get_profile_context(user_id)
            suggestions = ai_service.watchlist_suggestions(titles, profile_ctx)
        st.info('🤖 **AI Suggestions**\n\n' + suggestions)


# ── Feedback Re-Ranker ────────────────────────────────────────
def _feedback(user_id: int) -> None:
    st.markdown('Likes and dislikes here update your global profile and save to MySQL instantly.')

    seed = st.text_input('Seed title', value='The Dark Knight',
                         help='Recommendations similar to this title will be re-ranked by your taste')

    c1, c2 = st.columns(2)
    with c1:
        fl = st.text_input('Like a title', placeholder='Title you liked', key='fb_like')
        if st.button('👍 Like', key='fb_like_btn', type='primary'):
            if fl.strip():
                user_service.toggle_liked(user_id, fl.strip())
                st.toast('👍 Liked "' + fl.strip() + '"!')
                st.rerun()
    with c2:
        fd = st.text_input('Dislike a title', placeholder='Title you disliked', key='fb_dislike')
        if st.button('👎 Dislike', key='fb_dislike_btn'):
            if fd.strip():
                user_service.toggle_disliked(user_id, fd.strip())
                st.toast('👎 Disliked "' + fd.strip() + '"!')
                st.rerun()

    # Show current likes/dislikes
    stats = queries.get_user_stats(user_id)
    if stats['liked']:
        st.markdown('**👍 Liked:** ' + ', '.join(stats['liked'][-5:]))
    if stats['disliked']:
        st.markdown('**👎 Disliked:** ' + ', '.join(stats['disliked'][-5:]))

    if st.button('🎯 Get Refined Recommendations', type='primary'):
        with st.spinner('Building refined picks...'):
            profile = user_service.get_full_profile(user_id)
            results = engine.get_by_title(seed, top_n=80)

            if results.empty:
                st.error('No results for "' + seed + '"')
                return

            lk = profile.get('liked_genres', {})
            dk = profile.get('disliked_genres', {})

            def score(r):
                sc = r.get('similarity', 50) / 100
                for g in (r.get('genres_list') or []):
                    sc += 0.15 * lk.get(g, 0)
                    sc -= 0.20 * dk.get(g, 0)
                return sc

            results['refined'] = results.apply(score, axis=1)
            results = results.sort_values('refined', ascending=False).sample(frac=1).head(10).reset_index(drop=True)

            profile_ctx = user_service.get_profile_context(user_id)
            note = ai_service.taste_profile_bullets(stats['liked'], stats['disliked'])

        render_cards(results, '🎯 Refined picks for "' + seed + '"')
        st.info('🤖 **Your taste profile:**\n\n' + note)
