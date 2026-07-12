from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from typing import List, Dict, Any

from app.database import get_db
from app.auth import RoleGuard
from app.models import Asset, User, Department, MaintenanceRequest, Booking
from app.schemas import AssetResponse, UserResponse

router = APIRouter(prefix="/api/search", tags=["Global Search"])

@router.get("")
def global_search(
    q: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(RoleGuard(allowed_roles=["employee", "department_head", "asset_manager", "admin"]))
) -> Dict[str, List[Any]]:
    query = f"%{q}%"
    
    # 1. Search Assets
    assets = db.query(Asset).filter(
        (Asset.name.ilike(query)) |
        (Asset.asset_tag.ilike(query)) |
        (Asset.location.ilike(query)) |
        (Asset.serial_number.ilike(query)) |
        (Asset.manufacturer.ilike(query)) |
        (Asset.vendor.ilike(query)) |
        (Asset.status.ilike(query))
    ).limit(8).all()
    
    # 2. Search Users (Employees / Auditors)
    users = db.query(User).filter(
        (User.name.ilike(query)) |
        (User.email.ilike(query)) |
        (User.role.ilike(query))
    ).limit(8).all()
    
    # 3. Search Departments
    departments = db.query(Department).filter(
        Department.name.ilike(query)
    ).limit(5).all()

    # 4. Search active Maintenance issues
    maintenance = db.query(MaintenanceRequest).filter(
        (MaintenanceRequest.issue.ilike(query)) |
        (MaintenanceRequest.status.ilike(query)) |
        (MaintenanceRequest.technician.ilike(query))
    ).limit(5).all()

    # Compile result items
    return {
        "assets": [
            {
                "id": a.id,
                "name": a.name,
                "asset_tag": a.asset_tag,
                "location": a.location,
                "status": a.status,
                "category_name": a.category.name if a.category else "General"
            }
            for a in assets
        ],
        "employees": [
            {
                "id": u.id,
                "name": u.name,
                "email": u.email,
                "role": u.role,
                "department_name": u.department.name if u.department else "None"
            }
            for u in users
        ],
        "departments": [
            {
                "id": d.id,
                "name": d.name,
                "code": d.code
            }
            for d in departments
        ],
        "maintenance": [
            {
                "id": m.id,
                "asset_tag": m.asset.asset_tag if m.asset else "Unknown",
                "asset_name": m.asset.name if m.asset else "Unknown",
                "issue": m.issue,
                "status": m.status,
                "priority": m.priority,
                "technician": m.technician
            }
            for m in maintenance
        ]
    }
