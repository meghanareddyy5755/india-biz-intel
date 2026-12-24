from fastapi import APIRouter

from backend.services.nl_filter import (
    NLFilterRequest,
    NLFilterResponse,
    translate_nl_query,
)

router = APIRouter(prefix="/api/v1/search", tags=["AI Search"])


@router.post("/nl-filter", response_model=NLFilterResponse)
def natural_language_to_filter(payload: NLFilterRequest) -> NLFilterResponse:
    """Translate a natural-language query into strict, validated PostgreSQL/SQLite filters.

    Never generates business facts — the client passes the returned JSON filters to
    GET /api/v1/businesses. Falls back deterministically if GEMINI_API_KEY is unset.
    """
    return translate_nl_query(payload.query)
