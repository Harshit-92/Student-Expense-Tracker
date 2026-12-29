# Free Deployment Guide: Render + TiDB Cloud (MySQL)

100% free setup (**no credit card required**) keeping full MySQL compatibility and HTTPS Google Sign-In.

---

## Step 1: Create a Free Database on TiDB Cloud

1. Sign up at **[tidbcloud.com](https://tidbcloud.com/)** (use Google or email — no credit card needed).
2. Click **Create Cluster** → choose **Serverless** (**TiDB Cloud Starter** — free, 5 GiB storage).
3. Pick the region closest to you (e.g. **Mumbai / ap-south-1** or **Singapore / ap-southeast-1**) → click **Create**.
4. Once ready, click **Connect**:
   - Click **Generate Password** and **copy it immediately**.
   - Note these exact values shown in the dialog:
     - **Host** (e.g. `gateway01.ap-southeast-1.prod.aws.tidbcloud.com`)
     - **Port**: `4000`
     - **User** (e.g. `3xYzAbC.root`)
     - **Password** (the generated password)
5. Create the database & tables directly in TiDB Cloud's browser **SQL Editor**:
   - Click **SQL Editor** in the left menu.
   - First run:
     ```sql
     CREATE DATABASE IF NOT EXISTS student_expense_manager;
     USE student_expense_manager;
     ```
   - Then paste the entire contents of **`schema.sql`** and click **Run**.
   - Verify with:
     ```sql
     SHOW TABLES;
     ```
     Expected: `budgets`, `categories`, `people`, `transactions`, `users`.

---

## Step 2: Push Latest Changes to GitHub

From your local project folder (`D:\Project\project1\Student_Expense_Manager`) in PowerShell:

```powershell
git add .
git commit -m "Add Render (gunicorn) and TiDB Cloud SSL support"
git push
```

---

## Step 3: Deploy Flask App on Render (Free Web Service)

1. Sign up at **[render.com](https://render.com/)** with your **GitHub** account.
2. Click **New +** → **Web Service**.
3. Select your repo: **`Harshit-92/Student-Expense-Tracker`**.
4. Configure these exact settings:
   - **Name:** `student-expense-manager` (or any name you like)
   - **Region:** Closest to your TiDB cluster (e.g. **Singapore**)
   - **Branch:** `main`
   - **Runtime:** `Python 3`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app --workers 2 --threads 4 --timeout 60`
   - **Instance Type:** **Free**
5. Scroll to **Environment Variables** and add these keys one by one:

| Key | Value |
| --- | --- |
| `SECRET_KEY` | Generate with `python -c "import secrets; print(secrets.token_hex(32))"` |
| `DB_HOST` | Your TiDB **Host** |
| `DB_PORT` | `4000` |
| `DB_USER` | Your TiDB **User** |
| `DB_PASSWORD` | Your TiDB **Password** |
| `DB_NAME` | `student_expense_manager` |
| `DB_SSL` | `true` |
| `GOOGLE_CLIENT_ID` | Your Google OAuth Client ID |
| `GOOGLE_CLIENT_SECRET` | Your Google OAuth Client Secret |

6. Click **Create Web Service** and wait ~2 minutes for the build to go **Live**!
7. Copy your live URL: `https://<your-service-name>.onrender.com`

---

## Step 4: Update Google Cloud Console Redirect URI

1. Open [Google Cloud Console](https://console.cloud.google.com/) → **APIs & Services** → **Credentials** → click your **OAuth 2.0 Client ID**.
2. Under **Authorized redirect URIs**, add:
   ```text
   https://<your-service-name>.onrender.com/auth/google/callback
   ```
3. Click **Save** (wait ~1 minute to propagate).

---

## Step 5: Test Your Live App

1. Visit `https://<your-service-name>.onrender.com`.
2. Register an account or click **Sign in with Google**.
3. Add a transaction, refresh the page, and confirm it persists in TiDB Cloud!

> **Note:** Render free services spin down after 15 minutes of inactivity, so the very first load after idle time can take ~30–50 seconds to wake up.
