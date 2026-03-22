# ══════════════════════════════════════════════════════════════
# database/connection.py
# MySQL connection pool — single source of truth for DB access
# To switch to RDS: change DB_HOST in .env only, nothing here
# ══════════════════════════════════════════════════════════════

import mysql.connector
from mysql.connector import pooling
import logging
from config.settings import (
    DB_HOST, DB_PORT, DB_NAME,
    DB_USER, DB_PASSWORD
)

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────
# SECTION 1 — CONNECTION POOL
# Reuses connections instead of opening a new one per query
# Pool size 5 = up to 5 simultaneous DB operations
# ─────────────────────────────────────────────────────────────
_pool = None

def get_pool():
    """
    Returns the connection pool, creating it on first call.
    Singleton pattern — pool is created once, reused everywhere.
    """
    global _pool
    if _pool is None:
        try:
            _pool = pooling.MySQLConnectionPool(
                pool_name    = 'reelgenie_pool',
                pool_size    = 5,
                pool_reset_session = True,
                host         = DB_HOST,
                port         = DB_PORT,
                database     = DB_NAME,
                user         = DB_USER,
                password     = DB_PASSWORD,
                charset      = 'utf8mb4',
                collation    = 'utf8mb4_unicode_ci',
                autocommit   = False,
                connection_timeout = 30,
            )
            logger.info('MySQL connection pool created — host: %s, db: %s', DB_HOST, DB_NAME)
        except Exception as e:
            logger.error('Failed to create MySQL connection pool: %s', str(e))
            raise
    return _pool


# ─────────────────────────────────────────────────────────────
# SECTION 2 — CONNECTION CONTEXT MANAGER
# Use this in all queries:
#   with get_connection() as conn:
#       cursor = conn.cursor(dictionary=True)
#       ...
# ─────────────────────────────────────────────────────────────
class DBConnection:
    """Context manager for safe connection handling."""

    def __init__(self):
        self.conn   = None
        self.cursor = None

    def __enter__(self):
        self.conn = get_pool().get_connection()
        return self.conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            # Something went wrong — rollback
            if self.conn:
                try:
                    self.conn.rollback()
                    logger.warning('Transaction rolled back due to: %s', str(exc_val))
                except Exception:
                    pass
        if self.conn:
            self.conn.close()   # returns connection back to pool


def get_connection():
    """Returns a DBConnection context manager."""
    return DBConnection()


# ─────────────────────────────────────────────────────────────
# SECTION 3 — HEALTH CHECK
# Call this on app startup to verify DB is reachable
# ─────────────────────────────────────────────────────────────
def check_connection() -> dict:
    """
    Tests the DB connection.
    Returns: {'ok': True/False, 'message': str, 'version': str}
    """
    try:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT VERSION()')
            version = cursor.fetchone()[0]
            cursor.execute('SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = %s', (DB_NAME,))
            table_count = cursor.fetchone()[0]
            cursor.close()
            return {
                'ok':      True,
                'message': 'Connected to MySQL successfully',
                'version': version,
                'tables':  table_count,
                'host':    DB_HOST,
                'db':      DB_NAME,
            }
    except Exception as e:
        return {
            'ok':      False,
            'message': 'MySQL connection failed: ' + str(e),
            'version': None,
            'host':    DB_HOST,
            'db':      DB_NAME,
        }


# ─────────────────────────────────────────────────────────────
# SECTION 4 — EXECUTE HELPERS
# Convenience wrappers so query code stays clean
# ─────────────────────────────────────────────────────────────
def execute_query(sql: str, params: tuple = (), fetch: str = 'none') -> any:
    """
    Executes a SQL query and returns results.

    Args:
        sql:    SQL string with %s placeholders
        params: tuple of values
        fetch:  'one' | 'all' | 'none'
                'one'  → returns single row as dict
                'all'  → returns list of dicts
                'none' → returns lastrowid (for INSERT) or None

    Returns depends on fetch param.
    """
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(sql, params)

            if fetch == 'one':
                result = cursor.fetchone()
                conn.commit()
                return result

            elif fetch == 'all':
                result = cursor.fetchall()
                conn.commit()
                return result

            else:
                conn.commit()
                return cursor.lastrowid

        except Exception as e:
            conn.rollback()
            logger.error('Query failed: %s | Params: %s | Error: %s', sql[:100], params, str(e))
            raise
        finally:
            cursor.close()


def execute_many(sql: str, params_list: list) -> int:
    """
    Executes the same SQL for multiple rows.
    Used for bulk inserts.

    Returns: number of rows affected
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.executemany(sql, params_list)
            conn.commit()
            return cursor.rowcount
        except Exception as e:
            conn.rollback()
            logger.error('Bulk query failed: %s | Error: %s', sql[:100], str(e))
            raise
        finally:
            cursor.close()

