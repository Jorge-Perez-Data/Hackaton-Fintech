from fastapi import APIRouter

from app.api.v1 import auth, bi, boletas, cobros, publico, webhooks


api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(cobros.router)
api_router.include_router(publico.router)
api_router.include_router(webhooks.router)
api_router.include_router(boletas.router)
api_router.include_router(bi.router)
