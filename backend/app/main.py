from __future__ import annotations

import logging

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.deps import DB
from app.api.routes import assessments, auth, documents, insights, questionnaires, reports, users, vendors
from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.middleware import security_middleware
from app.schemas import ErrorResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def create_app() -> FastAPI:
    s = get_settings()
    docs = s.enable_api_docs and not s.is_production
    app = FastAPI(
        title=f"{s.app_name} API", version="1.0.0",
        description="Third-party cybersecurity risk assessment. Use **Authorize** with a demo account to try requests here.",
        docs_url="/docs" if docs else None, redoc_url=None, openapi_url="/openapi.json" if docs else None,
        responses={c: {"model": ErrorResponse, "description": d} for c, d in
                   ((401, "Not signed in"), (403, "Not allowed"), (422, "Invalid input"))})
    install_error_handlers(app)
    app.middleware("http")(security_middleware)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origin_list, allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"],
                       expose_headers=["Content-Disposition"])
    api = APIRouter(prefix="/api/v1")

    @api.get("/health", tags=["Health"], responses={})
    def health(db: DB) -> dict:
        db.execute(text("SELECT 1"))
        return {"status": "ok"}

    for r in (auth, users, vendors, questionnaires, assessments, documents, reports, insights):
        api.include_router(r.router)
    app.include_router(api)
    return app


app = create_app()
