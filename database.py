"""MySQL / TiDB Cloud database connection helper for Student Expense Manager.

Loads configuration from .env inside the project root (works locally and in
production under Gunicorn/Render or WSGI).
Never hardcode database credentials or OAuth secrets in this file.
"""

import os
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv
from mysql.connector import Error

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _get_required_env(name: str) -> str:
    """Return a required environment variable or raise a clear error."""
    value = os.getenv(name)
    if value is None or value == "":
        raise RuntimeError(
            f"Missing required environment variable '{name}'. "
            "Please configure it in your .env file."
        )
    return value


def _is_truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


def get_app_secrets() -> dict:
    """Read Flask secret key and Google OAuth credentials from environment variables."""
    return {
        "SECRET_KEY": os.getenv("SECRET_KEY", ""),
        "GOOGLE_CLIENT_ID": os.getenv("GOOGLE_CLIENT_ID", "").strip(),
        "GOOGLE_CLIENT_SECRET": os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
    }


def _build_connection_kwargs() -> dict:
    """Build mysql.connector.connect keyword arguments from environment variables."""
    host = _get_required_env("DB_HOST")
    port_raw = os.getenv("DB_PORT", "3306").strip() or "3306"
    user = _get_required_env("DB_USER")
    password = os.getenv("DB_PASSWORD")
    database = _get_required_env("DB_NAME")

    if password is None:
        raise RuntimeError(
            "Missing environment variable 'DB_PASSWORD'. "
            "Set it in your .env file (use an empty value only if your MySQL user has no password)."
        )

    try:
        port = int(port_raw)
    except ValueError as exc:
        raise RuntimeError(f"Invalid DB_PORT value '{port_raw}'. Must be an integer.") from exc

    kwargs = {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "database": database,
        "connection_timeout": 10,
    }

    # Enable TLS automatically for TiDB Cloud (port 4000) or when DB_SSL=true
    use_ssl = _is_truthy(os.getenv("DB_SSL")) or port == 4000
    if use_ssl:
        ssl_ca = os.getenv("DB_SSL_CA", "").strip()
        if not ssl_ca:
            try:
                import certifi

                ssl_ca = certifi.where()
            except ImportError:
                ssl_ca = ""
        kwargs["ssl_disabled"] = False
        if ssl_ca:
            kwargs["ssl_ca"] = ssl_ca
            kwargs["ssl_verify_cert"] = True

    return kwargs


def get_db_connection():
    """Create and return a new MySQL / TiDB Cloud connection."""
    kwargs = _build_connection_kwargs()
    try:
        return mysql.connector.connect(**kwargs)
    except Error as exc:
        raise RuntimeError(f"Database connection failed: {exc}") from exc


if __name__ == "__main__":
    conn = None
    try:
        conn = get_db_connection()
        if conn.is_connected():
            print(f"Connected to database '{conn.database}' successfully.")
    except RuntimeError as err:
        print(err)
        raise SystemExit(1) from err
    finally:
        if conn is not None and conn.is_connected():
            conn.close()
