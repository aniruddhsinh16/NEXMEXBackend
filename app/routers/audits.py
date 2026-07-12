from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditCycle, AuditItem, User
from app.schemas import (
    AuditCycleCreate, AuditCycleResponse, AuditItemUpdate, 
    AuditItemResponse
)
from app.auth import get_current_user, RoleGuard
from app.crud import create_audit_cycle, update_audit_item, close_audit_cycle

router = APIRouter(prefix="/api/audits", tags=["audits"])

@router.get("", response_model=List[AuditCycleResponse])
def get_audit_cycles(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    cycles = db.query(AuditCycle).all()
    # Map users for response
    res = []
    for c in cycles:
        res.append(AuditCycleResponse(
            id=c.id,
            name=c.name,
            scope_dept_or_location=c.scope_dept_or_location,
            start_date=c.start_date,
            end_date=c.end_date,
            status=c.status,
            auditors=c.auditors
        ))
    return res

@router.post("", response_model=AuditCycleResponse, status_code=201)
def add_audit_cycle(
    cycle_in: AuditCycleCreate,
    manager: User = Depends(RoleGuard(["asset_manager", "admin"])),
    db: Session = Depends(get_db)
):
    cycle = create_audit_cycle(
        db, 
        creator_id=manager.id,
        name=cycle_in.name,
        scope=cycle_in.scope_dept_or_location,
        start_date=cycle_in.start_date,
        end_date=cycle_in.end_date,
        auditor_ids=cycle_in.auditor_ids
    )
    return AuditCycleResponse(
        id=cycle.id,
        name=cycle.name,
        scope_dept_or_location=cycle.scope_dept_or_location,
        start_date=cycle.start_date,
        end_date=cycle.end_date,
        status=cycle.status,
        auditors=cycle.auditors
    )

@router.get("/{cycle_id}/items", response_model=List[AuditItemResponse])
def get_audit_items(
    cycle_id: int, 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    items = db.query(AuditItem).filter(AuditItem.cycle_id == cycle_id).all()
    res = []
    for it in items:
        res.append(AuditItemResponse(
            cycle_id=it.cycle_id,
            asset_id=it.asset_id,
            asset_tag=it.asset.asset_tag if it.asset else None,
            asset_name=it.asset.name if it.asset else None,
            expected_location=it.expected_location,
            verification=it.verification,
            notes=it.notes
        ))
    return res

@router.patch("/{cycle_id}/items/{asset_id}", response_model=AuditItemResponse)
def verify_audit_item(
    cycle_id: int,
    asset_id: int,
    item_in: AuditItemUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    # Verify user is assigned as auditor in this cycle, or is manager/admin
    cycle = db.query(AuditCycle).filter(AuditCycle.id == cycle_id).first()
    if not cycle:
        raise HTTPException(status_code=404, detail="Audit cycle not found")
    if cycle.status == "Closed":
        raise HTTPException(status_code=400, detail="Cannot edit items of a closed audit cycle")
        
    is_assigned = any(aud.id == current_user.id for aud in cycle.auditors)
    if not is_assigned and current_user.role not in ["asset_manager", "admin"]:
        raise HTTPException(status_code=403, detail="Not authorized to audit this cycle")

    try:
        item = update_audit_item(db, current_user.id, cycle_id, asset_id, item_in.verification, item_in.notes)
        return AuditItemResponse(
            cycle_id=item.cycle_id,
            asset_id=item.asset_id,
            asset_tag=item.asset.asset_tag if item.asset else None,
            asset_name=item.asset.name if item.asset else None,
            expected_location=item.expected_location,
            verification=item.verification,
            notes=item.notes
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/{cycle_id}/close", response_model=AuditCycleResponse)
def end_audit_cycle(
    cycle_id: int,
    manager: User = Depends(RoleGuard(["asset_manager", "admin"])),
    db: Session = Depends(get_db)
):
    try:
        cycle = close_audit_cycle(db, manager.id, cycle_id)
        return AuditCycleResponse(
            id=cycle.id,
            name=cycle.name,
            scope_dept_or_location=cycle.scope_dept_or_location,
            start_date=cycle.start_date,
            end_date=cycle.end_date,
            status=cycle.status,
            auditors=cycle.auditors
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
