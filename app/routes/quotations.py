from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.auth import current_user, roles_required
from app.db import execute, query_all, query_one, transaction
from app.validators import QUOTATION_STATUSES, clean_str, parse_iso_date, parse_money, parse_whole_number

quotations_bp = Blueprint("quotations", __name__, url_prefix="/quotations")


def _next_quotation_code():
    year = date.today().year
    row = query_one("SELECT COUNT(*) AS cnt FROM quotations WHERE quotation_code LIKE %s", (f"QUO-{year}-%",))
    seq = int(row["cnt"]) + 1 if row else 1
    return f"QUO-{year}-{seq:03d}"


def _parse_quotation_lines(form, active_species_ids):
    """Validate posted quotation items and calculate line_total + grand_total strictly on server."""
    raw_species = form.getlist("species_id[]")
    raw_qtys = form.getlist("quantity[]")
    raw_prices = form.getlist("unit_price[]")

    errors = []
    lines = []
    raw_rows = []
    grand_total = Decimal("0.00")

    if not raw_species or not (len(raw_species) == len(raw_qtys) == len(raw_prices)):
        return [], Decimal("0.00"), [], ["Please include at least one quotation line item."]

    for idx, (sp_raw, qty_raw, price_raw) in enumerate(zip(raw_species, raw_qtys, raw_prices), start=1):
        raw_rows.append(
            {
                "species_id": clean_str(sp_raw, 12),
                "quantity": clean_str(qty_raw, 20),
                "unit_price": clean_str(price_raw, 24),
            }
        )
        sp_id, sp_err = parse_whole_number(sp_raw, f"Line {idx} species", min_value=1)
        qty, q_err = parse_whole_number(qty_raw, f"Line {idx} quantity", min_value=1, max_value=1_000_000)
        unit_price, p_err = parse_money(price_raw, f"Line {idx} unit price", min_value=Decimal("0.00"))

        if sp_err:
            errors.append(sp_err)
        elif sp_id not in active_species_ids:
            errors.append(f"Line {idx} species is invalid.")
        if q_err:
            errors.append(q_err)
        if p_err:
            errors.append(p_err)

        if not sp_err and not q_err and not p_err and sp_id in active_species_ids:
            # Always compute line_total and grand_total on the server using Decimal.
            line_total = (Decimal(qty) * unit_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            grand_total += line_total
            lines.append((sp_id, qty, unit_price, line_total))

    grand_total = grand_total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return lines, grand_total, raw_rows, errors


@quotations_bp.route("/")
@roles_required("Customer", "Admin", "Owner")
def list_quotations():
    user = current_user()
    status_filter = clean_str(request.args.get("status"), 20)
    conditions = []
    params = []

    if user["role"] == "Customer":
        # Customers see only their own non-draft quotations.
        conditions.append("q.customer_id = %s")
        params.append(user["id"])
        conditions.append("q.status != 'Draft'")

    if status_filter in QUOTATION_STATUSES:
        conditions.append("q.status = %s")
        params.append(status_filter)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    quotations = query_all(
        f"""SELECT q.*, e.enquiry_code, u.full_name AS customer_name, u.company_name,
                   COUNT(qi.id) AS item_count
            FROM quotations q
            JOIN enquiries e ON e.id = q.enquiry_id
            JOIN users u ON u.id = q.customer_id
            LEFT JOIN quotation_items qi ON qi.quotation_id = q.id
            {where}
            GROUP BY q.id, e.enquiry_code, u.full_name, u.company_name
            ORDER BY q.created_at DESC, q.id DESC""",
        tuple(params),
    )
    return render_template(
        "quotations/list.html",
        quotations=quotations,
        status_filter=status_filter,
        statuses=QUOTATION_STATUSES,
    )


@quotations_bp.route("/from-enquiry/<int:enquiry_id>", methods=["GET", "POST"])
@roles_required("Admin")
def create_from_enquiry(enquiry_id):
    user = current_user()
    enquiry = query_one(
        """SELECT e.*, u.full_name AS customer_name, u.company_name, u.country
           FROM enquiries e
           JOIN users u ON u.id = e.customer_id
           WHERE e.id = %s""",
        (enquiry_id,),
    )
    if not enquiry:
        flash("Enquiry not found.", "warning")
        return redirect(url_for("enquiries.list_enquiries"))

    species_list = query_all("SELECT id, name, category, reference_price FROM species ORDER BY name ASC")
    active_ids = {int(s["id"]) for s in species_list}

    enq_items = query_all(
        """SELECT ei.species_id, ei.quantity, s.reference_price
           FROM enquiry_items ei
           JOIN species s ON s.id = ei.species_id
           WHERE ei.enquiry_id = %s
           ORDER BY ei.id ASC""",
        (enquiry_id,),
    )

    rows = [
        {
            "species_id": str(i["species_id"]),
            "quantity": str(i["quantity"]),
            "unit_price": f"{Decimal(str(i['reference_price'])):.2f}",
        }
        for i in enq_items
    ] or [{"species_id": "", "quantity": "", "unit_price": ""}]

    valid_until = (date.today() + timedelta(days=14)).isoformat()
    notes = "Prices quoted in LKR. Subject to live stock availability at confirmation."
    status = "Draft"

    if request.method == "POST":
        valid_until = clean_str(request.form.get("valid_until"), 20)
        notes = clean_str(request.form.get("notes"), 1500)
        status = clean_str(request.form.get("status"), 20) or "Draft"
        if status not in ("Draft", "Sent"):
            status = "Draft"

        lines, grand_total, rows, errors = _parse_quotation_lines(request.form, active_ids)
        v_date, dt_err = parse_iso_date(valid_until, "Valid-until date")
        if dt_err:
            errors.append(dt_err)

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template(
                "quotations/form.html",
                enquiry=enquiry,
                quotation=None,
                species_list=species_list,
                rows=rows,
                valid_until=valid_until,
                notes=notes,
                status=status,
            ), 400

        code = _next_quotation_code()
        with transaction() as cur:
            cur.execute(
                """INSERT INTO quotations
                   (quotation_code, enquiry_id, customer_id, grand_total, valid_until, status, notes, created_by)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (code, enquiry["id"], enquiry["customer_id"], grand_total, v_date.isoformat(), status, notes or None, user["id"]),
            )
            qid = cur.lastrowid
            for sp_id, qty, unit_price, line_total in lines:
                cur.execute(
                    """INSERT INTO quotation_items (quotation_id, species_id, quantity, unit_price, line_total)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (qid, sp_id, qty, unit_price, line_total),
                )
            # Update linked enquiry status cleanly in the same transaction
            new_enq_status = "Quoted" if status == "Sent" else "In review"
            cur.execute("UPDATE enquiries SET status = %s WHERE id = %s AND status != 'Closed'", (new_enq_status, enquiry["id"]))

        flash(f"Quotation {code} saved ({status}). Server-verified total: {grand_total:,.2f}.", "success")
        return redirect(url_for("quotations.detail_quotation", quotation_id=qid))

    return render_template(
        "quotations/form.html",
        enquiry=enquiry,
        quotation=None,
        species_list=species_list,
        rows=rows,
        valid_until=valid_until,
        notes=notes,
        status=status,
    )


@quotations_bp.route("/<int:quotation_id>/edit", methods=["GET", "POST"])
@roles_required("Admin")
def edit_quotation(quotation_id):
    quotation = query_one("SELECT * FROM quotations WHERE id = %s", (quotation_id,))
    if not quotation:
        flash("Quotation not found.", "warning")
        return redirect(url_for("quotations.list_quotations"))
    if quotation["status"] != "Draft":
        flash("Only Draft quotations can be edited.", "warning")
        return redirect(url_for("quotations.detail_quotation", quotation_id=quotation_id))

    enquiry = query_one(
        """SELECT e.*, u.full_name AS customer_name, u.company_name, u.country
           FROM enquiries e JOIN users u ON u.id = e.customer_id
           WHERE e.id = %s""",
        (quotation["enquiry_id"],),
    )
    species_list = query_all("SELECT id, name, category, reference_price FROM species ORDER BY name ASC")
    active_ids = {int(s["id"]) for s in species_list}

    existing_items = query_all(
        "SELECT species_id, quantity, unit_price FROM quotation_items WHERE quotation_id = %s ORDER BY id ASC",
        (quotation_id,),
    )
    rows = [
        {
            "species_id": str(i["species_id"]),
            "quantity": str(i["quantity"]),
            "unit_price": f"{Decimal(str(i['unit_price'])):.2f}",
        }
        for i in existing_items
    ]
    valid_until = quotation["valid_until"].isoformat() if hasattr(quotation["valid_until"], "isoformat") else str(quotation["valid_until"])
    notes = quotation["notes"] or ""
    status = quotation["status"]

    if request.method == "POST":
        valid_until = clean_str(request.form.get("valid_until"), 20)
        notes = clean_str(request.form.get("notes"), 1500)
        status = clean_str(request.form.get("status"), 20) or "Draft"
        if status not in ("Draft", "Sent"):
            status = "Draft"

        lines, grand_total, rows, errors = _parse_quotation_lines(request.form, active_ids)
        v_date, dt_err = parse_iso_date(valid_until, "Valid-until date")
        if dt_err:
            errors.append(dt_err)

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template(
                "quotations/form.html",
                enquiry=enquiry,
                quotation=quotation,
                species_list=species_list,
                rows=rows,
                valid_until=valid_until,
                notes=notes,
                status=status,
            ), 400

        with transaction() as cur:
            cur.execute(
                """UPDATE quotations
                   SET grand_total = %s, valid_until = %s, status = %s, notes = %s
                   WHERE id = %s""",
                (grand_total, v_date.isoformat(), status, notes or None, quotation_id),
            )
            cur.execute("DELETE FROM quotation_items WHERE quotation_id = %s", (quotation_id,))
            for sp_id, qty, unit_price, line_total in lines:
                cur.execute(
                    """INSERT INTO quotation_items (quotation_id, species_id, quantity, unit_price, line_total)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (quotation_id, sp_id, qty, unit_price, line_total),
                )
            if status == "Sent":
                cur.execute("UPDATE enquiries SET status = 'Quoted' WHERE id = %s", (quotation["enquiry_id"],))

        flash(f"Quotation {quotation['quotation_code']} updated.", "success")
        return redirect(url_for("quotations.detail_quotation", quotation_id=quotation_id))

    return render_template(
        "quotations/form.html",
        enquiry=enquiry,
        quotation=quotation,
        species_list=species_list,
        rows=rows,
        valid_until=valid_until,
        notes=notes,
        status=status,
    )


@quotations_bp.route("/<int:quotation_id>")
@roles_required("Customer", "Admin", "Owner")
def detail_quotation(quotation_id):
    user = current_user()
    quotation = query_one(
        """SELECT q.*, e.enquiry_code, e.message AS enquiry_message,
                  u.full_name AS customer_name, u.email AS customer_email,
                  u.phone AS customer_phone, u.company_name, u.country,
                  c.full_name AS created_by_name
           FROM quotations q
           JOIN enquiries e ON e.id = q.enquiry_id
           JOIN users u ON u.id = q.customer_id
           JOIN users c ON c.id = q.created_by
           WHERE q.id = %s""",
        (quotation_id,),
    )
    if not quotation:
        flash("Quotation not found.", "warning")
        return redirect(url_for("quotations.list_quotations"))

    # Server-side ownership & draft visibility checks for Customers
    if user["role"] == "Customer":
        if int(quotation["customer_id"]) != int(user["id"]) or quotation["status"] == "Draft":
            abort(403)

    items = query_all(
        """SELECT qi.*, s.name AS species_name, s.category
           FROM quotation_items qi
           JOIN species s ON s.id = qi.species_id
           WHERE qi.quotation_id = %s
           ORDER BY qi.id ASC""",
        (quotation_id,),
    )
    return render_template("quotations/detail.html", quotation=quotation, items=items)


@quotations_bp.route("/<int:quotation_id>/status", methods=["POST"])
@roles_required("Admin", "Customer")
def update_status(quotation_id):
    user = current_user()
    quotation = query_one("SELECT id, quotation_code, enquiry_id, customer_id, status FROM quotations WHERE id = %s", (quotation_id,))
    if not quotation:
        flash("Quotation not found.", "warning")
        return redirect(url_for("quotations.list_quotations"))

    new_status = clean_str(request.form.get("status"), 20)
    if new_status not in QUOTATION_STATUSES:
        flash("Invalid quotation status.", "danger")
        return redirect(url_for("quotations.detail_quotation", quotation_id=quotation_id))

    if user["role"] == "Customer":
        if int(quotation["customer_id"]) != int(user["id"]):
            abort(403)
        if quotation["status"] != "Sent" or new_status not in ("Accepted", "Rejected"):
            flash("You can only accept or reject a quotation that has been sent to you.", "danger")
            return redirect(url_for("quotations.detail_quotation", quotation_id=quotation_id))
        execute("UPDATE quotations SET status = %s WHERE id = %s", (new_status, quotation_id))
        flash(f"Quotation {quotation['quotation_code']} marked as {new_status}.", "success")
        return redirect(url_for("quotations.detail_quotation", quotation_id=quotation_id))

    # Admin updates
    with transaction() as cur:
        cur.execute("UPDATE quotations SET status = %s WHERE id = %s", (new_status, quotation_id))
        if new_status == "Sent":
            cur.execute("UPDATE enquiries SET status = 'Quoted' WHERE id = %s AND status != 'Closed'", (quotation["enquiry_id"],))
    flash(f"Quotation {quotation['quotation_code']} status changed to {new_status}.", "success")
    return redirect(url_for("quotations.detail_quotation", quotation_id=quotation_id))
