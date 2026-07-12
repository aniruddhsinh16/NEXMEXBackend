from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Department, AssetCategory, User
from app.schemas import DepartmentCreate, DepartmentResponse, CategoryCreate, CategoryResponse, UserResponse
from app.auth import get_current_user, RoleGuard
from app.crud import create_department, create_category, log_activity

router = APIRouter(prefix="/api/org", tags=["organization"])

# Departments
@router.get("/departments", response_model=List[DepartmentResponse])
def get_departments(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    departments = db.query(Department).all()
    res = []
    for d in departments:
        head_name = d.head.name if d.head else None
        parent_name = d.parent.name if d.parent else None
        res.append(DepartmentResponse(
            id=d.id,
            name=d.name,
            head_user_id=d.head_user_id,
            head_name=head_name,
            parent_department_id=d.parent_department_id,
            parent_name=parent_name,
            status=d.status
        ))
    return res

@router.post("/departments", response_model=DepartmentResponse, status_code=201)
def add_department(
    dept_in: DepartmentCreate, 
    admin: User = Depends(RoleGuard(["admin"])), 
    db: Session = Depends(get_db)
):
    existing = db.query(Department).filter(Department.name == dept_in.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Department name already exists")
    
    dept = create_department(db, dept_in.name, dept_in.head_user_id, dept_in.parent_department_id)
    log_activity(db, admin.id, f"Created department {dept.name}", "Department", dept.id)
    return DepartmentResponse(
        id=dept.id,
        name=dept.name,
        head_user_id=dept.head_user_id,
        parent_department_id=dept.parent_department_id,
        status=dept.status
    )

# Asset Categories
@router.get("/categories", response_model=List[CategoryResponse])
def get_categories(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return db.query(AssetCategory).all()

@router.post("/categories", response_model=CategoryResponse, status_code=201)
def add_category(
    cat_in: CategoryCreate, 
    admin: User = Depends(RoleGuard(["admin"])), 
    db: Session = Depends(get_db)
):
    existing = db.query(AssetCategory).filter(AssetCategory.name == cat_in.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Category name already exists")
        
    # Serialize field validation objects
    fields_list = [f.model_dump() for f in cat_in.custom_fields]
    cat = create_category(db, cat_in.name, fields_list)
    log_activity(db, admin.id, f"Created asset category {cat.name}", "AssetCategory", cat.id)
    return cat

# Employees Directory
@router.get("/employees", response_model=List[UserResponse])
def get_employees(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return db.query(User).all()

@router.patch("/employees/{employee_id}/status", response_model=UserResponse)
def update_employee_status(
    employee_id: int,
    status: str,
    admin: User = Depends(RoleGuard(["admin"])),
    db: Session = Depends(get_db)
):
    if status not in ["Active", "Inactive"]:
        raise HTTPException(status_code=400, detail="Invalid status. Must be Active or Inactive.")
    user = db.query(User).filter(User.id == employee_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Employee not found")
        
    user.status = status
    db.commit()
    db.refresh(user)
    log_activity(db, admin.id, f"Set employee {user.email} status to {status}", "User", user.id)
    return user
