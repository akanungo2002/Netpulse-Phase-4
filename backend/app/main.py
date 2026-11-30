from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import REPOSITORY_BACKEND
from app.repositories.device_repository import InMemoryDeviceRepository
from app.routes.alerts import router as alerts_router
from app.routes.devices import router as devices_router
from app.routes.health import router as health_router
from app.services.device_service import DeviceService


def create_app() -> FastAPI:
    repository_backend = REPOSITORY_BACKEND

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if repository_backend == "mongo":
            from app.db.collections import ensure_indexes
            from app.db.mongo import close_mongo_client, get_db

            ensure_indexes(get_db())
        try:
            yield
        finally:
            if repository_backend == "mongo":
                close_mongo_client()

    app = FastAPI(title="Device API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    if repository_backend == "mongo":
        from app.db.mongo import get_db
        from app.repositories.mongo_device_repository import MongoDeviceRepository

        repository = MongoDeviceRepository(get_db())
    elif repository_backend == "mysql":
        from app.repositories.mysql_device_repository import MySqlDeviceRepository

        repository = MySqlDeviceRepository()
    else:
        repository = InMemoryDeviceRepository()

    app.state.device_service = DeviceService(repository)
    app.include_router(devices_router)
    app.include_router(alerts_router)
    app.include_router(health_router)
    return app


app = create_app()
