"""FastAPI Chat Application - Main Entry Point."""

import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from database import Base, engine
from routes import user_router, chat_router, notification_router
from websocket import websocket_router
from scheduler import start_scheduler, shutdown_scheduler
from config.settings import settings
from config.logging_config import setup_logging, get_logger

# Frontend directory path
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "frontend")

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

# CORS middleware for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5500",      # VS Code Live Server
        "http://127.0.0.1:5500",
        "http://localhost:3000",      # React dev server
        "http://localhost:8080",      # Other dev servers
        "http://127.0.0.1:8080",
        "null",                       # For file:// protocol
    ],
    allow_credentials=True,           # Important for cookies
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Access-Token", "X-Refresh-Token"],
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

# ============================================
# FRONTEND STATIC FILES (Same Origin - Cookies Work!)
# ============================================

# Mount static directories for CSS and JS
app.mount("/css", StaticFiles(directory=os.path.join(FRONTEND_DIR, "css")), name="css")
app.mount("/js", StaticFiles(directory=os.path.join(FRONTEND_DIR, "js")), name="js")


# HTML Pages
@app.get("/")
async def serve_index():
    """Serve login page."""
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


@app.get("/index.html")
async def serve_index_html():
    """Serve login page."""
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


@app.get("/chat.html")
async def serve_chat():
    """Serve chat page."""
    return FileResponse(os.path.join(FRONTEND_DIR, "chat.html"))
