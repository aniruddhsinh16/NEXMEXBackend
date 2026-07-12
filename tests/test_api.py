import pytest
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.auth import hash_password
from app.models import User, Department, AssetCategory, Asset, Allocation, Booking, MaintenanceRequest, AuditCycle, AuditItem

# Configure temporary sqlite memory engine for fast unit tests
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Override database dependency in app
def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db

@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)

client = TestClient(app)

def test_signup_forces_employee_role():
    # Attempt to sign up as admin
    response = client.post("/api/auth/register", json={
        "name": "Malicious User",
        "email": "malicious@company.com",
        "password": "pass123",
        "role": "admin"  # Attempt self-elevation
    })
    assert response.status_code == 201
    data = response.json()
    assert data["role"] == "employee" # Check role is forced to employee!
    assert data["email"] == "malicious@company.com"

def test_double_allocation_blocking():
    db = TestingSessionLocal()
    
    # 1. Create employees, category, and asset
    emp1 = User(name="John Holder", email="holder@company.com", password_hash=hash_password("pass"), role="employee")
    emp2 = User(name="Raj Requester", email="raj@company.com", password_hash=hash_password("pass"), role="employee")
    manager = User(name="Bob Manager", email="manager@company.com", password_hash=hash_password("pass"), role="asset_manager")
    cat = AssetCategory(name="Laptops", custom_fields=[])
    
    db.add_all([emp1, emp2, manager, cat])
    db.commit()

    asset = Asset(
        asset_tag="AF-0001",
        name="MacBook Pro",
        category_id=cat.id,
        serial_number="SN-1123",
        status="Available",
        location="Floor 1"
    )
    db.add(asset)
    db.commit()

    # 2. Login manager to get token
    login_res = client.post("/api/auth/login-json", json={
        "email": "manager@company.com",
        "password": "pass"
    })
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 3. Create active allocation for John Holder
    alloc_res = client.post("/api/allocations", headers=headers, json={
        "asset_id": asset.id,
        "employee_id": emp1.id,
        "condition_notes": "First check out"
    })
    assert alloc_res.status_code == 201

    # 4. Attempt second allocation for Raj - should be BLOCKED with 409 and show holder's name
    alloc_res2 = client.post("/api/allocations", headers=headers, json={
        "asset_id": asset.id,
        "employee_id": emp2.id,
        "condition_notes": "Second check out"
    })
    assert alloc_res2.status_code == 409
    detail = alloc_res2.json()["detail"]
    assert detail["error_code"] == "DOUBLE_ALLOCATION"
    assert detail["holder_name"] == "John Holder"
    assert "currently held by John Holder" in detail["message"]

def test_booking_overlap_safeguards():
    db = TestingSessionLocal()
    
    # Create employee, bookable resource
    emp = User(name="John Employee", email="emp@company.com", password_hash=hash_password("pass"), role="employee")
    cat = AssetCategory(name="Meeting Rooms", custom_fields=[])
    db.add_all([emp, cat])
    db.commit()

    room = Asset(
        asset_tag="AF-0002",
        name="Boardroom B",
        category_id=cat.id,
        serial_number="SN-ROOMB",
        status="Available",
        is_bookable=True,
        location="Penthouse"
    )
    db.add(room)
    db.commit()

    # Login employee
    login_res = client.post("/api/auth/login-json", json={
        "email": "emp@company.com",
        "password": "pass"
    })
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Book Room 09:00 - 10:00
    b1_start = datetime(2026, 12, 1, 9, 0, 0)
    b1_end = datetime(2026, 12, 1, 10, 0, 0)
    
    res1 = client.post("/api/bookings", headers=headers, json={
        "resource_id": room.id,
        "start_time": b1_start.isoformat(),
        "end_time": b1_end.isoformat()
      })
    assert res1.status_code == 201

    # 2. Book overlapping slot: 09:30 - 10:30 (Rejected)
    b2_start = datetime(2026, 12, 1, 9, 30, 0)
    b2_end = datetime(2026, 12, 1, 10, 30, 0)
    res2 = client.post("/api/bookings", headers=headers, json={
        "resource_id": room.id,
        "start_time": b2_start.isoformat(),
        "end_time": b2_end.isoformat()
      })
    assert res2.status_code == 400
    assert "overlap" in res2.json()["detail"].lower()

    # 3. Book adjacent slot: 10:00 - 11:00 (Accepted)
    b3_start = datetime(2026, 12, 1, 10, 0, 0)
    b3_end = datetime(2026, 12, 1, 11, 0, 0)
    res3 = client.post("/api/bookings", headers=headers, json={
        "resource_id": room.id,
        "start_time": b3_start.isoformat(),
        "end_time": b3_end.isoformat()
      })
    assert res3.status_code == 201

def test_maintenance_lifecycle_sync():
    db = TestingSessionLocal()
    
    # Setup roles, assets
    manager = User(name="Bob Manager", email="manager@company.com", password_hash=hash_password("pass"), role="asset_manager")
    cat = AssetCategory(name="Laptops", custom_fields=[])
    db.add_all([manager, cat])
    db.commit()

    asset = Asset(
        asset_tag="AF-0003",
        name="Dev Machine",
        category_id=cat.id,
        serial_number="SN-DEV",
        status="Available",
        location="Floor 1"
    )
    db.add(asset)
    db.commit()

    # Login manager
    login_res = client.post("/api/auth/login-json", json={
        "email": "manager@company.com",
        "password": "pass"
    })
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Raise maintenance ticket
    ticket_res = client.post("/api/maintenance", headers=headers, json={
        "asset_id": asset.id,
        "issue": "Battery swollen",
        "priority": "High"
    })
    assert ticket_res.status_code == 201
    ticket_id = ticket_res.json()["id"]

    # Before approval, asset status should still be Available
    db.refresh(asset)
    assert asset.status == "Available"

    # 2. Approve ticket - asset status shifts to Under Maintenance
    app_res = client.patch(f"/api/maintenance/{ticket_id}/status", headers=headers, json={
        "status": "Approved"
    })
    assert app_res.status_code == 200
    db.refresh(asset)
    assert asset.status == "Under Maintenance"

    # 3. Resolve ticket - asset status reverts to Available
    res_res = client.patch(f"/api/maintenance/{ticket_id}/status", headers=headers, json={
        "status": "Resolved",
        "technician": "Internal Repair"
    })
    assert res_res.status_code == 200
    db.refresh(asset)
    assert asset.status == "Available"

def test_audit_closing_lost_cascade():
    db = TestingSessionLocal()
    
    # Setup data
    manager = User(name="Bob Manager", email="manager@company.com", password_hash=hash_password("pass"), role="asset_manager")
    cat = AssetCategory(name="Laptops", custom_fields=[])
    db.add_all([manager, cat])
    db.commit()

    asset1 = Asset(asset_tag="AF-0004", name="Check Unit A", category_id=cat.id, serial_number="SN-A", status="Available", location="HQ Floor 3")
    asset2 = Asset(asset_tag="AF-0005", name="Check Unit B", category_id=cat.id, serial_number="SN-B", status="Available", location="HQ Floor 3")
    db.add_all([asset1, asset2])
    db.commit()

    # Login manager
    login_res = client.post("/api/auth/login-json", json={
        "email": "manager@company.com",
        "password": "pass"
    })
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Initiate audit cycle
    audit_res = client.post("/api/audits", headers=headers, json={
        "name": "Annual checkup",
        "scope_dept_or_location": "Location: HQ Floor 3",
        "start_date": datetime.utcnow().isoformat(),
        "end_date": (datetime.utcnow() + timedelta(days=2)).isoformat(),
        "auditor_ids": [manager.id]
    })
    assert audit_res.status_code == 201
    cycle_id = audit_res.json()["id"]

    # 2. Mark Asset 1 as Verified, Asset 2 as Missing
    v1_res = client.patch(f"/api/audits/{cycle_id}/items/{asset1.id}", headers=headers, json={
        "verification": "Verified",
        "notes": "Spotted on shelf"
    })
    assert v1_res.status_code == 200

    v2_res = client.patch(f"/api/audits/{cycle_id}/items/{asset2.id}", headers=headers, json={
        "verification": "Missing",
        "notes": "Not in room"
    })
    assert v2_res.status_code == 200

    # Before closing, both assets are still Available
    db.refresh(asset1)
    db.refresh(asset2)
    assert asset1.status == "Available"
    assert asset2.status == "Available"

    # 3. Close cycle - missing item cascades to Lost
    close_res = client.post(f"/api/audits/{cycle_id}/close", headers=headers)
    assert close_res.status_code == 200
    
    db.refresh(asset1)
    db.refresh(asset2)
    assert asset1.status == "Available"
    assert asset2.status == "Lost" # Cascaded to Lost!

def test_bulk_update_assets():
    db = TestingSessionLocal()
    manager = User(name="Bob Manager", email="manager@company.com", password_hash=hash_password("pass"), role="asset_manager")
    cat = AssetCategory(name="Laptops", custom_fields=[])
    db.add_all([manager, cat])
    db.commit()

    a1 = Asset(asset_tag="AF-0010", name="Mac 1", category_id=cat.id, serial_number="SN-1", status="Available", location="Loc A")
    a2 = Asset(asset_tag="AF-0011", name="Mac 2", category_id=cat.id, serial_number="SN-2", status="Available", location="Loc A")
    db.add_all([a1, a2])
    db.commit()

    login_res = client.post("/api/auth/login-json", json={"email": "manager@company.com", "password": "pass"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    response = client.post("/api/assets/bulk", headers=headers, json={
        "asset_ids": [a1.id, a2.id],
        "status": "Under Maintenance",
        "location": "HQ Penthouse"
    })
    assert response.status_code == 200
    
    db.refresh(a1)
    db.refresh(a2)
    assert a1.status == "Under Maintenance"
    assert a1.location == "HQ Penthouse"
    assert a2.status == "Under Maintenance"
    assert a2.location == "HQ Penthouse"

def test_asset_profile_and_attachments():
    db = TestingSessionLocal()
    manager = User(name="Bob Manager", email="manager@company.com", password_hash=hash_password("pass"), role="asset_manager")
    cat = AssetCategory(name="Laptops", custom_fields=[])
    db.add_all([manager, cat])
    db.commit()

    a1 = Asset(asset_tag="AF-0012", name="Mac 3", category_id=cat.id, serial_number="SN-3", status="Available", location="Loc A", condition="Excellent")
    db.add(a1)
    db.commit()

    login_res = client.post("/api/auth/login-json", json={"email": "manager@company.com", "password": "pass"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Add attachment
    attach_res = client.post(f"/api/assets/{a1.id}/attachments", headers=headers, json={
        "file_name": "warranty_card.pdf",
        "file_url": "http://example.com/warranty.pdf",
        "file_type": "Warranty"
    })
    assert attach_res.status_code == 200

    # Get profile
    profile_res = client.get(f"/api/assets/{a1.id}/profile", headers=headers)
    assert profile_res.status_code == 200
    p_data = profile_res.json()
    assert p_data["asset"]["name"] == "Mac 3"
    assert p_data["asset"]["health_score"] == 100
    assert len(p_data["attachments"]) == 1
    assert p_data["attachments"][0]["file_name"] == "warranty_card.pdf"

def test_global_search_endpoint():
    db = TestingSessionLocal()
    manager = User(name="Bob Manager", email="manager@company.com", password_hash=hash_password("pass"), role="asset_manager")
    cat = AssetCategory(name="Laptops", custom_fields=[])
    db.add_all([manager, cat])
    db.commit()

    a1 = Asset(asset_tag="AF-9999", name="Special Laptop Pro", category_id=cat.id, serial_number="SN-X", status="Available", location="Loc A")
    db.add(a1)
    db.commit()

    login_res = client.post("/api/auth/login-json", json={"email": "manager@company.com", "password": "pass"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    search_res = client.get("/api/search?q=Special", headers=headers)
    assert search_res.status_code == 200
    s_data = search_res.json()
    assert len(s_data["assets"]) > 0
    assert s_data["assets"][0]["name"] == "Special Laptop Pro"

def test_ai_preventive_insights():
    db = TestingSessionLocal()
    manager = User(name="Bob Manager", email="manager@company.com", password_hash=hash_password("pass"), role="asset_manager")
    db.add(manager)
    db.commit()

    login_res = client.post("/api/auth/login-json", json={"email": "manager@company.com", "password": "pass"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    ai_res = client.get("/api/reports/ai-insights", headers=headers)
    assert ai_res.status_code == 200
    ai_data = ai_res.json()
    assert "recommendations" in ai_data
    assert len(ai_data["recommendations"]) > 0
