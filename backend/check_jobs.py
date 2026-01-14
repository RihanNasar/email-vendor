"""Quick diagnostic script to check what jobs exist and their fields"""
import sys
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models.models import ClearanceJob
from app.config import settings

# Create database connection
engine = create_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine)
db = SessionLocal()

try:
    # Get all jobs
    all_jobs = db.query(ClearanceJob).order_by(ClearanceJob.created_at.desc()).limit(20).all()
    
    print("\n" + "="*80)
    print("ALL JOBS (most recent 20):")
    print("="*80)
    for job in all_jobs:
        print(f"\nJob #{job.id}:")
        print(f"  Subject: {job.subject}")
        print(f"  Transport Mode: {job.transport_mode}")
        print(f"  Customs Status: {job.customs_status}")
        print(f"  Required Docs: {job.required_documents}")
        print(f"  Custom Category: {getattr(job, 'custom_category', 'N/A')}")
        print(f"  Status: {job.status}")
        print(f"  Created: {job.created_at}")
        
        # Determine job type
        is_freight = job.transport_mode is not None
        is_clearance = job.customs_status is not None or job.required_documents is not None
        
        job_types = []
        if is_freight:
            job_types.append("freight")
        if is_clearance:
            job_types.append("clearance")
        if not job_types:
            job_types.append("neither")
            
        print(f"  Would show in filters: {', '.join(job_types)}")
    
    print("\n" + "="*80)
    print("CLEARANCE FILTER TEST (customs_status OR required_documents):")
    print("="*80)
    from sqlalchemy import or_
    clearance_jobs = db.query(ClearanceJob).filter(
        or_(
            ClearanceJob.customs_status.isnot(None),
            ClearanceJob.required_documents.isnot(None)
        )
    ).order_by(ClearanceJob.created_at.desc()).all()
    
    print(f"\nFound {len(clearance_jobs)} clearance jobs:")
    for job in clearance_jobs:
        print(f"  Job #{job.id}: {job.subject} (customs_status={job.customs_status})")
    
    print("\n" + "="*80)
    print("FREIGHT FILTER TEST (transport_mode):")
    print("="*80)
    freight_jobs = db.query(ClearanceJob).filter(
        ClearanceJob.transport_mode.isnot(None)
    ).order_by(ClearanceJob.created_at.desc()).all()
    
    print(f"\nFound {len(freight_jobs)} freight jobs:")
    for job in freight_jobs:
        print(f"  Job #{job.id}: {job.subject} (transport_mode={job.transport_mode})")
    
finally:
    db.close()
