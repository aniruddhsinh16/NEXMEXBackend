from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import MaintenanceRequest, User
from app.schemas import MaintenanceCreate, MaintenanceResponse, MaintenanceUpdate
from app.auth import get_current_user, RoleGuard
from app.crud import create_maintenance_request, update_maintenance_status

router = APIRouter(prefix="/api/maintenance", tags=["maintenance"])

@router.get("", response_model=List[MaintenanceResponse])
def get_maintenance_requests(
    status: Optional[str] = None, 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    query = db.query(MaintenanceRequest)
    if status:
        query = query.filter(MaintenanceRequest.status == status)
    requests = query.all()
    
    res = []
    for r in requests:
        res.append(MaintenanceResponse(
            id=r.id,
            asset_id=r.asset_id,
            asset_tag=r.asset.asset_tag if r.asset else None,
            asset_name=r.asset.name if r.asset else None,
            raised_by=r.raised_by,
            raised_by_name=r.raiser.name if r.raiser else None,
            issue=r.issue,
            priority=r.priority,
            photo_url=r.photo_url,
            status=r.status,
            technician=r.technician,
            resolved_at=r.resolved_at
        ))
    return res

@router.post("", response_model=MaintenanceResponse, status_code=201)
def raise_ticket(
    ticket_in: MaintenanceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    ticket = create_maintenance_request(
        db, 
        user_id=current_user.id, 
        asset_id=ticket_in.asset_id, 
        issue=ticket_in.issue, 
        priority=ticket_in.priority, 
        photo_url=ticket_in.photo_url
    )
    return MaintenanceResponse(
        id=ticket.id,
        asset_id=ticket.asset_id,
        asset_tag=ticket.asset.asset_tag if ticket.asset else None,
        asset_name=ticket.asset.name if ticket.asset else None,
        raised_by=ticket.raised_by,
        raised_by_name=ticket.raiser.name if ticket.raiser else None,
        issue=ticket.issue,
        priority=ticket.priority,
        photo_url=ticket.photo_url,
        status=ticket.status
    )

@router.patch("/{request_id}/status", response_model=MaintenanceResponse)
def handle_ticket_status(
    request_id: int,
    update_in: MaintenanceUpdate,
    manager_or_admin: User = Depends(RoleGuard(["asset_manager", "admin"])),
    db: Session = Depends(get_db)
):
    try:
        ticket = update_maintenance_status(
            db, 
            actor_id=manager_or_admin.id, 
            request_id=request_id, 
            status=update_in.status, 
            technician=update_in.technician
        )
        return MaintenanceResponse(
            id=ticket.id,
            asset_id=ticket.asset_id,
            asset_tag=ticket.asset.asset_tag if ticket.asset else None,
            asset_name=ticket.asset.name if ticket.asset else None,
            raised_by=ticket.raised_by,
            raised_by_name=ticket.raiser.name if ticket.raiser else None,
            issue=ticket.issue,
            priority=ticket.priority,
            photo_url=ticket.photo_url,
            status=ticket.status,
            technician=ticket.technician,
            resolved_at=ticket.resolved_at
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
