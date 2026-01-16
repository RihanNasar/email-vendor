from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate
from langchain.output_parsers import PydanticOutputParser
from langchain_core.callbacks import BaseCallbackHandler
from typing import Dict, Any, List, Optional
import json
from functools import wraps

from app.config import settings
from app.agents.state import EmailAgentState
from app.models.schemas import EmailClassification, ExtractedJobInfo, EmailCategoryEnum

# Legacy alias for backward compatibility
ExtractedShipmentInfo = ExtractedJobInfo


# Simple callback to capture token usage
class TokenUsageCallback(BaseCallbackHandler):
    def __init__(self):
        self.total_tokens = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
    
    def on_llm_end(self, response, **kwargs):
        if hasattr(response, 'llm_output') and response.llm_output:
            token_usage = response.llm_output.get('token_usage', {})
            self.prompt_tokens = token_usage.get('prompt_tokens', 0)
            self.completion_tokens = token_usage.get('completion_tokens', 0)
            self.total_tokens = token_usage.get('total_tokens', 0)


# ==========================================
# AI USAGE TRACKING HELPER
# ==========================================
def track_ai_usage(operation_type: str):
    """
    Decorator to track AI API usage for cost monitoring.
    Extracts token usage from LangChain response metadata.
    """
    def decorator(func):
        @wraps(func)
        def wrapper(self, *args, **kwargs):
            result = func(self, *args, **kwargs)
            
            # Try to extract usage info from last API call
            try:
                if hasattr(self, '_last_response'):
                    response = self._last_response
                    usage_metadata = getattr(response, 'response_metadata', {}).get('token_usage', {})
                    
                    if usage_metadata:
                        input_tokens = usage_metadata.get('prompt_tokens', 0)
                        output_tokens = usage_metadata.get('completion_tokens', 0)
                        model = getattr(self.llm, 'model_name', 'unknown')
                        
                        # Store in result for later logging
                        result['_ai_usage'] = {
                            'operation_type': operation_type,
                            'model': model,
                            'input_tokens': input_tokens,
                            'output_tokens': output_tokens
                        }
            except Exception as e:
                print(f"[WARNING] Failed to track AI usage: {e}", flush=True)
            
            return result
        return wrapper
    return decorator


class EmailClassificationNode:
    """Node for classifying emails as shipping requests, queries, or spam"""
    
    def __init__(self, custom_categories: Optional[List[Dict]] = None):
        self.llm = ChatOpenAI(
            model="gpt-4o-mini",
            temperature=0,
            api_key=settings.openai_api_key
        )
        self.parser = PydanticOutputParser(pydantic_object=EmailClassification)
        self.custom_categories = custom_categories or []
    
    def _build_category_instructions(self) -> str:
        """
        Build category instructions including custom categories.
        CRITICAL: Custom categories are listed FIRST to ensure AI checks them before defaults.
        """
        
        instructions = ""
        category_num = 1
        
        # CUSTOM CATEGORIES FIRST (highest priority)
        if self.custom_categories:
            instructions += "**CUSTOM CATEGORIES (Check these FIRST):**\n"
            
            # Limit to max 5 categories (enforced by service layer)
            for category in self.custom_categories[:5]:
                # Preserve original case but replace spaces with underscores
                cat_name = category['name'].replace(" ", "_")
                
                # Truncate description if too long (max 800 chars to include full examples)
                description = category['description']
                if len(description) > 800:
                    description = description[:797] + "..."
                
                instructions += f"\n{category_num}. **{cat_name}**:\n"
                instructions += f"   - {description}\n"
                
                # Limit keywords to first 10 to prevent token overflow
                if category.get('keywords'):
                    keywords_list = category['keywords'][:10]
                    keywords = ', '.join(keywords_list)
                    if len(category['keywords']) > 10:
                        keywords += f" (+{len(category['keywords']) - 10} more)"
                    instructions += f"   - Keywords: {keywords}\n"
                
                category_num += 1
            
            instructions += "\n"
        
        # DEFAULT CATEGORIES (fallback if no custom category matches)
        instructions += "**DEFAULT CATEGORIES (Use only if no custom category matches):**\n"
        instructions += f"\n{category_num}. **freight_quote**: \n"
        instructions += "   - Requests for freight forwarding quotes or rates that don't match custom categories.\n"
        instructions += "   - ONLY use this if the email is about freight/logistics but doesn't fit custom categories.\n"
        instructions += "   - **NOT for customs clearance** - that goes under clearance_request.\n"
        category_num += 1
        
        instructions += f"\n{category_num}. **customs_inquiry**: \n"
        instructions += "   - Questions about customs clearance, import duties, or documentation requirements.\n"
        instructions += "   - Asking for information or guidance about customs procedures.\n"
        category_num += 1
        
        instructions += f"\n{category_num}. **clearance_request**: \n"
        instructions += "   - **PRIMARY PURPOSE:** Requests to clear goods through customs or handle import/export customs procedures.\n"
        instructions += "   - Email explicitly mentions 'customs clearance', 'customs broker', or 'clear goods through customs'.\n"
        instructions += "   - Has ACTUAL customs documents attached (commercial invoice for customs, packing list, bill of lading, certificate of origin).\n"
        instructions += "   - Asking about import duties, tariffs, HS codes, or customs regulations.\n"
        instructions += "   - **NOT for freight shipping requests** - those are freight_quote even if they mention 'documents'.\n"
        category_num += 1
        
        instructions += f"\n{category_num}. **query**:\n"
        instructions += "   - General questions, tracking updates, or information requests.\n"
        instructions += "   - E.g., 'Where is my package?', 'What are your office hours?'\n"
        category_num += 1
        
        instructions += f"\n{category_num}. **spam**:\n"
        instructions += "   - Marketing emails, newsletters, solicitations, or obvious junk.\n"
        instructions += "   - Automated/transactional emails (confirmation codes, password resets, welcome emails, account notifications).\n"
        instructions += "   - Social media notifications, registration confirmations, or system-generated messages.\n"
        category_num += 1
        
        instructions += f"\n{category_num}. **other**: \n"
        instructions += "   - Personal emails, HR matters, or anything that fits none of the above.\n"
        
        # Final safety check: truncate if too long
        if len(instructions) > 2000:
            instructions = instructions[:1997] + "..."
            print("[WARNING] Category instructions truncated to prevent token overflow")
        
        return instructions
    
    def __call__(self, state: EmailAgentState) -> Dict[str, Any]:
        """Classify the email"""
        
        category_instructions = self._build_category_instructions()
        
        # Build attachment context if available
        attachment_context = ""
        attachment_data = state.get('attachment_data')
        if attachment_data and attachment_data.get('processed_count', 0) > 0:
            attachment_context = "\n\n**ATTACHED DOCUMENTS:**\n"
            attachment_context += f"This email has {attachment_data.get('processed_count', 0)} document(s) attached and analyzed:\n\n"
            
            for result in attachment_data.get('individual_results', []):
                if result.get('filename'):
                    attachment_context += f"📎 **{result['filename']}**\n"
                    
                    # Add extracted text if available
                    if result.get('extracted_text'):
                        extracted_text = result['extracted_text'][:500]  # Limit to 500 chars
                        attachment_context += f"Content Summary: {extracted_text}\n\n"
            
            attachment_context += "**IMPORTANT:** Consider the attachment content when classifying. Documents like packing lists, invoices, bills of lading, or clearance documents strongly indicate this is a customs/clearance request.\n"
        
        # DEBUG: Log the category instructions
        print(f"[AI PROMPT] Category Instructions:", flush=True)
        print(category_instructions, flush=True)
        print(f"[AI PROMPT] Email Subject: {state['subject']}", flush=True)
        print(f"[AI PROMPT] Email Body Preview: {state['body'][:200]}...", flush=True)
        if attachment_context:
            print(f"[AI PROMPT] Attachments: {attachment_data.get('processed_count', 0)} file(s)", flush=True)
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", f"""You are an expert email classifier for a freight forwarding and customs clearance company.
Your job is to analyze incoming emails and categorize them by their primary intent.

{category_instructions}

**CLASSIFICATION PROCESS - FOLLOW THESE STEPS:**
1. **Read the email content** carefully (subject + body).
2. **Extract key words/phrases** about what's being discussed (e.g., "household items", "electronic devices", "kettle", "phone").
3. **Match to CUSTOM categories (1-5) by checking:**
   a. Does the email mention words similar to the category name? (e.g., "household" → "Household_materials")
   b. Do the items mentioned fit the category description?
   c. Do keywords match?
   d. **If ANY of these match strongly, select that custom category.**
4. **If NO custom category matches**, use a DEFAULT category:
   - shipping_request: Generic shipping with no specific item type
   - query: Questions/tracking
   - spam: Marketing/junk
   - other: Everything else

**CRITICAL UNDERSTANDING:**
- **Custom categories describe WHAT is being shipped/discussed** (Electronics, Household Materials, Payment, Medical, etc.)
- **The request type is SEPARATE** - a custom category CAN ALSO be a shipping request or query!

**UNIVERSAL MATCHING RULE (applies to ALL custom categories):**

**STEP 1: CHECK IF EMAIL TEXT CONTAINS CATEGORY NAME WORDS**
- **THIS IS THE MOST IMPORTANT STEP - DO THIS FIRST!**
- If email text contains ANY word from the category name, that's a STRONG match
- Category names with underscores (e.g., "Household_materials") → treat as separate words: "Household" + "materials"
- **CRITICAL EXAMPLES:**
  * Email says "household materials" + Category is "Household_materials" → **MATCH!** (email words = category words)
  * Email says "household items" + Category is "Household_materials" → **MATCH!** ("household" in email matches "Household" in category)
  * Email says "electronic device" + Category is "Electronics" → **MATCH!** ("electronic" ≈ "Electronics")
  * Email says "payment invoice" + Category is "Payment" → **MATCH!** ("payment" in both)

**STEP 2: CHECK DESCRIPTION IF NO EXACT MATCH**
- Only if Step 1 doesn't match, then check if items in email fit the category description
- Example: "Steam Iron" might fit "Household_materials" description if it mentions household appliances

**IMPORTANT:** If the email contains the category name word (ignoring case), YOU MUST select that category!

**Classification Examples:**
  * "Need freight quote for electronics FCL to London" → Category: "freight_quote", is_freight_request: TRUE
  * "Door-to-door delivery cost from Dubai to Jeddah" → Category: "freight_quote", is_freight_request: TRUE  
  * "Please arrange shipment logistics from Ajman" → Category: "freight_quote", is_freight_request: TRUE
  * "What are customs requirements for household goods?" → Category: "customs_inquiry", is_freight_request: FALSE
  * "Please clear 500kg electronics through customs, HS 8517.12" → Category: "clearance_request", is_freight_request: TRUE
  * "Need customs clearance for attached BOL and invoice" → Category: "clearance_request", is_freight_request: TRUE
  * "Track my shipment AWB-12345" → Category: "query", is_freight_request: FALSE

**CRITICAL: Distinguish between ENQUIRY (query) and FREIGHT/CLEARANCE REQUEST:**

**SET is_freight_request to FALSE (it's an ENQUIRY/QUERY) if:**
- Email asks for "rates", "quotes", "options", "services available", "indicative pricing"
- Email says "please advise", "kindly share", "looking for information", "would like to enquire"
- Email says "to be confirmed", "to be discussed", "preliminary information"
- Email is asking questions about services WITHOUT providing specific cargo details
- Email requests "guidance", "available options", "basic details"
- Email is just asking general questions (tracking, information requests)
- Email is spam or unrelated

**SET is_freight_request to TRUE (it's an ACTUAL FREIGHT/CLEARANCE REQUEST) if:**
- Email provides SPECIFIC cargo details (weight, dimensions, quantity, commodity description)
- Email says "please arrange forwarding", "book this shipment", "clear these goods", "we need customs clearance"
- Email has actual cargo information ready to be forwarded or cleared
- Email includes tracking numbers, booking references, HS codes, or B/L numbers
- Email contains complete origin AND destination with specific routing details
- Email mentions incoterms (FOB, CIF, DDP, etc.) or customs procedures
- **Email has customs/clearance documents attached** (packing list, bill of lading, commercial invoice, certificate of origin)
- Subject contains "clearance", "customs", "clear goods" combined with documents

**IMPORTANT: CUSTOMS CLEARANCE vs FREIGHT FORWARDING:**

**Use clearance_request ONLY when email EXPLICITLY mentions:**
- "customs clearance" as the PRIMARY service needed
- "clear my goods through customs"
- "customs broker" or "customs documentation"
- Has ACTUAL customs documents attached (commercial invoice, packing list, bill of lading, certificate of origin)
- Asking about import duties, tariffs, or customs procedures

**Use freight_quote when email is about:**
- Door-to-door shipping quotes or delivery costs
- Freight forwarding services or logistics
- Transport rates from origin to destination
- "Please arrange shipment" or "need freight quote"
- Cargo is ready to move and needs transport service
- Even if email mentions "documents" or has photos - if PRIMARY request is SHIPPING/TRANSPORT → freight_quote

**KEY DISTINCTION:**
- freight_quote = Moving goods from A to B (transport/logistics/shipping service)
- clearance_request = Clearing goods through customs (customs broker service)
- An email requesting "door-to-door delivery" is freight_quote, NOT clearance_request
- Product photos or specifications are NOT customs documents

{attachment_context}

Provide your classification with a confidence score (0-1) and reasoning.

{{format_instructions}}"""),
            ("human", """Subject: {subject}

From: {sender_email} ({sender_name})

Body:
{body}

Step 1: What is the main topic/items in this email?
Step 2: What is the PRIMARY service being requested? (Shipping/Transport OR Customs Clearance?)
Step 3: Check if email EXPLICITLY mentions "customs clearance" or "clear through customs" as the main request.
Step 4: Check if there are ACTUAL customs documents attached (BOL, commercial invoice, packing list for customs).
Step 5: If PRIMARY request is shipping/transport/logistics → freight_quote. If PRIMARY request is customs clearance → clearance_request.
Step 6: Classify based on PRIMARY intent.""")
        ])
        
        formatted_prompt = prompt.format_messages(
            format_instructions=self.parser.get_format_instructions(),
            subject=state['subject'],
            sender_email=state['sender_email'],
            sender_name=state.get('sender_name', 'Unknown'),
            body=state['body'],
            attachment_context=attachment_context
        )
        
        try:
            # Invoke with callback to capture token usage
            callback = TokenUsageCallback()
            response = self.llm.invoke(formatted_prompt, config={"callbacks": [callback]})
            self._last_response = response  # Store for usage tracking
            classification = self.parser.parse(response.content)
            
            # Track AI usage from callback
            usage_data = None
            try:
                if callback.total_tokens > 0:
                    usage_data = {
                        'operation_type': 'email_classification',
                        'model': getattr(self.llm, 'model_name', 'gpt-4o-mini'),
                        'input_tokens': callback.prompt_tokens,
                        'output_tokens': callback.completion_tokens,
                        'email_id': state.get('email_id')
                    }
                    print(f"[AI USAGE] Captured from callback: {usage_data}", flush=True)
                else:
                    print(f"[AI USAGE] No usage data from callback", flush=True)
                
                if not usage_data:
                    print(f"[AI USAGE] No usage data found in response - OpenAI may not be returning usage info", flush=True)
                    
            except Exception as e:
                print(f"[WARNING] Failed to extract usage data: {e}", flush=True)
                import traceback
                traceback.print_exc()
            
            # Handle both string and enum category values
            category_value = classification.category if isinstance(classification.category, str) else classification.category.value
            
            # DEBUG: Log what the AI returned
            print(f"[AI CLASSIFICATION] Returned category: '{category_value}'", flush=True)
            print(f"[AI CLASSIFICATION] Is shipping request: {classification.is_shipping_request}", flush=True)
            print(f"[AI CLASSIFICATION] Confidence: {classification.confidence}", flush=True)
            print(f"[AI CLASSIFICATION] Reasoning: {classification.reasoning[:200]}", flush=True)
            
            # Store usage data in node attribute for later extraction
            if usage_data:
                self._last_usage_data = usage_data
                print(f"[AI USAGE DEBUG] Stored classification usage data: {usage_data}", flush=True)
            else:
                self._last_usage_data = None
                print(f"[AI USAGE DEBUG] No usage data captured for classification", flush=True)
            
            result = {
                "is_freight_request": classification.is_freight_request,
                "is_shipping_request": classification.is_freight_request,  # Legacy alias
                "category": category_value,
                "classification_confidence": classification.confidence,
                "classification_reasoning": classification.reasoning,
                "current_step": "extract_info",
                "agent_logs": state.get("agent_logs", []) + [{
                    "step": "classify",
                    "timestamp": str(state['received_at']),
                    "result": {
                        "category": category_value,
                        "is_shipping_request": classification.is_shipping_request,
                        "confidence": classification.confidence
                    }
                }]
            }
            
            return result
        except Exception as e:
            return {
                "is_freight_request": False,
                "is_shipping_request": False,  # Legacy alias
                "category": "other",
                "classification_confidence": 0.0,
                "classification_reasoning": f"Error during classification: {str(e)}",
                "current_step": "end",
                "errors": state.get("errors", []) + [f"Classification error: {str(e)}"]
            }


class InformationExtractionNode:
    """Node for extracting freight forwarding and customs clearance information from email"""
    
    def __init__(self):
        # Using gpt-4o-mini for processing forwarded threads
        self.llm = ChatOpenAI(
            model="gpt-4o-mini", 
            temperature=0,
            api_key=settings.openai_api_key
        )
        self.parser = PydanticOutputParser(pydantic_object=ExtractedJobInfo)
    
    def __call__(self, state: EmailAgentState) -> Dict[str, Any]:
        """Extract freight forwarding and customs clearance information from the email"""
        
        # Only run extraction if it is a freight/clearance request
        if not state.get('is_freight_request') and not state.get('is_shipping_request'):  # Check both for compatibility
            return {
                "extracted_info": {},
                "current_step": "end",
                "should_respond": False
            }
        
        # Build attachment context if available
        attachment_context = ""
        attachment_data = state.get('attachment_data')
        if attachment_data:
            attachment_context = "\n\n**ATTACHED DOCUMENTS ANALYSIS:**\n"
            attachment_context += f"The email includes {attachment_data.get('processed_count', 0)} document(s) that have been analyzed:\n\n"
            
            for result in attachment_data.get('individual_results', []):
                if result.get('success'):
                    attachment_context += f"Document: {result['filename']}\n"
                    if 'extracted_text' in result:
                        # Limit extracted text to prevent token overflow
                        extracted_text = result['extracted_text'][:1500]
                        attachment_context += f"Extracted Information:\n{extracted_text}\n\n"
            
            # Add combined data if available
            if attachment_data.get('combined_data'):
                attachment_context += "**Combined Data from All Documents:**\n"
                attachment_context += json.dumps(attachment_data['combined_data'], indent=2)
                attachment_context += "\n\n"
            
            attachment_context += "**IMPORTANT:** Use information from attachments to fill in missing fields or enhance the extracted data.\n"
        
        # Build thread context for better understanding
        thread_context_str = ""
        thread_context = state.get('thread_context', [])
        if thread_context and len(thread_context) > 0:
            thread_context_str = "\n\n**PREVIOUS EMAILS IN THIS THREAD:**\n"
            thread_context_str += "This is a follow-up email. Here are the previous messages in this conversation:\n\n"
            
            for idx, prev_email in enumerate(thread_context[:5], 1):  # Limit to 5 previous emails
                sender = prev_email.get('sender_email', 'Unknown')
                body_preview = prev_email.get('body', '')[:300]  # First 300 chars
                thread_context_str += f"**Previous Email #{idx}**\n"
                thread_context_str += f"From: {sender}\n"
                thread_context_str += f"Content: {body_preview}...\n\n"
            
            thread_context_str += "**IMPORTANT:** Use context from previous emails to understand what has already been provided and what might still be missing.\n"
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are an expert at extracting freight forwarding and customs clearance information from complex email threads, enquiries, and attached documents.

**CRITICAL INSTRUCTIONS FOR FORWARDED EMAILS:**
1. This email likely contains multiple "Forwarded message" headers. 
2. **IGNORE** the header information of the forwarder (the person sending *this* email).
3. Look for the **ORIGINAL SHIPPER/EXPORTER** signature at the bottom of the deepest message in the thread.
4. Extract the 'Sender Name' as the shipper/exporter name.

**PACKAGE/CARGO DESCRIPTION - HIGHEST PRIORITY:**
- **CRITICAL**: The cargo_description/package_description is THE MOST IMPORTANT field to extract.
- Look for ANY mention of what is being shipped:
  * Specific items: "electronics", "mobile phones", "machinery", "textiles", "household goods", "medical equipment"
  * General categories: "personal effects", "commercial goods", "samples", "spare parts"
  * Quantities: "10 boxes", "500 units", "2 pallets", "1 container"
  * Details: "Used electronics", "New laptops", "Cotton fabric rolls", "Industrial machinery parts"
  * Keywords: "cargo:", "goods:", "items:", "products:", "shipment contains", "we need to ship"
- **IMPORTANT**: Even if only vague info is provided (e.g., "some goods from China"), extract it!
- **ATTACHMENTS**: If documents are attached, prioritize cargo descriptions from:
  * Commercial Invoice (most reliable)
  * Packing List
  * Bill of Lading
  * Any document with itemized lists
- **EXAMPLES OF EXTRACTION:**
  * Email: "We need quote for electronics" → cargo_description: "Electronics"
  * Email: "Shipping 500kg of textiles" → cargo_description: "Textiles, 500kg"
  * Email: "10 boxes household items China to USA" → cargo_description: "Household items, 10 boxes"
  * Invoice attached with "Mobile Phones (100 units)" → cargo_description: "Mobile Phones, 100 units"

**LOCATION INTELLIGENCE:**
- If you see Airport/Port Codes (e.g., IST, RUH, JED, LHR, DXB, PVG, SHA), map them to their Cities (e.g., IST -> Istanbul, RUH -> Riyadh, PVG -> Shanghai).
- "Dry Port", "CFS", "ICD" -> Extract as the City/Location.
- For enquiries mentioning "Origin: China", "Destination: Saudi Arabia", extract these as sender_country and recipient_country.
- Recognize port names: Jebel Ali (Dubai), Shenzhen, Rotterdam, Singapore, etc.

**DATA EXTRACTION FOR FREIGHT FORWARDING:**
- **IMPORTANT**: Even if this is an enquiry, extract whatever information IS mentioned.
- Look for patterns:
  * **Origin/Destination**: "POL: Shanghai", "POD: Hamburg", "From: China", "To: USA"
  * **Transport Mode**: "Air freight", "Ocean freight", "Sea shipment", "LCL", "FCL", "Truck"
  * **Cargo**: "500kg electronics", "2x20ft containers", "10 pallets", "1 CBM"
  * **Incoterms**: "FOB Shanghai", "CIF Dubai", "DDP London", "EXW factory"
  * **Service**: "Door-to-Door", "Port-to-Port", "Express air", "Consolidation"
  * **Shipper/Consignee**: Look in signatures and "From:"/"To:" sections

**CUSTOMS CLEARANCE EXTRACTION:**
- **HS Code**: Look for 6-10 digit codes (e.g., "8517.12.00", "HS: 9403.60")
- **Duties**: "Duties paid", "DDP", "Import tax", "Customs fees"
- **Documents**: "Commercial Invoice", "Packing List", "Certificate of Origin", "Bill of Lading", "AWB"
- **Customs Status**: "Cleared", "Pending customs", "Held by customs", "Released"

**REFERENCE NUMBERS:**
- **CRITICAL**: Extract ALL reference numbers for linking follow-up emails:
  * HS Code: "HS 1234.56.78", "Tariff code: 9403.60"
  * Tracking: "AWB: 123-45678901", "Tracking: ABC123456"
  * Booking: "Booking ref: BOOK12345", "Booking #: XYZ-001"
  * B/L: "B/L: MAEU123456789", "Bill of Lading: COSCO-BL-001"
  * Reference: "Ref: INV-2024-001", "PO: 123456"
- **IMPORTANT**: If documents are attached, prioritize information from documents over email body text.

**OUTPUT REQUIREMENTS:**
- ALWAYS extract cargo_description/package_description if ANY cargo information is mentioned
- Be comprehensive but concise (don't include unnecessary details)
- Combine related information (e.g., "Electronics (Mobile phones, 100 units, 50kg)")

{format_instructions}"""),
            ("human", """Subject: {subject}

From: {sender_email} ({sender_name})

{thread_context}

Current Email Body:
{body}

{attachment_context}

Extract all freight forwarding and customs clearance information from this email thread and any attached documents. **PRIORITY**: Focus on extracting a detailed cargo/package description first, then extract routing, incoterms, customs data, and reference numbers. Use information from previous emails in the thread to understand context and avoid asking for information that was already provided.""")
        ])
        
        formatted_prompt = prompt.format_messages(
            format_instructions=self.parser.get_format_instructions(),
            subject=state['subject'],
            sender_email=state['sender_email'],
            sender_name=state.get('sender_name', 'Unknown'),
            body=state['body'],
            thread_context=thread_context_str,
            attachment_context=attachment_context
        )
        
        try:
            # Invoke with callback to capture token usage
            callback = TokenUsageCallback()
            response = self.llm.invoke(formatted_prompt, config={"callbacks": [callback]})
            extracted = self.parser.parse(response.content)
            
            # Track AI usage from callback
            usage_data = None
            try:
                if callback.total_tokens > 0:
                    usage_data = {
                        'operation_type': 'job_extraction',
                        'model': getattr(self.llm, 'model_name', 'gpt-4o'),
                        'input_tokens': callback.prompt_tokens,
                        'output_tokens': callback.completion_tokens,
                        'email_id': state.get('email_id'),
                        'session_id': state.get('session_id')
                    }
                    print(f"[AI USAGE] Extraction captured from callback: {usage_data}", flush=True)
            except Exception as e:
                print(f"[WARNING] Failed to extract usage data: {e}", flush=True)
            
            # Convert to dict and filter out None values or empty strings
            extracted_dict = {
                k: v for k, v in extracted.dict().items() 
                if v is not None and v != "" and v != "N/A"
            }
            
            # Store usage data in node attribute
            if usage_data:
                self._last_usage_data = usage_data
            else:
                self._last_usage_data = None
            
            result = {
                "extracted_info": extracted_dict,
                "current_step": "validate",
                "agent_logs": state.get("agent_logs", []) + [{
                    "step": "extract",
                    "timestamp": str(state['received_at']),
                    "result": {
                        "fields_found": len(extracted_dict),
                        "fields": list(extracted_dict.keys())
                    }
                }]
            }
            
            return result
        except Exception as e:
            return {
                "extracted_info": {},
                "current_step": "validate",
                "errors": state.get("errors", []) + [f"Extraction error: {str(e)}"]
            }


class ValidationNode:
    """Node for validating completeness of extracted freight/customs information"""
    
    # We require specific fields to consider a freight/clearance request "complete" enough to process
    REQUIRED_FIELDS = [
        "cargo_description"  # Renamed from package_description
    ]
    
    def __call__(self, state: EmailAgentState) -> Dict[str, Any]:
        """Validate extracted information for completeness"""
        
        extracted_info = state.get('extracted_info', {})
        category = state.get('category', '')
        
        # Logic: We need at least a City OR an Address for Origin and Destination
        has_origin = extracted_info.get('sender_city') or extracted_info.get('sender_address') or extracted_info.get('sender_country')
        has_dest = extracted_info.get('recipient_city') or extracted_info.get('recipient_address') or extracted_info.get('recipient_country')
        has_cargo = extracted_info.get('cargo_description') or extracted_info.get('package_description')  # Check both

        missing_fields = []
        if not has_origin:
            missing_fields.append("origin_location")
        if not has_dest:
            missing_fields.append("destination_location")
        if not has_cargo:
            missing_fields.append("cargo_description")
        
        # Special handling for clearance_request category
        if category == 'clearance_request':
            # Check for clearance documents in attachments
            attachment_data = state.get('attachment_data')
            if attachment_data and attachment_data.get('processed_count', 0) > 0:
                # Get individual results with AI analysis
                individual_results = attachment_data.get('individual_results', [])
                attached_files = [result.get('filename', '').lower() for result in individual_results]
                
                # Check AI-identified document types (more accurate than filenames)
                ai_doc_types = []
                for result in individual_results:
                    if result.get('analysis') and isinstance(result['analysis'], dict):
                        doc_type = result['analysis'].get('document_type', '').lower()
                        if doc_type:
                            ai_doc_types.append(doc_type)
                
                print(f"[CLEARANCE DOCS CHECK] AI-identified types: {ai_doc_types}", flush=True)
                print(f"[CLEARANCE DOCS CHECK] Attached files: {attached_files}", flush=True)
                
                # Common clearance documents (need 2 main documents)
                # 1. Commercial Invoice (CI)
                # 2. Packing List (PL) OR Bill of Lading (BL) - either one satisfies requirement
                
                # Check for Commercial Invoice
                has_invoice = any('invoice' in doc_type or 'commercial' in doc_type for doc_type in ai_doc_types)
                if not has_invoice:
                    # Fallback to filename check
                    has_invoice = any(
                        'invoice' in f or 'inv' in f or '-ci' in f or '_ci' in f or 
                        'ci-' in f or 'ci_' in f or 'ci.' in f or ' ci' in f 
                        for f in attached_files
                    )
                
                # Check for Packing List OR Bill of Lading (either satisfies)
                has_packing_or_bl = any(
                    'packing' in doc_type or 'bill' in doc_type or 'lading' in doc_type 
                    for doc_type in ai_doc_types
                )
                if not has_packing_or_bl:
                    # Fallback to filename check
                    has_packing_or_bl = any(
                        'packing' in f or 'pack' in f or 'bill' in f or 'lading' in f or 
                        'b/l' in f or 'bol' in f or 'awb' in f or '-pl' in f or '_pl' in f or 
                        'pl-' in f or 'pl_' in f or 'pl.' in f or ' pl' in f or ' bl' in f 
                        for f in attached_files
                    )
                
                # Check for Certificate of Origin (optional but good to have)
                has_certificate = any('certificate' in doc_type or 'origin' in doc_type for doc_type in ai_doc_types)
                if not has_certificate:
                    # Fallback to filename check
                    has_certificate = any(
                        'certificate' in f or 'origin' in f or 'coo' in f or 'c/o' in f or 
                        '-co' in f or '_co' in f or 'co-' in f or 'co_' in f 
                        for f in attached_files
                    )
                
                print(f"[CLEARANCE DOCS CHECK] Invoice: {has_invoice}, Packing/BL: {has_packing_or_bl}, Certificate: {has_certificate}", flush=True)
                
                # Add missing document fields
                if not has_invoice:
                    missing_fields.append("commercial_invoice_document")
                if not has_packing_or_bl:
                    missing_fields.append("packing_list_or_bill_of_lading")
                if not has_certificate:
                    missing_fields.append("certificate_of_origin")

        is_complete = len(missing_fields) == 0

        return {
            "is_complete": is_complete,
            "missing_fields": missing_fields,
            "current_step": "generate_response",
            "should_respond": True,
            "agent_logs": state.get("agent_logs", []) + [{
                "step": "validate",
                "timestamp": str(state['received_at']),
                "result": {
                    "is_complete": is_complete,
                    "missing_count": len(missing_fields),
                    "missing_fields": missing_fields
                }
            }]
        }


class ResponseGenerationNode:
    """Node for generating email responses for Freight Forwarding and Customs Clearance Requests"""
    
    def __init__(self):
        self.llm = ChatOpenAI(
            model="gpt-4o-mini",
            temperature=0.7,
            api_key=settings.openai_api_key
        )
    
    def __call__(self, state: EmailAgentState) -> Dict[str, Any]:
        """Generate appropriate email response"""
        
        if not state.get('should_respond'):
            return {
                "response_message": None,
                "current_step": "end"
            }
        
        if state.get('is_complete'):
            # Generate confirmation message
            message = self._generate_confirmation_message(state)
            callback = getattr(self, '_last_confirmation_callback', None)
            operation_type = 'response_generation_confirmation'
        else:
            # Generate missing info request
            message = self._generate_missing_info_message(state)
            callback = getattr(self, '_last_missing_info_callback', None)
            operation_type = 'response_generation_missing_info'
        
        # Track AI usage from callback
        usage_data = None
        try:
            if callback and callback.total_tokens > 0:
                usage_data = {
                    'operation_type': operation_type,
                    'model': getattr(self.llm, 'model_name', 'gpt-4o-mini'),
                    'input_tokens': callback.prompt_tokens,
                    'output_tokens': callback.completion_tokens,
                    'email_id': state.get('email_id'),
                    'session_id': state.get('session_id')
                }
                print(f"[AI USAGE] Response generation captured from callback: {usage_data}", flush=True)
        except Exception as e:
            print(f"[WARNING] Failed to extract usage data: {e}", flush=True)
        
        # Store usage data in node attribute
        if usage_data:
            self._last_usage_data = usage_data
        else:
            self._last_usage_data = None
        
        result = {
            "response_message": message,
            "current_step": "end",
            "agent_logs": state.get("agent_logs", []) + [{
                "step": "generate_response",
                "timestamp": str(state['received_at']),
                "result": {
                    "response_type": "confirmation" if state.get('is_complete') else "missing_info",
                    "message_length": len(message)
                }
            }]
        }
        
        return result
    
    def _generate_confirmation_message(self, state: EmailAgentState) -> str:
        """Generate confirmation message for complete information"""
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a helpful freight forwarding and customs clearance customer service agent.
Generate a professional and friendly email confirming that you received all necessary 
information and that a clearance job has been created.

Include:
1. Thank them for providing complete information.
2. Briefly summarize the key details (Origin, Destination, Cargo, Service) to show you understood.
3. Mention that their request is being processed and next steps.
4. Offer to assist with any questions.

DO NOT include any signature, closing, or contact information at the end. Just end with the message body."""),
            ("human", """Generate a confirmation email for this freight forwarding/customs clearance request:

Origin: {sender_city}
Destination: {recipient_city}
Cargo: {cargo_description}
Service: {service_type}
Transport: {transport_mode}

Extracted information:
{extracted_info}""")
        ])
        
        extracted_info = state.get('extracted_info', {})
        
        formatted_prompt = prompt.format_messages(
            sender_city=extracted_info.get('sender_city', extracted_info.get('sender_country', 'Unknown Origin')),
            recipient_city=extracted_info.get('recipient_city', extracted_info.get('recipient_country', 'Unknown Destination')),
            cargo_description=extracted_info.get('cargo_description', extracted_info.get('package_description', 'Cargo')),
            service_type=extracted_info.get('service_type', 'Standard'),
            transport_mode=extracted_info.get('transport_mode', 'TBD'),
            extracted_info=json.dumps(extracted_info, indent=2)
        )
        
        callback = TokenUsageCallback()
        response = self.llm.invoke(formatted_prompt, config={"callbacks": [callback]})
        self._last_confirmation_response = response  # Store for usage tracking
        self._last_confirmation_callback = callback  # Store callback for usage data
        
        # Append real signature from config
        message = response.content
        signature_parts = []
        if state.get('user_name'):
            signature_parts.append(state['user_name'])
        if state.get('user_position'):
            signature_parts.append(state['user_position'])
        if state.get('company_name'):
            signature_parts.append(state['company_name'])
        
        print(f"[SIGNATURE CONFIRM] user_name={state.get('user_name')}, position={state.get('user_position')}, company={state.get('company_name')}", flush=True)
        print(f"[SIGNATURE CONFIRM] signature_parts={signature_parts}", flush=True)
        
        if signature_parts:
            message += f"\n\nBest regards,\n{chr(10).join(signature_parts)}"
            print(f"[SIGNATURE CONFIRM] Appended signature. Final message length={len(message)}", flush=True)
        else:
            print(f"[SIGNATURE CONFIRM] No config values, skipping signature", flush=True)
        
        return message
    
    def _generate_missing_info_message(self, state: EmailAgentState) -> str:
        """Generate message requesting missing information"""
        
        # Determine if this is customs clearance or freight forwarding based on category
        category = state.get('category', '').lower()
        is_customs = 'clearance' in category or 'customs' in category or 'documentation' in category
        
        # Determine request type for the prompt
        if is_customs:
            request_type = "customs clearance request"
            context_hint = "These documents are required to process the customs clearance."
        else:
            request_type = "freight request"
            context_hint = "This information will help prepare an accurate quote for your shipment."
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", f"""You are a helpful and friendly freight forwarding and customs clearance customer service agent.
Generate a warm, sweet, and caring email requesting missing information for a {request_type}.

Tone guidelines:
- Be genuinely warm and caring, show enthusiasm to help
- Use friendly phrases like "I'd love to help!", "Happy to assist!", "Almost there!"
- Keep it cheerful and encouraging
- DO NOT mention what information you already have - only ask for what's missing
- Simply acknowledge their request warmly and ask for the needed details
- Use natural, sweet language - like talking to someone you genuinely care about
- Keep it short - 2-3 sentences maximum
- Add a positive, encouraging note
- Specifically mention "{request_type}" in your response (not "freight request" if this is customs clearance)

DO NOT include any signature, closing, or contact information at the end. Just end with the message body."""),
            ("human", """Generate a request for missing information.

Request type: {request_type}
Missing information needed:
{missing_fields}

Context: {context_hint}

Make it warm, sweet, and genuinely helpful.""")
        ])
        
        missing_fields = state.get('missing_fields', [])
        
        # Format missing fields nicely - check if they're documents or data fields
        formatted_items = []
        for field in missing_fields:
            # Clean up the field name
            clean_field = field.replace('_', ' ').strip()
            
            # Check if it's a document (contains "Document:" prefix or common document names)
            if clean_field.lower().startswith('document:'):
                # Remove "Document:" prefix
                clean_field = clean_field[9:].strip()
            
            # Capitalize properly
            formatted_items.append(f"- {clean_field.title()}")
        
        formatted_missing = "\n".join(formatted_items)
        
        formatted_prompt = prompt.format_messages(
            request_type=request_type,
            missing_fields=formatted_missing,
            context_hint=context_hint
        )
        
        callback = TokenUsageCallback()
        response = self.llm.invoke(formatted_prompt, config={"callbacks": [callback]})
        self._last_missing_info_response = response  # Store for usage tracking
        self._last_missing_info_callback = callback  # Store callback for usage data
        
        # Append real signature from config
        message = response.content
        signature_parts = []
        if state.get('user_name'):
            signature_parts.append(state['user_name'])
        if state.get('user_position'):
            signature_parts.append(state['user_position'])
        if state.get('company_name'):
            signature_parts.append(state['company_name'])
        
        print(f"[SIGNATURE MISSING] user_name={state.get('user_name')}, position={state.get('user_position')}, company={state.get('company_name')}", flush=True)
        print(f"[SIGNATURE MISSING] signature_parts={signature_parts}", flush=True)
        
        if signature_parts:
            message += f"\n\nBest regards,\n{chr(10).join(signature_parts)}"
            print(f"[SIGNATURE MISSING] Appended signature. Final message length={len(message)}", flush=True)
        else:
            print(f"[SIGNATURE MISSING] No config values, skipping signature", flush=True)
        
        return message