from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select

from .config import get_settings
from .database import Base, SessionLocal, engine
from .models import User
from .routers import admin, auth, projects
from .security import hash_password

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("app")


def _ensure_admin() -> None:
    settings = get_settings()
    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.email == settings.admin_email.lower()))
        if existing:
            if not existing.is_admin:
                existing.is_admin = True
                db.add(existing)
                db.commit()
            return
        admin_user = User(
            email=settings.admin_email.lower(),
            full_name="系统管理员",
            hashed_password=hash_password(settings.admin_password),
            is_admin=True,
            is_active=True,
        )
        db.add(admin_user)
        db.commit()
        logger.info("已创建默认管理员账号: %s", settings.admin_email)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    _ensure_admin()
    yield


settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="顶尖办公空间 AI 设计师：基于原始平面图 + PDF 需求，一键生成高清平面设计方案。",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(admin.router)


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "app": settings.app_name,
        "model_text": settings.gemini_text_model,
        "model_image": settings.gemini_image_model,
        "gemini_configured": bool(settings.gemini_api_key),
    }


@app.exception_handler(Exception)
async def unhandled(_, exc: Exception):  # pragma: no cover
    logger.exception("未处理异常: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "服务器内部错误，请稍后重试"})
