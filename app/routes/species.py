from flask import Blueprint, flash, redirect, render_template, request, url_for
from psycopg import IntegrityError as PostgresIntegrityError
from pymysql.err import IntegrityError as MySQLIntegrityError

from app.auth import roles_required
from app.db import execute, query_all, query_one
from app.validators import clean_str, parse_money, parse_whole_number

species_bp = Blueprint("species", __name__, url_prefix="/manage/species")
ALLOWED_IMAGES = (
    ("species-kohaku.jpg", "Kohaku Koi Studio Photo"),
    ("species-betta.jpg", "Halfmoon Betta Studio Photo"),
    ("species-goldfish.jpg", "Ranchu Goldfish Studio Photo"),
    ("hero-koi-pond.jpg", "Koi Pond Overhead Photo"),
)


@species_bp.route("/")
@roles_required("Admin")
def list_species():
    species = query_all(
        """SELECT s.*,
                  COALESCE(SUM(CASE WHEN b.status IN ('Active', 'Growing', 'Ready') THEN b.current_quantity ELSE 0 END), 0) AS available_stock
           FROM species s
           LEFT JOIN batches b ON b.species_id = s.id
           GROUP BY s.id
           ORDER BY s.is_active DESC, s.category ASC, s.name ASC"""
    )
    return render_template("species/list.html", species_list=species)


@species_bp.route("/new", methods=["GET", "POST"])
@roles_required("Admin")
def create_species():
    form = {
        "name": "",
        "scientific_name": "",
        "category": "Koi",
        "description": "",
        "care_notes": "",
        "reference_price": "0.00",
        "min_order_qty": "10",
        "image_filename": "species-kohaku.jpg",
        "is_featured": False,
        "is_active": True,
    }
    if request.method == "POST":
        form = {
            "name": clean_str(request.form.get("name"), 120),
            "scientific_name": clean_str(request.form.get("scientific_name"), 160),
            "category": clean_str(request.form.get("category"), 80),
            "description": clean_str(request.form.get("description"), 1500),
            "care_notes": clean_str(request.form.get("care_notes"), 255),
            "reference_price": clean_str(request.form.get("reference_price"), 30),
            "min_order_qty": clean_str(request.form.get("min_order_qty"), 20),
            "image_filename": clean_str(request.form.get("image_filename"), 180) or "species-kohaku.jpg",
            "is_featured": request.form.get("is_featured") == "1",
            "is_active": request.form.get("is_active") == "1",
        }
        allowed_names = {item[0] for item in ALLOWED_IMAGES}
        if form["image_filename"] not in allowed_names:
            form["image_filename"] = "species-kohaku.jpg"

        errors = []
        if len(form["name"]) < 2:
            errors.append("Species name is required.")
        if len(form["category"]) < 2:
            errors.append("Category is required.")
        ref_price, p_err = parse_money(form["reference_price"], "Reference price")
        if p_err:
            errors.append(p_err)
        min_qty, q_err = parse_whole_number(form["min_order_qty"], "Minimum order quantity", min_value=1, max_value=100_000)
        if q_err:
            errors.append(q_err)

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("species/form.html", form=form, item=None, images=ALLOWED_IMAGES), 400

        try:
            execute(
                """INSERT INTO species
                   (name, scientific_name, category, description, care_notes, reference_price, min_order_qty, image_filename, is_featured, is_active)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    form["name"],
                    form["scientific_name"] or None,
                    form["category"],
                    form["description"] or None,
                    form["care_notes"] or None,
                    ref_price,
                    min_qty,
                    form["image_filename"],
                    1 if form["is_featured"] else 0,
                    1 if form["is_active"] else 0,
                ),
            )
        except (MySQLIntegrityError, PostgresIntegrityError):
            flash("A species with that name already exists.", "danger")
            return render_template("species/form.html", form=form, item=None, images=ALLOWED_IMAGES), 400

        flash(f"Species '{form['name']}' added to catalogue.", "success")
        return redirect(url_for("species.list_species"))

    return render_template("species/form.html", form=form, item=None, images=ALLOWED_IMAGES)


@species_bp.route("/<int:species_id>/edit", methods=["GET", "POST"])
@roles_required("Admin")
def edit_species(species_id):
    item = query_one("SELECT * FROM species WHERE id = %s", (species_id,))
    if not item:
        flash("Species not found.", "warning")
        return redirect(url_for("species.list_species"))

    form = {
        "name": item["name"],
        "scientific_name": item["scientific_name"] or "",
        "category": item["category"],
        "description": item["description"] or "",
        "care_notes": item["care_notes"] or "",
        "reference_price": f"{item['reference_price']:.2f}",
        "min_order_qty": str(item["min_order_qty"]),
        "image_filename": item["image_filename"] or "species-kohaku.jpg",
        "is_featured": bool(item["is_featured"]),
        "is_active": bool(item["is_active"]),
    }
    if request.method == "POST":
        form = {
            "name": clean_str(request.form.get("name"), 120),
            "scientific_name": clean_str(request.form.get("scientific_name"), 160),
            "category": clean_str(request.form.get("category"), 80),
            "description": clean_str(request.form.get("description"), 1500),
            "care_notes": clean_str(request.form.get("care_notes"), 255),
            "reference_price": clean_str(request.form.get("reference_price"), 30),
            "min_order_qty": clean_str(request.form.get("min_order_qty"), 20),
            "image_filename": clean_str(request.form.get("image_filename"), 180) or "species-kohaku.jpg",
            "is_featured": request.form.get("is_featured") == "1",
            "is_active": request.form.get("is_active") == "1",
        }
        allowed_names = {img[0] for img in ALLOWED_IMAGES}
        if form["image_filename"] not in allowed_names:
            form["image_filename"] = "species-kohaku.jpg"

        errors = []
        if len(form["name"]) < 2:
            errors.append("Species name is required.")
        if len(form["category"]) < 2:
            errors.append("Category is required.")
        ref_price, p_err = parse_money(form["reference_price"], "Reference price")
        if p_err:
            errors.append(p_err)
        min_qty, q_err = parse_whole_number(form["min_order_qty"], "Minimum order quantity", min_value=1, max_value=100_000)
        if q_err:
            errors.append(q_err)

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("species/form.html", form=form, item=item, images=ALLOWED_IMAGES), 400

        try:
            execute(
                """UPDATE species
                   SET name = %s, scientific_name = %s, category = %s, description = %s,
                       care_notes = %s, reference_price = %s, min_order_qty = %s,
                       image_filename = %s, is_featured = %s, is_active = %s
                   WHERE id = %s""",
                (
                    form["name"],
                    form["scientific_name"] or None,
                    form["category"],
                    form["description"] or None,
                    form["care_notes"] or None,
                    ref_price,
                    min_qty,
                    form["image_filename"],
                    1 if form["is_featured"] else 0,
                    1 if form["is_active"] else 0,
                    species_id,
                ),
            )
        except (MySQLIntegrityError, PostgresIntegrityError):
            flash("Another species already uses that name.", "danger")
            return render_template("species/form.html", form=form, item=item, images=ALLOWED_IMAGES), 400

        flash(f"Species '{form['name']}' updated.", "success")
        return redirect(url_for("species.list_species"))

    return render_template("species/form.html", form=form, item=item, images=ALLOWED_IMAGES)
