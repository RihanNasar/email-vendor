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
    Email, ShipmentSession, EmailResponse, AgentLog, Vendor,
    EmailStatus, EmailCategory, ShipmentStatus,
    SystemConfig, CustomCategory
)
from app.models.schemas import EmailCreate, EmailCategoryEnum
from app.services.smtp_service import smtp_service
from app.services.query_service import QueryService
from app.agents.graph import email_agent, create_email_agent
from app.config import settings
from app.utils.email_formatter import text_to_html


class EmailService:
    """Service for managing email processing and storage"""
    
    def __init__(self, db: Session):
        self.db = db
        self.email_service = smtp_service
        self.query_service = QueryService(db)
        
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
            if category == "shipping":
                query = query.filter(
                    (Email.category == EmailCategory.SHIPPING_REQUEST) | 
                    (Email.is_shipping_request == True)
                )
            elif category == "query":
                query = query.filter(Email.category == EmailCategory.LOGISTICS_INQUIRY)
                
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
            messages = self.email_service.get_unread_messages(max_results=max_emails)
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
                
                # Check if this is a vendor reply
                vendor_reply = self.check_vendor_reply(msg_data)
                if vendor_reply:
                    processed_emails.append(vendor_reply)
                    continue
                
                # Check if this is a sender replying with missing information
                missing_info_reply = self.check_missing_info_reply(msg_data)
                if missing_info_reply:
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

    def _is_shipping_heuristic(self, subject: str, body: str) -> bool:
        """
        Hard rule check to catch Shipping Requests that AI might miss due to formatting.
        Updated to catch Forwarding and Airport Codes.
        """
        keywords = [
            r"request for (?:rate|quote|quotation)",
            r"freight quote",
            r"shipping request",
            r"customs clearance",
            r"container",
            r"reefer",
            r"commodity:",
            r"door to door",
            r"\bist\b", r"\bruh\b", r"\bdxb\b", r"\blhr\b", r"\bjed\b",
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
                attachment_results = attachment_service.process_multiple_attachments(
                    attachments=attachments,
                    context="shipment request"
                )
                
                if attachment_results['processed_count'] > 0:
                    attachment_data = attachment_results
                    print(f"[ATTACHMENT PROCESSING] Successfully processed {attachment_results['processed_count']} attachments", flush=True)
                    
                    # Store attachment metadata in email
                    email.attachment_count = len(attachments)
                    email.attachment_info = {
                        'files': [{'filename': att['filename'], 'size': att['size']} for att in attachments]
                    }
                    self.db.commit()
            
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
                for te in thread_emails:
                    thread_context.append({
                        'email_id': te.id,
                        'subject': te.subject,
                        'sender_email': te.sender_email,
                        'body': te.body[:500],
                        'category': te.category.value if te.category else None,
                        'is_shipping_request': te.is_shipping_request
                    })
            
            # Check heuristics
            heuristic_shipping = self._is_shipping_heuristic(email.subject, email.body)
            final_is_shipping_related = is_shipping_related or heuristic_shipping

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
                "is_shipping_related": final_is_shipping_related,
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
            
            # SHIPPING REQUEST (can have custom category)
            elif result['is_shipping_request'] or category_str == "shipping_request" or (heuristic_shipping and category_str == "other"):
                email.category = EmailCategory.SHIPPING_REQUEST
                email.is_shipping_request = True
                print(f"[ROUTER] Email #{email.id} TYPE: SHIPPING REQUEST.", flush=True)
                self._handle_shipping_request(email, result)
            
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

    def _refine_package_description(self, current_desc: str, new_info: str) -> str:
        """
        Uses AI to intelligently merge package descriptions.
        """
        if not self.llm:
             # Fallback if AI not available
             return f"{current_desc} + {new_info}"

        try:
            prompt = ChatPromptTemplate.from_messages([
                ("system", """You are a logistics data cleaning agent.
                Your job is to merge a 'Current Description' and 'New Information' into a single, clean, professional package description.
                
                Rules:
                1. Remove redundant or duplicate information (e.g. "20' Reefer" and "20 ft container" -> "20' Reefer").
                2. Consolidate items into a clean list.
                3. Keep specific quantities (e.g. "1kg Dates").
                4. Maintain temperature requirements if mentioned.
                5. Output ONLY the final string. No explanations.
                """),
                ("human", f"Current Description: {current_desc}\nNew Information: {new_info}\n\nMerged Description:")
            ])
            
            response = self.llm.invoke(prompt.format())
            return response.content.strip()
        except Exception as e:
            print(f"[AI REFINE ERROR] {e}", flush=True)
            return f"{current_desc} + {new_info}"

    def _handle_shipping_request(self, email: Email, result: Dict[str, Any]):
        """Helper to handle the creation/update logic for shipping requests"""
        
        # 1. EXTRACT regex fields
        simple_extracted = self._extract_simple_fields(email.body)
        
        # 2. EXTRACT AI fields
        agent_extracted = result.get('extracted_info', {})
        
        # 3. MERGE STRATEGY: AI TAKES PRIORITY
        merged_info = {**simple_extracted, **agent_extracted}
        
        print(f"[MERGE] Regex found: {list(simple_extracted.keys())}", flush=True)
        print(f"[MERGE] AI found: {list(agent_extracted.keys())}", flush=True)
        
        # 4. FIND EXISTING SHIPMENT - Try multiple strategies
        existing_shipment = self._find_related_shipment(email, merged_info)
        
        should_send_reply = True
        
        if existing_shipment:
            print(f"[SHIPMENT] Found existing shipment #{existing_shipment.id} for thread {email.thread_id}", flush=True)
            self._update_existing_shipment(existing_shipment, {"extracted_info": merged_info})
            
            # Check if we've already sent an acknowledgment to this thread
            # Only send reply if:
            # 1. Missing info was requested (response_type = "missing_info")
            # 2. This is a new follow-up providing that info
            existing_responses = self.db.query(EmailResponse).filter(
                EmailResponse.email_id == existing_shipment.email_id
            ).all()
            
            if existing_responses:
                # Check if there's a confirmation response (initial acknowledgment)
                has_confirmation = any(r.response_type == "confirmation" for r in existing_responses)
                # Check if there's a missing_info request
                has_missing_info_request = any(r.response_type == "missing_info" for r in existing_responses)
                
                if has_confirmation and not has_missing_info_request:
                    # Already sent confirmation, this is a follow-up with more info
                    # Don't send another auto-reply unless explicitly needed
                    should_send_reply = False
                    print(f"[AUTO-REPLY SKIP] Shipment #{existing_shipment.id} already acknowledged, skipping auto-reply for follow-up", flush=True)
                elif has_missing_info_request:
                    # Missing info was requested, and sender is providing it
                    # Send a thank you/confirmation only if status changed to complete
                    if not result['is_complete']:
                        should_send_reply = False
                        print(f"[AUTO-REPLY SKIP] Still missing info for shipment #{existing_shipment.id}, not sending duplicate request", flush=True)
        else:
            print(f"[SHIPMENT] Creating new shipment for thread {email.thread_id}", flush=True)
            self.create_shipment_session(
                email=email,
                extracted_info=merged_info,
                missing_fields=result['missing_fields'],
                is_complete=result['is_complete']
            )
            # Always send reply for new shipments
            should_send_reply = True
        
        # Send response email only if appropriate
        if should_send_reply and result.get('response_message'):
            self.send_response_email(
                email=email,
                message=result['response_message'],
                response_type="missing_info" if not result['is_complete'] else "confirmation",
                missing_fields=result['missing_fields']
            )
        elif not should_send_reply:
            print(f"[AUTO-REPLY SKIP] Conditional check prevented auto-reply for email #{email.id}", flush=True)
        
        email.status = EmailStatus.COMPLETED

    def _find_related_shipment(self, email: Email, extracted_info: Dict[str, Any]) -> Optional[ShipmentSession]:
        """
        Find existing shipment using multiple strategies:
        1. Thread ID matching (existing behavior)
        2. Shipment reference numbers (HS code, tracking number, booking number, etc.)
        3. Subject line similarity (for follow-up emails with similar subjects)
        """
        from sqlalchemy import or_
        
        # Strategy 1: Thread ID match (most reliable)
        if email.thread_id:
            shipment = self.db.query(ShipmentSession).filter(
                ShipmentSession.thread_id == email.thread_id
            ).first()
            if shipment:
                print(f"[SHIPMENT MATCH] Found by thread_id: {email.thread_id}", flush=True)
                return shipment
        
        # Strategy 2: Shipment reference numbers (HS code, tracking, booking, etc.)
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
                conditions.append(getattr(ShipmentSession, field_name) == field_value)
        
        if conditions:
            shipment = self.db.query(ShipmentSession).filter(or_(*conditions)).first()
            if shipment:
                matched_field = next((k for k, v in reference_fields.items() if v), None)
                print(f"[SHIPMENT MATCH] Found by reference field '{matched_field}': {reference_fields.get(matched_field)}", flush=True)
                return shipment
        
        # Strategy 3: Subject line similarity (for same vendor follow-ups)
        # Look for shipments with similar subject from same sender within last 30 days
        if email.subject and len(email.subject) > 10:
            # Extract key parts of subject (remove Re:, Fwd:, etc.)
            subject_clean = re.sub(r'^(re|fwd|fw):\s*', '', email.subject.lower()).strip()
            
            # Find recent shipments from same sender with similar subject
            from datetime import timedelta
            recent_date = datetime.utcnow() - timedelta(days=30)
            
            potential_matches = self.db.query(ShipmentSession).join(Email).filter(
                Email.sender_email == email.sender_email,
                ShipmentSession.created_at >= recent_date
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
                            print(f"[SHIPMENT MATCH] Found by subject similarity ({similarity:.2f}): {potential.subject}", flush=True)
                            return potential
        
        print(f"[SHIPMENT MATCH] No existing shipment found, will create new", flush=True)
        return None

    def _update_existing_shipment(self, shipment: ShipmentSession, result: Dict[str, Any]):
        """Update existing shipment with new information from forwarded/reply emails"""
        extracted = result.get('extracted_info', {})
        
        for field, value in extracted.items():
            if value:
                current_value = getattr(shipment, field, None)
                
                if field == 'package_description' and current_value:
                    # --- SMART AI MERGE ---
                    if value.lower() not in current_value.lower():
                        refined_desc = self._refine_package_description(current_value, value)
                        setattr(shipment, field, refined_desc)
                        print(f"[SHIPMENT UPDATE] Refined {field}: {refined_desc}", flush=True)
                
                elif field in ['sender_city', 'sender_address', 'sender_country', 'sender_name',
                               'recipient_city', 'recipient_address', 'recipient_country', 'recipient_name'] and current_value:
                     # Protect existing location info from being overwritten by subject line parsing
                     print(f"[SESSION PROTECT] Keeping existing {field}: {current_value}. Ignoring new value: {value}", flush=True)
                     pass
                
                elif field in ['hs_code', 'tracking_number', 'booking_number', 'reference_number', 'bill_of_lading']:
                    # Always update reference fields if they're empty or if new value is different
                    if not current_value or current_value != value:
                        setattr(shipment, field, value)
                        print(f"[SHIPMENT UPDATE] Updated reference {field}: {value}", flush=True)
                
                elif value != current_value:
                    # Default update behavior for other fields
                    setattr(shipment, field, value)
                    print(f"[SHIPMENT UPDATE] Updated {field} with value: {value}", flush=True)
        
        # Recalculate missing fields
        required_fields = ['package_description']
        if not (shipment.sender_city or shipment.sender_address): required_fields.append('sender_city')
        if not (shipment.recipient_city or shipment.recipient_address): required_fields.append('recipient_city')
        
        missing = [f for f in required_fields if not getattr(shipment, f, None)]
        shipment.missing_fields = missing
        
        if not missing:
            shipment.status = ShipmentStatus.COMPLETE
            shipment.completed_at = datetime.now()
        
        shipment.updated_at = datetime.now()
        self.db.commit()
    
    def create_shipment_session(
        self,
        email: Email,
        extracted_info: Dict[str, Any],
        missing_fields: List[str],
        is_complete: bool
    ) -> ShipmentSession:
        """Create a shipment session from extracted information"""
        
        status = ShipmentStatus.COMPLETE if is_complete else ShipmentStatus.INCOMPLETE
        
        shipment = ShipmentSession(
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
            package_weight=extracted_info.get('package_weight'),
            package_dimensions=extracted_info.get('package_dimensions'),
            package_description=extracted_info.get('package_description'),
            package_value=extracted_info.get('package_value'),
            service_type=extracted_info.get('service_type'),
            # Shipment reference fields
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
        
        self.db.add(shipment)
        self.db.commit()
        self.db.refresh(shipment)
        
        print(f"[SHIPMENT CREATED] ID: {shipment.id}, Status: {status}, Missing: {missing_fields}", flush=True)
        if any([extracted_info.get(f) for f in ['hs_code', 'tracking_number', 'booking_number', 'reference_number', 'bill_of_lading']]):
            refs = {k: extracted_info.get(k) for k in ['hs_code', 'tracking_number', 'booking_number', 'reference_number', 'bill_of_lading'] if extracted_info.get(k)}
            print(f"[SHIPMENT CREATED] References: {refs}", flush=True)
        
        return shipment
    
    def send_response_email(
        self,
        email: Email,
        message: str,
        response_type: str,
        missing_fields: Optional[List[str]] = None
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
                references=references_header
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
    
    def get_shipment_sessions(
        self,
        status: Optional[ShipmentStatus] = None,
        limit: int = 100
    ) -> List[ShipmentSession]:
        """Get shipment sessions with optional status filter"""
        
        query = self.db.query(ShipmentSession)
        
        if status:
            query = query.filter(ShipmentSession.status == status)
        
        return query.order_by(ShipmentSession.created_at.desc()).limit(limit).all()
    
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
        
        session = self.db.query(ShipmentSession).filter(
            ShipmentSession.vendor_id == vendor.id,
            ShipmentSession.vendor_replied_at == None,
            ShipmentSession.vendor_notified_at != None
        ).order_by(ShipmentSession.vendor_notified_at.desc()).first()
        
        if not session:
            print(f"[VENDOR CHECK] No pending sessions found for vendor {vendor.name}", flush=True)
            return None
        
        print(f"[VENDOR CHECK] Found session #{session.id} to update", flush=True)
        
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
        
        session.vendor_replied_at = datetime.now()
        session.vendor_reply_message_id = email.message_id
        session.vendor_reply_content = msg_data['body']
        session.updated_at = datetime.now()
        
        self.db.commit()
        
        print(f"[VENDOR REPLY] Vendor {vendor.name} replied to session #{session.id}", flush=True)
        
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
        session = self.db.query(ShipmentSession).filter(
            ShipmentSession.thread_id == thread_id,
        ).order_by(ShipmentSession.created_at.desc()).first()
        
        # If not found, try subject matching
        if not session and msg_data.get('subject', '').lower().startswith('re:'):
            original_subject = msg_data.get('subject', '').lower().replace('re:', '').strip()
            session = self.db.query(ShipmentSession).filter(
                ShipmentSession.subject.ilike(f'%{original_subject}%')
            ).order_by(ShipmentSession.created_at.desc()).first()
        
        if not session:
            # Fallback: Try to find ANY session by thread_id
            session = self.db.query(ShipmentSession).filter(
                ShipmentSession.thread_id == thread_id
            ).order_by(ShipmentSession.created_at.desc()).first()

        if not session:
            print(f"[MISSING INFO CHECK] No matching session found. Not a missing info reply.", flush=True)
            return None
        
        print(f"[MISSING INFO CHECK] Found matching session #{session.id}", flush=True)
        
        # Check if we've already sent a missing_info request to this session
        existing_missing_info_request = self.db.query(EmailResponse).filter(
            EmailResponse.email_id == session.email_id,
            EmailResponse.response_type == "missing_info"
        ).first()
        
        if not existing_missing_info_request:
            print(f"[MISSING INFO CHECK] No missing info request was sent for session #{session.id}, treating as regular follow-up", flush=True)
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
        if not session and msg_data.get('subject', '').lower().startswith('re:'):
            original_subject = msg_data.get('subject', '').lower().replace('re:', '').strip()
            session = self.db.query(ShipmentSession).filter(
                ShipmentSession.subject.ilike(f'%{original_subject}%')
            ).order_by(ShipmentSession.created_at.desc()).first()
        
        if not session:
            # Fallback: Try to find ANY session by thread_id
            session = self.db.query(ShipmentSession).filter(
                ShipmentSession.thread_id == thread_id
            ).order_by(ShipmentSession.created_at.desc()).first()

        if not session:
            print(f"[MISSING INFO CHECK] No matching session found. Not a missing info reply.", flush=True)
            return None
        
        print(f"[MISSING INFO CHECK] Found matching session #{session.id}", flush=True)
        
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
            "missing_fields": session.missing_fields,
            "existing_session_data": {
                "sender_name": session.sender_name,
                "sender_address": session.sender_address,
                "sender_city": session.sender_city,
                "sender_state": session.sender_state,
                "sender_zipcode": session.sender_zipcode,
                "sender_country": session.sender_country,
                "sender_phone": session.sender_phone,
                "recipient_name": session.recipient_name,
                "recipient_address": session.recipient_address,
                "recipient_city": session.recipient_city,
                "recipient_state": session.recipient_state,
                "recipient_zipcode": session.recipient_zipcode,
                "recipient_country": session.recipient_country,
                "recipient_phone": session.recipient_phone,
                "package_description": session.package_description,
                "package_weight": session.package_weight,
                "package_dimensions": session.package_dimensions,
                "package_value": session.package_value,
                "service_type": session.service_type,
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
            
            # Merge with existing session data (WITH PROTECTION LOGIC)
            self._update_existing_shipment(session, {"extracted_info": newly_extracted})
            
            email.category = EmailCategory.SHIPPING_REQUEST
            email.is_shipping_request = True
            email.status = EmailStatus.COMPLETED
            email.processed_at = datetime.now()
            
            # Send response
            actual_missing = session.missing_fields
            if session.status == ShipmentStatus.COMPLETE:
                # Custom message if we just appended new items
                if newly_extracted.get('package_description') and " + " in str(getattr(session, 'package_description', '')):
                    response_message = (
                        "Received! We've added the new items to your shipment request. "
                        "We'll proceed with the updated details. Thanks! 😊"
                    )
                else:
                    response_message = (
                        "Thank you so much for providing the details! 😊 Your shipment request is confirmed. "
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
                response_message = "Thank you for your update! We've updated your shipment details."
            
            self.send_response_email(
                email=email,
                message=response_message,
                response_type="confirmation" if session.status == ShipmentStatus.COMPLETE else "missing_info",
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

    def get_shipment_by_id(self, shipment_id: int) -> Optional[ShipmentSession]:
        """Get shipment session by ID"""
        return self.db.query(ShipmentSession).filter(ShipmentSession.id == shipment_id).first()