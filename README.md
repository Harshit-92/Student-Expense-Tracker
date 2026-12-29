# Student Expense Manager

A full-stack Flask and MySQL web application designed for students to track daily expenses, income, monthly budgets, and person-wise lending/borrowing in INR (`₹`).

## Features (All 8 Modules)

1. **Authentication (`/register`, `/login`, `/logout`)** — Flask-Login session management with Werkzeug password hashing (`scrypt`), open-redirect protection, and protected routes (`@login_required`).
2. **Dashboard (`/dashboard`)** — Summary cards (`Total Income`, `Total Expenses`, `Money Given`, `Money Received Back`, `Net Balance`), monthly budget warning banner, highest spending category widget, recent transactions list, and Chart.js charts (6-month expense trend and category-wise breakdown).
3. **Add Transaction (`/add-transaction`)** — Supports all 6 transaction types (`Expense`, `Income`, `Money Given`, `Money Received`, `Loan Repayment Given`, `Loan Repayment Received`). Requires a person for lending/borrowing types and includes an inline **Quick-add person** panel.
4. **Person-Wise Management (`/people`, `/person/<id>`)** — Add, search, edit, and delete people (deleting a person safely preserves linked transactions via `ON DELETE SET NULL`), plus full history and net balance owed per person.
5. **All Transactions (`/transactions`, `/edit-transaction/<id>`, `/delete-transaction/<id>`)** — Searchable ledger with date range (auto-swaps inverted ranges), category, and type filters, separated summary totals, inline `Unassigned` marker for orphaned lending entries, edit, and delete with confirmation.
6. **Reports & Analytics (`/reports`)** — Year selector with daily (14 days), weekly (8 weeks), monthly (12 months), yearly, category-wise, Income vs. Expenses, and person-wise lending/borrowing Chart.js charts and tables.
7. **Monthly Budget (`/budget`)** — Set, update, or delete monthly spending limits with progress bars, remaining balance, and automatic warning banners on both `/budget` and `/dashboard` when ordinary expenses exceed the budget.
8. **Profile & Settings (`/profile`)** — Update name/email, change password (verifying the current password first), manage custom expense categories (persisted per user in the `categories` table), and quick links to key sections.

## Core Accounting & Security Rules

- **Strict User Isolation:** Every query for `people`, `transactions`, `budgets`, and `categories` filters by the logged-in user's `user_id`.
- **Accounting Separation:** Only `Income` and `Expense` count as ordinary income/expenses and toward spending reports or monthly budgets. `Money Given`, `Money Received`, `Loan Repayment Given`, and `Loan Repayment Received` are tracked strictly separately.
- **Security:** Passwords are hashed with Werkzeug (`generate_password_hash` / `check_password_hash`), all SQL queries use parameterized placeholders (`%s`), and secrets/database credentials live exclusively in `.env`.
- **Offline-Ready Charts:** Chart.js (`v4.4.7`) is bundled locally at `static/js/chart.umd.min.js`.

## Project Structure

```text
Student_Expense_Manager/
├── .env                  # Local secrets & DB credentials (gitignored)
├── .gitignore            # Excludes .env, venv/, __pycache__/
├── PROJECT_PLAN.md       # Project specification
├── README.md             # Setup & usage documentation
├── requirements.txt      # Python dependencies
├── schema.sql            # MySQL database schema (5 tables)
├── database.py           # Environment-driven MySQL connection helper
├── app.py                # Flask routes & business logic
├── templates/
│   ├── base.html
│   ├── _navbar.html
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html
│   ├── add_transaction.html
│   ├── transactions.html
│   ├── people.html
│   ├── person_details.html
│   ├── reports.html
│   ├── budget.html
│   └── profile.html
└── static/
    ├── css/
    │   └── style.css
    ├── js/
    │   ├── chart.umd.min.js
    │   ├── charts.js
    │   └── script.js
    └── images/
```

## Prerequisites

- **Python** 3.10+ (tested on Python 3.13)
- **MySQL** 8.x running locally (or accessible over TCP)

## Setup Instructions

### 1. Clone or Open the Project

```bash
cd Student_Expense_Manager
```

### 2. Create & Activate a Virtual Environment

**Windows (PowerShell):**

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables (`.env`)

Create a `.env` file in the `Student_Expense_Manager/` root (never commit this file to Git):

```env
SECRET_KEY=<generate-a-long-random-hex-string>
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=<your-mysql-password>
DB_NAME=student_expense_manager
```

Generate a strong `SECRET_KEY` with Python:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

### 5. Create the MySQL Database & Tables

Import `schema.sql` into MySQL (creates `student_expense_manager` and the `users`, `people`, `transactions`, `budgets`, and `categories` tables):

**Windows (PowerShell):**

```powershell
Get-Content schema.sql | mysql -u root -p
```

**macOS / Linux:**

```bash
mysql -u root -p < schema.sql
```

### 6. Verify Database Connection

```bash
python database.py
```

Expected output:

```text
Connected to MySQL database 'student_expense_manager' successfully.
```

### 7. Run the Application

```bash
python app.py
```

Open `http://127.0.0.1:5000` in your browser, register an account, and start tracking!

## Troubleshooting

- **Missing environment variable error:** Double-check that `.env` exists in `Student_Expense_Manager/` and contains all keys listed above.
- **Database connection failed:** Verify your MySQL service is running, credentials in `.env` are accurate, and `schema.sql` has been imported.
- **Charts not loading:** Confirm `static/js/chart.umd.min.js` and `static/js/charts.js` are present and served with HTTP `200`.

## Notes for Deployment

- Set `debug=False` (or run behind a production WSGI server like Gunicorn/Waitress) before exposing the app publicly.
- Use HTTPS in production and consider enabling `SESSION_COOKIE_SECURE = True`.
