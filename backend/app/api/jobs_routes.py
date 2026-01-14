"""
Freight Forwarding & Customs Clearance Jobs API Routes
New primary endpoints for managing clearance jobs
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime

from app.models.database import get_db
from app.models.schemas import (
    ClearanceJobResponse,
    ClearanceJobCreate,
    JobStatusEnum
)
from app.models.models import (
    ClearanceJob,
    JobStatus,
    Email,
    Vendor
)
from app.services.email_service import EmailService

router = APIRouter(prefix="/jobs", tags=["Clearance Jobs"])


def get_email_service(db: Session = Depends(get_db)) -> EmailService:
    """Dependency for Email service"""
    return EmailService(db)


@router.get("/", response_model=List[ClearanceJobResponse])
async def get_clearance_jobs(
    status: Optional[str] = None,
    vendor_id: Optional[int] = None,
    transport_mode: Optional[str] = None,
    customs_status: Optional[str] = None,
    job_type: Optional[str] = Query(None, description="Filter by job type: 'freight', 'clearance', or 'all'"),
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db)
):
    """
    Get all clearance jobs with optional filters.
    Supports filtering by status, vendor, transport mode, customs status, and job type.
    
    Job type filtering:
    - 'freight': Jobs with transport_mode (freight forwarding)
    - 'clearance': Jobs with customs_status or required_documents (customs clearance)
    - 'all' or None: All jobs
    """
    query = db.query(ClearanceJob)
    
    if status:
        try:
            status_enum = JobStatus[status.upper()]
            query = query.filter(ClearanceJob.status == status_enum)
        except KeyError:
            raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
    
    if vendor_id:
        query = query.filter(ClearanceJob.vendor_id == vendor_id)
    
    if transport_mode:
        query = query.filter(ClearanceJob.transport_mode == transport_mode)
    
    if customs_status:
        query = query.filter(ClearanceJob.customs_status == customs_status)
    
    # Filter by job type
    if job_type == 'freight':
        # Freight forwarding jobs: have transport_mode
        query = query.filter(ClearanceJob.transport_mode.isnot(None))
    elif job_type == 'clearance':
        # Customs clearance jobs: have customs_status or required_documents
        from sqlalchemy import or_
        query = query.filter(
            or_(
                ClearanceJob.customs_status.isnot(None),
                ClearanceJob.required_documents.isnot(None)
            )
        )
    # 'all' or None: no additional filtering
    
    jobs = query.order_by(ClearanceJob.created_at.desc()).offset(offset).limit(limit).all()
    return jobs


@router.post("/", response_model=ClearanceJobResponse)
async def create_clearance_job(
    job_data: ClearanceJobCreate,
    email_service: EmailService = Depends(get_email_service),
    db: Session = Depends(get_db)
):
    """
    Create a clearance job manually.
    If a job already exists for the email, UPDATE it instead of creating a new one.
    """
    # Check if job already exists for this email
    existing_job = db.query(ClearanceJob).filter(
        ClearanceJob.email_id == job_data.email_id
    ).first()

    # Prepare data
    extracted_data = job_data.model_dump(exclude={'email_id'})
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
            raise HTTPException(status_code=500, detail=f"Failed to update job: {str(e)}")

    # CREATE NEW
    email = db.query(Email).filter(Email.id == job_data.email_id).first()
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
        raise HTTPException(status_code=500, detail=f"Failed to create job: {str(e)}")


@router.get("/{job_id}", response_model=ClearanceJobResponse)
async def get_clearance_job(
    job_id: int,
    db: Session = Depends(get_db)
):
    """Get a specific clearance job by ID"""
    job = db.query(ClearanceJob).filter(ClearanceJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Clearance job not found")
    return job


@router.put("/{job_id}", response_model=ClearanceJobResponse)
async def update_clearance_job(
    job_id: int,
    job_data: ClearanceJobCreate,
    email_service: EmailService = Depends(get_email_service),
    db: Session = Depends(get_db)
):
    """Update a clearance job's information"""
    job = db.query(ClearanceJob).filter(ClearanceJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Clearance job not found")
    
    try:
        # Extract data
        extracted_data = job_data.model_dump(exclude={'email_id'})
        
        # Update using service method
        email_service._update_existing_job(job, {"extracted_info": extracted_data})
        
        db.refresh(job)
        return job
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update job: {str(e)}")


@router.post("/{job_id}/assign", response_model=ClearanceJobResponse)
async def assign_job_to_vendor(
    job_id: int,
    vendor_id: int,
    email_service: EmailService = Depends(get_email_service),
    db: Session = Depends(get_db)
):
    """Assign a clearance job to a vendor and send notification"""
    job = db.query(ClearanceJob).filter(ClearanceJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Clearance job not found")
    
    # Validate that this is a freight job (not a clearance-only job)
    if not job.transport_mode:
        raise HTTPException(
            status_code=400, 
            detail="Only freight jobs can be assigned to vendors. Clearance jobs cannot be assigned."
        )
    
    vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    
    try:
        # Assign vendor
        job.vendor_id = vendor_id
        job.vendor_notified_at = datetime.utcnow()
        job.updated_at = datetime.utcnow()
        
        # Send notification email to vendor
        email = db.query(Email).filter(Email.id == job.email_id).first()
        if email and vendor.email:
            from app.services.smtp_service import smtp_service
            
            notification_subject = f"New Freight Forwarding Request: {job.subject}"
            notification_body = f"""
Dear {vendor.name},

You have been assigned a new freight forwarding/customs clearance request.

Job Details:
- Job ID: {job.id}
- Client: {email.sender_name} ({email.sender_email})
- Cargo: {job.cargo_description or 'N/A'}
- Transport Mode: {job.transport_mode or 'N/A'}
- Incoterm: {job.incoterm or 'N/A'}
- Origin: {job.sender_city}, {job.sender_country}
- Destination: {job.recipient_city}, {job.recipient_country}

Please review and provide a quote at your earliest convenience.

Best regards,
Freight Operations Team
"""
            
            smtp_service.send_email(
                to_email=vendor.email,
                subject=notification_subject,
                body=notification_body
            )
        
        db.commit()
        db.refresh(job)
        return job
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to assign vendor: {str(e)}")


@router.put("/{job_id}/status", response_model=ClearanceJobResponse)
async def update_job_status(
    job_id: int,
    status: str,
    db: Session = Depends(get_db)
):
    """Update the status of a clearance job"""
    job = db.query(ClearanceJob).filter(ClearanceJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Clearance job not found")
    
    try:
        # Validate and convert status
        status_enum = JobStatus[status.upper()]
        
        # Update status
        job.status = status_enum
        job.updated_at = datetime.utcnow()
        
        # Update completion timestamp if completed
        if status_enum == JobStatus.DELIVERED and not job.completed_at:
            job.completed_at = datetime.utcnow()
        
        db.commit()
        db.refresh(job)
        return job
    except KeyError:
        raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to update status: {str(e)}")


@router.get("/incomplete/list", response_model=List[ClearanceJobResponse])
async def get_incomplete_jobs(
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """Get all incomplete clearance jobs (draft or pending documentation)"""
    jobs = db.query(ClearanceJob).filter(
        ClearanceJob.status.in_([JobStatus.DRAFT, JobStatus.DOCUMENTATION_PENDING])
    ).order_by(ClearanceJob.created_at.desc()).limit(limit).all()
    return jobs


@router.get("/complete/list", response_model=List[ClearanceJobResponse])
async def get_complete_jobs(
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """Get all completed/delivered clearance jobs"""
    jobs = db.query(ClearanceJob).filter(
        ClearanceJob.status == JobStatus.DELIVERED
    ).order_by(ClearanceJob.completed_at.desc()).limit(limit).all()
    return jobs
