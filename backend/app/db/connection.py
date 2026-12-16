"""Database connection utilities."""

import psycopg


def check_database_connection(database_url: str) -> None:
    """Execute a minimal query to verify database connectivity."""
    with psycopg.connect(database_url, connect_timeout=2) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
