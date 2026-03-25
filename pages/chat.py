# ══════════════════════════════════════════════════════════════
# pages/chat.py — FIXED
# ✅ "something like FROM 2022" → resolves to actual show → recommends similar
# ✅ Never recommends watched titles
# ✅ Never repeats titles already recommended this session
# ══════════════════════════════════════════════════════════════

import re
import streamlit as st
from services import ai_service, user_service, tmdb_service
from services.recommender import engine
from components.cards import personalise_toggle
from utils.helpers import get_user_id, init_chat_history
from database import queries


SUGGESTIONS = [
    '🎬 Something like Inception but lighter',
    '📺 Best binge-worthy shows right now',
    '😱 Scary thrillers to watch tonight',
    '🏆 Award winning dramas',
    '🚀 Mind-bending sci-fi',
    '😂 Comedy shows for the whole family',
]

SIMILAR_PATTERNS = [
    r'something like (.+)',
    r'similar to (.+)',
    r'shows? like (.+)',
    r'movies? like (.+)',
    r'more like (.+)',
    r'if i liked (.+)',
    r'fans? of (.+)',
    r'like (.+)',
]


def _extract_seed(message: str) -> str:
    """Extract seed title from similarity queries."""
    for pattern in SIMILAR_PATTERNS:
        m = re.search(pattern, message, re.IGNORECASE)
        if m:
            return m.group(m.lastindex).strip()
    return None


def _resolve_title(seed_query: str) -> str:
    """
    Resolve seed query to actual show/movie context.
    "from 2022" → "FROM (2022) | Show | Mystery, Sci-Fi | ⭐8.2 | A mysterious town..."
    """
    try:
        result = tmdb_service.smart_search(seed_query)
        items  = result.get('results', [])
        if not items:
            return ''
        top   = items[0]
        parts = [
            top.get('title', seed_query),
            '(' + str(top.get('year', '')) + ')',
            'Show' if top.get('media') == 'tv' else 'Movie',
            top.get('genres_str', ''),
            '⭐' + str(top.get('rating', '')),
        ]
        ctx = ' | '.join(p for p in parts if p)
        if top.get('overview'):
            ctx += ' — ' + top['overview'][:200]
        return ctx
    except Exception:
        return ''


def _extract_recommended(chat_history: list) -> list:
    """Extract all **Title** patterns from previous assistant messages."""
    titles = []
    seen   = set()
    for role, message in chat_history:
        if role == 'assistant':
            for t in re.findall(r'\*\*([^*]+)\*\*', message):
                if t.lower() not in seen:
                    seen.add(t.lower())
                    titles.append(t)
    return titles


def show() -> None:
    st.markdown('## 💬 AI Chat')
    st.markdown('Ask anything — your taste and watch history are always applied.')

    user_id = get_user_id()
    profile = user_service.get_full_profile(user_id)
    is_personalised = personalise_toggle('chat', profile)

    st.markdown('**Quick suggestions:**')
    cols = st.columns(3)
    for i, suggestion in enumerate(SUGGESTIONS):
        with cols[i % 3]:
            if st.button(suggestion, key='chip_' + str(i), use_container_width=True):
                st.session_state['chat_input_prefill'] = suggestion.split(' ', 1)[1]
                st.rerun()

    st.divider()

    chat_history = init_chat_history('chat_history')
    for role, message in chat_history:
        with st.chat_message(role):
            st.markdown(message)

    prefill    = st.session_state.pop('chat_input_prefill', '')
    user_input = st.chat_input('Ask anything — "something like FROM", mood, genre...')
    if prefill and not user_input:
        user_input = prefill

    if user_input:
        with st.chat_message('user'):
            st.markdown(user_input)
        chat_history.append(('user', user_input))

        with st.chat_message('assistant'):
            with st.spinner('🤖 Thinking...'):
                dataset_ctx = engine.get_dataset_context(300)
                profile_ctx = user_service.get_profile_context(user_id) if is_personalised else ''

                try:
                    stats        = queries.get_user_stats(user_id)
                    watched_list = stats.get('watched', [])
                except Exception:
                    watched_list = []

                already_recommended = _extract_recommended(chat_history)

                # Resolve seed title for similarity queries
                seed_ctx = ''
                seed     = _extract_seed(user_input)
                if seed:
                    seed_ctx = _resolve_title(seed)

                response = ai_service.chat_recommend(
                    user_message        = user_input,
                    dataset_ctx         = dataset_ctx,
                    chat_history        = chat_history[:-1],
                    profile_ctx         = profile_ctx,
                    watched_titles      = watched_list,
                    already_recommended = already_recommended,
                    seed_context        = seed_ctx,
                )
            st.markdown(response)

        chat_history.append(('assistant', response))
        st.session_state['chat_history'] = chat_history

    if chat_history:
        if st.button('🗑️ Clear conversation', type='secondary'):
            st.session_state['chat_history'] = []
            st.rerun()
