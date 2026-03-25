# ══════════════════════════════════════════════════════════════
# services/ai_service.py — FINAL
# ✅ chat_recommend: seed_context resolves actual show/movie
# ✅ Never recommends watched or already-recommended titles
# ✅ All AI prompts are precise and non-repetitive
# ══════════════════════════════════════════════════════════════

import os
import time
import logging
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

GROQ_API_KEY = os.getenv('GROQ_API_KEY', '')
GROQ_MODEL   = os.getenv('GROQ_MODEL', 'llama-3.3-70b-versatile')

MODEL_CHAIN = [
    'llama-3.3-70b-versatile',
    'llama3-70b-8192',
    'mixtral-8x7b-32768',
    'gemma2-9b-it',
]

_client = None


def get_client() -> Groq:
    global _client
    if _client is None:
        if not GROQ_API_KEY:
            logger.error('GROQ_API_KEY missing in .env')
            return None
        _client = Groq(api_key=GROQ_API_KEY)
        logger.info('Groq client initialised — model: %s', GROQ_MODEL)
    return _client


def ask_ai(prompt: str, temperature: float = 0.7,
           max_retries: int = 3, base_wait: float = 3.0) -> str:
    client = get_client()
    if not client:
        return 'AI unavailable — add GROQ_API_KEY to your .env file.'

    chain = [GROQ_MODEL] + [m for m in MODEL_CHAIN if m != GROQ_MODEL]

    for model in chain[:2]:
        for attempt in range(max_retries):
            try:
                response = client.chat.completions.create(
                    model       = model,
                    messages    = [{'role': 'user', 'content': prompt}],
                    temperature = min(temperature, 1.0),
                    max_tokens  = 2048,
                    top_p       = 1,
                    stream      = False,
                )
                text = response.choices[0].message.content
                if text:
                    return text.strip()
                return 'AI returned an empty response. Please try again.'
            except Exception as e:
                err = str(e)
                logger.warning('Groq attempt %d model %s: %s', attempt+1, model, err[:80])
                if '429' in err or 'rate_limit' in err.lower():
                    if attempt < max_retries - 1:
                        time.sleep(base_wait * (2 ** attempt))
                        continue
                    else:
                        break
                elif '401' in err or 'invalid_api_key' in err.lower():
                    return 'AI auth failed — check your GROQ_API_KEY in .env'
                else:
                    return _fallback_response(err)

    return 'AI rate limit reached — please wait a moment and try again.'


def _fallback_response(error: str) -> str:
    err = error.lower()
    if '429' in err or 'rate' in err:
        return 'AI rate limit reached — please wait a moment and try again.'
    if '401' in err or 'api_key' in err:
        return 'AI auth failed — check GROQ_API_KEY in .env'
    return 'AI error: ' + error[:120]


def debug_ai():
    print('\n=== Groq AI Debug ===')
    print('Key set:    ', bool(GROQ_API_KEY))
    print('Key prefix: ', GROQ_API_KEY[:8] + '...' if GROQ_API_KEY else 'MISSING')
    print('Model:      ', GROQ_MODEL)
    result = ask_ai('Recommend one great thriller in one sentence.')
    print('Response:', result)
    print('=====================\n')


# ─────────────────────────────────────────────────────────────
# CHAT RECOMMEND — FULLY FIXED
# seed_context: resolved show/movie info for similarity queries
# ─────────────────────────────────────────────────────────────
def chat_recommend(user_message: str, dataset_ctx: str,
                   chat_history: list, profile_ctx: str = '',
                   watched_titles: list = None,
                   already_recommended: list = None,
                   seed_context: str = '') -> str:

    watched_titles      = watched_titles      or []
    already_recommended = already_recommended or []

    history_str = '\n'.join(
        r.upper() + ': ' + m for r, m in chat_history[-6:]
    ) if chat_history else 'None'

    # Build exclusion blocks
    exclude_watched = ''
    if watched_titles:
        exclude_watched = (
            '\n\nUSER HAS ALREADY WATCHED THESE — NEVER RECOMMEND THEM:\n'
            + ', '.join(watched_titles)
        )

    exclude_recommended = ''
    if already_recommended:
        exclude_recommended = (
            '\n\nALREADY RECOMMENDED THIS SESSION — DO NOT REPEAT:\n'
            + ', '.join(already_recommended[:30])
        )

    # Seed context — resolved show/movie for similarity queries
    seed_block = ''
    if seed_context:
        seed_block = (
            '\n\nUSER IS ASKING FOR RECOMMENDATIONS SIMILAR TO THIS SPECIFIC TITLE:\n'
            + seed_context
            + '\nBase your recommendations on the GENRE, TONE, THEMES and STYLE of '
            'this specific title. Do NOT recommend the title itself.'
        )

    prompt = (
        'You are an expert movie and TV show recommendation assistant.\n\n'
        'Dataset of available titles:\n' + dataset_ctx
        + (('\n\nUser taste profile:\n' + profile_ctx) if profile_ctx else '')
        + exclude_watched
        + exclude_recommended
        + seed_block
        + '\n\nConversation history:\n' + history_str
        + '\n\nUser message: ' + user_message
        + '\n\n'
        'RULES — follow all strictly:\n'
        '1. NEVER recommend titles from the already-watched list\n'
        '2. NEVER repeat titles from the already-recommended list\n'
        '3. If user asks for something "like X" — match the GENRE, TONE and THEMES of X exactly\n'
        '4. Give DIVERSE recommendations — vary genres, years, countries, styles\n'
        '5. Start DIRECTLY with the numbered list — zero intro text\n'
        '6. Format each line EXACTLY as:\n'
        '   N. **Title** (Year) | Movie/Show | Genre | ⭐Rating — Why: [2 sentences specific to why this matches]\n'
        '7. Give exactly 6 recommendations\n'
        '8. End with ONE short follow-up question\n'
    )

    return ask_ai(prompt, temperature=0.85)


# ─────────────────────────────────────────────────────────────
# ALL OTHER PROMPT FUNCTIONS
# ─────────────────────────────────────────────────────────────

def explain_recommendations(seed_title: str, matches: list, profile_ctx: str = '') -> str:
    titles_str = '\n'.join(
        str(i+1) + '. ' + m.get('title','') + ' (' + str(m.get('year','')) + ') — ' + str(m.get('genres_str',''))
        for i, m in enumerate(matches[:3])
    )
    return ask_ai(
        'User liked "' + seed_title + '". These were recommended:\n' + titles_str
        + '\n\nIn 3 bullet points explain WHY each suits this user specifically. '
        '2 sentences per bullet. Be concrete about genre, tone and themes.'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.6
    )


def movie_summary(title: str, year: str, rating: float, genres: list,
                  overview: str, cast: list, director: str, profile_ctx: str = '') -> str:
    return ask_ai(
        'Write a compelling summary for "' + title + '" (' + year + ').\n'
        'Rating=' + str(rating) + '/10 | Genre=' + ', '.join(genres)
        + ' | Director=' + (director or 'Unknown')
        + ' | Cast=' + ', '.join(cast[:4]) + '\n'
        'Overview: ' + overview + '\n\n'
        'Structure your response as:\n'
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
        'In exactly 2 fun warm sentences: why are '
        + ', '.join(genres)
        + ' movies/shows the perfect choice for someone feeling "' + mood + '"?'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.9
    )


def trending_pick(titles: list, profile_ctx: str = '') -> str:
    titles_str = ', '.join(t.get('title', '') for t in titles[:5])
    return ask_ai(
        'From these trending titles: ' + titles_str
        + '\nWhich ONE would this user enjoy most? Give 2 personalised sentences explaining why.'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.7
    )


def collection_overview(collection_name: str, titles: list, profile_ctx: str = '') -> str:
    return ask_ai(
        'Give a 3 sentence overview of the "' + collection_name + '" series ('
        + ', '.join(titles[:6]) + '). '
        'Then 1 sentence: the best entry point or watch order tip for this user.'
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
        '2 enthusiastic sentences on why it is a gem and why this specific user should watch it.'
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
        'For each night provide:\n'
        '- A themed night title (e.g. "Night 1: Edge of Your Seat")\n'
        '- One title: name, year, rating, Movie or Show\n'
        '- One sentence on why it fits that night\n\n'
        'Rules: vary movies and shows, build momentum, never repeat a title.'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.8
    )


def taste_profile_summary(liked: list, disliked: list, watched: list) -> str:
    return ask_ai(
        'Based on this taste profile, write ONE punchy sentence describing '
        'this person as a film fan. Be specific and fun.\n\n'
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
        '3. Three specific titles they should watch next (not from the liked list)',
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
        'and which specific winner would this user most enjoy and why?'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.7
    )


def watchlist_suggestions(watchlist: list, profile_ctx: str = '') -> str:
    return ask_ai(
        'My watchlist: ' + ', '.join(watchlist[-8:]) + '\n\n'
        'Recommend 5 movies or shows I would love based on this watchlist. '
        'For each: title, year, and 1 specific sentence on why it matches my taste.'
        + ('\n\nUser profile:\n' + profile_ctx if profile_ctx else ''),
        temperature=0.8
    )
