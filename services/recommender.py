# ══════════════════════════════════════════════════════════════
# services/recommender.py
# TF-IDF recommendation engine — replaces Cell 7 from Colab
# Loaded once at startup, reused for all recommendations
# ══════════════════════════════════════════════════════════════

import random
import logging
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from config.settings import (
    TFIDF_MAX_FEATURES, TFIDF_NGRAM_RANGE,
    TFIDF_STOP_WORDS, GENRE_ID_MAP, MIN_VOTE_COUNT
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# SECTION 1 — ENGINE CLASS
# Holds the DataFrame, TF-IDF matrix and similarity matrix
# ─────────────────────────────────────────────────────────────
class RecommendationEngine:
    """
    TF-IDF based content recommendation engine.
    Call build() once with your dataset, then use get_* methods.
    """

    def __init__(self):
        self.df         = None
        self.tfidf      = None
        self.matrix     = None
        self.sim        = None
        self.indices    = None
        self.all_titles = []
        self.all_genres = []
        self.is_ready   = False

    def build(self, rows: list) -> bool:
        """
        Builds the engine from a list of row dicts.
        Call this once on app startup with data from build_dataset().

        Returns: True on success
        """
        try:
            self.df = pd.DataFrame(rows)

            if self.df.empty:
                logger.error('Cannot build engine — empty dataset')
                return False

            # Ensure required columns exist
            for col in ['title', 'media', 'overview', 'genres_str', 'rating', 'year', 'tags']:
                if col not in self.df.columns:
                    self.df[col] = ''

            # Clean up
            self.df['rating']  = pd.to_numeric(self.df['rating'],  errors='coerce').fillna(0)
            self.df['year']    = self.df['year'].astype(str)
            self.df['tags']    = self.df['tags'].fillna('').astype(str)

            # Build TF-IDF matrix
            self.tfidf = TfidfVectorizer(
                max_features = TFIDF_MAX_FEATURES,
                ngram_range  = TFIDF_NGRAM_RANGE,
                stop_words   = TFIDF_STOP_WORDS,
            )
            self.matrix = self.tfidf.fit_transform(self.df['tags'])
            self.sim    = cosine_similarity(self.matrix, self.matrix)

            # Title → index lookup
            self.indices = pd.Series(
                self.df.index,
                index=self.df['title'].str.lower()
            ).drop_duplicates()

            # Useful lists for dropdowns
            self.all_titles = sorted(self.df['title'].unique().tolist())
            self.all_genres = sorted(set(
                g for gl in self.df['genres_list'] if isinstance(gl, list)
                for g in gl if g
            ))

            self.is_ready = True
            logger.info('Recommendation engine ready: %d titles, %d genres',
                        len(self.df), len(self.all_genres))
            return True

        except Exception as e:
            logger.error('Failed to build recommendation engine: %s', str(e))
            return False


    # ─────────────────────────────────────────────────────────
    # SECTION 2 — RECOMMENDATION METHODS
    # ─────────────────────────────────────────────────────────

    def get_by_title(self, title: str, top_n: int = 10,
                     min_rating: float = 0,
                     genre_filter: str = 'All',
                     media_filter: str = 'All',
                     year_from: int = 1900,
                     year_to: int = 2026) -> pd.DataFrame:
        """
        TF-IDF similarity recommendations based on a seed title.
        Replaces get_recs_by_title() from Colab Cell 8.
        """
        if not self.is_ready:
            return pd.DataFrame()

        title_lower = title.lower().strip()
        if title_lower not in self.indices:
            # Try partial match
            matches = [t for t in self.indices.index if title_lower in t]
            if not matches:
                return pd.DataFrame()
            title_lower = matches[0]

        idx        = self.indices[title_lower]
        sim_scores = list(enumerate(self.sim[idx]))
        sim_scores = sorted(sim_scores, key=lambda x: x[1], reverse=True)[1:]

        results = []
        for i, score in sim_scores:
            row = self.df.iloc[i].to_dict()
            row['similarity'] = round(score * 100, 1)
            results.append(row)

        return self._apply_filters(
            pd.DataFrame(results), min_rating, genre_filter,
            media_filter, year_from, year_to, top_n
        )


    def get_by_genre(self, genre: str, top_n: int = 10,
                     min_rating: float = 6.0,
                     sort_by: str = 'rating',
                     media_filter: str = 'All',
                     year_from: int = 1990,
                     year_to: int = 2026) -> pd.DataFrame:
        """
        Returns titles for a specific genre with variety.
        Each call shuffles within the top pool for fresh results.
        """
        if not self.is_ready:
            return pd.DataFrame()

        filtered = self.df[
            self.df['genres_list'].apply(
                lambda gl: isinstance(gl, list) and genre in gl
            )
        ].copy()

        filtered = self._apply_filters(
            filtered, min_rating, 'All', media_filter, year_from, year_to, top_n * 4
        )

        if filtered.empty:
            return pd.DataFrame()

        if sort_by == 'popularity':
            filtered = filtered.sort_values('popularity', ascending=False)
        else:
            filtered = filtered.sort_values('rating', ascending=False)

        # Shuffle within top pool for variety
        top_pool = filtered.head(top_n * 3)
        return top_pool.sample(frac=1).head(top_n).reset_index(drop=True)


    def get_personalised(self, liked_genres: dict, disliked_genres: dict,
                         liked_titles: list, watched_titles: list,
                         top_n: int = 10, min_rating: float = 6.0,
                         year_from: int = 1990, year_to: int = 2026,
                         media_filter: str = 'All') -> pd.DataFrame:
        """
        Profile-based personalised recommendations.
        Uses liked genres to boost and disliked genres to penalise.
        Excludes already-watched titles.
        """
        if not self.is_ready or not liked_genres:
            return pd.DataFrame()

        df = self.df.copy()

        # Exclude watched
        if watched_titles:
            wl_lower = [t.lower() for t in watched_titles]
            df = df[~df['title'].str.lower().isin(wl_lower)]

        # Exclude already liked (already seen it, presumably)
        if liked_titles:
            ll_lower = [t.lower() for t in liked_titles]
            df = df[~df['title'].str.lower().isin(ll_lower)]

        # Apply basic filters
        df = self._apply_filters(df, min_rating, 'All', media_filter, year_from, year_to, top_n * 5)

        if df.empty:
            return pd.DataFrame()

        # Score based on profile
        def profile_score(row):
            score = row['rating'] / 10
            for genre in (row['genres_list'] if isinstance(row['genres_list'], list) else []):
                score += 0.15 * liked_genres.get(genre, 0)
                score -= 0.20 * disliked_genres.get(genre, 0)
            return score

        df['profile_score'] = df.apply(profile_score, axis=1)

        # Shuffle within top pool for variety
        top_pool = df.sort_values('profile_score', ascending=False).head(top_n * 3)
        return top_pool.sample(frac=1).head(top_n).reset_index(drop=True)


    def get_dataset_context(self, top_n: int = 300) -> str:
        """
        Returns a string summary of the top N titles for AI prompts.
        Used in: chat_recommend()
        """
        if not self.is_ready:
            return 'Dataset not available.'
        return (
            self.df[['title', 'media', 'genres_str', 'year', 'rating']]
            .sort_values('rating', ascending=False)
            .head(top_n)
            .to_string(index=False)
        )


    # ─────────────────────────────────────────────────────────
    # SECTION 3 — FILTER HELPER
    # ─────────────────────────────────────────────────────────
    def _apply_filters(self, df: pd.DataFrame, min_rating: float,
                       genre_filter: str, media_filter: str,
                       year_from: int, year_to: int,
                       top_n: int) -> pd.DataFrame:
        """Applies common filters to any DataFrame slice."""
        if df.empty:
            return df

        # Rating
        if min_rating > 0:
            df = df[df['rating'] >= min_rating]

        # Genre
        if genre_filter and genre_filter != 'All':
            df = df[df['genres_list'].apply(
                lambda gl: isinstance(gl, list) and genre_filter in gl
            )]

        # Media type
        if media_filter == '🎬 Movies':
            df = df[df['media'] == 'movie']
        elif media_filter == '📺 Shows':
            df = df[df['media'] == 'tv']

        # Year range
        def year_ok(y):
            try:
                return year_from <= int(y) <= year_to
            except (ValueError, TypeError):
                return False
        df = df[df['year'].apply(year_ok)]

        return df.head(top_n)


# ─────────────────────────────────────────────────────────────
# SECTION 4 — SINGLETON INSTANCE
# Import this in page files — engine is shared across requests
# ─────────────────────────────────────────────────────────────
engine = RecommendationEngine()


def init_engine(rows: list) -> bool:
    """
    Initialises the global engine with dataset rows.
    Call this once in app.py on startup.
    """
    return engine.build(rows)


def is_engine_ready() -> bool:
    return engine.is_ready
