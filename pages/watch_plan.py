# ══════════════════════════════════════════════════════════════
# pages/watch_plan.py
# Watch Plan — AI builds a personalised multi-night plan
# ══════════════════════════════════════════════════════════════

import streamlit as st
from services import ai_service, user_service
from services.recommender import engine
from services.tmdb_service import fetch_watch_providers
from components.cards import personalise_toggle
from utils.helpers import (
    get_user_id, get_region, get_region_flag,
    get_region_label, build_ott_section
)
from config.settings import ALL_GENRES
from database import queries


def show() -> None:
    st.markdown('## 📅 Watch Plan')
    st.markdown(
        'AI builds a personalised multi-night plan '
        '— with OTT availability and skipping titles you have already watched.'
    )

    user_id = get_user_id()
    profile = user_service.get_full_profile(user_id)
    stats   = queries.get_user_stats(user_id)
    is_on   = personalise_toggle('plan', profile)

    # ── Settings ──────────────────────────────────────────────
    default_genres = tuple(
        g for g in profile.get('top_liked_genres', [])[:3] if g in ALL_GENRES
    ) if is_on else ('Action', 'Drama', 'Comedy')

    if not default_genres:
        default_genres = ('Action', 'Drama', 'Comedy')

    genres = st.multiselect(
        '🎭 Genres',
        options=ALL_GENRES,
        default=list(default_genres),
    )

    c1, c2 = st.columns(2)
    with c1:
        media_type = st.selectbox('📌 Type', ['All', '🎬 Movies', '📺 Shows'])
    with c2:
        nights = st.slider('📅 Nights', 3, 14, 7)

    default_years = (
        (int(profile.get('preferred_year_from', 1990)), int(profile.get('preferred_year_to', 2026)))
        if is_on else (1990, 2026)
    )
    year_from, year_to = st.slider('📅 Year range', 1900, 2026, default_years)

    vibe = st.text_input(
        '✨ Vibe',
        value='mix of light and intense',
        help='Describe the mood you want for this watch plan'
    )

    if not genres:
        st.warning('Please select at least one genre.')
        return

    if st.button('📅 Build My Watch Plan', type='primary', use_container_width=True):
        _build_plan(user_id, profile, stats, genres, media_type, nights,
                    year_from, year_to, vibe, is_on)


def _build_plan(user_id, profile, stats, genres, media_type,
                nights, year_from, year_to, vibe, is_on) -> None:
    with st.spinner('📅 Building your personalised plan...'):
        # Build title pool
        import pandas as pd
        all_rows = []
        seen     = set()
        min_r    = float(profile.get('avg_rating_pref', 6.0)) if is_on else 6.0

        for genre in genres:
            rdf = engine.get_by_genre(
                genre, 15, min_r, 'rating', media_type, year_from, year_to
            )
            if rdf is not None and not rdf.empty:
                for _, row in rdf.iterrows():
                    if row['title'] not in seen:
                        seen.add(row['title'])
                        all_rows.append(row.to_dict())

        if not all_rows:
            st.error('No titles found. Try different genres or wider year range.')
            return

        pool = pd.DataFrame(all_rows).drop_duplicates('tmdb_id').sort_values('rating', ascending=False)

        # Exclude watched
        if stats.get('watched'):
            wl = [t.lower() for t in stats['watched']]
            pool = pool[~pool['title'].str.lower().isin(wl)]

        if pool.empty:
            st.error('All matching titles have been watched already! Try different genres.')
            return

        titles_pool = pool[['title', 'media', 'genres_str', 'year', 'rating']].head(40).to_string(index=False)
        profile_ctx = user_service.get_profile_context(user_id) if is_on else ''

        # Generate AI plan
        plan_text = ai_service.watch_plan(
            nights          = nights,
            selected_genres = genres,
            vibe            = vibe,
            media_type      = media_type,
            year_from       = year_from,
            year_to         = year_to,
            titles_pool     = titles_pool,
            profile_ctx     = profile_ctx,
        )

    # ── Render plan ───────────────────────────────────────────
    region       = get_region()
    region_flag  = get_region_flag()
    region_label = get_region_label()

    st.markdown('---')
    st.markdown(
        '### 📅 Your ' + str(nights) + '-Night Watch Plan\n\n'
        '🌍 OTT availability for **' + region_flag + ' ' + region_label + '** · '
        '✅ Skips already-watched · '
        + ('🧬 Personalised' if is_on else '🌐 Explore mode')
    )

    # Parse titles from plan and inject OTT info
    plan_lines = plan_text.split('\n')
    plan_lower = plan_text.lower()

    # Build lookup: title → row
    title_lookup = {}
    for _, row in pool.iterrows():
        if row['title'].lower() in plan_lower:
            title_lookup[row['title'].lower()] = row.to_dict()

    injected = set()
    for line in plan_lines:
        if not line.strip():
            st.markdown('')
            continue

        # Bold formatting
        import re
        formatted = re.sub(r'\*\*(.*?)\*\*', r'**\1**', line.strip())
        st.markdown(formatted)

        # Inject OTT info after the line if it contains a matched title
        for title_lower, row in title_lookup.items():
            if title_lower in line.lower() and title_lower not in injected:
                injected.add(title_lower)
                tmdb_id = row.get('tmdb_id')
                media   = row.get('media', 'movie')
                if tmdb_id:
                    providers = fetch_watch_providers(tmdb_id, media, region=region)
                    ott_html  = build_ott_section(providers)
                    st.markdown(
                        '<div style="background:#1E1E3A;border-left:3px solid #6C63FF;'
                        'padding:8px 12px;margin:4px 0 12px;border-radius:0 8px 8px 0;">'
                        '<span style="font-size:11px;font-weight:600;color:#A89EFF">'
                        '🌍 Where to watch (' + region_flag + ' ' + region_label + '):</span>'
                        + ott_html + '</div>',
                        unsafe_allow_html=True
                    )
                break
