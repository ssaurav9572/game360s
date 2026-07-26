from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from config import REPORT_REASONS
from utils import (Report, User, Notification, get_db,jdumps, utcnow, log_event)

router = APIRouter(prefix="/moderation")

class ReportIn(BaseModel):
    reported_id: Optional[int] = None
    room_id: Optional[int] = None
    game_id: Optional[int] = None
    reason: str
    description: Optional[str] = Field(default=None, max_length=2000)
    evidence: Optional[list] = None
    severity: str = "low"

class ResolveIn(BaseModel):
    action: str
    note: Optional[str] = None
    ban_reason: Optional[str] = None

@router.post("/report", status_code=201)
def create_report(payload: ReportIn, request: Request, db: Session = Depends(get_db)):
    user = request.state.user
    if not user:
        raise HTTPException(401, "Authentication required")
    if payload.reason not in REPORT_REASONS:
        raise HTTPException(400, f"Invalid reason. Use: {REPORT_REASONS}")
    report = Report(reporter_id=user.id,reported_id=payload.reported_id,room_id=payload.room_id, game_id=payload.game_id,
        reason=payload.reason, description=payload.description,evidence_json=jdumps(payload.evidence or []),
        status="open", severity=payload.severity)
    db.add(report); db.commit(); db.refresh(report)
    log_event("report_filed", report_id=report.id, by=user.id,
              target=payload.reported_id, reason=payload.reason)
    return {"ok": True, "report_id": report.id}

@router.get("/reports")
def list_reports(status_filter: str = "open", limit: int = 50,request: Request = None, db: Session = Depends(get_db)):
    user = request.state.user if request else None
    if not user or not user.is_admin:
        raise HTTPException(403, "Not authorized")
    q = db.query(Report)
    if status_filter != "all":
        q = q.filter(Report.status == status_filter)
    items = q.order_by(Report.created_at.desc()).limit(limit).all()
    return [{
        "id": r.id, "reporter_id": r.reporter_id, "reported_id": r.reported_id,
        "room_id": r.room_id, "reason": r.reason, "description": r.description,
        "status": r.status, "severity": r.severity, "action_taken": r.action_taken,
        "created_at": r.created_at, "resolved_at": r.resolved_at,
    } for r in items]

@router.post("/report/{report_id}/resolve")
def resolve_report(report_id: int, payload: ResolveIn, request: Request,db: Session = Depends(get_db)):
    user = request.state.user
    if not user or not user.is_admin:
        raise HTTPException(403, "Not authorized")
    report = db.query(Report).filter_by(id=report_id).first()
    if not report:
        raise HTTPException(404, "Report not found")
    report.status = "resolved"
    report.resolved_by = user.id
    report.resolution_note = payload.note
    report.action_taken = payload.action
    report.resolved_at = utcnow()
    if payload.action == "ban" and report.reported_id:
        target = db.query(User).filter_by(id=report.reported_id).first()
        if target:
            target.is_banned = True
            target.ban_reason = payload.ban_reason or "Banned by moderation"
            notif = Notification(user_id=target.id, type="ban",title="Account Banned",body=target.ban_reason)
            db.add(notif)
    elif payload.action == "warn" and report.reported_id:
        notif = Notification(user_id=report.reported_id, type="warning",title="Warning Issued",
            body=payload.note or "You have received a warning.")
        db.add(notif)
    db.commit()
    log_event("report_resolved", report_id=report_id, by=user.id, action=payload.action)
    return {"ok": True}

@router.get("/audit/{user_id}")
def user_audit(user_id: int, request: Request, db: Session = Depends(get_db)):
    user = request.state.user
    if not user or not user.is_admin:
        raise HTTPException(403, "Not authorized")
    reports = db.query(Report).filter(
        (Report.reporter_id == user_id) | (Report.reported_id == user_id)
    ).order_by(Report.created_at.desc()).limit(100).all()
    return [{
        "id": r.id, "reason": r.reason, "status": r.status,
        "action_taken": r.action_taken, "created_at": r.created_at,
        "role": "reporter" if r.reporter_id == user_id else "reported",
    } for r in reports]