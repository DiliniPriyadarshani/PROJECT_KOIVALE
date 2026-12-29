import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-koivale-change-me-in-env")
    DEBUG = os.getenv("FLASK_ENV", "development") == "development"

    MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "koivale_db")

    # When configured, use Supabase PostgreSQL instead of the local MySQL setup.
    SUPABASE_DATABASE_URL = os.getenv("SUPABASE_DATABASE_URL", "").strip()

    # Single currency only (per project scope)
    CURRENCY_CODE = os.getenv("CURRENCY_CODE", "LKR").upper()
    CURRENCY_SYMBOL = os.getenv("CURRENCY_SYMBOL", "Rs.")

    # Cookie & session security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "False").lower() == "true"
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 4  # 4 hours

    # Pagination / UI
    APP_NAME = "KOIVALE"
    APP_SUBTITLE = "ORNAMENTAL FISH FARM"
