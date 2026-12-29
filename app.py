"""Student Expense Manager — Flask Application.

Modules implemented:
- Module 1: Authentication (/register, /login, /logout, /login/google, /auth/google/callback)
- Module 2: Dashboard (/dashboard)
- Module 3: Add Transaction (/add-transaction)
- Module 4: Person-Wise Management (/people, /people/quick-add, /person/<id>)
- Module 5: All Transactions (/transactions, /edit-transaction/<id>, /delete-transaction/<id>)
- Module 6: Reports & Analytics (/reports)
- Module 7: Monthly Budget (/budget, /budget/delete/<id>)
- Module 8: Profile & Settings (/profile, /profile/update, /profile/password, /profile/categories/...)
"""

import calendar
import os
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlparse

from authlib.integrations.flask_client import OAuth
from dotenv import load_dotenv
from flask import Flask, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import (
    LoginManager,
    UserMixin,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from mysql.connector import Error, IntegrityError
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db_connection, init_db

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

secret_key = os.getenv("SECRET_KEY")
if not secret_key:
    raise RuntimeError("Missing required environment variable 'SECRET_KEY' in .env.")

# Automatically create database/tables from schema.sql on startup (idempotent)
if os.getenv("AUTO_INIT_DB", "true").strip().lower() not in ("0", "false", "no", "off"):
    try:
        init_db()
        print("[DB] Schema verified/initialized successfully.")
    except RuntimeError as _db_err:
        print(f"[DB] Auto-init warning: {_db_err}")

app = Flask(__name__)
app.config["SECRET_KEY"] = secret_key
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# Ensure url_for(..., _external=True) uses https:// behind PythonAnywhere's proxy
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# Google OAuth 2.0 (Authlib)
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
GOOGLE_OAUTH_CONFIGURED = bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)

oauth = OAuth(app)
if GOOGLE_OAUTH_CONFIGURED:
    oauth.register(
        name="google",
        client_id=GOOGLE_CLIENT_ID,
        client_secret=GOOGLE_CLIENT_SECRET,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
login_manager.login_message = "Please log in to access this page."
login_manager.login_message_category = "info"

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[0-9+\-\s()]{5,15}$")

ORDINARY_TYPES = ("Expense", "Income")
PERSON_REQUIRED_TYPES = (
    "Money Given",
    "Money Received",
    "Loan Repayment Given",
    "Loan Repayment Received",
)
ALL_TRANSACTION_TYPES = ORDINARY_TYPES + PERSON_REQUIRED_TYPES

DEFAULT_CATEGORIES = [
    "Food & Dining",
    "Hostel / Rent",
    "Transport",
    "Books & Stationery",
    "Tuition / Fees",
    "Mobile & Internet",
    "Entertainment",
    "Health",
    "Shopping",
    "Utilities",
    "Allowance / Pocket Money",
    "Scholarship",
    "Part-time / Freelance",
    "Internship Stipend",
    "Gift",
    "Refund",
    "Loan",
    "Repayment",
    "Shared Bill",
    "Emergency",
    "Other",
]

MONTH_NAMES = [calendar.month_name[i] for i in range(1, 13)]
MONTH_SHORT = [calendar.month_abbr[i] for i in range(1, 13)]

MAX_AMOUNT = Decimal("99999999.99")


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    """Shift (year, month) by delta months."""
    total = year * 12 + (month - 1) + delta
    return total // 12, (total % 12) + 1


def _get_budget_status(cursor, user_id: int, month: int, year: int) -> dict:
    """Return budget limit vs ordinary Expense total for a given month/year.

    Strictly counts transaction_type = 'Expense' only.
    """
    cursor.execute(
        """
        SELECT budget_id, budget_amount
        FROM budgets
        WHERE user_id = %s AND month = %s AND year = %s
        """,
        (user_id, month, year),
    )
    budget_row = cursor.fetchone()

    cursor.execute(
        """
        SELECT COALESCE(SUM(amount), 0) AS spent
        FROM transactions
        WHERE user_id = %s
          AND transaction_type = 'Expense'
          AND MONTH(transaction_date) = %s
          AND YEAR(transaction_date) = %s
        """,
        (user_id, month, year),
    )
    spent_row = cursor.fetchone()
    spent = Decimal(str(spent_row["spent"] if spent_row else 0))

    budget_id = budget_row["budget_id"] if budget_row else None
    budget_amount = Decimal(str(budget_row["budget_amount"])) if budget_row else None

    if budget_amount is not None and budget_amount > 0:
        remaining = budget_amount - spent
        percent_used = float((spent / budget_amount) * Decimal("100"))
        exceeded = spent > budget_amount
        near_limit = (not exceeded) and percent_used >= 80.0
    else:
        remaining = None
        percent_used = 0.0
        exceeded = False
        near_limit = False

    return {
        "budget_id": budget_id,
        "month": month,
        "year": year,
        "month_label": f"{MONTH_NAMES[month - 1]} {year}",
        "budget_amount": budget_amount,
        "spent": spent,
        "remaining": remaining,
        "percent_used": round(percent_used, 1),
        "exceeded": exceeded,
        "near_limit": near_limit,
    }


@app.template_filter("inr")
def format_inr(value) -> str:
    """Format a numeric value as Indian Rupee string (e.g. ₹1,250.00)."""
    try:
        amount = Decimal(str(value or 0)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        amount = Decimal("0.00")
    sign = "-" if amount < 0 else ""
    abs_amount = abs(amount)
    int_part, frac_part = f"{abs_amount:.2f}".split(".")
    if len(int_part) > 3:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        int_formatted = ",".join(reversed(groups)) + "," + last3
    else:
        int_formatted = int_part
    return f"{sign}\u20b9{int_formatted}.{frac_part}"


class User(UserMixin):
    """Authenticated user model backed by the `users` MySQL table."""

    def __init__(
        self,
        user_id: int,
        name: str,
        email: str,
        created_at=None,
        google_id=None,
        profile_pic=None,
        has_password: bool = True,
    ):
        self.id = str(user_id)
        self.user_id = int(user_id)
        self.name = name
        self.email = email
        self.created_at = created_at
        self.google_id = google_id
        self.profile_pic = profile_pic
        self.has_password = bool(has_password)


def _get_user_by_id(user_id: int):
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT user_id, name, email, google_id, profile_pic,
                   (password IS NOT NULL) AS has_password, created_at
            FROM users
            WHERE user_id = %s
            """,
            (user_id,),
        )
        row = cursor.fetchone()
        if row:
            return User(
                user_id=row["user_id"],
                name=row["name"],
                email=row["email"],
                created_at=row["created_at"],
                google_id=row["google_id"],
                profile_pic=row["profile_pic"],
                has_password=bool(row["has_password"]),
            )
        return None
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


def _is_safe_next_url(target: str | None) -> bool:
    if not target:
        return False
    parsed = urlparse(target)
    return (
        not parsed.scheme
        and not parsed.netloc
        and target.startswith("/")
        and not target.startswith("//")
    )


def _fetch_user_people(cursor, user_id: int):
    cursor.execute(
        "SELECT person_id, name, phone FROM people WHERE user_id = %s ORDER BY name ASC",
        (user_id,),
    )
    return cursor.fetchall()


def _fetch_user_categories(cursor, user_id: int) -> list[str]:
    cursor.execute(
        "SELECT name FROM categories WHERE user_id = %s ORDER BY name ASC",
        (user_id,),
    )
    custom = [row["name"] for row in cursor.fetchall()]
    cursor.execute(
        """
        SELECT DISTINCT category
        FROM transactions
        WHERE user_id = %s AND category IS NOT NULL AND category <> ''
        ORDER BY category ASC
        """,
        (user_id,),
    )
    existing = [row["category"] for row in cursor.fetchall()]
    merged = list(dict.fromkeys(DEFAULT_CATEGORIES + custom + existing))
    return merged


def _validate_transaction_form(form, cursor, user_id: int):
    """Validate add/edit transaction form fields and return (cleaned, errors)."""
    transaction_type = form.get("transaction_type", "").strip()
    amount_raw = form.get("amount", "").strip()
    category = form.get("category", "").strip()
    person_raw = form.get("person_id", "").strip()
    date_raw = form.get("transaction_date", "").strip()
    description = form.get("description", "").strip()

    errors = []

    if transaction_type not in ALL_TRANSACTION_TYPES:
        errors.append("Please select a valid transaction type.")

    amount = None
    if not amount_raw:
        errors.append("Amount is required.")
    else:
        try:
            amount = Decimal(amount_raw).quantize(Decimal("0.01"))
            if not amount.is_finite() or amount <= 0:
                errors.append("Amount must be greater than zero.")
            elif amount > MAX_AMOUNT:
                errors.append("Amount exceeds the maximum supported value.")
        except InvalidOperation:
            errors.append("Please enter a valid numeric amount.")

    if len(category) > 50:
        errors.append("Category must be 50 characters or fewer.")

    transaction_date = None
    if not date_raw:
        errors.append("Transaction date is required.")
    else:
        try:
            transaction_date = datetime.strptime(date_raw, "%Y-%m-%d").date()
        except ValueError:
            errors.append("Please enter a valid date (YYYY-MM-DD).")

    person_id = None
    if person_raw:
        try:
            candidate_id = int(person_raw)
        except ValueError:
            errors.append("Invalid person selected.")
            candidate_id = None

        if candidate_id is not None:
            cursor.execute(
                "SELECT person_id FROM people WHERE person_id = %s AND user_id = %s",
                (candidate_id, user_id),
            )
            if cursor.fetchone():
                person_id = candidate_id
            else:
                errors.append("Selected person was not found in your account.")

    if transaction_type in PERSON_REQUIRED_TYPES and person_id is None:
        errors.append(f"A person is required for '{transaction_type}' transactions.")

    cleaned = {
        "transaction_type": transaction_type,
        "amount": amount,
        "category": category or None,
        "person_id": person_id,
        "transaction_date": transaction_date,
        "description": description or None,
    }
    return cleaned, errors


def _compute_person_totals(row: dict) -> dict:
    """Compute lending/borrowing totals and remaining net balance for one person.

    Strictly excludes ordinary Income and Expense transactions.
    Positive remaining_balance => they owe you.
    Negative remaining_balance => you owe them.
    Zero => settled.
    """
    money_given = Decimal(str(row.get("money_given") or 0))
    repayment_given = Decimal(str(row.get("repayment_given") or 0))
    money_received = Decimal(str(row.get("money_received") or 0))
    repayment_received = Decimal(str(row.get("repayment_received") or 0))

    total_given = money_given + repayment_given
    total_received = money_received + repayment_received
    remaining_balance = total_given - total_received

    return {
        "money_given": money_given,
        "repayment_given": repayment_given,
        "money_received": money_received,
        "repayment_received": repayment_received,
        "total_given": total_given,
        "total_received": total_received,
        "remaining_balance": remaining_balance,
    }


@login_manager.user_loader
def load_user(user_id: str):
    try:
        return _get_user_by_id(int(user_id))
    except (ValueError, RuntimeError, Error):
        return None


@app.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Module 1: Authentication
# ---------------------------------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    form_data = {"name": "", "email": ""}

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        form_data = {"name": name, "email": email}

        if not name or not email or not password or not confirm_password:
            flash("All fields are required.", "error")
            return render_template("register.html", form_data=form_data)

        if len(name) > 100:
            flash("Name must be 100 characters or fewer.", "error")
            return render_template("register.html", form_data=form_data)

        if len(email) > 100 or not EMAIL_RE.match(email):
            flash("Please enter a valid email address.", "error")
            return render_template("register.html", form_data=form_data)

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "error")
            return render_template("register.html", form_data=form_data)

        if password != confirm_password:
            flash("Passwords do not match.", "error")
            return render_template("register.html", form_data=form_data)

        password_hash = generate_password_hash(password)

        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)

            cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
            if cursor.fetchone():
                flash("An account with this email already exists. Please log in.", "error")
                return render_template("register.html", form_data=form_data)

            cursor.execute(
                "INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
                (name, email, password_hash),
            )
            conn.commit()
            new_user_id = cursor.lastrowid

            user = User(user_id=new_user_id, name=name, email=email)
            login_user(user)
            flash("Account created successfully! Welcome aboard.", "success")
            return redirect(url_for("dashboard"))
        except IntegrityError:
            if conn is not None:
                conn.rollback()
            flash("An account with this email already exists.", "error")
            return render_template("register.html", form_data=form_data)
        except (RuntimeError, Error):
            if conn is not None:
                conn.rollback()
            flash("Could not create account due to a server error. Please try again.", "error")
            return render_template("register.html", form_data=form_data)
        finally:
            if cursor is not None:
                cursor.close()
            if conn is not None and conn.is_connected():
                conn.close()

    return render_template("register.html", form_data=form_data)


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    form_data = {"email": ""}

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        remember = request.form.get("remember") == "on"

        form_data = {"email": email}

        if not email or not password:
            flash("Please enter both email and password.", "error")
            return render_template("login.html", form_data=form_data)

        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute(
                """
                SELECT user_id, name, email, password, google_id, profile_pic, created_at
                FROM users
                WHERE email = %s
                """,
                (email,),
            )
            row = cursor.fetchone()
        except (RuntimeError, Error):
            flash("Unable to reach the database right now. Please try again.", "error")
            return render_template("login.html", form_data=form_data)
        finally:
            if cursor is not None:
                cursor.close()
            if conn is not None and conn.is_connected():
                conn.close()

        if row and not row["password"]:
            flash(
                "This account uses Google Sign-In. Please click 'Sign in with Google' below.",
                "info",
            )
            return render_template("login.html", form_data=form_data)

        if row and check_password_hash(row["password"], password):
            user = User(
                user_id=row["user_id"],
                name=row["name"],
                email=row["email"],
                created_at=row["created_at"],
                google_id=row["google_id"],
                profile_pic=row["profile_pic"],
                has_password=True,
            )
            login_user(user, remember=remember)
            flash(f"Welcome back, {user.name}!", "success")
            next_page = request.args.get("next")
            if _is_safe_next_url(next_page):
                return redirect(next_page)
            return redirect(url_for("dashboard"))

        flash("Invalid email or password.", "error")
        return render_template("login.html", form_data=form_data)

    return render_template("login.html", form_data=form_data)


@app.route("/login/google")
def login_google():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if not GOOGLE_OAUTH_CONFIGURED:
        flash(
            "Google Sign-In is not configured yet. Please add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to your .env file.",
            "info",
        )
        return redirect(url_for("login"))

    redirect_uri = url_for("google_callback", _external=True)
    return oauth.google.authorize_redirect(redirect_uri)


@app.route("/auth/google/callback")
def google_callback():
    if not GOOGLE_OAUTH_CONFIGURED:
        flash("Google Sign-In is not configured yet.", "info")
        return redirect(url_for("login"))

    if request.args.get("error"):
        flash("Google sign-in was cancelled or denied.", "info")
        return redirect(url_for("login"))

    try:
        token = oauth.google.authorize_access_token()
        user_info = token.get("userinfo")
        if not user_info:
            user_info = oauth.google.userinfo()
    except Exception:
        flash("Could not complete Google sign-in. Please try again.", "error")
        return redirect(url_for("login"))

    google_id = (user_info.get("sub") or "").strip()
    email = (user_info.get("email") or "").strip().lower()
    if not google_id or not email:
        flash("Google did not return the required email and account ID.", "error")
        return redirect(url_for("login"))

    name = (user_info.get("name") or email.split("@")[0]).strip()[:100]
    profile_pic = (user_info.get("picture") or "").strip()[:512] or None

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Match existing user by google_id first, then by email
        cursor.execute(
            """
            SELECT user_id, name, email, google_id, profile_pic,
                   (password IS NOT NULL) AS has_password, created_at
            FROM users
            WHERE google_id = %s
            """,
            (google_id,),
        )
        row = cursor.fetchone()

        if row:
            if profile_pic and profile_pic != row["profile_pic"]:
                cursor.execute(
                    "UPDATE users SET profile_pic = %s WHERE user_id = %s",
                    (profile_pic, row["user_id"]),
                )
                conn.commit()
                row["profile_pic"] = profile_pic
            user = User(
                user_id=row["user_id"],
                name=row["name"],
                email=row["email"],
                created_at=row["created_at"],
                google_id=row["google_id"],
                profile_pic=row["profile_pic"],
                has_password=bool(row["has_password"]),
            )
            login_user(user)
            flash(f"Welcome back, {user.name}!", "success")
            return redirect(url_for("dashboard"))

        cursor.execute(
            """
            SELECT user_id, name, email, google_id, profile_pic,
                   (password IS NOT NULL) AS has_password, created_at
            FROM users
            WHERE email = %s
            """,
            (email,),
        )
        row = cursor.fetchone()

        if row:
            cursor.execute(
                "UPDATE users SET google_id = %s, profile_pic = %s WHERE user_id = %s",
                (google_id, profile_pic, row["user_id"]),
            )
            conn.commit()
            user = User(
                user_id=row["user_id"],
                name=row["name"],
                email=row["email"],
                created_at=row["created_at"],
                google_id=google_id,
                profile_pic=profile_pic,
                has_password=bool(row["has_password"]),
            )
            login_user(user)
            flash(f"Google account linked! Welcome back, {user.name}.", "success")
            return redirect(url_for("dashboard"))

        # New user via Google Sign-In (password remains NULL)
        cursor.execute(
            """
            INSERT INTO users (name, email, password, google_id, profile_pic)
            VALUES (%s, %s, NULL, %s, %s)
            """,
            (name, email, google_id, profile_pic),
        )
        conn.commit()
        new_user_id = cursor.lastrowid
        user = User(
            user_id=new_user_id,
            name=name,
            email=email,
            google_id=google_id,
            profile_pic=profile_pic,
            has_password=False,
        )
        login_user(user)
        flash(f"Account created with Google! Welcome, {user.name}.", "success")
        return redirect(url_for("dashboard"))
    except (RuntimeError, Error):
        if conn is not None:
            conn.rollback()
        flash("Database error during Google sign-in. Please try again.", "error")
        return redirect(url_for("login"))
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    """Module 2: Main dashboard with summary cards, alerts, recent transactions, and Chart.js."""
    user_id = current_user.user_id
    today = date.today()

    summary = {
        "total_income": Decimal("0.00"),
        "total_expenses": Decimal("0.00"),
        "money_given": Decimal("0.00"),
        "repayment_given": Decimal("0.00"),
        "money_received": Decimal("0.00"),
        "repayment_received": Decimal("0.00"),
        "net_balance": Decimal("0.00"),
    }
    highest_category = None
    recent_transactions = []
    budget_status = {
        "budget_id": None,
        "month": today.month,
        "year": today.year,
        "month_label": f"{MONTH_NAMES[today.month - 1]} {today.year}",
        "budget_amount": None,
        "spent": Decimal("0.00"),
        "remaining": None,
        "percent_used": 0.0,
        "exceeded": False,
        "near_limit": False,
    }
    chart_data = {
        "monthly_labels": [],
        "monthly_expenses": [],
        "category_labels": [],
        "category_values": [],
    }

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Summary totals strictly separated by transaction_type
        cursor.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN transaction_type = 'Income' THEN amount ELSE 0 END), 0) AS total_income,
                COALESCE(SUM(CASE WHEN transaction_type = 'Expense' THEN amount ELSE 0 END), 0) AS total_expenses,
                COALESCE(SUM(CASE WHEN transaction_type = 'Money Given' THEN amount ELSE 0 END), 0) AS money_given,
                COALESCE(SUM(CASE WHEN transaction_type = 'Loan Repayment Given' THEN amount ELSE 0 END), 0) AS repayment_given,
                COALESCE(SUM(CASE WHEN transaction_type = 'Money Received' THEN amount ELSE 0 END), 0) AS money_received,
                COALESCE(SUM(CASE WHEN transaction_type = 'Loan Repayment Received' THEN amount ELSE 0 END), 0) AS repayment_received
            FROM transactions
            WHERE user_id = %s
            """,
            (user_id,),
        )
        totals_row = cursor.fetchone() or {}
        for key in (
            "total_income",
            "total_expenses",
            "money_given",
            "repayment_given",
            "money_received",
            "repayment_received",
        ):
            summary[key] = Decimal(str(totals_row.get(key) or 0))
        summary["net_balance"] = summary["total_income"] - summary["total_expenses"]

        # Current month budget status (Expense only)
        budget_status = _get_budget_status(cursor, user_id, today.month, today.year)

        # Category-wise Expense breakdown (Expense only)
        cursor.execute(
            """
            SELECT
                COALESCE(NULLIF(TRIM(category), ''), 'Uncategorized') AS cat_label,
                COALESCE(SUM(amount), 0) AS total
            FROM transactions
            WHERE user_id = %s AND transaction_type = 'Expense'
            GROUP BY cat_label
            ORDER BY total DESC
            """,
            (user_id,),
        )
        cat_rows = cursor.fetchall()
        if cat_rows:
            top = cat_rows[0]
            top_amt = Decimal(str(top["total"]))
            share = (
                round(float((top_amt / summary["total_expenses"]) * Decimal("100")), 1)
                if summary["total_expenses"] > 0
                else 0.0
            )
            highest_category = {
                "category": top["cat_label"],
                "amount": top_amt,
                "share": share,
            }
            chart_data["category_labels"] = [r["cat_label"] for r in cat_rows]
            chart_data["category_values"] = [float(Decimal(str(r["total"]))) for r in cat_rows]

        # Monthly Expense Trend (last 6 months, Expense only)
        month_slots = [_shift_month(today.year, today.month, i) for i in range(-5, 1)]
        start_y, start_m = month_slots[0]
        start_date = date(start_y, start_m, 1)

        cursor.execute(
            """
            SELECT
                YEAR(transaction_date) AS yr,
                MONTH(transaction_date) AS mo,
                COALESCE(SUM(amount), 0) AS total
            FROM transactions
            WHERE user_id = %s
              AND transaction_type = 'Expense'
              AND transaction_date >= %s
            GROUP BY yr, mo
            ORDER BY yr ASC, mo ASC
            """,
            (user_id, start_date),
        )
        monthly_map = {
            (int(r["yr"]), int(r["mo"])): float(Decimal(str(r["total"])))
            for r in cursor.fetchall()
        }
        chart_data["monthly_labels"] = [f"{MONTH_SHORT[m - 1]} {y}" for y, m in month_slots]
        chart_data["monthly_expenses"] = [monthly_map.get((y, m), 0.0) for y, m in month_slots]

        # Recent transactions (latest 6)
        cursor.execute(
            """
            SELECT
                t.transaction_id,
                t.person_id,
                t.transaction_type,
                t.amount,
                t.category,
                t.transaction_date,
                t.description,
                p.name AS person_name
            FROM transactions t
            LEFT JOIN people p
                ON t.person_id = p.person_id AND p.user_id = %s
            WHERE t.user_id = %s
            ORDER BY t.transaction_date DESC, t.transaction_id DESC
            LIMIT 6
            """,
            (user_id, user_id),
        )
        recent_transactions = cursor.fetchall()
    except (RuntimeError, Error):
        flash("Could not load dashboard metrics due to a database error.", "error")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return render_template(
        "dashboard.html",
        summary=summary,
        highest_category=highest_category,
        recent_transactions=recent_transactions,
        budget_status=budget_status,
        chart_data=chart_data,
    )


# ---------------------------------------------------------------------------
# Module 3: Add Transaction
# ---------------------------------------------------------------------------

@app.route("/add-transaction", methods=["GET", "POST"])
@login_required
def add_transaction():
    user_id = current_user.user_id
    default_person = request.args.get("person_id", "").strip()
    form_data = {
        "transaction_type": "Expense",
        "amount": "",
        "category": "",
        "person_id": default_person,
        "transaction_date": date.today().isoformat(),
        "description": "",
    }

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        if request.method == "POST":
            form_data = {
                "transaction_type": request.form.get("transaction_type", "").strip(),
                "amount": request.form.get("amount", "").strip(),
                "category": request.form.get("category", "").strip(),
                "person_id": request.form.get("person_id", "").strip(),
                "transaction_date": request.form.get("transaction_date", "").strip(),
                "description": request.form.get("description", "").strip(),
            }

            cleaned, errors = _validate_transaction_form(request.form, cursor, user_id)
            if errors:
                for err in errors:
                    flash(err, "error")
            else:
                cursor.execute(
                    """
                    INSERT INTO transactions
                        (user_id, person_id, transaction_type, amount, category, transaction_date, description)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        user_id,
                        cleaned["person_id"],
                        cleaned["transaction_type"],
                        cleaned["amount"],
                        cleaned["category"],
                        cleaned["transaction_date"],
                        cleaned["description"],
                    ),
                )
                conn.commit()
                flash(
                    f"{cleaned['transaction_type']} of {format_inr(cleaned['amount'])} saved.",
                    "success",
                )
                return redirect(url_for("transactions"))

        people = _fetch_user_people(cursor, user_id)
        categories = _fetch_user_categories(cursor, user_id)
    except (RuntimeError, Error):
        if conn is not None:
            conn.rollback()
        flash("Database error while saving transaction. Please try again.", "error")
        people = []
        categories = list(DEFAULT_CATEGORIES)
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return render_template(
        "add_transaction.html",
        is_edit=False,
        form_data=form_data,
        people=people,
        categories=categories,
        ordinary_types=ORDINARY_TYPES,
        person_required_types=PERSON_REQUIRED_TYPES,
    )


# ---------------------------------------------------------------------------
# Module 5: All Transactions (List, Filter, Search, Edit, Delete)
# ---------------------------------------------------------------------------

@app.route("/transactions")
@login_required
def transactions():
    user_id = current_user.user_id

    search = request.args.get("q", "").strip()
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()
    category_filter = request.args.get("category", "").strip()
    type_filter = request.args.get("transaction_type", "").strip()

    filters = {
        "q": search,
        "start_date": start_date,
        "end_date": end_date,
        "category": category_filter,
        "transaction_type": type_filter,
    }

    conditions = ["t.user_id = %s"]
    params: list = [user_id]

    if search:
        like_term = f"%{search}%"
        conditions.append(
            "(COALESCE(t.description, '') LIKE %s "
            "OR COALESCE(t.category, '') LIKE %s "
            "OR COALESCE(p.name, '') LIKE %s "
            "OR t.transaction_type LIKE %s)"
        )
        params.extend([like_term, like_term, like_term, like_term])

    parsed_start = None
    parsed_end = None
    if start_date:
        try:
            parsed_start = datetime.strptime(start_date, "%Y-%m-%d").date()
        except ValueError:
            flash("Invalid start date filter ignored.", "info")
            filters["start_date"] = ""

    if end_date:
        try:
            parsed_end = datetime.strptime(end_date, "%Y-%m-%d").date()
        except ValueError:
            flash("Invalid end date filter ignored.", "info")
            filters["end_date"] = ""

    if parsed_start and parsed_end and parsed_start > parsed_end:
        parsed_start, parsed_end = parsed_end, parsed_start
        filters["start_date"] = parsed_start.isoformat()
        filters["end_date"] = parsed_end.isoformat()
        flash("Start date was after end date — date range was swapped automatically.", "info")

    if parsed_start:
        conditions.append("t.transaction_date >= %s")
        params.append(parsed_start.isoformat())

    if parsed_end:
        conditions.append("t.transaction_date <= %s")
        params.append(parsed_end.isoformat())

    if category_filter:
        conditions.append("t.category = %s")
        params.append(category_filter)

    if type_filter:
        if type_filter in ALL_TRANSACTION_TYPES:
            conditions.append("t.transaction_type = %s")
            params.append(type_filter)
        else:
            filters["transaction_type"] = ""

    where_clause = " AND ".join(conditions)

    conn = None
    cursor = None
    rows = []
    categories = []
    summary = {
        "ordinary_income": Decimal("0.00"),
        "ordinary_expense": Decimal("0.00"),
        "ordinary_net": Decimal("0.00"),
        "lending_out": Decimal("0.00"),
        "lending_in": Decimal("0.00"),
    }

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        query = f"""
            SELECT
                t.transaction_id,
                t.person_id,
                t.transaction_type,
                t.amount,
                t.category,
                t.transaction_date,
                t.description,
                p.name AS person_name
            FROM transactions t
            LEFT JOIN people p
                ON t.person_id = p.person_id AND p.user_id = %s
            WHERE {where_clause}
            ORDER BY t.transaction_date DESC, t.transaction_id DESC
        """
        cursor.execute(query, [user_id] + params)
        rows = cursor.fetchall()

        for row in rows:
            amt = Decimal(str(row["amount"] or 0))
            t_type = row["transaction_type"]
            if t_type == "Income":
                summary["ordinary_income"] += amt
            elif t_type == "Expense":
                summary["ordinary_expense"] += amt
            elif t_type in ("Money Given", "Loan Repayment Given"):
                summary["lending_out"] += amt
            elif t_type in ("Money Received", "Loan Repayment Received"):
                summary["lending_in"] += amt

        summary["ordinary_net"] = summary["ordinary_income"] - summary["ordinary_expense"]

        cursor.execute(
            """
            SELECT DISTINCT category
            FROM transactions
            WHERE user_id = %s AND category IS NOT NULL AND category <> ''
            ORDER BY category ASC
            """,
            (user_id,),
        )
        categories = [r["category"] for r in cursor.fetchall()]
    except (RuntimeError, Error):
        flash("Could not load transactions due to a database error.", "error")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return render_template(
        "transactions.html",
        transactions=rows,
        summary=summary,
        filters=filters,
        categories=categories,
        transaction_types=ALL_TRANSACTION_TYPES,
        person_required_types=PERSON_REQUIRED_TYPES,
    )


@app.route("/edit-transaction/<int:transaction_id>", methods=["GET", "POST"])
@login_required
def edit_transaction(transaction_id: int):
    user_id = current_user.user_id

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT transaction_id, person_id, transaction_type, amount, category, transaction_date, description
            FROM transactions
            WHERE transaction_id = %s AND user_id = %s
            """,
            (transaction_id, user_id),
        )
        existing = cursor.fetchone()
        if not existing:
            abort(404)

        form_data = {
            "transaction_type": existing["transaction_type"],
            "amount": f"{Decimal(str(existing['amount'])):.2f}",
            "category": existing["category"] or "",
            "person_id": str(existing["person_id"]) if existing["person_id"] else "",
            "transaction_date": (
                existing["transaction_date"].isoformat()
                if hasattr(existing["transaction_date"], "isoformat")
                else str(existing["transaction_date"])
            ),
            "description": existing["description"] or "",
        }

        if request.method == "POST":
            form_data = {
                "transaction_type": request.form.get("transaction_type", "").strip(),
                "amount": request.form.get("amount", "").strip(),
                "category": request.form.get("category", "").strip(),
                "person_id": request.form.get("person_id", "").strip(),
                "transaction_date": request.form.get("transaction_date", "").strip(),
                "description": request.form.get("description", "").strip(),
            }

            cleaned, errors = _validate_transaction_form(request.form, cursor, user_id)
            if errors:
                for err in errors:
                    flash(err, "error")
            else:
                cursor.execute(
                    """
                    UPDATE transactions
                    SET person_id = %s,
                        transaction_type = %s,
                        amount = %s,
                        category = %s,
                        transaction_date = %s,
                        description = %s
                    WHERE transaction_id = %s AND user_id = %s
                    """,
                    (
                        cleaned["person_id"],
                        cleaned["transaction_type"],
                        cleaned["amount"],
                        cleaned["category"],
                        cleaned["transaction_date"],
                        cleaned["description"],
                        transaction_id,
                        user_id,
                    ),
                )
                conn.commit()
                flash("Transaction updated successfully.", "success")
                return redirect(url_for("transactions"))

        people = _fetch_user_people(cursor, user_id)
        categories = _fetch_user_categories(cursor, user_id)
    except (RuntimeError, Error):
        if conn is not None:
            conn.rollback()
        flash("Database error while updating transaction. Please try again.", "error")
        return redirect(url_for("transactions"))
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return render_template(
        "add_transaction.html",
        is_edit=True,
        transaction_id=transaction_id,
        form_data=form_data,
        people=people,
        categories=categories,
        ordinary_types=ORDINARY_TYPES,
        person_required_types=PERSON_REQUIRED_TYPES,
    )


@app.route("/delete-transaction/<int:transaction_id>", methods=["POST"])
@login_required
def delete_transaction(transaction_id: int):
    user_id = current_user.user_id

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM transactions WHERE transaction_id = %s AND user_id = %s",
            (transaction_id, user_id),
        )
        conn.commit()
        if cursor.rowcount:
            flash("Transaction deleted.", "success")
        else:
            flash("Transaction not found.", "error")
    except (RuntimeError, Error):
        if conn is not None:
            conn.rollback()
        flash("Could not delete transaction due to a database error.", "error")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return redirect(url_for("transactions"))


# ---------------------------------------------------------------------------
# Module 4: Person-Wise Management
# ---------------------------------------------------------------------------

@app.route("/people", methods=["GET", "POST"])
@login_required
def people():
    user_id = current_user.user_id
    search = request.args.get("q", "").strip()

    conn = None
    cursor = None
    people_list = []
    totals = {
        "they_owe_you": Decimal("0.00"),
        "you_owe_them": Decimal("0.00"),
        "net_overall": Decimal("0.00"),
    }

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        if request.method == "POST":
            name = request.form.get("name", "").strip()
            phone = request.form.get("phone", "").strip()

            if not name:
                flash("Person's name is required.", "error")
            elif len(name) > 100:
                flash("Name must be 100 characters or fewer.", "error")
            elif phone and (len(phone) > 15 or not PHONE_RE.match(phone)):
                flash("Please enter a valid phone number (5-15 characters).", "error")
            else:
                cursor.execute(
                    "INSERT INTO people (user_id, name, phone) VALUES (%s, %s, %s)",
                    (user_id, name, phone or None),
                )
                conn.commit()
                flash(f"Added {name} to your people list.", "success")
                return redirect(url_for("people"))

        query = """
            SELECT
                p.person_id,
                p.name,
                p.phone,
                COALESCE(SUM(CASE WHEN t.transaction_type = 'Money Given' THEN t.amount ELSE 0 END), 0) AS money_given,
                COALESCE(SUM(CASE WHEN t.transaction_type = 'Loan Repayment Given' THEN t.amount ELSE 0 END), 0) AS repayment_given,
                COALESCE(SUM(CASE WHEN t.transaction_type = 'Money Received' THEN t.amount ELSE 0 END), 0) AS money_received,
                COALESCE(SUM(CASE WHEN t.transaction_type = 'Loan Repayment Received' THEN t.amount ELSE 0 END), 0) AS repayment_received,
                COUNT(t.transaction_id) AS txn_count
            FROM people p
            LEFT JOIN transactions t
                ON p.person_id = t.person_id AND t.user_id = %s
            WHERE p.user_id = %s
        """
        params: list = [user_id, user_id]
        if search:
            query += " AND p.name LIKE %s"
            params.append(f"%{search}%")

        query += " GROUP BY p.person_id, p.name, p.phone ORDER BY p.name ASC"
        cursor.execute(query, params)
        rows = cursor.fetchall()

        for row in rows:
            calc = _compute_person_totals(row)
            person_entry = {
                "person_id": row["person_id"],
                "name": row["name"],
                "phone": row["phone"],
                "txn_count": row["txn_count"],
                **calc,
            }
            people_list.append(person_entry)

            if calc["remaining_balance"] > 0:
                totals["they_owe_you"] += calc["remaining_balance"]
            elif calc["remaining_balance"] < 0:
                totals["you_owe_them"] += abs(calc["remaining_balance"])

        totals["net_overall"] = totals["they_owe_you"] - totals["you_owe_them"]
    except (RuntimeError, Error):
        if conn is not None:
            conn.rollback()
        flash("Database error while loading people.", "error")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return render_template(
        "people.html",
        people=people_list,
        totals=totals,
        search=search,
    )


@app.route("/people/quick-add", methods=["POST"])
@login_required
def quick_add_person():
    """JSON endpoint to add a person inline from /add-transaction."""
    user_id = current_user.user_id
    payload = request.get_json(silent=True) or request.form
    name = (payload.get("name") or "").strip()
    phone = (payload.get("phone") or "").strip()

    if not name:
        return jsonify({"ok": False, "error": "Name is required."}), 400
    if len(name) > 100:
        return jsonify({"ok": False, "error": "Name must be 100 characters or fewer."}), 400
    if phone and (len(phone) > 15 or not PHONE_RE.match(phone)):
        return jsonify({"ok": False, "error": "Enter a valid phone number (5-15 digits)."}), 400

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO people (user_id, name, phone) VALUES (%s, %s, %s)",
            (user_id, name, phone or None),
        )
        conn.commit()
        return jsonify(
            {"ok": True, "person_id": cursor.lastrowid, "name": name, "phone": phone}
        ), 201
    except (RuntimeError, Error):
        if conn is not None:
            conn.rollback()
        return jsonify({"ok": False, "error": "Could not add person right now."}), 500
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()


@app.route("/person/<int:person_id>")
@login_required
def person_details(person_id: int):
    user_id = current_user.user_id

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT person_id, name, phone FROM people WHERE person_id = %s AND user_id = %s",
            (person_id, user_id),
        )
        person = cursor.fetchone()
        if not person:
            abort(404)

        cursor.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN transaction_type = 'Money Given' THEN amount ELSE 0 END), 0) AS money_given,
                COALESCE(SUM(CASE WHEN transaction_type = 'Loan Repayment Given' THEN amount ELSE 0 END), 0) AS repayment_given,
                COALESCE(SUM(CASE WHEN transaction_type = 'Money Received' THEN amount ELSE 0 END), 0) AS money_received,
                COALESCE(SUM(CASE WHEN transaction_type = 'Loan Repayment Received' THEN amount ELSE 0 END), 0) AS repayment_received
            FROM transactions
            WHERE user_id = %s AND person_id = %s
            """,
            (user_id, person_id),
        )
        summary_row = cursor.fetchone() or {}
        totals = _compute_person_totals(summary_row)

        cursor.execute(
            """
            SELECT transaction_id, transaction_type, amount, category, transaction_date, description
            FROM transactions
            WHERE user_id = %s AND person_id = %s
            ORDER BY transaction_date DESC, transaction_id DESC
            """,
            (user_id, person_id),
        )
        history = cursor.fetchall()
    except (RuntimeError, Error):
        flash("Database error while loading person details.", "error")
        return redirect(url_for("people"))
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return render_template(
        "person_details.html",
        person=person,
        totals=totals,
        history=history,
        ordinary_types=ORDINARY_TYPES,
    )


@app.route("/person/<int:person_id>/edit", methods=["POST"])
@login_required
def edit_person(person_id: int):
    user_id = current_user.user_id
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()

    if not name:
        flash("Person's name is required.", "error")
        return redirect(url_for("person_details", person_id=person_id))
    if len(name) > 100:
        flash("Name must be 100 characters or fewer.", "error")
        return redirect(url_for("person_details", person_id=person_id))
    if phone and (len(phone) > 15 or not PHONE_RE.match(phone)):
        flash("Please enter a valid phone number (5-15 characters).", "error")
        return redirect(url_for("person_details", person_id=person_id))

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE people SET name = %s, phone = %s WHERE person_id = %s AND user_id = %s",
            (name, phone or None, person_id, user_id),
        )
        conn.commit()
        if cursor.rowcount:
            flash(f"Updated {name}.", "success")
        else:
            cursor.execute(
                "SELECT 1 FROM people WHERE person_id = %s AND user_id = %s",
                (person_id, user_id),
            )
            if cursor.fetchone():
                flash("No changes were made.", "info")
            else:
                abort(404)
    except (RuntimeError, Error):
        if conn is not None:
            conn.rollback()
        flash("Could not update person due to a database error.", "error")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return redirect(url_for("person_details", person_id=person_id))


@app.route("/person/<int:person_id>/delete", methods=["POST"])
@login_required
def delete_person(person_id: int):
    """Delete a person while preserving all linked transactions (ON DELETE SET NULL)."""
    user_id = current_user.user_id

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT name FROM people WHERE person_id = %s AND user_id = %s",
            (person_id, user_id),
        )
        person = cursor.fetchone()
        if not person:
            flash("Person not found.", "error")
            return redirect(url_for("people"))

        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM transactions WHERE user_id = %s AND person_id = %s",
            (user_id, person_id),
        )
        linked_count = int(cursor.fetchone()["cnt"])

        cursor.execute(
            "DELETE FROM people WHERE person_id = %s AND user_id = %s",
            (person_id, user_id),
        )
        conn.commit()

        if linked_count > 0:
            flash(
                f"Deleted {person['name']}. {linked_count} linked transaction(s) were preserved in your ledger with person set to '—'.",
                "info",
            )
        else:
            flash(f"Deleted {person['name']}.", "success")
    except (RuntimeError, Error):
        if conn is not None:
            conn.rollback()
        flash("Could not delete person due to a database error.", "error")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return redirect(url_for("people"))


# ---------------------------------------------------------------------------
# Module 6: Reports & Analytics
# ---------------------------------------------------------------------------

@app.route("/reports")
@login_required
def reports():
    user_id = current_user.user_id
    today = date.today()

    year_raw = request.args.get("year", "").strip()
    try:
        selected_year = int(year_raw) if year_raw else today.year
        if selected_year < 2000 or selected_year > 2100:
            selected_year = today.year
    except ValueError:
        selected_year = today.year

    available_years = [today.year]
    daily_rows = []
    weekly_rows = []
    monthly_rows = []
    yearly_rows = []
    category_rows = []
    person_rows = []
    income_vs_expense_totals = {
        "income": Decimal("0.00"),
        "expense": Decimal("0.00"),
        "net": Decimal("0.00"),
    }
    chart_data = {}

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Available years from user's transactions
        cursor.execute(
            """
            SELECT DISTINCT YEAR(transaction_date) AS yr
            FROM transactions
            WHERE user_id = %s
            ORDER BY yr DESC
            """,
            (user_id,),
        )
        years_set = {int(r["yr"]) for r in cursor.fetchall()}
        years_set.add(today.year)
        years_set.add(selected_year)
        available_years = sorted(years_set, reverse=True)

        # 1. Daily Expenses (last 14 days, Expense only)
        daily_start = today - timedelta(days=13)
        cursor.execute(
            """
            SELECT transaction_date AS dt, COALESCE(SUM(amount), 0) AS total
            FROM transactions
            WHERE user_id = %s
              AND transaction_type = 'Expense'
              AND transaction_date BETWEEN %s AND %s
            GROUP BY dt
            ORDER BY dt ASC
            """,
            (user_id, daily_start, today),
        )
        daily_map = {r["dt"]: Decimal(str(r["total"])) for r in cursor.fetchall()}
        for i in range(14):
            d = daily_start + timedelta(days=i)
            amt = daily_map.get(d, Decimal("0.00"))
            daily_rows.append({"label": d.strftime("%d %b"), "date": d.isoformat(), "amount": amt})

        # 2. Weekly Expenses (last 8 ISO weeks, Expense only)
        current_monday = today - timedelta(days=today.weekday())
        weekly_start = current_monday - timedelta(weeks=7)
        cursor.execute(
            """
            SELECT transaction_date AS dt, amount
            FROM transactions
            WHERE user_id = %s
              AND transaction_type = 'Expense'
              AND transaction_date BETWEEN %s AND %s
            """,
            (user_id, weekly_start, today),
        )
        week_buckets: dict[date, Decimal] = {}
        for r in cursor.fetchall():
            dt_val = r["dt"]
            wk_monday = dt_val - timedelta(days=dt_val.weekday())
            week_buckets[wk_monday] = week_buckets.get(wk_monday, Decimal("0.00")) + Decimal(
                str(r["amount"])
            )
        for i in range(8):
            wk_start = weekly_start + timedelta(weeks=i)
            wk_end = wk_start + timedelta(days=6)
            amt = week_buckets.get(wk_start, Decimal("0.00"))
            weekly_rows.append(
                {
                    "label": wk_start.strftime("%d %b"),
                    "range": f"{wk_start.strftime('%d %b')} – {wk_end.strftime('%d %b')}",
                    "amount": amt,
                }
            )

        # 3. Monthly Expenses & Income vs Expenses for selected_year (strictly ordinary types)
        cursor.execute(
            """
            SELECT
                MONTH(transaction_date) AS mo,
                COALESCE(SUM(CASE WHEN transaction_type = 'Income' THEN amount ELSE 0 END), 0) AS income_total,
                COALESCE(SUM(CASE WHEN transaction_type = 'Expense' THEN amount ELSE 0 END), 0) AS expense_total
            FROM transactions
            WHERE user_id = %s
              AND YEAR(transaction_date) = %s
              AND transaction_type IN ('Income', 'Expense')
            GROUP BY mo
            ORDER BY mo ASC
            """,
            (user_id, selected_year),
        )
        mo_map = {
            int(r["mo"]): (
                Decimal(str(r["income_total"])),
                Decimal(str(r["expense_total"])),
            )
            for r in cursor.fetchall()
        }
        for mo in range(1, 13):
            inc, exp = mo_map.get(mo, (Decimal("0.00"), Decimal("0.00")))
            monthly_rows.append(
                {
                    "month": mo,
                    "label": MONTH_SHORT[mo - 1],
                    "full_label": MONTH_NAMES[mo - 1],
                    "income": inc,
                    "expense": exp,
                    "net": inc - exp,
                }
            )
            income_vs_expense_totals["income"] += inc
            income_vs_expense_totals["expense"] += exp
        income_vs_expense_totals["net"] = (
            income_vs_expense_totals["income"] - income_vs_expense_totals["expense"]
        )

        # 4. Yearly Expenses (Expense only)
        cursor.execute(
            """
            SELECT
                YEAR(transaction_date) AS yr,
                COALESCE(SUM(CASE WHEN transaction_type = 'Income' THEN amount ELSE 0 END), 0) AS income_total,
                COALESCE(SUM(CASE WHEN transaction_type = 'Expense' THEN amount ELSE 0 END), 0) AS expense_total
            FROM transactions
            WHERE user_id = %s
              AND transaction_type IN ('Income', 'Expense')
            GROUP BY yr
            ORDER BY yr ASC
            """,
            (user_id,),
        )
        for r in cursor.fetchall():
            inc = Decimal(str(r["income_total"]))
            exp = Decimal(str(r["expense_total"]))
            yearly_rows.append(
                {"year": int(r["yr"]), "income": inc, "expense": exp, "net": inc - exp}
            )

        # 5. Category-wise Spending (Expense only, all-time for selected_year filter? Show selected_year + fallback note)
        cursor.execute(
            """
            SELECT
                COALESCE(NULLIF(TRIM(category), ''), 'Uncategorized') AS cat_label,
                COALESCE(SUM(amount), 0) AS total,
                COUNT(*) AS txn_count
            FROM transactions
            WHERE user_id = %s
              AND transaction_type = 'Expense'
              AND YEAR(transaction_date) = %s
            GROUP BY cat_label
            ORDER BY total DESC
            """,
            (user_id, selected_year),
        )
        raw_cats = cursor.fetchall()
        cat_sum = sum((Decimal(str(r["total"])) for r in raw_cats), Decimal("0.00"))
        for r in raw_cats:
            amt = Decimal(str(r["total"]))
            share = round(float((amt / cat_sum) * Decimal("100")), 1) if cat_sum > 0 else 0.0
            category_rows.append(
                {
                    "category": r["cat_label"],
                    "amount": amt,
                    "count": r["txn_count"],
                    "share": share,
                }
            )

        # 6. Person-wise Lending/Borrowing Summary (strictly excludes Income & Expense)
        cursor.execute(
            """
            SELECT
                p.person_id,
                p.name,
                COALESCE(SUM(CASE WHEN t.transaction_type = 'Money Given' THEN t.amount ELSE 0 END), 0) AS money_given,
                COALESCE(SUM(CASE WHEN t.transaction_type = 'Loan Repayment Given' THEN t.amount ELSE 0 END), 0) AS repayment_given,
                COALESCE(SUM(CASE WHEN t.transaction_type = 'Money Received' THEN t.amount ELSE 0 END), 0) AS money_received,
                COALESCE(SUM(CASE WHEN t.transaction_type = 'Loan Repayment Received' THEN t.amount ELSE 0 END), 0) AS repayment_received
            FROM people p
            LEFT JOIN transactions t
                ON p.person_id = t.person_id AND t.user_id = %s
            WHERE p.user_id = %s
            GROUP BY p.person_id, p.name
            ORDER BY p.name ASC
            """,
            (user_id, user_id),
        )
        for r in cursor.fetchall():
            calc = _compute_person_totals(r)
            person_rows.append({"person_id": r["person_id"], "name": r["name"], **calc})

        chart_data = {
            "daily_labels": [r["label"] for r in daily_rows],
            "daily_values": [float(r["amount"]) for r in daily_rows],
            "weekly_labels": [r["label"] for r in weekly_rows],
            "weekly_values": [float(r["amount"]) for r in weekly_rows],
            "monthly_labels": [r["label"] for r in monthly_rows],
            "monthly_income": [float(r["income"]) for r in monthly_rows],
            "monthly_expense": [float(r["expense"]) for r in monthly_rows],
            "yearly_labels": [str(r["year"]) for r in yearly_rows],
            "yearly_expense": [float(r["expense"]) for r in yearly_rows],
            "category_labels": [r["category"] for r in category_rows],
            "category_values": [float(r["amount"]) for r in category_rows],
            "person_labels": [r["name"] for r in person_rows],
            "person_given": [float(r["total_given"]) for r in person_rows],
            "person_received": [float(r["total_received"]) for r in person_rows],
        }
    except (RuntimeError, Error):
        flash("Could not generate reports due to a database error.", "error")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return render_template(
        "reports.html",
        selected_year=selected_year,
        available_years=available_years,
        daily_rows=daily_rows,
        weekly_rows=weekly_rows,
        monthly_rows=monthly_rows,
        yearly_rows=yearly_rows,
        category_rows=category_rows,
        person_rows=person_rows,
        ive_totals=income_vs_expense_totals,
        chart_data=chart_data,
    )


# ---------------------------------------------------------------------------
# Module 7: Monthly Budget
# ---------------------------------------------------------------------------

@app.route("/budget", methods=["GET", "POST"])
@login_required
def budget():
    user_id = current_user.user_id
    today = date.today()

    try:
        selected_month = int(request.values.get("month", today.month))
        if selected_month < 1 or selected_month > 12:
            selected_month = today.month
    except ValueError:
        selected_month = today.month

    try:
        selected_year = int(request.values.get("year", today.year))
        if selected_year < 2000 or selected_year > 2100:
            selected_year = today.year
    except ValueError:
        selected_year = today.year

    budget_status = None
    all_budgets = []
    year_options = list(range(today.year - 2, today.year + 4))

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        if request.method == "POST":
            amount_raw = request.form.get("budget_amount", "").strip()
            try:
                budget_amount = Decimal(amount_raw).quantize(Decimal("0.01"))
                if not budget_amount.is_finite() or budget_amount <= 0:
                    flash("Budget amount must be greater than zero.", "error")
                elif budget_amount > MAX_AMOUNT:
                    flash("Budget amount exceeds the maximum supported value.", "error")
                else:
                    cursor.execute(
                        """
                        INSERT INTO budgets (user_id, month, year, budget_amount)
                        VALUES (%s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE budget_amount = VALUES(budget_amount)
                        """,
                        (user_id, selected_month, selected_year, budget_amount),
                    )
                    conn.commit()
                    flash(
                        f"Budget for {MONTH_NAMES[selected_month - 1]} {selected_year} set to {format_inr(budget_amount)}.",
                        "success",
                    )
                    return redirect(
                        url_for("budget", month=selected_month, year=selected_year)
                    )
            except (InvalidOperation, ValueError):
                flash("Please enter a valid numeric budget amount.", "error")

        budget_status = _get_budget_status(cursor, user_id, selected_month, selected_year)

        cursor.execute(
            """
            SELECT
                b.budget_id,
                b.month,
                b.year,
                b.budget_amount,
                COALESCE(SUM(CASE WHEN t.transaction_type = 'Expense' THEN t.amount ELSE 0 END), 0) AS spent
            FROM budgets b
            LEFT JOIN transactions t
                ON t.user_id = b.user_id
               AND MONTH(t.transaction_date) = b.month
               AND YEAR(t.transaction_date) = b.year
            WHERE b.user_id = %s
            GROUP BY b.budget_id, b.month, b.year, b.budget_amount
            ORDER BY b.year DESC, b.month DESC
            """,
            (user_id,),
        )
        for r in cursor.fetchall():
            b_amt = Decimal(str(r["budget_amount"]))
            b_spent = Decimal(str(r["spent"]))
            all_budgets.append(
                {
                    "budget_id": r["budget_id"],
                    "month": int(r["month"]),
                    "year": int(r["year"]),
                    "label": f"{MONTH_NAMES[int(r['month']) - 1]} {r['year']}",
                    "budget_amount": b_amt,
                    "spent": b_spent,
                    "remaining": b_amt - b_spent,
                    "exceeded": b_spent > b_amt,
                }
            )
    except (RuntimeError, Error):
        if conn is not None:
            conn.rollback()
        flash("Database error while managing budget.", "error")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return render_template(
        "budget.html",
        selected_month=selected_month,
        selected_year=selected_year,
        month_options=list(enumerate(MONTH_NAMES, start=1)),
        year_options=year_options,
        budget_status=budget_status,
        all_budgets=all_budgets,
    )


@app.route("/budget/delete/<int:budget_id>", methods=["POST"])
@login_required
def delete_budget(budget_id: int):
    user_id = current_user.user_id
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM budgets WHERE budget_id = %s AND user_id = %s",
            (budget_id, user_id),
        )
        conn.commit()
        if cursor.rowcount:
            flash("Monthly budget removed.", "success")
        else:
            flash("Budget entry not found.", "error")
    except (RuntimeError, Error):
        if conn is not None:
            conn.rollback()
        flash("Could not delete budget due to a database error.", "error")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()
    return redirect(url_for("budget"))


# ---------------------------------------------------------------------------
# Module 8: Profile & Settings
# ---------------------------------------------------------------------------

@app.route("/profile")
@login_required
def profile():
    user_id = current_user.user_id
    custom_categories = []
    account_stats = {"txn_count": 0, "people_count": 0, "budget_count": 0}

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT category_id, name, created_at FROM categories WHERE user_id = %s ORDER BY name ASC",
            (user_id,),
        )
        custom_categories = cursor.fetchall()

        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM transactions WHERE user_id = %s",
            (user_id,),
        )
        account_stats["txn_count"] = cursor.fetchone()["cnt"]

        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM people WHERE user_id = %s",
            (user_id,),
        )
        account_stats["people_count"] = cursor.fetchone()["cnt"]

        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM budgets WHERE user_id = %s",
            (user_id,),
        )
        account_stats["budget_count"] = cursor.fetchone()["cnt"]
    except (RuntimeError, Error):
        flash("Could not load profile settings due to a database error.", "error")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return render_template(
        "profile.html",
        custom_categories=custom_categories,
        default_categories=DEFAULT_CATEGORIES,
        account_stats=account_stats,
    )


@app.route("/profile/update", methods=["POST"])
@login_required
def update_profile():
    user_id = current_user.user_id
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()

    if not name or not email:
        flash("Name and email are required.", "error")
        return redirect(url_for("profile"))
    if len(name) > 100:
        flash("Name must be 100 characters or fewer.", "error")
        return redirect(url_for("profile"))
    if len(email) > 100 or not EMAIL_RE.match(email):
        flash("Please enter a valid email address.", "error")
        return redirect(url_for("profile"))

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT user_id FROM users WHERE email = %s AND user_id <> %s",
            (email, user_id),
        )
        if cursor.fetchone():
            flash("That email address is already used by another account.", "error")
            return redirect(url_for("profile"))

        cursor.execute(
            "UPDATE users SET name = %s, email = %s WHERE user_id = %s",
            (name, email, user_id),
        )
        conn.commit()
        flash("Profile details updated successfully.", "success")
    except IntegrityError:
        if conn is not None:
            conn.rollback()
        flash("That email address is already in use.", "error")
    except (RuntimeError, Error):
        if conn is not None:
            conn.rollback()
        flash("Could not update profile due to a database error.", "error")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return redirect(url_for("profile"))


@app.route("/profile/password", methods=["POST"])
@login_required
def change_password():
    user_id = current_user.user_id
    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not new_password or not confirm_password:
        flash("New password and confirmation are required.", "error")
        return redirect(url_for("profile"))
    if len(new_password) < 6:
        flash("New password must be at least 6 characters long.", "error")
        return redirect(url_for("profile"))
    if new_password != confirm_password:
        flash("New passwords do not match.", "error")
        return redirect(url_for("profile"))

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT password FROM users WHERE user_id = %s",
            (user_id,),
        )
        row = cursor.fetchone()
        if not row:
            flash("User account not found.", "error")
            return redirect(url_for("profile"))

        if row["password"] is not None:
            if not current_password:
                flash("Current password is required.", "error")
                return redirect(url_for("profile"))
            if not check_password_hash(row["password"], current_password):
                flash("Current password is incorrect.", "error")
                return redirect(url_for("profile"))
            if check_password_hash(row["password"], new_password):
                flash("New password must be different from your current password.", "error")
                return redirect(url_for("profile"))

        new_hash = generate_password_hash(new_password)
        cursor.execute(
            "UPDATE users SET password = %s WHERE user_id = %s",
            (new_hash, user_id),
        )
        conn.commit()
        if row["password"] is None:
            flash("Password set! You can now log in with email or Google.", "success")
        else:
            flash("Password changed successfully.", "success")
    except (RuntimeError, Error):
        if conn is not None:
            conn.rollback()
        flash("Could not change password due to a database error.", "error")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return redirect(url_for("profile"))


@app.route("/profile/categories/add", methods=["POST"])
@login_required
def add_category():
    user_id = current_user.user_id
    name = request.form.get("category_name", "").strip()

    if not name:
        flash("Category name is required.", "error")
        return redirect(url_for("profile"))
    if len(name) > 50:
        flash("Category name must be 50 characters or fewer.", "error")
        return redirect(url_for("profile"))
    if name.lower() in {c.lower() for c in DEFAULT_CATEGORIES}:
        flash(f"'{name}' is already included in the built-in categories.", "info")
        return redirect(url_for("profile"))

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT category_id FROM categories WHERE user_id = %s AND LOWER(name) = LOWER(%s)",
            (user_id, name),
        )
        if cursor.fetchone():
            flash(f"Category '{name}' already exists in your list.", "info")
            return redirect(url_for("profile"))

        cursor.execute(
            "INSERT INTO categories (user_id, name) VALUES (%s, %s)",
            (user_id, name),
        )
        conn.commit()
        flash(f"Added custom category '{name}'.", "success")
    except IntegrityError:
        if conn is not None:
            conn.rollback()
        flash(f"Category '{name}' already exists.", "info")
    except (RuntimeError, Error):
        if conn is not None:
            conn.rollback()
        flash("Could not add category due to a database error.", "error")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return redirect(url_for("profile"))


@app.route("/profile/categories/delete/<int:category_id>", methods=["POST"])
@login_required
def delete_category(category_id: int):
    user_id = current_user.user_id

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM categories WHERE category_id = %s AND user_id = %s",
            (category_id, user_id),
        )
        conn.commit()
        if cursor.rowcount:
            flash("Custom category removed. Existing transactions keep their label.", "success")
        else:
            flash("Category not found.", "error")
    except (RuntimeError, Error):
        if conn is not None:
            conn.rollback()
        flash("Could not delete category due to a database error.", "error")
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None and conn.is_connected():
            conn.close()

    return redirect(url_for("profile"))


@app.errorhandler(404)
def not_found(_err):
    if current_user.is_authenticated:
        flash("The requested page or record was not found.", "error")
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
