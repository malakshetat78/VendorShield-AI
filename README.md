# VendorShield AI

A web application for assessing the cybersecurity risk of third-party vendors before you share data with them or give them access to your systems.

Vendors answer a security questionnaire and upload PDF evidence. The platform compares the two, suggests a status for each security control, and calculates a risk score with a fixed formula. A security analyst validates every result before it counts.

It runs on AWS with EC2, S3, IAM and Amazon Bedrock. You can also run it on your own computer without an AWS account.

![Cloud architecture of VendorShield AI](docs/architecture.png)

## Main features

- **Three roles:** admin, security analyst and vendor. Each one sees only what it needs, and vendors cannot see each other's data.
- **Questionnaire and evidence:** 22 security questions, and PDF uploads that are checked before they are stored.
- **AI analysis:** Amazon Bedrock (Nova 2 Lite) compares the answers with the documents, and quotes its evidence. The app removes quotes that are not in the document.
- **Fixed risk score:** a formula sets the score, not the AI. MFA 25, encryption 25, backup 20, incident response 15, access review 15.
- **PDF reports and audit log.**

## AWS services

| Service | What it does here |
|---|---|
| Amazon EC2 | Runs Nginx, the React frontend, the FastAPI backend and the SQLite database |
| Amazon S3 | Stores vendor PDFs and reports in a private, encrypted bucket |
| AWS IAM | Gives the server a role with only the permissions it needs, and separates admin users from view-only auditors |
| Amazon Bedrock | Analyses questionnaire answers and document text |
| Amazon CloudWatch | Collects the application and web server logs |
| AWS CloudTrail | Records activity in the AWS account |

There are no AWS access keys in this repository or on the server. The server uses temporary credentials from its IAM role.

## Run it on your computer

> **About the AI:** the AWS deployment uses Amazon Bedrock. Local installations use a *mock* provider instead. It is a rule-based keyword matcher, not an AI model, and the interface and reports say so.

### What you need

| Tool | Version | Check with |
|---|---|---|
| Python | 3.10 or later | `python --version` |
| Node.js | 20.19 or later (22.12 or later on the 22 line) | `node --version` |

### 1. Get the code

On GitHub, select **Code**, **Download ZIP**, and extract it. Or use `git clone`. Then open a terminal in the project folder, the one that contains this README.

### 2. Install and start the backend

**Windows (PowerShell)**

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m scripts.init_db --demo
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

**macOS or Linux**

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m scripts.init_db --demo
.venv/bin/python -m uvicorn app.main:app --port 8000
```

`init_db --demo` creates the database and fills it with 13 fictional vendors. Leave this terminal open.

### 3. Install and start the frontend

In a second terminal, from the project folder:

```bash
cd frontend
npm ci
npm run dev
```

Open **http://localhost:5173**.

### 4. Sign in

The password for every demo account is `VendorShield-Demo-2026`.

| Role | Email | Good for seeing |
|---|---|---|
| Admin | `admin@vendorshield.example` | Dashboard, vendors, users, audit logs, scoring settings |
| Security analyst | `analyst@vendorshield.example` | Brightwater Health Records (ready to review) and Larkspur CRM (ready to analyse) |
| Vendor | `vendor@fernhill.example` | A questionnaire that is partly answered |
| Vendor | `vendor@cobaltridge.example` | Shared results, low risk |
| Vendor | `vendor@haldenpay.example` | Shared results, medium risk with a conflict between answer and document |

These accounts are for local demonstration only. The demo seeder refuses to run when `ENVIRONMENT=production`.

#### A five-minute tour

1. Sign in as the **analyst**, open **Assessments**, then **Larkspur CRM**, and select **Run analysis**.
2. Open a control to see the evidence. Confirm its status, or change it with a reason, and watch the score move.
3. Approve or reject each finding, then select **Complete assessment**. The PDF report is created for you.
4. Select **Share with vendor**. Until you do, the vendor cannot see the results.
5. Sign in as the **admin** and open **Audit logs** to see every step.

### 5. Configuration

No configuration is needed for local use. To change a setting, copy `.env.example` to `.env` in the main folder, edit it, and restart the backend.

```bash
cp .env.example .env        # Windows: copy .env.example .env
```

### 6. Database commands

Run these in `backend` (on Windows, use `.venv\Scripts\python`):

| Command | What it does |
|---|---|
| `.venv/bin/python -m scripts.init_db` | Creates or upgrades the tables, and adds the controls and questionnaire. Safe to repeat |
| `.venv/bin/python -m scripts.init_db --demo --reset` | **Deletes local data**, then loads fresh demo data. Stop the backend first |
| `.venv/bin/python -m scripts.create_admin` | Creates the first admin for an installation without demo data |
| `.venv/bin/python -m alembic revision --autogenerate -m "change"` | Creates a migration after you change the models |

SQLite is the default. For PostgreSQL, set `DATABASE_URL` and run `init_db` again. The same migrations are used for both.

### 7. Run the tests

From the project folder:

```bash
backend/.venv/bin/python -m pytest            # Windows: backend\.venv\Scripts\python -m pytest
```

The tests use a temporary database and never touch your data. See [docs/TESTING.md](docs/TESTING.md) for the browser test and for running on PostgreSQL.

## Deploy it on AWS

You need an S3 bucket, and an Ubuntu 24.04 EC2 instance that has an Elastic IP and the IAM role. The policies are in `deploy/aws/iam/`. If your bucket is not named `vendorshield-app`, change the name in them first.

1. Build the server package. In Linux, macOS or Git Bash with `zip` installed, from the project folder:

   ```bash
   (cd frontend && npm ci && npm run build)
   bash deploy/aws/ec2/build-package.sh
   ```
2. Copy it to the server and sign in:

   ```bash
   scp -i YOUR_KEY.pem VendorShield-EC2.zip ubuntu@YOUR_SERVER_IP:~
   ssh -i YOUR_KEY.pem ubuntu@YOUR_SERVER_IP
   ```
3. On the server:

   ```bash
   sudo apt update && sudo apt install -y unzip
   unzip -o VendorShield-EC2.zip
   sudo REGION=us-east-1 MODEL=us.amazon.nova-2-lite-v1:0 bash vendorshield-ec2/setup.sh YOUR_BUCKET_NAME
   ```

The script installs the application, turns on HTTPS, asks for the first admin account, and checks S3, Bedrock and the IAM limits. The certificate is self-signed, so the browser shows a warning. [docs/AWS_DEPLOYMENT.md](docs/AWS_DEPLOYMENT.md) explains each part.

## If something goes wrong

| Problem | Fix |
|---|---|
| "The server cannot be reached" in the browser | The backend is not running. Start it as in step 2 |
| `address already in use` or port 5173 is taken | Close the other program, or the earlier copy of this one |
| "Too many attempts" at sign-in | Wait five minutes, or restart the backend, which clears the counter |
| Signed out after about an hour | Expected. Change `ACCESS_TOKEN_MINUTES` |
| "Requests from this site are not allowed" | You opened the site at another address. Use http://localhost:5173, or add your address to `CORS_ORIGINS` |

## Project layout

```
VendorShield-AI/
├── backend/
│   ├── app/
│   │   ├── api/          Routes, and deps.py: sessions, roles and vendor isolation
│   │   ├── ai/           Provider interface, mock, Bedrock, prompts and guardrails
│   │   ├── storage/      Storage interface, local and S3
│   │   ├── services/     Assessments, scoring, documents, reports, dashboard
│   │   ├── models/       Database models
│   │   ├── schemas/      Request and response models
│   │   └── core/         Settings, database, security, errors
│   ├── alembic/          Migrations
│   └── scripts/          init_db, create_admin, demo data, API docs export
├── frontend/src/         pages, components, lib
├── tests/                backend (unit and integration), e2e (browser)
├── deploy/aws/           IAM policies, server setup script, nginx, systemd, CloudWatch agent
└── docs/                 Architecture, API, security, testing, AWS, build phases
```

## More documentation

- [Architecture and database](docs/ARCHITECTURE.md)
- [API reference](docs/API.md), also live at http://localhost:8000/docs
- [Security design and known limits](docs/SECURITY.md)
- [Testing](docs/TESTING.md)
- [AWS deployment guide](docs/AWS_DEPLOYMENT.md)
- [Build phases](docs/BUILD_PHASES.md)
