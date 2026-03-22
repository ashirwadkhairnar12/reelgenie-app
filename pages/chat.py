# ══════════════════════════════════════════════════════════════
# pages/chat.py
# AI Chat — conversational movie recommendations
# ══════════════════════════════════════════════════════════════

import streamlit as st
from services import ai_service, user_service
from services.recommender import engine
from components.cards import personalise_toggle
from utils.helpers import get_user_id, init_chat_history


SUGGESTIONS = [
    '🎬 Something like Inception but lighter',
    '📺 Best binge-worthy shows right now',
    '😱 Scary thrillers to watch tonight',
    '🏆 Award winning dramas',
    '🚀 Mind-bending sci-fi',
    '😂 Comedy shows for the whole family',
]


def show() -> None:
    st.markdown('## 💬 AI Chat')
    st.markdown('Ask anything — your taste profile is applied automatically when personalisation is ON.')

    user_id = get_user_id()
    profile = user_service.get_full_profile(user_id)

    # Personalise toggle
    is_personalised = personalise_toggle('chat', profile)

    # Suggestion chips
    st.markdown('**Quick suggestions:**')
    cols = st.columns(3)
    for i, suggestion in enumerate(SUGGESTIONS):
        with cols[i % 3]:
            if st.button(suggestion, key='chip_' + str(i), use_container_width=True):
                st.session_state['chat_input_prefill'] = suggestion.split(' ', 1)[1]
                st.rerun()

    st.divider()

    # Chat history display
    chat_history = init_chat_history('chat_history')

    for role, message in chat_history:
        with st.chat_message(role):
            st.markdown(message)

    # Input
    prefill = st.session_state.pop('chat_input_prefill', '')

    user_input = st.chat_input(
        'Ask anything — mood, genre, "something like Breaking Bad"...',
    )

    # Use prefill if set from suggestion chip
    if prefill and not user_input:
        user_input = prefill

    if user_input:
        # Show user message
        with st.chat_message('user'):
            st.markdown(user_input)
        chat_history.append(('user', user_input))

        # Generate AI response
        with st.chat_message('assistant'):
            with st.spinner('🤖 Thinking...'):
                dataset_ctx = engine.get_dataset_context(300)
                profile_ctx = user_service.get_profile_context(user_id) if is_personalised else ''
                response    = ai_service.chat_recommend(
                    user_message  = user_input,
                    dataset_ctx   = dataset_ctx,
                    chat_history  = chat_history[:-1],
                    profile_ctx   = profile_ctx,
                )
            st.markdown(response)

        chat_history.append(('assistant', response))
        st.session_state['chat_history'] = chat_history

    # Clear chat button
    if chat_history:
        if st.button('🗑️ Clear conversation', type='secondary'):
            st.session_state['chat_history'] = []
            st.rerun()
