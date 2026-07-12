from datetime import datetime, timedelta
from sqlalchemy.orm import Session

from sqlalchemy import text
from app.database import SessionLocal, engine, Base
from app.models import User, Department, AssetCategory, Asset, Allocation, Booking, MaintenanceRequest, AuditCycle, AuditItem, Notification, AssetHistory, AssetAttachment
from app.auth import hash_password

def seed_db():
    print("Wiping existing database tables...")
    with engine.connect() as conn:
        conn.execute(text("DROP TABLE IF EXISTS allocations, transfer_requests, bookings, maintenance, audit_items, audit_cycles, audit_cycle_auditors, notifications, activity_logs, asset_history, asset_attachments, assets, asset_categories, users, departments CASCADE;"))
        conn.commit()
    print("Re-creating database tables...")
    Base.metadata.create_all(bind=engine)

    db: Session = SessionLocal()
    try:
        print("Seeding departments...")
        d_exec = Department(name="Executive", status="Active")
        d_it = Department(name="IT Support", status="Active")
        d_rd = Department(name="Research & Development", status="Active")
        d_hr = Department(name="Human Resources", status="Active")
        d_ops = Department(name="Operations", status="Active")
        db.add_all([d_exec, d_it, d_rd, d_hr, d_ops])
        db.commit()

        print("Seeding users...")
        # Create users with hashed passwords
        u_admin = User(
            name="Alice Admin",
            email="admin@assetflow.com",
            password_hash=hash_password("admin123"),
            role="admin",
            department_id=d_exec.id,
            status="Active"
        )
        u_manager = User(
            name="Bob Manager",
            email="manager@assetflow.com",
            password_hash=hash_password("manager123"),
            role="asset_manager",
            department_id=d_it.id,
            status="Active"
        )
        u_head = User(
            name="Charlie Head",
            email="head@assetflow.com",
            password_hash=hash_password("head123"),
            role="department_head",
            department_id=d_rd.id,
            status="Active"
        )
        u_emp = User(
            name="John Employee",
            email="employee@assetflow.com",
            password_hash=hash_password("employee123"),
            role="employee",
            department_id=d_rd.id,
            status="Active"
        )
        u_emp2 = User(
            name="Raj Dev",
            email="raj@assetflow.com",
            password_hash=hash_password("raj123"),
            role="employee",
            department_id=d_rd.id,
            status="Active"
        )
        db.add_all([u_admin, u_manager, u_head, u_emp, u_emp2])
        db.commit()

        # Update department heads
        d_exec.head_user_id = u_admin.id
        d_it.head_user_id = u_manager.id
        d_rd.head_user_id = u_head.id
        db.commit()

        print("Seeding asset categories...")
        c_laptops = AssetCategory(
            name="Laptops & Workstations",
            custom_fields=[
                {"name": "RAM", "type": "text", "required": True},
                {"name": "Storage", "type": "text", "required": True},
                {"name": "CPU", "type": "text", "required": False}
            ]
        )
        c_mobiles = AssetCategory(
            name="Mobile Devices",
            custom_fields=[
                {"name": "OS", "type": "text", "required": True},
                {"name": "Screen Size", "type": "text", "required": False}
            ]
        )
        c_rooms = AssetCategory(
            name="Conference Rooms",
            custom_fields=[
                {"name": "Capacity", "type": "number", "required": True},
                {"name": "AV Equipment", "type": "boolean", "required": False}
            ]
        )
        c_vehicles = AssetCategory(
            name="Company Vehicles",
            custom_fields=[
                {"name": "License Plate", "type": "text", "required": True},
                {"name": "Fuel Type", "type": "text", "required": True}
            ]
        )
        db.add_all([c_laptops, c_mobiles, c_rooms, c_vehicles])
        db.commit()

        print("Seeding assets...")
        a1 = Asset(
            asset_tag="AF-0001",
            name="MacBook Pro 16\"",
            category_id=c_laptops.id,
            serial_number="SN-MBP16-001",
            acquisition_date=datetime.utcnow() - timedelta(days=200),
            acquisition_cost=2499.00,
            condition="Excellent",
            location="HQ Floor 3",
            status="Allocated",
            is_bookable=False,
            photo_url="https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=200",
            qr_code="https://assetflow.org/assets/1",
            manufacturer="Apple Inc.",
            vendor="BestBuy Enterprise",
            warranty_start=datetime.utcnow() - timedelta(days=200),
            warranty_end=datetime.utcnow() + timedelta(days=165), # Active
            service_provider="AppleCare Support",
            amc_details="Corporate Gold SLA Agreement",
            health_score=98
        )
        a2 = Asset(
            asset_tag="AF-0002",
            name="iPhone 15 Pro",
            category_id=c_mobiles.id,
            serial_number="SN-IPH15-002",
            acquisition_date=datetime.utcnow() - timedelta(days=100),
            acquisition_cost=999.00,
            condition="Good",
            location="HQ Floor 3",
            status="Available",
            is_bookable=False,
            photo_url="https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=200",
            qr_code="https://assetflow.org/assets/2",
            manufacturer="Apple Inc.",
            vendor="Verizon Business Solutions",
            warranty_start=datetime.utcnow() - timedelta(days=100),
            warranty_end=datetime.utcnow() + timedelta(days=265), # Active
            service_provider="Apple Business SLA",
            amc_details="Standard corporate fleet insurance",
            health_score=85
        )
        a3 = Asset(
            asset_tag="AF-0003",
            name="Tesla Model Y",
            category_id=c_vehicles.id,
            serial_number="SN-TESLA-003",
            acquisition_date=datetime.utcnow() - timedelta(days=360),
            acquisition_cost=45000.00,
            condition="Excellent",
            location="Garage Slot A",
            status="Available",
            is_bookable=True,
            photo_url="https://images.unsplash.com/photo-1619767886558-efdc259cde1a?w=200",
            qr_code="https://assetflow.org/assets/3",
            manufacturer="Tesla Motors",
            vendor="Tesla Fleet Sales",
            warranty_start=datetime.utcnow() - timedelta(days=360),
            warranty_end=datetime.utcnow() + timedelta(days=5), # Expiring very soon!
            service_provider="Tesla Enterprise Service",
            amc_details="Extended Drivetrain Coverage SLA",
            health_score=95
        )
        a4 = Asset(
            asset_tag="AF-0004",
            name="Executive Boardroom",
            category_id=c_rooms.id,
            serial_number="SN-BOARDROOM-004",
            acquisition_date=datetime.utcnow() - timedelta(days=700),
            acquisition_cost=12000.00,
            condition="Good",
            location="HQ Penthouse",
            status="Available",
            is_bookable=True,
            photo_url="https://images.unsplash.com/photo-1497366216548-37526070297c?w=200",
            qr_code="https://assetflow.org/assets/4",
            manufacturer="AV Custom Integrations",
            vendor="Crestron Systems Partner",
            warranty_start=datetime.utcnow() - timedelta(days=700),
            warranty_end=datetime.utcnow() - timedelta(days=335), # Expired!
            service_provider="Crestron Support Center",
            amc_details="AMC expired. Transitioning to local support SLA.",
            health_score=90
        )
        db.add_all([a1, a2, a3, a4])
        db.commit()

        print("Seeding asset history logs...")
        h1 = AssetHistory(
            asset_id=a1.id,
            event_type="Registered",
            actor_name="Bob Manager",
            timestamp=datetime.utcnow() - timedelta(days=200),
            location="HQ Floor 3",
            comments="Initial asset registration into database inventory."
        )
        h2 = AssetHistory(
            asset_id=a1.id,
            event_type="Allocated",
            actor_name="Bob Manager",
            timestamp=datetime.utcnow() - timedelta(days=30),
            location="HQ Floor 3",
            comments="Allocated custody to John Employee. Overdue alert threshold enabled."
        )
        h3 = AssetHistory(
            asset_id=a2.id,
            event_type="Registered",
            actor_name="Bob Manager",
            timestamp=datetime.utcnow() - timedelta(days=100),
            location="HQ Floor 3",
            comments="Initial asset registration into database inventory."
        )
        h4 = AssetHistory(
            asset_id=a2.id,
            event_type="Maintenance Requested",
            actor_name="John Employee",
            timestamp=datetime.utcnow() - timedelta(days=5),
            location="HQ Floor 3",
            comments="Reported fault: flickering screen issues."
        )
        db.add_all([h1, h2, h3, h4])
        db.commit()

        print("Seeding asset files and attachments...")
        att1 = AssetAttachment(
            asset_id=a1.id,
            file_name="invoice_macbook_pro.pdf",
            file_url="https://res.cloudinary.com/demo/image/upload/v12345/invoice.pdf",
            file_type="Invoice"
        )
        att2 = AssetAttachment(
            asset_id=a1.id,
            file_name="warranty_applecare.pdf",
            file_url="https://res.cloudinary.com/demo/image/upload/v12345/warranty.pdf",
            file_type="Warranty"
        )
        att3 = AssetAttachment(
            asset_id=a3.id,
            file_name="tesla_registration_doc.pdf",
            file_url="https://res.cloudinary.com/demo/image/upload/v12345/registration.pdf",
            file_type="Certificate"
        )
        db.add_all([att1, att2, att3])
        db.commit()

        print("Seeding allocations...")
        # Active allocation for AF-0001 to John Employee
        al1 = Allocation(
            asset_id=a1.id,
            employee_id=u_emp.id,
            allocated_at=datetime.utcnow() - timedelta(days=30),
            expected_return_date=datetime.utcnow() - timedelta(days=2), # Overdue!
            status="Active"
        )
        db.add(al1)
        db.commit()

        print("Seeding bookings...")
        bk1 = Booking(
            resource_id=a4.id,
            booked_by=u_head.id,
            start_time=datetime.utcnow() + timedelta(days=1, hours=2),
            end_time=datetime.utcnow() + timedelta(days=1, hours=4),
            status="Upcoming"
        )
        db.add(bk1)
        db.commit()

        print("Seeding maintenance requests...")
        m1 = MaintenanceRequest(
            asset_id=a2.id,
            raised_by=u_emp.id,
            issue="Screen is flickering intermittently",
            priority="Medium",
            status="Pending"
        )
        db.add(m1)
        db.commit()

        print("Seeding audit cycles...")
        ac1 = AuditCycle(
            name="Q3 R&D Hardware Verification",
            scope_dept_or_location="Department: Research & Development",
            start_date=datetime.utcnow() - timedelta(days=5),
            end_date=datetime.utcnow() + timedelta(days=5),
            status="Open"
        )
        ac1.auditors.append(u_manager)
        db.add(ac1)
        db.commit()

        ai1 = AuditItem(
            cycle_id=ac1.id,
            asset_id=a1.id,
            expected_location="HQ Floor 3",
            verification="Pending"
        )
        db.add(ai1)
        db.commit()

        print("Seeding notifications...")
        n1 = Notification(
            user_id=u_emp.id,
            type="warning",
            message="Your allocation of MacBook Pro AF-0001 is overdue. Please return or extend it.",
            read=False
        )
        db.add(n1)
        db.commit()

        print("Successfully seeded all tables!")

    except Exception as e:
        print(f"Error seeding database: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    seed_db()
