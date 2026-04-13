from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.routes import router
from app.services.ml_scorer import load_model
from app.utils.logger import setup_logging, logger
from app.config import get_settings
# Import your new global client
from app.utils.http import async_client 

settings = get_settings()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. SETUP: runs on startup
    setup_logging()
    loaded = load_model()
    
    logger.info("startup", model_loaded=loaded, debug=settings.DEBUG)
    
    yield
    
    # 2. TEARDOWN: runs on shutdown
    logger.info("shutdown: closing HTTP connections")
    # This ensures all SSL/WSS connections are cleaned up properly
    await async_client.aclose() 
    logger.info("shutdown complete")


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)