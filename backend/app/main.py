from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.api.auth_routes import router as auth_router
from app.services.ml_scorer import load_model
from app.utils.logger import setup_logging, logger
from app.config import get_settings
from app.utils.http import async_client

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    loaded = load_model()
    logger.info("startup", model_loaded=loaded, debug=settings.DEBUG)
    yield
    logger.info("shutdown: closing HTTP connections")
    await async_client.aclose()
    logger.info("shutdown complete")


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins or ["http://localhost:8080"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/auth")
app.include_router(router)