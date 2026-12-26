# TetraTrace endpoint catalog API — b1tw1z:3
"""GET /api/v1/endpoints: every endpoint grouped by category (public, like openapi.json)."""

from fastapi import APIRouter, Request

from lib import endpoint_catalog, platform_roles

router = APIRouter()
_cache = {}


def _root_schema():
    try:
        import main  # the outer app with the sign-in routes; loaded by uvicorn
        return main.app.openapi()
    except Exception:  # pylint: disable=broad-except  # tests or a different entry point
        return {}


@router.get("")
@router.get("/", include_in_schema=False)
def list_endpoints(request: Request) -> list[dict]:
    """Every API endpoint grouped by category, with the access each one needs."""
    if "catalog" not in _cache:
        _cache["catalog"] = endpoint_catalog.build_catalog(
            _root_schema(), request.app.openapi(), platform_roles.READ_ONLY_POST_SUFFIXES)
    return _cache["catalog"]
