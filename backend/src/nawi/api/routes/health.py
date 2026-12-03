from fastapi import APIRouter

from nawi import __version__, db
from nawi.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> HealthResponse:
    return HealthResponse(version=__version__, database=db.is_available())
