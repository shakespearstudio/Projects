"""后台任务：异步跑 AI 生成，避免阻塞 HTTP。"""

from __future__ import annotations

import logging
import mimetypes
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import session_scope
from ..models import Project, ProjectStatus
from .designer_ai import DesignerAI

logger = logging.getLogger(__name__)


def _mark(db: Session, project: Project, **kwargs) -> None:
    for k, v in kwargs.items():
        setattr(project, k, v)
    db.add(project)
    db.commit()


def run_design_job(project_id: int) -> None:
    settings = get_settings()
    with session_scope() as db:
        project = db.get(Project, project_id)
        if not project:
            logger.warning("项目 %s 不存在，跳过", project_id)
            return
        try:
            _mark(db, project, status=ProjectStatus.ANALYZING.value, error_message="")

            ai = DesignerAI()
            extracted, designer_prompt = ai.build_designer_prompt(
                floorplan_path=Path(project.floorplan_path),
                brief_pdf_path=Path(project.brief_pdf_path),
                title=project.title,
                style_preference=project.style_preference,
                extra_description=project.description,
            )
            _mark(
                db,
                project,
                status=ProjectStatus.GENERATING.value,
                extracted_requirements=extracted,
                designer_prompt=designer_prompt,
            )

            image_bytes, mime = ai.generate_floorplan_image(
                floorplan_path=Path(project.floorplan_path),
                designer_prompt=designer_prompt,
            )

            ext = mimetypes.guess_extension(mime) or ".png"
            out_path = settings.output_dir / f"project_{project.id}_design{ext}"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(image_bytes)

            _mark(
                db,
                project,
                status=ProjectStatus.COMPLETED.value,
                generated_image_path=str(out_path),
                model_used=settings.gemini_image_model,
                error_message="",
            )
            logger.info("项目 %s 设计生成完成 -> %s", project.id, out_path)
        except Exception as exc:
            logger.exception("项目 %s 生成失败", project_id)
            try:
                _mark(
                    db,
                    project,
                    status=ProjectStatus.FAILED.value,
                    error_message=str(exc)[:2000],
                )
            except Exception:
                pass
