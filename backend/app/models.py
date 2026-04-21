from datetime import datetime
from enum import Enum

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class ProjectStatus(str, Enum):
    PENDING = "pending"        # 刚创建，等待解析
    ANALYZING = "analyzing"    # 正在解析 PDF 设计需求
    GENERATING = "generating"  # 正在调用 Nano Banana 2 生成平面设计图
    COMPLETED = "completed"    # 成功
    FAILED = "failed"          # 失败


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(128), default="")
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    projects: Mapped[list["Project"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)

    title: Mapped[str] = mapped_column(String(200), default="未命名办公空间项目")
    description: Mapped[str] = mapped_column(Text, default="")
    style_preference: Mapped[str] = mapped_column(String(200), default="")

    # 上传文件
    floorplan_path: Mapped[str] = mapped_column(String(500), nullable=False)
    floorplan_original_name: Mapped[str] = mapped_column(String(300), default="")
    brief_pdf_path: Mapped[str] = mapped_column(String(500), nullable=False)
    brief_pdf_original_name: Mapped[str] = mapped_column(String(300), default="")

    # AI 结果
    extracted_requirements: Mapped[str] = mapped_column(Text, default="")
    designer_prompt: Mapped[str] = mapped_column(Text, default="")
    generated_image_path: Mapped[str] = mapped_column(String(500), default="")
    model_used: Mapped[str] = mapped_column(String(100), default="")

    status: Mapped[str] = mapped_column(String(32), default=ProjectStatus.PENDING.value, index=True)
    error_message: Mapped[str] = mapped_column(Text, default="")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    owner: Mapped["User"] = relationship(back_populates="projects")
