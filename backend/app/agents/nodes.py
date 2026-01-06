from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate
from langchain.output_parsers import PydanticOutputParser
from langchain_core.callbacks import BaseCallbackHandler
from typing import Dict, Any, List, Optional
import json
from functools import wraps

from app.config import settings
from app.agents.state import EmailAgentState
from app.models.schemas import EmailClassification, ExtractedShipmentInfo, EmailCategoryEnum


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
        instructions += f"\n{category_num}. **shipping_request**: \n"
        instructions += "   - Generic shipping/freight requests that don't match any custom category above.\n"
        instructions += "   - ONLY use this if the email is about shipping but doesn't fit custom categories.\n"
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
        
        # DEBUG: Log the category instructions
        print(f"[AI PROMPT] Category Instructions:", flush=True)
        print(category_instructions, flush=True)
        print(f"[AI PROMPT] Email Subject: {state['subject']}", flush=True)
        print(f"[AI PROMPT] Email Body Preview: {state['body'][:200]}...", flush=True)
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", f"""You are an expert email classifier for a logistics company.
Your job is to analyze incoming emails and categorize them.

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
  * "Ship electronics to London" → Category: "Electronics", is_shipping_request: TRUE
  * "Where are my household materials?" → Category: "Household_Materials", is_shipping_request: FALSE (it's a query)
  * "I need household items shipped" → Category: "Household_Materials", is_shipping_request: TRUE
  * "Send payment invoices" → Category: "Payment" (if that category exists), is_shipping_request: TRUE

**CRITICAL: Distinguish between ENQUIRY (query) and SHIPMENT REQUEST:**

**SET is_shipping_request to FALSE (it's an ENQUIRY/QUERY) if:**
- Email asks for "rates", "quotes", "options", "services available", "indicative pricing"
- Email says "please advise", "kindly share", "looking for information", "would like to enquire"
- Email says "to be confirmed", "to be discussed", "preliminary information"
- Email is asking questions about services WITHOUT providing specific cargo details
- Email requests "guidance", "available options", "basic details"
- Email is just asking questions (tracking, general inquiry, information requests)
- Email is spam or unrelated

**SET is_shipping_request to TRUE (it's an ACTUAL SHIPMENT REQUEST) if:**
- Email provides SPECIFIC cargo details (weight, dimensions, quantity, description)
- Email says "please arrange shipment", "book this shipment", "we need to ship"
- Email has actual package/cargo information ready to be shipped
- Email includes tracking numbers, booking references, or existing shipment details
- Email contains complete origin AND destination addresses with dates

Provide your classification with a confidence score (0-1) and reasoning.

{{format_instructions}}"""),
            ("human", """Subject: {subject}

From: {sender_email} ({sender_name})

Body:
{body}

Step 1: What is the main topic/items in this email?
Step 2: Go through each custom category description and check alignment.
Step 3: Classify based on best match.""")
        ])
        
        formatted_prompt = prompt.format_messages(
            format_instructions=self.parser.get_format_instructions(),
            subject=state['subject'],
            sender_email=state['sender_email'],
            sender_name=state.get('sender_name', 'Unknown'),
            body=state['body']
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
                "is_shipping_request": classification.is_shipping_request,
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
                "is_shipping_request": False,
                "category": "other",
                "classification_confidence": 0.0,
                "classification_reasoning": f"Error during classification: {str(e)}",
                "current_step": "end",
                "errors": state.get("errors", []) + [f"Classification error: {str(e)}"]
            }


class InformationExtractionNode:
    """Node for extracting shipment information from email"""
    
    def __init__(self):
        # Using gpt-4o-mini for processing forwarded threads
        self.llm = ChatOpenAI(
            model="gpt-4o-mini", 
            temperature=0,
            api_key=settings.openai_api_key
        )
        self.parser = PydanticOutputParser(pydantic_object=ExtractedShipmentInfo)
    
    def __call__(self, state: EmailAgentState) -> Dict[str, Any]:
        """Extract shipment information from the email"""
        
        # Only run extraction if it is a shipping request
        if not state.get('is_shipping_request'):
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
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are an expert at extracting shipping information from complex email threads, enquiries, and attached documents.

**CRITICAL INSTRUCTIONS FOR FORWARDED EMAILS:**
1. This email likely contains multiple "Forwarded message" headers. 
2. **IGNORE** the header information of the forwarder (the person sending *this* email).
3. Look for the **ORIGINAL REQUESTER** signature at the bottom of the deepest message in the thread.
4. Extract the 'Sender Name' from that original signature.

**LOCATION INTELLIGENCE:**
- If you see Airport/Port Codes (e.g., IST, RUH, JED, LHR, DXB), map them to their Cities (e.g., IST -> Istanbul, RUH -> Riyadh).
- "Dry Port" -> Extract as the City/Location.
- For enquiries mentioning "Origin: China", "Destination: Saudi Arabia", extract these as sender_country and recipient_country.
- Map country names to specific cities if mentioned (e.g., "China" -> "China", "Saudi Arabia" -> "Saudi Arabia").

**DATA EXTRACTION FOR ENQUIRIES:**
- **IMPORTANT**: Even if this is an enquiry (not a confirmed shipment), extract whatever information IS mentioned.
- Look for patterns like:
  * "Origin: [location]" or "From: [location]" -> sender_city/sender_country
  * "Destination: [location]" or "To: [location]" -> recipient_city/recipient_country
  * "Mode: Air/Sea" or "Shipment by: Air" -> transport_mode
  * "Cargo: [description]" or "Goods: [items]" -> package_description
  * "Shipper: [name]" or "Sender: [name]" -> sender_name
  * "Consignee: [name]" or "Receiver: [name]" -> recipient_name

**SHIPMENT REFERENCES:**
- Extract ALL available information into the correct fields defined in the schema.
- Combine Commodity, Temperature, and Container Type into 'package_description'.
- **CRITICAL**: Extract shipment references like HS Code, Tracking Number, Booking Number, Reference Number, Bill of Lading.
- Look for patterns like \"HS Code: 1234.56.78\", \"Tracking: ABC123456\", \"Ref: XYZ-001\", \"B/L: BLXYZ123\".
- **IMPORTANT**: If documents are attached, prioritize information from documents over email body text as documents are typically more accurate and complete.

{format_instructions}"""),
            ("human", """Subject: {subject}

From: {sender_email} ({sender_name})

Body:
{body}

{attachment_context}

Extract all shipping information from this email and any attached documents.""")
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
            extracted = self.parser.parse(response.content)
            
            # Track AI usage from callback
            usage_data = None
            try:
                if callback.total_tokens > 0:
                    usage_data = {
                        'operation_type': 'shipment_extraction',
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
    """Node for validating completeness of extracted information"""
    
    # We require specific fields to consider a request "complete" enough to process
    REQUIRED_FIELDS = [
        "package_description"
    ]
    
    def __call__(self, state: EmailAgentState) -> Dict[str, Any]:
        """Validate extracted information for completeness"""
        
        extracted_info = state.get('extracted_info', {})
        
        # Logic: We need at least a City OR an Address for Origin and Destination
        has_origin = extracted_info.get('sender_city') or extracted_info.get('sender_address')
        has_dest = extracted_info.get('recipient_city') or extracted_info.get('recipient_address')
        has_package = extracted_info.get('package_description')

        missing_fields = []
        if not has_origin:
            missing_fields.append("sender_city")
        if not has_dest:
            missing_fields.append("recipient_city")
        if not has_package:
            missing_fields.append("package_description")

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
    """Node for generating email responses for Shipping Requests"""
    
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
            ("system", """You are a helpful logistics customer service agent.
Generate a professional and friendly email confirming that you received all necessary 
shipping information and that a shipment session has been created.

Include:
1. Thank them for providing complete information.
2. Briefly summarize the key details (Origin, Destination, Package) to show you understood.
3. Mention that their shipment request is being processed.
4. Offer to assist with any questions.

DO NOT include any signature, closing, or contact information at the end. Just end with the message body."""),
            ("human", """Generate a confirmation email for this shipment request:

Origin: {sender_city}
Destination: {recipient_city}
Package: {package_description}

Extracted information:
{extracted_info}""")
        ])
        
        extracted_info = state.get('extracted_info', {})
        
        formatted_prompt = prompt.format_messages(
            sender_city=extracted_info.get('sender_city', 'Unknown Origin'),
            recipient_city=extracted_info.get('recipient_city', 'Unknown Destination'),
            package_description=extracted_info.get('package_description', 'Package'),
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
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a helpful and friendly logistics customer service agent.
Generate a warm, sweet, and caring email requesting missing information for a shipping request.

Tone guidelines:
- Be genuinely warm and caring, show enthusiasm to help
- Use friendly phrases like "I'd love to help!", "Happy to assist!", "Almost there!"
- Keep it cheerful and encouraging
- DO NOT mention what information you already have - only ask for what's missing
- Simply acknowledge their request warmly and ask for the needed details
- Use natural, sweet language - like talking to someone you genuinely care about
- Keep it short - 2-3 sentences maximum
- Add a positive, encouraging note

DO NOT include any signature, closing, or contact information at the end. Just end with the message body."""),
            ("human", """Generate a request for missing information.

Missing information needed:
{missing_fields}

Make it warm, sweet, and genuinely helpful.""")
        ])
        
        missing_fields = state.get('missing_fields', [])
        
        # Format missing fields nicely
        formatted_missing = "\n".join([f"- {field.replace('_', ' ').title()}" for field in missing_fields])
        
        formatted_prompt = prompt.format_messages(
            missing_fields=formatted_missing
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