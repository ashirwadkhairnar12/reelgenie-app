# ══════════════════════════════════════════════════════════════
# database/models.py
# Table definitions — run once on fresh EC2 or RDS setup
# Run with: python -m database.models
# ══════════════════════════════════════════════════════════════

import logging
from database.connection import execute_query, check_connection

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# SECTION 1 — TABLE DEFINITIONS
# Each table is a separate string constant.
# To change a table: add a migration in SECTION 3, don't modify here.
# ─────────────────────────────────────────────────────────────

# Table 1: Users — authentication and account info
CREATE_USERS = """
CREATE TABLE IF NOT EXISTS users (
    id            INT           NOT NULL AUTO_INCREMENT,
    username      VARCHAR(50)   NOT NULL UNIQUE,
    email         VARCHAR(255)  NOT NULL UNIQUE,
    password_hash VARCHAR(255)  NOT NULL,
    region        VARCHAR(5)    NOT NULL DEFAULT 'IN',
    created_at    DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_login    DATETIME      NULL,
    is_active     TINYINT(1)   NOT NULL DEFAULT 1,

    PRIMARY KEY (id),
    INDEX idx_email    (email),
    INDEX idx_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
"""


# Table 2: User stats — liked, disliked, watched titles
CREATE_USER_STATS = """
CREATE TABLE IF NOT EXISTS user_stats (
    id         INT          NOT NULL AUTO_INCREMENT,
    user_id    INT          NOT NULL,
    action     ENUM('liked','disliked','watched') NOT NULL,
    title      VARCHAR(500) NOT NULL,
    tmdb_id    INT          NULL,
    media_type VARCHAR(10)  NULL DEFAULT 'movie',
    created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    UNIQUE KEY uq_user_action_title (user_id, action, title),
    INDEX idx_user_id  (user_id),
    INDEX idx_action   (action),
    INDEX idx_tmdb_id  (tmdb_id),

    CONSTRAINT fk_stats_user
        FOREIGN KEY (user_id)
        REFERENCES users (id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
"""


# Table 3: Watchlist — saved titles per user
CREATE_WATCHLIST = """
CREATE TABLE IF NOT EXISTS user_watchlist (
    id         INT          NOT NULL AUTO_INCREMENT,
    user_id    INT          NOT NULL,
    title      VARCHAR(500) NOT NULL,
    tmdb_id    INT          NULL,
    media_type VARCHAR(10)  NULL DEFAULT 'movie',
    added_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    UNIQUE KEY uq_user_title (user_id, title),
    INDEX idx_user_id (user_id),

    CONSTRAINT fk_watchlist_user
        FOREIGN KEY (user_id)
        REFERENCES users (id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
"""


# Table 4: User taste profile — computed from likes/dislikes
CREATE_USER_PROFILE = """
CREATE TABLE IF NOT EXISTS user_profile (
    id                  INT           NOT NULL AUTO_INCREMENT,
    user_id             INT           NOT NULL UNIQUE,
    liked_genres        JSON          NULL,
    disliked_genres     JSON          NULL,
    top_liked_genres    JSON          NULL,
    top_disliked_genres JSON          NULL,
    preferred_media     VARCHAR(10)   NOT NULL DEFAULT 'both',
    preferred_year_from INT           NOT NULL DEFAULT 1990,
    preferred_year_to   INT           NOT NULL DEFAULT 2026,
    avg_rating_pref     DECIMAL(3,1)  NOT NULL DEFAULT 6.0,
    taste_summary       TEXT          NULL,
    total_liked         INT           NOT NULL DEFAULT 0,
    total_disliked      INT           NOT NULL DEFAULT 0,
    total_watched       INT           NOT NULL DEFAULT 0,
    last_updated        DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP
                        ON UPDATE CURRENT_TIMESTAMP,

    PRIMARY KEY (id),
    INDEX idx_user_id (user_id),

    CONSTRAINT fk_profile_user
        FOREIGN KEY (user_id)
        REFERENCES users (id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
"""


# Table 5: TMDB response cache — reduces API calls
CREATE_TMDB_CACHE = """
CREATE TABLE IF NOT EXISTS tmdb_cache (
    id          INT          NOT NULL AUTO_INCREMENT,
    cache_key   VARCHAR(500) NOT NULL UNIQUE,
    response    LONGTEXT     NOT NULL,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at  DATETIME     NOT NULL,

    PRIMARY KEY (id),
    INDEX idx_cache_key  (cache_key),
    INDEX idx_expires_at (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
"""


# All tables in creation order (respects foreign keys)
ALL_TABLES = [
    ('users',           CREATE_USERS),
    ('user_stats',      CREATE_USER_STATS),
    ('user_watchlist',  CREATE_WATCHLIST),
    ('user_profile',    CREATE_USER_PROFILE),
    ('tmdb_cache',      CREATE_TMDB_CACHE),
]


# ─────────────────────────────────────────────────────────────
# SECTION 2 — MIGRATION RUNNER
# Creates all tables if they don't exist.
# Safe to run multiple times — IF NOT EXISTS prevents duplicates.
# ─────────────────────────────────────────────────────────────
def run_migrations() -> dict:
    """
    Creates all tables on a fresh database.
    Returns: {'ok': True/False, 'created': [table names], 'errors': []}
    """
    result = {'ok': True, 'created': [], 'errors': []}

    # Check DB connection first
    health = check_connection()
    if not health['ok']:
        return {
            'ok':     False,
            'created': [],
            'errors': ['DB connection failed: ' + health['message']],
        }

    logger.info('Running migrations on %s @ %s', health['db'], health['host'])

    for table_name, create_sql in ALL_TABLES:
        try:
            execute_query(create_sql)
            result['created'].append(table_name)
            logger.info('Table ready: %s', table_name)
        except Exception as e:
            msg = 'Failed to create table ' + table_name + ': ' + str(e)
            result['errors'].append(msg)
            result['ok'] = False
            logger.error(msg)

    return result


# ─────────────────────────────────────────────────────────────
# SECTION 3 — DROP ALL (dev only — destructive!)
# Use only in development to reset the database.
# Never call this in production.
# ─────────────────────────────────────────────────────────────
def drop_all_tables(confirm: str = '') -> bool:
    """
    Drops all tables. DESTRUCTIVE — dev use only.
    Must pass confirm='YES_DELETE_EVERYTHING' to execute.
    """
    if confirm != 'YES_DELETE_EVERYTHING':
        logger.warning('drop_all_tables called without confirmation — aborted.')
        return False

    from config.settings import APP_ENV
    if APP_ENV == 'production':
        logger.error('drop_all_tables is disabled in production.')
        return False

    # Drop in reverse order to respect foreign keys
    tables_reversed = [t[0] for t in reversed(ALL_TABLES)]
    try:
        execute_query('SET FOREIGN_KEY_CHECKS = 0')
        for table in tables_reversed:
            execute_query('DROP TABLE IF EXISTS ' + table)
            logger.info('Dropped table: %s', table)
        execute_query('SET FOREIGN_KEY_CHECKS = 1')
        return True
    except Exception as e:
        logger.error('drop_all_tables failed: %s', str(e))
        return False


# ─────────────────────────────────────────────────────────────
# CLI RUNNER
# Run directly: python -m database.models
# ─────────────────────────────────────────────────────────────
if __name__ == '__main__':
    import sys

    logging.basicConfig(
        level   = logging.INFO,
        format  = '%(asctime)s [%(levelname)s] %(name)s — %(message)s',
        datefmt = '%Y-%m-%d %H:%M:%S',
    )

    print('\n🎬 ReelGenie — Database Migration\n' + '='*40)

    result = run_migrations()

    if result['ok']:
        print('\n✅ All tables created successfully:')
        for t in result['created']:
            print('   ✓ ' + t)
        print('\nDatabase is ready!\n')
    else:
        print('\n❌ Migration failed:')
        for err in result['errors']:
            print('   ✗ ' + err)
        print()
        sys.exit(1)

