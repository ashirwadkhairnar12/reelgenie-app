# database/__init__.py
from database.connection import get_connection, execute_query, check_connection
from database.models import run_migrations

