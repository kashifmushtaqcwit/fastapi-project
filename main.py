"""FastAPI Chat Application - Main Entry Point."""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request

from database import Base, engine
from routes import user_router, chat_router, notification_router
from websocket import websocket_router
from scheduler import start_scheduler, shutdown_scheduler
from config.settings import settings
from config.logging_config import setup_logging, get_logger

# Initialize logging first
setup_logging(log_level="DEBUG" if settings.DEBUG else "INFO")
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan - startup and shutdown events."""
    # Startup
    logger.info("Application starting up...")
    start_scheduler()
    yield
    # Shutdown
    logger.info("Shutting down application...")
    shutdown_scheduler()
    logger.info("Application shutdown complete")


app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.DEBUG,
    lifespan=lifespan
)


# Simple request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all HTTP requests."""
    response = await call_next(request)

    # Log request (skip docs endpoints)
    path = request.url.path
    if not path.startswith(("/docs", "/redoc", "/openapi")):
        logger.info(f"{request.method} {path} - {response.status_code}")

    return response


# Create all tables in the database
Base.metadata.create_all(bind=engine)

# Include HTTP routers
app.include_router(user_router)
app.include_router(chat_router)
app.include_router(notification_router)

# Include WebSocket router
app.include_router(websocket_router)
