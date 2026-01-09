from sqlalchemy import Column, Integer, String, DateTime, Text, JSON, Enum as SQLEnum, ForeignKey, Boolean, Float
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
from app.models.database import Base


class EmailStatus(str, enum.Enum):
    """Email processing status"""
    UNPROCESSED = "unprocessed"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    IGNORED = "ignored"


class EmailCategory(str, enum.Enum):
    """Email category classification"""
    FREIGHT_QUOTE = "freight_quote"
    CUSTOMS_INQUIRY = "customs_inquiry"
    CLEARANCE_REQUEST = "clearance_request"
    DOCUMENTATION = "documentation"
    QUERY = "query"
    SPAM = "spam"
    OTHER = "other"
    
    # Legacy values for backward compatibility
    SHIPPING_REQUEST = "freight_quote"  # Map old to new
    LOGISTICS_INQUIRY = "query"  # Map old to new


class JobStatus(str, enum.Enum):
    """Clearance job status - tracking freight forwarding and customs clearance workflows"""
    DRAFT = "draft"
    INCOMPLETE = "draft"  # Alias for backward compatibility
    DOCUMENTATION_PENDING = "documentation_pending"
    SUBMITTED = "submitted"
    IN_TRANSIT = "in_transit"
    CUSTOMS_PROCESSING = "customs_processing"
    CUSTOMS_HOLD = "customs_hold"
    CLEARED = "cleared"
    RELEASED = "released"
    DELIVERED = "delivered"
    COMPLETE = "delivered"  # Alias for backward compatibility
    CANCELLED = "cancelled"


# Legacy alias for backward compatibility during migration
ShipmentStatus = JobStatus


class Email(Base):
    """Model for storing processed emails"""
    __tablename__ = "emails"
    
    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(String(255), unique=True, index=True, nullable=False)
    thread_id = Column(String(255), index=True)
    
    # Metadata
    is_forwarded = Column(Boolean, default=False)
    is_reply = Column(Boolean, default=False)
    
    # Email content
    sender_email = Column(String(255), nullable=False, index=True)
    sender_name = Column(String(255))
    subject = Column(Text)
    body = Column(Text)  # Plain text version
    body_html = Column(Text, nullable=True)  # HTML version
    
    # Attachments
    attachment_count = Column(Integer, default=0)  # Number of attachments
    attachment_info = Column(JSON, nullable=True)  # Store attachment metadata as JSON
    
    # Classification
    category = Column(SQLEnum(EmailCategory, values_callable=lambda x: [e.value for e in x]), default=EmailCategory.OTHER)
    custom_category = Column(String(100), nullable=True, index=True)  # For user-defined categories
    is_freight_request = Column(Boolean, default=False)  # Renamed from is_shipping_request
    
    # Processing
    status = Column(SQLEnum(EmailStatus), default=EmailStatus.UNPROCESSED)
    processed_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)
    
    # Timestamps
    received_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    # FIX 1: Use lazy="selectin" to ensure data is loaded for Pydantic
    clearance_job = relationship("ClearanceJob", back_populates="email", uselist=False, lazy="selectin")
    
    # Legacy alias for backward compatibility
    @property
    def shipment_session(self):
        return self.clearance_job
    
    # FIX 2: Use lazy="selectin" here too. This ensures 'responses' are fetched 
    # from the DB when the Email is queried, preventing them from vanishing in the API response.
    responses = relationship("EmailResponse", back_populates="email", lazy="selectin")

    # --- VITAL HELPER PROPERTIES ---
    @property
    def job_id(self):
        return self.clearance_job.id if self.clearance_job else None
    
    # Legacy alias for backward compatibility during migration
    @property
    def session_id(self):
        return self.job_id


class ClearanceJob(Base):
    """Model for tracking freight forwarding and customs clearance jobs"""
    __tablename__ = "clearance_jobs"
    
    id = Column(Integer, primary_key=True, index=True)
    email_id = Column(Integer, ForeignKey("emails.id"), unique=True, nullable=False)
    vendor_id = Column(Integer, ForeignKey("vendors.id"), nullable=True)
    
    # Shipper Info (Origin)
    sender_name = Column(String(255))  # Shipper name
    sender_address = Column(Text)
    sender_city = Column(String(100))
    sender_state = Column(String(100))
    sender_zipcode = Column(String(20))
    sender_country = Column(String(100))
    sender_phone = Column(String(50))
    
    # Consignee Info (Destination)
    recipient_name = Column(String(255))  # Consignee name
    recipient_address = Column(Text)
    recipient_city = Column(String(100))
    recipient_state = Column(String(100))
    recipient_zipcode = Column(String(20))
    recipient_country = Column(String(100))
    recipient_phone = Column(String(50))
    
    # Cargo details (renamed from package)
    cargo_description = Column(Text)  # Commodity description
    cargo_weight = Column(String(50))
    cargo_dimensions = Column(String(100))
    cargo_value = Column(String(50))
    
    # Freight forwarding specific fields
    transport_mode = Column(String(50))  # Air, Sea, Road, Rail
    incoterm = Column(String(20))  # EXW, FOB, CIF, DDP, etc.
    service_type = Column(String(100))  # FCL, LCL, Door-to-Door, Port-to-Port
    shipment_date = Column(DateTime)  # Cargo ready date (was: pickup_date)
    estimated_arrival_date = Column(DateTime)  # ETA (was: delivery_date)
    
    # Customs clearance specific fields
    customs_status = Column(String(50))  # pending, in_progress, cleared, held
    duties_paid = Column(Boolean, default=False)
    bond_required = Column(Boolean, default=False)
    required_documents = Column(JSON, default=list)  # List of required documents
    
    # Reference tracking - for linking follow-up emails
    hs_code = Column(String(100), nullable=True, index=True)  # Harmonized System code
    tracking_number = Column(String(100), nullable=True, index=True)  # Tracking/AWB number
    booking_number = Column(String(100), nullable=True, index=True)  # Booking reference
    reference_number = Column(String(100), nullable=True, index=True)  # General reference ID
    bill_of_lading = Column(String(100), nullable=True, index=True)  # Bill of lading number
    
    # Job status and tracking
    status = Column(
        SQLEnum(JobStatus, values_callable=lambda x: [e.value for e in x]),
        default=JobStatus.DRAFT
    )
    missing_fields = Column(JSON, default=list)
    extracted_data = Column(JSON, default=dict)
    
    # Thread tracking
    thread_id = Column(String(500), nullable=True, index=True)
    subject = Column(String(500), nullable=True, index=True)
    
    # Vendor tracking (broker/forwarder communication)
    vendor_notified_at = Column(DateTime, nullable=True)
    vendor_replied_at = Column(DateTime, nullable=True)
    vendor_reply_message_id = Column(String(255), nullable=True)
    vendor_reply_content = Column(Text, nullable=True)
    
    # Missing info tracking
    missing_info_updated_at = Column(DateTime, nullable=True)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    
    # Relationships
    email = relationship("Email", back_populates="clearance_job")
    vendor = relationship("Vendor", backref="clearance_jobs")


# Legacy alias for backward compatibility during migration
ShipmentSession = ClearanceJob


class EmailResponse(Base):
    """Model for tracking automated/manual email responses (DB Table for Replies)"""
    __tablename__ = "email_responses"
    
    id = Column(Integer, primary_key=True, index=True)
    email_id = Column(Integer, ForeignKey("emails.id"), nullable=False)
    
    # Response details
    response_message_id = Column(String(255), unique=True)
    subject = Column(Text)
    body = Column(Text)
    
    # Response type
    response_type = Column(String(50))  # e.g., missing_info, confirmation, query_response, manual_reply
    missing_fields_requested = Column(JSON, default=list)
    
    # Attachments
    attachment_count = Column(Integer, default=0)
    attachment_info = Column(JSON, nullable=True)
    
    # Status
    sent_at = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    email = relationship("Email", back_populates="responses")


class AgentLog(Base):
    """Model for logging agent actions"""
    __tablename__ = "agent_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    email_id = Column(Integer, ForeignKey("emails.id"), nullable=True)
    
    # Agent details
    agent_step = Column(String(100))
    input_data = Column(JSON)
    output_data = Column(JSON)
    decision = Column(Text)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    execution_time = Column(Integer)


class Vendor(Base):
    """Model for storing vendor information"""
    __tablename__ = "vendors"
    
    id = Column(Integer, primary_key=True, index=True)
    
    name = Column(String(255), nullable=False, index=True)
    email = Column(String(255), nullable=False, unique=True, index=True)
    phone = Column(String(50))
    company = Column(String(255), index=True)
    address = Column(Text)
    
    vendor_type = Column(String(50), index=True)
    rating = Column(Integer)
    description = Column(Text)
    active = Column(Boolean, default=True, index=True)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# ==========================================
# NEW: SYSTEM CONFIGURATION TABLE
# ==========================================
class SystemConfig(Base):
    """
    Model for storing system-wide configuration (SMTP, IMAP, etc.)
    Designed as a key-value store where 'value' holds the JSON config object.
    """
    __tablename__ = "system_config"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(50), unique=True, index=True, nullable=False) # e.g., "email_config"
    value = Column(JSON, nullable=False) # Stores the full config JSON object
    

# ==========================================
# CUSTOM CATEGORIES TABLE
# ==========================================
class CustomCategory(Base):
    """
    Model for user-defined custom email categories.
    Users can create up to 5 custom categories with descriptions for AI classification.
    """
    __tablename__ = "custom_categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, index=True, nullable=False)
    description = Column(Text, nullable=False)
    keywords = Column(JSON, nullable=True)  # Optional list of trigger words
    color = Column(String(20), default="#6366f1")  # Hex color for UI display
    active = Column(Boolean, default=True, index=True)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# ==========================================
# AI USAGE TRACKING
# ==========================================
class AIUsageLog(Base):
    """
    Model for tracking AI API usage and costs.
    Records every GPT API call for monitoring and billing.
    """
    __tablename__ = "ai_usage_logs"

    id = Column(Integer, primary_key=True, index=True)
    operation_type = Column(String(100), nullable=False, index=True)  # e.g., "email_classification", "job_extraction"
    model = Column(String(50), nullable=False, index=True)  # e.g., "gpt-4", "gpt-4o-mini"
    input_tokens = Column(Integer, nullable=False)
    output_tokens = Column(Integer, nullable=False)
    total_tokens = Column(Integer, nullable=False)
    cost = Column(Float, nullable=False)  # Calculated cost in USD
    
    # Optional references
    email_id = Column(Integer, ForeignKey("emails.id"), nullable=True)
    session_id = Column(Integer, ForeignKey("clearance_jobs.id"), nullable=True)
    
    # Additional metadata (JSON)
    extra_metadata = Column(JSON, nullable=True)
    
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    
    # Relationships
    email = relationship("Email", backref="ai_usage_logs", foreign_keys=[email_id])
    session = relationship("ClearanceJob", backref="ai_usage_logs", foreign_keys=[session_id])
    
    # Alias for clarity (session_id refers to clearance job)
    @property
    def job_id(self):
        return self.session_id
    
    @job_id.setter
    def job_id(self, value):
        self.session_id = value
    
    @property
    def job(self):
        return self.session