from fastapi import APIRouter, Request

from app.models import AlertResponse
from app.services.device_service import DeviceService

router = APIRouter(tags=["alerts"])


@router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(request: Request) -> list[AlertResponse]:
    service: DeviceService = request.app.state.device_service
    return service.list_alerts()