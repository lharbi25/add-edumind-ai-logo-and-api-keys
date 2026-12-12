"""EduMind AI FastAPI backend."""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.config import settings, validate_secret_key
from backend.routers import (
    agents,
    allocation,
    analytics,
    audit,
    auth,
    bookings,
    exams,
    knowledge,
    learning,
    proctoring,
    questions,
    rooms,
    tutor,
    users,
    video,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_secret_key()
    yield


app = FastAPI(
    title="EduMind AI API",
    description="API REST pour le prototype agentique de gestion des examens et d'aide à l'apprentissage.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Return HTTPException detail in the project error schema."""
    detail = exc.detail
    if isinstance(detail, dict):
        body = detail
    else:
        body = {"code": "INTERNAL_ERROR", "message": str(detail), "details": None}
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": body},
        headers=exc.headers,
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Catch-all exception handler returning the project error schema."""
    if isinstance(exc, ValueError):
        return JSONResponse(
            status_code=400,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": str(exc),
                    "details": None,
                }
            },
        )
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "Unexpected server error",
                "details": None,
            }
        },
    )


@app.get("/api/v1/health", tags=["Health"])
async def health() -> dict:
    return {"status": "ok", "service": "edumind-api"}


@app.get("/api/v1/info", tags=["Meta"])
async def info() -> dict:
    return {
        "project": "EduMind AI",
        "stack": "Python 3.11 + FastAPI + PostgreSQL 15",
        "providers": ["ollama-local", "z.ai", "ollama-cloud"],
        "llm_mode": settings.llm_mode,
        "offline_fallback": True,
    }


# Register routers
app.include_router(auth.router, prefix="/api/v1")
app.include_router(users.router, prefix="/api/v1")
app.include_router(rooms.router, prefix="/api/v1")
app.include_router(bookings.router, prefix="/api/v1")
app.include_router(exams.router, prefix="/api/v1")
app.include_router(questions.router, prefix="/api/v1")
app.include_router(allocation.router, prefix="/api/v1")
app.include_router(agents.router, prefix="/api/v1")
app.include_router(learning.router, prefix="/api/v1")
app.include_router(knowledge.router, prefix="/api/v1")
app.include_router(proctoring.router, prefix="/api/v1")
app.include_router(audit.router, prefix="/api/v1")
app.include_router(tutor.router, prefix="/api/v1")
app.include_router(analytics.router, prefix="/api/v1")
app.include_router(video.router, prefix="/api/v1")
app.add_api_websocket_route(
    "/api/v1/proctoring/video/ws/alerts", video.alerts_websocket
)
