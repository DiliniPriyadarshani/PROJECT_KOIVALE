from functools import wraps
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app.db import execute, query_one
from app.validators import clean_str, is_valid_email, validate_password

auth_bp = Blueprint("auth", __name__)


def current_user():
    """Return the signed-in user dict from session or None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    user = query_one(
        """SELECT id, full_name, email, role, phone, company_name, country, is_active
           FROM users
           WHERE id = %s AND is_active = 1""",
        (user_id,),
    )
    if user and user["role"] in ("Owner", "Employee"):
        user["role"] = "Admin"
    return user


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            session.clear()
            flash("Please sign in to access that page.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def roles_required(*allowed_roles):
    """Server-side role check decorator for every protected route."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                session.clear()
                flash("Please sign in to continue.", "warning")
                return redirect(url_for("auth.login", next=request.path))
            if user["role"] not in allowed_roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def _safe_next_url(raw_next):
    if raw_next and raw_next.startswith("/") and not raw_next.startswith("//"):
        return raw_next
    return None


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for("dashboard.index"))

    if request.method == "POST":
        email = clean_str(request.form.get("email"), 160).lower()
        password = request.form.get("password") or ""

        if not email or not password:
            flash("Please enter both your email address and password.", "danger")
            return render_template("auth/login.html", email=email), 400

        user = query_one(
            """SELECT id, full_name, email, password_hash, role, is_active
               FROM users
               WHERE LOWER(email) = LOWER(%s)""",
            (email,),
        )
        if not user or not user["is_active"] or not check_password_hash(user["password_hash"], password):
            flash("Invalid email address or password.", "danger")
            return render_template("auth/login.html", email=email), 401

        session.clear()
        session.permanent = True
        session["user_id"] = user["id"]
        session["user_name"] = user["full_name"]
        session["user_role"] = "Admin" if user["role"] in ("Owner", "Employee") else user["role"]
        flash(f"Welcome back, {user['full_name']}.", "success")

        next_url = _safe_next_url(request.args.get("next") or request.form.get("next"))
        if next_url:
            return redirect(next_url)
        return redirect(url_for("dashboard.index"))

    return render_template("auth/login.html", email="")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user():
        return redirect(url_for("dashboard.index"))

    form_data = {"full_name": "", "email": "", "phone": "", "company_name": "", "country": "Sri Lanka"}
    if request.method == "POST":
        form_data = {
            "full_name": clean_str(request.form.get("full_name"), 120),
            "email": clean_str(request.form.get("email"), 160).lower(),
            "phone": clean_str(request.form.get("phone"), 40),
            "company_name": clean_str(request.form.get("company_name"), 140),
            "country": clean_str(request.form.get("country"), 80) or "Sri Lanka",
        }
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""

        errors = []
        if len(form_data["full_name"]) < 2:
            errors.append("Full name must be at least 2 characters.")
        if not is_valid_email(form_data["email"]):
            errors.append("Please enter a valid email address.")
        pw_err = validate_password(password)
        if pw_err:
            errors.append(pw_err)
        if password != confirm:
            errors.append("Passwords do not match.")

        if not errors:
            existing = query_one(
                "SELECT id FROM users WHERE LOWER(email) = LOWER(%s)",
                (form_data["email"],),
            )
            if existing:
                errors.append("An account with that email address already exists.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("auth/register.html", form=form_data), 400

        # Self-registration is always restricted to the Customer role.
        pw_hash = generate_password_hash(password)
        user_id = execute(
            """INSERT INTO users (full_name, email, password_hash, role, phone, company_name, country)
               VALUES (%s, %s, %s, 'Customer', %s, %s, %s)""",
            (
                form_data["full_name"],
                form_data["email"],
                pw_hash,
                form_data["phone"] or None,
                form_data["company_name"] or None,
                form_data["country"],
            ),
        )
        session.clear()
        session.permanent = True
        session["user_id"] = user_id
        session["user_name"] = form_data["full_name"]
        session["user_role"] = "Customer"
        flash("Your customer account has been created.", "success")
        return redirect(url_for("dashboard.index"))

    return render_template("auth/register.html", form=form_data)


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("public.home"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = current_user()
    if request.method == "POST":
        action = clean_str(request.form.get("action"), 30)

        if action == "update_profile":
            full_name = clean_str(request.form.get("full_name"), 120)
            phone = clean_str(request.form.get("phone"), 40)
            company_name = clean_str(request.form.get("company_name"), 140)
            country = clean_str(request.form.get("country"), 80) or "Sri Lanka"

            if len(full_name) < 2:
                flash("Full name must be at least 2 characters.", "danger")
                return render_template("auth/profile.html", user=user), 400

            execute(
                """UPDATE users
                   SET full_name = %s, phone = %s, company_name = %s, country = %s
                   WHERE id = %s""",
                (full_name, phone or None, company_name or None, country, user["id"]),
            )
            session["user_name"] = full_name
            flash("Profile details updated.", "success")
            return redirect(url_for("auth.profile"))

        if action == "change_password":
            current_pw = request.form.get("current_password") or ""
            new_pw = request.form.get("new_password") or ""
            confirm_pw = request.form.get("confirm_password") or ""

            row = query_one("SELECT password_hash FROM users WHERE id = %s", (user["id"],))
            if not row or not check_password_hash(row["password_hash"], current_pw):
                flash("Your current password is incorrect.", "danger")
                return render_template("auth/profile.html", user=user), 400
            pw_err = validate_password(new_pw)
            if pw_err:
                flash(pw_err, "danger")
                return render_template("auth/profile.html", user=user), 400
            if new_pw != confirm_pw:
                flash("New passwords do not match.", "danger")
                return render_template("auth/profile.html", user=user), 400

            execute(
                "UPDATE users SET password_hash = %s WHERE id = %s",
                (generate_password_hash(new_pw), user["id"]),
            )
            flash("Your password has been changed.", "success")
            return redirect(url_for("auth.profile"))

        flash("Unknown profile action.", "danger")
        return redirect(url_for("auth.profile"))

    return render_template("auth/profile.html", user=user)
