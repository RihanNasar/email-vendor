from pydantic import BaseModel, EmailStr, Field, field_serializer
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


# ==========================================
# 1. ENUMS
# ==========================================

class EmailCategoryEnum(str, Enum):
    FREIGHT_QUOTE = "freight_quote"
    CUSTOMS_INQUIRY = "customs_inquiry"
    CLEARANCE_REQUEST = "clearance_request"
    DOCUMENTATION = "documentation"
    QUERY = "query"
    SPAM = "spam"
    OTHER = "other"


class JobStatusEnum(str, Enum):
    DRAFT = "draft"
    DOCUMENTATION_PENDING = "documentation_pending"
    SUBMITTED = "submitted"
    IN_TRANSIT = "in_transit"
    CUSTOMS_PROCESSING = "customs_processing"
    CUSTOMS_HOLD = "customs_hold"
    CLEARED = "cleared"
    RELEASED = "released"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"

# Legacy alias for backward compatibility
ShipmentStatusEnum = JobStatusEnum


class EmailStatusEnum(str, Enum):
    NEW = "new"
    PROCESSING = "processing"
    RESPONDED = "responded"
    COMPLETED = "completed"
    UNPROCESSED = "unprocessed"
    FAILED = "failed"
    IGNORED = "ignored"


class VendorTypeEnum(str, Enum):
    FREIGHT_FORWARDER = "freight_forwarder"
    CUSTOMS_BROKER = "customs_broker"
    LOGISTICS = "logistics"
    COURIER = "courier"
    WAREHOUSE = "warehouse"


# ==========================================
# 2. AI / LLM SPECIFIC MODELS
# ==========================================

class EmailClassification(BaseModel):
    """Schema for email classification results"""
    category: str = Field(description="The classification category: freight_quote, customs_inquiry, clearance_request, documentation, query, spam, other, or custom category name")
    is_freight_request: bool = Field(description="True ONLY if it is a request for freight forwarding or customs clearance services")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score between 0 and 1")
    reasoning: str = Field(description="Brief explanation of why this classification was chosen")
    
    # Legacy alias for backward compatibility
    @property
    def is_shipping_request(self):
        return self.is_freight_request


class ExtractedJobInfo(BaseModel):
    """Schema for extracted freight forwarding and customs clearance information - Used by AI Agent"""
    
    # Shipper / Origin
    sender_name: Optional[str] = Field(None, description="Name of the shipper/exporter")
    sender_address: Optional[str] = Field(None, description="Full origin address if available")
    sender_city: Optional[str] = Field(None, description="Origin City/Port (Map codes like IST to Istanbul)")
    sender_state: Optional[str] = Field(None, description="Origin State/Province")
    sender_zipcode: Optional[str] = Field(None, description="Origin Zip/Postal Code")
    sender_country: Optional[str] = Field(None, description="Origin Country")
    sender_phone: Optional[str] = Field(None, description="Shipper contact number")
    
    # Consignee / Destination
    recipient_name: Optional[str] = Field(None, description="Name of the consignee/importer")
    recipient_address: Optional[str] = Field(None, description="Full destination address if available")
    recipient_city: Optional[str] = Field(None, description="Destination City/Port (Map codes like RUH to Riyadh)")
    recipient_state: Optional[str] = Field(None, description="Destination State/Province")
    recipient_zipcode: Optional[str] = Field(None, description="Destination Zip/Postal Code")
    recipient_country: Optional[str] = Field(None, description="Destination Country")
    recipient_phone: Optional[str] = Field(None, description="Consignee contact number")
    
    # Cargo Details
    cargo_description: Optional[str] = Field(None, description="Commodity description (what is being shipped)")
    cargo_weight: Optional[str] = Field(None, description="Weight with units (e.g. 500kg, 2 tons)")
    cargo_dimensions: Optional[str] = Field(None, description="Dimensions with units (e.g. 10x10x10 cm, 2 pallets)")
    cargo_value: Optional[str] = Field(None, description="Declared value of goods for customs")
    
    # Freight Forwarding Details
    transport_mode: Optional[str] = Field(None, description="Mode of transport: Air, Sea, Road, Rail")
    service_type: Optional[str] = Field(None, description="Service level: FCL, LCL, Door-to-Door, Port-to-Port")
    incoterm: Optional[str] = Field(None, description="Incoterms: EXW, FOB, CIF, DDP, etc.")
    shipment_date: Optional[str] = Field(None, description="Cargo ready date / shipment date")
    estimated_arrival_date: Optional[str] = Field(None, description="Expected arrival date (ETA)")
    
    # Customs Clearance Details
    hs_code: Optional[str] = Field(None, description="Harmonized System tariff code (e.g., 1234.56.78)")
    customs_status: Optional[str] = Field(None, description="Customs status: pending, cleared, held")
    duties_paid: Optional[bool] = Field(None, description="Whether import duties are paid")
    required_documents: Optional[List[str]] = Field(None, description="Required documents: commercial invoice, packing list, COO, etc.")
    
    # Reference Numbers - for linking follow-up emails
    tracking_number: Optional[str] = Field(None, description="Tracking or AWB number")
    booking_number: Optional[str] = Field(None, description="Booking reference number")
    reference_number: Optional[str] = Field(None, description="General reference or order ID")
    bill_of_lading: Optional[str] = Field(None, description="Bill of lading number")
    
    # Legacy aliases for backward compatibility
    @property
    def package_description(self):
        return self.cargo_description
    
    @property
    def package_weight(self):
        return self.cargo_weight
    
    @property
    def package_dimensions(self):
        return self.cargo_dimensions
    
    @property
    def package_value(self):
        return self.cargo_value
    
    @property
    def pickup_date(self):
        return self.shipment_date
    
    @property
    def delivery_date(self):
        return self.estimated_arrival_date

# Legacy alias
ExtractedShipmentInfo = ExtractedJobInfo


class MissingInfoResponse(BaseModel):
    """Schema for missing information response"""
    missing_fields: List[str]
    message: str
    extracted_info: Dict[str, Any]


# ==========================================
# 3. API / DB MODELS
# ==========================================

class EmailBase(BaseModel):
    message_id: str
    sender_email: EmailStr
    subject: Optional[str] = None
    body: Optional[str] = None
    body_html: Optional[str] = None


class EmailCreate(EmailBase):
    thread_id: Optional[str] = None
    sender_name: Optional[str] = None
    received_at: datetime


# --- Schema for nested replies (Used inside EmailResponse) ---
class EmailReplySchema(BaseModel):
    id: int
    body: str
    sent_at: datetime
    response_type: Optional[str] = None  # e.g., 'manual_reply', 'missing_info', 'confirmation', etc.
    attachment_count: int = 0
    attachment_info: Optional[Dict[str, Any]] = None
    
    @field_serializer('id', when_used='json')
    def serialize_id(self, value: int) -> str:
        return str(value)
        
    @field_serializer('sent_at', when_used='json')
    def serialize_datetime(self, value: datetime) -> str:
        return value.isoformat()

    class Config:
        from_attributes = True


class EmailResponse(EmailBase):
    id: int
    category: EmailCategoryEnum
    custom_category: Optional[str] = None  # User-defined custom category
    is_freight_request: bool  # Renamed from is_shipping_request
    status: str
    created_at: datetime
    received_at: datetime
    sender_name: Optional[str] = None
    thread_id: Optional[str] = None
    confidence: float = 0.0
    missing_information: Optional[List[str]] = None
    extracted_data: Optional[Dict[str, Any]] = None
    job_id: Optional[int] = None  # Renamed from session_id
    attachment_count: int = 0  # Number of attachments
    attachment_info: Optional[Dict[str, Any]] = None  # Attachment metadata
    
    # --- The critical field for chat history ---
    responses: List[EmailReplySchema] = []
    
    # Legacy alias for backward compatibility
    @property
    def is_shipping_request(self):
        return self.is_freight_request
    
    @property
    def session_id(self):
        return self.job_id
    
    @field_serializer('id', 'job_id', when_used='json')
    def serialize_ids(self, value: Optional[int]) -> Optional[str]:
        return str(value) if value is not None else None
    
    @field_serializer('created_at', 'received_at', when_used='json')
    def serialize_datetime(self, value: datetime) -> str:
        return value.isoformat()
    
    class Config:
        from_attributes = True
        populate_by_name = True
        fields = {
            'sender_email': {'alias': 'senderEmail'},
            'sender_name': {'alias': 'sender'},
            'is_freight_request': {'alias': 'isFreightRequest'},
            'message_id': {'alias': 'outlookMessageId'},
            'created_at': {'alias': 'createdAt'},
            'received_at': {'alias': 'receivedAt'},
            'missing_information': {'alias': 'missingInformation'},
            'extracted_data': {'alias': 'extractedData'},
            'job_id': {'alias': 'jobId'}
        }


class ClearanceJobBase(BaseModel):
    # Email context
    subject: Optional[str] = None
    thread_id: Optional[str] = None
    
    # Shipper info
    sender_name: Optional[str] = None
    sender_address: Optional[str] = None
    sender_city: Optional[str] = None
    sender_state: Optional[str] = None
    sender_zipcode: Optional[str] = None
    sender_country: Optional[str] = None
    sender_phone: Optional[str] = None
    
    # Consignee info
    recipient_name: Optional[str] = None
    recipient_address: Optional[str] = None
    recipient_city: Optional[str] = None
    recipient_state: Optional[str] = None
    recipient_zipcode: Optional[str] = None
    recipient_country: Optional[str] = None
    recipient_phone: Optional[str] = None
    
    # Cargo details
    cargo_description: Optional[str] = None
    cargo_weight: Optional[str] = None
    cargo_dimensions: Optional[str] = None
    cargo_value: Optional[str] = None
    
    # Freight forwarding details
    transport_mode: Optional[str] = None  # Air, Sea, Road, Rail
    incoterm: Optional[str] = None  # EXW, FOB, CIF, DDP, etc.
    service_type: Optional[str] = None  # FCL, LCL, Door-to-Door, etc.
    shipment_date: Optional[datetime] = None
    estimated_arrival_date: Optional[datetime] = None
    
    # Customs details
    customs_status: Optional[str] = None
    duties_paid: Optional[bool] = None
    bond_required: Optional[bool] = None
    required_documents: Optional[List[str]] = None
    
    # Legacy aliases for backward compatibility
    @property
    def package_description(self):
        return self.cargo_description
    
    @property
    def package_weight(self):
        return self.cargo_weight
    
    @property
    def package_dimensions(self):
        return self.cargo_dimensions
    
    @property
    def package_value(self):
        return self.cargo_value
    
    @property
    def pickup_date(self):
        return self.shipment_date
    
    @property
    def delivery_date(self):
        return self.estimated_arrival_date


class ClearanceJobCreate(ClearanceJobBase):
    email_id: int


class ClearanceJobResponse(ClearanceJobBase):
    id: int
    email_id: int
    vendor_id: Optional[int] = None
    vendor_notified_at: Optional[datetime] = None
    vendor_replied_at: Optional[datetime] = None
    vendor_reply_message_id: Optional[str] = None
    vendor_reply_content: Optional[str] = None
    missing_info_updated_at: Optional[datetime] = None
    status: JobStatusEnum
    missing_fields: List[str]
    extracted_data: Dict[str, Any]
    created_at: datetime
    updated_at: datetime
    
    # Additional fields for frontend compatibility
    sender_email: Optional[str] = None
    recipient_email: Optional[str] = None
    estimated_cost: Optional[float] = None
    notes: Optional[str] = None
    assigned_vendor: Optional[Dict[str, Any]] = None
    
    @field_serializer('id', 'email_id', 'vendor_id', when_used='json')
    def serialize_ids(self, value: Optional[int]) -> Optional[str]:
        return str(value) if value is not None else None
    
    @field_serializer('created_at', 'updated_at', 'shipment_date', 'estimated_arrival_date', 'vendor_notified_at', 'vendor_replied_at', 'missing_info_updated_at', when_used='json')
    def serialize_datetime(self, value: Optional[datetime]) -> Optional[str]:
        return value.isoformat() if value else None
    
    class Config:
        from_attributes = True
        populate_by_name = True
        fields = {
            'id': {'alias': 'jobId'},
            'email_id': {'alias': 'emailId'},
            'vendor_id': {'alias': 'assignedVendorId'},
            'sender_name': {'alias': 'shipperName'},
            'sender_email': {'alias': 'shipperEmail'},
            'recipient_name': {'alias': 'consigneeName'},
            'recipient_email': {'alias': 'consigneeEmail'},
            'cargo_description': {'alias': 'cargoDescription'},
            'cargo_weight': {'alias': 'cargoWeight'},
            'cargo_dimensions': {'alias': 'cargoDimensions'},
            'cargo_value': {'alias': 'cargoValue'},
            'transport_mode': {'alias': 'transportMode'},
            'incoterm': {'alias': 'incoterm'},
            'service_type': {'alias': 'serviceType'},
            'shipment_date': {'alias': 'shipmentDate'},
            'estimated_arrival_date': {'alias': 'estimatedArrival'},
            'customs_status': {'alias': 'customsStatus'},
            'estimated_cost': {'alias': 'estimatedCost'},
            'assigned_vendor': {'alias': 'assignedVendor'},
            'created_at': {'alias': 'createdAt'},
            'updated_at': {'alias': 'updatedAt'}
        }


# Legacy aliases for backward compatibility during migration
ShipmentSessionBase = ClearanceJobBase
ShipmentSessionCreate = ClearanceJobCreate
ShipmentSessionResponse = ClearanceJobResponse


# ==========================================
# 4. VENDOR SCHEMAS
# ==========================================

class VendorBase(BaseModel):
    name: str
    email: EmailStr
    phone: Optional[str] = None
    company: Optional[str] = None
    vendor_type: VendorTypeEnum
    description: Optional[str] = None
    address: Optional[str] = None
    rating: Optional[int] = Field(None, ge=1, le=5)
    active: bool = True


class VendorCreate(VendorBase):
    pass


class VendorUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    vendor_type: Optional[VendorTypeEnum] = None
    description: Optional[str] = None
    address: Optional[str] = None
    rating: Optional[int] = Field(None, ge=1, le=5)
    active: Optional[bool] = None


class VendorResponse(VendorBase):
    id: int
    created_at: datetime
    updated_at: datetime
    
    @field_serializer('id', when_used='json')
    def serialize_id(self, value: int) -> str:
        return str(value)
    
    @field_serializer('created_at', 'updated_at', when_used='json')
    def serialize_datetime(self, value: datetime) -> str:
        return value.isoformat()
    
    class Config:
        from_attributes = True


# ==========================================
# 5. CONFIG SCHEMA
# ==========================================

class EmailConfigSchema(BaseModel):
    smtp_server: Optional[str] = None
    smtp_port: Optional[int] = None
    imap_server: Optional[str] = None
    imap_port: Optional[int] = None
    email_address: Optional[str] = None
    email_password: Optional[str] = None
    user_name: Optional[str] = None
    user_position: Optional[str] = None
    company_name: Optional[str] = None


# ==========================================
# 6. CUSTOM CATEGORIES SCHEMA
# ==========================================

class CustomCategoryBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=100, description="Category name")
    description: str = Field(..., min_length=10, description="Detailed description for AI classification")
    keywords: Optional[List[str]] = Field(None, description="Optional trigger words/phrases")
    color: Optional[str] = Field("#6366f1", description="Hex color code for UI display")


class CustomCategoryCreate(CustomCategoryBase):
    pass


class CustomCategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    description: Optional[str] = Field(None, min_length=10)
    keywords: Optional[List[str]] = None
    color: Optional[str] = None
    active: Optional[bool] = None


class CustomCategoryResponse(CustomCategoryBase):
    id: int
    active: bool
    created_at: datetime
    updated_at: datetime
    
    @field_serializer('id', when_used='json')
    def serialize_id(self, value: int) -> str:
        return str(value)
    
    @field_serializer('created_at', 'updated_at', when_used='json')
    def serialize_datetime(self, value: datetime) -> str:
        return value.isoformat()
    
    class Config:
        from_attributes = True


class CategorySimilarityCheck(BaseModel):
    """Response for duplicate/similarity checking"""
    is_similar: bool
    similar_to: Optional[List[str]] = None
    similarity_scores: Optional[Dict[str, Any]] = None  # Can be float or dict with detailed scores
    message: str


# ==========================================
# AI USAGE TRACKING SCHEMAS
# ==========================================

class AIUsageLogResponse(BaseModel):
    """Response model for AI usage log"""
    id: int
    operation_type: str
    model: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost: float
    email_id: Optional[int] = None
    job_id: Optional[int] = None  # Renamed from session_id
    timestamp: datetime
    
    # Legacy alias for backward compatibility
    @property
    def session_id(self):
        return self.job_id
    
    class Config:
        from_attributes = True


class UsageSummaryResponse(BaseModel):
    """Response model for usage summary"""
    total_tokens: int
    total_cost: float
    operation_count: int
    threshold: Dict[str, Any]


class UsageBreakdownResponse(BaseModel):
    """Response model for usage breakdown by operation"""
    breakdown: List[Dict[str, Any]]
    total_cost: float


class DailyUsageResponse(BaseModel):
    """Response model for daily usage statistics"""
    daily_usage: List[Dict[str, Any]]
    days: int