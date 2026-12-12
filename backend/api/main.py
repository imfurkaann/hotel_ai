"""
FastAPI main application.
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from backend.api.guards import RateLimit
from backend.config import settings, logger
from backend.models import init_db, close_db, redis_client


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown events."""
    # Startup
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    
    try:
        # Initialize database
        await init_db()

        # Load the hotel knowledge before the first guest request.
        from backend.api.routes.chat import chat_service
        await chat_service.warm_up()
        logger.info("Hotel knowledge loaded")
        
        # Connect to Redis (optional - skip if not available)
        try:
            await redis_client.connect()
            logger.info("Redis connected")
        except Exception as e:
            logger.warning(f"Redis not available (cache disabled): {e}")
        
        logger.info("Application startup complete")
        
    except Exception as e:
        logger.error(f"Startup error: {e}")
        raise
    
    yield
    
    # Shutdown
    logger.info("Shutting down application")
    
    try:
        # Close database connections
        await close_db()
        
        # Disconnect Redis (if connected)
        try:
            await redis_client.disconnect()
        except Exception:
            pass
        
        logger.info("Application shutdown complete")
        
    except Exception as e:
        logger.error(f"Shutdown error: {e}")


# Create FastAPI app
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-powered hotel assistant with voice and chat support",
    lifespan=lifespan,
    docs_url=None if settings.ENVIRONMENT == "production" else "/docs",
    redoc_url=None if settings.ENVIRONMENT == "production" else "/redoc",
    openapi_url=None if settings.ENVIRONMENT == "production" else "/openapi.json",
)

app.add_middleware(RateLimit, per_minute=settings.RATE_LIMIT_PER_MINUTE)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
        "docs": "/docs",
    }


# Serve frontend HTML
from fastapi.responses import FileResponse
from pathlib import Path

@app.get("/chat")
async def serve_frontend():
    """Serve frontend chat interface."""
    frontend_path = Path(__file__).parent.parent.parent / "frontend" / "index.html"
    if frontend_path.exists():
        return FileResponse(frontend_path)
    return {"error": "Frontend not found"}


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    from datetime import datetime
    
    # Check database
    db_healthy = True
    try:
        from backend.models.database import engine
        from sqlalchemy import text
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        db_healthy = False
    
    # Check Redis (optional - not critical)
    redis_healthy = False
    try:
        if redis_client.redis:
            await redis_client.redis.ping()
            redis_healthy = True
    except Exception:
        pass  # Redis is optional
    # Only DB is critical, Redis is optional
    status = "healthy" if db_healthy else "unhealthy"
    
    return JSONResponse(
        status_code=200 if status == "healthy" else 503,
        content={
            "status": status,
            "version": settings.APP_VERSION,
            "timestamp": datetime.utcnow().isoformat(),
            "database": db_healthy,
            "redis": redis_healthy,
        }
    )


# Import and include routers
from backend.api.routes import chat, sessions, voice
app.include_router(chat.router, prefix="/api/chat", tags=["chat"])
app.include_router(sessions.router, prefix="/api/sessions", tags=["sessions"])
app.include_router(voice.router, prefix="/api", tags=["voice"])


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.api.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=settings.DEBUG,
    )
