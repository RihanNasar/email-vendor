# import os
import smtplib
import imaplib
import json
import base64
import io
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Body, Query, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, selectinload
from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel
from sqlalchemy import text
from app.models.database import engine # Import engine for DB test
# Correct imports for your structure
from app.models.database import get_db
from app.config import settings  # Import global settings for runtime updates
from app.models.schemas import (
    EmailResponse,
    ClearanceJobResponse,
    ClearanceJobCreate,
    JobStatusEnum,
    ShipmentSessionResponse,  # Legacy
    ShipmentSessionCreate,  # Legacy
    ShipmentStatusEnum,  # Legacy
    VendorResponse,
    VendorCreate,
    VendorUpdate,
    EmailConfigSchema,  # Imported from schemas.py
    CustomCategoryResponse,
    CustomCategoryCreate,
    CustomCategoryUpdate,
    CategorySimilarityCheck
)
from app.models.models import (
    JobStatus,
    ShipmentStatus,  # Legacy
    Email, 
    ClearanceJob,
    ShipmentSession,  # Legacy
    Vendor, 
    EmailCategory,
    SystemConfig, # Imported from models.py
    EmailResponse as DbEmailResponse
)
from app.services.smtp_service import smtp_service
from app.services.email_service import EmailService
from app.services.category_service import CategoryService
import os
router = APIRouter()

# ==========================================
# 1. HELPER MODELS
# ==========================================

class EmailReplyRequest(BaseModel):
    content: str
    cc: Optional[List[str]] = None
    bcc: Optional[List[str]] = None

class EmailReplyWithAttachmentsRequest(BaseModel):
    content: str
    attachments: Optional[List[Dict[str, str]]] = None  # List of {filename, data_base64, content_type}
    cc: Optional[List[str]] = None
    bcc: Optional[List[str]] = None

class SessionStatusUpdate(BaseModel):
    status: str

# ==========================================
# 2. HELPER FUNCTIONS
# ==========================================

def get_email_service(db: Session = Depends(get_db)) -> EmailService:
    """Dependency for Email service"""
    return EmailService(db)

def get_category_service(db: Session = Depends(get_db)) -> CategoryService:
    """Dependency for Category service"""
    return CategoryService(db)

def _update_env_file(config: Dict[str, str]):
    """Helper to update .env file for local development persistence"""
    # --- SAFETY CHECK FOR DOCKER ---
    # In production/Docker, we cannot rely on writing files. 
    # We skip this step to prevent permission errors, relying on the DB instead.
    if os.getenv("APP_ENV") == "production":
        print("[CONFIG] Production detected. Skipping .env file update (Database used).")
        return
    # -------------------------------

    env_path = ".env"
    if not os.path.exists(env_path):
        return

    # Read current lines
    with open(env_path, "r") as f:
        lines = f.readlines()

    new_lines = []
    updated_keys = set()

    for line in lines:
        key_match = False
        for key, value in config.items():
            if line.strip().startswith(f"{key}="):
                new_lines.append(f"{key}={value}\n")
                updated_keys.add(key)
                key_match = True
                break
        if not key_match:
            new_lines.append(line)

    # Add missing keys
    for key, value in config.items():
        if key not in updated_keys:
            new_lines.append(f"{key}={value}\n")

    # Write back
    with open(env_path, "w") as f:
        f.writelines(new_lines)

def _generate_vendor_notification(session: ShipmentSession, vendor: Vendor) -> str:
    """Generate a casual, human-like notification email for vendor"""
    
    # Build the message casually
    vendor_name = vendor.name.split()[0] if vendor.name else 'there'
    message = f"Hey {vendor_name},\n\n"
    message += f"Just wanted to give you a heads up - we've got a new shipment booking (#{session.id}) that needs your attention.\n\n"
    
    message += "Here's what we're working with:\n\n"
    
    # Add shipment details in a casual way
    if session.package_description:
        message += f"Package: {session.package_description}\n"
    
    if session.sender_name and session.sender_city:
        message += f"Pickup: {session.sender_city}"
        if session.sender_state:
            message += f", {session.sender_state}"
        message += f" ({session.sender_name})\n"
    
    if session.recipient_name and session.recipient_city:
        message += f"Delivery: {session.recipient_city}"
        if session.recipient_state:
            message += f", {session.recipient_state}"
        message += f" ({session.recipient_name})\n"
    
    if session.package_weight:
        message += f"Weight: {session.package_weight}\n"
    
    if session.package_dimensions:
        message += f"Dimensions: {session.package_dimensions}\n"
    
    if session.service_type:
        message += f"Service: {session.service_type}\n"
    
    if session.pickup_date:
        message += f"Pickup Date: {session.pickup_date}\n"

    if session.delivery_date:
        message += f"Delivery Date: {session.delivery_date}\n"
    
    message += f"\n"
    
    # Closing
    message += "Can you take a look and let us know if you can handle this one? "
    message += "Just hit reply or give us a call if you need any more details.\n\n"
    message += "Thanks!\n"
    
    return message


# ==========================================
# 3. EMAIL ENDPOINTS
# ==========================================

@router.post("/emails/check", response_model=dict)
async def check_emails(
    background_tasks: BackgroundTasks,
    max_emails: int = 50,
    email_service: EmailService = Depends(get_email_service)
):
    """
    Check for new unread emails and process them
    """
    try:
        # Process emails in background
        background_tasks.add_task(email_service.process_new_emails, max_emails)
        
        return {
            "status": "processing",
            "message": f"Email check initiated. Processing up to {max_emails} emails."
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/emails/process")
async def process_emails(
    background_tasks: BackgroundTasks,
    email_service: EmailService = Depends(get_email_service)
):
    """Process new emails (Alias for check_emails)"""
    try:
        background_tasks.add_task(email_service.process_new_emails, 50)
        return {
            "status": "processing",
            "message": "Email processing initiated"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/emails/", response_model=List[EmailResponse])
async def get_emails(
    category: Optional[str] = Query(None, description="Filter by category: freight_quote, customs_inquiry, shipping_request, query, spam, or custom category name"),
    is_shipping_request: Optional[bool] = None,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db)
):
    """Get all emails with optional filters"""
    email_service = EmailService(db)
    
    # Use the service method with category support
    emails = email_service.get_all_emails(
        category=category,
        skip=offset,
        limit=limit
    )
    
    return emails


@router.get("/emails/{email_id}", response_model=EmailResponse)
async def get_email(
    email_id: int,
    email_service: EmailService = Depends(get_email_service)
):
    """Get email by ID"""
    email = email_service.get_email_by_id(email_id)
    
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")
    
    return email


@router.get("/emails/{email_id}/attachments/{filename:path}")
async def get_attachment(
    email_id: int,
    filename: str,
    db: Session = Depends(get_db)
):
    """Get attachment file for preview or download"""
    import time
    from urllib.parse import unquote
    start_time = time.time()
    
    # Ensure filename is properly decoded
    filename = unquote(filename)
    
    print(f"[ATTACHMENT] Request for email_id={email_id}, filename={filename}", flush=True)
    
    email = db.query(Email).filter(Email.id == email_id).first()
    
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")
    
    print(f"[ATTACHMENT] Found email with message_id={email.message_id}", flush=True)
    
    # Get the message from IMAP to retrieve attachment
    from app.services.smtp_service import SMTPService
    from app.config import settings
    
    try:
        smtp_service = SMTPService()
        
        # Connect to IMAP and fetch the message
        if not smtp_service.connect_imap():
            raise HTTPException(status_code=500, detail="Failed to connect to email server")
        
        print(f"[ATTACHMENT] Connected to IMAP", flush=True)
        
        # Since message_id might not be the actual Message-ID header, 
        # search by subject and sender
        smtp_service.imap_connection.select('INBOX')
        
        # Search by subject and sender (more reliable for this database)
        from_email = email.sender_email.split('@')[0]  # Get username part
        search_criteria = f'FROM "{from_email}" SUBJECT "{email.subject}"'
        print(f"[ATTACHMENT] Searching with criteria: {search_criteria}", flush=True)
        
        status, messages = smtp_service.imap_connection.search(None, search_criteria)
        
        print(f"[ATTACHMENT] Search status={status}, found {len(messages[0].split()) if messages[0] else 0} messages", flush=True)
        
        if status != 'OK' or not messages[0]:
            # Fallback: search all messages
            print(f"[ATTACHMENT] Fallback to ALL search", flush=True)
            status, messages = smtp_service.imap_connection.search(None, 'ALL')
            if status != 'OK':
                raise HTTPException(status_code=500, detail="Failed to search messages")
        
        # Find the message with matching subject and sender
        import email as email_lib
        from email.utils import parsedate_to_datetime
        message_ids = messages[0].split()
        print(f"[ATTACHMENT] Searching through {len(message_ids)} messages", flush=True)
        
        for idx, msg_id in enumerate(message_ids):
            try:
                status, msg_data = smtp_service.imap_connection.fetch(msg_id, '(RFC822)')
                if status != 'OK' or not msg_data or not msg_data[0]:
                    continue
                    
                email_message = email_lib.message_from_bytes(msg_data[0][1])
                msg_subject = email_message.get('Subject', '').strip()
                msg_from = email_message.get('From', '').strip()
                
                # Match by subject and sender
                if email.subject in msg_subject and email.sender_email.split('@')[0] in msg_from:
                    print(f"[ATTACHMENT] Found matching message at index {idx}", flush=True)
                    # Found the message, extract attachment
                    for part in email_message.walk():
                        part_filename = part.get_filename()
                        
                        if part_filename:
                            # Decode filename if needed
                            from email.header import decode_header
                            decoded = decode_header(part_filename)
                            if decoded and decoded[0][0]:
                                if isinstance(decoded[0][0], bytes):
                                    part_filename = decoded[0][0].decode(decoded[0][1] or 'utf-8')
                                else:
                                    part_filename = decoded[0][0]
                            
                            print(f"[ATTACHMENT] Found attachment: '{part_filename}' (comparing with '{filename}')", flush=True)
                            
                            # More flexible filename matching (case-insensitive, strip whitespace)
                            if part_filename.strip().lower() == filename.strip().lower():
                                # Found the attachment
                                attachment_data = part.get_payload(decode=True)
                                content_type = part.get_content_type()
                                
                                print(f"[ATTACHMENT] Matched! Size: {len(attachment_data)} bytes, type: {content_type}", flush=True)
                                print(f"[ATTACHMENT] Total time: {time.time() - start_time:.2f}s", flush=True)
                                
                                smtp_service.disconnect_imap()
                                
                                return StreamingResponse(
                                    io.BytesIO(attachment_data),
                                    media_type=content_type,
                                    headers={
                                        'Content-Disposition': f'inline; filename="{filename}"'
                                    }
                                )
            except Exception as e:
                print(f"[ATTACHMENT] Error processing message {msg_id}: {e}", flush=True)
                continue
        
        smtp_service.disconnect_imap()
        print(f"[ATTACHMENT] Attachment not found after searching {len(message_ids)} messages", flush=True)
        raise HTTPException(status_code=404, detail="Attachment not found")
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"[ATTACHMENT ERROR] {e}", flush=True)
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to retrieve attachment: {str(e)}")


@router.get("/emails/{email_id}/inline/{content_id:path}")
async def get_inline_image(
    email_id: int,
    content_id: str,
    db: Session = Depends(get_db)
):
    """
    Serve inline image by Content-ID for email rendering.
    Used to resolve cid: references in HTML email bodies.
    Example: src="cid:image001.png@01DC8957" -> /api/v1/emails/123/inline/image001.png@01DC8957
    """
    import time
    from urllib.parse import unquote
    start_time = time.time()
    
    # Ensure content_id is properly decoded
    content_id = unquote(content_id)
    
    print(f"[INLINE IMAGE] Request for email_id={email_id}, content_id={content_id}", flush=True)
    
    email = db.query(Email).filter(Email.id == email_id).first()
    
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")
    
    print(f"[INLINE IMAGE] Found email with message_id={email.message_id}", flush=True)
    
    # Get the message from IMAP to retrieve inline image
    from app.services.smtp_service import SMTPService
    from app.config import settings
    
    try:
        smtp_service = SMTPService()
        
        # Connect to IMAP and fetch the message
        if not smtp_service.connect_imap():
            raise HTTPException(status_code=500, detail="Failed to connect to email server")
        
        print(f"[INLINE IMAGE] Connected to IMAP", flush=True)
        
        # Search by subject and sender
        smtp_service.imap_connection.select('INBOX')
        from_email = email.sender_email.split('@')[0]
        search_criteria = f'FROM "{from_email}" SUBJECT "{email.subject}"'
        print(f"[INLINE IMAGE] Searching with criteria: {search_criteria}", flush=True)
        
        status, messages = smtp_service.imap_connection.search(None, search_criteria)
        
        if status != 'OK' or not messages[0]:
            print(f"[INLINE IMAGE] Fallback to ALL search", flush=True)
            status, messages = smtp_service.imap_connection.search(None, 'ALL')
            if status != 'OK':
                raise HTTPException(status_code=500, detail="Failed to search messages")
        
        import email as email_lib
        message_ids = messages[0].split()
        print(f"[INLINE IMAGE] Searching through {len(message_ids)} messages for CID: {content_id}", flush=True)
        
        for idx, msg_id in enumerate(message_ids):
            try:
                status, msg_data = smtp_service.imap_connection.fetch(msg_id, '(RFC822)')
                if status != 'OK' or not msg_data or not msg_data[0]:
                    continue
                    
                email_message = email_lib.message_from_bytes(msg_data[0][1])
                msg_subject = email_message.get('Subject', '').strip()
                msg_from = email_message.get('From', '').strip()
                
                # Match by subject and sender
                if email.subject in msg_subject and email.sender_email.split('@')[0] in msg_from:
                    print(f"[INLINE IMAGE] Found matching message at index {idx}", flush=True)
                    
                    # Search for the inline image by Content-ID
                    for part in email_message.walk():
                        part_content_id = part.get('Content-ID', '')
                        
                        # Clean Content-ID by removing angle brackets
                        if part_content_id:
                            part_content_id = part_content_id.strip('<>')
                        
                        if part_content_id and part_content_id == content_id:
                            # Found the inline image
                            image_data = part.get_payload(decode=True)
                            content_type = part.get_content_type()
                            
                            print(f"[INLINE IMAGE] Found! CID: {content_id}, Size: {len(image_data)} bytes, type: {content_type}", flush=True)
                            print(f"[INLINE IMAGE] Total time: {time.time() - start_time:.2f}s", flush=True)
                            
                            smtp_service.disconnect_imap()
                            
                            return StreamingResponse(
                                io.BytesIO(image_data),
                                media_type=content_type,
                                headers={
                                    'Content-Disposition': f'inline',
                                    'Cache-Control': 'public, max-age=86400'  # Cache for 24 hours
                                }
                            )
            except Exception as e:
                print(f"[INLINE IMAGE] Error processing message {msg_id}: {e}", flush=True)
                continue
        
        smtp_service.disconnect_imap()
        print(f"[INLINE IMAGE] Image not found after searching {len(message_ids)} messages", flush=True)
        raise HTTPException(status_code=404, detail="Inline image not found")
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"[INLINE IMAGE ERROR] {e}", flush=True)
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to retrieve inline image: {str(e)}")


@router.post("/emails/{email_id}/reply")
async def reply_to_email(
    email_id: int,
    reply_data: EmailReplyRequest,
    email_service: EmailService = Depends(get_email_service)
):
    """
    Manually reply to a specific email.
    """
    email = email_service.get_email_by_id(email_id)
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")
        
    try:
        # 1. Send the response using the service
        response = email_service.send_response_email(
            email=email,
            message=reply_data.content,
            response_type="manual_reply",
            cc=reply_data.cc,
            bcc=reply_data.bcc
        )
        
        if not response:
            raise HTTPException(status_code=500, detail="Failed to send email via SMTP")
            
        # 2. Force update status to 'completed'
        email.status = "completed"
        email.updated_at = datetime.utcnow()
        
        # 3. CRITICAL: Commit explicitly
        email_service.db.commit()
        
        # 4. Refresh to load relationships
        email_service.db.refresh(email)
        
        # 5. Return full updated email
        print(f"[DEBUG] Reply created. Email now has {len(email.responses)} responses", flush=True)
        
        return {
            "success": True,
            "messageId": response.response_message_id,
            "email": EmailResponse.model_validate(email)
        }
    except Exception as e:
        email_service.db.rollback()
        print(f"[ERROR] Failed to reply: {str(e)}", flush=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/emails/{email_id}/reply-with-attachments")
async def reply_to_email_with_attachments(
    email_id: int,
    content: str = Form(...),
    files: List[UploadFile] = File(default=[]),
    cc: Optional[str] = Form(None),
    bcc: Optional[str] = Form(None),
    email_service: EmailService = Depends(get_email_service)
):
    """
    Manually reply to a specific email with attachments.
    Supports multiple file uploads (PDF, Word, Excel, CSV, Images).
    CC and BCC are comma-separated email addresses.
    """
    email = email_service.get_email_by_id(email_id)
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")
    
    # Parse cc and bcc from comma-separated strings
    cc_list = [e.strip() for e in cc.split(',')] if cc else None
    bcc_list = [e.strip() for e in bcc.split(',')] if bcc else None
        
    try:
        # Process uploaded files
        attachments = []
        for file in files:
            # Read file content
            file_content = await file.read()
            
            # Validate file size (max 10MB per file)
            if len(file_content) > 10 * 1024 * 1024:
                raise HTTPException(status_code=400, detail=f"File {file.filename} exceeds 10MB limit")
            
            attachments.append({
                'filename': file.filename,
                'data': file_content,
                'content_type': file.content_type or 'application/octet-stream'
            })
            print(f"[API] Received attachment: {file.filename} ({len(file_content)} bytes)", flush=True)
        
        # Format the reply with HTML
        from app.utils.email_formatter import text_to_html, create_plain_text_fallback
        html_body = text_to_html(content)
        plain_text_body = create_plain_text_fallback(html_body)
        
        # Send the response using SMTP service with attachments
        message_id = smtp_service.send_reply_with_attachments(
            to_email=email.sender_email,
            subject=email.subject,
            body=html_body,
            attachments=attachments if attachments else None,
            html=True,
            plain_text=plain_text_body,
            in_reply_to=email.message_id,
            references=email.message_id,
            cc=cc_list,
            bcc=bcc_list
        )
        
        if not message_id:
            raise HTTPException(status_code=500, detail="Failed to send email via SMTP")
        
        # Create response record in database with attachment info
        response_obj = DbEmailResponse(
            email_id=email.id,
            response_message_id=message_id,
            response_type="manual_reply_with_attachments",
            body=content,
            attachment_count=len(attachments),
            attachment_info={
                'files': [{'filename': att['filename'], 'size': len(att['data']), 'content_type': att['content_type']} for att in attachments]
            },
            sent_at=datetime.utcnow()
        )
        email_service.db.add(response_obj)
        
        # Update email status
        email.status = "completed"
        email.updated_at = datetime.utcnow()
        
        email_service.db.commit()
        email_service.db.refresh(email)
        
        print(f"[DEBUG] Reply with {len(attachments)} attachment(s) sent. Email #{email.id} updated.", flush=True)
        
        return {
            "success": True,
            "messageId": message_id,
            "attachmentCount": len(attachments),
            "email": EmailResponse.model_validate(email)
        }
    except HTTPException:
        raise
    except Exception as e:
        email_service.db.rollback()
        print(f"[ERROR] Failed to reply with attachments: {str(e)}", flush=True)
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/emails/{email_id}/generate-reply")
async def generate_ai_reply(
    email_id: int,
    request_data: dict = Body(...),
    email_service: EmailService = Depends(get_email_service)
):
    """
    Generate an AI-powered contextual reply based on email thread history.
    Uses OpenAI GPT-4o to generate intelligent, context-aware responses.
    """
    from langchain_openai import ChatOpenAI
    from langchain_core.messages import SystemMessage, HumanMessage
    
    email = email_service.get_email_by_id(email_id)
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")
    
    try:
        # Get thread context from request
        thread_context = request_data.get('thread_context', [])
        
        # Build conversation history for AI
        conversation = "Email Thread History:\n\n"
        for msg in thread_context:
            sender = msg.get('sender', 'Unknown')
            body = msg.get('body', '')
            is_reply = msg.get('is_reply', False)
            
            if is_reply:
                conversation += f"[Our Reply] You: {body}\n\n"
            else:
                conversation += f"[Customer] {sender}: {body}\n\n"
        
        # Initialize OpenAI client
        if not settings.openai_api_key:
            raise HTTPException(status_code=500, detail="OpenAI API key not configured")
        
        llm = ChatOpenAI(
            model="gpt-4o-mini",
            temperature=0.7,
            api_key=settings.openai_api_key
        )
        
        # Get personal info from config
        user_name = settings.user_name or "Support Team"
        position = settings.user_position or "Customer Support"
        company = settings.company_name or "our company"
        
        # Generate reply using OpenAI GPT-4o
        system_prompt = f"""You are {user_name}, a {position} at {company}. You're helping customers with their logistics and shipping needs.

Your personality:
- Warm, friendly, and approachable - like talking to a helpful friend
- Casual but professional - use conversational language
- Sweet and caring - show genuine interest in helping
- Use emojis occasionally to add warmth (😊, 👍, 📦, ✨)
- Keep it brief and to the point
- Sign off with your name

Your approach:
- Greet warmly and acknowledge their request
- If they're asking about shipping, show enthusiasm about helping
- For pricing questions, let them know you'll get them a great quote soon
- Be encouraging and positive
- Make them feel valued and taken care of

Generate a casual, sweet reply that feels personal and caring."""

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"{conversation}\n\nPlease write a sweet, casual reply to help this customer. Make it warm and personal, like you're chatting with a friend who needs help with their shipment.")
        ]
        
        response = llm.invoke(messages)
        generated_text = response.content.strip()

        
        return {
            "success": True,
            "generated_reply": generated_text
        }
        
    except Exception as e:
        print(f"[ERROR] Failed to generate AI reply: {str(e)}", flush=True)
        raise HTTPException(status_code=500, detail=f"Failed to generate reply: {str(e)}")


@router.post("/emails/{email_id}/extract-shipment-info")
async def extract_shipment_info_from_thread(
    email_id: int,
    email_service: EmailService = Depends(get_email_service)
):
    """
    Extract shipment information from an email thread using AI.
    Reads the entire thread and extracts relevant shipment details.
    """
    from app.agents.nodes import InformationExtractionNode
    
    # Get the email with responses
    email = email_service.get_email_by_id(email_id)
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")
    
    # Build the thread context (combine all messages)
    thread_messages = []
    
    # Add original email
    thread_messages.append({
        "from": f"{email.sender_name or 'Unknown'} <{email.sender_email}>",
        "date": email.received_at.isoformat() if email.received_at else "",
        "body": email.body or ""
    })
    
    # Add all responses
    if email.responses:
        for response in email.responses:
            thread_messages.append({
                "from": "Support Team",
                "date": response.sent_at.isoformat() if response.sent_at else "",
                "body": response.body or ""
            })
    
    # Combine all messages into one context for AI
    combined_body = "\n\n--- MESSAGE THREAD ---\n\n"
    for i, msg in enumerate(thread_messages, 1):
        combined_body += f"Message {i}:\n"
        combined_body += f"From: {msg['from']}\n"
        combined_body += f"Date: {msg['date']}\n"
        combined_body += f"{msg['body']}\n"
        combined_body += "\n" + "="*50 + "\n\n"
    
    # Use the AI extraction node
    extractor = InformationExtractionNode()
    
    # Include attachment data if available
    attachment_data = None
    if email.attachment_info:
        try:
            attachment_data = {
                'processed_count': len(email.attachment_info) if isinstance(email.attachment_info, list) else 0,
                'individual_results': email.attachment_info if isinstance(email.attachment_info, list) else []
            }
        except Exception as e:
            print(f"[WARNING] Failed to parse attachment_info: {e}", flush=True)
    
    # Create state for extraction
    state = {
        'subject': email.subject or "No Subject",
        'sender_email': email.sender_email,
        'sender_name': email.sender_name or "Unknown",
        'body': combined_body,
        'received_at': email.received_at or datetime.utcnow(),
        'is_shipping_request': True,  # Force extraction
        'attachment_data': attachment_data,  # Include attachments
        'email_id': email_id
    }
    
    try:
        result = extractor(state)
        extracted_info = result.get('extracted_info', {})
        
        # Map cargo_description to package_description for frontend compatibility
        if 'cargo_description' in extracted_info and not extracted_info.get('package_description'):
            extracted_info['package_description'] = extracted_info['cargo_description']
        
        # Also check if only package_description exists (legacy)
        if 'package_description' in extracted_info and not extracted_info.get('cargo_description'):
            extracted_info['cargo_description'] = extracted_info['package_description']
        
        # Identify missing critical fields
        critical_fields = ['sender_name', 'package_description']
        missing_fields = [field for field in critical_fields if not extracted_info.get(field)]
        
        # Add helpful suggestions for missing fields
        suggestions = {}
        if 'package_description' in missing_fields:
            suggestions['package_description'] = "Please describe what is being shipped (commodity, quantity, special requirements)"
        if 'sender_name' in missing_fields:
            suggestions['sender_name'] = "Please provide the sender's full name"
        if not extracted_info.get('sender_city'):
            suggestions['sender_city'] = "Where is the package shipping from?"
        if not extracted_info.get('recipient_city'):
            suggestions['recipient_city'] = "Where is the package shipping to?"
        
        return {
            "success": True,
            "extracted_info": extracted_info,
            "missing_fields": missing_fields,
            "suggestions": suggestions,
            "is_complete": len(missing_fields) == 0
        }
        
    except Exception as e:
        print(f"[ERROR] Failed to extract shipment info: {str(e)}", flush=True)
        raise HTTPException(status_code=500, detail=f"Failed to extract information: {str(e)}")

# ==========================================
# 4. SHIPMENT / SESSION ENDPOINTS
# ==========================================

@router.get("/sessions/", response_model=List[ShipmentSessionResponse])
async def get_sessions(
    status: Optional[str] = None,
    vendor_id: Optional[int] = None,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db)
):
    """
    Get all shipment sessions with optional filters.
    Includes sorting by newest first.
    """
    query = db.query(ShipmentSession)
    
    if status:
        query = query.filter(ShipmentSession.status == status)
    if vendor_id:
        query = query.filter(ShipmentSession.vendor_id == vendor_id)
    
    # Sort Sessions descending
    sessions = query.order_by(ShipmentSession.created_at.desc()).offset(offset).limit(limit).all()
    return sessions


@router.post("/sessions/", response_model=ShipmentSessionResponse)
async def create_session_manual(
    session_data: ShipmentSessionCreate,
    email_service: EmailService = Depends(get_email_service),
    db: Session = Depends(get_db)
):
    """
    Create a shipment session manually (Convert Query to Shipment).
    If a session already exists for the email, UPDATE it instead of creating a new one.
    """
    # 1. Check if session already exists
    existing_session = db.query(ShipmentSession).filter(
        ShipmentSession.email_id == session_data.email_id
    ).first()

    # Prepare data
    extracted_data = session_data.model_dump(exclude={'email_id'})
    required = ['sender_name', 'package_description']
    missing = [field for field in required if not extracted_data.get(field)]
    is_complete = len(missing) == 0

    if existing_session:
        # UPDATE EXISTING
        try:
            # Use the service helper to update fields intelligently
            email_service._update_existing_shipment(existing_session, {"extracted_info": extracted_data})
            
            # Explicitly update status if complete
            if is_complete:
                existing_session.status = ShipmentStatus.COMPLETE
                existing_session.completed_at = datetime.utcnow()
                db.commit()
                
            db.refresh(existing_session)
            return existing_session
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to update session: {str(e)}")

    # CREATE NEW
    email = email_service.get_email_by_id(session_data.email_id)
    if not email:
        raise HTTPException(status_code=404, detail="Original email not found")

    try:
        session = email_service.create_shipment_session(
            email=email,
            extracted_info=extracted_data,
            missing_fields=missing,
            is_complete=is_complete
        )
        return session
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create session: {str(e)}")


@router.get("/sessions/{session_id}", response_model=ShipmentSessionResponse)
async def get_session(
    session_id: int, 
    db: Session = Depends(get_db)
):
    """Get session by ID"""
    session = db.query(ShipmentSession).filter(ShipmentSession.id == session_id).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    return session


@router.put("/sessions/{session_id}", response_model=ShipmentSessionResponse)
async def update_session(
    session_id: int,
    update_data: ShipmentSessionCreate,
    db: Session = Depends(get_db)
):
    """Update session details"""
    session = db.query(ShipmentSession).filter(ShipmentSession.id == session_id).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Update fields
    update_dict = update_data.dict(exclude_unset=True)
    for field, value in update_dict.items():
        if hasattr(session, field):
            setattr(session, field, value)
    
    session.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(session)
    return session


@router.post("/sessions/{session_id}/assign", response_model=ShipmentSessionResponse)
async def assign_vendor(
    session_id: int, 
    data: dict, 
    db: Session = Depends(get_db)
):
    """Assign vendor to session"""
    try:
        session = db.query(ShipmentSession).filter(ShipmentSession.id == session_id).first()
        
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        vendor_id = data.get("vendor_id")
        vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first()
        
        if not vendor:
            raise HTTPException(status_code=404, detail="Vendor not found")
        
        print(f"[VENDOR ASSIGNMENT] Assigning vendor {vendor.name} (email: {vendor.email}) to session #{session_id}", flush=True)
        
        session.vendor_id = vendor_id
        session.vendor_notified_at = datetime.utcnow()
        
        # Update status to indicate waiting for vendor
        if session.status == ShipmentStatus.INCOMPLETE:
             session.status = ShipmentStatus.PENDING_INFO 
             
        db.commit()
        db.refresh(session)
        
        # Send notification email to vendor
        if vendor.email:
            try:
                print(f"[VENDOR NOTIFICATION] Preparing email to: {vendor.email}", flush=True)
                email_body = _generate_vendor_notification(session, vendor)
                print(f"[VENDOR NOTIFICATION] Email body generated, sending...", flush=True)
                result = smtp_service.send_email(
                    to_email=vendor.email,
                    subject=f"New Shipment Assignment - {session.id}",
                    body=email_body
                )
                print(f"[VENDOR NOTIFICATION] Send result: {result}", flush=True)
            except Exception as e:
                print(f"[VENDOR NOTIFICATION] Error: {str(e)}", flush=True)
        else:
            print(f"[VENDOR NOTIFICATION] Vendor {vendor.name} has no email", flush=True)
        
        return session
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to assign vendor: {str(e)}")


@router.put("/sessions/{session_id}/status", response_model=ShipmentSessionResponse)
async def update_session_status(
    session_id: int, 
    status_update: SessionStatusUpdate, 
    db: Session = Depends(get_db)
):
    """Update session status"""
    session = db.query(ShipmentSession).filter(ShipmentSession.id == session_id).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    session.status = status_update.status
    db.commit()
    db.refresh(session)
    return session


# ==========================================
# 5. LEGACY / SPECIFIC LIST ENDPOINTS
# ==========================================

@router.get("/shipments", response_model=List[ShipmentSessionResponse])
async def list_shipments(
    status: Optional[ShipmentStatusEnum] = None,
    limit: int = 100,
    email_service: EmailService = Depends(get_email_service)
):
    """Legacy alias for /sessions/"""
    status_filter = ShipmentStatus(status.value) if status else None
    shipments = email_service.get_shipment_sessions(status=status_filter, limit=limit)
    return shipments


@router.get("/shipments/{shipment_id}", response_model=ShipmentSessionResponse)
async def get_shipment_legacy(
    shipment_id: int,
    email_service: EmailService = Depends(get_email_service)
):
    """Get shipment session by ID (Legacy alias)"""
    shipment = email_service.get_shipment_by_id(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail="Shipment not found")
    return shipment


@router.get("/shipments/incomplete/list", response_model=List[ShipmentSessionResponse])
async def list_incomplete_shipments(
    limit: int = 100,
    email_service: EmailService = Depends(get_email_service)
):
    """List all incomplete shipments"""
    shipments = email_service.get_shipment_sessions(
        status=ShipmentStatus.INCOMPLETE,
        limit=limit
    )
    return shipments


@router.get("/shipments/complete/list", response_model=List[ShipmentSessionResponse])
async def list_complete_shipments(
    limit: int = 100,
    email_service: EmailService = Depends(get_email_service)
):
    """List all complete shipments"""
    shipments = email_service.get_shipment_sessions(
        status=ShipmentStatus.COMPLETE,
        limit=limit
    )
    return shipments


# ==========================================
# 6. VENDOR ENDPOINTS
# ==========================================

@router.get("/vendors", response_model=List[VendorResponse])
async def get_vendors(
    vendor_type: Optional[str] = None,
    active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """Get all vendors with optional filters"""
    query = db.query(Vendor)
    
    if vendor_type:
        query = query.filter(Vendor.vendor_type == vendor_type)
    if active is not None:
        query = query.filter(Vendor.active == active)
    
    vendors = query.all()
    return vendors


@router.get("/vendors/search", response_model=List[VendorResponse])
async def search_vendors(
    query: str,
    vendor_type: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Search vendors"""
    search_query = db.query(Vendor).filter(
        (Vendor.name.ilike(f"%{query}%")) |
        (Vendor.email.ilike(f"%{query}%")) |
        (Vendor.company.ilike(f"%{query}%"))
    )
    
    if vendor_type:
        search_query = search_query.filter(Vendor.vendor_type == vendor_type)
    
    vendors = search_query.all()
    return vendors


@router.get("/vendors/{vendor_id}", response_model=VendorResponse)
async def get_vendor(vendor_id: int, db: Session = Depends(get_db)):
    """Get vendor by ID"""
    vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    return vendor


@router.post("/vendors", response_model=VendorResponse)
async def create_vendor(vendor_data: VendorCreate, db: Session = Depends(get_db)):
    """Create a new vendor"""
    vendor = Vendor(**vendor_data.model_dump())
    db.add(vendor)
    db.commit()
    db.refresh(vendor)
    return vendor


@router.put("/vendors/{vendor_id}", response_model=VendorResponse)
async def update_vendor(vendor_id: int, vendor_data: VendorUpdate, db: Session = Depends(get_db)):
    """Update a vendor"""
    vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    
    for key, value in vendor_data.model_dump(exclude_unset=True).items():
        setattr(vendor, key, value)
    
    db.commit()
    db.refresh(vendor)
    return vendor


@router.delete("/vendors/{vendor_id}")
async def delete_vendor(vendor_id: int, db: Session = Depends(get_db)):
    """Delete a vendor"""
    vendor = db.query(Vendor).filter(Vendor.id == vendor_id).first()
    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")
    
    db.delete(vendor)
    db.commit()
    return {"status": "success", "message": "Vendor deleted"}


# ==========================================
# 7. SYSTEM / DASHBOARD ENDPOINTS
# ==========================================

@router.get("/outlook/authenticate")
async def authenticate_email():
    """Authenticate with email service (Legacy)"""
    try:
        success = smtp_service.authenticate()
        if success:
            return {"status": "success", "message": "Email authentication successful"}
        else:
            raise HTTPException(status_code=500, detail="Authentication failed")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/dashboard/stats")
async def get_dashboard_stats(db: Session = Depends(get_db)):
    """Get dashboard statistics"""
    total_emails = db.query(Email).count()
    
    shipping_requests = 0
    try:
        shipping_requests = db.query(Email).filter(Email.category == EmailCategory.SHIPPING_REQUEST).count()
    except:
        pass
    
    # Count queries (logistics inquiries) separately
    queries = 0
    try:
        queries = db.query(Email).filter(Email.category == EmailCategory.LOGISTICS_INQUIRY).count()
    except:
        pass
        
    total_shipments = db.query(ShipmentSession).count()
    complete_shipments = db.query(ShipmentSession).filter(ShipmentSession.status == ShipmentStatus.COMPLETE).count()
    incomplete_shipments = db.query(ShipmentSession).filter(ShipmentSession.status != ShipmentStatus.COMPLETE).count()
    vendor_replied_sessions = db.query(ShipmentSession).filter(ShipmentSession.vendor_replied_at.isnot(None)).count()

    return {
        "total_emails": total_emails,
        "shipping_requests": shipping_requests,
        "queries": queries,
        "total_shipments": total_shipments,
        "complete_shipments": complete_shipments,
        "incomplete_shipments": incomplete_shipments,
        "vendor_replied_sessions": vendor_replied_sessions
    }


@router.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "Email Vendor Agent"}


# ==========================================
# AI USAGE TRACKING ENDPOINTS
# ==========================================

@router.get("/usage/summary")
async def get_usage_summary(
    start_date: Optional[str] = Query(None, description="Start date (ISO format)"),
    end_date: Optional[str] = Query(None, description="End date (ISO format)"),
    db: Session = Depends(get_db)
):
    """
    Get AI usage summary with total tokens, cost, and operations.
    Optional date range filtering.
    """
    from app.services.ai_usage_service import AIUsageTracker
    from datetime import datetime
    
    tracker = AIUsageTracker(db)
    
    # Parse dates if provided
    start = datetime.fromisoformat(start_date) if start_date else None
    end = datetime.fromisoformat(end_date) if end_date else None
    
    summary = tracker.get_total_usage(start_date=start, end_date=end)
    
    # Also get current month threshold status
    threshold_status = tracker.get_usage_threshold_status()
    
    return {
        **summary,
        "threshold": threshold_status
    }


@router.get("/usage/breakdown")
async def get_usage_breakdown(
    start_date: Optional[str] = Query(None, description="Start date (ISO format)"),
    end_date: Optional[str] = Query(None, description="End date (ISO format)"),
    db: Session = Depends(get_db)
):
    """
    Get AI usage breakdown by operation type.
    Shows which features are consuming the most credits.
    """
    from app.services.ai_usage_service import AIUsageTracker
    from datetime import datetime
    
    tracker = AIUsageTracker(db)
    
    # Parse dates if provided
    start = datetime.fromisoformat(start_date) if start_date else None
    end = datetime.fromisoformat(end_date) if end_date else None
    
    breakdown = tracker.get_usage_by_operation(start_date=start, end_date=end)
    
    # Calculate total for percentages
    total_cost = sum(item['total_cost'] for item in breakdown)
    
    # Add percentage to each item
    for item in breakdown:
        item['percentage'] = round((item['total_cost'] / total_cost * 100), 1) if total_cost > 0 else 0
    
    return {
        "breakdown": breakdown,
        "total_cost": total_cost
    }


@router.get("/usage/daily")
async def get_daily_usage(
    days: int = Query(30, description="Number of days to retrieve", ge=1, le=365),
    db: Session = Depends(get_db)
):
    """
    Get daily usage statistics for the last N days.
    Useful for charting trends.
    """
    from app.services.ai_usage_service import AIUsageTracker
    
    tracker = AIUsageTracker(db)
    daily_usage = tracker.get_daily_usage(days=days)
    
    return {
        "daily_usage": daily_usage,
        "days": days
    }


@router.get("/usage/recent")
async def get_recent_usage(
    limit: int = Query(20, description="Number of recent logs to retrieve", ge=1, le=100),
    db: Session = Depends(get_db)
):
    """
    Get recent AI usage logs with details.
    Shows the most recent API calls.
    """
    from app.services.ai_usage_service import AIUsageTracker
    from app.models.models import AIUsageLog
    
    tracker = AIUsageTracker(db)
    logs = tracker.get_recent_logs(limit=limit)
    
    return {
        "logs": [
            {
                "id": log.id,
                "operation_type": log.operation_type,
                "model": log.model,
                "input_tokens": log.input_tokens,
                "output_tokens": log.output_tokens,
                "total_tokens": log.total_tokens,
                "cost": log.cost,
                "email_id": log.email_id,
                "session_id": log.session_id,
                "timestamp": log.timestamp.isoformat()
            }
            for log in logs
        ]
    }


@router.get("/usage/reconciliation")
async def get_reconciliation_report(
    days: int = Query(30, description="Number of days to include in report"),
    db: Session = Depends(get_db)
):
    """
    Generate reconciliation report for manual comparison with OpenAI billing dashboard.
    Validates internal tracking consistency and provides detailed breakdown by model.
    This endpoint is designed for periodic checks (not frequent polling).
    """
    from app.services.ai_usage_service import AIUsageTracker
    from datetime import datetime, timedelta
    
    tracker = AIUsageTracker(db)
    start_date = datetime.utcnow() - timedelta(days=days)
    report = tracker.get_reconciliation_report(start_date=start_date)
    
    return report


@router.post("/usage/log")
async def log_ai_usage(
    operation_type: str = Body(..., description="Type of AI operation"),
    model: str = Body(..., description="AI model used"),
    input_tokens: int = Body(..., description="Input tokens used"),
    output_tokens: int = Body(..., description="Output tokens used"),
    email_id: Optional[int] = Body(None, description="Related email ID"),
    session_id: Optional[int] = Body(None, description="Related session ID"),
    metadata: Optional[Dict] = Body(None, description="Additional metadata"),
    db: Session = Depends(get_db)
):
    """
    Manually log an AI usage event.
    This endpoint can be called from frontend or other services.
    """
    from app.services.ai_usage_service import AIUsageTracker
    
    tracker = AIUsageTracker(db)
    log = tracker.log_usage(
        operation_type=operation_type,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        email_id=email_id,
        session_id=session_id,
        metadata=metadata
    )
    
    return {
        "success": True,
        "log_id": log.id,
        "cost": log.cost
    }


# ==========================================
# 8. CONFIGURATION ENDPOINTS (UPDATED)
# ==========================================

@router.get("/config/email", response_model=EmailConfigSchema)
async def get_email_config(db: Session = Depends(get_db)):
    """Get current email configuration from Database or Fallback to Env"""
    
    # 1. Try DB
    db_config = db.query(SystemConfig).filter(SystemConfig.key == "email_config").first()
    
    if db_config and db_config.value:
        try:
            return EmailConfigSchema(**db_config.value)
        except:
            pass # Invalid JSON, fallback

    # 2. Fallback to Env
    return EmailConfigSchema(
        smtp_server=os.getenv("SMTP_SERVER", "smtp.gmail.com"),
        smtp_port=int(os.getenv("SMTP_PORT", 587)),
        imap_server=os.getenv("IMAP_SERVER", "imap.gmail.com"),
        imap_port=int(os.getenv("IMAP_PORT", 993)),
        email_address=os.getenv("EMAIL_ADDRESS", ""),
        email_password=os.getenv("EMAIL_PASSWORD", ""),
        user_name=os.getenv("USER_NAME", ""),
        user_position=os.getenv("USER_POSITION", ""),
        company_name=os.getenv("COMPANY_NAME", "")
    )

@router.post("/config/email/test")
async def test_email_connection(config: EmailConfigSchema):
    """Test both IMAP and SMTP connections with the provided credentials"""
    try:
        # 1. Test IMAP (Incoming)
        print(f"[CONFIG TEST] Testing IMAP connection to {config.imap_server}...")
        imap = imaplib.IMAP4_SSL(config.imap_server, config.imap_port)
        imap.login(config.email_address, config.email_password)
        imap.logout()
        print(f"[CONFIG TEST] IMAP Success.")

        # 2. Test SMTP (Outgoing)
        print(f"[CONFIG TEST] Testing SMTP connection to {config.smtp_server}...")
        
        # Handle Hostinger/SSL vs StartTLS ports
        if config.smtp_port == 465:
             server = smtplib.SMTP_SSL(config.smtp_server, config.smtp_port)
        else:
            server = smtplib.SMTP(config.smtp_server, config.smtp_port)
            server.starttls()
            
        server.login(config.email_address, config.email_password)
        server.quit()
        print(f"[CONFIG TEST] SMTP Success.")

        return {"success": True, "message": "Connection successful"}
        
    except Exception as e:
        print(f"[CONFIG TEST] Failed: {str(e)}")
        # Return friendly error
        return {
            "success": False, 
            "message": f"Connection failed: {str(e)}"
        }

@router.post("/config/email", response_model=EmailConfigSchema)
async def save_email_config(config: EmailConfigSchema, db: Session = Depends(get_db)):
    """Save email configuration to Database AND Env for redundancy, AND update runtime settings. Supports partial updates."""
    try:
        # 1. Get existing config from database
        db_config = db.query(SystemConfig).filter(SystemConfig.key == "email_config").first()
        
        # Start with existing config or empty dict
        existing_config = db_config.value if db_config else {}
        
        # 2. Merge with new values (only update provided fields)
        config_dict = config.model_dump(exclude_none=True)  # Only include non-None values
        merged_config = {**existing_config, **config_dict}
        
        if db_config:
            db_config.value = merged_config
        else:
            db_config = SystemConfig(key="email_config", value=merged_config)
            db.add(db_config)
            
        db.commit()
        
        # 3. Update Env File (only provided fields)
        env_updates = {}
        if config.smtp_server is not None:
            env_updates["SMTP_SERVER"] = config.smtp_server
        if config.smtp_port is not None:
            env_updates["SMTP_PORT"] = str(config.smtp_port)
        if config.imap_server is not None:
            env_updates["IMAP_SERVER"] = config.imap_server
        if config.imap_port is not None:
            env_updates["IMAP_PORT"] = str(config.imap_port)
        if config.email_address is not None:
            env_updates["EMAIL_ADDRESS"] = config.email_address
        if config.email_password is not None:
            env_updates["EMAIL_PASSWORD"] = config.email_password
        if config.user_name is not None:
            env_updates["USER_NAME"] = config.user_name
        if config.user_position is not None:
            env_updates["USER_POSITION"] = config.user_position
        if config.company_name is not None:
            env_updates["COMPANY_NAME"] = config.company_name
            
        if env_updates:
            _update_env_file(env_updates)
        
        # 4. Update Running System Env Vars (Immediate Effect)
        for k, v in env_updates.items():
            os.environ[k] = v
            
        # 5. CRITICAL: Update Runtime Memory Settings (Hot Reload - only provided fields)
        if config.smtp_server is not None:
            settings.smtp_server = config.smtp_server
        if config.smtp_port is not None:
            settings.smtp_port = config.smtp_port
        if config.imap_server is not None:
            settings.imap_server = config.imap_server
        if config.imap_port is not None:
            settings.imap_port = config.imap_port
        if config.email_address is not None:
            settings.email_address = config.email_address
        if config.email_password is not None:
            settings.email_password = config.email_password
        if config.user_name is not None:
            settings.user_name = config.user_name
        if config.user_position is not None:
            settings.user_position = config.user_position
        if config.company_name is not None:
            settings.company_name = config.company_name
        
        # 6. Re-initialize SMTP Service (Hot Reload for Service - only if credentials changed)
        if hasattr(smtp_service, 'sender_email') and config.email_address is not None:
            smtp_service.sender_email = config.email_address
        if hasattr(smtp_service, 'password') and config.email_password is not None:
            smtp_service.password = config.email_password
            
        # Return the merged config
        return EmailConfigSchema(**merged_config)
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to save config: {str(e)}")
    

# ==========================================
# 9. UTILITY & HEALTH ENDPOINTS (MOVED HERE)
# ==========================================

@router.get("/db-test")
def test_database():
    """
    Test database connectivity.
    """
    try:
        with engine.connect() as conn:
            # 1. Check Version
            result = conn.execute(text("SELECT version()"))
            version = result.fetchone()[0]
            
            # 2. Check Tables (Hybrid SQLite/Postgres support)
            if "sqlite" in str(engine.url):
                result = conn.execute(text("SELECT name FROM sqlite_master WHERE type='table';"))
            else:
                result = conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"))
                
            tables = [row[0] for row in result.fetchall()]
            
            return {
                "status": "connected",
                "database_type": "sqlite" if "sqlite" in str(engine.url) else "postgres",
                "version": version,
                "table_count": len(tables),
                "tables": tables
            }
    except Exception as e:
        print(f"❌ DB Check Failed: {e}", flush=True)
        return {
            "status": "error",
            "message": str(e),
            "hint": "Check DATABASE_URL environment variable."
        }


# ==========================================
# 10. CUSTOM CATEGORY ENDPOINTS
# ==========================================

@router.get("/categories", response_model=List[CustomCategoryResponse])
def get_categories(
    active_only: bool = Query(True, description="Filter for active categories only"),
    category_service: CategoryService = Depends(get_category_service)
):
    """Get all custom categories"""
    try:
        categories = category_service.get_all_categories(active_only=active_only)
        return categories
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/categories/count")
def get_category_count(
    category_service: CategoryService = Depends(get_category_service)
):
    """Get count of active custom categories"""
    try:
        count = category_service.get_category_count()
        return {
            "count": count,
            "max_categories": category_service.max_categories,
            "remaining": category_service.max_categories - count
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/categories/check-similarity", response_model=CategorySimilarityCheck)
def check_category_similarity(
    name: str = Body(..., embed=True),
    exclude_id: Optional[int] = Body(None, embed=True),
    category_service: CategoryService = Depends(get_category_service)
):
    """Check if a category name is similar to existing categories"""
    try:
        result = category_service.check_duplicate(name, exclude_id=exclude_id)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/categories", response_model=CustomCategoryResponse, status_code=201)
def create_category(
    category: CustomCategoryCreate,
    category_service: CategoryService = Depends(get_category_service)
):
    """Create a new custom category"""
    try:
        new_category = category_service.create_category(category)
        return new_category
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/categories/{category_id}", response_model=CustomCategoryResponse)
def get_category(
    category_id: int,
    category_service: CategoryService = Depends(get_category_service)
):
    """Get a specific category by ID"""
    try:
        category = category_service.get_category_by_id(category_id)
        if not category:
            raise HTTPException(status_code=404, detail="Category not found")
        return category
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/categories/{category_id}", response_model=CustomCategoryResponse)
def update_category(
    category_id: int,
    category_update: CustomCategoryUpdate,
    category_service: CategoryService = Depends(get_category_service)
):
    """Update an existing category"""
    try:
        updated_category = category_service.update_category(category_id, category_update)
        return updated_category
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/categories/{category_id}")
def delete_category(
    category_id: int,
    category_service: CategoryService = Depends(get_category_service)
):
    """Delete (deactivate) a category"""
    try:
        category_service.delete_category(category_id)
        return {"message": "Category deleted successfully"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==========================================
# 11. DATA MANAGEMENT - CLEAR ALL DATA
# ==========================================

@router.delete("/system/clear-all-data")
def clear_all_data(db: Session = Depends(get_db)):
    """
    ⚠️ DANGEROUS: Clear ALL data from the system.
    This deletes:
    - All emails
    - All shipment sessions
    - All vendors
    - All AI usage logs
    - All custom categories
    - All email responses
    
    System configuration (SMTP/email settings) is preserved.
    
    Use this for testing or resetting the system to a clean state.
    """
    try:
        from app.models.models import AIUsageLog, AgentLog, CustomCategory
        
        deleted_counts = {}
        
        # Delete in CORRECT order to respect ALL foreign key constraints
        # Order matters: delete child tables before parent tables
        
        # Level 1: Tables that reference both emails AND sessions
        # AIUsageLog → references email_id AND session_id (must be deleted first)
        ai_usage_count = db.query(AIUsageLog).delete()
        deleted_counts['ai_usage_logs'] = ai_usage_count
        
        # Level 2: Tables that reference only emails
        # AgentLog → references email_id
        agent_logs_count = db.query(AgentLog).delete()
        deleted_counts['agent_logs'] = agent_logs_count
        
        # EmailResponse → references email_id
        email_response_count = db.query(DbEmailResponse).delete()
        deleted_counts['email_responses'] = email_response_count
        
        # Level 3: Sessions (references email_id and vendor_id)
        # Must be deleted AFTER ai_usage_logs but BEFORE emails
        session_count = db.query(ShipmentSession).delete()
        deleted_counts['sessions'] = session_count
        
        # Level 4: Parent tables with no dependents
        # Emails (parent of many tables, safe to delete now)
        email_count = db.query(Email).delete()
        deleted_counts['emails'] = email_count
        
        # Vendors (referenced by sessions, safe to delete now)
        vendor_count = db.query(Vendor).delete()
        deleted_counts['vendors'] = vendor_count
        
        # CustomCategory (independent table, no foreign keys)
        category_count = db.query(CustomCategory).delete()
        deleted_counts['categories'] = category_count
        
        # Commit all deletions
        db.commit()
        
        print(f"[SYSTEM] ✅ All data cleared successfully: {deleted_counts}", flush=True)
        
        return {
            "message": "All data cleared successfully",
            "deleted": deleted_counts,
            "total_records_deleted": sum(deleted_counts.values())
        }
        
    except Exception as e:
        db.rollback()
        print(f"[SYSTEM] ❌ Failed to clear data: {e}", flush=True)
        raise HTTPException(status_code=500, detail=f"Failed to clear data: {str(e)}")