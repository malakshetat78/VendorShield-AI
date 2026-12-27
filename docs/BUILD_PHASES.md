# Build phases

What each phase of the brief produced, and how it was checked.

| Phase | Result | Main files | Checked by |
|---|---|---|---|
| 1. Architecture and database | 16 tables with constraints and indexes, one migration | `backend/app/models`, `backend/alembic`, `docs/ARCHITECTURE.md` | `alembic check` on SQLite and PostgreSQL, `test_migration_matches_models` |
| 2. Backend, authentication, APIs | Sessions, roles, isolation, 52 endpoints | `backend/app/core`, `backend/app/api` | `test_auth.py`, `test_authorization.py` |
| 3. Frontend | All 13 required pages, plus registration and an assessment list | `frontend/src/pages`, `frontend/src/components` | Type check, production build, screenshots on desktop and phone sizes |
| 4. Connection | One API client with CSRF, session expiry and error handling | `frontend/src/lib` | Browser test |
| 5. Vendors and questionnaires | Vendor records, 22 questions in 10 areas, autosave, submission rules | `routes/vendors.py`, `services/assessments.py`, `services/reference_data.py` | `test_workflow.py` |
| 6. Documents | PDF validation, private storage, preview and download | `services/documents.py`, `storage/` | `test_documents.py` |
| 7. Mock AI | Rule-based simulator, labelled as simulated everywhere | `ai/mock.py`, `ai/guardrails.py` | `test_ai.py` |
| 8. Bedrock | Converse API with structured output, timeouts, input limits, error mapping | `ai/bedrock.py`, `ai/prompts.py` | `test_ai.py` with a stub. Not run against AWS |
| 9. Scoring and reports | Deterministic score with an explanation, versioned PDF reports | `services/scoring.py`, `services/reports.py` | `test_scoring.py`, `test_workflow.py` |
| 10. Dashboards and comparison | Charts, attention list, side-by-side comparison | `services/portfolio.py`, `pages/Dashboard.tsx`, `pages/Comparison.tsx` | `test_workflow.py`, screenshots |
| 11. Security and tests | Backend suite and one full browser workflow | `tests/` | The suite itself, on SQLite and PostgreSQL |
| 12. AWS and documentation | S3 adapter, deployment files, guides | `storage/s3.py`, `deploy/aws`, `docs/` | Stub tests. The deployment files have not been used on a server |

## Not built

- Editing questions has API endpoints but no page. Use `/docs`, or the questionnaire endpoints in [API.md](API.md).
- Items under *Known limits* in [SECURITY.md](SECURITY.md).
