from datetime import date
from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.auth import current_user, roles_required
from app.db import query_all, transaction
from app.validators import clean_str, parse_iso_date, parse_whole_number

mortality_bp = Blueprint("mortality", __name__, url_prefix="/mortality")


@mortality_bp.route("/")
@roles_required("Admin", "Employee", "Owner")
def list_mortality():
    batch_filter = clean_str(request.args.get("batch_id"), 12)
    params = []
    where = ""
    if batch_filter.isdigit():
        where = "WHERE m.batch_id = %s"
        params.append(int(batch_filter))

    records = query_all(
        f"""SELECT m.*, b.batch_code, s.name AS species_name, t.code AS tank_code,
                   u.full_name AS recorded_by_name
            FROM mortality_records m
            JOIN batches b ON b.id = m.batch_id
            JOIN species s ON s.id = b.species_id
            JOIN tanks t ON t.id = b.tank_id
            JOIN users u ON u.id = m.recorded_by
            {where}
            ORDER BY m.record_date DESC, m.id DESC""",
        tuple(params),
    )
    batches = query_all(
        """SELECT b.id, b.batch_code, s.name AS species_name
           FROM batches b JOIN species s ON s.id = b.species_id
           ORDER BY b.batch_code DESC"""
    )
    total_logged = sum(int(r["count"]) for r in records)
    return render_template(
        "mortality/list.html",
        records=records,
        batches=batches,
        batch_filter=batch_filter,
        total_logged=total_logged,
    )


@mortality_bp.route("/new", methods=["GET", "POST"])
@roles_required("Admin", "Employee")
def record_mortality():
    user = current_user()
    available_batches = query_all(
        """SELECT b.id, b.batch_code, b.current_quantity, s.name AS species_name, t.code AS tank_code
           FROM batches b
           JOIN species s ON s.id = b.species_id
           JOIN tanks t ON t.id = b.tank_id
           WHERE b.status IN ('Active', 'Growing', 'Ready') AND b.current_quantity > 0
           ORDER BY b.batch_code ASC"""
    )

    preselected = clean_str(request.args.get("batch_id"), 12)
    form = {
        "batch_id": preselected,
        "record_date": date.today().isoformat(),
        "count": "",
        "cause_note": "",
    }

    if request.method == "POST":
        form = {
            "batch_id": clean_str(request.form.get("batch_id"), 12),
            "record_date": clean_str(request.form.get("record_date"), 20),
            "count": clean_str(request.form.get("count"), 20),
            "cause_note": clean_str(request.form.get("cause_note"), 255),
        }
        errors = []
        batch_id, b_err = parse_whole_number(form["batch_id"], "Batch", min_value=1)
        if b_err:
            errors.append(b_err)
        rec_date, d_err = parse_iso_date(form["record_date"], "Date")
        if d_err:
            errors.append(d_err)
        count, c_err = parse_whole_number(form["count"], "Mortality count", min_value=1, max_value=1_000_000)
        if c_err:
            errors.append(c_err)
        if len(form["cause_note"]) < 3:
            errors.append("Please enter a brief cause or observation note.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("mortality/form.html", form=form, batches=available_batches), 400

        # Business rule: Save mortality record AND reduce batch stock in ONE database transaction.
        try:
            with transaction() as cur:
                cur.execute(
                    """SELECT id, batch_code, current_quantity, status
                       FROM batches
                       WHERE id = %s
                       FOR UPDATE""",
                    (batch_id,),
                )
                batch = cur.fetchone()
                if not batch:
                    raise ValueError("Selected batch does not exist.")
                if batch["status"] == "Closed":
                    raise ValueError("Cannot record mortality for a closed batch.")

                current_qty = int(batch["current_quantity"])
                if count > current_qty:
                    raise ValueError(
                        f"Mortality count ({count:,}) cannot exceed current stock ({current_qty:,}) for {batch['batch_code']}."
                    )

                new_qty = current_qty - count
                cur.execute(
                    """INSERT INTO mortality_records (batch_id, record_date, count, cause_note, recorded_by)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (batch_id, rec_date.isoformat(), count, form["cause_note"], user["id"]),
                )
                cur.execute(
                    "UPDATE batches SET current_quantity = %s WHERE id = %s",
                    (new_qty, batch_id),
                )
        except ValueError as err:
            flash(str(err), "danger")
            return render_template("mortality/form.html", form=form, batches=available_batches), 400

        flash(
            f"Mortality of {count:,} fish recorded for {batch['batch_code']}. Batch stock updated to {new_qty:,}.",
            "success",
        )
        return redirect(url_for("mortality.list_mortality"))

    return render_template("mortality/form.html", form=form, batches=available_batches)
