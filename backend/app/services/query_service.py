from sqlalchemy.orm import Session
from datetime import datetime
from typing import Optional

from app.models.models import Email, EmailStatus, EmailCategory, EmailResponse
from app.services.smtp_service import smtp_service
from app.config import settings


class QueryService:
    """Service for handling general queries (non-shipment requests)"""
    
    def __init__(self, db: Session):
        self.db = db
        self.email_service = smtp_service

    def process_query(self, email: Email) -> bool:
        """
        Process a general query/enquiry email.
        
        Action: 
        1. Classify as LOGISTICS_INQUIRY.
        2. Send a polite acknowledgement that enquiry will be reviewed manually.
        3. Set status to COMPLETED (as auto-acknowledgement was sent).
        """
        print(f"[QUERY SERVICE] Email #{email.id} identified as Query/Enquiry. Sending acknowledgement.", flush=True)
        
        try:
            # 1. Ensure Category is correct
            email.category = EmailCategory.LOGISTICS_INQUIRY
            
            # 2. Send auto-acknowledgement for enquiry
            self._send_enquiry_acknowledgement(email)
            
            # 3. Set Status to COMPLETED (acknowledgement sent, awaiting manual follow-up)
            email.status = EmailStatus.COMPLETED
            email.processed_at = datetime.utcnow()
            
            self.db.commit()
            
            print(f"[QUERY SERVICE] Email #{email.id} acknowledged. Awaiting manual follow-up.", flush=True)
            return True

        except Exception as e:
            print(f"[QUERY SERVICE ERROR] Failed to update query status for email #{email.id}: {str(e)}", flush=True)
            self.db.rollback()
            return False
    
    def _send_enquiry_acknowledgement(self, email: Email) -> Optional[EmailResponse]:
        """Send acknowledgement for general enquiries (rate requests, service info, etc.)"""
        
        # Check if credentials are configured
        if not settings.email_address or not settings.email_password:
            print("[QUERY SERVICE] Cannot send acknowledgement: Email credentials not configured.", flush=True)
            return None
        
        # Check if we already sent acknowledgement
        existing_response = self.db.query(EmailResponse).filter(
            EmailResponse.email_id == email.id,
            EmailResponse.response_type == "query_acknowledgement"
        ).first()
        
        if existing_response:
            print(f"[QUERY SERVICE] Already sent acknowledgement to email #{email.id}, skipping", flush=True)
            return existing_response
        
        # Get sender name or use generic greeting
        sender_name = email.sender_name.split()[0] if email.sender_name else "there"
        
        # Create acknowledgement message
        message = f"""Dear {sender_name},

Thank you for your enquiry regarding freight forwarding services.

We have received your request and our team is currently reviewing the details. A dedicated representative will reach out to you shortly with the requested information, including:

• Available shipping options (Air/Sea freight)
• Indicative rates and transit times
• Required documentation and customs procedures
• Any special considerations for your shipment

We appreciate your interest in our services and will respond to your enquiry within 24-48 hours.

If you have any urgent questions, please feel free to reply to this email.

Best regards,
{settings.company_name if settings.company_name else 'Freight Forwarding Team'}"""

        try:
            # Build References header for threading
            # CRITICAL: The first message ID in References should be the thread root
            if email.thread_id:
                # Get all emails in thread
                thread_emails = self.db.query(Email).filter(
                    Email.thread_id == email.thread_id
                ).order_by(Email.received_at.asc()).all()
                
                # The thread_id IS the root message ID, ensure it's first
                message_ids = [email.thread_id]
                
                # Add other message IDs (excluding duplicates)
                for e in thread_emails:
                    if e.message_id and e.message_id != email.thread_id:
                        message_ids.append(e.message_id)
                
                # Add current email's message_id last
                if email.message_id and email.message_id not in message_ids:
                    message_ids.append(email.message_id)
                
                references_header = ' '.join(message_ids)
            else:
                # Single email thread - just use its message_id
                references_header = email.message_id
            
            print(f"[QUERY SERVICE] References header: {references_header}", flush=True)
            
            # Convert to HTML
            from app.utils.email_formatter import text_to_html
            html_message = text_to_html(message, company_name=settings.company_name)
            
            # Send reply with proper threading
            sent_message_id = self.email_service.send_reply(
                to_email=email.sender_email,
                subject=f"Re: {email.subject}",
                body=html_message,
                html=True,
                plain_text=message,
                in_reply_to=email.message_id,
                references=references_header
            )
            
            if sent_message_id:
                response = EmailResponse(
                    email_id=email.id,
                    response_message_id=sent_message_id,
                    subject=f"Re: {email.subject}",
                    body=message,
                    response_type="query_acknowledgement",
                    missing_fields_requested=[]
                )
                
                self.db.add(response)
                self.db.commit()
                self.db.refresh(response)
                
                print(f"[QUERY SERVICE] Acknowledgement sent to {email.sender_email}", flush=True)
                return response
        
        except Exception as e:
            print(f"[QUERY SERVICE] Failed to send acknowledgement: {e}", flush=True)
            import traceback
            traceback.print_exc()
        
        return None