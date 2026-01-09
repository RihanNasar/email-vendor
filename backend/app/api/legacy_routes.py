"""
Legacy Sessions & Shipments API Routes
Maintains backward compatibility by redirecting to new jobs endpoints
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime

from app.models.database import get_db
from app.models.schemas import (
    ShipmentSessionResponse,
    ShipmentSessionCreate,
    ShipmentStatusEnum
)
from app.models.models import (
    ShipmentSession,
    ClearanceJob,
    ShipmentStatus,
    JobStatus,
    Email
)
from app.services.email_service import EmailService

sessions_router = APIRouter(prefix="/sessions", tags=["Sessions (Legacy)"])
shipments_router = APIRouter(prefix="/shipments", tags=["Shipments (Legacy)"])


def get_email_service(db: Session = Depends(get_db)) -> EmailService:
    """Dependency for Email service"""
    return EmailService(db)


# ==========================================
# SESSIONS ROUTES (Legacy)
# ==========================================

@sessions_router.get("/", response_model=List[ShipmentSessionResponse])
async def get_sessions(
    status: Optional[str] = None,
    vendor_id: Optional[int] = None,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db)
):
    """
    [LEGACY] Get all shipment sessions.
    This endpoint redirects to clearance jobs internally.
    """
    query = db.query(ClearanceJob)
    
    if status:
        # Map legacy status to new status
        status_mapping = {
            "INCOMPLETE": JobStatus.DRAFT,
            "COMPLETE": JobStatus.DELIVERED,
            "PENDING": JobStatus.DOCUMENTATION_PENDING,
        }
        job_status = status_mapping.get(status.upper(), JobStatus.DRAFT)
        query = query.filter(ClearanceJob.status == job_status)
    
    if vendor_id:
        query = query.filter(ClearanceJob.vendor_id == vendor_id)
    
    jobs = query.order_by(ClearanceJob.created_at.desc()).offset(offset).limit(limit).all()
    return jobs


@sessions_router.post("/", response_model=ShipmentSessionResponse)
async def create_session_manual(
    session_data: ShipmentSessionCreate,
    email_service: EmailService = Depends(get_email_service),
    db: Session = Depends(get_db)
):
    """
    [LEGACY] Create a shipment session manually.
    Internally creates a ClearanceJob.
    """
    # Check if job already exists
    existing_job = db.query(ClearanceJob).filter(
        ClearanceJob.email_id == session_data.email_id
    ).first()

    # Prepare data (handle both package and cargo fields)
    extracted_data = session_data.model_dump(exclude={'email_id'})
    
    # Map package fields to cargo fields if needed
    if 'package_description' in extracted_data and 'cargo_description' not in extracted_data:
        extracted_data['cargo_description'] = extracted_data.get('package_description')
    if 'package_weight' in extracted_data and 'cargo_weight' not in extracted_data:
        extracted_data['cargo_weight'] = extracted_data.get('package_weight')
    if 'package_dimensions' in extracted_data and 'cargo_dimensions' not in extracted_data:
        extracted_data['cargo_dimensions'] = extracted_data.get('package_dimensions')
    if 'package_value' in extracted_data and 'cargo_value' not in extracted_data:
        extracted_data['cargo_value'] = extracted_data.get('package_value')
    
    required = ['sender_name', 'cargo_description']
    missing = [field for field in required if not extracted_data.get(field)]
    is_complete = len(missing) == 0

    if existing_job:
        # UPDATE EXISTING
        try:
            email_service._update_existing_job(existing_job, {"extracted_info": extracted_data})
            
            if is_complete:
                existing_job.status = JobStatus.COMPLETE
                existing_job.completed_at = datetime.utcnow()
                db.commit()
                
            db.refresh(existing_job)
            return existing_job
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to update session: {str(e)}")

    # CREATE NEW
    email = db.query(Email).filter(Email.id == session_data.email_id).first()
    if not email:
        raise HTTPException(status_code=404, detail="Original email not found")

    try:
        job = email_service.create_clearance_job(
            email=email,
            extracted_info=extracted_data,
            missing_fields=missing,
            is_complete=is_complete
        )
        return job
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create session: {str(e)}")


@sessions_router.get("/{session_id}", response_model=ShipmentSessionResponse)
async def get_session(
    session_id: int,
    db: Session = Depends(get_db)
):
    """[LEGACY] Get a specific session by ID"""
    job = db.query(ClearanceJob).filter(ClearanceJob.id == session_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Session not found")
    return job


@sessions_router.put("/{session_id}", response_model=ShipmentSessionResponse)
async def update_session(
    session_id: int,
    session_data: ShipmentSessionCreate,
    email_service: EmailService = Depends(get_email_service),
    db: Session = Depends(get_db)
):
    """[LEGACY] Update a session"""
    job = db.query(ClearanceJob).filter(ClearanceJob.id == session_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Session not found")
    
    try:
        extracted_data = session_data.model_dump(exclude={'email_id'})
        
        # Map package fields to cargo fields
        if 'package_description' in extracted_data:
            extracted_data['cargo_description'] = extracted_data.get('package_description')
        if 'package_weight' in extracted_data:
            extracted_data['cargo_weight'] = extracted_data.get('package_weight')
        
        email_service._update_existing_job(job, {"extracted_info": extracted_data})
        
        db.refresh(job)
        return job
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update session: {str(e)}")


@sessions_router.post("/{session_id}/assign", response_model=ShipmentSessionResponse)
async def assign_session_to_vendor(
    session_id: int,
    vendor_id: int,
    email_service: EmailService = Depends(get_email_service),
    db: Session = Depends(get_db)
):
    """[LEGACY] Assign a session to a vendor"""
    from app.api.jobs_routes import assign_job_to_vendor
    return await assign_job_to_vendor(session_id, vendor_id, email_service, db)


@sessions_router.put("/{session_id}/status", response_model=ShipmentSessionResponse)
async def update_session_status(
    session_id: int,
    status: str,
    db: Session = Depends(get_db)
):
    """[LEGACY] Update session status"""
    job = db.query(ClearanceJob).filter(ClearanceJob.id == session_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Map legacy status to new status
    status_mapping = {
        "INCOMPLETE": "DRAFT",
        "COMPLETE": "DELIVERED",
        "PENDING": "DOCUMENTATION_PENDING",
    }
    
    mapped_status = status_mapping.get(status.upper(), status.upper())
    
    from app.api.jobs_routes import update_job_status
    return await update_job_status(session_id, mapped_status, db)


# ==========================================
# SHIPMENTS ROUTES (Legacy)
# ==========================================

@shipments_router.get("", response_model=List[ShipmentSessionResponse])
async def get_shipments(
    status: Optional[str] = None,
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """[LEGACY] Get all shipments - redirects to jobs"""
    return await get_sessions(status, None, limit, 0, db)


@shipments_router.get("/{shipment_id}", response_model=ShipmentSessionResponse)
async def get_shipment(
    shipment_id: int,
    db: Session = Depends(get_db)
):
    """[LEGACY] Get a specific shipment by ID"""
    return await get_session(shipment_id, db)


@shipments_router.get("/incomplete/list", response_model=List[ShipmentSessionResponse])
async def get_incomplete_shipments(
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """[LEGACY] Get incomplete shipments"""
    jobs = db.query(ClearanceJob).filter(
        ClearanceJob.status.in_([JobStatus.DRAFT, JobStatus.DOCUMENTATION_PENDING])
    ).order_by(ClearanceJob.created_at.desc()).limit(limit).all()
    return jobs


@shipments_router.get("/complete/list", response_model=List[ShipmentSessionResponse])
async def get_complete_shipments(
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """[LEGACY] Get complete shipments"""
    jobs = db.query(ClearanceJob).filter(
        ClearanceJob.status == JobStatus.DELIVERED
    ).order_by(ClearanceJob.completed_at.desc()).limit(limit).all()
    return jobs
