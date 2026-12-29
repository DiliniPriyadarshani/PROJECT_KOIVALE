from datetime import date
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.auth import current_user, roles_required
from app.db import execute, query_all, query_one, transaction
from app.validators import ENQUIRY_STATUSES, clean_str, parse_whole_number

enquiries_bp = Blueprint("enquiries", __name__, url_prefix="/enquiries")


def _next_enquiry_code():
    year = date.today().year
    row = query_one("SELECT COUNT(*) AS cnt FROM enquiries WHERE enquiry_code LIKE %s", (f"ENQ-{year}-%",))
    seq = int(row["cnt"]) + 1 if row else 1
    return f"ENQ-{year}-{seq:03d}"


@enquiries_bp.route("/")
@roles_required("Customer", "Admin", "Owner")
def list_enquiries():
    user = current_user()
    status_filter = clean_str(request.args.get("status"), 20)
    conditions = []
    params = []

    # Customers strictly see only their own enquiries.
    if user["role"] == "Customer":
        conditions.append("e.customer_id = %s")
        params.append(user["id"])

    if status_filter in ENQUIRY_STATUSES:
        conditions.append("e.status = %s")
        params.append(status_filter)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

    enquiries = query_all(
        f"""SELECT e.*, u.full_name AS customer_name, u.company_name, u.country,
                   COUNT(DISTINCT ei.id) AS item_count,
                   COALESCE(SUM(ei.quantity), 0) AS total_qty,
                   (SELECT q.id FROM quotations q WHERE q.enquiry_id = e.id ORDER BY q.id DESC LIMIT 1) AS latest_quotation_id
            FROM enquiries e
            JOIN users u ON u.id = e.customer_id
            LEFT JOIN enquiry_items ei ON ei.enquiry_id = e.id
            {where}
            GROUP BY e.id, u.full_name, u.company_name, u.country
            ORDER BY e.created_at DESC, e.id DESC""",
        tuple(params),
    )
    return render_template(
        "enquiries/list.html",
        enquiries=enquiries,
        status_filter=status_filter,
        statuses=ENQUIRY_STATUSES,
    )


@enquiries_bp.route("/new", methods=["GET", "POST"])
@roles_required("Customer")
def create_enquiry():
    user = current_user()
    species_list = query_all(
        """SELECT s.id, s.name, s.category, s.reference_price, s.min_order_qty,
                  COALESCE(SUM(CASE WHEN b.status IN ('Active', 'Growing', 'Ready') THEN b.current_quantity ELSE 0 END), 0) AS available_qty
           FROM species s
           LEFT JOIN batches b ON b.species_id = s.id
           WHERE s.is_active = 1
           GROUP BY s.id
           ORDER BY s.category ASC, s.name ASC"""
    )

    preselect = clean_str(request.args.get("species_id"), 12)
    initial_rows = [{"species_id": preselect if preselect.isdigit() else "", "quantity": ""}]
    message = ""

    if request.method == "POST":
        message = clean_str(request.form.get("message"), 1500)
        raw_species = request.form.getlist("species_id[]")
        raw_qtys = request.form.getlist("quantity[]")

        parsed_items = []
        initial_rows = []
        errors = []
        active_ids = {int(s["id"]) for s in species_list}

        if not raw_species or len(raw_species) != len(raw_qtys):
            errors.append("Please add at least one fish item to your enquiry.")
        else:
            for idx, (sp_raw, qty_raw) in enumerate(zip(raw_species, raw_qtys), start=1):
                initial_rows.append({"species_id": clean_str(sp_raw, 12), "quantity": clean_str(qty_raw, 20)})
                sp_id, sp_err = parse_whole_number(sp_raw, f"Item {idx} species", min_value=1)
                qty, q_err = parse_whole_number(qty_raw, f"Item {idx} quantity", min_value=1, max_value=1_000_000)
                if sp_err:
                    errors.append(sp_err)
                elif sp_id not in active_ids:
                    errors.append(f"Item {idx} species is no longer available.")
                if q_err:
                    errors.append(q_err)
                if not sp_err and not q_err and sp_id in active_ids:
                    parsed_items.append((sp_id, qty))

        if not errors and not parsed_items:
            errors.append("Please include at least one valid fish item.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template(
                "enquiries/form.html",
                species_list=species_list,
                rows=initial_rows or [{"species_id": "", "quantity": ""}],
                message=message,
            ), 400

        code = _next_enquiry_code()
        with transaction() as cur:
            cur.execute(
                """INSERT INTO enquiries (enquiry_code, customer_id, message, status)
                   VALUES (%s, %s, %s, 'New')""",
                (code, user["id"], message or None),
            )
            enq_id = cur.lastrowid
            # Merge duplicate species lines cleanly if submitted twice
            merged = {}
            for sp_id, qty in parsed_items:
                merged[sp_id] = merged.get(sp_id, 0) + qty
            for sp_id, qty in merged.items():
                cur.execute(
                    "INSERT INTO enquiry_items (enquiry_id, species_id, quantity) VALUES (%s, %s, %s)",
                    (enq_id, sp_id, qty),
                )

        flash(f"Enquiry {code} submitted! Our team will review it and send a quotation.", "success")
        return redirect(url_for("enquiries.detail_enquiry", enquiry_id=enq_id))

    return render_template("enquiries/form.html", species_list=species_list, rows=initial_rows, message=message)


@enquiries_bp.route("/<int:enquiry_id>")
@roles_required("Customer", "Admin", "Owner")
def detail_enquiry(enquiry_id):
    user = current_user()
    enquiry = query_one(
        """SELECT e.*, u.full_name AS customer_name, u.email AS customer_email,
                  u.phone AS customer_phone, u.company_name, u.country
           FROM enquiries e
           JOIN users u ON u.id = e.customer_id
           WHERE e.id = %s""",
        (enquiry_id,),
    )
    if not enquiry:
        flash("Enquiry not found.", "warning")
        return redirect(url_for("enquiries.list_enquiries"))

    # Server-side ownership check for Customers
    if user["role"] == "Customer" and int(enquiry["customer_id"]) != int(user["id"]):
        abort(403)

    items = query_all(
        """SELECT ei.*, s.name AS species_name, s.category, s.reference_price,
                  COALESCE((SELECT SUM(b.current_quantity)
                            FROM batches b
                            WHERE b.species_id = s.id AND b.status IN ('Active', 'Growing', 'Ready')), 0) AS available_qty
           FROM enquiry_items ei
           JOIN species s ON s.id = ei.species_id
           WHERE ei.enquiry_id = %s
           ORDER BY ei.id ASC""",
        (enquiry_id,),
    )

    if user["role"] == "Customer":
        quotations = query_all(
            """SELECT id, quotation_code, grand_total, valid_until, status, created_at
               FROM quotations
               WHERE enquiry_id = %s AND customer_id = %s AND status != 'Draft'
               ORDER BY id DESC""",
            (enquiry_id, user["id"]),
        )
    else:
        quotations = query_all(
            """SELECT id, quotation_code, grand_total, valid_until, status, created_at
               FROM quotations
               WHERE enquiry_id = %s
               ORDER BY id DESC""",
            (enquiry_id,),
        )

    return render_template(
        "enquiries/detail.html",
        enquiry=enquiry,
        items=items,
        quotations=quotations,
        statuses=ENQUIRY_STATUSES,
    )


@enquiries_bp.route("/<int:enquiry_id>/status", methods=["POST"])
@roles_required("Admin")
def update_status(enquiry_id):
    enquiry = query_one("SELECT id, enquiry_code FROM enquiries WHERE id = %s", (enquiry_id,))
    if not enquiry:
        flash("Enquiry not found.", "warning")
        return redirect(url_for("enquiries.list_enquiries"))

    new_status = clean_str(request.form.get("status"), 20)
    admin_note = clean_str(request.form.get("admin_note"), 1000)

    if new_status not in ENQUIRY_STATUSES:
        flash("Invalid enquiry status.", "danger")
        return redirect(url_for("enquiries.detail_enquiry", enquiry_id=enquiry_id))

    execute(
        "UPDATE enquiries SET status = %s, admin_note = %s WHERE id = %s",
        (new_status, admin_note or None, enquiry_id),
    )
    flash(f"Enquiry {enquiry['enquiry_code']} updated to '{new_status}'.", "success")
    return redirect(url_for("enquiries.detail_enquiry", enquiry_id=enquiry_id))
