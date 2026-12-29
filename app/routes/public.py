from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.auth import current_user, login_required, roles_required
from app.db import execute, query_all, query_one
from app.validators import clean_str, is_valid_email

public_bp = Blueprint("public", __name__)
CONTACT_STATUSES = ("New", "Replied")


@public_bp.route("/")
def home():
    featured_species = query_all(
        """SELECT s.id, s.name, s.scientific_name, s.category, s.description,
                  s.reference_price, s.min_order_qty, s.image_filename,
                  COALESCE(SUM(CASE WHEN b.status IN ('Active', 'Growing', 'Ready') THEN b.current_quantity ELSE 0 END), 0) AS available_qty
           FROM species s
           LEFT JOIN batches b ON b.species_id = s.id
           WHERE s.is_active = 1 AND s.is_featured = 1
           GROUP BY s.id
           ORDER BY s.name ASC
           LIMIT 3"""
    )
    stats = query_one(
        """SELECT
             (SELECT COUNT(*) FROM tanks WHERE status = 'Active') AS active_tanks,
             (SELECT COUNT(*) FROM species WHERE is_active = 1) AS species_count,
             (SELECT COALESCE(SUM(current_quantity), 0) FROM batches WHERE status IN ('Active', 'Growing', 'Ready')) AS live_stock"""
    ) or {"active_tanks": 0, "species_count": 0, "live_stock": 0}
    return render_template("public/home.html", featured_species=featured_species, stats=stats)


@public_bp.route("/about")
def about():
    return render_template("public/about.html")


@public_bp.route("/explore")
def explore():
    category = clean_str(request.args.get("category"), 80)
    search = clean_str(request.args.get("q"), 100)

    conditions = ["s.is_active = 1"]
    params = []
    if category:
        conditions.append("s.category = %s")
        params.append(category)
    if search:
        conditions.append("(LOWER(s.name) LIKE LOWER(%s) OR LOWER(s.scientific_name) LIKE LOWER(%s) OR LOWER(s.description) LIKE LOWER(%s))")
        like = f"%{search}%"
        params.extend([like, like, like])

    where = "WHERE " + " AND ".join(conditions)

    species_list = query_all(
        f"""SELECT s.id, s.name, s.scientific_name, s.category, s.description, s.care_notes,
                   s.reference_price, s.min_order_qty, s.image_filename,
                   COALESCE(SUM(CASE WHEN b.status IN ('Active', 'Growing', 'Ready') THEN b.current_quantity ELSE 0 END), 0) AS available_qty
            FROM species s
            LEFT JOIN batches b ON b.species_id = s.id
            {where}
            GROUP BY s.id
            ORDER BY s.is_featured DESC, s.name ASC""",
        tuple(params),
    )
    categories = [r["category"] for r in query_all("SELECT DISTINCT category FROM species WHERE is_active = 1 ORDER BY category ASC")]
    return render_template(
        "public/explore.html",
        species_list=species_list,
        categories=categories,
        selected_category=category,
        search=search,
    )


@public_bp.route("/explore/<int:species_id>")
def species_detail(species_id):
    item = query_one(
        """SELECT s.*,
                  COALESCE(SUM(CASE WHEN b.status IN ('Active', 'Growing', 'Ready') THEN b.current_quantity ELSE 0 END), 0) AS available_qty,
                  COUNT(DISTINCT CASE WHEN b.status IN ('Active', 'Growing', 'Ready') THEN b.id END) AS batch_count
           FROM species s
           LEFT JOIN batches b ON b.species_id = s.id
           WHERE s.id = %s AND s.is_active = 1
           GROUP BY s.id""",
        (species_id,),
    )
    if not item:
        flash("That fish variety could not be found.", "warning")
        return redirect(url_for("public.explore"))
    return render_template("public/species_detail.html", item=item)


@public_bp.route("/contact", methods=["GET", "POST"])
def contact():
    user = current_user()

    # Admin sees the customer/visitor message inbox instead of the send form.
    if user and user["role"] == "Admin":
        status_filter = clean_str(request.args.get("status"), 20)
        params = []
        where = ""
        if status_filter in CONTACT_STATUSES:
            where = "WHERE cm.status = %s"
            params.append(status_filter)

        messages = query_all(
            f"""SELECT cm.*, u.role AS sender_role, r.full_name AS replied_by_name
                FROM contact_messages cm
                LEFT JOIN users u ON u.id = cm.user_id
                LEFT JOIN users r ON r.id = cm.replied_by
                {where}
                ORDER BY (cm.status = 'New') DESC, cm.created_at DESC, cm.id DESC""",
            tuple(params),
        )
        counts = query_one(
            """SELECT
                 COUNT(*) AS total_count,
                 COALESCE(SUM(CASE WHEN status = 'New' THEN 1 ELSE 0 END), 0) AS new_count,
                 COALESCE(SUM(CASE WHEN status = 'Replied' THEN 1 ELSE 0 END), 0) AS replied_count
               FROM contact_messages"""
        ) or {"total_count": 0, "new_count": 0, "replied_count": 0}
        return render_template(
            "public/contact.html",
            is_admin_inbox=True,
            messages=messages,
            counts=counts,
            status_filter=status_filter,
            statuses=CONTACT_STATUSES,
            form={"sender_name": "", "sender_email": "", "subject": "", "message": ""},
            my_messages=[],
        )

    # Visitors & Customers (and other signed-in roles) see the Send a Message form.
    form = {
        "sender_name": user["full_name"] if user else "",
        "sender_email": user["email"] if user else "",
        "subject": "",
        "message": "",
    }
    my_messages = []
    if user:
        my_messages = query_all(
            """SELECT cm.*, r.full_name AS replied_by_name
               FROM contact_messages cm
               LEFT JOIN users r ON r.id = cm.replied_by
               WHERE cm.user_id = %s OR LOWER(cm.sender_email) = %s
               ORDER BY cm.created_at DESC, cm.id DESC""",
            (user["id"], user["email"].lower()),
        )

    if request.method == "POST":
        form = {
            "sender_name": clean_str(request.form.get("sender_name"), 120),
            "sender_email": clean_str(request.form.get("sender_email"), 160).lower(),
            "subject": clean_str(request.form.get("subject"), 160),
            "message": clean_str(request.form.get("message"), 2000),
        }
        # If logged in, keep the sender's account email so replies always route back cleanly.
        if user:
            form["sender_email"] = user["email"].lower()

        errors = []
        if len(form["sender_name"]) < 2:
            errors.append("Please enter your name.")
        if not is_valid_email(form["sender_email"]):
            errors.append("Please enter a valid email address.")
        if len(form["subject"]) < 3:
            errors.append("Please include a short subject.")
        if len(form["message"]) < 10:
            errors.append("Please write a message of at least 10 characters.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template(
                "public/contact.html",
                is_admin_inbox=False,
                form=form,
                my_messages=my_messages,
            ), 400

        execute(
            """INSERT INTO contact_messages (user_id, sender_name, sender_email, subject, message, status)
               VALUES (%s, %s, %s, %s, %s, 'New')""",
            (user["id"] if user else None, form["sender_name"], form["sender_email"], form["subject"], form["message"]),
        )
        flash("Thank you for reaching out. Your message has been sent to the Admin.", "success")
        return redirect(url_for("public.contact"))

    return render_template(
        "public/contact.html",
        is_admin_inbox=False,
        form=form,
        my_messages=my_messages,
    )


@public_bp.route("/contact/messages/<int:msg_id>", methods=["GET"])
@login_required
def contact_message_detail(msg_id):
    user = current_user()
    msg = query_one(
        """SELECT cm.*, u.role AS sender_role, u.company_name AS sender_company,
                  r.full_name AS replied_by_name
           FROM contact_messages cm
           LEFT JOIN users u ON u.id = cm.user_id
           LEFT JOIN users r ON r.id = cm.replied_by
           WHERE cm.id = %s""",
        (msg_id,),
    )
    if not msg:
        flash("Message not found.", "warning")
        return redirect(url_for("public.contact"))

    is_owner = (msg["user_id"] is not None and int(msg["user_id"]) == int(user["id"])) or (
        (msg["sender_email"] or "").lower() == user["email"].lower()
    )
    if user["role"] != "Admin" and not is_owner:
        abort(403)

    return render_template("public/contact_message_detail.html", msg=msg)


@public_bp.route("/contact/messages/<int:msg_id>/reply", methods=["POST"])
@roles_required("Admin")
def reply_contact_message(msg_id):
    user = current_user()
    msg = query_one("SELECT id, sender_name, subject FROM contact_messages WHERE id = %s", (msg_id,))
    if not msg:
        flash("Message not found.", "warning")
        return redirect(url_for("public.contact"))

    reply_text = clean_str(request.form.get("admin_reply"), 2000)
    if len(reply_text) < 2:
        flash("Please type a reply message before sending.", "danger")
        return redirect(url_for("public.contact_message_detail", msg_id=msg_id))

    execute(
        """UPDATE contact_messages
           SET admin_reply = %s, replied_by = %s, replied_at = CURRENT_TIMESTAMP, status = 'Replied'
           WHERE id = %s""",
        (reply_text, user["id"], msg_id),
    )
    flash(f"Reply sent to {msg['sender_name']}. They can now view it on their Contact page.", "success")
    return redirect(url_for("public.contact_message_detail", msg_id=msg_id))
