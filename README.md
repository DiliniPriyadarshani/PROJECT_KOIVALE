# KOIVALE — Ornamental Fish Farm Management & Wholesale Enquiry System

**Module:** TICT3153 Software Engineering (ICT Expo 5.0)  
**Student:** W.A. Dilini Priyadarshani (`2022/ICTS/04`)  
**Stack:** Python (Flask), MySQL (`koivale_db` via XAMPP), HTML5, CSS3, JavaScript, Bootstrap 5

## Core MVP Modules Implemented

1. **Authentication & Role-Based Access Control (RBAC)** — Visitor, Customer, Employee, Admin, Owner enforced on the server for every protected route, password hashing via Werkzeug (`scrypt`), session CSRF protection, profile & password management.
2. **Tanks** — Add, view, filter, update, and soft-deactivate tanks (`Active`, `Maintenance`, `Inactive`) with occupancy bars. Deactivation is blocked while active fish remain in the tank.
3. **Fish Catalogue (Explore Fish)** — Public search and category filtering with stock visibility; Admin catalogue management.
4. **Batches** — Create, view, filter, and edit batches linked to species and active tanks.
5. **Stock** — Live stock summaries per species and batch, plus Admin-only manual stock adjustments requiring a logged reason in `stock_adjustments`.
6. **Mortality** — Record mortality (`> 0` and `<= current_quantity`) with automatic batch stock deduction executed in **one database transaction**.
7. **Wholesale Enquiries** — Customers submit multi-item enquiries and view **only their own**. Admins review and update status (`New`, `In review`, `Quoted`, `Closed`).
8. **Quotations** — Linked to enquiries, single currency (`LKR` configured in `.env` / `config.py`), `line_total` and `grand_total` calculated strictly on the server with `Decimal`. Customers can view and `Accept`/`Reject` sent quotations; includes a clean print stylesheet.

### Honest Scope Boundaries
Not included in this MVP: payment gateway, multiple currencies, shipment tracking, customs/export documents, permits/health certificates, live shipping integration, mobile app.  
Stretch features (growth grading, expenses, dashboard analytics/reports) are intentionally deferred until after MVP testing & UAT.

---

## Local Setup (XAMPP + MySQL)

1. **Start MySQL** in the XAMPP Control Panel.
2. **Create and seed `koivale_db`** in phpMyAdmin (Import tab) or via the MySQL CLI:
   - Run `sql/schema.sql` first
   - Then run `sql/seed.sql`
3. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```
4. **Configure environment:**
   Copy `.env.example` to `.env` and update `SECRET_KEY` and MySQL credentials if needed (`.env` is gitignored).
5. **Run the Flask server:**
   ```powershell
   python run.py
   ```
   Open `http://127.0.0.1:5000`.

### Demo Accounts (from `sql/seed.sql`)

| Role | Email | Password |
|---|---|---|
| Admin | `admin@koivale.lk` | `Admin@123` |
| Owner | `owner@koivale.lk` | `Owner@123` |
| Employee | `employee@koivale.lk` | `Staff@123` |
| Customer | `buyer@koivale.lk` | `Buyer@123` |

---

## Automated Testing

Run the unit, integration, validation, CSRF, and RBAC suite:

```powershell
python -m unittest tests.test_koivale -v
```
