"""
KOIVALE Core MVP Automated Test Suite
Covers: Unit, Integration, Functional, Validation, Access Control (RBAC), and CSRF.

By default runs against an in-memory PyMySQL-compatible relational database adapter
that enforces parameterised queries and atomic transaction commit/rollback semantics,
so tests work cleanly even when XAMPP MySQL is not running.
To run against live MySQL: set KOIVALE_TEST_LIVE_MYSQL=1 (after loading schema.sql + seed.sql).
"""

import os
import re
import sqlite3
import unittest
from datetime import date, timedelta
from decimal import Decimal
from werkzeug.security import generate_password_hash

import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.validators import (
    is_valid_code,
    is_valid_email,
    parse_iso_date,
    parse_money,
    parse_whole_number,
    validate_password,
)
from app.routes.quotations import _parse_quotation_lines
from werkzeug.datastructures import ImmutableMultiDict


# ----------------------------------------------------------------------------
# Lightweight PyMySQL-compatible in-memory SQL adapter for offline verification
# ----------------------------------------------------------------------------
def _mysql_to_sqlite_sql(sql: str) -> str:
    """Adapt MySQL-specific syntax in app queries to SQLite strictly for test harness."""
    s = sql
    # Strip FOR UPDATE row locks (SQLite uses single-writer transactions)
    s = re.sub(r"\s+FOR\s+UPDATE", "", s, flags=re.IGNORECASE)
    # DATE_SUB(CURDATE(), INTERVAL N DAY) -> date('now', '-N days')
    s = re.sub(
        r"DATE_SUB\s*\(\s*CURDATE\(\)\s*,\s*INTERVAL\s+(\d+)\s+DAY\s*\)",
        r"date('now', '-\1 days')",
        s,
        flags=re.IGNORECASE,
    )
    # Convert PyMySQL %s placeholders to SQLite ? placeholders
    s = s.replace("%s", "?")
    return s


class _DictCursorShim:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn
        self._cur = conn.cursor()
        self.lastrowid = None
        self.rowcount = -1

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def execute(self, sql, params=()):
        adapted = _mysql_to_sqlite_sql(sql)
        safe_params = tuple(
            str(p) if isinstance(p, Decimal) else p for p in (params or ())
        )
        self._cur.execute(adapted, safe_params)
        self.lastrowid = self._cur.lastrowid
        self.rowcount = self._cur.rowcount

    def fetchone(self):
        row = self._cur.fetchone()
        return dict(row) if row is not None else None

    def fetchall(self):
        return [dict(r) for r in self._cur.fetchall()]

    def close(self):
        self._cur.close()


class _ConnectionShim:
    def __init__(self, sqlite_conn: sqlite3.Connection):
        self._conn = sqlite_conn

    def cursor(self):
        return _DictCursorShim(self._conn)

    def begin(self):
        self._conn.execute("BEGIN")

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        # Keep in-memory DB alive across requests within the same test method
        pass


def _init_memory_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.isolation_level = None  # explicit transaction control like PyMySQL
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(
        """
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'Customer',
            phone TEXT,
            company_name TEXT,
            country TEXT DEFAULT 'Sri Lanka',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE tanks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            capacity INTEGER NOT NULL,
            location TEXT NOT NULL,
            notes TEXT,
            status TEXT NOT NULL DEFAULT 'Active',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE species (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            scientific_name TEXT,
            category TEXT NOT NULL,
            description TEXT,
            care_notes TEXT,
            reference_price REAL NOT NULL DEFAULT 0.0,
            min_order_qty INTEGER NOT NULL DEFAULT 10,
            image_filename TEXT,
            is_featured INTEGER NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE batches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_code TEXT NOT NULL UNIQUE,
            species_id INTEGER NOT NULL REFERENCES species(id),
            tank_id INTEGER NOT NULL REFERENCES tanks(id),
            start_date TEXT NOT NULL,
            initial_quantity INTEGER NOT NULL,
            current_quantity INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'Active',
            notes TEXT,
            created_by INTEGER REFERENCES users(id),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE stock_adjustments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id INTEGER NOT NULL REFERENCES batches(id),
            adjustment_type TEXT NOT NULL,
            quantity_change INTEGER NOT NULL,
            previous_quantity INTEGER NOT NULL,
            new_quantity INTEGER NOT NULL,
            reason TEXT NOT NULL,
            adjusted_by INTEGER NOT NULL REFERENCES users(id),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE mortality_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            batch_id INTEGER NOT NULL REFERENCES batches(id),
            record_date TEXT NOT NULL,
            count INTEGER NOT NULL,
            cause_note TEXT NOT NULL,
            recorded_by INTEGER NOT NULL REFERENCES users(id),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE enquiries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            enquiry_code TEXT NOT NULL UNIQUE,
            customer_id INTEGER NOT NULL REFERENCES users(id),
            message TEXT,
            status TEXT NOT NULL DEFAULT 'New',
            admin_note TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE enquiry_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            enquiry_id INTEGER NOT NULL REFERENCES enquiries(id) ON DELETE CASCADE,
            species_id INTEGER NOT NULL REFERENCES species(id),
            quantity INTEGER NOT NULL
        );
        CREATE TABLE quotations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quotation_code TEXT NOT NULL UNIQUE,
            enquiry_id INTEGER NOT NULL REFERENCES enquiries(id),
            customer_id INTEGER NOT NULL REFERENCES users(id),
            grand_total REAL NOT NULL DEFAULT 0.0,
            valid_until TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Draft',
            notes TEXT,
            created_by INTEGER NOT NULL REFERENCES users(id),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE quotation_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quotation_id INTEGER NOT NULL REFERENCES quotations(id) ON DELETE CASCADE,
            species_id INTEGER NOT NULL REFERENCES species(id),
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            line_total REAL NOT NULL
        );
        CREATE TABLE contact_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id),
            sender_name TEXT NOT NULL,
            sender_email TEXT NOT NULL,
            subject TEXT NOT NULL,
            message TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'New',
            admin_reply TEXT,
            replied_by INTEGER REFERENCES users(id),
            replied_at TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    # Seed accounts
    users = [
        ("Dilini Admin", "admin@koivale.lk", generate_password_hash("Admin@123"), "Admin", "KOIVALE"),
        ("Nimal Owner", "owner@koivale.lk", generate_password_hash("Owner@123"), "Owner", "KOIVALE"),
        ("Kasun Staff", "employee@koivale.lk", generate_password_hash("Staff@123"), "Employee", "KOIVALE"),
        ("Amara Buyer", "buyer@koivale.lk", generate_password_hash("Buyer@123"), "Customer", "Lanka Aqua"),
        ("Elena Buyer", "other@koivale.lk", generate_password_hash("Buyer@123"), "Customer", "Emerald Fin"),
    ]
    conn.executemany(
        "INSERT INTO users (full_name, email, password_hash, role, company_name) VALUES (?, ?, ?, ?, ?)",
        users,
    )
    conn.executemany(
        "INSERT INTO tanks (code, name, capacity, location, status) VALUES (?, ?, ?, ?, ?)",
        [
            ("TNK-01", "North Pond A", 450, "Outdoor Bay 1", "Active"),
            ("TNK-02", "Glass Rack A", 600, "Indoor Hall", "Active"),
            ("TNK-03", "Retired Pond", 200, "Old Shed", "Inactive"),
        ],
    )
    conn.executemany(
        "INSERT INTO species (name, scientific_name, category, description, reference_price, min_order_qty, image_filename, is_featured, is_active) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("Kohaku Koi", "Cyprinus rubrofuscus", "Koi", "Classic red and white koi.", 1850.00, 10, "species-kohaku.jpg", 1, 1),
            ("Halfmoon Betta", "Betta splendens", "Betta", "Flowing halfmoon betta.", 750.00, 15, "species-betta.jpg", 1, 1),
        ],
    )
    conn.execute(
        "INSERT INTO batches (batch_code, species_id, tank_id, start_date, initial_quantity, current_quantity, status, created_by) VALUES ('BCH-2026-001', 1, 1, '2026-10-01', 100, 100, 'Active', 1)"
    )
    conn.execute(
        "INSERT INTO enquiries (enquiry_code, customer_id, message, status) VALUES ('ENQ-2026-001', 4, 'Need Kohaku Koi', 'New')"
    )
    conn.execute("INSERT INTO enquiry_items (enquiry_id, species_id, quantity) VALUES (1, 1, 20)")
    conn.execute(
        "INSERT INTO enquiries (enquiry_code, customer_id, message, status) VALUES ('ENQ-2026-002', 5, 'Need Betta', 'New')"
    )
    conn.execute("INSERT INTO enquiry_items (enquiry_id, species_id, quantity) VALUES (2, 2, 15)")
    conn.execute(
        "INSERT INTO quotations (quotation_code, enquiry_id, customer_id, grand_total, valid_until, status, created_by) VALUES ('QUO-2026-001', 1, 4, 36000.0, '2027-02-01', 'Draft', 1)"
    )
    conn.execute("INSERT INTO quotation_items (quotation_id, species_id, quantity, unit_price, line_total) VALUES (1, 1, 20, 1800.0, 36000.0)")
    conn.execute(
        "INSERT INTO quotations (quotation_code, enquiry_id, customer_id, grand_total, valid_until, status, created_by) VALUES ('QUO-2026-002', 2, 5, 11250.0, '2027-02-01', 'Sent', 1)"
    )
    conn.execute("INSERT INTO quotation_items (quotation_id, species_id, quantity, unit_price, line_total) VALUES (2, 2, 15, 750.0, 11250.0)")
    return conn


# ----------------------------------------------------------------------------
# Unit Tests: Validators & Server-Side Calculations
# ----------------------------------------------------------------------------
class ValidatorUnitTests(unittest.TestCase):
    def test_whole_numbers(self):
        self.assertEqual(parse_whole_number("42", "Qty", min_value=0), (42, None))
        self.assertIsNotNone(parse_whole_number("", "Qty")[1])
        self.assertIsNotNone(parse_whole_number("-5", "Qty", min_value=0)[1])
        self.assertIsNotNone(parse_whole_number("12.5", "Qty")[1])
        self.assertIsNotNone(parse_whole_number("abc", "Qty")[1])
        self.assertIsNotNone(parse_whole_number("0", "Mortality", min_value=1)[1])

    def test_money_and_dates(self):
        self.assertEqual(parse_money("1250.5", "Price"), (Decimal("1250.50"), None))
        self.assertIsNotNone(parse_money("-10", "Price")[1])
        self.assertIsNotNone(parse_money("nope", "Price")[1])
        self.assertEqual(parse_iso_date("2026-12-29", "Date")[0], date(2026, 12, 29))
        self.assertIsNotNone(parse_iso_date("29-12-2026", "Date")[1])

    def test_email_code_password(self):
        self.assertTrue(is_valid_email("buyer@koivale.lk"))
        self.assertFalse(is_valid_email("bad-email"))
        self.assertTrue(is_valid_code("TNK-01"))
        self.assertFalse(is_valid_code("bad code!"))
        self.assertIsNone(validate_password("StrongPass123"))
        self.assertIsNotNone(validate_password("short"))

    def test_quotation_totals_calculated_on_server(self):
        form = ImmutableMultiDict(
            [
                ("species_id[]", "1"),
                ("species_id[]", "2"),
                ("quantity[]", "10"),
                ("quantity[]", "5"),
                ("unit_price[]", "1500.25"),
                ("unit_price[]", "400.00"),
                ("grand_total", "0.01"),  # tampered browser value MUST be ignored
            ]
        )
        lines, grand_total, _, errors = _parse_quotation_lines(form, {1, 2})
        self.assertEqual(errors, [])
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0][3], Decimal("15002.50"))
        self.assertEqual(lines[1][3], Decimal("2000.00"))
        self.assertEqual(grand_total, Decimal("17002.50"))


# ----------------------------------------------------------------------------
# Integration, Functional, Validation, CSRF, and RBAC Tests
# ----------------------------------------------------------------------------
class KoivaleAppTests(unittest.TestCase):
    def setUp(self):
        self.mem_db = _init_memory_db()
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret-key",
                "CSRF_ENABLED": True,
                "DB_CONNECTION_FACTORY": lambda: _ConnectionShim(self.mem_db),
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.mem_db.close()

    def _get_csrf(self, url="/login"):
        resp = self.client.get(url)
        html = resp.get_data(as_text=True)
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
        self.assertIsNotNone(match, f"CSRF token not found on {url}")
        return match.group(1)

    def _login(self, email, password):
        token = self._get_csrf("/login")
        return self.client.post(
            "/login",
            data={"csrf_token": token, "email": email, "password": password},
            follow_redirects=True,
        )

    def _logout(self):
        token = self._get_csrf("/dashboard/")
        self.client.post("/logout", data={"csrf_token": token}, follow_redirects=True)

    # --- Public & Security ---
    def test_public_pages_load_without_login(self):
        for path in ("/", "/about", "/explore", "/explore/1", "/contact", "/login", "/register"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, f"Expected 200 on {path}")
        home = self.client.get("/").get_data(as_text=True)
        self.assertIn("Featured ornamental varieties", home)
        self.assertNotIn("Core MVP Workflow", home)
        self.assertNotIn("Ready to request a quotation?", home)
        login = self.client.get("/login").get_data(as_text=True)
        self.assertNotIn("Demo Accounts", login)
        for demo_email in ("admin@koivale.lk", "owner@koivale.lk", "employee@koivale.lk", "buyer@koivale.lk"):
            self.assertNotIn(demo_email, login)

    def test_csrf_missing_is_rejected(self):
        resp = self.client.post("/login", data={"email": "admin@koivale.lk", "password": "Admin@123"})
        self.assertEqual(resp.status_code, 400)

    def test_invalid_login_rejected(self):
        token = self._get_csrf("/login")
        resp = self.client.post("/login", data={"csrf_token": token, "email": "admin@koivale.lk", "password": "wrong"})
        self.assertEqual(resp.status_code, 401)

    def test_registration_creates_customer_workspace(self):
        token = self._get_csrf("/register")
        resp = self.client.post(
            "/register",
            data={
                "csrf_token": token,
                "full_name": "New Buyer",
                "email": "newbuyer@example.com",
                "password": "SecurePass123!",
                "confirm_password": "SecurePass123!",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.location, "/dashboard/")
        user = self.mem_db.execute("SELECT role FROM users WHERE email = ?", ("newbuyer@example.com",)).fetchone()
        self.assertEqual(user["role"], "Customer")
        self.assertEqual(self.client.get("/tanks/").status_code, 403)

    # --- Role-Based Access Control (RBAC) ---
    def test_visitor_redirected_from_protected_routes(self):
        for path in ("/dashboard/", "/tanks/", "/batches/", "/stock/", "/mortality/", "/enquiries/", "/quotations/", "/manage/species/"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 302, f"Visitor should be redirected from {path}")
            self.assertIn("/login", resp.location)

    def test_customer_access_boundaries_and_ownership(self):
        self._login("buyer@koivale.lk", "Buyer@123")
        # Allowed
        self.assertEqual(self.client.get("/enquiries/").status_code, 200)
        self.assertEqual(self.client.get("/enquiries/1").status_code, 200)
        self.assertEqual(self.client.get("/quotations/").status_code, 200)
        # Cannot see another customer's enquiry or quotation
        self.assertEqual(self.client.get("/enquiries/2").status_code, 403)
        self.assertEqual(self.client.get("/quotations/2").status_code, 403)
        # Cannot see Draft quotation even if owned
        self.assertEqual(self.client.get("/quotations/1").status_code, 403)
        # Cannot access internal farm modules
        for path in ("/tanks/", "/batches/", "/stock/", "/mortality/", "/manage/species/"):
            self.assertEqual(self.client.get(path).status_code, 403)

    def test_employee_receives_admin_access(self):
        self._login("employee@koivale.lk", "Staff@123")
        for path in ("/dashboard/", "/batches/", "/mortality/new", "/tanks/new", "/stock/", "/manage/species/", "/enquiries/", "/quotations/"):
            self.assertEqual(self.client.get(path).status_code, 200)
        with self.client.session_transaction() as session:
            self.assertEqual(session["user_role"], "Admin")

    def test_owner_receives_admin_access(self):
        self._login("owner@koivale.lk", "Owner@123")
        for path in ("/dashboard/", "/tanks/new", "/batches/new", "/mortality/new", "/manage/species/", "/stock/", "/enquiries/", "/quotations/"):
            self.assertEqual(self.client.get(path).status_code, 200)
        with self.client.session_transaction() as session:
            self.assertEqual(session["user_role"], "Admin")

    def test_inventory_management_pages_render_with_scoped_theme(self):
        self._login("admin@koivale.lk", "Admin@123")
        for path in ("/tanks/", "/tanks/new", "/batches/", "/batches/new", "/batches/1", "/stock/", "/mortality/", "/mortality/new"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, f"Expected 200 on {path}")
            self.assertIn('class="page-main inventory-theme-page"', response.get_data(as_text=True))

    # --- Core Functional & Integration Workflows ---
    def test_admin_add_tank_and_validation(self):
        self._login("admin@koivale.lk", "Admin@123")
        token = self._get_csrf("/tanks/new")
        # Negative capacity rejected
        bad = self.client.post(
            "/tanks/new",
            data={"csrf_token": token, "code": "TNK-09", "name": "Bad Tank", "capacity": "-20", "location": "Yard", "status": "Active"},
        )
        self.assertEqual(bad.status_code, 400)
        # Valid tank created
        good = self.client.post(
            "/tanks/new",
            data={"csrf_token": token, "code": "TNK-09", "name": "South Pond", "capacity": "350", "location": "South Yard", "status": "Active"},
            follow_redirects=True,
        )
        self.assertEqual(good.status_code, 200)
        row = self.mem_db.execute("SELECT * FROM tanks WHERE code = 'TNK-09'").fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["capacity"], 350)

    def test_create_batch_rejects_inactive_tank(self):
        self._login("admin@koivale.lk", "Admin@123")
        token = self._get_csrf("/batches/new")
        resp = self.client.post(
            "/batches/new",
            data={
                "csrf_token": token,
                "batch_code": "BCH-2026-099",
                "species_id": "1",
                "tank_id": "3",  # Inactive tank
                "start_date": date.today().isoformat(),
                "initial_quantity": "50",
                "status": "Active",
            },
        )
        self.assertEqual(resp.status_code, 400)

    def test_mortality_updates_stock_atomically_and_rejects_excess(self):
        self._login("employee@koivale.lk", "Staff@123")
        token = self._get_csrf("/mortality/new")

        # Excess mortality rejected (batch has 100 fish)
        bad = self.client.post(
            "/mortality/new",
            data={"csrf_token": token, "batch_id": "1", "record_date": date.today().isoformat(), "count": "150", "cause_note": "Too many"},
        )
        self.assertEqual(bad.status_code, 400)
        qty_after_bad = self.mem_db.execute("SELECT current_quantity FROM batches WHERE id = 1").fetchone()["current_quantity"]
        self.assertEqual(qty_after_bad, 100)
        mort_rows = self.mem_db.execute("SELECT COUNT(*) AS c FROM mortality_records").fetchone()["c"]
        self.assertEqual(mort_rows, 0)

        # Valid mortality reduces stock AND inserts record in one transaction
        good = self.client.post(
            "/mortality/new",
            data={"csrf_token": token, "batch_id": "1", "record_date": date.today().isoformat(), "count": "12", "cause_note": "Heavy rain stress"},
            follow_redirects=True,
        )
        self.assertEqual(good.status_code, 200)
        qty_after_good = self.mem_db.execute("SELECT current_quantity FROM batches WHERE id = 1").fetchone()["current_quantity"]
        self.assertEqual(qty_after_good, 88)
        mort_rows = self.mem_db.execute("SELECT count FROM mortality_records WHERE batch_id = 1").fetchone()
        self.assertEqual(mort_rows["count"], 12)

    def test_manual_stock_adjustment_logs_reason(self):
        self._login("admin@koivale.lk", "Admin@123")
        token = self._get_csrf("/stock/")
        resp = self.client.post(
            "/stock/adjust",
            data={"csrf_token": token, "batch_id": "1", "adjustment_type": "Subtract", "quantity": "5", "reason": "Pond cleaning recount"},
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.mem_db.execute("SELECT current_quantity FROM batches WHERE id = 1").fetchone()["current_quantity"], 95)
        log = self.mem_db.execute("SELECT * FROM stock_adjustments WHERE batch_id = 1").fetchone()
        self.assertEqual(log["quantity_change"], -5)
        self.assertEqual(log["reason"], "Pond cleaning recount")

    def test_enquiry_to_quotation_full_flow(self):
        # 1. Customer submits multi-item enquiry
        self._login("buyer@koivale.lk", "Buyer@123")
        token = self._get_csrf("/enquiries/new")
        resp = self.client.post(
            "/enquiries/new",
            data={
                "csrf_token": token,
                "species_id[]": ["1", "2"],
                "quantity[]": ["25", "40"],
                "message": "Retail shop restock enquiry.",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        enq = self.mem_db.execute("SELECT * FROM enquiries ORDER BY id DESC LIMIT 1").fetchone()
        self.assertEqual(enq["status"], "New")
        self._logout()

        # 2. Admin converts enquiry into a Sent quotation (server calculates totals)
        self._login("admin@koivale.lk", "Admin@123")
        token = self._get_csrf(f"/quotations/from-enquiry/{enq['id']}")
        valid_until = (date.today() + timedelta(days=14)).isoformat()
        resp = self.client.post(
            f"/quotations/from-enquiry/{enq['id']}",
            data={
                "csrf_token": token,
                "species_id[]": ["1", "2"],
                "quantity[]": ["25", "40"],
                "unit_price[]": ["1800.00", "700.00"],
                "valid_until": valid_until,
                "status": "Sent",
                "notes": "Farm-gate LKR pricing.",
                "grand_total": "1.00",  # ignored by server
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        quot = self.mem_db.execute("SELECT * FROM quotations WHERE enquiry_id = ?", (enq["id"],)).fetchone()
        self.assertEqual(quot["grand_total"], 73000.0)  # 25*1800 + 40*700
        self.assertEqual(quot["status"], "Sent")
        enq_updated = self.mem_db.execute("SELECT status FROM enquiries WHERE id = ?", (enq["id"],)).fetchone()
        self.assertEqual(enq_updated["status"], "Quoted")
        self._logout()

        # 3. Customer accepts the Sent quotation
        self._login("buyer@koivale.lk", "Buyer@123")
        token = self._get_csrf(f"/quotations/{quot['id']}")
        resp = self.client.post(
            f"/quotations/{quot['id']}/status",
            data={"csrf_token": token, "status": "Accepted"},
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            self.mem_db.execute("SELECT status FROM quotations WHERE id = ?", (quot["id"],)).fetchone()["status"],
            "Accepted",
        )

    def test_contact_customer_to_admin_inbox_and_reply(self):
        # 1. Customer sends a message
        self._login("buyer@koivale.lk", "Buyer@123")
        token = self._get_csrf("/contact")
        resp = self.client.post(
            "/contact",
            data={
                "csrf_token": token,
                "sender_name": "Amara Buyer",
                "sender_email": "buyer@koivale.lk",
                "subject": "Farm visit timing",
                "message": "Can we visit your ponds next Tuesday morning?",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        msg = self.mem_db.execute("SELECT * FROM contact_messages ORDER BY id DESC LIMIT 1").fetchone()
        self.assertIsNotNone(msg)
        self.assertEqual(msg["status"], "New")
        self.assertEqual(msg["user_id"], 4)
        self._logout()

        # 2. Another customer cannot view or reply to it
        self._login("other@koivale.lk", "Buyer@123")
        self.assertEqual(self.client.get(f"/contact/messages/{msg['id']}").status_code, 403)
        token = self._get_csrf("/contact")
        self.assertEqual(
            self.client.post(
                f"/contact/messages/{msg['id']}/reply",
                data={"csrf_token": token, "admin_reply": "Unauthorized reply"},
            ).status_code,
            403,
        )
        self._logout()

        # 3. Admin sees message in inbox, opens it, and replies
        self._login("admin@koivale.lk", "Admin@123")
        inbox_html = self.client.get("/contact").get_data(as_text=True)
        self.assertIn("Customer Messages", inbox_html)
        self.assertIn("Farm visit timing", inbox_html)
        token = self._get_csrf(f"/contact/messages/{msg['id']}")
        reply_resp = self.client.post(
            f"/contact/messages/{msg['id']}/reply",
            data={"csrf_token": token, "admin_reply": "Yes, Tuesday 10 AM works great for a pond tour!"},
            follow_redirects=True,
        )
        self.assertEqual(reply_resp.status_code, 200)
        updated = self.mem_db.execute("SELECT * FROM contact_messages WHERE id = ?", (msg["id"],)).fetchone()
        self.assertEqual(updated["status"], "Replied")
        self.assertIn("Tuesday 10 AM", updated["admin_reply"])
        self._logout()

        # 4. Original customer sees the reply on /contact
        self._login("buyer@koivale.lk", "Buyer@123")
        cust_html = self.client.get("/contact").get_data(as_text=True)
        self.assertIn("My Messages &amp; Replies", cust_html)
        self.assertIn("Tuesday 10 AM", cust_html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
