# Testing

## Backend: unit and integration tests

```bash
backend/.venv/bin/python -m pytest            # Windows: backend\.venv\Scripts\python -m pytest
```

Each test starts with an empty database in a temporary folder. No network or AWS access is used.

| Your requirement | File |
|---|---|
| Authentication and authorization | `test_auth.py`, `test_authorization.py` |
| Vendor-to-vendor isolation | `test_authorization.py` |
| Unauthorized admin access | `test_authorization.py`, every route against every role |
| Unauthorized document retrieval | `test_authorization.py` |
| Invalid file uploads | `test_documents.py` |
| Questionnaire submission | `test_workflow.py` |
| Risk score calculations | `test_scoring.py` |
| AI provider error handling | `test_ai.py` |
| Report generation | `test_workflow.py`, checks the text inside the PDF |
| API validation | `test_workflow.py`, `test_auth.py` |

The Bedrock and S3 adapters are tested with botocore's Stubber. It checks each request against the real AWS service definition, but it does not contact AWS. **Neither adapter has been run against a live AWS account.**

## The same tests on PostgreSQL

Use an empty database: **all of its tables are dropped.**

```bash
TEST_DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/vendorshield_test backend/.venv/bin/python -m pytest
```

## Browser test

It covers the whole workflow with all three roles in Chrome. Start both servers with demo data, then:

```bash
backend/.venv/bin/python -m pip install playwright
backend/.venv/bin/python -m playwright install chromium
E2E_URL=http://localhost:5173 backend/.venv/bin/python -m pytest tests/e2e
```

In PowerShell, set the variable first: `$env:E2E_URL="http://localhost:5173"`. Each run adds one vendor to your local data.

## Frontend

```bash
cd frontend
npm run typecheck
npm run build
npm run preview     # the production build, with the production content security policy
```
