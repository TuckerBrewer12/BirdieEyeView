from fastapi import APIRouter

from api.schemas import AppVersionResponse
from config import env_str

router = APIRouter()


@router.get("/app-version", response_model=AppVersionResponse)
async def app_version():
    return AppVersionResponse(oldest_supported=env_str("OLDEST_SUPPORTED_APP_VERSION", "0.0.0"))
