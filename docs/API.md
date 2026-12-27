# API reference

Generated from the code by `python -m scripts.export_api_docs`. While the backend runs in development, an interactive
version is at http://localhost:8000/docs. Use **Authorize** there with a demo account.

## Signing in

- **Browser:** `POST /api/v1/auth/login` sets an HttpOnly cookie and returns a `csrf_token`. Send it as `X-CSRF-Token` with
  every POST, PUT, PATCH and DELETE.
- **Scripts:** `POST /api/v1/auth/token` with form fields `username` and `password` returns a bearer token. No CSRF header is needed.

## Errors

Every error has the same shape:

```json
{"error": {"code": "validation_error", "message": "Some fields need attention", "details": [{"field": "email", "message": "..."}]}}
```

| Status | Meaning |
|---|---|
| 400 | The request makes no sense, for example an unreadable PDF |
| 401 | Not signed in, or the session ended |
| 403 | Signed in, but not allowed. Also a failed CSRF check |
| 404 | Does not exist, or belongs to another vendor. The two look the same on purpose |
| 409 | Conflicts with the current state, for example submitting twice |
| 413, 415 | The file is too large, or is not a PDF |
| 422 | Invalid fields, or the step is incomplete |
| 429 | Too many attempts. See the `Retry-After` header |
| 502, 504 | The AI or storage service failed, or timed out |

## Endpoints

"Any signed-in user" still means own records only for vendors. The backend checks the owner on every request.

### Health

| Method | Path | Who | What it does |
|---|---|---|---|
| GET | `/api/v1/health` | public | Health |

### Authentication

| Method | Path | Who | What it does |
|---|---|---|---|
| POST | `/api/v1/auth/login` | public | Browser sign-in. The JWT is placed in an HttpOnly cookie, and never in the response body. |
| POST | `/api/v1/auth/token` | public | For API clients and the Swagger Authorize button. Returns a bearer token. |
| POST | `/api/v1/auth/register` | public | Vendor self-registration. Creates a new company that an admin must approve before it can be assessed. |
| GET | `/api/v1/auth/me` | any signed-in user | Me |
| PATCH | `/api/v1/auth/me` | any signed-in user | Update Me |
| POST | `/api/v1/auth/logout` | any signed-in user | Revokes the token on the server, so a copied token stops working too. |
| POST | `/api/v1/auth/change-password` | any signed-in user | Ends every other session of this user. |

### User management

| Method | Path | Who | What it does |
|---|---|---|---|
| GET | `/api/v1/users` | admin | List Users |
| POST | `/api/v1/users` | admin | The temporary password must be changed at first sign-in. |
| PATCH | `/api/v1/users/{user_id}` | admin | Update User |

### Vendor management

| Method | Path | Who | What it does |
|---|---|---|---|
| GET | `/api/v1/vendors` | admin, analyst | List Vendors |
| POST | `/api/v1/vendors` | admin | Create Vendor |
| GET | `/api/v1/vendors/me` | vendor | My Vendor |
| PATCH | `/api/v1/vendors/me` | vendor | Update My Vendor |
| GET | `/api/v1/vendors/{vendor_id}` | admin, analyst | Get Vendor |
| PATCH | `/api/v1/vendors/{vendor_id}` | admin | Update Vendor |
| DELETE | `/api/v1/vendors/{vendor_id}` | admin | Only for vendors without history. Vendors with assessments, documents or users are deactivated instead. |

### Questionnaire management

| Method | Path | Who | What it does |
|---|---|---|---|
| GET | `/api/v1/questionnaires` | admin, analyst | List Questionnaires |
| GET | `/api/v1/questionnaires/{questionnaire_id}` | admin, analyst | Get Questionnaire |
| POST | `/api/v1/questionnaires/{questionnaire_id}/questions` | admin | Add Question |
| PATCH | `/api/v1/questionnaires/{questionnaire_id}/questions/{question_id}` | admin | Update Question |

### Assessments

| Method | Path | Who | What it does |
|---|---|---|---|
| GET | `/api/v1/assessments` | any signed-in user | Vendors always get only their own assessments, whatever vendor_id they send. |
| POST | `/api/v1/assessments` | admin | Assign Assessment |
| GET | `/api/v1/assessments/{assessment_id}` | any signed-in user | Get Assessment |

### Questionnaire submission

| Method | Path | Who | What it does |
|---|---|---|---|
| PUT | `/api/v1/assessments/{assessment_id}/answers` | vendor | Saves progress. Send only the answers that changed; a null answer clears it. |
| POST | `/api/v1/assessments/{assessment_id}/submit` | vendor | Submit |

### Analyst review

| Method | Path | Who | What it does |
|---|---|---|---|
| POST | `/api/v1/assessments/{assessment_id}/return` | analyst | Reopens the questionnaire for the vendor and clears analysis results. |
| PATCH | `/api/v1/assessments/{assessment_id}/controls/{result_id}` | analyst | Validate Control |
| POST | `/api/v1/assessments/{assessment_id}/controls/confirm-remaining` | analyst | Accepts the suggested status of every control that has no decision yet. |
| PATCH | `/api/v1/assessments/{assessment_id}/findings/{finding_id}` | analyst | Review Finding |
| POST | `/api/v1/assessments/{assessment_id}/complete` | analyst | Locks the score and generates the first report. Every control and finding needs a decision first. |
| POST | `/api/v1/assessments/{assessment_id}/release` | admin, analyst | Controls whether the vendor can see the results and report. |

### AI assessment

| Method | Path | Who | What it does |
|---|---|---|---|
| POST | `/api/v1/assessments/{assessment_id}/analyze` | analyst | Runs the configured provider. Running it again replaces earlier results, including analyst decisions. |
| GET | `/api/v1/assessments/{assessment_id}/results` | any signed-in user | Results |

### Risk scoring

| Method | Path | Who | What it does |
|---|---|---|---|
| GET | `/api/v1/assessments/{assessment_id}/score` | admin, analyst | The full calculation: weights, credits, points per control and a plain explanation. |
| GET | `/api/v1/settings/scoring` | admin, analyst | Get Scoring |
| PUT | `/api/v1/settings/scoring` | admin | Applies to assessments still under review. Completed assessments keep the score they were signed off with. |
| POST | `/api/v1/scoring/preview` | admin, analyst | What-if calculation with the current weights. Nothing is saved. |

### Documents

| Method | Path | Who | What it does |
|---|---|---|---|
| GET | `/api/v1/documents` | any signed-in user | List Documents |
| POST | `/api/v1/documents` | vendor | PDF only. The document is always filed under the signed-in user's own company. |
| GET | `/api/v1/documents/{document_id}` | any signed-in user | Get Document |
| DELETE | `/api/v1/documents/{document_id}` | vendor | Delete Document |
| GET | `/api/v1/documents/{document_id}/content` | any signed-in user | Downloads the file, or previews it with disposition=inline. |

### Reports

| Method | Path | Who | What it does |
|---|---|---|---|
| GET | `/api/v1/reports` | any signed-in user | List Reports |
| POST | `/api/v1/reports/assessments/{assessment_id}` | admin, analyst | Creates a new version. Earlier versions are kept. |
| GET | `/api/v1/reports/{report_id}` | any signed-in user | Get Report |
| GET | `/api/v1/reports/{report_id}/pdf` | any signed-in user | Download Report |

### Dashboard

| Method | Path | Who | What it does |
|---|---|---|---|
| GET | `/api/v1/dashboard` | admin, analyst | Dashboard |
| GET | `/api/v1/dashboard/vendor` | vendor | Vendor Dashboard |

### Vendor comparison

| Method | Path | Who | What it does |
|---|---|---|---|
| GET | `/api/v1/comparison` | admin, analyst | Comparison |

### Audit logs

| Method | Path | Who | What it does |
|---|---|---|---|
| GET | `/api/v1/audit-logs` | admin | There is no endpoint that edits or deletes entries. End an action with a dot to match a group, for example 'auth.'. |
