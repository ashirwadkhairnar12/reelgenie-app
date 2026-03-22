# ══════════════════════════════════════════════════════════════
# components/auth.py — FIXED
# Login accepts email OR username
# ══════════════════════════════════════════════════════════════

import streamlit as st
from services import user_service
from config.settings import REGIONS


def show_auth_page() -> None:
    st.markdown(
        '<div style="text-align:center;padding:20px 0 10px">'
        '<div style="font-size:36px;font-weight:700;color:#A89EFF">🎬 ReelGenie</div>'
        '<div style="font-size:14px;color:#666;margin-top:6px">'
        'Your personal AI movie and show companion</div>'
        '</div>',
        unsafe_allow_html=True
    )

    _, col, _ = st.columns([1, 2, 1])

    with col:
        tab_login, tab_signup = st.tabs(['🔐 Login', '✨ Sign Up'])

        # ── Login ─────────────────────────────────────────────
        with tab_login:
            st.markdown('#### Welcome back')
            with st.form('login_form'):
                identifier = st.text_input(
                    'Email or Username',
                    placeholder='your@email.com or username',
                )
                password = st.text_input('Password', type='password')
                submit   = st.form_submit_button(
                    'Login', use_container_width=True, type='primary'
                )

            if submit:
                if not identifier or not password:
                    st.error('Please fill in all fields.')
                else:
                    with st.spinner('Logging in...'):
                        result = user_service.login_user(
                            identifier.strip(), password
                        )
                    if result['ok']:
                        st.session_state['user'] = result['user']
                        st.success('Welcome back, ' + result['user']['username'] + '!')
                        st.rerun()
                    else:
                        st.error(result['error'])

        # ── Sign Up ───────────────────────────────────────────
        with tab_signup:
            st.markdown('#### Create your account')
            with st.form('signup_form'):
                username = st.text_input('Username', placeholder='reelgenie_fan')
                email    = st.text_input('Email', placeholder='you@example.com')
                password = st.text_input(
                    'Password', type='password', help='At least 8 characters'
                )
                confirm  = st.text_input('Confirm Password', type='password')
                region   = st.selectbox(
                    'Your Region',
                    options=list(REGIONS.keys()),
                    format_func=lambda r: REGIONS[r]['flag'] + ' ' + REGIONS[r]['label'],
                    index=0
                )
                submit = st.form_submit_button(
                    'Create Account', use_container_width=True, type='primary'
                )

            if submit:
                if not all([username, email, password, confirm]):
                    st.error('Please fill in all fields.')
                elif password != confirm:
                    st.error('Passwords do not match.')
                elif len(password) < 8:
                    st.error('Password must be at least 8 characters.')
                else:
                    with st.spinner('Creating your account...'):
                        result = user_service.register_user(
                            username.strip(), email.strip(), password, region
                        )
                    if result['ok']:
                        st.success('Account created! Please login.')
                    else:
                        st.error(result['error'])
