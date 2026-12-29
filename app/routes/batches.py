from datetime import date
from flask import Blueprint, flash, redirect, render_template, request, url_for
from psycopg import IntegrityError as PostgresIntegrityError
from pymysql.err import IntegrityError as MySQLIntegrityError

from app.auth import current_user, roles_required
from app.db import execute, query_all, query_one
from app.validators import BATCH_STATUSES, clean_str, is_valid_code, parse_iso_date, parse_whole_number

batches_bp = Blueprint("batches", __name__, url_prefix="/batches")


def _next_batch_code():
    year = date.today().year
    row = query_one(
        "SELECT COUNT(*) AS cnt FROM batches WHERE batch_code LIKE %s",
        (f"BCH-{year}-%",),
    )
    seq = int(row["cnt"]) + 1 if row else 1
    return f"BCH-{year}-{seq:03d}"


@batches_bp.route("/")
@roles_required("Admin", "Employee", "Owner")
def list_batches():
    status_filter = clean_str(request.args.get("status"), 20)
    tank_filter = clean_str(request.args.get("tank_id"), 12)
    conditions = []
    params = []
    if status_filter in BATCH_STATUSES:
        conditions.append("b.status = %s")
        params.append(status_filter)
    if tank_filter.isdigit():
        conditions.append("b.tank_id = %s")
        params.append(int(tank_filter))
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    batches = query_all(
        f"""SELECT b.*, s.name AS species_name, s.category,
                   t.code AS tank_code, t.name AS tank_name, t.status AS tank_status,
                   COALESCE((SELECT SUM(m.count) FROM mortality_records m WHERE m.batch_id = b.id), 0) AS total_mortality
            FROM batches b
            JOIN species s ON s.id = b.species_id
            JOIN tanks t ON t.id = b.tank_id
            {where}
            ORDER BY (b.status = 'Closed') ASC, b.start_date DESC, b.id DESC""",
        tuple(params),
    )
    tanks = query_all("SELECT id, code, name FROM tanks ORDER BY code ASC")
    return render_template(
        "batches/list.html",
        batches=batches,
        tanks=tanks,
        status_filter=status_filter,
        tank_filter=tank_filter,
        statuses=BATCH_STATUSES,
    )


@batches_bp.route("/<int:batch_id>")
@roles_required("Admin", "Employee", "Owner")
def detail_batch(batch_id):
    batch = query_one(
        """SELECT b.*, s.name AS species_name, s.scientific_name, s.category,
                  t.code AS tank_code, t.name AS tank_name, t.location AS tank_location, t.capacity AS tank_capacity,
                  u.full_name AS created_by_name
           FROM batches b
           JOIN species s ON s.id = b.species_id
           JOIN tanks t ON t.id = b.tank_id
           LEFT JOIN users u ON u.id = b.created_by
           WHERE b.id = %s""",
        (batch_id,),
    )
    if not batch:
        flash("Batch not found.", "warning")
        return redirect(url_for("batches.list_batches"))

    mortality_logs = query_all(
        """SELECT m.*, u.full_name AS recorded_by_name
           FROM mortality_records m
           JOIN users u ON u.id = m.recorded_by
           WHERE m.batch_id = %s
           ORDER BY m.record_date DESC, m.id DESC""",
        (batch_id,),
    )
    adjustments = query_all(
        """SELECT a.*, u.full_name AS adjusted_by_name
           FROM stock_adjustments a
           JOIN users u ON u.id = a.adjusted_by
           WHERE a.batch_id = %s
           ORDER BY a.created_at DESC, a.id DESC""",
        (batch_id,),
    )
    return render_template(
        "batches/detail.html",
        batch=batch,
        mortality_logs=mortality_logs,
        adjustments=adjustments,
    )


@batches_bp.route("/new", methods=["GET", "POST"])
@roles_required("Admin", "Employee")
def create_batch():
    user = current_user()
    species_list = query_all("SELECT id, name, category FROM species WHERE is_active = 1 ORDER BY name ASC")
    tanks = query_all("SELECT id, code, name, capacity, status FROM tanks WHERE status != 'Inactive' ORDER BY code ASC")

    form = {
        "batch_code": _next_batch_code(),
        "species_id": "",
        "tank_id": "",
        "start_date": date.today().isoformat(),
        "initial_quantity": "",
        "status": "Active",
        "notes": "",
    }
    if request.method == "POST":
        form = {
            "batch_code": clean_str(request.form.get("batch_code"), 40).upper(),
            "species_id": clean_str(request.form.get("species_id"), 12),
            "tank_id": clean_str(request.form.get("tank_id"), 12),
            "start_date": clean_str(request.form.get("start_date"), 20),
            "initial_quantity": clean_str(request.form.get("initial_quantity"), 20),
            "status": clean_str(request.form.get("status"), 20) or "Active",
            "notes": clean_str(request.form.get("notes"), 600),
        }
        errors = []
        if not is_valid_code(form["batch_code"]):
            errors.append("Batch code must be 2–40 letters, numbers, dashes, or underscores.")
        species_id, sp_err = parse_whole_number(form["species_id"], "Species", min_value=1)
        if sp_err:
            errors.append(sp_err)
        tank_id, tk_err = parse_whole_number(form["tank_id"], "Tank", min_value=1)
        if tk_err:
            errors.append(tk_err)
        start_dt, dt_err = parse_iso_date(form["start_date"], "Start date")
        if dt_err:
            errors.append(dt_err)
        initial_qty, q_err = parse_whole_number(form["initial_quantity"], "Initial quantity", min_value=1, max_value=1_000_000)
        if q_err:
            errors.append(q_err)
        if form["status"] not in BATCH_STATUSES:
            errors.append("Invalid batch status.")

        if not errors:
            sp = query_one("SELECT id FROM species WHERE id = %s AND is_active = 1", (species_id,))
            if not sp:
                errors.append("Selected species is not available.")
            tk = query_one("SELECT id, status FROM tanks WHERE id = %s", (tank_id,))
            if not tk or tk["status"] == "Inactive":
                errors.append("Selected tank is inactive or does not exist.")
            dup = query_one("SELECT id FROM batches WHERE batch_code = %s", (form["batch_code"],))
            if dup:
                errors.append(f"Batch code '{form['batch_code']}' already exists.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template(
                "batches/form.html",
                form=form,
                batch=None,
                species_list=species_list,
                tanks=tanks,
                statuses=BATCH_STATUSES,
            ), 400

        try:
            batch_id = execute(
                """INSERT INTO batches
                   (batch_code, species_id, tank_id, start_date, initial_quantity, current_quantity, status, notes, created_by)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    form["batch_code"],
                    species_id,
                    tank_id,
                    start_dt.isoformat(),
                    initial_qty,
                    initial_qty,
                    form["status"],
                    form["notes"] or None,
                    user["id"],
                ),
            )
        except (MySQLIntegrityError, PostgresIntegrityError):
            flash("A batch with that code already exists.", "danger")
            return render_template(
                "batches/form.html",
                form=form,
                batch=None,
                species_list=species_list,
                tanks=tanks,
                statuses=BATCH_STATUSES,
            ), 400

        flash(f"Batch {form['batch_code']} created with {initial_qty:,} fish.", "success")
        return redirect(url_for("batches.detail_batch", batch_id=batch_id))

    return render_template(
        "batches/form.html",
        form=form,
        batch=None,
        species_list=species_list,
        tanks=tanks,
        statuses=BATCH_STATUSES,
    )


@batches_bp.route("/<int:batch_id>/edit", methods=["GET", "POST"])
@roles_required("Admin", "Employee")
def edit_batch(batch_id):
    batch = query_one("SELECT * FROM batches WHERE id = %s", (batch_id,))
    if not batch:
        flash("Batch not found.", "warning")
        return redirect(url_for("batches.list_batches"))

    species_list = query_all("SELECT id, name, category FROM species ORDER BY name ASC")
    tanks = query_all("SELECT id, code, name, capacity, status FROM tanks WHERE status != 'Inactive' OR id = %s ORDER BY code ASC", (batch["tank_id"],))

    form = {
        "batch_code": batch["batch_code"],
        "species_id": str(batch["species_id"]),
        "tank_id": str(batch["tank_id"]),
        "start_date": batch["start_date"].isoformat() if hasattr(batch["start_date"], "isoformat") else str(batch["start_date"]),
        "initial_quantity": str(batch["initial_quantity"]),
        "status": batch["status"],
        "notes": batch["notes"] or "",
    }
    if request.method == "POST":
        form = {
            "batch_code": batch["batch_code"],
            "species_id": str(batch["species_id"]),
            "tank_id": clean_str(request.form.get("tank_id"), 12),
            "start_date": clean_str(request.form.get("start_date"), 20),
            "initial_quantity": str(batch["initial_quantity"]),
            "status": clean_str(request.form.get("status"), 20),
            "notes": clean_str(request.form.get("notes"), 600),
        }
        errors = []
        tank_id, tk_err = parse_whole_number(form["tank_id"], "Tank", min_value=1)
        if tk_err:
            errors.append(tk_err)
        start_dt, dt_err = parse_iso_date(form["start_date"], "Start date")
        if dt_err:
            errors.append(dt_err)
        if form["status"] not in BATCH_STATUSES:
            errors.append("Invalid batch status.")

        if not errors:
            tk = query_one("SELECT id, status FROM tanks WHERE id = %s", (tank_id,))
            if not tk or (tk["status"] == "Inactive" and tank_id != batch["tank_id"]):
                errors.append("Cannot move a batch into an inactive tank.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template(
                "batches/form.html",
                form=form,
                batch=batch,
                species_list=species_list,
                tanks=tanks,
                statuses=BATCH_STATUSES,
            ), 400

        # Current quantity is intentionally modified ONLY through mortality or logged stock adjustments.
        execute(
            """UPDATE batches
               SET tank_id = %s, start_date = %s, status = %s, notes = %s
               WHERE id = %s""",
            (tank_id, start_dt.isoformat(), form["status"], form["notes"] or None, batch_id),
        )
        flash(f"Batch {batch['batch_code']} updated.", "success")
        return redirect(url_for("batches.detail_batch", batch_id=batch_id))

    return render_template(
        "batches/form.html",
        form=form,
        batch=batch,
        species_list=species_list,
        tanks=tanks,
        statuses=BATCH_STATUSES,
    )
