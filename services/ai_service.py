# ══════════════════════════════════════════════════════════════
# services/ai_service.py — GROQ VERSION
# Switched from Gemini to Groq (Llama 3.3 70B)
# Free tier: 14,400 requests/day, 30 req/min
# All prompt functions identical — only API call changed
# ══════════════════════════════════════════════════════════════

import os
import time
import logging
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────
# SECTION 1 — CONFIG
# ─────────────────────────────────────────────────────────────
GROQ_API_KEY = os.getenv('GROQ_API_KEY', '')
GROQ_MODEL   = os.getenv('GROQ_MODEL', 'llama-3.3-70b-versatile')

# Fallback model chain — if primary hits rate limit
MODEL_CHAIN = [
    'llama-3.3-70b-versatile',
    'llama-3.1-70b-versatile',
    'llama3-70b-8192',
    'mixtral-8x7b-32768',
    'gemma2-9b-it',
]

_client = None


# ─────────────────────────────────────────────────────────────
# SECTION 2 — CLIENT
# ─────────────────────────────────────────────────────────────
def get_client() -> Groq:
    global _client
    if _client is None:
        if not GROQ_API_KEY:
            logger.error('GROQ_API_KEY missing in .env')
            return None
        _client = Groq(api_key=GROQ_API_KEY)
        logger.info('Groq client initialised — model: %s', GROQ_MODEL)
    return _client


# ─────────────────────────────────────────────────────────────
# SECTION 3 — CORE ASK FUNCTION
# Retries with backoff on rate limit (429)
# ─────────────────────────────────────────────────────────────
def ask_ai(prompt: str, temperature: float = 0.7,
           max_retries: int = 3, base_wait: float = 3.0) -> str:
    """
    Sends a prompt to Groq and returns the text response.
    Auto-retries on rate limit with exponential backoff.
    Drop-in replacement for the old Gemini ask_ai().
    """
    client = get_client()
    if not client:
        return 'AI unavailable — add GROQ_API_KEY to your .env file.'

    # Build model chain starting with configured model
    chain = [GROQ_MODEL] + [m for m in MODEL_CHAIN if m != GROQ_MODEL]

    for model in chain[:2]:  # Try top 2 models before giving up
        for attempt in range(max_retries):
            try:
                response = client.chat.completions.create(
                    model    = model,
                    messages = [{'role': 'user', 'content': prompt}],
                    temperature      = min(temperature, 1.0),
                    max_tokens       = 2048,
                    top_p            = 1,
                    stream           = False,
                )
                text = response.choices[0].message.content
                if text:
                    return text.strip()
                return 'AI returned an empty response. Please try again.'

            except Exception as e:
                err = str(e)
                logger.warning('Groq attempt %d/%d — model %s — error: %s',
                               attempt + 1, max_retries, model, err[:80])

                if '429' in err or 'rate_limit' in err.lower() or 'rate limit' in err.lower():
                    if attempt < max_retries - 1:
                        wait = base_wait * (2 ** attempt)  # 3s, 6s, 12s
                        logger.info('Rate limited — waiting %.0fs', wait)
                        time.sleep(wait)
                        continue
                    else:
                        break  # Try next model in chain

                elif '401' in err or 'invalid_api_key' in err.lower():
                    return 'AI auth failed — check your GROQ_API_KEY in .env'

                elif '503' in err or 'unavailable' in err.lower():
                    time.sleep(2)
                    continue

                else:
                    logger.error('Groq error: %s', err)
                    return _fallback_response(err)

    return 'AI rate limit reached — please wait a moment and try again.'


def _fallback_response(error: str) -> str:
    err = error.lower()
    if '429' in err or 'rate' in err:
        return 'AI rate limit reached — please wait a moment and try again.'
    if '401' in err or 'api_key' in err or 'invalid' in err:
        return 'AI auth failed — check GROQ_API_KEY in .env'
    if '503' in err or 'unavailable' in err:
        return 'AI service temporarily unavailable — please try again.'
    return 'AI error: ' + error[:120]


# ─────────────────────────────────────────────────────────────
# SECTION 4 — DEBUG
# Run: python3 -c "from services.ai_service import debug_ai; debug_ai()"
# ─────────────────────────────────────────────────────────────
def debug_ai():
    print('\n=== Groq AI Debug ===')
    print('Key set:    ', bool(GROQ_API_KEY))
    print('Key prefix: ', GROQ_API_KEY[:8] + '...' if GROQ_API_KEY else 'MISSING')
    print('Model:      ', GROQ_MODEL)
    print()
    print('Sending test prompt...')
    result = ask_ai('Recommend one great thriller movie in one sentence.')
    print('Response:', result)
    if 'unavailable' in result.lower() or 'error' in result.lower() or 'failed' in result.lower():
        print('FAIL — AI not working')
    else:
        print('PASS — Groq AI working!')
    print('=====================\n')


# ─────────────────────────────────────────────────────────────
# SECTION 5 — ALL PROMPT FUNCTIONS
# Identical to before — nothing changed here
# ─────────────────────────────────────────────────────────────

def explain_recommendations(seed_title: str, matches: list, profile_ctx: str = '') -> str:
    titles_str = '\n'.join(
        str(i+1) + '. ' + m.get('title','') + ' (' + str(m.get('year','')) + ') — ' + str(m.get('genres_str',''))
        for i, m in enumerate(matches[:3])
    )
    return ask_ai(
        'User liked "' + seed_title + '". Recommended:\n' + titles_str
        + '\n\nIn 3 bullet points WHY each suits this user. 2 sentences each.'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.6
    )


def chat_recommend(user_message: str, dataset_ctx: str,
                   chat_history: list, profile_ctx: str = '') -> str:
    history_str = '\n'.join(
        r.upper() + ': ' + m for r, m in chat_history[-4:]
    ) if chat_history else 'None'
    return ask_ai(
        'You are a movie and TV show recommendation assistant.\n'
        'Dataset (top rated titles):\n' + dataset_ctx
        + ('\n\nUser taste profile:\n' + profile_ctx if profile_ctx else '')
        + '\n\nConversation:\n' + history_str
        + '\n\nUser: ' + user_message
        + '\n\nIMPORTANT: Reply ONLY with a numbered list — no intro sentence.\n'
        'Format: 1. **Title** (Year) | Movie/Show | Genre | ⭐Rating — Why: [1-2 sentence reason]\n'
        'Give 5-6 recommendations then ask ONE short follow-up question.',
        temperature=0.7
    )


def movie_summary(title: str, year: str, rating: float, genres: list,
                  overview: str, cast: list, director: str, profile_ctx: str = '') -> str:
    return ask_ai(
        'Write a compelling summary for "' + title + '" (' + year + ').\n'
        'Rating=' + str(rating) + '/10 | Genre=' + ', '.join(genres)
        + ' | Director=' + (director or 'Unknown')
        + ' | Cast=' + ', '.join(cast[:4]) + '\n'
        'Overview: ' + overview + '\n\n'
        'Structure:\n'
        '1. What makes it unique and worth watching (2-3 sentences)\n'
        '2. Who will love it most (1 sentence)\n'
        '3. Tone, pacing and themes (2 sentences)\n'
        '4. Why it stands out in its genre (1 sentence)\n'
        '5. Verdict — should this user watch it? (1 sentence)'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.7
    )


def mood_note(mood: str, genres: list, profile_ctx: str = '') -> str:
    return ask_ai(
        'In 2 fun warm sentences: why are '
        + ', '.join(genres)
        + ' movies the perfect choice for someone feeling "' + mood + '"?'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.9
    )


def trending_pick(titles: list, profile_ctx: str = '') -> str:
    titles_str = ', '.join(t.get('title', '') for t in titles[:5])
    return ask_ai(
        'From these trending titles: ' + titles_str
        + '\nWhich ONE would this user enjoy most? 2 personalised sentences.'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.7
    )


def collection_overview(collection_name: str, titles: list, profile_ctx: str = '') -> str:
    return ask_ai(
        '3 sentence overview of the "' + collection_name + '" series ('
        + ', '.join(titles[:6]) + '). '
        'Then 1 sentence: best entry point or watch order tip for this user.'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.7
    )


def hidden_gem_pick(titles: list, profile_ctx: str = '') -> str:
    titles_str = '\n'.join(
        t.get('title','') + ' (' + str(t.get('year','')) + ') ⭐' + str(t.get('rating',''))
        for t in titles[:5]
    )
    return ask_ai(
        'From these hidden gems:\n' + titles_str
        + '\nWhich ONE would this user love most? '
        '2 enthusiastic sentences on why it is a gem and why this user should watch it.'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.8
    )


def watch_plan(nights: int, selected_genres: list, vibe: str,
               media_type: str, year_from: int, year_to: int,
               titles_pool: str, profile_ctx: str = '') -> str:
    return ask_ai(
        'Build a ' + str(nights) + '-night watch plan.\n'
        'Genres=' + ', '.join(selected_genres)
        + ' | Type=' + media_type
        + ' | Years=' + str(year_from) + '-' + str(year_to)
        + ' | Vibe=' + vibe + '\n'
        'Available titles:\n' + titles_pool + '\n\n'
        'For each night:\n'
        '- A themed night title (e.g. "Night 1: Edge of Your Seat")\n'
        '- One title: name, year, rating, Movie or Show\n'
        '- One sentence on why it fits that night\n\n'
        'Vary between movies and shows. Build momentum. Skip already-watched titles.'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.8
    )


def taste_profile_summary(liked: list, disliked: list, watched: list) -> str:
    return ask_ai(
        'Based on this taste profile, write ONE punchy sentence describing this person as a film fan. Be specific and fun.\n\n'
        'Liked: ' + ', '.join(liked[-8:]) + '\n'
        'Disliked: ' + ', '.join(disliked[-4:]) + '\n'
        'Total watched: ' + str(len(watched)),
        temperature=0.9
    )


def taste_profile_bullets(liked: list, disliked: list) -> str:
    return ask_ai(
        'Liked titles: ' + ', '.join(liked[-8:]) + '\n'
        'Disliked titles: ' + ', '.join(disliked[-4:]) + '\n\n'
        'In exactly 3 bullet points:\n'
        '1. What genres and themes this person loves\n'
        '2. What they clearly avoid\n'
        '3. Three specific titles they should watch next',
        temperature=0.7
    )


def about_person(name: str, profile_ctx: str = '') -> str:
    return ask_ai(
        'In 2 enthusiastic sentences: what makes ' + name
        + ' unique as a filmmaker or actor, and which of their works would best suit this user.'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.8
    )


def award_intro(award_name: str, profile_ctx: str = '') -> str:
    return ask_ai(
        'In 2 sentences: what makes ' + award_name + ' winners special, '
        'and which specific winner would this user most enjoy?'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.7
    )


def watchlist_suggestions(watchlist: list, profile_ctx: str = '') -> str:
    return ask_ai(
        'My watchlist: ' + ', '.join(watchlist[-8:]) + '\n\n'
        'Recommend 5 more movies or shows I would love. '
        'For each: title, year, and specifically why it matches my taste.'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.8
    )
