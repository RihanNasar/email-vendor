from typing import TypedDict, List, Dict, Any, Optional
from datetime import datetime


class EmailAgentState(TypedDict):
    """State object for the email processing agent"""
    # Email information
    email_id: Optional[int]
    message_id: str
    thread_id: Optional[str]
    sender_email: str
    sender_name: Optional[str]
    subject: str
    body: str
    received_at: datetime
    
    # Context & Metadata
    thread_context: List[Dict[str, Any]]  # Holds previous emails in the thread
    is_forwarded: bool                    # Helps agent know to look for original sender
    is_reply: bool                        # Helps context understanding
    
    # Personal/Company Information for signatures
    user_name: Optional[str]              # Name of the person/company representative
    user_position: Optional[str]          # Job title/position
    company_name: Optional[str]           # Company name
    
    # Classification results
    is_freight_request: bool              # Renamed from is_shipping_request
    category: str
    classification_confidence: float
    classification_reasoning: str
    
    # Extracted freight forwarding and customs clearance information
    extracted_info: Dict[str, Any]
    
    # Validation results
    is_complete: bool
    missing_fields: List[str]
    
    # Response information
    should_respond: bool
    response_message: Optional[str]
    response_sent: bool
    
    # Processing metadata
    current_step: str
    errors: List[str]
    agent_logs: List[Dict[str, Any]]
        # Attachment data
    attachment_data: Optional[Dict[str, Any]]  # Processed attachment information
        # Legacy alias for backward compatibility
    is_shipping_request: bool  # Maps to is_freight_request