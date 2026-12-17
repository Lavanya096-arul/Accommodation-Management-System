from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.routers import (
    ai,
    allocations,
    auth,
    billing,
    dashboard,
    maintenance,
    properties,
    residents,
)
from app.seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed_database(db)
    yield


settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    redoc_url=None,
    description="Company Staff Accommodation Management System API",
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
async def http_exception_handler(_request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.status_code,
                "message": exc.detail if isinstance(exc.detail, str) else "Request failed",
                "details": exc.detail if not isinstance(exc.detail, str) else None,
            }
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": {
                "code": 422,
                "message": "Validation failed",
                "details": jsonable_encoder(exc.errors()),
            }
        },
    )


@app.get("/", tags=["Health"])
def root_info():
    return {
        "app": settings.app_name,
        "status": "running",
        "docs": "/docs",
        "health": "/api/health",
        "frontend_url": settings.public_app_url,
    }


@app.get("/api/health", tags=["Health"])
def healthcheck():
    return {"status": "ok", "app": settings.app_name}


app.include_router(auth.router)
app.include_router(properties.router)
app.include_router(residents.router)
app.include_router(allocations.router)
app.include_router(maintenance.router)
app.include_router(billing.router)
app.include_router(dashboard.router)
app.include_router(ai.router)
