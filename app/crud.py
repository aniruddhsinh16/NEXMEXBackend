import json
import redis
from datetime import datetime
from typing import List, Optional, Tuple, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, desc

from app.models import (
    User, Department, AssetCategory, Asset, Allocation, 
    TransferRequest, Booking, MaintenanceRequest, AuditCycle, AuditItem, Notification, ActivityLog,
    AssetHistory, AssetAttachment
)
from app.auth import hash_password

# Redis Publisher Client (Synchronous for CRUD commits)
def publish_notification_to_redis(user_id: int, message: str, notif_type: str, notif_id: int):
    try:
        r = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
        payload = {
            "id": notif_id,
            "user_id": user_id,
            "message": message,
            "type": notif_type,
            "created_at": datetime.utcnow().isoformat()
        }
        r.publish("assetflow_notifications", json.dumps(payload))
    except Exception as e:
        print(f"Error publishing to Redis: {e}")

# Logging and notification helpers
def log_activity(db: Session, actor_id: Optional[int], action: str, entity_type: str, entity_id: Optional[int]) -> ActivityLog:
    log = ActivityLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log

def log_asset_history(db: Session, asset_id: int, event_type: str, actor_name: str, location: Optional[str] = None, comments: Optional[str] = None) -> AssetHistory:
    history = AssetHistory(
        asset_id=asset_id,
        event_type=event_type,
        actor_name=actor_name,
        location=location,
        comments=comments
    )
    db.add(history)
    db.commit()
    db.refresh(history)
    return history

def create_notification(db: Session, user_id: int, notif_type: str, message: str) -> Notification:
    notif = Notification(
        user_id=user_id,
        type=notif_type,
        message=message
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)
    publish_notification_to_redis(user_id, message, notif_type, notif.id)
    return notif

# User CRUDs
def get_user_by_email(db: Session, email: str) -> Optional[User]:
    return db.query(User).filter(User.email == email).first()

def create_user(db: Session, name: str, email: str, password_plain: str) -> User:
    user = User(
        name=name,
        email=email,
        password_hash=hash_password(password_plain),
        role="employee",  # Strictly force employee on signup
        status="Active"
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    log_activity(db, user.id, f"Registered new user account: {email}", "User", user.id)
    return user

def promote_user(db: Session, admin_id: int, target_user_id: int, new_role: str) -> User:
    user = db.query(User).filter(User.id == target_user_id).first()
    if not user:
        raise ValueError("User not found")
    old_role = user.role
    user.role = new_role
    db.commit()
    db.refresh(user)
    log_activity(db, admin_id, f"Promoted user {user.email} from {old_role} to {new_role}", "User", user.id)
    create_notification(db, user.id, "success", f"Your system access level has been elevated to: {new_role}")
    return user

# Department CRUDs
def create_department(db: Session, name: str, head_id: Optional[int], parent_id: Optional[int]) -> Department:
    dept = Department(name=name, head_user_id=head_id, parent_department_id=parent_id, status="Active")
    db.add(dept)
    db.commit()
    db.refresh(dept)
    return dept

# Category CRUDs
def create_category(db: Session, name: str, custom_fields: list) -> AssetCategory:
    cat = AssetCategory(name=name, custom_fields=custom_fields)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat

# Asset tag generator
def generate_next_asset_tag(db: Session) -> str:
    last_asset = db.query(Asset).order_by(desc(Asset.id)).first()
    if not last_asset:
        return "AF-0001"
    try:
        # Extract numerical part from AF-xxxx
        last_num = int(last_asset.asset_tag.split("-")[1])
        next_num = last_num + 1
        return f"AF-{next_num:04d}"
    except Exception:
        return f"AF-{last_asset.id + 1:04d}"

# Asset CRUDs
def create_asset(db: Session, creator_id: int, name: str, category_id: int, serial_number: str, cost: float, condition: str, location: str, is_bookable: bool, photo_url: Optional[str] = None) -> Asset:
    tag = generate_next_asset_tag(db)
    asset = Asset(
        asset_tag=tag,
        name=name,
        category_id=category_id,
        serial_number=serial_number,
        acquisition_cost=cost,
        condition=condition,
        location=location,
        status="Available",
        is_bookable=is_bookable,
        photo_url=photo_url
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    
    creator = db.query(User).filter(User.id == creator_id).first()
    creator_name = creator.name if creator else "System"
    log_asset_history(db, asset.id, "Registered", creator_name, location, "Initial asset registration")
    
    log_activity(db, creator_id, f"Registered asset {tag} ({name})", "Asset", asset.id)
    return asset

# Allocation & Conflict Logic
def allocate_asset(db: Session, manager_id: int, asset_id: int, employee_id: Optional[int], department_id: Optional[int], return_date: Optional[datetime], notes: Optional[str]) -> Tuple[bool, str, Optional[str]]:
    # 1. Fetch asset
    asset = db.query(Asset).filter(Asset.id == asset_id).first()
    if not asset:
        return False, "Asset not found", None

    # 2. Check if asset is available
    if asset.status != "Available":
        # Double allocation block - find current active allocation holder
        active_alloc = db.query(Allocation).filter(
            Allocation.asset_id == asset_id,
            Allocation.status == "Active"
        ).first()
        holder_name = "Unknown"
        if active_alloc:
            if active_alloc.employee:
                holder_name = active_alloc.employee.name
            elif active_alloc.department:
                holder_name = f"Department {active_alloc.department.name}"
        return False, f"Asset is currently held by {holder_name}", holder_name

    # 3. Create allocation
    alloc = Allocation(
        asset_id=asset_id,
        employee_id=employee_id,
        department_id=department_id,
        expected_return_date=return_date,
        condition_notes=notes,
        status="Active"
    )
    asset.status = "Allocated"
    db.add(alloc)
    db.commit()
    db.refresh(alloc)
    
    manager = db.query(User).filter(User.id == manager_id).first()
    manager_name = manager.name if manager else "System"
    recipient_name = ""
    if employee_id:
        recipient = db.query(User).filter(User.id == employee_id).first()
        recipient_name = f" to {recipient.name}" if recipient else ""
    elif department_id:
        dept = db.query(Department).filter(Department.id == department_id).first()
        recipient_name = f" to Department {dept.name}" if dept else ""
    log_asset_history(
        db, 
        asset.id, 
        "Allocated", 
        manager_name, 
        asset.location, 
        f"Allocated{recipient_name}. Notes: {notes or ''}"
    )

    log_activity(db, manager_id, f"Allocated asset {asset.asset_tag} to user ID {employee_id} / Dept ID {department_id}", "Allocation", alloc.id)
    
    if employee_id:
        create_notification(db, employee_id, "info", f"Asset {asset.name} ({asset.asset_tag}) has been allocated to you.")
    
    return True, "Allocation successful", None

def create_transfer_request(db: Session, from_user_id: int, asset_id: int, to_user_id: int, reason: str) -> TransferRequest:
    # Verify active allocation exists
    active_alloc = db.query(Allocation).filter(
        Allocation.asset_id == asset_id,
        Allocation.status == "Active"
    ).first()
    if not active_alloc:
        raise ValueError("Asset does not have an active allocation to transfer.")
        
    req = TransferRequest(
        asset_id=asset_id,
        from_user_id=from_user_id,
        to_user_id=to_user_id,
        reason=reason,
        status="Requested"
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    
    log_activity(db, from_user_id, f"Requested custodian transfer for asset ID {asset_id} to user ID {to_user_id}", "TransferRequest", req.id)
    
    # Notify Asset Managers & recipient
    recipient = db.query(User).filter(User.id == to_user_id).first()
    if recipient:
        create_notification(db, recipient.id, "warning", f"Transfer Request raised: User wants to transfer custody of an asset to you.")
        
    return req

def approve_transfer_request(db: Session, manager_id: int, request_id: int, approve: bool) -> TransferRequest:
    req = db.query(TransferRequest).filter(TransferRequest.id == request_id).first()
    if not req:
        raise ValueError("Transfer request not found")
        
    if req.status != "Requested":
        raise ValueError("Transfer request already processed")
        
    if not approve:
        req.status = "Rejected"
        req.approved_by = manager_id
        db.commit()
        db.refresh(req)
        create_notification(db, req.from_user_id, "danger", f"Your transfer request for asset {req.asset.asset_tag} was rejected.")
        return req

    # Handle approval:
    # 1. Close current active allocation
    active_alloc = db.query(Allocation).filter(
        Allocation.asset_id == req.asset_id,
        Allocation.status == "Active"
    ).first()
    if active_alloc:
        active_alloc.status = "Transferred"
        active_alloc.returned_at = datetime.utcnow()

    # 2. Create new allocation
    new_alloc = Allocation(
        asset_id=req.asset_id,
        employee_id=req.to_user_id,
        expected_return_date=active_alloc.expected_return_date if active_alloc else None,
        condition_notes="Transferred custodian approval",
        status="Active"
    )
    db.add(new_alloc)
    
    # 3. Update transfer request status
    req.status = "Approved"
    req.approved_by = manager_id
    
    # 4. Sync asset status
    req.asset.status = "Allocated"
    
    manager = db.query(User).filter(User.id == manager_id).first()
    manager_name = manager.name if manager else "System"
    from_user_name = req.from_user.name if req.from_user else "Unknown"
    to_user_name = req.to_user.name if req.to_user else "Unknown"
    log_asset_history(
        db, 
        req.asset_id, 
        "Transferred", 
        manager_name, 
        req.asset.location, 
        f"Approved transfer from {from_user_name} to {to_user_name}. Reason: {req.reason}"
    )
    
    db.commit()
    db.refresh(req)
    
    log_activity(db, manager_id, f"Approved transfer request {request_id} for asset {req.asset.asset_tag}", "TransferRequest", req.id)
    
    # Notify involved parties
    create_notification(db, req.from_user_id, "success", f"Transfer approved. Custody of {req.asset.name} has been transferred.")
    create_notification(db, req.to_user_id, "success", f"Custody of asset {req.asset.name} ({req.asset.asset_tag}) has been transferred to you.")
    
    return req

def return_asset(db: Session, actor_id: int, allocation_id: int, notes: Optional[str], new_condition: str) -> Allocation:
    alloc = db.query(Allocation).filter(Allocation.id == allocation_id).first()
    if not alloc or alloc.status != "Active":
        raise ValueError("Active allocation not found")
        
    alloc.status = "Returned"
    alloc.returned_at = datetime.utcnow()
    alloc.condition_notes = notes
    
    # Reset asset status
    asset = alloc.asset
    asset.status = "Available"
    asset.condition = new_condition
    
    actor = db.query(User).filter(User.id == actor_id).first()
    actor_name = actor.name if actor else "System"
    log_asset_history(
        db, 
        asset.id, 
        "Returned", 
        actor_name, 
        asset.location, 
        f"Returned asset. Notes: {notes or ''}. Condition updated to: {new_condition}"
    )
    
    db.commit()
    db.refresh(alloc)
    
    log_activity(db, actor_id, f"Returned asset {asset.asset_tag} (Condition: {new_condition})", "Allocation", alloc.id)
    return alloc

# Resource Booking & Overlap Check
def create_booking(db: Session, user_id: int, resource_id: int, start_time: datetime, end_time: datetime) -> Booking:
    # Verify is_bookable asset
    asset = db.query(Asset).filter(Asset.id == resource_id).first()
    if not asset:
        raise ValueError("Resource not found")
    if not asset.is_bookable:
        raise ValueError("This asset is not registered as bookable resource")

    # Booking Overlap Check:
    # Overlap occurs if: new_start < existing_end AND new_end > existing_start
    overlapping = db.query(Booking).filter(
        Booking.resource_id == resource_id,
        Booking.status.in_(["Upcoming", "Ongoing"]),
        Booking.start_time < end_time,
        Booking.end_time > start_time
    ).first()
    
    if overlapping:
        raise ValueError("Time slot unavailable. Overlaps with an existing reservation.")

    booking = Booking(
        resource_id=resource_id,
        booked_by=user_id,
        start_time=start_time,
        end_time=end_time,
        status="Upcoming"
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)
    
    log_activity(db, user_id, f"Booked resource {asset.asset_tag} for {start_time} to {end_time}", "Booking", booking.id)
    return booking

# Maintenance request & state machine
def create_maintenance_request(db: Session, user_id: int, asset_id: int, issue: str, priority: str, photo_url: Optional[str] = None) -> MaintenanceRequest:
    req = MaintenanceRequest(
        asset_id=asset_id,
        raised_by=user_id,
        issue=issue,
        priority=priority,
        photo_url=photo_url,
        status="Pending"
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    
    requester = db.query(User).filter(User.id == user_id).first()
    requester_name = requester.name if requester else "System"
    log_asset_history(
        db, 
        asset_id, 
        "Maintenance Requested", 
        requester_name, 
        req.asset.location, 
        f"Raised repair ticket. Priority: {priority}. Issue: {issue}"
    )
    
    log_activity(db, user_id, f"Raised maintenance request for asset ID {asset_id}", "MaintenanceRequest", req.id)
    return req

def update_maintenance_status(db: Session, actor_id: int, request_id: int, status: str, technician: Optional[str] = None) -> MaintenanceRequest:
    req = db.query(MaintenanceRequest).filter(MaintenanceRequest.id == request_id).first()
    if not req:
        raise ValueError("Maintenance request not found")
        
    old_status = req.status
    req.status = status
    if technician:
        req.technician = technician
        
    # State Machine Transitions & Side Effects:
    # Asset flips to Under Maintenance ONLY on Approved / Technician Assigned / In Progress
    # Asset flips back to Available ONLY on Resolved
    # Asset flips back to Available if ticket is Rejected from Pending
    
    asset = req.asset
    
    if status in ["Approved", "Technician Assigned", "In Progress"]:
        asset.status = "Under Maintenance"
    elif status == "Resolved":
        asset.status = "Available"
        req.resolved_at = datetime.utcnow()
    elif status == "Rejected" and old_status == "Pending":
        asset.status = "Available"
        
    actor = db.query(User).filter(User.id == actor_id).first()
    actor_name = actor.name if actor else "System"
    event_type = f"Maintenance {status}"
    if status == "Approved":
        event_type = "Maintenance Approved"
    elif status == "Technician Assigned":
        event_type = "Technician Assigned"
    elif status == "Resolved":
        event_type = "Maintenance Completed"
    log_asset_history(
        db, 
        asset.id, 
        event_type, 
        actor_name, 
        asset.location, 
        f"Ticket status updated from {old_status} to {status}. Tech: {technician or req.technician or 'None'}"
    )

    db.commit()
    db.refresh(req)
    
    log_activity(db, actor_id, f"Transitioned maintenance request {request_id} from {old_status} to {status}", "MaintenanceRequest", req.id)
    
    # Notify raiser
    if req.raised_by:
        create_notification(db, req.raised_by, "info", f"Your maintenance request for {asset.name} is now: {status}.")
        
    return req

# Asset Audit Cycle
def create_audit_cycle(db: Session, creator_id: int, name: str, scope: str, start_date: datetime, end_date: datetime, auditor_ids: List[int]) -> AuditCycle:
    cycle = AuditCycle(
        name=name,
        scope_dept_or_location=scope,
        start_date=start_date,
        end_date=end_date,
        status="Open"
    )
    
    # Assign auditors
    for aud_id in auditor_ids:
        auditor = db.query(User).filter(User.id == aud_id).first()
        if auditor:
            cycle.auditors.append(auditor)
            
    db.add(cycle)
    db.commit()
    db.refresh(cycle)
    
    # Populate AuditItems automatically for all assets in scope
    assets_in_scope = []
    if scope.startswith("Department:"):
        dept_name = scope.replace("Department:", "").strip()
        dept = db.query(Department).filter(Department.name == dept_name).first()
        if dept:
            # Fetch active allocations inside department, or assets owned by department
            allocated_asset_ids = db.query(Allocation.asset_id).filter(
                Allocation.department_id == dept.id,
                Allocation.status == "Active"
            ).all()
            allocated_asset_ids = [r[0] for r in allocated_asset_ids]
            
            user_ids = db.query(User.id).filter(User.department_id == dept.id).all()
            user_ids = [r[0] for r in user_ids]
            employee_asset_ids = db.query(Allocation.asset_id).filter(
                Allocation.employee_id.in_(user_ids),
                Allocation.status == "Active"
            ).all()
            employee_asset_ids = [r[0] for r in employee_asset_ids]
            
            combined_ids = list(set(allocated_asset_ids + employee_asset_ids))
            assets_in_scope = db.query(Asset).filter(Asset.id.in_(combined_ids)).all()
    else:
        # Fallback to location scope
        loc_name = scope.replace("Location:", "").strip()
        assets_in_scope = db.query(Asset).filter(Asset.location.ilike(f"%{loc_name}%")).all()
        
    # If no assets filtered, just seed all active assets to prevent empty checklists
    if not assets_in_scope:
        assets_in_scope = db.query(Asset).filter(Asset.status != "Retired").all()
        
    for asset in assets_in_scope:
        item = AuditItem(
            cycle_id=cycle.id,
            asset_id=asset.id,
            expected_location=asset.location,
            verification="Pending"
        )
        db.add(item)
        
    db.commit()
    log_activity(db, creator_id, f"Created audit cycle {name} with {len(assets_in_scope)} items", "AuditCycle", cycle.id)
    
    # Notify auditors
    for auditor in cycle.auditors:
        create_notification(db, auditor.id, "warning", f"You have been assigned as auditor for cycle: {name}.")
        
    return cycle

def update_audit_item(db: Session, actor_id: int, cycle_id: int, asset_id: int, verification: str, notes: Optional[str] = None) -> AuditItem:
    item = db.query(AuditItem).filter(AuditItem.cycle_id == cycle_id, AuditItem.asset_id == asset_id).first()
    if not item:
        raise ValueError("Audit item not found")
        
    item.verification = verification
    if notes:
        item.notes = notes
        
    actor = db.query(User).filter(User.id == actor_id).first()
    actor_name = actor.name if actor else "System"
    log_asset_history(
        db, 
        asset_id, 
        "Audit Verified", 
        actor_name, 
        item.asset.location, 
        f"Verified as {verification} during audit cycle. Notes: {notes or ''}"
    )

    db.commit()
    db.refresh(item)
    return item

def close_audit_cycle(db: Session, manager_id: int, cycle_id: int) -> AuditCycle:
    cycle = db.query(AuditCycle).filter(AuditCycle.id == cycle_id).first()
    if not cycle:
        raise ValueError("Audit cycle not found")
        
    if cycle.status == "Closed":
        raise ValueError("Audit cycle is already closed")
        
    cycle.status = "Closed"
    
    manager = db.query(User).filter(User.id == manager_id).first()
    manager_name = manager.name if manager else "System"

    # Cascade Status Updates:
    # Any assets marked "Missing" in the audit items automatically get updated to "Lost" in the Asset catalog!
    # Any assets marked "Damaged" are flagged, and we can trigger maintenance or keep them as Damaged condition
    items = db.query(AuditItem).filter(AuditItem.cycle_id == cycle_id).all()
    missing_count = 0
    damaged_count = 0
    
    for item in items:
        asset = item.asset
        if item.verification == "Missing":
            asset.status = "Lost"
            missing_count += 1
            log_activity(db, manager_id, f"Asset {asset.asset_tag} set to Lost due to audit missing verification", "Asset", asset.id)
            log_asset_history(db, asset.id, "Lost", manager_name, asset.location, "Asset marked as Lost on closing audit cycle.")
        elif item.verification == "Damaged":
            asset.condition = "Poor"
            damaged_count += 1
            # Auto-raise a high priority maintenance ticket!
            mr = MaintenanceRequest(
                asset_id=asset.id,
                raised_by=manager_id,
                issue=f"Audit Discrepancy: Flagged as damaged in audit cycle {cycle.name}. Details: {item.notes or 'No notes'}",
                priority="High",
                status="Pending"
            )
            db.add(mr)
            db.commit()
            db.refresh(mr)
            
            log_asset_history(db, asset.id, "Maintenance Requested", manager_name, asset.location, f"Audit closing cascade raised high-priority repair ticket for damaged item.")
            
    db.commit()
    db.refresh(cycle)
    
    log_activity(db, manager_id, f"Closed audit cycle {cycle.name}. Cascaded {missing_count} Lost and auto-created {damaged_count} repair tickets.", "AuditCycle", cycle.id)
    return cycle
