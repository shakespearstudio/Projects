from __future__ import annotations

import mimetypes
import uuid
from pathlib import Path
from typing import List

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
)
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import Project, ProjectStatus, User
from ..schemas import ProjectOut
from ..security import get_current_user
from ..services.tasks import run_design_job

router = APIRouter(prefix="/api/projects", tags=["projects"])
settings = get_settings()

ALLOWED_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _save_upload(upload: UploadFile, dest_dir: Path, max_mb: int, allowed_ext: set[str] | None = None) -> tuple[Path, str]:
    raw_name = upload.filename or "file"
    suffix = Path(raw_name).suffix.lower()
    if allowed_ext is not None and suffix not in allowed_ext:
        raise HTTPException(status_code=400, detail=f"不支持的文件类型: {suffix}")

    data = upload.file.read()
    if len(data) > max_mb * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"文件超过 {max_mb}MB 限制")
    if len(data) == 0:
        raise HTTPException(status_code=400, detail=f"文件 {raw_name} 为空")

    dest_dir.mkdir(parents=True, exist_ok=True)
    unique = f"{uuid.uuid4().hex}{suffix or ''}"
    dest = dest_dir / unique
    dest.write_bytes(data)
    return dest, raw_name


@router.post("", response_model=ProjectOut)
def create_project(
    background: BackgroundTasks,
    title: str = Form(""),
    description: str = Form(""),
    style_preference: str = Form(""),
    floorplan: UploadFile = File(..., description="原始空白办公空间平面图（PNG/JPG）"),
    brief_pdf: UploadFile = File(..., description="详细的 PDF 格式设计需求"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ProjectOut:
    if (brief_pdf.content_type or "") not in ("application/pdf", "application/x-pdf") and not (
        brief_pdf.filename or ""
    ).lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="设计需求文件必须是 PDF")

    floorplan_path, fp_name = _save_upload(
        floorplan,
        settings.upload_dir / "floorplans",
        max_mb=settings.max_floorplan_mb,
        allowed_ext=ALLOWED_IMAGE_EXT,
    )
    brief_path, brief_name = _save_upload(
        brief_pdf,
        settings.upload_dir / "briefs",
        max_mb=settings.max_brief_mb,
        allowed_ext={".pdf"},
    )

    project = Project(
        owner_id=user.id,
        title=title.strip() or "未命名办公空间项目",
        description=description.strip(),
        style_preference=style_preference.strip(),
        floorplan_path=str(floorplan_path),
        floorplan_original_name=fp_name,
        brief_pdf_path=str(brief_path),
        brief_pdf_original_name=brief_name,
        status=ProjectStatus.PENDING.value,
    )
    db.add(project)
    db.commit()
    db.refresh(project)

    background.add_task(run_design_job, project.id)
    return ProjectOut.model_validate(project)


@router.get("", response_model=List[ProjectOut])
def list_my_projects(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> List[ProjectOut]:
    rows = db.scalars(
        select(Project).where(Project.owner_id == user.id).order_by(Project.created_at.desc())
    ).all()
    return [ProjectOut.model_validate(r) for r in rows]


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ProjectOut:
    project = db.get(Project, project_id)
    if not project or (project.owner_id != user.id and not user.is_admin):
        raise HTTPException(status_code=404, detail="项目不存在")
    return ProjectOut.model_validate(project)


@router.post("/{project_id}/retry", response_model=ProjectOut)
def retry_project(
    project_id: int,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ProjectOut:
    project = db.get(Project, project_id)
    if not project or (project.owner_id != user.id and not user.is_admin):
        raise HTTPException(status_code=404, detail="项目不存在")
    if project.status in (ProjectStatus.ANALYZING.value, ProjectStatus.GENERATING.value):
        raise HTTPException(status_code=400, detail="任务正在执行，请稍候")

    project.status = ProjectStatus.PENDING.value
    project.error_message = ""
    db.add(project)
    db.commit()
    db.refresh(project)
    background.add_task(run_design_job, project.id)
    return ProjectOut.model_validate(project)


def _safe_file_response(path_str: str, filename: str) -> FileResponse:
    path = Path(path_str)
    if not path.exists():
        raise HTTPException(status_code=404, detail="文件不存在")
    mime, _ = mimetypes.guess_type(str(path))
    return FileResponse(path=str(path), media_type=mime or "application/octet-stream", filename=filename)


@router.get("/{project_id}/floorplan")
def download_floorplan(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = db.get(Project, project_id)
    if not project or (project.owner_id != user.id and not user.is_admin):
        raise HTTPException(status_code=404, detail="项目不存在")
    return _safe_file_response(
        project.floorplan_path, project.floorplan_original_name or "floorplan"
    )


@router.get("/{project_id}/brief")
def download_brief(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = db.get(Project, project_id)
    if not project or (project.owner_id != user.id and not user.is_admin):
        raise HTTPException(status_code=404, detail="项目不存在")
    return _safe_file_response(
        project.brief_pdf_path, project.brief_pdf_original_name or "brief.pdf"
    )


@router.get("/{project_id}/result")
def download_result(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = db.get(Project, project_id)
    if not project or (project.owner_id != user.id and not user.is_admin):
        raise HTTPException(status_code=404, detail="项目不存在")
    if not project.generated_image_path:
        raise HTTPException(status_code=404, detail="设计图尚未生成")
    return _safe_file_response(
        project.generated_image_path, f"design_{project.id}.png"
    )
