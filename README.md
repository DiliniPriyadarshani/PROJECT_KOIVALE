
# KOIVALE — Ornamental Fish Farm Management & Wholesale Enquiry System

**Module:** TICT3153 – Software Engineering (ICT Expo 5.0)  
**Student:** W.A. Dilini Priyadarshani  
**Registration Number:** 2022/ICTS/04  
**Project Type:** Individual Software Development Project

## Project Overview

KOIVALE is a web-based Ornamental Fish Farm Management and Wholesale Enquiry System developed to support the management of fish farm operations and customer wholesale enquiries.

The system provides functionality for managing tanks, fish species, batches, stock levels, mortality records, customer enquiries, and quotations through a role-based web application.

## Live Application & Source Code

- **Live Website:** https://koivale-fish-farm.vercel.app
- **GitHub Repository:** https://github.com/DiliniPriyadarshani/PROJECT_KOIVALE

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | HTML5, CSS3, JavaScript, Bootstrap 5 |
| Backend | Python, Flask |
| Local Development Database | MySQL |
| Production Database | Supabase PostgreSQL |
| Database Connectivity | PyMySQL, Psycopg |
| Local Development Environment | XAMPP |
| Production Hosting | Vercel |
| Version Control | Git, GitHub |

## System Architecture

KOIVALE supports two database configurations:

### Local Development
- Python Flask application
- MySQL database
- XAMPP for local database management
- Local environment configuration through `.env`

### Production Deployment
- Python Flask application
- Supabase PostgreSQL database
- Vercel hosting
- Production environment variables configured through Vercel

The application selects the database backend according to its environment configuration. When `SUPABASE_DATABASE_URL` is configured, the application connects to PostgreSQL. Otherwise, it uses the local MySQL configuration.

The project database was migrated from MySQL to Supabase PostgreSQL for production deployment.

## Core MVP Modules Implemented

1. **Authentication & Role-Based Access Control (RBAC)**  
   Supports Visitor, Customer, Employee, Admin, and Owner roles. Protected routes enforce server-side access control. Includes password hashing using Werkzeug (`scrypt`), session-based CSRF protection, profile management, and password management.

2. **Tank Management**  
   Allows authorised users to add, view, filter, update, and soft-deactivate tanks. Tank statuses include Active, Maintenance, and Inactive. Deactivation is restricted while active fish remain in a tank.

3. **Fish Catalogue (Explore Fish)**  
   Provides public fish browsing, search, category filtering, and stock visibility. Administrators can manage catalogue information.

4. **Batch Management**  
   Supports creating, viewing, filtering, and editing fish batches linked to species and active tanks.

5. **Stock Management**  
   Provides stock summaries by species and batch. Administrators can perform manual stock adjustments with recorded reasons.

6. **Mortality Management**  
   Records fish mortality with quantity validation. Valid mortality records automatically reduce batch stock within a database transaction.

7. **Wholesale Enquiry Management**  
   Customers can submit enquiries containing multiple fish items and view only their own enquiries. Administrators can review enquiries and update their statuses: New, In review, Quoted, and Closed.

8. **Quotation Management**  
   Quotations are linked to customer enquiries. The system uses LKR as its currency and calculates line totals and grand totals on the server using Python `Decimal`. Customers can view quotations and accept or reject sent quotations. A print-friendly stylesheet is included.

## Database

The system uses a relational database design.

- **Local database:** MySQL (`koivale_db` via XAMPP).
- **Production database:** Supabase PostgreSQL.
- **Migration:** Existing MySQL data was migrated to Supabase PostgreSQL and verified through table row-count checks.

Production database credentials are stored in environment variables and are not included in the public repository.

## Local Setup

### Prerequisites

- Python 3.10 or later
- XAMPP with MySQL
- Git
- A code editor such as Visual Studio Code

### 1. Clone the Repository

```powershell
git clone https://github.com/DiliniPriyadarshani/PROJECT_KOIVALE.git
cd PROJECT_KOIVALE
```

### 2. Create and Activate a Virtual Environment

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 3. Install Dependencies

```powershell
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Copy `.env.example` to `.env`.

Configure the required values for your local environment, including:

- `SECRET_KEY`
- `MYSQL_HOST`
- `MYSQL_PORT`
- `MYSQL_USER`
- `MYSQL_PASSWORD`
- `MYSQL_DATABASE`

Keep `.env` private. Never commit database credentials or secret keys to GitHub.

### 5. Prepare the Local Database

1. Start MySQL using the XAMPP Control Panel.
2. Open phpMyAdmin.
3. Create the local database.
4. Import the SQL schema and seed files from the `sql` directory in the appropriate order.

### 6. Run the Application

```powershell
python run.py
```

Open the application in your browser:

http://127.0.0.1:5000

### Using Supabase PostgreSQL

To connect a local application instance to Supabase PostgreSQL instead of MySQL, configure `SUPABASE_DATABASE_URL` in the local `.env` file with your own Supabase database connection string.

Do not publish this connection string.

## Production Deployment

KOIVALE is deployed using Vercel.

- **Application URL:** https://koivale-fish-farm.vercel.app
- **Production Database:** Supabase PostgreSQL
- **Source Repository:** GitHub

Production environment variables are configured through Vercel project settings. Sensitive values are excluded from source control.

## Automated Testing

The repository includes an automated test suite covering application functionality and security-related behaviour.

Run the test suite using:

```powershell
python -m unittest tests.test_koivale -v
```

The test command should be executed in the configured development environment.

## Scope Boundaries

The following features are outside the current MVP scope:

- Online payment gateway integration
- Multiple currency support
- Shipment tracking
- Customs and export documentation
- Permits and health certificates
- Live shipping integration
- Dedicated mobile application

The following stretch features are deferred:

- Fish growth grading
- Expense management
- Advanced dashboard analytics and reports

These features may be considered for future development after MVP testing and user acceptance testing.

## Security Considerations

- Passwords are stored using secure password hashing.
- Role-based access control is enforced on protected routes.
- CSRF protection is implemented for session-based requests.
- Database operations use parameterised queries.
- Production secrets and database credentials are stored in environment variables.
- Sensitive configuration files such as `.env` must not be committed to GitHub.

## Project Information

**Project:** KOIVALE – Ornamental Fish Farm Management & Wholesale Enquiry System  
**Module:** TICT3153 – Software Engineering  
**Event:** ICT Expo 5.0  
**Student:** W.A. Dilini Priyadarshani  
**Registration Number:** 2022/ICTS/04
