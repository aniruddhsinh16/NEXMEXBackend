from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Float, ForeignKey, JSON, Table, Enum
from sqlalchemy.orm import relationship

from app.database import Base

# Junction table for Audit auditors
audit_cycle_auditors = Table(
    'audit_cycle_auditors',
    Base.metadata,
    Column('cycle_id', Integer, ForeignKey('audit_cycles.id', ondelete='CASCADE'), primary_key=True),
    Column('user_id', Integer, ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
)

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, default="employee")  # employee, department_head, asset_manager, admin
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    status = Column(String, default="Active")  # Active, Inactive

    department = relationship("Department", foreign_keys=[department_id])

class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False)
    head_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    parent_department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    status = Column(String, default="Active")  # Active, Inactive

    head = relationship("User", foreign_keys=[head_user_id])
    parent = relationship("Department", remote_side=[id])

class AssetCategory(Base):
    __tablename__ = "asset_categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False)
    custom_fields = Column(JSON, nullable=False, default=list)  # list of dicts: [{"name": str, "type": str, "required": bool}]

class Asset(Base):
    __tablename__ = "assets"

    id = Column(Integer, primary_key=True, index=True)
    asset_tag = Column(String, unique=True, index=True, nullable=False)  # AF-0001
    name = Column(String, nullable=False)
    category_id = Column(Integer, ForeignKey("asset_categories.id", ondelete="RESTRICT"), nullable=False)
    serial_number = Column(String, unique=True, index=True, nullable=False)
    acquisition_date = Column(DateTime, default=datetime.utcnow)
    acquisition_cost = Column(Float, default=0.0)
    condition = Column(String, default="Good")  # Excellent, Good, Fair, Poor
    location = Column(String, nullable=False)
    status = Column(String, default="Available")  # Available, Allocated, Reserved, Under Maintenance, Lost, Retired, Disposed
    is_bookable = Column(Boolean, default=False)
    photo_url = Column(String, nullable=True)
    qr_code = Column(String, nullable=True)
    manufacturer = Column(String, nullable=True)
    vendor = Column(String, nullable=True)
    warranty_start = Column(DateTime, nullable=True)
    warranty_end = Column(DateTime, nullable=True)
    service_provider = Column(String, nullable=True)
    amc_details = Column(String, nullable=True)
    health_score = Column(Integer, default=100)

    category = relationship("AssetCategory")

class Allocation(Base):
    __tablename__ = "allocations"

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(Integer, ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    employee_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    allocated_at = Column(DateTime, default=datetime.utcnow)
    expected_return_date = Column(DateTime, nullable=True)
    returned_at = Column(DateTime, nullable=True)
    condition_notes = Column(String, nullable=True)
    status = Column(String, default="Active")  # Active, Returned, Transferred

    asset = relationship("Asset")
    employee = relationship("User")
    department = relationship("Department")

class TransferRequest(Base):
    __tablename__ = "transfer_requests"

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(Integer, ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    from_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    to_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reason = Column(String, nullable=False)
    status = Column(String, default="Requested")  # Requested, Approved, Rejected
    approved_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    asset = relationship("Asset")
    from_user = relationship("User", foreign_keys=[from_user_id])
    to_user = relationship("User", foreign_keys=[to_user_id])

class Booking(Base):
    __tablename__ = "bookings"

    id = Column(Integer, primary_key=True, index=True)
    resource_id = Column(Integer, ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)  # Assets marked is_bookable=True
    booked_by = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    status = Column(String, default="Upcoming")  # Upcoming, Ongoing, Completed, Cancelled

    resource = relationship("Asset")
    user = relationship("User")

class MaintenanceRequest(Base):
    __tablename__ = "maintenance_requests"

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(Integer, ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    raised_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    issue = Column(String, nullable=False)
    priority = Column(String, default="Medium")  # Low, Medium, High
    photo_url = Column(String, nullable=True)
    status = Column(String, default="Pending")  # Pending, Approved, Rejected, Technician Assigned, In Progress, Resolved
    technician = Column(String, nullable=True)
    resolved_at = Column(DateTime, nullable=True)

    asset = relationship("Asset")
    raiser = relationship("User")

class AuditCycle(Base):
    __tablename__ = "audit_cycles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    scope_dept_or_location = Column(String, nullable=False)  # e.g., "D01" (dept_id) or "Location: HQ"
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    status = Column(String, default="Open")  # Open, Closed

    auditors = relationship("User", secondary=audit_cycle_auditors)

class AuditItem(Base):
    __tablename__ = "audit_items"

    cycle_id = Column(Integer, ForeignKey("audit_cycles.id", ondelete="CASCADE"), primary_key=True)
    asset_id = Column(Integer, ForeignKey("assets.id", ondelete="CASCADE"), primary_key=True)
    expected_location = Column(String, nullable=False)
    verification = Column(String, default="Pending")  # Pending, Verified, Missing, Damaged
    notes = Column(String, nullable=True)

    asset = relationship("Asset")

class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    type = Column(String, default="info")  # info, success, warning, danger
    message = Column(String, nullable=False)
    read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User")

class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = Column(String, nullable=False)
    entity_type = Column(String, nullable=False)  # User, Asset, Allocation, etc.
    entity_id = Column(Integer, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)

    actor = relationship("User")

class AssetHistory(Base):
    __tablename__ = "asset_history"

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(Integer, ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    event_type = Column(String, nullable=False)  # Registered, Allocated, Returned, Transferred, Maintenance Requested, etc.
    actor_name = Column(String, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    location = Column(String, nullable=True)
    comments = Column(String, nullable=True)

    asset = relationship("Asset")

class AssetAttachment(Base):
    __tablename__ = "asset_attachments"

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(Integer, ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    file_name = Column(String, nullable=False)
    file_url = Column(String, nullable=False)
    file_type = Column(String, nullable=False)  # Invoice, Warranty, Manual, Image, Certificate
    uploaded_at = Column(DateTime, default=datetime.utcnow)

    asset = relationship("Asset")

