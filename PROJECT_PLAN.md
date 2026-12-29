# Student Expense Manager — Project Plan
# Student Expense Manager — Final Project Plan (MySQL + Google Login + PythonAnywhere)

## 1. Overview
A full-stack web application for students to track daily expenses, income, monthly budgets, and person-wise lending/borrowing transactions.

## 2. Technology Stack
- **Backend:** Python, Flask, Flask-Login, Werkzeug, Authlib (Google OAuth 2.0), python-dotenv
- **Database:** MySQL (`mysql-connector-python`)
- **Frontend:** HTML5, CSS3, JavaScript (Vanilla), Chart.js
- **Hosting:** PythonAnywhere (Free Flask + MySQL hosting)
- **Currency:** INR (`₹`)

## 3. Core Engineering & Accounting Rules (Strict)
1. **User Isolation:** Every query for `people`, `transactions`, and `budgets` MUST filter by the logged-in user's `user_id`.
2. **Security:** Hash local passwords with Werkzeug. Use parameterized SQL queries (`%s`) everywhere. Load all secrets and DB credentials from `.env`.
3. **Accounting Separation:**
   - **Ordinary Income:** `Income` only.
   - **Ordinary Expenses:** `Expense` only.
   - **Person-Wise Lending/Borrowing:** `Money Given`, `Money Received`, `Loan Repayment Given`, and `Loan Repayment Received` MUST NOT be counted as ordinary `Expense` or `Income` in spending reports or monthly budgets.
   - **Person Balance Logic:** Clearly show total given, total received, and remaining balance (positive = they owe you, negative = you owe them, zero = settled).

## 4. Environment Variables (`.env`)
```env
SECRET_KEY=your_random_secret_key
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=student_expense_manager
GOOGLE_CLIENT_ID=your_google_client_id
GOOGLE_CLIENT_SECRET=your_google_client_secret
## 1. Overview
A full-stack web application for students to track daily expenses, income, monthly budgets, and person-wise lending/borrowing transactions.

## 2. Technology Stack
- **Backend:** Python, Flask, Flask-Login, Werkzeug (password hashing), python-dotenv
- **Database:** MySQL (`mysql-connector-python`)
- **Frontend:** HTML5, CSS3, JavaScript (Vanilla), Chart.js
- **Currency:** INR (`₹`)

## 3. Core Engineering & Accounting Rules (Strict)
1. **User Isolation:** Every database query for `people`, `transactions`, and `budgets` MUST filter by the logged-in user's `user_id`.
2. **Security:** Hash all passwords with Werkzeug (`generate_password_hash` / `check_password_hash`). Use parameterized SQL queries (`%s`) everywhere. Store MySQL credentials and `SECRET_KEY` in `.env` (never hardcode).
3. **Accounting Separation:**
   - **Ordinary Income:** `Income` only.
   - **Ordinary Expenses:** `Expense` only.
   - **Net Balance:** `Total Income - Total Expenses` (or clearly separated from lending/borrowing).
   - **Person-Wise Lending/Borrowing:** `Money Given`, `Money Received`, `Loan Repayment Given`, and `Loan Repayment Received` MUST NOT be counted as ordinary `Expense` or `Income` in spending reports or monthly budgets.
   - **Person Balance Logic:**
     - Money Given to Person = sum of `Money Given`
     - Money Received Back from Person = sum of `Loan Repayment Received` (and/or `Money Received` depending on direction)
     - Track net amount owed clearly: positive = they owe you, negative = you owe them, zero = settled.

## 4. Database Schema (`student_expense_manager`)

```sql
CREATE DATABASE IF NOT EXISTS student_expense_manager;
USE student_expense_manager;

CREATE TABLE users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE people (
    person_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    name VARCHAR(100) NOT NULL,
    phone VARCHAR(15),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE transactions (
    transaction_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    person_id INT NULL,
    transaction_type VARCHAR(30) NOT NULL,
    amount DECIMAL(10,2) NOT NULL,
    category VARCHAR(50),
    transaction_date DATE NOT NULL,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (person_id) REFERENCES people(person_id) ON DELETE SET NULL
);

CREATE TABLE budgets (
    budget_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    month INT NOT NULL,
    year INT NOT NULL,
    budget_amount DECIMAL(10,2) NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    UNIQUE (user_id, month, year)
);
```

## 5. Folder Structure

```text
Student_Expense_Manager/
├── .env
├── .gitignore
├── PROJECT_PLAN.md
├── README.md
├── requirements.txt
├── schema.sql
├── database.py
├── app.py
├── templates/
│   ├── base.html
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
    │   └── script.js
    └── images/
```

## 6. Modules & Routes

### Module 1: Authentication (`/register`, `/login`, `/logout`)

* Register with `name`, `email`, `password`.
* Login with `email`, `password` using Flask-Login session management.
* Protect all app routes with `@login_required`.

### Module 2: Dashboard (`/dashboard`)

* **Summary Cards:** Total Income, Total Expenses, Money Given, Money Received Back, Net Balance.
* **Widgets:** Highest spending category, recent transactions list, monthly budget warning banner (if expenses exceed monthly budget).
* **Charts (Chart.js):** Monthly expense trend chart, category-wise expense breakdown chart.

### Module 3: Add Transaction (`/add-transaction`)

* **Fields:** `transaction_type`, `amount`, `category`, `person_id` (dropdown + quick-add person option), `transaction_date`, `description`.
* **Transaction Types:**
  * `Expense` (person optional)
  * `Income` (person optional)
  * `Money Given` (person required)
  * `Money Received` (person required)
  * `Loan Repayment Given` (person required)
  * `Loan Repayment Received` (person required)

### Module 4: Person-Wise Management (`/people`, `/person/<int:person_id>`)

* Add person (`name`, optional `phone`) and search by name.
* Person detail page: full transaction history with that person, total money given, total money received, and remaining balance owed.

### Module 5: All Transactions (`/transactions`, `/edit-transaction/<int:id>`, `/delete-transaction/<int:id>`)

* Table showing Date, Person (`—` if none), Type, Category, Amount, Description, and Edit/Delete actions.
* Search bar + filters for Date range, Category, and Transaction Type.

### Module 6: Reports & Analytics (`/reports`)

* Breakdowns for: Daily, Weekly, Monthly, and Yearly expenses.
* Category-wise spending chart (Chart.js).
* Person-wise money given vs. received summary.
* Income vs. Expenses comparison chart.

### Module 7: Monthly Budget (`/budget`)

* Set or update monthly spending limit (`month`, `year`, `budget_amount`).
* Display: Monthly Budget, Total Expenses for the month, Remaining Budget, and visual warning when exceeded.

### Module 8: Profile & Settings (`/profile`)

* Update `name` and `email`.
* Change password (verify current password first).
* Manage custom expense categories.
* Quick link to monthly budget and logout.
