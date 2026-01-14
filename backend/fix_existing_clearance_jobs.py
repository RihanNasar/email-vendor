"""
Fix existing clearance jobs that don't have customs_status set.
This script ensures all clearance-type jobs show up when filtering by job_type=clearance.
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models.models import ClearanceJob, Email, EmailCategory
from app.config import settings

# Create engine and session
engine = create_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine)
db = SessionLocal()

try:
    # Find all jobs that:
    # 1. Don't have transport_mode (not freight forwarding)
    # 2. Don't have customs_status (missing the field we need for filtering)
    jobs_to_fix = db.query(ClearanceJob).filter(
        ClearanceJob.transport_mode.is_(None),
        ClearanceJob.customs_status.is_(None)
    ).all()
    
    print(f"Found {len(jobs_to_fix)} jobs to fix")
    
    for job in jobs_to_fix:
        # Get the email to check category
        email = db.query(Email).filter(Email.id == job.email_id).first()
        
        if email:
            # Check if this is a clearance/customs email or has custom category
            is_clearance = (
                email.category in [EmailCategory.CUSTOMS_INQUIRY, EmailCategory.CLEARANCE_REQUEST] or
                email.custom_category is not None
            )
            
            if is_clearance:
                job.customs_status = 'pending'
                reason = f"category={email.category.value}" if email.category in [EmailCategory.CUSTOMS_INQUIRY, EmailCategory.CLEARANCE_REQUEST] else f"custom_category={email.custom_category}"
                print(f"✓ Fixed Job #{job.id}: Set customs_status='pending' ({reason})")
            else:
                print(f"⊘ Skipped Job #{job.id}: Not a clearance job (category={email.category.value})")
        else:
            print(f"⚠ Warning: Job #{job.id} has no email record")
    
    db.commit()
    print(f"\n✅ Successfully fixed {len([j for j in jobs_to_fix if j.customs_status])} jobs")
    
except Exception as e:
    print(f"❌ Error: {e}")
    db.rollback()
finally:
    db.close()
