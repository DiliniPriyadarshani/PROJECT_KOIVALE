from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.auth import current_user, roles_required
from app.db import query_all, transaction
from app.validators import ADJUSTMENT_TYPES, clean_str, parse_whole_number

stock_bp = Blueprint("stock", __name__, url_prefix="/stock")


@stock_bp.route("/")
@roles_required("Admin", "Owner", "Employee")
def list_stock():
    species_summary = query_all(
        """SELECT s.id, s.name, s.category, s.reference_price,
                  COUNT(DISTINCT CASE WHEN b.status IN ('Active', 'Growing', 'Ready') THEN b.id END) AS active_batches,
                  COALESCE(SUM(CASE WHEN b.status IN ('Active', 'Growing', 'Ready') THEN b.current_quantity ELSE 0 END), 0) AS available_qty
           FROM species s
           LEFT JOIN batches b ON b.species_id = s.id
           WHERE s.is_active = 1
           GROUP BY s.id
           ORDER BY s.category ASC, s.name ASC"""
    )

    batch_stock = query_all(
        """SELECT b.id, b.batch_code, b.current_quantity, b.initial_quantity, b.status,
                  s.name AS species_name, s.category,
                  t.code AS tank_code, t.name AS tank_name
           FROM batches b
           JOIN species s ON s.id = b.species_id
           JOIN tanks t ON t.id = b.tank_id
           WHERE b.status != 'Closed'
           ORDER BY s.name ASC, b.batch_code ASC"""
    )

    adjustments = query_all(
        """SELECT a.*, b.batch_code, s.name AS species_name, u.full_name AS adjusted_by_name
           FROM stock_adjustments a
           JOIN batches b ON b.id = a.batch_id
           JOIN species s ON s.id = b.species_id
           JOIN users u ON u.id = a.adjusted_by
           ORDER BY a.created_at DESC, a.id DESC
           LIMIT 30"""
    )

    total_available = sum(int(row["available_qty"]) for row in species_summary)
    return render_template(
        "stock/list.html",
        species_summary=species_summary,
        batch_stock=batch_stock,
        adjustments=adjustments,
        total_available=total_available,
        adjustment_types=ADJUSTMENT_TYPES,
    )


@stock_bp.route("/adjust", methods=["POST"])
@roles_required("Admin")
def adjust_stock():
    user = current_user()
    batch_id, b_err = parse_whole_number(request.form.get("batch_id"), "Batch", min_value=1)
    adj_type = clean_str(request.form.get("adjustment_type"), 16)
    min_qty = 0 if adj_type == "Set" else 1
    qty_val, q_err = parse_whole_number(request.form.get("quantity"), "Quantity", min_value=min_qty, max_value=1_000_000)
    reason = clean_str(request.form.get("reason"), 255)

    errors = []
    if b_err:
        errors.append(b_err)
    if adj_type not in ADJUSTMENT_TYPES:
        errors.append("Invalid adjustment type.")
    if q_err:
        errors.append(q_err)
    if len(reason) < 5:
        errors.append("Please provide a clear reason (at least 5 characters) for this manual stock adjustment.")

    if errors:
        for e in errors:
            flash(e, "danger")
        return redirect(url_for("stock.list_stock"))

    try:
        with transaction() as cur:
            cur.execute(
                "SELECT id, batch_code, current_quantity, status FROM batches WHERE id = %s FOR UPDATE",
                (batch_id,),
            )
            batch = cur.fetchone()
            if not batch:
                raise ValueError("Selected batch was not found.")
            if batch["status"] == "Closed":
                raise ValueError("Cannot adjust stock on a closed batch.")

            prev_qty = int(batch["current_quantity"])
            if adj_type == "Add":
                new_qty = prev_qty + qty_val
                delta = qty_val
            elif adj_type == "Subtract":
                if qty_val > prev_qty:
                    raise ValueError(
                        f"Cannot subtract {qty_val:,} fish from {batch['batch_code']} (only {prev_qty:,} available)."
                    )
                new_qty = prev_qty - qty_val
                delta = -qty_val
            else:  # Set
                new_qty = qty_val
                delta = new_qty - prev_qty

            cur.execute(
                "UPDATE batches SET current_quantity = %s WHERE id = %s",
                (new_qty, batch_id),
            )
            cur.execute(
                """INSERT INTO stock_adjustments
                   (batch_id, adjustment_type, quantity_change, previous_quantity, new_quantity, reason, adjusted_by)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (batch_id, adj_type, delta, prev_qty, new_qty, reason, user["id"]),
            )
    except ValueError as err:
        flash(str(err), "danger")
        return redirect(url_for("stock.list_stock"))

    flash(
        f"Stock updated for {batch['batch_code']}: {prev_qty:,} → {new_qty:,} ({delta:+d}). Reason logged.",
        "success",
    )
    return redirect(url_for("stock.list_stock"))
