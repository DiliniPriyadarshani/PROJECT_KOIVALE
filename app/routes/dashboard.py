from datetime import date, timedelta
from flask import Blueprint, render_template

from app.auth import current_user, login_required
from app.db import query_all, query_one

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/dashboard")


@dashboard_bp.route("/")
@login_required
def index():
    user = current_user()
    role = user["role"]

    if role == "Customer":
        summary = query_one(
            """SELECT
                 (SELECT COUNT(*) FROM enquiries WHERE customer_id = %s) AS total_enquiries,
                 (SELECT COUNT(*) FROM enquiries WHERE customer_id = %s AND status IN ('New', 'In review')) AS pending_enquiries,
                 (SELECT COUNT(*) FROM quotations WHERE customer_id = %s AND status != 'Draft') AS total_quotations,
                 (SELECT COUNT(*) FROM quotations WHERE customer_id = %s AND status = 'Sent') AS awaiting_response""",
            (user["id"], user["id"], user["id"], user["id"]),
        )
        recent_enquiries = query_all(
            """SELECT id, enquiry_code, status, created_at
               FROM enquiries WHERE customer_id = %s
               ORDER BY id DESC LIMIT 5""",
            (user["id"],),
        )
        recent_quotations = query_all(
            """SELECT id, quotation_code, grand_total, valid_until, status
               FROM quotations WHERE customer_id = %s AND status != 'Draft'
               ORDER BY id DESC LIMIT 5""",
            (user["id"],),
        )
        return render_template(
            "dashboard/index.html",
            user=user,
            summary=summary,
            recent_enquiries=recent_enquiries,
            recent_quotations=recent_quotations,
        )

    # Farm staff roles (Admin, Owner, Employee)
    thirty_days_ago = date.today() - timedelta(days=30)
    summary = query_one(
        """SELECT
             (SELECT COUNT(*) FROM tanks WHERE status = 'Active') AS active_tanks,
             (SELECT COUNT(*) FROM batches WHERE status IN ('Active', 'Growing', 'Ready')) AS active_batches,
             (SELECT COALESCE(SUM(current_quantity), 0) FROM batches WHERE status IN ('Active', 'Growing', 'Ready')) AS total_stock,
             (SELECT COALESCE(SUM(count), 0) FROM mortality_records WHERE record_date >= %s) AS mortality_30d,
             (SELECT COUNT(*) FROM enquiries WHERE status IN ('New', 'In review')) AS open_enquiries,
             (SELECT COUNT(*) FROM quotations WHERE status = 'Sent') AS sent_quotations""",
        (thirty_days_ago,),
    )
    recent_mortality = query_all(
        """SELECT m.id, m.record_date, m.count, m.cause_note, b.batch_code, s.name AS species_name
           FROM mortality_records m
           JOIN batches b ON b.id = m.batch_id
           JOIN species s ON s.id = b.species_id
           ORDER BY m.record_date DESC, m.id DESC LIMIT 5"""
    )
    recent_enquiries = []
    if role in ("Admin", "Owner"):
        recent_enquiries = query_all(
            """SELECT e.id, e.enquiry_code, e.status, e.created_at, u.full_name AS customer_name
               FROM enquiries e JOIN users u ON u.id = e.customer_id
               ORDER BY e.id DESC LIMIT 5"""
        )
    return render_template(
        "dashboard/index.html",
        user=user,
        summary=summary,
        recent_mortality=recent_mortality,
        recent_enquiries=recent_enquiries,
    )
