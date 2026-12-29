import hmac
import secrets
from decimal import Decimal
from flask import Flask, abort, render_template, request, session
import pymysql
import psycopg

from config import Config
from app.db import close_db_connection


def generate_csrf_token():
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_urlsafe(32)
    return session["_csrf_token"]


def create_app(test_config=None):
    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static",
    )
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    # Close DB connections cleanly at end of each request
    app.teardown_appcontext(close_db_connection)

    # CSRF protection on all state-changing requests
    @app.before_request
    def verify_csrf():
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if app.config.get("CSRF_ENABLED", True):
                session_token = session.get("_csrf_token")
                form_token = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
                if not session_token or not form_token or not hmac.compare_digest(session_token, form_token):
                    abort(400, description="Security token missing or expired. Please refresh and try again.")

    # Basic security headers
    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    # Template globals & helpers
    @app.context_processor
    def inject_globals():
        from app.auth import current_user

        user = None
        if session.get("user_id"):
            try:
                user = current_user()
            except Exception:
                user = None
        return {
            "csrf_token": generate_csrf_token,
            "current_user": user,
            "currency_code": app.config["CURRENCY_CODE"],
            "currency_symbol": app.config["CURRENCY_SYMBOL"],
            "app_name": app.config["APP_NAME"],
            "app_subtitle": app.config["APP_SUBTITLE"],
        }

    @app.template_filter("money")
    def format_money(value):
        try:
            amount = Decimal(str(value or 0))
        except Exception:
            amount = Decimal("0")
        return f"{app.config['CURRENCY_SYMBOL']} {amount:,.2f}"

    @app.template_filter("num")
    def format_int(value):
        try:
            return f"{int(value or 0):,}"
        except Exception:
            return "0"

    # Error handlers
    @app.errorhandler(400)
    def bad_request(err):
        return render_template("errors/400.html", message=getattr(err, "description", "Invalid request.")), 400

    @app.errorhandler(403)
    def forbidden(_err):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_err):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(_err):
        return render_template("errors/500.html"), 500

    @app.errorhandler(pymysql.MySQLError)
    def mysql_database_error(_err):
        return render_template(
            "errors/500.html",
            message="Could not connect to the MySQL database (koivale_db). Please verify XAMPP MySQL is running and your .env credentials are correct.",
        ), 500

    @app.errorhandler(psycopg.Error)
    def postgres_database_error(_err):
        return render_template(
            "errors/500.html",
            message="Could not connect to the PostgreSQL database. Please verify the Supabase database configuration.",
        ), 500

    # Register Blueprints
    from app.auth import auth_bp
    from app.routes.public import public_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.tanks import tanks_bp
    from app.routes.species import species_bp
    from app.routes.batches import batches_bp
    from app.routes.stock import stock_bp
    from app.routes.mortality import mortality_bp
    from app.routes.enquiries import enquiries_bp
    from app.routes.quotations import quotations_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(tanks_bp)
    app.register_blueprint(species_bp)
    app.register_blueprint(batches_bp)
    app.register_blueprint(stock_bp)
    app.register_blueprint(mortality_bp)
    app.register_blueprint(enquiries_bp)
    app.register_blueprint(quotations_bp)

    return app
