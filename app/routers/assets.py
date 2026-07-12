from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import or_
from pydantic import BaseModel

from app.database import get_db
from app.models import Asset, AssetCategory, Allocation, MaintenanceRequest, User, AssetHistory, AssetAttachment
from app.schemas import AssetCreate, AssetResponse, AssetProfileResponse
from app.auth import get_current_user, RoleGuard
from app.crud import create_asset, log_activity, log_asset_history

router = APIRouter(prefix="/api/assets", tags=["assets"])

@router.get("", response_model=List[AssetResponse])
def list_assets(
    q: Optional[str] = None,
    category_id: Optional[int] = None,
    status: Optional[str] = None,
    is_bookable: Optional[bool] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(Asset)
    
    if q:
        # Search keyword across name, tag, serial, location
        query = query.filter(
            or_(
                Asset.name.ilike(f"%{q}%"),
                Asset.asset_tag.ilike(f"%{q}%"),
                Asset.serial_number.ilike(f"%{q}%"),
                Asset.location.ilike(f"%{q}%")
            )
        )
        
    if category_id is not None:
        query = query.filter(Asset.category_id == category_id)
        
    if status is not None:
        query = query.filter(Asset.status == status)
        
    if is_bookable is not None:
        query = query.filter(Asset.is_bookable == is_bookable)
        
    assets = query.all()
    
    # Map category names for response
    res = []
    for a in assets:
        res.append(AssetResponse(
            id=a.id,
            asset_tag=a.asset_tag,
            name=a.name,
            category_id=a.category_id,
            category_name=a.category.name if a.category else None,
            serial_number=a.serial_number,
            acquisition_date=a.acquisition_date,
            acquisition_cost=a.acquisition_cost,
            condition=a.condition,
            location=a.location,
            status=a.status,
            is_bookable=a.is_bookable,
            photo_url=a.photo_url,
            qr_code=a.qr_code
        ))
    return res

@router.get("/{asset_id}", response_model=AssetResponse)
def get_asset(asset_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    asset = db.query(Asset).filter(Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    return AssetResponse(
        id=asset.id,
        asset_tag=asset.asset_tag,
        name=asset.name,
        category_id=asset.category_id,
        category_name=asset.category.name if asset.category else None,
        serial_number=asset.serial_number,
        acquisition_date=asset.acquisition_date,
        acquisition_cost=asset.acquisition_cost,
        condition=asset.condition,
        location=asset.location,
        status=asset.status,
        is_bookable=asset.is_bookable,
        photo_url=asset.photo_url,
        qr_code=asset.qr_code
    )

@router.post("", response_model=AssetResponse, status_code=201)
def register_new_asset(
    asset_in: AssetCreate,
    manager: User = Depends(RoleGuard(["asset_manager", "admin"])),
    db: Session = Depends(get_db)
):
    # Check duplicate serial
    dup = db.query(Asset).filter(Asset.serial_number == asset_in.serial_number).first()
    if dup:
        raise HTTPException(status_code=400, detail="Asset serial number already registered")
        
    asset = create_asset(
        db,
        creator_id=manager.id,
        name=asset_in.name,
        category_id=asset_in.category_id,
        serial_number=asset_in.serial_number,
        cost=asset_in.acquisition_cost,
        condition=asset_in.condition,
        location=asset_in.location,
        is_bookable=asset_in.is_bookable,
        photo_url=asset_in.photo_url
    )
    
    # Auto QR code generator string (placeholder link)
    asset.qr_code = f"https://assetflow.org/assets/{asset.id}"
    db.commit()
    db.refresh(asset)
    
    return AssetResponse(
        id=asset.id,
        asset_tag=asset.asset_tag,
        name=asset.name,
        category_id=asset.category_id,
        category_name=asset.category.name if asset.category else None,
        serial_number=asset.serial_number,
        acquisition_date=asset.acquisition_date,
        acquisition_cost=asset.acquisition_cost,
        condition=asset.condition,
        location=asset.location,
        status=asset.status,
        is_bookable=asset.is_bookable,
        photo_url=asset.photo_url,
        qr_code=asset.qr_code
    )

@router.get("/{asset_id}/history")
def get_asset_history(asset_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    # 1. Fetch allocations
    allocs = db.query(Allocation).filter(Allocation.asset_id == asset_id).order_by(Allocation.allocated_at.desc()).all()
    # 2. Fetch maintenance tickets
    maintenance = db.query(MaintenanceRequest).filter(MaintenanceRequest.asset_id == asset_id).order_by(MaintenanceRequest.id.desc()).all()
    
    alloc_list = []
    for al in allocs:
        alloc_list.append({
            "id": al.id,
            "allocated_at": al.allocated_at,
            "returned_at": al.returned_at,
            "expected_return_date": al.expected_return_date,
            "status": al.status,
            "employee_name": al.employee.name if al.employee else None,
            "department_name": al.department.name if al.department else None,
            "condition_notes": al.condition_notes
        })
        
    maint_list = []
    for mt in maintenance:
        maint_list.append({
            "id": mt.id,
            "issue": mt.issue,
            "priority": mt.priority,
            "status": mt.status,
            "technician": mt.technician,
            "resolved_at": mt.resolved_at,
            "raised_by_name": mt.raiser.name if mt.raiser else None
        })
        
    return {
        "allocations": alloc_list,
        "maintenance": maint_list
    }

@router.delete("/{asset_id}", status_code=204)
def retire_or_dispose_asset(
    asset_id: int,
    admin: User = Depends(RoleGuard(["admin"])),
    db: Session = Depends(get_db)
):
    asset = db.query(Asset).filter(Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
        
    asset.status = "Retired"
    db.commit()
    log_activity(db, admin.id, f"Retired asset {asset.asset_tag}", "Asset", asset.id)
    return

# Bulk update schema and endpoint
class BulkAssetUpdate(BaseModel):
    asset_ids: List[int]
    status: Optional[str] = None
    location: Optional[str] = None
    condition: Optional[str] = None
    manufacturer: Optional[str] = None
    vendor: Optional[str] = None

@router.post("/bulk")
def bulk_update_assets(
    payload: BulkAssetUpdate,
    db: Session = Depends(get_db),
    manager: User = Depends(RoleGuard(["asset_manager", "admin"]))
):
    assets = db.query(Asset).filter(Asset.id.in_(payload.asset_ids)).all()
    for a in assets:
        if payload.status:
            a.status = payload.status
        if payload.location:
            a.location = payload.location
        if payload.condition:
            a.condition = payload.condition
        if payload.manufacturer:
            a.manufacturer = payload.manufacturer
        if payload.vendor:
            a.vendor = payload.vendor
            
        log_asset_history(
            db, 
            a.id, 
            "Bulk Update", 
            manager.name, 
            a.location, 
            f"Bulk updated: { {k: v for k, v in payload.dict().items() if v is not None and k != 'asset_ids'} }"
        )
        
    db.commit()
    log_activity(db, manager.id, f"Bulk updated {len(assets)} assets", "Asset", None)
    return {"message": f"Successfully updated {len(assets)} assets."}

@router.get("/{asset_id}/profile", response_model=AssetProfileResponse)
def get_asset_profile(
    asset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    asset = db.query(Asset).filter(Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
        
    timeline = db.query(AssetHistory).filter(AssetHistory.asset_id == asset_id).order_by(AssetHistory.timestamp.desc()).all()
    attachments = db.query(AssetAttachment).filter(AssetAttachment.asset_id == asset_id).order_by(AssetAttachment.uploaded_at.desc()).all()
    
    # Calculate health score dynamically
    # Factors: repair frequency, downtime incidents, age (calculated from acquisition_date)
    # Default is 100, drops by 10 for each maintenance resolved, drops by 15 for condition Poor, etc.
    maintenance_tickets = db.query(MaintenanceRequest).filter(MaintenanceRequest.asset_id == asset_id).all()
    health = 100
    health -= len(maintenance_tickets) * 10
    if asset.condition == "Poor":
        health -= 25
    elif asset.condition == "Fair":
        health -= 10
    
    # Floor to 15 minimum health score
    health = max(15, health)
    asset.health_score = health
    db.commit()

    asset_res = AssetResponse(
        id=asset.id,
        asset_tag=asset.asset_tag,
        name=asset.name,
        category_id=asset.category_id,
        category_name=asset.category.name if asset.category else None,
        serial_number=asset.serial_number,
        acquisition_date=asset.acquisition_date,
        acquisition_cost=asset.acquisition_cost,
        condition=asset.condition,
        location=asset.location,
        status=asset.status,
        is_bookable=asset.is_bookable,
        photo_url=asset.photo_url,
        qr_code=asset.qr_code,
        manufacturer=asset.manufacturer,
        vendor=asset.vendor,
        warranty_start=asset.warranty_start,
        warranty_end=asset.warranty_end,
        service_provider=asset.service_provider,
        amc_details=asset.amc_details,
        health_score=asset.health_score
    )
    
    return {
        "asset": asset_res,
        "timeline": timeline,
        "attachments": attachments
    }

class AttachmentCreatePayload(BaseModel):
    file_name: str
    file_url: str
    file_type: str  # Invoice, Warranty, Manual, Image, Certificate

@router.post("/{asset_id}/attachments")
def add_asset_attachment(
    asset_id: int,
    payload: AttachmentCreatePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    asset = db.query(Asset).filter(Asset.id == asset_id).first()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
        
    attachment = AssetAttachment(
        asset_id=asset_id,
        file_name=payload.file_name,
        file_url=payload.file_url,
        file_type=payload.file_type
    )
    db.add(attachment)
    db.commit()
    db.refresh(attachment)
    
    log_asset_history(
        db, 
        asset_id, 
        "Attachment Uploaded", 
        current_user.name, 
        asset.location, 
        f"Uploaded {payload.file_type}: {payload.file_name}"
    )
    
    return attachment

