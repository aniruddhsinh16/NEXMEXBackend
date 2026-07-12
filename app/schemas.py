from datetime import datetime
from typing import List, Optional, Any, Dict
from pydantic import BaseModel, EmailStr, ConfigDict, Field

# Base schema with config
class BaseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

# Token Schema
class Token(BaseSchema):
    access_token: str
    refresh_token: str
    token_type: str

class TokenData(BaseSchema):
    email: Optional[str] = None
    role: Optional[str] = None
    user_id: Optional[int] = None

# User Schemas
class UserBase(BaseSchema):
    name: str
    email: EmailStr
    department_id: Optional[int] = None

class UserCreate(UserBase):
    password: str

class UserLogin(BaseSchema):
    email: EmailStr
    password: str

class UserResponse(UserBase):
    id: int
    role: str
    status: str

# Department Schemas
class DepartmentBase(BaseSchema):
    name: str
    head_user_id: Optional[int] = None
    parent_department_id: Optional[int] = None

class DepartmentCreate(DepartmentBase):
    pass

class DepartmentResponse(DepartmentBase):
    id: int
    status: str
    head_name: Optional[str] = None
    parent_name: Optional[str] = None

# Category Schemas
class CategoryField(BaseSchema):
    name: str
    type: str  # text, number, boolean
    required: bool

class CategoryBase(BaseSchema):
    name: str
    custom_fields: List[CategoryField] = []

class CategoryCreate(CategoryBase):
    pass

class CategoryResponse(CategoryBase):
    id: int

# Asset Schemas
class AssetBase(BaseSchema):
    name: str
    category_id: int
    serial_number: str
    acquisition_cost: float = 0.0
    condition: str = "Good"
    location: str
    is_bookable: bool = False
    photo_url: Optional[str] = None
    manufacturer: Optional[str] = None
    vendor: Optional[str] = None
    warranty_start: Optional[datetime] = None
    warranty_end: Optional[datetime] = None
    service_provider: Optional[str] = None
    amc_details: Optional[str] = None

class AssetCreate(AssetBase):
    pass

class AssetResponse(AssetBase):
    id: int
    asset_tag: str
    acquisition_date: datetime
    status: str
    qr_code: Optional[str] = None
    category_name: Optional[str] = None
    health_score: int = 100

# Allocation Schemas
class AllocationBase(BaseSchema):
    asset_id: int
    employee_id: Optional[int] = None
    department_id: Optional[int] = None
    expected_return_date: Optional[datetime] = None

class AllocationCreate(AllocationBase):
    condition_notes: Optional[str] = None

class AllocationResponse(AllocationBase):
    id: int
    allocated_at: datetime
    returned_at: Optional[datetime] = None
    condition_notes: Optional[str] = None
    status: str
    asset_tag: Optional[str] = None
    asset_name: Optional[str] = None
    employee_name: Optional[str] = None
    department_name: Optional[str] = None

class ReturnAssetSchema(BaseSchema):
    condition_notes: Optional[str] = None
    condition: str = "Good"

class TransferRequestCreate(BaseSchema):
    asset_id: int
    to_user_id: int
    reason: str

class TransferRequestResponse(BaseSchema):
    id: int
    asset_id: int
    asset_tag: Optional[str] = None
    asset_name: Optional[str] = None
    from_user_id: int
    from_user_name: Optional[str] = None
    to_user_id: int
    to_user_name: Optional[str] = None
    reason: str
    status: str
    approved_by: Optional[int] = None

# Booking Schemas
class BookingCreate(BaseSchema):
    resource_id: int
    start_time: datetime
    end_time: datetime

class BookingResponse(BaseSchema):
    id: int
    resource_id: int
    resource_name: Optional[str] = None
    resource_tag: Optional[str] = None
    booked_by: int
    booked_by_name: Optional[str] = None
    start_time: datetime
    end_time: datetime
    status: str

# Maintenance Schemas
class MaintenanceCreate(BaseSchema):
    asset_id: int
    issue: str
    priority: str = "Medium"
    photo_url: Optional[str] = None

class MaintenanceUpdate(BaseSchema):
    status: Optional[str] = None
    technician: Optional[str] = None

class MaintenanceResponse(BaseSchema):
    id: int
    asset_id: int
    asset_tag: Optional[str] = None
    asset_name: Optional[str] = None
    raised_by: Optional[int] = None
    raised_by_name: Optional[str] = None
    issue: str
    priority: str
    photo_url: Optional[str] = None
    status: str
    technician: Optional[str] = None
    resolved_at: Optional[datetime] = None

# Audit Schemas
class AuditCycleCreate(BaseSchema):
    name: str
    scope_dept_or_location: str
    start_date: datetime
    end_date: datetime
    auditor_ids: List[int] = []

class AuditItemUpdate(BaseSchema):
    verification: str  # Pending, Verified, Missing, Damaged
    notes: Optional[str] = None

class AuditItemResponse(BaseSchema):
    cycle_id: int
    asset_id: int
    asset_tag: Optional[str] = None
    asset_name: Optional[str] = None
    expected_location: str
    verification: str
    notes: Optional[str] = None

class AuditCycleResponse(BaseSchema):
    id: int
    name: str
    scope_dept_or_location: str
    start_date: datetime
    end_date: datetime
    status: str
    auditors: List[UserResponse] = []

# Notification Schemas
class NotificationResponse(BaseSchema):
    id: int
    user_id: int
    type: str
    message: str
    read: bool
    created_at: datetime

# Activity Log Schemas
class ActivityLogResponse(BaseSchema):
    id: int
    actor_id: Optional[int] = None
    actor_name: Optional[str] = None
    action: str
    entity_type: str
    entity_id: Optional[int] = None
    timestamp: datetime

# Asset History Schemas
class AssetHistoryResponse(BaseSchema):
    id: int
    asset_id: int
    event_type: str
    actor_name: str
    timestamp: datetime
    location: Optional[str] = None
    comments: Optional[str] = None

# Asset Attachment Schemas
class AssetAttachmentCreate(BaseSchema):
    file_name: str
    file_url: str
    file_type: str

class AssetAttachmentResponse(BaseSchema):
    id: int
    asset_id: int
    file_name: str
    file_url: str
    file_type: str
    uploaded_at: datetime

# Combined Asset Profile Schema
class AssetProfileResponse(BaseSchema):
    asset: AssetResponse
    timeline: List[AssetHistoryResponse] = []
    attachments: List[AssetAttachmentResponse] = []

