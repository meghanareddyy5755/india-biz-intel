from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.businesses import router as businesses_router
from backend.api.compliance import router as compliance_router
from backend.api.exports import router as exports_router
from backend.api.ingest import router as ingest_router
from backend.api.search import router as search_router
from backend.api.workspaces import router as workspaces_router
from backend.config import get_settings
from backend.db.session import get_engine, init_db, is_postgres


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="India Business Directory, Enrichment & Export Platform",
        description=(
            "Compliant, ₹0-first open-data business directory (Overture Maps + OSM ODbL separated). "
            "Zero Google Maps scraping."
        ),
        version="0.4.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "Content-Disposition",
            "X-Export-Log-Id",
            "X-Export-Row-Count",
            "X-Export-SHA256",
            "X-Credits-Deducted",
            "X-Credits-Remaining",
        ],
    )

    app.include_router(businesses_router)
    app.include_router(search_router)
    app.include_router(ingest_router)
    app.include_router(exports_router)
    app.include_router(workspaces_router)
    app.include_router(compliance_router)

    @app.get("/health", tags=["Health"])
    def health_check() -> dict[str, str]:
        engine = get_engine()
        return {
            "status": "ok",
            "db_dialect": "postgresql" if is_postgres(engine) else "sqlite",
            "auth_mode": settings.auth_mode,
            "phase": "5",
        }

    return app


app = create_app()
