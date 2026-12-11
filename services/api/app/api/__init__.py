"""路由层。"""

from fastapi import APIRouter

from app.api.routes import auth, capabilities, health

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(capabilities.router)
api_router.include_router(auth.router)
