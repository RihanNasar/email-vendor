"""
Automatic Email Reply Workflow Service

Handles automatic workflows for:
1. Freight Forwarding - requests missing information about cargo/shipment
2. Customs Clearance - requests missing documents (BOL, invoice, packing list)
"""
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Any
from sqlalchemy.orm import Session
from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate

from app.models.models import (
    Email, ClearanceJob, EmailResponse, JobStatus, EmailCategory
)
from app.config import settings
from app.services.smtp_service import smtp_service


class WorkflowService:
    """Service for handling automatic freight/customs workflows"""
    
    # Required fields for freight forwarding
    FREIGHT_REQUIRED_FIELDS = [
        'cargo_description',
        'cargo_weight',
        'cargo_dimensions',
        'sender_city',
        'sender_country',
        'recipient_city',
        'recipient_country',
        'transport_mode'
    ]
    
    # Optional but important freight fields
    FREIGHT_OPTIONAL_FIELDS = [
        'cargo_value',
        'sender_address',
        'recipient_address',
        'incoterm',
        'hs_code',
        'service_type'
    ]
    
    # Required documents for customs clearance
    CUSTOMS_REQUIRED_DOCUMENTS = [
        'Commercial Invoice',
        'Packing List',
        'Bill of Lading',
    ]
    
    # Optional customs documents
    CUSTOMS_OPTIONAL_DOCUMENTS = [
        'Certificate of Origin',
        'Import License',
        'Customs Declaration'
    ]
    
    def __init__(self, db: Session):
        self.db = db
        self.smtp_service = smtp_service
        self.llm = None
        
        if settings.openai_api_key:
            try:
                self.llm = ChatOpenAI(
                    model="gpt-4o-mini",
                    temperature=0.3,
                    api_key=settings.openai_api_key
                )
            except Exception as e:
                print(f"[WORKFLOW] Failed to initialize LLM: {e}", flush=True)
    
    def determine_workflow_type(self, email: Email, job: ClearanceJob) -> str:
        """
        Determine if this is freight forwarding or customs clearance workflow
        
        Returns:
            'freight' - Freight forwarding workflow (needs cargo/location details)
            'customs' - Customs clearance workflow (needs documents)
            'mixed' - Both freight and customs
        """
        # Check email category - category takes priority
        is_clearance_request = email.category in [
            EmailCategory.CLEARANCE_REQUEST,
            EmailCategory.DOCUMENTATION
        ]
        
        is_customs_inquiry = email.category == EmailCategory.CUSTOMS_INQUIRY
        
        is_freight_quote = email.category == EmailCategory.FREIGHT_QUOTE
        
        # For clearance_request, prioritize customs workflow (documents)
        # even if some freight fields are missing
        if is_clearance_request:
            # Check if documents are attached
            has_documents = email.attachment_count and email.attachment_count > 0
            if has_documents:
                return 'customs'  # Focus on documents first
            return 'customs'  # Still customs even without documents
        
        # For customs inquiry, it's purely customs
        if is_customs_inquiry:
            return 'customs'
        
        # For freight quote, it's purely freight
        if is_freight_quote:
            return 'freight'
        
        # For other cases, check indicators
        # NOTE: Only count attachments as customs indicators if email is NOT a freight quote
        # because freight quotes may have product photos/specs that aren't customs docs
        has_customs_indicators = any([
            job.customs_status,
            job.bond_required,
            job.duties_paid,
            job.required_documents
        ])
        
        has_freight_indicators = any([
            job.transport_mode,
            job.incoterm,
            job.cargo_description,
            job.sender_city or job.recipient_city
        ])
        
        # If we have freight indicators but no strong customs indicators, it's freight
        # Mixed workflow should only be used when explicitly needed for both services
        if has_customs_indicators and has_freight_indicators:
            return 'mixed'
        elif has_customs_indicators:
            return 'customs'
        else:
            return 'freight'
    
    def check_freight_completeness(self, job: ClearanceJob) -> Tuple[bool, List[str]]:
        """
        Check if all required freight information is present
        
        Returns:
            (is_complete, missing_fields)
        """
        missing = []
        
        for field in self.FREIGHT_REQUIRED_FIELDS:
            value = getattr(job, field, None)
            
            # Special handling for location fields (city OR address is acceptable)
            if field == 'sender_city' and (job.sender_city or job.sender_address):
                continue
            if field == 'recipient_city' and (job.recipient_city or job.recipient_address):
                continue
            
            if not value:
                missing.append(field)
        
        return (len(missing) == 0, missing)
    
    def check_customs_completeness(self, job: ClearanceJob, email: Email) -> Tuple[bool, List[str]]:
        """
        Check if all required customs documents are present
        
        Uses both filename patterns AND AI-identified document types from content analysis
        
        Returns:
            (is_complete, missing_documents)
        """
        # Get all attachments for this email thread
        thread_emails = self.db.query(Email).filter(
            Email.thread_id == email.thread_id
        ).all()
        
        # Collect all attachment names and full attachment info
        all_attachments = []
        all_attachment_details = []
        for e in thread_emails:
            if e.attachment_info:
                # Handle both dict format {'files': [...]} and list format
                files_list = []
                if isinstance(e.attachment_info, dict):
                    files_list = e.attachment_info.get('files', [])
                elif isinstance(e.attachment_info, list):
                    files_list = e.attachment_info
                
                for att in files_list:
                    # Handle both dict and string formats
                    if isinstance(att, dict):
                        filename = att.get('filename', '').lower()
                        content_type = att.get('content_type', '')
                        # Get AI analysis if available
                        analysis = att.get('analysis', {})
                        ai_doc_type = None
                        if isinstance(analysis, dict):
                            ai_doc_type = analysis.get('document_type', '').lower()
                    elif isinstance(att, str):
                        filename = att.lower()
                        content_type = ''
                        ai_doc_type = None
                    else:
                        continue
                    
                    all_attachments.append(filename)
                    all_attachment_details.append({
                        'email_id': e.id,
                        'filename': filename,
                        'content_type': content_type,
                        'ai_doc_type': ai_doc_type,
                        'attachment_data': att
                    })
        
        missing_docs = []
        found_docs = {}
        
        for required_doc in self.CUSTOMS_REQUIRED_DOCUMENTS:
            # Special handling for "Bill of Lading / Packing List" - either one satisfies the requirement
            if '/' in required_doc:
                alternatives = [alt.strip() for alt in required_doc.split('/')]
                found_alternative = False
                
                for alt_doc in alternatives:
                    # Check AI-identified type
                    ai_matches = [
                        att for att in all_attachment_details
                        if att.get('ai_doc_type') and self._is_document_type_match(alt_doc, att['ai_doc_type'])
                    ]
                    
                    if ai_matches:
                        found_docs[required_doc] = ai_matches[0]
                        print(f"[WORKFLOW CUSTOMS] Found {alt_doc} (satisfies '{required_doc}'): {ai_matches[0]['filename']} (AI-identified)", flush=True)
                        found_alternative = True
                        break
                    
                    # Fallback to filename keywords
                    doc_keywords = self._get_document_keywords(alt_doc)
                    filename_matches = [
                        att for att in all_attachment_details
                        if any(keyword in att['filename'] for keyword in doc_keywords)
                    ]
                    
                    if filename_matches:
                        found_docs[required_doc] = filename_matches[0]
                        print(f"[WORKFLOW CUSTOMS] Found {alt_doc} (satisfies '{required_doc}'): {filename_matches[0]['filename']} (filename pattern)", flush=True)
                        found_alternative = True
                        break
                
                if not found_alternative:
                    missing_docs.append(required_doc)
            else:
                # Normal single document requirement
                # First, try to match by AI-identified document type (more accurate)
                ai_matches = [
                    att for att in all_attachment_details
                    if att.get('ai_doc_type') and self._is_document_type_match(required_doc, att['ai_doc_type'])
                ]
                
                if ai_matches:
                    found_docs[required_doc] = ai_matches[0]
                    print(f"[WORKFLOW CUSTOMS] Found {required_doc}: {ai_matches[0]['filename']} (AI-identified)", flush=True)
                    continue
                
                # Fallback to filename keyword matching
                doc_keywords = self._get_document_keywords(required_doc)
                filename_matches = [
                    att for att in all_attachment_details
                    if any(keyword in att['filename'] for keyword in doc_keywords)
                ]
                
                if filename_matches:
                    found_docs[required_doc] = filename_matches[0]
                    print(f"[WORKFLOW CUSTOMS] Found {required_doc}: {filename_matches[0]['filename']} (filename pattern)", flush=True)
                else:
                    missing_docs.append(required_doc)
        
        # If documents are found, analyze them and extract data
        # Extract data from ANY documents found, even if some are missing
        if found_docs:
            print(f"[WORKFLOW CUSTOMS] Found {len(found_docs)} document(s), analyzing contents...", flush=True)
            self._analyze_customs_documents(job, found_docs)
        
        return (len(missing_docs) == 0, missing_docs)
    
    def _is_document_type_match(self, required_doc: str, ai_doc_type: str) -> bool:
        """Check if AI-identified document type matches required document"""
        # Normalize strings for comparison
        required = required_doc.lower().replace(' ', '').replace('_', '')
        ai_type = ai_doc_type.lower().replace(' ', '').replace('_', '')
        
        # Direct match
        if required in ai_type or ai_type in required:
            return True
        
        # Specific mappings
        mappings = {
            'commercialinvoice': ['invoice', 'commercial', 'commercialinvoice'],
            'packinglist': ['packing', 'packinglist', 'packlist'],
            'billoflading': ['bill', 'lading', 'billoflading', 'bol', 'b/l'],
            'certificateoforigin': ['certificate', 'origin', 'certificateoforigin', 'coo'],
            'airwaybill': ['airway', 'awb', 'airwaybill']
        }
        
        for required_key, variations in mappings.items():
            if required_key in required:
                return any(v in ai_type for v in variations)
        
        return False
    
    def _get_document_keywords(self, document_type: str) -> List[str]:
        """Get keywords to search for in attachment filenames (fallback method)"""
        keywords_map = {
            'Bill of Lading': ['bill', 'lading', 'bol', 'b/l', 'bl', 'awb', 'airway'],
            'Commercial Invoice': ['invoice', 'inv', 'commercial', '-ci', '_ci', 'ci-', 'ci_', 'ci.', ' ci'],
            'Packing List': ['packing', 'pack list', 'packing list', 'pl', 'pack_list', '-pl', '_pl', 'pl-', 'pl_', 'pl.', ' pl'],
            'Certificate of Origin': ['certificate', 'origin', 'coo', 'c/o', '-co', '_co', 'co-', 'co_'],
            'Import License': ['license', 'licence', 'import'],
            'Customs Declaration': ['declaration', 'customs', 'entry']
        }
        return keywords_map.get(document_type, [document_type.lower()])
    def _analyze_customs_documents(self, job: ClearanceJob, found_docs: Dict[str, Dict]) -> None:
        """
        Analyze customs documents and extract data to update the job
        
        This uses AI to extract relevant information from:
        - Bill of Lading: tracking numbers, cargo details, shipper/consignee
        - Commercial Invoice: cargo value, HS codes, item descriptions
        - Packing List: cargo dimensions, weights, item quantities
        """
        try:
            # Import services here to avoid circular imports
            from app.services.attachment_service import AttachmentService
            import base64
            attachment_service = AttachmentService()
            
            # Initialize dictionary for extracted data
            all_extracted_data = {
                'shipper_name': None,
                'shipper_city': None,
                'shipper_country': None,
                'shipper_address': None,
                'consignee_name': None,
                'consignee_city': None,
                'consignee_country': None,
                'consignee_address': None,
                'cargo_description': None,
                'cargo_weight': None,
                'cargo_value': None,
                'cargo_dimensions': None,
                'hs_code': None,
                'tracking_number': None,
                'bill_of_lading': None,
                'booking_number': None,
            }
            
            # Get all emails in thread to access attachments
            thread_emails = self.db.query(Email).filter(
                Email.thread_id == job.thread_id
            ).all()
            
            for doc_type, attachment_detail in found_docs.items():
                print(f"[WORKFLOW ANALYZE] Processing {doc_type}: {attachment_detail['filename']}", flush=True)
                
                # Find the email containing this attachment
                email = next((e for e in thread_emails if e.id == attachment_detail['email_id']), None)
                if not email or not email.attachment_info:
                    print(f"[WORKFLOW ANALYZE] Email #{attachment_detail['email_id']} or attachment_info not found", flush=True)
                    continue
                
                # Get files list
                files_list = email.attachment_info.get('files', []) if isinstance(email.attachment_info, dict) else email.attachment_info
                
                # Find the specific attachment by filename (case-insensitive)
                target_filename = attachment_detail['filename'].lower()
                target_attachment = None
                for att in files_list:
                    if isinstance(att, dict):
                        att_filename = att.get('filename', '').lower()
                        if att_filename == target_filename:
                            target_attachment = att
                            break
                
                if not target_attachment:
                    print(f"[WORKFLOW ANALYZE] Attachment not found in email #{attachment_detail['email_id']}: {attachment_detail['filename']}", flush=True)
                    continue
                
                # Get base64 file data
                file_data_b64 = target_attachment.get('data') or target_attachment.get('content')
                if not file_data_b64:
                    print(f"[WORKFLOW ANALYZE] No file data for {attachment_detail['filename']}", flush=True)
                    continue
                
                # Decode base64 to bytes
                try:
                    file_bytes = base64.b64decode(file_data_b64)
                    print(f"[WORKFLOW ANALYZE] Decoded {len(file_bytes)} bytes from {attachment_detail['filename']}", flush=True)
                except Exception as decode_error:
                    print(f"[WORKFLOW ANALYZE] Failed to decode: {decode_error}", flush=True)
                    continue
                
                # Get context and content type
                context = self._get_document_context(doc_type)
                content_type = target_attachment.get('content_type', 'application/pdf')
                
                # Process the document
                try:
                    extracted_info = attachment_service.process_document_attachment(
                        file_data=file_bytes,
                        filename=attachment_detail['filename'],
                        content_type=content_type,
                        context=context
                    )
                    
                    if extracted_info and isinstance(extracted_info, dict):
                        # Get the analysis results
                        analysis = extracted_info.get('analysis', {})
                        if isinstance(analysis, dict):
                            print(f"[WORKFLOW ANALYZE] Extracted data from {attachment_detail['filename']}: {list(analysis.keys())}", flush=True)
                            
                            # Merge extracted data (don't overwrite existing values)
                            for key, value in analysis.items():
                                if value and not all_extracted_data.get(key):
                                    all_extracted_data[key] = value
                
                except Exception as process_error:
                    print(f"[WORKFLOW ANALYZE] Error processing {attachment_detail['filename']}: {process_error}", flush=True)
                    import traceback
                    traceback.print_exc()
            
            # Update job with extracted data
            updated_fields = []
            for field, value in all_extracted_data.items():
                if value and not getattr(job, field, None):
                    setattr(job, field, value)
                    updated_fields.append(field)
                    print(f"[WORKFLOW ANALYZE] Updated {field}: {value}", flush=True)
            
            if updated_fields:
                job.updated_at = datetime.utcnow()
                self.db.commit()
                print(f"[WORKFLOW ANALYZE] Successfully updated {len(updated_fields)} fields from documents", flush=True)
            else:
                print(f"[WORKFLOW ANALYZE] No new fields to update", flush=True)
        
        except Exception as e:
            print(f"[WORKFLOW ANALYZE] Error analyzing documents: {e}", flush=True)
            import traceback
            traceback.print_exc()
    
    def _get_document_context(self, document_type: str) -> str:
        """Get AI context for document type"""
        context_map = {
            'Bill of Lading': 'freight forwarding request',
            'Commercial Invoice': 'invoice',
            'Packing List': 'packing list'
        }
        return context_map.get(document_type, 'document')
    
    def process_workflow(self, email: Email, job: ClearanceJob) -> Optional[EmailResponse]:
        """
        Main workflow processing method
        
        Checks completeness and sends automatic reply if needed
        
        Returns:
            EmailResponse if reply was sent, None otherwise
        """
        workflow_type = self.determine_workflow_type(email, job)
        print(f"[WORKFLOW] Processing {workflow_type} workflow for job #{job.id}", flush=True)
        
        # Check if we've already sent a missing info request recently
        recent_missing_info = self.db.query(EmailResponse).filter(
            EmailResponse.email_id == email.id,
            EmailResponse.response_type.in_(['missing_info', 'missing_documents'])
        ).first()
        
        if recent_missing_info:
            print(f"[WORKFLOW] Already sent missing info request for email #{email.id}", flush=True)
            return None
        
        if workflow_type == 'freight':
            return self._process_freight_workflow(email, job)
        elif workflow_type == 'customs':
            return self._process_customs_workflow(email, job)
        elif workflow_type == 'mixed':
            return self._process_mixed_workflow(email, job)
        
        return None
    
    def _process_freight_workflow(self, email: Email, job: ClearanceJob) -> Optional[EmailResponse]:
        """Handle freight forwarding workflow"""
        is_complete, missing_fields = self.check_freight_completeness(job)
        
        if is_complete:
            print(f"[WORKFLOW FREIGHT] All required fields present for job #{job.id}", flush=True)
            job.status = JobStatus.DOCUMENTATION_PENDING
            job.missing_fields = []
            self.db.commit()
            return None
        
        print(f"[WORKFLOW FREIGHT] Missing fields for job #{job.id}: {missing_fields}", flush=True)
        
        # Update job with missing fields
        job.missing_fields = missing_fields
        job.missing_info_updated_at = datetime.utcnow()
        self.db.commit()
        
        # Generate and send automatic reply
        reply_message = self._generate_freight_missing_info_message(missing_fields, job)
        
        return self._send_automatic_reply(
            email=email,
            job=job,
            message=reply_message,
            response_type='missing_info',
            missing_fields=missing_fields
        )
    
    def _process_customs_workflow(self, email: Email, job: ClearanceJob) -> Optional[EmailResponse]:
        """Handle customs clearance workflow"""
        is_complete, missing_docs = self.check_customs_completeness(job, email)
        
        if is_complete:
            print(f"[WORKFLOW CUSTOMS] All required documents present for job #{job.id}", flush=True)
            job.status = JobStatus.SUBMITTED
            job.required_documents = self.CUSTOMS_REQUIRED_DOCUMENTS
            self.db.commit()
            
            # Send thank you confirmation message
            thank_you_message = self._generate_completion_message(job)
            return self._send_automatic_reply(
                email=email,
                job=job,
                message=thank_you_message,
                response_type='confirmation',
                missing_fields=[]
            )
        
        print(f"[WORKFLOW CUSTOMS] Missing documents for job #{job.id}: {missing_docs}", flush=True)
        
        # Update job with missing documents
        job.required_documents = missing_docs
        job.missing_info_updated_at = datetime.utcnow()
        self.db.commit()
        
        # Generate and send automatic reply
        reply_message = self._generate_customs_missing_docs_message(missing_docs, job)
        
        return self._send_automatic_reply(
            email=email,
            job=job,
            message=reply_message,
            response_type='missing_documents',
            missing_fields=missing_docs
        )
    
    def _process_mixed_workflow(self, email: Email, job: ClearanceJob) -> Optional[EmailResponse]:
        """Handle mixed freight + customs workflow"""
        freight_complete, missing_fields = self.check_freight_completeness(job)
        customs_complete, missing_docs = self.check_customs_completeness(job, email)
        
        if freight_complete and customs_complete:
            print(f"[WORKFLOW MIXED] All requirements met for job #{job.id}", flush=True)
            job.status = JobStatus.SUBMITTED
            job.missing_fields = []
            job.required_documents = self.CUSTOMS_REQUIRED_DOCUMENTS
            self.db.commit()
            return None
        
        # Combine missing items
        all_missing = []
        if missing_fields:
            all_missing.extend(missing_fields)
        if missing_docs:
            all_missing.extend([f"Document: {doc}" for doc in missing_docs])
        
        print(f"[WORKFLOW MIXED] Missing items for job #{job.id}: {all_missing}", flush=True)
        
        # Update job
        job.missing_fields = missing_fields
        job.required_documents = missing_docs
        job.missing_info_updated_at = datetime.utcnow()
        self.db.commit()
        
        # Generate combined message
        reply_message = self._generate_mixed_missing_info_message(
            missing_fields, missing_docs, job
        )
        
        return self._send_automatic_reply(
            email=email,
            job=job,
            message=reply_message,
            response_type='missing_info',
            missing_fields=all_missing
        )
    
    def _generate_freight_missing_info_message(
        self, 
        missing_fields: List[str],
        job: ClearanceJob
    ) -> str:
        """Generate a friendly message requesting missing freight information"""
        
        if not self.llm:
            # Fallback to template-based message
            return self._generate_template_freight_message(missing_fields)
        
        try:
            prompt = ChatPromptTemplate.from_messages([
                ("system", """You are a professional freight forwarding customer service representative.
Generate a clear, professional email requesting missing information for a freight quote or booking.

Guidelines:
- Use professional, business-appropriate tone
- Be polite and helpful
- Keep it concise (2-3 sentences)
- List missing items naturally in a sentence (e.g., "origin city, destination, and cargo weight")
- DO NOT use bullet points, markdown formatting, or numbered lists
- DO NOT mention what information you already have
- End naturally without excessive friendliness

DO NOT include signature, closing, or contact info."""),
                ("human", """Generate a request for missing freight information.

Missing information: {missing_fields}

Cargo context: {cargo_desc}

Write it as a natural email paragraph without any special formatting.""")
            ])
            
            field_list = [
                field.replace('_', ' ').replace('cargo ', '').replace('sender ', 'origin ').replace('recipient ', 'destination ').title()
                for field in missing_fields
            ]
            
            if len(field_list) == 1:
                formatted_fields = field_list[0]
            elif len(field_list) == 2:
                formatted_fields = f"{field_list[0]} and {field_list[1]}"
            else:
                formatted_fields = ', '.join(field_list[:-1]) + f", and {field_list[-1]}"
            
            cargo_desc = job.cargo_description or "your shipment"
            
            formatted_prompt = prompt.format_messages(
                missing_fields=formatted_fields,
                cargo_desc=cargo_desc
            )
            
            response = self.llm.invoke(formatted_prompt)
            message = response.content
            
            # Add signature from config
            message = self._add_signature(message)
            
            return message
        
        except Exception as e:
            print(f"[WORKFLOW] LLM generation failed: {e}", flush=True)
            return self._generate_template_freight_message(missing_fields)
    
    def _generate_customs_missing_docs_message(
        self,
        missing_docs: List[str],
        job: ClearanceJob
    ) -> str:
        """Generate a friendly message requesting missing customs documents"""
        
        if not self.llm:
            return self._generate_template_customs_message(missing_docs)
        
        try:
            prompt = ChatPromptTemplate.from_messages([
                ("system", """You are a professional customs clearance specialist.
Generate a clear, professional email requesting ONLY the missing customs documents listed below.

CRITICAL INSTRUCTIONS:
- DO NOT list or request documents that are NOT in the missing list
- DO NOT mention "Commercial Invoice, Packing List, Certificate of Origin" generically
- ONLY request the SPECIFIC documents listed in the missing_docs parameter
- Be precise and accurate about what is missing

Guidelines:
- Use professional, business-appropriate tone
- Be polite and direct
- Keep it concise (2-3 sentences)
- List missing documents naturally in a sentence (e.g., "Commercial Invoice and Packing List")
- DO NOT use bullet points, markdown formatting, or numbered lists
- Explain briefly that these are required for customs clearance
- End naturally

DO NOT include signature, closing, or contact info."""),
                ("human", """Generate a request for ONLY these missing customs documents. Do not request anything else.

Missing documents: {missing_docs}

Shipment reference: {reference}

Write it as a natural email without special formatting.""")
            ])
            
            if len(missing_docs) == 1:
                formatted_docs = missing_docs[0]
            elif len(missing_docs) == 2:
                formatted_docs = f"{missing_docs[0]} and {missing_docs[1]}"
            else:
                formatted_docs = ', '.join(missing_docs[:-1]) + f", and {missing_docs[-1]}"
            
            reference = job.reference_number or job.tracking_number or "your shipment"
            
            formatted_prompt = prompt.format_messages(
                missing_docs=formatted_docs,
                reference=reference
            )
            
            response = self.llm.invoke(formatted_prompt)
            message = response.content
            
            # Add signature
            message = self._add_signature(message)
            
            return message
        
        except Exception as e:
            print(f"[WORKFLOW] LLM generation failed: {e}", flush=True)
            return self._generate_template_customs_message(missing_docs)
    
    def _generate_mixed_missing_info_message(
        self,
        missing_fields: List[str],
        missing_docs: List[str],
        job: ClearanceJob
    ) -> str:
        """Generate message for both missing fields and documents"""
        
        if not self.llm:
            return self._generate_template_mixed_message(missing_fields, missing_docs)
        
        try:
            prompt = ChatPromptTemplate.from_messages([
                ("system", """You are a professional freight and customs specialist.
Generate a clear, professional email requesting ONLY the missing information and documents.

CRITICAL: DO NOT ask for information or documents that are NOT in the missing lists.
Only request what is explicitly listed below.

Guidelines:
- Use professional, business-appropriate tone
- Keep it concise (2-3 sentences)
- List items naturally in sentences, not as bullet points or markdown
- If both information and documents are missing, mention both in a natural flow
- Be polite and direct
- End naturally
- NEVER list items that are marked as "None"

DO NOT include signature, closing, or contact info."""),
                ("human", """Generate a request for ONLY the missing items below. Do not request anything else.

Missing information: {missing_fields}

Missing documents: {missing_docs}

Write as a natural email without bullet points or special formatting. If a section says "None", completely skip that section.""")
            ])
            
            # Format fields naturally
            if missing_fields:
                field_list = [field.replace('_', ' ').title() for field in missing_fields]
                if len(field_list) == 1:
                    formatted_fields = field_list[0]
                elif len(field_list) == 2:
                    formatted_fields = f"{field_list[0]} and {field_list[1]}"
                else:
                    formatted_fields = ', '.join(field_list[:-1]) + f", and {field_list[-1]}"
            else:
                formatted_fields = "None"
            
            # Format docs naturally
            if missing_docs:
                if len(missing_docs) == 1:
                    formatted_docs = missing_docs[0]
                elif len(missing_docs) == 2:
                    formatted_docs = f"{missing_docs[0]} and {missing_docs[1]}"
                else:
                    formatted_docs = ', '.join(missing_docs[:-1]) + f", and {missing_docs[-1]}"
            else:
                formatted_docs = "None"
            
            formatted_prompt = prompt.format_messages(
                missing_fields=formatted_fields,
                missing_docs=formatted_docs
            )
            
            response = self.llm.invoke(formatted_prompt)
            message = response.content
            
            message = self._add_signature(message)
            
            return message
        
        except Exception as e:
            print(f"[WORKFLOW] LLM generation failed: {e}", flush=True)
            return self._generate_template_mixed_message(missing_fields, missing_docs)
    
    def _generate_template_freight_message(self, missing_fields: List[str]) -> str:
        """Fallback template for freight missing info"""
        # Format fields in a more natural way
        field_names = {
            'cargo_description': 'cargo description',
            'cargo_weight': 'total weight',
            'cargo_dimensions': 'dimensions',
            'sender_city': 'origin city',
            'sender_country': 'origin country',
            'sender_address': 'origin address',
            'recipient_city': 'destination city',
            'recipient_country': 'destination country',
            'recipient_address': 'destination address',
            'transport_mode': 'preferred transport mode (Air/Sea/Road/Rail)',
            'cargo_value': 'cargo value',
            'incoterm': 'Incoterm',
            'hs_code': 'HS code'
        }
        
        field_list = [field_names.get(field, field.replace('_', ' ').title()) for field in missing_fields]
        
        if len(field_list) == 1:
            formatted_fields = field_list[0]
        elif len(field_list) == 2:
            formatted_fields = f"{field_list[0]} and {field_list[1]}"
        else:
            formatted_fields = ', '.join(field_list[:-1]) + f", and {field_list[-1]}"
        
        message = f"""Thank you for your inquiry!

To prepare an accurate quote for you, I'll need a few additional details: {formatted_fields}.

Once I have this information, I'll provide you with a competitive quote right away."""
        
        return self._add_signature(message)
    
    def _generate_template_customs_message(self, missing_docs: List[str]) -> str:
        """Fallback template for customs missing documents"""
        if len(missing_docs) == 1:
            formatted_docs = missing_docs[0]
        elif len(missing_docs) == 2:
            formatted_docs = f"{missing_docs[0]} and {missing_docs[1]}"
        else:
            formatted_docs = ', '.join(missing_docs[:-1]) + f", and {missing_docs[-1]}"
        
        message = f"""Thank you for your customs clearance request.

To proceed with the clearance process, please provide the following documents: {formatted_docs}.

You can attach them to your reply email. I'll begin processing as soon as I receive them."""
        
        return self._add_signature(message)
    
    def _generate_template_mixed_message(
        self,
        missing_fields: List[str],
        missing_docs: List[str]
    ) -> str:
        """Fallback template for mixed workflow"""
        message_parts = ["Thank you for your request."]
        message_parts.append("\nTo process your freight and customs clearance, I'll need the following:")
        
        if missing_fields:
            # Format fields in a more natural way
            field_names = {
                'cargo_description': 'cargo description',
                'cargo_weight': 'total weight',
                'cargo_dimensions': 'dimensions',
                'sender_city': 'origin city',
                'sender_country': 'origin country',
                'recipient_city': 'destination city',
                'recipient_country': 'destination country',
                'transport_mode': 'preferred transport mode (Air/Sea/Road/Rail)'
            }
            
            field_list = [field_names.get(field, field.replace('_', ' ').title()) for field in missing_fields]
            if len(field_list) == 1:
                formatted_fields = field_list[0]
            elif len(field_list) == 2:
                formatted_fields = f"{field_list[0]} and {field_list[1]}"
            else:
                formatted_fields = ', '.join(field_list[:-1]) + f", and {field_list[-1]}"
            message_parts.append(f"\nInformation needed: {formatted_fields}")
        
        if missing_docs:
            if len(missing_docs) == 1:
                formatted_docs = missing_docs[0]
            elif len(missing_docs) == 2:
                formatted_docs = f"{missing_docs[0]} and {missing_docs[1]}"
            else:
                formatted_docs = ', '.join(missing_docs[:-1]) + f", and {missing_docs[-1]}"
            message_parts.append(f"\nDocuments needed: {formatted_docs}")
        
        message_parts.append("\nPlease provide these details in your reply.")
        
        message = "\n".join(message_parts)
        return self._add_signature(message)
    
    def _add_signature(self, message: str) -> str:
        """Add signature from system config"""
        try:
            from app.models.models import SystemConfig
            config = self.db.query(SystemConfig).first()
            
            signature_parts = []
            if config:
                if config.user_name:
                    signature_parts.append(config.user_name)
                if config.user_position:
                    signature_parts.append(config.user_position)
                if config.company_name:
                    signature_parts.append(config.company_name)
            
            if signature_parts:
                message += f"\n\nBest regards,\n{chr(10).join(signature_parts)}"
        
        except Exception as e:
            print(f"[WORKFLOW] Failed to add signature: {e}", flush=True)
        
        return message
    
    def _generate_completion_message(self, job: ClearanceJob) -> str:
        """Generate thank you message when all documents are received"""
        message = """Thank you for providing all the required documents!

We have received your Commercial Invoice, Packing List, and Bill of Lading. Your customs clearance request is now being processed.

We will review the documents and get back to you shortly with the next steps."""
        
        return self._add_signature(message)
    
    def _send_automatic_reply(
        self,
        email: Email,
        job: ClearanceJob,
        message: str,
        response_type: str,
        missing_fields: List[str]
    ) -> Optional[EmailResponse]:
        """Send automatic reply email"""
        
        try:
            subject = f"Re: {email.subject}" if email.subject else "Re: Your Request"
            
            # Send as plain text (no HTML formatting)
            sent = self.smtp_service.send_reply(
                to_email=email.sender_email,
                subject=subject,
                body=message,
                html=False,  # Send as plain text
                in_reply_to=email.message_id,
                references=email.message_id,
            )
            
            if not sent:
                print(f"[WORKFLOW] Failed to send reply to {email.sender_email}", flush=True)
                return None
            
            # Create response record (sent is the message_id string)
            response = EmailResponse(
                email_id=email.id,
                response_message_id=sent,
                subject=subject,
                body=message,
                response_type=response_type,
                missing_fields_requested=missing_fields,
                sent_at=datetime.utcnow()
            )
            
            self.db.add(response)
            self.db.commit()
            
            print(f"[WORKFLOW] Sent {response_type} reply to {email.sender_email}", flush=True)
            
            return response
        
        except Exception as e:
            print(f"[WORKFLOW] Error sending automatic reply: {e}", flush=True)
            self.db.rollback()
            return None

    
    def recheck_completeness(self, job: ClearanceJob) -> bool:
        """
        Re-check job completeness after receiving new information
        
        Returns:
            True if status was updated, False otherwise
        """
        # Get the original email for this job
        email = self.db.query(Email).filter(Email.id == job.email_id).first()
        if not email:
            return False
        
        workflow_type = self.determine_workflow_type(email, job)
        
        if workflow_type == 'freight':
            is_complete, missing = self.check_freight_completeness(job)
            if is_complete and job.status == JobStatus.DRAFT:
                job.status = JobStatus.DOCUMENTATION_PENDING
                job.missing_fields = []
                self.db.commit()
                print(f"[WORKFLOW] Job #{job.id} marked as complete", flush=True)
                return True
        
        elif workflow_type == 'customs':
            is_complete, missing = self.check_customs_completeness(job, email)
            if is_complete and job.status in [JobStatus.DRAFT, JobStatus.DOCUMENTATION_PENDING]:
                job.status = JobStatus.SUBMITTED
                job.required_documents = self.CUSTOMS_REQUIRED_DOCUMENTS
                self.db.commit()
                print(f"[WORKFLOW] Job #{job.id} documents complete", flush=True)
                return True
        
        elif workflow_type == 'mixed':
            freight_complete, freight_missing = self.check_freight_completeness(job)
            customs_complete, customs_missing = self.check_customs_completeness(job, email)
            
            if freight_complete and customs_complete:
                job.status = JobStatus.SUBMITTED
                job.missing_fields = []
                job.required_documents = self.CUSTOMS_REQUIRED_DOCUMENTS
                self.db.commit()
                print(f"[WORKFLOW] Job #{job.id} fully complete", flush=True)
                return True
        
        return False
