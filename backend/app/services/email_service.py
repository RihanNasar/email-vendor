from sqlalchemy.orm import Session, selectinload
from sqlalchemy.exc import IntegrityError
from sqlalchemy import func
from datetime import datetime
from typing import List, Optional, Dict, Any
import re

# LangChain / AI
from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate

# App Models & Config
from app.models.models import (
    Email, ClearanceJob, ShipmentSession, EmailResponse, AgentLog, Vendor,
    EmailStatus, EmailCategory, JobStatus, ShipmentStatus,
    SystemConfig, CustomCategory
)
from app.models.schemas import EmailCreate, EmailCategoryEnum
from app.services.smtp_service import smtp_service
from app.services.query_service import QueryService
from app.services.workflow_service import WorkflowService
from app.agents.graph import email_agent, create_email_agent
from app.config import settings
from app.utils.email_formatter import text_to_html


class EmailService:
    """Service for managing email processing and storage"""
    
    def __init__(self, db: Session):
        self.db = db
        self.email_service = smtp_service
        self.query_service = QueryService(db)
        self.workflow_service = WorkflowService(db)
        
        # --- CRITICAL FIX: LAZY LOAD LLM ---
        # Don't crash if API key is missing. Initialize as None.
        self.llm = None
        if settings.openai_api_key:
            try:
                self.llm = ChatOpenAI(
                    model="gpt-4o-mini",
                    temperature=0.0,
                    api_key=settings.openai_api_key
                )
            except Exception as e:
                print(f"[WARNING] OpenAI Init failed: {e}. AI features will be disabled.", flush=True)
    
    def get_all_emails(self, category: Optional[str] = None, skip: int = 0, limit: int = 100) -> List[Email]:
        """
        Get all emails sorted by NEWEST first.
        Optionally filter by category.
        """
        # Efficient loading of relationships
        query = self.db.query(Email).options(selectinload(Email.responses))
        
        # Apply category filter if provided
        if category:
            if category == "freight_quote":
                query = query.filter(
                    (Email.category == EmailCategory.FREIGHT_QUOTE) | 
                    (Email.is_freight_request == True)
                )
            elif category == "customs_inquiry":
                query = query.filter(
                    (Email.category == EmailCategory.CUSTOMS_INQUIRY) |
                    (Email.category == EmailCategory.CLEARANCE_REQUEST)
                )
            elif category == "shipping" or category == "freight":
                # Legacy support for old "shipping" filter
                query = query.filter(
                    (Email.category == EmailCategory.FREIGHT_QUOTE) | 
                    (Email.is_freight_request == True)
                )
            elif category == "shipping_request":
                # Generic shipping requests (not specifically freight or customs)
                query = query.filter(Email.is_freight_request == True)
            elif category == "query" or category == "logistics_inquiry":
                query = query.filter(
                    (Email.category == EmailCategory.QUERY) |
                    (Email.category == EmailCategory.LOGISTICS_INQUIRY)
                )
            elif category == "spam":
                query = query.filter(
                    (Email.category == EmailCategory.SPAM) |
                    (Email.status == EmailStatus.IGNORED)
                )
            else:
                # Check if it's a custom category (normalize spaces/underscores/hyphens)
                # Frontend may send: "household_materials" or "Household_materials"
                # Database has: "Household materials" or "Electronics"
                # Normalize both to match: replace _, -, extra spaces
                category_normalized = category.lower().replace("_", " ").replace("-", " ").strip()
                query = query.filter(
                    func.lower(func.replace(func.replace(Email.custom_category, '_', ' '), '-', ' ')) == category_normalized
                )
            # "all" or no category = no filter
    
        return (
            query
            .order_by(Email.received_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def find_related_emails_by_thread(self, thread_id: str) -> List[Email]:
        """Find all emails in the same thread"""
        if not thread_id: 
            return []
        return self.db.query(Email).filter(Email.thread_id == thread_id).all()
    
    def find_related_emails_by_message_ids(self, message_ids: List[str]) -> List[Email]:
        """Find emails matching any of the given message IDs"""
        if not message_ids:
            return []
        return self.db.query(Email).filter(Email.message_id.in_(message_ids)).all()
    
    def _parse_email_date(self, date_val: Any) -> datetime:
        """Helper to ensure we always return a valid datetime object for Postgres"""
        if isinstance(date_val, datetime):
            return date_val
        if isinstance(date_val, (int, float)):
            return datetime.fromtimestamp(date_val)
        # Fallback for strings (basic parsing, extend if needed)
        return datetime.utcnow()

    def process_new_emails(self, max_emails: int = 50) -> List[Email]:
        """
        Fetch and process new unread emails.
        ALWAYS syncs configuration from DB first to ensure Hot Reloading works.
        """
        # 1. DATABASE SYNC (Hot Reload)
        try:
            db_config = self.db.query(SystemConfig).filter(SystemConfig.key == "email_config").first()
            if db_config and db_config.value:
                config_data = db_config.value
                
                # Update global settings (Note: In Gunicorn, this only affects the current worker)
                settings.smtp_server = config_data.get('smtp_server', settings.smtp_server)
                settings.smtp_port = config_data.get('smtp_port', settings.smtp_port)
                settings.imap_server = config_data.get('imap_server', settings.imap_server)
                settings.imap_port = config_data.get('imap_port', settings.imap_port)
                settings.email_address = config_data.get('email_address')
                settings.email_password = config_data.get('email_password')
                
                # Update service instance credentials
                if hasattr(self.email_service, 'sender_email'):
                    self.email_service.sender_email = settings.email_address
                    self.email_service.password = settings.email_password

        except Exception as e:
            print(f"[EMAIL SERVICE] Config Sync Warning: {str(e)}", flush=True)

        # 2. Safety Check
        if not settings.email_address or not settings.email_password:
            print("[EMAIL SERVICE] Skipping check: No credentials configured.", flush=True)
            return []

        print(f"[EMAIL SERVICE] Checking account: {settings.email_address}", flush=True)

        # 3. Fetch Messages
        try:
            messages = self.email_service.get_unread_messages(max_results=max_emails, db=self.db)
        except Exception as e:
            print(f"[EMAIL SERVICE ERROR] Failed to fetch messages: {str(e)}", flush=True)
            return []
        
        processed_emails = []
        
        for msg_data in messages:
            # --- TRANSACTION SAFETY: Process each email in its own mini-block ---
            try:
                # Check duplicate
                existing = self.db.query(Email).filter(
                    Email.message_id == msg_data['id']
                ).first()
                
                if existing:
                    print(f"[PROCESS] Email {msg_data['id']} already processed, skipping", flush=True)
                    continue
                
                # Clean date
                cleaned_date = self._parse_email_date(msg_data.get('internal_date'))

                # Check thread relationships
                thread_emails = self.find_related_emails_by_thread(msg_data.get('thread_id'))
                related_emails = self.find_related_emails_by_message_ids(msg_data.get('related_message_ids', []))
                
                print(f"[THREAD TRACKING] Found {len(thread_emails)} emails in same thread", flush=True)
                
                # Check if this is a casual reply/acknowledgment (skip processing)
                if self._is_casual_reply(msg_data):
                    print(f"[CASUAL REPLY] Skipping casual acknowledgment from {msg_data['sender_email']}", flush=True)
                    # Still create the email record but don't process with agent
                    email = self.create_email(
                        message_id=msg_data['id'],
                        thread_id=msg_data.get('thread_id'),
                        sender_email=msg_data['sender_email'],
                        sender_name=msg_data.get('sender_name'),
                        subject=msg_data.get('subject', 'No Subject'),
                        body=msg_data.get('body', ''),
                        body_html=msg_data.get('body_html'),
                        received_at=cleaned_date
                    )
                    email.category = EmailCategory.OTHER
                    email.status = EmailStatus.IGNORED
                    email.is_reply = True
                    self.db.commit()
                    processed_emails.append(email)
                    continue
                
                # Check if this is a vendor reply
                vendor_reply = self.check_vendor_reply(msg_data)
                if vendor_reply:
                    processed_emails.append(vendor_reply)
                    continue
                
                # Check if this is a sender replying with missing information
                missing_info_reply = self.check_missing_info_reply(msg_data)
                if missing_info_reply:
                    # Don't just add and continue - we need to re-process through the agent
                    # to extract any new information and check completeness
                    email = missing_info_reply
                    
                    # Get the related job
                    job = self.db.query(ClearanceJob).filter(
                        ClearanceJob.thread_id == email.thread_id
                    ).order_by(ClearanceJob.created_at.desc()).first()
                    
                    if job:
                        print(f"[MISSING INFO REPLY] Re-processing reply through agent for job #{job.id}", flush=True)
                        
                        # Extract attachments
                        attachments = msg_data.get('attachments', [])
                        
                        # Re-process this reply to extract any new information
                        self.process_email_with_agent(
                            email, 
                            thread_emails=[],
                            related_emails=[],
                            is_shipping_related=True,
                            attachments=attachments if attachments else None
                        )
                    
                    processed_emails.append(missing_info_reply)
                    continue
                
                # Create email record
                email = self.create_email(
                    message_id=msg_data['id'],
                    thread_id=msg_data.get('thread_id'),
                    sender_email=msg_data['sender_email'],
                    sender_name=msg_data.get('sender_name'),
                    subject=msg_data.get('subject', 'No Subject'),
                    body=msg_data.get('body', ''),
                    body_html=msg_data.get('body_html'),
                    received_at=cleaned_date
                )
                
                # Store additional metadata
                email.is_forwarded = msg_data.get('is_forwarded', False)
                email.is_reply = msg_data.get('is_reply', False)
                
                # Extract attachments from msg_data
                attachments = msg_data.get('attachments', [])
                
                # Process with agent (now includes attachments)
                self.process_email_with_agent(
                    email, 
                    thread_emails=thread_emails,
                    related_emails=related_emails,
                    is_shipping_related=msg_data.get('is_shipping_related', False),
                    attachments=attachments if attachments else None
                )
                
                processed_emails.append(email)
            
            except Exception as inner_e:
                # Catch errors for THIS email so the loop continues for others
                print(f"[ERROR] Failed to process email {msg_data.get('id')}: {inner_e}", flush=True)
                self.db.rollback()
                continue
        
        return processed_emails
    
    def create_email(
        self,
        message_id: str,
        sender_email: str,
        subject: str,
        body: str,
        received_at: datetime,
        thread_id: Optional[str] = None,
        sender_name: Optional[str] = None,
        body_html: Optional[str] = None
    ) -> Email:
        """Create a new email record in the database, or return existing if duplicate"""
        
        email = Email(
            message_id=message_id,
            thread_id=thread_id,
            sender_email=sender_email,
            sender_name=sender_name,
            subject=subject,
            body=body,
            body_html=body_html,
            received_at=received_at,
            status=EmailStatus.UNPROCESSED
        )
        
        try:
            self.db.add(email)
            self.db.commit()
            self.db.refresh(email)
            print(f"[EMAIL CREATED] ID: {email.id}, Thread: {thread_id}", flush=True)
            return email
        except IntegrityError as e:
            self.db.rollback()
            existing = self.db.query(Email).filter(Email.message_id == message_id).first()
            if existing:
                print(f"[EMAIL] Duplicate message_id {message_id}, returning existing email.", flush=True)
                return existing
            else:
                raise e

    def _is_freight_heuristic(self, subject: str, body: str) -> bool:
        """
        Hard rule check to catch Freight Forwarding Requests that AI might miss due to formatting.
        Checks for freight, customs, incoterms, and transport mode indicators.
        """
        keywords = [
            r"request for (?:rate|quote|quotation)",
            r"freight (?:quote|forwarding|booking)",
            r"shipping request",  # Legacy support
            r"customs (?:clearance|documentation|declaration)",
            r"\b(?:fcl|lcl)\b",  # Container types
            r"\b(?:20ft|40ft|20'|40')\b",  # Container sizes
            r"\b(?:air|sea|ocean|road|rail) (?:freight|cargo|shipment)",
            r"\b(?:fob|cif|exw|ddp|ddu|dap)\b",  # Incoterms
            r"\b(?:b/l|awb|bol|bill of lading|airway bill)\b",  # Shipping docs
            r"\bhs code\b",  # Customs codes
            r"container",
            r"reefer",
            r"commodity:",
            r"door to door",
            r"\bist\b", r"\bruh\b", r"\bdxb\b", r"\blhr\b", r"\bjed\b",  # Airport codes
            r"fwd:", r"fw:" 
        ]
        
        combined_text = (str(subject) + " " + str(body)).lower()
        
        for pattern in keywords:
            if re.search(pattern, combined_text):
                return True
        return False
    
    def process_email_with_agent(
        self, 
        email: Email, 
        thread_emails: List[Email] = None,
        related_emails: List[Email] = None,
        is_shipping_related: bool = False,
        attachments: List[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Process email using the LangGraph agent with thread context.
        Handles Routing: Shipping vs Query vs Spam.
        Now includes attachment processing with GPT-4 Vision.
        """
        try:
            email.status = EmailStatus.PROCESSING
            self.db.commit()
            
            # Process attachments if present
            attachment_data = None
            if attachments:
                from app.services.attachment_service import attachment_service
                
                print(f"[ATTACHMENT PROCESSING] Processing {len(attachments)} attachments for email {email.id}", flush=True)
                
                # Process attachments with AI for context extraction
                attachment_results = attachment_service.process_multiple_attachments(
                    attachments=attachments,
                    context="freight forwarding request"
                )
                
                # Store attachment metadata with AI analysis in email (for frontend display and document detection)
                email.attachment_count = len(attachments)
                files_metadata = []
                
                if attachment_results['processed_count'] > 0:
                    attachment_data = attachment_results
                    print(f"[ATTACHMENT PROCESSING] Successfully processed {attachment_results['processed_count']} attachments with AI", flush=True)
                    
                    # Include AI analysis in metadata
                    for result in attachment_results['individual_results']:
                        file_meta = {
                            'filename': result.get('filename', ''),
                            'size': result.get('size', 0),
                            'content_type': result.get('content_type', '')
                        }
                        # Add AI analysis if available
                        if result.get('analysis'):
                            file_meta['analysis'] = result['analysis']
                        files_metadata.append(file_meta)
                else:
                    print(f"[ATTACHMENT PROCESSING] AI processing not available, storing basic metadata", flush=True)
                    # Fallback to basic metadata
                    files_metadata = [{'filename': att['filename'], 'size': att['size'], 'content_type': att.get('content_type', '')} for att in attachments]
                
                email.attachment_info = {'files': files_metadata}
                self.db.commit()
                print(f"[ATTACHMENT INFO] Stored {len(files_metadata)} attachment(s) metadata in email {email.id}", flush=True)
            
            # Fetch custom categories for classification
            custom_categories = self.db.query(CustomCategory).filter(
                CustomCategory.active == True
            ).all()
            
            custom_category_data = []
            for cat in custom_categories:
                custom_category_data.append({
                    'name': cat.name,
                    'description': cat.description,
                    'keywords': cat.keywords or []
                })
            
            # Create agent with custom categories
            agent = create_email_agent(custom_categories=custom_category_data)
            
            # Prepare thread context for agent
            thread_context = []
            if thread_emails:
                for te in thread_emails[:5]:  # Limit to last 5 emails
                    thread_context.append({
                        'email_id': te.id,
                        'subject': te.subject,
                        'sender_name': te.sender_name,
                        'sender_email': te.sender_email,
                        'body': te.body,  # Include full body for better context
                        'received_at': te.received_at.isoformat() if te.received_at else None,
                        'category': te.category.value if te.category else None,
                        'is_freight_request': getattr(te, 'is_freight_request', False),
                        'is_shipping_request': getattr(te, 'is_freight_request', False),  # Legacy field
                        'is_reply': getattr(te, 'is_reply', False)
                    })
            
            # Check heuristics
            heuristic_freight = self._is_freight_heuristic(email.subject, email.body)
            final_is_freight_related = is_shipping_related or heuristic_freight  # Keep is_shipping_related param for backward compatibility

            # Prepare email data for agent (now includes attachment data)
            email_data = {
                "email_id": email.id,
                "message_id": email.message_id,
                "thread_id": email.thread_id,
                "sender_email": email.sender_email,
                "sender_name": email.sender_name,
                "subject": email.subject,
                "body": email.body,
                "received_at": email.received_at,
                "thread_context": thread_context,
                "is_freight_related": final_is_freight_related,
                "is_shipping_related": final_is_freight_related,  # Legacy alias
                "is_forwarded": getattr(email, 'is_forwarded', False),
                "is_reply": getattr(email, 'is_reply', False),
                "user_name": settings.user_name,
                "user_position": settings.user_position,
                "company_name": settings.company_name,
                "db_session": self.db,  # Pass DB session for AI usage tracking
                "attachment_data": attachment_data  # Include processed attachment data
            }
            
            print(f"[AGENT PROCESSING] Email ID: {email.id}", flush=True)
            print(f"[CUSTOM CATEGORIES] Using {len(custom_category_data)} custom categories", flush=True)
            
            # Process with agent (now includes custom categories)
            result = agent.process_email(email_data)
            
            # Determine Category
            category_str = result['category']
            
            # Check if it's a custom category by name (normalize spaces and underscores for comparison)
            matched_custom_category = None
            category_str_normalized = category_str.lower().replace("_", " ").replace("-", " ").strip()
            
            for cat_data in custom_category_data:
                cat_name_normalized = cat_data['name'].lower().replace("_", " ").replace("-", " ").strip()
                if cat_name_normalized == category_str_normalized:
                    matched_custom_category = cat_data['name']  # Use actual name from DB (proper case)
                    print(f"[ROUTER] MATCH FOUND! AI returned: '{category_str}', DB has: '{cat_data['name']}'", flush=True)
                    break
            
            is_custom_category = matched_custom_category is not None
            
            # --- ROUTING LOGIC ---
            # Custom categories describe WHAT is being shipped/discussed
            # Category enum describes the TYPE of request (shipping/query/spam/other)
            # These are NOT mutually exclusive!
            
            # 1. SET CUSTOM CATEGORY (if matched)
            if is_custom_category:
                email.custom_category = matched_custom_category
                print(f"[ROUTER] Email #{email.id} CUSTOM CATEGORY: {matched_custom_category}", flush=True)
            else:
                email.custom_category = None
            
            # 2. DETERMINE REQUEST TYPE (independent of custom category)
            
            # Helper function to detect if email is a question/query
            def is_query_email(subject: str, body: str) -> bool:
                combined = (str(subject) + " " + str(body)).lower()
                query_patterns = [
                    r'\?',  # Question mark
                    r'\b(do you|are you|can you|could you|would you|will you)\b',
                    r'\b(what|where|when|who|why|how)\b',
                    r'\bquery\b',
                    r'\binquiry\b',
                    r'\bquestion\b',
                    r'\b(please )?(?:tell|let|inform)',
                    r'\b(selling|sell|available|have|offer|provide)\b.*\?'
                ]
                return any(re.search(pattern, combined) for pattern in query_patterns)
            
            # SPAM (overrides everything)
            if category_str == "spam":
                email.category = EmailCategory.SPAM
                email.status = EmailStatus.IGNORED
                email.is_shipping_request = False
                print(f"[ROUTER] Email #{email.id} TYPE: SPAM. Ignoring.", flush=True)
            
            # FREIGHT REQUEST (can have custom category)
            elif result.get('is_freight_request') or result.get('is_shipping_request') or category_str in ["freight_quote", "customs_inquiry", "clearance_request", "shipping_request"] or (heuristic_freight and category_str == "other"):
                # Map category_str to appropriate EmailCategory
                if category_str in ["customs_inquiry", "clearance_request"]:
                    email.category = EmailCategory.CUSTOMS_INQUIRY if category_str == "customs_inquiry" else EmailCategory.CLEARANCE_REQUEST
                else:
                    email.category = EmailCategory.FREIGHT_QUOTE
                
                email.is_freight_request = True
                email.is_shipping_request = True  # Keep for backward compatibility
                print(f"[ROUTER] Email #{email.id} TYPE: FREIGHT/CUSTOMS REQUEST (category={email.category.value}).", flush=True)
                self._handle_freight_request(email, result)
            
            # QUERY (general question - can have custom category)
            # Detect both explicit "query" category and question patterns in content
            # BUT: Don't override AI if it explicitly said "spam" or detected automated emails as "other"
            elif category_str == "query" or (is_query_email(email.subject, email.body) and category_str not in ["spam", "other"]):
                email.category = EmailCategory.LOGISTICS_INQUIRY
                email.is_shipping_request = False
                email.status = EmailStatus.COMPLETED
                detection_method = "explicit" if category_str == "query" else "pattern-detected"
                print(f"[ROUTER] Email #{email.id} TYPE: QUERY ({detection_method}). Sending to QueryService.", flush=True)
                self.query_service.process_query(email)
            
            # OTHER (default fallback)
            else:
                email.category = EmailCategory.OTHER
                email.is_shipping_request = False
                email.status = EmailStatus.COMPLETED
                print(f"[ROUTER] Email #{email.id} TYPE: OTHER.", flush=True)
            
            # Log final classification
            print(f"[ROUTER] Email #{email.id} FINAL: category={email.category.value}, custom={email.custom_category}, is_shipping={email.is_shipping_request}", flush=True)

            # Log agent actions
            for log in result.get('agent_logs', []):
                self.create_agent_log(
                    email_id=email.id,
                    agent_step=log['step'],
                    input_data={"email_id": email.id},
                    output_data=log['result'],
                    decision=str(log['result'])
                )
            
            email.processed_at = datetime.utcnow()
            self.db.commit()
            
            # Mark as read
            self.email_service.mark_as_read(email.message_id)
            
            return {
                "success": True,
                "email_id": email.id,
                "category": email.category.value,
            }
            
        except Exception as e:
            self.db.rollback()
            email.status = EmailStatus.FAILED
            email.error_message = str(e)
            try:
                self.db.commit()
            except:
                self.db.rollback()
            
            print(f"[ERROR] Processing email {email.id}: {str(e)}", flush=True)
            import traceback
            traceback.print_exc()
            
            return {
                "success": False,
                "email_id": email.id,
                "error": str(e)
            }

    def _refine_cargo_description(self, current_desc: str, new_info: str) -> str:
        """
        Uses AI to intelligently merge cargo descriptions for freight forwarding.
        """
        if not self.llm:
             # Fallback if AI not available
             return f"{current_desc} + {new_info}"

        try:
            prompt = ChatPromptTemplate.from_messages([
                ("system", """You are a freight forwarding and customs clearance data cleaning agent.
                Your job is to merge a 'Current Description' and 'New Information' into a single, clean, professional cargo description.
                
                Rules:
                1. Remove redundant or duplicate information (e.g. "20' FCL" and "20 ft container" -> "20' FCL").
                2. Consolidate items into a clean list.
                3. Keep specific quantities (e.g. "500kg Electronics").
                4. Maintain HS codes, temperature requirements, and dangerous goods indicators if mentioned.
                5. Preserve incoterms, transport modes (Air/Sea/Road), and container types (FCL/LCL/Reefer).
                6. Output ONLY the final string. No explanations.
                """),
                ("human", f"Current Description: {current_desc}\nNew Information: {new_info}\n\nMerged Description:")
            ])
            
            response = self.llm.invoke(prompt.format())
            return response.content.strip()
        except Exception as e:
            print(f"[AI REFINE ERROR] {e}", flush=True)
            return f"{current_desc} + {new_info}"

    def _handle_freight_request(self, email: Email, result: Dict[str, Any]):
        """Helper to handle the creation/update logic for freight forwarding and customs clearance requests"""
        
        # 1. EXTRACT regex fields
        simple_extracted = self._extract_simple_fields(email.body)
        
        # 2. EXTRACT AI fields
        agent_extracted = result.get('extracted_info', {})
        
        # 3. MERGE STRATEGY: AI TAKES PRIORITY
        merged_info = {**simple_extracted, **agent_extracted}
        
        print(f"[MERGE] Regex found: {list(simple_extracted.keys())}", flush=True)
        print(f"[MERGE] AI found: {list(agent_extracted.keys())}", flush=True)
        
        # 4. FIND EXISTING JOB - Try multiple strategies
        existing_job = self._find_related_job(email, merged_info)
        
        should_send_reply = True
        
        if existing_job:
            print(f"[CLEARANCE JOB] Found existing job #{existing_job.id} for thread {email.thread_id}", flush=True)
            
            # CRITICAL FIX: Ensure existing clearance/customs jobs have customs_status set
            # This fixes jobs created before this fix was implemented
            if email.category in [EmailCategory.CUSTOMS_INQUIRY, EmailCategory.CLEARANCE_REQUEST] or email.custom_category:
                if not existing_job.customs_status and not existing_job.transport_mode:
                    # Job doesn't have customs_status or transport_mode - set it now
                    if not merged_info.get('customs_status'):
                        merged_info['customs_status'] = 'pending'
                        reason = f"category={email.category.value}" if email.category in [EmailCategory.CUSTOMS_INQUIRY, EmailCategory.CLEARANCE_REQUEST] else f"custom_category={email.custom_category}"
                        print(f"[CLEARANCE JOB] Setting customs_status='pending' for existing job #{existing_job.id} ({reason})", flush=True)
            
            self._update_existing_job(existing_job, {"extracted_info": merged_info})
            
            # Check if we've already sent a response to THIS SPECIFIC EMAIL
            # (Not to the original email that created the job)
            existing_responses_to_this_email = self.db.query(EmailResponse).filter(
                EmailResponse.email_id == email.id
            ).all()
            
            if existing_responses_to_this_email:
                # We've already replied to THIS email, don't send duplicate
                should_send_reply = False
                print(f"[AUTO-REPLY SKIP] Already sent response to email #{email.id}, skipping duplicate", flush=True)
            else:
                # This is a new email in the thread, check if we should send a reply
                # Check all responses to the JOB (across all emails in the thread)
                all_job_responses = self.db.query(EmailResponse).join(
                    Email, EmailResponse.email_id == Email.id
                ).filter(
                    Email.thread_id == email.thread_id
                ).all()
                
                if all_job_responses:
                    # Check if there's a recent missing_info request (within last email)
                    recent_missing_info = any(
                        r.response_type in ['missing_info', 'missing_documents'] 
                        for r in all_job_responses
                    )
                    
                    if recent_missing_info and not result['is_complete']:
                        # Already requested missing info in this thread, and it's still incomplete
                        # Check if the current email body is just a casual acknowledgment (ok, thanks, etc)
                        body_lower = email.body.lower().strip() if email.body else ""
                        is_casual = body_lower in ['ok', 'okay', 'thanks', 'thank you', 'got it', 'sure', 'will do']
                        
                        if is_casual:
                            # Just an acknowledgment, don't spam them with another auto-reply
                            should_send_reply = False
                            print(f"[AUTO-REPLY SKIP] Reply is just acknowledgment, not sending duplicate request for job #{existing_job.id}", flush=True)
                        else:
                            # They sent a real message but info is still missing
                            # Allow workflow to send context-aware follow-up
                            should_send_reply = True
                            print(f"[AUTO-REPLY] Reply has content but info incomplete, will send contextual follow-up for job #{existing_job.id}", flush=True)
                    else:
                        # Either no missing info was requested, or job is now complete
                        should_send_reply = True
                else:
                    # No responses yet to this thread, send reply
                    should_send_reply = True
            
            # Re-check completeness after update
            self.workflow_service.recheck_completeness(existing_job)
            job = existing_job
        else:
            print(f"[CLEARANCE JOB] Creating new clearance job for thread {email.thread_id}", flush=True)
            
            # CRITICAL FIX: For clearance/customs emails OR emails with custom categories, ensure customs_status is set
            # This ensures the job shows up when filtering by clearance type in the frontend
            # Custom categories often describe customs clearance items (e.g., "Household materials", "Electronics")
            # without explicitly mentioning customs, but they still need to be filterable as clearance jobs
            if email.category in [EmailCategory.CUSTOMS_INQUIRY, EmailCategory.CLEARANCE_REQUEST] or email.custom_category:
                if not merged_info.get('customs_status') and not merged_info.get('transport_mode'):
                    # Only set default if it's not a freight forwarding job (which has transport_mode)
                    merged_info['customs_status'] = 'pending'
                    reason = f"category={email.category.value}" if email.category in [EmailCategory.CUSTOMS_INQUIRY, EmailCategory.CLEARANCE_REQUEST] else f"custom_category={email.custom_category}"
                    print(f"[CLEARANCE JOB] Set default customs_status='pending' ({reason})", flush=True)
            
            job = self.create_clearance_job(
                email=email,
                extracted_info=merged_info,
                missing_fields=result['missing_fields'],
                is_complete=result['is_complete']
            )
            # Always send reply for new jobs
            should_send_reply = True
        
        # Use workflow service to check completeness and send automatic replies
        if should_send_reply:
            print(f"[WORKFLOW] Processing automatic workflow for job #{job.id}", flush=True)
            workflow_response = self.workflow_service.process_workflow(email, job)
            
            if workflow_response:
                print(f"[WORKFLOW] Sent automatic reply: {workflow_response.response_type}", flush=True)
            else:
                # Workflow returned None - either all info is complete or no reply needed
                # Check if job is actually complete before falling back to generic response
                job.refresh_from_db = True
                self.db.refresh(job)
                
                # Only send fallback if there's genuinely missing info AND workflow didn't already handle it
                if result.get('response_message') and job.status == JobStatus.DRAFT:
                    # Job is still in draft, workflow didn't complete it, so send fallback
                    self.send_response_email(
                        email=email,
                        message=result['response_message'],
                        response_type="missing_info" if not result['is_complete'] else "confirmation",
                        missing_fields=result['missing_fields']
                    )
                else:
                    print(f"[WORKFLOW] No reply needed - job #{job.id} is complete or workflow already handled it", flush=True)
        elif not should_send_reply:
            print(f"[AUTO-REPLY SKIP] Conditional check prevented auto-reply for email #{email.id}", flush=True)
        
        email.status = EmailStatus.COMPLETED

    def _find_related_job(self, email: Email, extracted_info: Dict[str, Any]) -> Optional[ClearanceJob]:
        """
        Find existing clearance job using multiple strategies:
        1. Thread ID matching (existing behavior)
        2. Job reference numbers (HS code, tracking number, booking number, B/L, AWB, etc.)
        3. Subject line similarity (for follow-up emails with similar subjects)
        """
        from sqlalchemy import or_
        
        # Strategy 1: Thread ID match (most reliable)
        if email.thread_id:
            job = self.db.query(ClearanceJob).filter(
                ClearanceJob.thread_id == email.thread_id
            ).first()
            if job:
                print(f"[JOB MATCH] Found by thread_id: {email.thread_id}", flush=True)
                return job
        
        # Strategy 2: Job reference numbers (HS code, tracking, booking, B/L, AWB, etc.)
        reference_fields = {
            'hs_code': extracted_info.get('hs_code'),
            'tracking_number': extracted_info.get('tracking_number'),
            'booking_number': extracted_info.get('booking_number'),
            'reference_number': extracted_info.get('reference_number'),
            'bill_of_lading': extracted_info.get('bill_of_lading')
        }
        
        # Build query for any matching reference
        conditions = []
        for field_name, field_value in reference_fields.items():
            if field_value and len(str(field_value).strip()) > 3:  # Minimum length check
                conditions.append(getattr(ClearanceJob, field_name) == field_value)
        
        if conditions:
            job = self.db.query(ClearanceJob).filter(or_(*conditions)).first()
            if job:
                matched_field = next((k for k, v in reference_fields.items() if v), None)
                print(f"[JOB MATCH] Found by reference field '{matched_field}': {reference_fields.get(matched_field)}", flush=True)
                return job
        
        # Strategy 3: Subject line similarity (for same vendor follow-ups)
        # Look for jobs with similar subject from same sender within last 30 days
        if email.subject and len(email.subject) > 10:
            # Extract key parts of subject (remove Re:, Fwd:, etc.)
            subject_clean = re.sub(r'^(re|fwd|fw):\s*', '', email.subject.lower()).strip()
            
            # Find recent jobs from same sender with similar subject
            from datetime import timedelta
            recent_date = datetime.utcnow() - timedelta(days=30)
            
            potential_matches = self.db.query(ClearanceJob).join(Email).filter(
                Email.sender_email == email.sender_email,
                ClearanceJob.created_at >= recent_date
            ).all()
            
            for potential in potential_matches:
                if potential.subject:
                    potential_clean = re.sub(r'^(re|fwd|fw):\s*', '', potential.subject.lower()).strip()
                    # Check if subjects share significant words (>50% match)
                    words1 = set(subject_clean.split())
                    words2 = set(potential_clean.split())
                    if words1 and words2:
                        similarity = len(words1 & words2) / max(len(words1), len(words2))
                        if similarity > 0.5:
                            print(f"[JOB MATCH] Found by subject similarity ({similarity:.2f}): {potential.subject}", flush=True)
                            return potential
        
        print(f"[JOB MATCH] No existing job found, will create new", flush=True)
        return None

    def _update_existing_job(self, job: ClearanceJob, result: Dict[str, Any]):
        """Update existing clearance job with new information from forwarded/reply emails"""
        extracted = result.get('extracted_info', {})
        
        # Track which fields were updated
        updated_fields = []
        new_data_added = False
        
        for field, value in extracted.items():
            if value:
                current_value = getattr(job, field, None)
                
                # Handle cargo_description (renamed from package_description)
                if field in ['cargo_description', 'package_description'] and current_value:
                    # --- SMART AI MERGE ---
                    # Use cargo_description field in the job
                    current_cargo = getattr(job, 'cargo_description', None)
                    if current_cargo and value.lower() not in current_cargo.lower():
                        refined_desc = self._refine_cargo_description(current_cargo, value)
                        job.cargo_description = refined_desc
                        print(f"[JOB UPDATE] Refined cargo_description: {refined_desc}", flush=True)
                
                elif field in ['sender_city', 'sender_address', 'sender_country', 'sender_name',
                               'recipient_city', 'recipient_address', 'recipient_country', 'recipient_name'] and current_value:
                     # Protect existing location info from being overwritten by subject line parsing
                     print(f"[JOB PROTECT] Keeping existing {field}: {current_value}. Ignoring new value: {value}", flush=True)
                     pass
                
                elif field in ['hs_code', 'tracking_number', 'booking_number', 'reference_number', 'bill_of_lading']:
                    # Always update reference fields if they're empty or if new value is different
                    if not current_value or current_value != value:
                        setattr(job, field, value)
                        updated_fields.append(field)
                        new_data_added = True
                        print(f"[JOB UPDATE] Updated reference {field}: {value}", flush=True)
                
                elif value != current_value:
                    # Default update behavior for other fields
                    setattr(job, field, value)
                    updated_fields.append(field)
                    new_data_added = True
                    print(f"[JOB UPDATE] Updated {field} with value: {value}", flush=True)
        
        # Recalculate missing fields
        required_fields = ['cargo_description']
        if not (job.sender_city or job.sender_address): required_fields.append('sender_city')
        if not (job.recipient_city or job.recipient_address): required_fields.append('recipient_city')
        
        missing = [f for f in required_fields if not getattr(job, f, None)]
        job.missing_fields = missing
        
        if not missing:
            job.status = JobStatus.COMPLETE
            job.completed_at = datetime.now()
        
        job.updated_at = datetime.now()
        
        # Add update notification
        if new_data_added and updated_fields:
            print(f"[JOB UPDATE] ✅ Updated {len(updated_fields)} fields: {', '.join(updated_fields[:5])}", flush=True)
        elif not new_data_added:
            print(f"[JOB UPDATE] ℹ️ Data already sufficient - no new fields added", flush=True)
        
        self.db.commit()
    
    def create_clearance_job(
        self,
        email: Email,
        extracted_info: Dict[str, Any],
        missing_fields: List[str],
        is_complete: bool
    ) -> ClearanceJob:
        """Create a clearance job from extracted freight forwarding/customs information"""
        
        # Set status based on actual missing fields, not is_complete parameter
        # is_complete can be wrong - always trust missing_fields list
        status = JobStatus.INCOMPLETE if missing_fields else JobStatus.COMPLETE
        
        job = ClearanceJob(
            email_id=email.id,
            thread_id=email.thread_id,
            subject=email.subject,
            sender_name=extracted_info.get('sender_name'),
            sender_address=extracted_info.get('sender_address'),
            sender_city=extracted_info.get('sender_city'),
            sender_state=extracted_info.get('sender_state'),
            sender_zipcode=extracted_info.get('sender_zipcode'),
            sender_country=extracted_info.get('sender_country'),
            sender_phone=extracted_info.get('sender_phone'),
            recipient_name=extracted_info.get('recipient_name'),
            recipient_address=extracted_info.get('recipient_address'),
            recipient_city=extracted_info.get('recipient_city'),
            recipient_state=extracted_info.get('recipient_state'),
            recipient_zipcode=extracted_info.get('recipient_zipcode'),
            recipient_country=extracted_info.get('recipient_country'),
            recipient_phone=extracted_info.get('recipient_phone'),
            # Use cargo fields (with fallback to package fields for backward compatibility)
            cargo_weight=extracted_info.get('cargo_weight') or extracted_info.get('package_weight'),
            cargo_dimensions=extracted_info.get('cargo_dimensions') or extracted_info.get('package_dimensions'),
            cargo_description=extracted_info.get('cargo_description') or extracted_info.get('package_description'),
            cargo_value=extracted_info.get('cargo_value') or extracted_info.get('package_value'),
            # Freight forwarding specific fields
            transport_mode=extracted_info.get('transport_mode'),
            incoterm=extracted_info.get('incoterm'),
            customs_status=extracted_info.get('customs_status'),
            required_documents=extracted_info.get('required_documents'),
            service_type=extracted_info.get('service_type'),
            # Job reference fields
            hs_code=extracted_info.get('hs_code'),
            tracking_number=extracted_info.get('tracking_number'),
            booking_number=extracted_info.get('booking_number'),
            reference_number=extracted_info.get('reference_number'),
            bill_of_lading=extracted_info.get('bill_of_lading'),
            # Status
            status=status,
            missing_fields=missing_fields,
            extracted_data=extracted_info,
            completed_at=datetime.utcnow() if is_complete else None
        )
        
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        
        print(f"[JOB CREATED] ID: {job.id}, Status: {status}, Missing: {missing_fields}", flush=True)
        if any([extracted_info.get(f) for f in ['hs_code', 'tracking_number', 'booking_number', 'reference_number', 'bill_of_lading']]):
            refs = {k: extracted_info.get(k) for k in ['hs_code', 'tracking_number', 'booking_number', 'reference_number', 'bill_of_lading'] if extracted_info.get(k)}
            print(f"[JOB CREATED] References: {refs}", flush=True)
        
        return job
    
    def create_shipment_session(
        self,
        email: Email,
        extracted_info: Dict[str, Any],
        missing_fields: List[str],
        is_complete: bool
    ) -> ShipmentSession:
        """Legacy method: Create a shipment session (redirects to create_clearance_job)"""
        return self.create_clearance_job(email, extracted_info, missing_fields, is_complete)
    
    def send_response_email(
        self,
        email: Email,
        message: str,
        response_type: str,
        missing_fields: Optional[List[str]] = None,
        cc: Optional[List[str]] = None,
        bcc: Optional[List[str]] = None
    ) -> Optional[EmailResponse]:
        """Send a response email with proper threading"""
        
        # --- SAFETY CHECK FOR CONFIGURATION ---
        if not settings.email_address or not settings.email_password:
            print("[EMAIL SERVICE] Cannot send response: Email credentials not configured.", flush=True)
            return None
        # --------------------------------------
        
        # --- DUPLICATE RESPONSE CHECK ---
        # Check if we've already sent a response to this email
        existing_response = self.db.query(EmailResponse).filter(
            EmailResponse.email_id == email.id,
            EmailResponse.response_type == response_type
        ).first()
        
        if existing_response:
            print(f"[RESPONSE SKIP] Already sent {response_type} response to email #{email.id}, skipping duplicate", flush=True)
            return existing_response
        # --------------------------------------

        subject = f"Re: {email.subject}"
        
        try:
            # Build proper References header for threading
            # CRITICAL: The first message ID should be the thread root
            references_header = None
            if email.thread_id:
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
                print(f"[THREADING] Built References header with {len(message_ids)} message IDs: {references_header[:100]}...", flush=True)
            
            # If no thread, just use the email's message_id as reference
            if not references_header:
                references_header = email.message_id
                print(f"[THREADING] Using single message ID as reference", flush=True)
            
            # Convert plain text to HTML for better formatting
            # Get company name from settings if available
            company_name = getattr(settings, 'company_name', None)
            html_message = text_to_html(message, company_name=company_name)
            
            sent_message_id = self.email_service.send_reply(
                to_email=email.sender_email,
                subject=subject,
                body=html_message,
                html=True,  # Enable HTML email
                plain_text=message,  # Include plain text fallback
                in_reply_to=email.message_id,
                references=references_header,
                cc=cc,
                bcc=bcc
            )
            
            if sent_message_id:
                response = EmailResponse(
                    email_id=email.id,
                    response_message_id=sent_message_id,
                    subject=subject,
                    body=message,
                    response_type=response_type,
                    missing_fields_requested=missing_fields or []
                )
                
                self.db.add(response)
                self.db.commit()
                self.db.refresh(response)
                
                print(f"[RESPONSE SENT] To: {email.sender_email}, Type: {response_type}", flush=True)
                
                return response
        except Exception as e:
            print(f"[SMTP ERROR] Failed to send response: {e}", flush=True)
            
        return None
    
    def create_agent_log(
        self,
        email_id: int,
        agent_step: str,
        input_data: Dict[str, Any],
        output_data: Dict[str, Any],
        decision: str
    ) -> AgentLog:
        """Create an agent log entry"""
        
        log = AgentLog(
            email_id=email_id,
            agent_step=agent_step,
            input_data=input_data,
            output_data=output_data,
            decision=decision
        )
        
        self.db.add(log)
        return log
    
    def get_clearance_jobs(
        self,
        status: Optional[JobStatus] = None,
        limit: int = 100
    ) -> List[ClearanceJob]:
        """Get clearance jobs with optional status filter"""
        
        query = self.db.query(ClearanceJob)
        
        if status:
            query = query.filter(ClearanceJob.status == status)
        
        return query.order_by(ClearanceJob.created_at.desc()).limit(limit).all()
    
    def get_shipment_sessions(
        self,
        status: Optional[ShipmentStatus] = None,
        limit: int = 100
    ) -> List[ShipmentSession]:
        """Legacy method: Get shipment sessions (redirects to get_clearance_jobs)"""
        # Convert ShipmentStatus to JobStatus if needed
        job_status = None
        if status:
            # Map legacy status to new status
            status_mapping = {
                ShipmentStatus.INCOMPLETE: JobStatus.DRAFT,
                ShipmentStatus.COMPLETE: JobStatus.COMPLETE,
                ShipmentStatus.PENDING: JobStatus.DOCUMENTATION_PENDING,
            }
            job_status = status_mapping.get(status, JobStatus.DRAFT)
        
        return self.get_clearance_jobs(status=job_status, limit=limit)
    
    def get_email_by_id(self, email_id: int) -> Optional[Email]:
        """Get email by ID"""
        return self.db.query(Email).filter(Email.id == email_id).first()
    
    def check_vendor_reply(self, msg_data: Dict[str, Any]) -> Optional[Email]:
        """Check if this email is a vendor reply and log it"""
        sender_email = msg_data['sender_email']
        
        print(f"[VENDOR CHECK] Checking if email from {sender_email} is a vendor reply", flush=True)
        
        vendor = self.db.query(Vendor).filter(Vendor.email == sender_email).first()
        if not vendor:
            print(f"[VENDOR CHECK] {sender_email} is not a registered vendor", flush=True)
            return None
        
        print(f"[VENDOR CHECK] Found vendor: {vendor.name} (ID: {vendor.id})", flush=True)
        
        job = self.db.query(ClearanceJob).filter(
            ClearanceJob.vendor_id == vendor.id,
            ClearanceJob.vendor_replied_at == None,
            ClearanceJob.vendor_notified_at != None
        ).order_by(ClearanceJob.vendor_notified_at.desc()).first()
        
        if not job:
            print(f"[VENDOR CHECK] No pending jobs found for vendor {vendor.name}", flush=True)
            return None
        
        print(f"[VENDOR CHECK] Found job #{job.id} to update", flush=True)
        
        email = self.create_email(
            message_id=msg_data['id'],
            thread_id=msg_data.get('thread_id'),
            sender_email=sender_email,
            sender_name=msg_data.get('sender_name'),
            subject=msg_data.get('subject', 'Vendor Reply'),
            body=msg_data.get('body', ''),
            received_at=self._parse_email_date(msg_data.get('internal_date'))
        )
        
        email.category = EmailCategory.OTHER
        email.status = EmailStatus.COMPLETED
        
        job.vendor_replied_at = datetime.now()
        job.vendor_reply_message_id = email.message_id
        job.vendor_reply_content = msg_data['body']
        job.updated_at = datetime.now()
        
        self.db.commit()
        
        print(f"[VENDOR REPLY] Vendor {vendor.name} replied to job #{job.id}", flush=True)
        
        return email
    
    def _extract_simple_fields(self, body: str) -> Dict[str, Any]:
        """Simple extraction of fields from reply body using pattern matching"""
        extracted = {}
        
        patterns = {
            'sender_name': [
                r'sender\s+name\s*[:=]\s*(.+?)(?:\n|$)',
                r'from\s+name\s*[:=]\s*(.+?)(?:\n|$)',
                r'my\s+name\s+is\s+(.+?)(?:\n|$)',
            ],
            'sender_address': [
                r'sender\s+address\s*[:=]\s*(.+?)(?:\n|$)',
                r'pickup\s+address\s*[:=]\s*(.+?)(?:\n|$)',
                r'from\s+address\s*[:=]\s*(.+?)(?:\n|$)',
            ],
            'sender_city': [
                r'sender\s+city\s*[:=]\s*(.+?)(?:\n|$)',
                r'pickup\s+city\s*[:=]\s*(.+?)(?:\n|$)',
            ],
            'sender_state': [
                r'sender\s+state\s*[:=]\s*(.+?)(?:\n|$)',
            ],
            'sender_zipcode': [
                r'sender\s+(?:zip|zipcode|postal)\s*[:=]\s*(.+?)(?:\n|$)',
            ],
            'sender_phone': [
                r'sender\s+phone\s*[:=]\s*(.+?)(?:\n|$)',
                r'phone\s*[:=]\s*(.+?)(?:\n|$)',
            ],
            'recipient_name': [
                r'recipient\s+name\s*[:=]\s*(.+?)(?:\n|$)',
                r'to\s+name\s*[:=]\s*(.+?)(?:\n|$)',
            ],
            'recipient_address': [
                r'recipient\s+address\s*[:=]\s*(.+?)(?:\n|$)',
                r'delivery\s+address\s*[:=]\s*(.+?)(?:\n|$)',
            ],
            'recipient_city': [
                r'recipient\s+city\s*[:=]\s*(.+?)(?:\n|$)',
            ],
            'package_description': [
                r'package\s+description\s*[:=]\s*(.+?)(?:\n|$)',
                r'description\s*[:=]\s*(.+?)(?:\n|$)',
            ],
        }
        
        body_lower = body.lower()
        
        for field, pattern_list in patterns.items():
            for pattern in pattern_list:
                match = re.search(pattern, body_lower, re.IGNORECASE | re.MULTILINE)
                if match:
                    original_value = match.group(1).strip()
                    extracted[field] = original_value
                    print(f"[SIMPLE EXTRACT] Found {field}: {original_value}", flush=True)
                    break
        
        return extracted
    
    def _is_casual_reply(self, msg_data: Dict[str, Any]) -> bool:
        """
        Detect if this is a casual reply/acknowledgment that doesn't need processing
        Examples: "thank you", "will do", "ok", "thanks", "got it"
        """
        body = msg_data.get('body', '').lower().strip()
        
        # Remove quoted text (starts with > or On ... wrote:)
        lines = body.split('\n')
        clean_lines = []
        for line in lines:
            stripped = line.strip()
            # Skip quoted lines
            if stripped.startswith('>') or 'wrote:' in stripped.lower():
                continue
            clean_lines.append(stripped)
        
        body = ' '.join(clean_lines).strip()
        
        # Very short messages are likely casual
        if len(body) < 150:
            # Common casual acknowledgments
            casual_patterns = [
                r'^(thank you|thanks|thx|ty)\s*(very much|so much|a lot)?[\s\.\!]*$',
                r'^(ok|okay|k)\s*[\.\!]*$',
                r'^(got it|understood|received|noted)\s*[\.\!]*$',
                r'^(will do|sure|alright|sounds good)\s*[\.\!]*$',
                r'^(appreciate it|great|perfect|awesome)\s*[\.\!]*$',
                r'thank you.*will (do|send|provide)',
                r'(will|shall) (send|provide|get back|contact|do it) (soon|shortly|asap)',
            ]
            
            for pattern in casual_patterns:
                if re.search(pattern, body, re.IGNORECASE):
                    return True
        
        return False
    
    def check_missing_info_reply(self, msg_data: Dict[str, Any]) -> Optional[Email]:
        """
        Check if this email is a reply from sender with missing information.
        Enhanced to better detect follow-up emails and prevent duplicate auto-replies.
        """
        sender_email = msg_data['sender_email']
        thread_id = msg_data.get('thread_id')
        is_reply = msg_data.get('is_reply', False)
        
        print(f"[MISSING INFO CHECK] Checking if email from {sender_email} is a missing info reply", flush=True)
        print(f"[MISSING INFO CHECK] Thread ID: {thread_id}, is_reply: {is_reply}", flush=True)
        
        # Enhanced detection: Check if this is a follow-up email
        # If there's no thread_id or it's not marked as a reply, it might be a new inquiry
        if not thread_id and not is_reply:
            print(f"[MISSING INFO CHECK] No thread_id and not marked as reply - likely a new email", flush=True)
            return None
        
        # Try to match by thread_id first
        job = self.db.query(ClearanceJob).filter(
            ClearanceJob.thread_id == thread_id,
        ).order_by(ClearanceJob.created_at.desc()).first()
        
        # If not found, try subject matching
        if not job and msg_data.get('subject', '').lower().startswith('re:'):
            original_subject = msg_data.get('subject', '').lower().replace('re:', '').strip()
            job = self.db.query(ClearanceJob).filter(
                ClearanceJob.subject.ilike(f'%{original_subject}%')
            ).order_by(ClearanceJob.created_at.desc()).first()
        
        if not job:
            # Fallback: Try to find ANY job by thread_id
            job = self.db.query(ClearanceJob).filter(
                ClearanceJob.thread_id == thread_id
            ).order_by(ClearanceJob.created_at.desc()).first()

        if not job:
            print(f"[MISSING INFO CHECK] No matching job found. Not a missing info reply.", flush=True)
            return None
        
        print(f"[MISSING INFO CHECK] Found matching job #{job.id}", flush=True)
        
        # Check if we've already sent a missing_info request to this job
        existing_missing_info_request = self.db.query(EmailResponse).filter(
            EmailResponse.email_id == job.email_id,
            EmailResponse.response_type == "missing_info"
        ).first()
        
        if not existing_missing_info_request:
            print(f"[MISSING INFO CHECK] No missing info request was sent for job #{job.id}, treating as regular follow-up", flush=True)
            # This is a follow-up but we didn't ask for missing info
            # Let it fall through to regular processing but mark it
            return None
        
        print(f"[MISSING INFO CHECK] This is a response to our missing info request", flush=True)
        
        # Check for duplicate
        existing_email = self.db.query(Email).filter(Email.message_id == msg_data['id']).first()
        if existing_email:
            print(f"[MISSING INFO CHECK] Email already exists, skipping creation", flush=True)
            email = existing_email
        else:
            email = self.create_email(
                message_id=msg_data['id'],
                thread_id=msg_data.get('thread_id'),
                sender_email=sender_email,
                sender_name=msg_data.get('sender_name'),
                subject=msg_data.get('subject'),
                body=msg_data.get('body'),
                received_at=self._parse_email_date(msg_data.get('internal_date'))
            )
        
        # If not found, try subject matching
        if not job and msg_data.get('subject', '').lower().startswith('re:'):
            original_subject = msg_data.get('subject', '').lower().replace('re:', '').strip()
            job = self.db.query(ClearanceJob).filter(
                ClearanceJob.subject.ilike(f'%{original_subject}%')
            ).order_by(ClearanceJob.created_at.desc()).first()
        
        if not job:
            # Fallback: Try to find ANY job by thread_id
            job = self.db.query(ClearanceJob).filter(
                ClearanceJob.thread_id == thread_id
            ).order_by(ClearanceJob.created_at.desc()).first()

        if not job:
            print(f"[MISSING INFO CHECK] No matching job found. Not a missing info reply.", flush=True)
            return None
        
        print(f"[MISSING INFO CHECK] Found matching job #{job.id}", flush=True)
        
        # Check for duplicate
        existing_email = self.db.query(Email).filter(Email.message_id == msg_data['id']).first()
        if existing_email:
            print(f"[MISSING INFO CHECK] Email already exists, skipping creation", flush=True)
            email = existing_email
        else:
            email = self.create_email(
                message_id=msg_data['id'],
                thread_id=msg_data.get('thread_id'),
                sender_email=sender_email,
                sender_name=msg_data.get('sender_name'),
                subject=msg_data.get('subject'),
                body=msg_data.get('body'),
                received_at=self._parse_email_date(msg_data.get('internal_date'))
            )
        
        # Build email data with context
        email_data = {
            "email_id": email.id,
            "message_id": email.message_id,
            "thread_id": email.thread_id,
            "sender_email": email.sender_email,
            "sender_name": email.sender_name,
            "subject": email.subject,
            "body": email.body,
            "received_at": email.received_at,
            "is_follow_up": True,
            "missing_fields": job.missing_fields,
            "existing_session_data": {
                "sender_name": job.sender_name,
                "sender_address": job.sender_address,
                "sender_city": job.sender_city,
                "sender_state": job.sender_state,
                "sender_zipcode": job.sender_zipcode,
                "sender_country": job.sender_country,
                "sender_phone": job.sender_phone,
                "recipient_name": job.recipient_name,
                "recipient_address": job.recipient_address,
                "recipient_city": job.recipient_city,
                "recipient_state": job.recipient_state,
                "recipient_zipcode": job.recipient_zipcode,
                "recipient_country": job.recipient_country,
                "recipient_phone": job.recipient_phone,
                "cargo_description": job.cargo_description,
                "cargo_weight": job.cargo_weight,
                "cargo_dimensions": job.cargo_dimensions,
                "cargo_value": job.cargo_value,
                "transport_mode": job.transport_mode,
                "incoterm": job.incoterm,
                "service_type": job.service_type,
            },
            "user_name": settings.user_name,
            "user_position": settings.user_position,
            "company_name": settings.company_name,
            "db_session": self.db  # Pass DB session for AI usage tracking
        }
        
        try:
            # Extract using simple patterns
            simple_extracted = self._extract_simple_fields(msg_data['body'])
            print(f"[SIMPLE EXTRACT] Results: {simple_extracted}", flush=True)
            
            # Use agent for complex extraction
            result = email_agent.process_email(email_data)
            agent_extracted = result.get('extracted_info', {})
            print(f"[AGENT EXTRACT] Results: {agent_extracted}", flush=True)
            
            # MERGE Priority: Agent > Simple
            newly_extracted = {**simple_extracted, **agent_extracted}
            
            # Merge with existing job data (WITH PROTECTION LOGIC)
            self._update_existing_job(job, {"extracted_info": newly_extracted})
            
            email.category = EmailCategory.FREIGHT_QUOTE  # Updated category
            email.is_freight_request = True
            email.is_shipping_request = True  # Keep for backward compatibility
            email.status = EmailStatus.COMPLETED
            email.processed_at = datetime.now()
            
            # Send response
            actual_missing = job.missing_fields
            if job.status == JobStatus.COMPLETE:
                # Custom message if we just appended new items
                if newly_extracted.get('cargo_description') and " + " in str(getattr(job, 'cargo_description', '')):
                    response_message = (
                        "Received! We've added the new cargo details to your freight forwarding request. "
                        "We'll proceed with the updated information. Thanks! 😊"
                    )
                else:
                    response_message = (
                        "Thank you so much for providing the details! 😊 Your freight forwarding request is confirmed. "
                        "We'll process it and get back to you soon!"
                    )
            elif actual_missing:
                readable_fields = [f.replace('_', ' ').title() for f in actual_missing]
                response_message = (
                    f"Thanks for your update! We still need:\n\n• " + 
                    "\n• ".join(readable_fields) +
                    "\n\nPlease reply with these details. Thanks! 😊"
                )
            else:
                response_message = "Thank you for your update! We've updated your freight forwarding request."
            
            self.send_response_email(
                email=email,
                message=response_message,
                response_type="confirmation" if job.status == JobStatus.COMPLETE else "missing_info",
                missing_fields=actual_missing
            )
            
            self.db.commit()
            self.email_service.mark_as_read(email.message_id)
            
            return email
            
        except Exception as e:
            print(f"[MISSING INFO ERROR] {str(e)}", flush=True)
            import traceback
            traceback.print_exc()
            self.db.rollback()
            return None

    def get_clearance_job_by_id(self, job_id: int) -> Optional[ClearanceJob]:
        """Get clearance job by ID"""
        return self.db.query(ClearanceJob).filter(ClearanceJob.id == job_id).first()
    
    def get_shipment_by_id(self, shipment_id: int) -> Optional[ShipmentSession]:
        """Legacy method: Get shipment session by ID (redirects to get_clearance_job_by_id)"""
        return self.get_clearance_job_by_id(shipment_id)