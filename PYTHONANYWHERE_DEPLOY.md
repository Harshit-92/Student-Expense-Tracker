# PythonAnywhere Deployment Guide — Student Expense Manager

Follow these steps to deploy **Student Expense Manager** (Flask + MySQL + Email/Google Login) on [PythonAnywhere](https://www.pythonanywhere.com/).

---

## 1. Upload or Clone Your Project

Open a **Bash console** on PythonAnywhere and clone your repository (or upload the project folder):

```bash
cd ~
git clone <your-repo-url> Student_Expense_Manager
cd ~/Student_Expense_Manager
```

*(Never commit `.env` or `venv/` to Git — you will create both directly on PythonAnywhere.)*

---

## 2. Create a Virtual Environment & Install Dependencies

```bash
cd ~/Student_Expense_Manager
python3.10 -m venv venv   # or python3.11 / python3.12 depending on your PythonAnywhere account
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Note the exact Python version you used (`python --version`) for the Web tab below.

---

## 3. Set Up MySQL Database on PythonAnywhere

1. Open the **Databases** tab in PythonAnywhere.
2. Create a MySQL password if you haven't already.
3. Create a database named `student_expense_manager` — PythonAnywhere names it:
   `<username>$student_expense_manager`
4. Note your **Database host address**:
   `<username>.mysql.pythonanywhere-services.com`
5. In the **Bash console**, import `schema.sql` directly into that pre-created database (no `CREATE DATABASE` needed):

```bash
cd ~/Student_Expense_Manager
mysql -u <username> -h <username>.mysql.pythonanywhere-services.com -p '<username>$student_expense_manager' < schema.sql
```

Verify tables were created:

```bash
mysql -u <username> -h <username>.mysql.pythonanywhere-services.com -p '<username>$student_expense_manager' -e "SHOW TABLES;"
```

Expected output: `budgets`, `categories`, `people`, `transactions`, `users`.

---

## 4. Create `.env` on PythonAnywhere

Generate a fresh `SECRET_KEY`:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Create `~/Student_Expense_Manager/.env` (replace `<...>` with your real values):

```env
SECRET_KEY=<generated-64-char-hex-key>
DB_HOST=<username>.mysql.pythonanywhere-services.com
DB_PORT=3306
DB_USER=<username>
DB_PASSWORD=<your-pythonanywhere-mysql-password>
DB_NAME=<username>$student_expense_manager
GOOGLE_CLIENT_ID=<your-google-client-id>
GOOGLE_CLIENT_SECRET=<your-google-client-secret>
```

Test the database connection:

```bash
source ~/Student_Expense_Manager/venv/bin/activate
python ~/Student_Expense_Manager/database.py
```

Expected output: `Connected to MySQL database '<username>$student_expense_manager' successfully.`

---

## 5. Configure Google Cloud Console (Sign in with Google)

1. Go to [Google Cloud Console](https://console.cloud.google.com/) → **APIs & Services** → **Credentials**.
2. Create (or edit) your **OAuth 2.0 Client ID** (Application type: **Web application**).
3. Add **Authorized redirect URIs**:
   - Local development: `http://127.0.0.1:5000/auth/google/callback`
   - PythonAnywhere: `https://<username>.pythonanywhere.com/auth/google/callback`
4. Copy the **Client ID** and **Client Secret** into `~/Student_Expense_Manager/.env`.

> **Note:** `app.py` enables Werkzeug's `ProxyFix` middleware so Google OAuth redirect URLs automatically use `https://` behind PythonAnywhere's proxy.

---

## 6. Configure the Web App & WSGI File

1. Go to the **Web** tab → **Add a new web app** → **Manual configuration** → choose the same Python version as your `venv`.
2. Set **Source code**: `/home/<username>/Student_Expense_Manager`
3. Set **Virtualenv**: `/home/<username>/Student_Expense_Manager/venv`
4. Open the **WSGI configuration file** link and replace its contents with:

```python
import os
import sys
from dotenv import load_dotenv

project_home = "/home/<username>/Student_Expense_Manager"
if project_home not in sys.path:
    sys.path.insert(0, project_home)

# Load environment variables before importing app
load_dotenv(os.path.join(project_home, ".env"))

from app import app as application  # noqa: E402
```

5. *(Optional, for faster static file serving)* Under **Static files**, add:
   - URL: `/static/`
   - Directory: `/home/<username>/Student_Expense_Manager/static`
6. Enable **Force HTTPS** under the **Security** section on the Web tab.
7. Click **Reload `<username>.pythonanywhere.com`**.

---

## 7. Verify After Deployment

- Visit `https://<username>.pythonanywhere.com` — should redirect to `/login`.
- Test **Create one** (email/password) and **Sign in with Google**.
- Add a transaction, refresh the page, and confirm persistence from MySQL.
- Check **Error log** on the Web tab if anything fails to load.
