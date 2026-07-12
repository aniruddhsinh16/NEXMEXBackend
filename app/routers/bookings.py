from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Booking, User
from app.schemas import BookingCreate, BookingResponse
from app.auth import get_current_user
from app.crud import create_booking, log_activity

router = APIRouter(prefix="/api/bookings", tags=["bookings"])

@router.get("", response_model=List[BookingResponse])
def get_bookings(resource_id: Optional[int] = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    query = db.query(Booking)
    if resource_id is not None:
        query = query.filter(Booking.resource_id == resource_id)
    bookings = query.all()
    
    res = []
    for b in bookings:
        res.append(BookingResponse(
            id=b.id,
            resource_id=b.resource_id,
            resource_name=b.resource.name if b.resource else None,
            resource_tag=b.resource.asset_tag if b.resource else None,
            booked_by=b.booked_by,
            booked_by_name=b.user.name if b.user else None,
            start_time=b.start_time,
            end_time=b.end_time,
            status=b.status
        ))
    return res

@router.post("", response_model=BookingResponse, status_code=201)
def reserve_resource(
    booking_in: BookingCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        booking = create_booking(
            db, 
            user_id=current_user.id, 
            resource_id=booking_in.resource_id, 
            start_time=booking_in.start_time, 
            end_time=booking_in.end_time
        )
        return BookingResponse(
            id=booking.id,
            resource_id=booking.resource_id,
            resource_name=booking.resource.name if booking.resource else None,
            resource_tag=booking.resource.asset_tag if booking.resource else None,
            booked_by=booking.booked_by,
            booked_by_name=booking.user.name if booking.user else None,
            start_time=booking.start_time,
            end_time=booking.end_time,
            status=booking.status
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.patch("/{booking_id}/cancel", response_model=BookingResponse)
def cancel_booking(
    booking_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
        
    # Enforce role logic: Only owner or asset_manager/admin can cancel
    if booking.booked_by != current_user.id and current_user.role not in ["asset_manager", "admin"]:
        raise HTTPException(status_code=403, detail="Not authorized to cancel this booking")
        
    booking.status = "Cancelled"
    db.commit()
    db.refresh(booking)
    
    log_activity(db, current_user.id, f"Cancelled booking ID {booking_id}", "Booking", booking.id)
    return BookingResponse(
        id=booking.id,
        resource_id=booking.resource_id,
        resource_name=booking.resource.name if booking.resource else None,
        resource_tag=booking.resource.asset_tag if booking.resource else None,
        booked_by=booking.booked_by,
        booked_by_name=booking.user.name if booking.user else None,
        start_time=booking.start_time,
        end_time=booking.end_time,
        status=booking.status
    )
