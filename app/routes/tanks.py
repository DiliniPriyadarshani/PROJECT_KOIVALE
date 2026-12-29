from flask import Blueprint, flash, redirect, render_template, request, url_for
from psycopg import IntegrityError as PostgresIntegrityError
from pymysql.err import IntegrityError as MySQLIntegrityError

from app.auth import roles_required
from app.db import execute, query_all, query_one
from app.validators import TANK_STATUSES, clean_str, is_valid_code, parse_whole_number

tanks_bp = Blueprint("tanks", __name__, url_prefix="/tanks")


@tanks_bp.route("/")
@roles_required("Admin", "Owner", "Employee")
def list_tanks():
    status_filter = clean_str(request.args.get("status"), 20)
    params = []
    where = ""
    if status_filter in TANK_STATUSES:
        where = "WHERE t.status = %s"
        params.append(status_filter)

    tanks = query_all(
        f"""SELECT t.id, t.code, t.name, t.capacity, t.location, t.notes, t.status, t.created_at,
                   COUNT(DISTINCT CASE WHEN b.status IN ('Active', 'Growing', 'Ready') THEN b.id END) AS active_batches,
                   COALESCE(SUM(CASE WHEN b.status IN ('Active', 'Growing', 'Ready') THEN b.current_quantity ELSE 0 END), 0) AS current_fish
            FROM tanks t
            LEFT JOIN batches b ON b.tank_id = t.id
            {where}
            GROUP BY t.id
            ORDER BY (t.status = 'Inactive') ASC, t.code ASC""",
        tuple(params),
    )
    return render_template("tanks/list.html", tanks=tanks, status_filter=status_filter, statuses=TANK_STATUSES)


@tanks_bp.route("/new", methods=["GET", "POST"])
@roles_required("Admin")
def create_tank():
    form = {"code": "", "name": "", "capacity": "", "location": "", "notes": "", "status": "Active"}
    if request.method == "POST":
        form = {
            "code": clean_str(request.form.get("code"), 32).upper(),
            "name": clean_str(request.form.get("name"), 120),
            "capacity": clean_str(request.form.get("capacity"), 20),
            "location": clean_str(request.form.get("location"), 140),
            "notes": clean_str(request.form.get("notes"), 500),
            "status": clean_str(request.form.get("status"), 20) or "Active",
        }
        errors = []
        if not is_valid_code(form["code"]):
            errors.append("Tank code must be 2–40 letters, numbers, dashes, or underscores (e.g., TNK-07).")
        if len(form["name"]) < 2:
            errors.append("Tank name must be at least 2 characters.")
        capacity, cap_err = parse_whole_number(form["capacity"], "Capacity", min_value=1, max_value=1_000_000)
        if cap_err:
            errors.append(cap_err)
        if len(form["location"]) < 2:
            errors.append("Location is required.")
        if form["status"] not in TANK_STATUSES:
            errors.append("Invalid tank status.")

        if not errors:
            exists = query_one("SELECT id FROM tanks WHERE code = %s", (form["code"],))
            if exists:
                errors.append(f"A tank with code '{form['code']}' already exists.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("tanks/form.html", form=form, tank=None, statuses=TANK_STATUSES), 400

        try:
            execute(
                """INSERT INTO tanks (code, name, capacity, location, notes, status)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (form["code"], form["name"], capacity, form["location"], form["notes"] or None, form["status"]),
            )
        except (MySQLIntegrityError, PostgresIntegrityError):
            flash("A tank with that code already exists.", "danger")
            return render_template("tanks/form.html", form=form, tank=None, statuses=TANK_STATUSES), 400

        flash(f"Tank {form['code']} ({form['name']}) added.", "success")
        return redirect(url_for("tanks.list_tanks"))

    return render_template("tanks/form.html", form=form, tank=None, statuses=TANK_STATUSES)


@tanks_bp.route("/<int:tank_id>/edit", methods=["GET", "POST"])
@roles_required("Admin")
def edit_tank(tank_id):
    tank = query_one("SELECT * FROM tanks WHERE id = %s", (tank_id,))
    if not tank:
        flash("Tank not found.", "warning")
        return redirect(url_for("tanks.list_tanks"))

    form = {
        "code": tank["code"],
        "name": tank["name"],
        "capacity": str(tank["capacity"]),
        "location": tank["location"],
        "notes": tank["notes"] or "",
        "status": tank["status"],
    }
    if request.method == "POST":
        form = {
            "code": clean_str(request.form.get("code"), 32).upper(),
            "name": clean_str(request.form.get("name"), 120),
            "capacity": clean_str(request.form.get("capacity"), 20),
            "location": clean_str(request.form.get("location"), 140),
            "notes": clean_str(request.form.get("notes"), 500),
            "status": clean_str(request.form.get("status"), 20),
        }
        errors = []
        if not is_valid_code(form["code"]):
            errors.append("Tank code must be 2–40 letters, numbers, dashes, or underscores.")
        if len(form["name"]) < 2:
            errors.append("Tank name must be at least 2 characters.")
        capacity, cap_err = parse_whole_number(form["capacity"], "Capacity", min_value=1, max_value=1_000_000)
        if cap_err:
            errors.append(cap_err)
        if len(form["location"]) < 2:
            errors.append("Location is required.")
        if form["status"] not in TANK_STATUSES:
            errors.append("Invalid tank status.")

        if not errors:
            dup = query_one("SELECT id FROM tanks WHERE code = %s AND id != %s", (form["code"], tank_id))
            if dup:
                errors.append(f"Another tank already uses code '{form['code']}'.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("tanks/form.html", form=form, tank=tank, statuses=TANK_STATUSES), 400

        execute(
            """UPDATE tanks
               SET code = %s, name = %s, capacity = %s, location = %s, notes = %s, status = %s
               WHERE id = %s""",
            (form["code"], form["name"], capacity, form["location"], form["notes"] or None, form["status"], tank_id),
        )
        flash(f"Tank {form['code']} updated.", "success")
        return redirect(url_for("tanks.list_tanks"))

    return render_template("tanks/form.html", form=form, tank=tank, statuses=TANK_STATUSES)


@tanks_bp.route("/<int:tank_id>/deactivate", methods=["POST"])
@roles_required("Admin")
def deactivate_tank(tank_id):
    tank = query_one("SELECT id, code, name, status FROM tanks WHERE id = %s", (tank_id,))
    if not tank:
        flash("Tank not found.", "warning")
        return redirect(url_for("tanks.list_tanks"))

    active_stock = query_one(
        """SELECT COALESCE(SUM(current_quantity), 0) AS total_fish
           FROM batches
           WHERE tank_id = %s AND status IN ('Active', 'Growing', 'Ready') AND current_quantity > 0""",
        (tank_id,),
    )
    if active_stock and int(active_stock["total_fish"]) > 0:
        flash(
            f"Cannot deactivate {tank['code']} while it holds {int(active_stock['total_fish']):,} fish in active batches.",
            "danger",
        )
        return redirect(url_for("tanks.list_tanks"))

    execute("UPDATE tanks SET status = 'Inactive' WHERE id = %s", (tank_id,))
    flash(f"Tank {tank['code']} deactivated.", "info")
    return redirect(url_for("tanks.list_tanks"))
