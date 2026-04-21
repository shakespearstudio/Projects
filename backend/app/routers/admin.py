from __future__ import annotations

from pathlib import Path
from typing import List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Project, ProjectStatus, User
from ..schemas import (
    AdminStats,
    ProjectListItem,
    ProjectOut,
    UserAdminUpdate,
    UserOut,
)
from ..security import require_admin
from ..services.tasks import run_design_job

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/stats", response_model=AdminStats)
def stats(db: Session = Depends(get_db)) -> AdminStats:
    total_users = db.scalar(select(func.count(User.id))) or 0
    total_projects = db.scalar(select(func.count(Project.id))) or 0
    completed = db.scalar(
        select(func.count(Project.id)).where(Project.status == ProjectStatus.COMPLETED.value)
    ) or 0
    failed = db.scalar(
        select(func.count(Project.id)).where(Project.status == ProjectStatus.FAILED.value)
    ) or 0
    in_progress = db.scalar(
        select(func.count(Project.id)).where(
            Project.status.in_(
                [
                    ProjectStatus.PENDING.value,
                    ProjectStatus.ANALYZING.value,
                    ProjectStatus.GENERATING.value,
                ]
            )
        )
    ) or 0
    return AdminStats(
        total_users=int(total_users),
        total_projects=int(total_projects),
        completed_projects=int(completed),
        failed_projects=int(failed),
        in_progress_projects=int(in_progress),
    )


@router.get("/users", response_model=List[UserOut])
def list_users(db: Session = Depends(get_db)) -> List[UserOut]:
    rows = db.scalars(select(User).order_by(User.created_at.desc())).all()
    return [UserOut.model_validate(u) for u in rows]


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int, payload: UserAdminUpdate, db: Session = Depends(get_db)
) -> UserOut:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.is_admin is not None:
        user.is_admin = payload.is_admin
    db.add(user)
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.delete("/users/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_db)) -> dict:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    db.delete(user)
    db.commit()
    return {"ok": True}


@router.get("/projects", response_model=List[ProjectListItem])
def list_projects(db: Session = Depends(get_db)) -> List[ProjectListItem]:
    rows = db.execute(
        select(Project, User.email).join(User, User.id == Project.owner_id).order_by(
            Project.created_at.desc()
        )
    ).all()
    out: List[ProjectListItem] = []
    for project, email in rows:
        item = ProjectListItem.model_validate(project)
        item.owner_email = email
        out.append(item)
    return out


@router.get("/projects/{project_id}", response_model=ProjectOut)
def admin_get_project(project_id: int, db: Session = Depends(get_db)) -> ProjectOut:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    return ProjectOut.model_validate(project)


@router.post("/projects/{project_id}/retry", response_model=ProjectOut)
def admin_retry(
    project_id: int,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> ProjectOut:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    if project.status in (ProjectStatus.ANALYZING.value, ProjectStatus.GENERATING.value):
        raise HTTPException(status_code=400, detail="任务正在执行")
    project.status = ProjectStatus.PENDING.value
    project.error_message = ""
    db.add(project)
    db.commit()
    db.refresh(project)
    background.add_task(run_design_job, project.id)
    return ProjectOut.model_validate(project)


@router.delete("/projects/{project_id}")
def admin_delete_project(project_id: int, db: Session = Depends(get_db)) -> dict:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    for p in [project.floorplan_path, project.brief_pdf_path, project.generated_image_path]:
        if p:
            try:
                Path(p).unlink(missing_ok=True)
            except Exception:
                pass
    db.delete(project)
    db.commit()
    return {"ok": True}
