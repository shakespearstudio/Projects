from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """应用全局配置，全部来自环境变量，便于 1Panel 配置面板填写。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Office Design Studio"
    app_env: str = "production"
    debug: bool = False

    # 数据库：优先使用 DATABASE_URL（PostgreSQL），否则回落到 SQLite。
    database_url: str = Field(
        default="sqlite:///./storage/app.db",
        description="SQLAlchemy 连接字符串，例如 postgresql+psycopg2://user:pass@host:5432/db",
    )

    # JWT / 安全
    secret_key: str = Field(default="change-me-please-use-a-long-random-string")
    access_token_expires_minutes: int = 60 * 24 * 7  # 7 天

    # 管理员初始账号（首次启动自动创建）
    admin_email: str = "admin@example.com"
    admin_password: str = "admin123456"

    # 存储目录（容器内）
    storage_dir: Path = Path("storage")
    upload_dir: Path = Path("storage/uploads")
    output_dir: Path = Path("storage/outputs")

    # 上传限制
    max_floorplan_mb: int = 20
    max_brief_mb: int = 20

    # AI 配置
    gemini_api_key: str = Field(default="", description="Google AI Studio / Gemini API Key")
    gemini_text_model: str = Field(default="gemini-2.5-pro")
    gemini_image_model: str = Field(
        default="gemini-3-pro-image-preview",
        description="Nano Banana 2 图像生成模型",
    )

    # CORS
    cors_origins: str = "*"

    @property
    def cors_origin_list(self) -> List[str]:
        raw = (self.cors_origins or "").strip()
        if not raw or raw == "*":
            return ["*"]
        return [o.strip() for o in raw.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    return settings
