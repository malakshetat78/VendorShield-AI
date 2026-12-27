"""Write docs/openapi.json and docs/API.md from the running code:  python -m scripts.export_api_docs"""
from __future__ import annotations

import json

from app.api import deps
from app.core.config import PROJECT_DIR
from app.main import app

INTRO = """# API reference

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
"""


def _roles(route) -> str:
    """Reads the allowed roles from the route's own dependencies, so this column cannot drift from the code."""
    found: list[str] = []

    def walk(dep) -> None:
        for d in dep.dependencies:
            call = d.call
            if getattr(call, "__qualname__", "").startswith("require.<locals>"):
                found.extend(r.value for r in call.__closure__[0].cell_contents)
            elif call is deps.get_session_actor and not found:
                found.append("any signed-in user")
            walk(d)
    walk(route.dependant)
    roles = [r for r in found if r != "any signed-in user"]
    return ", ".join(roles) or (found[0] if found else "public")


def _routes(router):
    for r in router.routes:
        if hasattr(r, "dependant") and hasattr(r, "endpoint"):
            yield r
        elif hasattr(r, "routes"):
            yield from _routes(r)


def main() -> None:
    from app.api.routes import assessments, auth, documents, insights, questionnaires, reports, users, vendors
    roles = {(m, "/api/v1" + r.path): _roles(r) for mod in (assessments, auth, documents, insights, questionnaires, reports, users, vendors)
             for r in _routes(mod.router) for m in r.methods}
    spec = app.openapi()
    docs = PROJECT_DIR / "docs"
    (docs / "openapi.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
    groups: dict[str, list[str]] = {}
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            text = (op.get("description") or op["summary"]).split("\n\n")[0].replace("\n", " ").replace("|", "\\|")
            groups.setdefault(op["tags"][-1], []).append(f"| {method.upper()} | `{path}` | {roles.get((method.upper(), path), 'public')} | {text} |")
    out = INTRO + "".join(f"\n### {tag}\n\n| Method | Path | Who | What it does |\n|---|---|---|---|\n" + "\n".join(rows) + "\n" for tag, rows in groups.items())
    (docs / "API.md").write_text(out, encoding="utf-8")
    print(f"Wrote {sum(map(len, groups.values()))} endpoints to docs/API.md and docs/openapi.json")


if __name__ == "__main__":
    main()
