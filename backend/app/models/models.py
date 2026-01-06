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
    SHIPPING_REQUEST = "shipping_request"
    LOGISTICS_INQUIRY = "logistics_inquiry"
    QUERY = "query"
    SPAM = "spam"
    OTHER = "other"


class ShipmentStatus(str, enum.Enum):
    """Shipment session status"""
    INCOMPLETE = "incomplete"
    PENDING_INFO = "pending_info"
    COMPLETE = "complete"
    CREATED = "created"
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ASSIGNED = "assigned"
    CANCELLED = "cancelled"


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
    category = Column(SQLEnum(EmailCategory), default=EmailCategory.OTHER)
    custom_category = Column(String(100), nullable=True, index=True)  # For user-defined categories
    is_shipping_request = Column(Boolean, default=False)
    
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
    shipment_session = relationship("ShipmentSession", back_populates="email", uselist=False, lazy="selectin")
    
    # FIX 2: Use lazy="selectin" here too. This ensures 'responses' are fetched 
    # from the DB when the Email is queried, preventing them from vanishing in the API response.
    responses = relationship("EmailResponse", back_populates="email", lazy="selectin")

    # --- VITAL HELPER PROPERTY ---
    # This exposes 'session_id' to Pydantic schemas automatically
    @property
    def session_id(self):
        return self.shipment_session.id if self.shipment_session else None


class ShipmentSession(Base):
    """Model for tracking shipment request sessions"""
    __tablename__ = "shipment_sessions"
    
    id = Column(Integer, primary_key=True, index=True)
    email_id = Column(Integer, ForeignKey("emails.id"), unique=True, nullable=False)
    vendor_id = Column(Integer, ForeignKey("vendors.id"), nullable=True)
    
    # Contact Info
    sender_name = Column(String(255))
    sender_address = Column(Text)
    sender_city = Column(String(100))
    sender_state = Column(String(100))
    sender_zipcode = Column(String(20))
    sender_country = Column(String(100))
    sender_phone = Column(String(50))
    
    recipient_name = Column(String(255))
    recipient_address = Column(Text)
    recipient_city = Column(String(100))
    recipient_state = Column(String(100))
    recipient_zipcode = Column(String(20))
    recipient_country = Column(String(100))
    recipient_phone = Column(String(50))
    
    # Package details
    package_weight = Column(String(50))
    package_dimensions = Column(String(100))
    package_description = Column(Text)
    package_value = Column(String(50))
    
    # Service details
    service_type = Column(String(100))
    pickup_date = Column(DateTime)
    delivery_date = Column(DateTime)
    
    # Status and tracking
    status = Column(SQLEnum(ShipmentStatus), default=ShipmentStatus.INCOMPLETE)
    missing_fields = Column(JSON, default=list)
    extracted_data = Column(JSON, default=dict)

    # Thread tracking
    thread_id = Column(String(500), nullable=True, index=True)
    subject = Column(String(500), nullable=True, index=True)
    
    # Shipment reference tracking - for linking follow-up emails
    hs_code = Column(String(100), nullable=True, index=True)  # Harmonized System code
    tracking_number = Column(String(100), nullable=True, index=True)  # Tracking/AWB number
    booking_number = Column(String(100), nullable=True, index=True)  # Booking reference
    reference_number = Column(String(100), nullable=True, index=True)  # General reference ID
    bill_of_lading = Column(String(100), nullable=True, index=True)  # Bill of lading number
    
    # Vendor tracking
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
    email = relationship("Email", back_populates="shipment_session")
    vendor = relationship("Vendor", backref="shipment_sessions")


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
    operation_type = Column(String(100), nullable=False, index=True)  # e.g., "email_classification", "extraction"
    model = Column(String(50), nullable=False, index=True)  # e.g., "gpt-4", "gpt-4o-mini"
    input_tokens = Column(Integer, nullable=False)
    output_tokens = Column(Integer, nullable=False)
    total_tokens = Column(Integer, nullable=False)
    cost = Column(Float, nullable=False)  # Calculated cost in USD
    
    # Optional references
    email_id = Column(Integer, ForeignKey("emails.id"), nullable=True)
    session_id = Column(Integer, ForeignKey("shipment_sessions.id"), nullable=True)
    
    # Additional metadata (JSON)
    extra_metadata = Column(JSON, nullable=True)
    
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    
    # Relationships
    email = relationship("Email", backref="ai_usage_logs", foreign_keys=[email_id])
    session = relationship("ShipmentSession", backref="ai_usage_logs", foreign_keys=[session_id])