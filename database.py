"""MySQL database connection helper for Student Expense Manager.

Loads configuration from .env inside the project root (works both locally
and under PythonAnywhere WSGI regardless of current working directory).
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


def get_app_secrets() -> dict:
    """Read Flask secret key and Google OAuth credentials from environment variables."""
    return {
        "SECRET_KEY": os.getenv("SECRET_KEY", ""),
        "GOOGLE_CLIENT_ID": os.getenv("GOOGLE_CLIENT_ID", "").strip(),
        "GOOGLE_CLIENT_SECRET": os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
    }


def get_db_connection():
    """Create and return a new MySQL database connection.

    Reads DB_HOST, DB_PORT (default 3306), DB_USER, DB_PASSWORD, and DB_NAME from .env.
    """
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

    try:
        return mysql.connector.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=database,
        )
    except Error as exc:
        raise RuntimeError(f"Database connection failed: {exc}") from exc


if __name__ == "__main__":
    conn = None
    try:
        conn = get_db_connection()
        if conn.is_connected():
            print(f"Connected to MySQL database '{conn.database}' successfully.")
    except RuntimeError as err:
        print(err)
        raise SystemExit(1) from err
    finally:
        if conn is not None and conn.is_connected():
            conn.close()
