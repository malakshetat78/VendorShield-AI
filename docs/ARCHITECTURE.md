# Architecture

```mermaid
flowchart LR
  B[Browser<br>React] -->|same origin, /api| P[Vite proxy locally<br>nginx on EC2]
  P --> A[FastAPI routes]
  A --> D[deps.py<br>session, CSRF, role, vendor isolation]
  D --> S[Services<br>assessments, scoring, reports]
  S --> DB[(SQLite or PostgreSQL)]
  S --> ST{{Storage interface}}
  ST --> L[Local folder]
  ST --> S3[Amazon S3]
  S --> AI{{AI provider interface}}
  AI --> M[Mock]
  AI --> BR[Amazon Bedrock]
```

Business code never imports boto3. `storage/factory.py` and `ai/factory.py` choose an implementation from the settings, and the AWS modules load only when they are selected.

## Life of an assessment

`assigned` → `in_progress` → `submitted` → `under_review` → `completed`

| Step | Who | What happens |
|---|---|---|
| Assign | Admin | One open assessment per vendor. The vendor must be active |
| Answer | Vendor | Changes save by themselves. Required questions must be answered before submitting |
| Analyse | Analyst | The provider suggests statuses. Guardrails check them. A provisional score appears |
| Review | Analyst | Confirms or changes every control, and approves or rejects every finding |
| Complete | Analyst | The score is locked and report version 1 is created |
| Share | Analyst or admin | The vendor can see the results and the report |

An analyst can also return a submitted questionnaire to the vendor with a note.

## How a control gets its status

1. **The provider suggests.** It receives the answers and the extracted text of the vendor's PDFs.
2. **Guardrails check** (`ai/guardrails.py`). They are plain code and apply to every provider:
   - Quotes that are not in the document are removed.
   - "Implemented" needs a supporting passage that was found in a document, and answers that do not contradict it.
   - "Not implemented" or "confirmed gap" needs a source that says so. Silence in a document becomes "insufficient evidence".
   - A control the provider skipped becomes "insufficient evidence".
3. **An analyst decides.** Changing a suggestion needs a written reason.

| Finding type | Meaning |
|---|---|
| Confirmed security gap | The vendor or a document says the control is missing or partial |
| Missing evidence | The control is claimed, but no document supports it |
| Insufficient documentation | The right kind of document was uploaded, but it does not cover the control |
| Inconsistency | The questionnaire and a document disagree |

## Risk score

`services/scoring.py` holds pure functions. The AI has no part in the number.

```
compliance = Σ(weight × credit) ÷ Σ(weights of applicable controls) × 100
risk       = 100 − compliance, rounded to a whole number
```

| Status | Credit (default) |
|---|---|
| Implemented | 100% |
| Partially implemented | 50% |
| Not implemented | 0% |
| Insufficient evidence | 0%, but counted separately as *unverified* risk |
| Not applicable | Left out. The other weights are scaled up to 100% |

The score is always shown in two parts: risk that is confirmed, and risk that could not be verified. A vendor with 50 points of unverified risk needs paperwork, while one with 50 confirmed points needs fixes.

Default weights: Multi-Factor Authentication 25, Data Encryption 25, Backup and Recovery 20, Incident Response 15, Access Review 15. Six more controls cover the remaining questionnaire areas. They are assessed and reported with weight 0 until an admin gives them one in **Settings, Risk scoring**. Thresholds and credits are changed there too.

**Evidence confidence** is the weighted average of how well each control is supported: answer and document agree 100%, document only 70%, questionnaire only 40%, sources conflict 20%, nothing 0%. **Questions answered** is the share of questions with an answer.

## Database

```mermaid
erDiagram
  VENDORS ||--o{ USERS : "has accounts"
  VENDORS ||--o{ ASSESSMENTS : "is assessed in"
  VENDORS ||--o{ DOCUMENTS : owns
  VENDORS ||--o{ ASSESSMENT_REPORTS : "is described in"
  QUESTIONNAIRES ||--o{ QUESTIONS : contains
  QUESTIONNAIRES ||--o{ ASSESSMENTS : "is used by"
  SECURITY_CONTROLS ||--o{ QUESTIONS : "is covered by"
  SECURITY_CONTROLS ||--o{ CONTROL_RESULTS : "is judged in"
  ASSESSMENTS ||--o{ QUESTIONNAIRE_ANSWERS : has
  QUESTIONS ||--o{ QUESTIONNAIRE_ANSWERS : "is answered by"
  ASSESSMENTS ||--o{ AI_ANALYSIS_RESULTS : "is analysed in"
  AI_ANALYSIS_RESULTS ||--o{ CONTROL_RESULTS : suggests
  ASSESSMENTS ||--o{ CONTROL_RESULTS : has
  ASSESSMENTS ||--o{ RISK_FINDINGS : has
  RISK_FINDINGS ||--o{ RISK_RECOMMENDATIONS : has
  ASSESSMENTS ||--o{ ASSESSMENT_REPORTS : produces
```

Also: `scoring_settings` (one row), `revoked_tokens` (signed-out sessions) and `audit_logs`. The audit log has no foreign keys, so entries outlive the rows they describe.

Choices that matter:

- The database itself enforces that vendor users have a vendor and that staff do not, that scores stay between 0 and 100, that thresholds are in order, and that each question has one answer per assessment.
- Vendors with history cannot be deleted, only deactivated.
- IDs are random UUIDs. This is a convenience, not the access control: every request is checked.
- Enums are text columns with check constraints and times are stored in UTC, so SQLite and PostgreSQL behave the same.
- A report stores a frozen copy of its content, so later changes do not rewrite history.
