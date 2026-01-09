from langgraph.graph import StateGraph, END
from typing import Dict, Any, List, Optional

from app.agents.state import EmailAgentState
from app.agents.nodes import (
    EmailClassificationNode,
    InformationExtractionNode,
    ValidationNode,
    ResponseGenerationNode
)
from app.models.models import AIUsageLog


class EmailProcessingAgent:
    """
    LangGraph-based agent for processing emails and managing freight forwarding and customs clearance requests
    
    Workflow:
    1. Classify email (freight/customs request or not)
    2. Extract freight forwarding and customs clearance information
    3. Validate completeness
    4. Generate appropriate response
    """
    
    def __init__(self, custom_categories: Optional[List[Dict]] = None):
        # Initialize nodes with custom categories
        self.classify_node = EmailClassificationNode(custom_categories=custom_categories)
        self.extract_node = InformationExtractionNode()
        self.validate_node = ValidationNode()
        self.response_node = ResponseGenerationNode()
        
        # Build graph
        self.graph = self._build_graph()
    
    def _build_graph(self) -> StateGraph:
        """Build the LangGraph workflow"""
        
        # Create state graph
        workflow = StateGraph(EmailAgentState)
        
        # Add nodes
        workflow.add_node("classify", self.classify_node)
        workflow.add_node("extract_info", self.extract_node)
        workflow.add_node("validate", self.validate_node)
        workflow.add_node("generate_response", self.response_node)
        
        # Define edges
        workflow.set_entry_point("classify")
        
        # After classification, go to extraction
        workflow.add_edge("classify", "extract_info")
        
        # After extraction, go to validation
        workflow.add_edge("extract_info", "validate")
        
        # After validation, generate response
        workflow.add_edge("validate", "generate_response")
        
        # After response generation, end
        workflow.add_edge("generate_response", END)
        
        return workflow.compile()
    
    def process_email(self, email_data: Dict[str, Any]) -> EmailAgentState:
        """
        Process an email through the agent workflow
        
        Args:
            email_data: Dictionary containing email information
                - message_id: Email message ID
                - thread_id: Email conversation/thread ID
                - sender_email: Sender email address
                - sender_name: Sender name
                - subject: Email subject
                - body: Email body
                - received_at: When email was received
                - is_shipping_related: Boolean hint from heuristics
                - thread_context: List of previous emails in thread
                
        Returns:
            Final state after processing
        """
        
        # Initialize state with data from the Service
        initial_state: EmailAgentState = {
            "email_id": email_data.get("email_id"),
            "message_id": email_data["message_id"],
            "thread_id": email_data.get("thread_id"),
            "sender_email": email_data["sender_email"],
            "sender_name": email_data.get("sender_name"),
            "subject": email_data["subject"],
            "body": email_data["body"],
            "received_at": email_data["received_at"],
            
            # Pass the heuristic hint for both new and legacy fields
            "is_freight_request": email_data.get("is_freight_related", email_data.get("is_shipping_related", False)),
            "is_shipping_request": email_data.get("is_freight_related", email_data.get("is_shipping_related", False)),  # Legacy
            
            "category": "other",
            "classification_confidence": 0.0,
            "classification_reasoning": "",
            "extracted_info": {},
            "is_complete": False,
            "missing_fields": [],
            "should_respond": False,
            "response_message": None,
            "response_sent": False,
            "current_step": "classify",
            "errors": [],
            "agent_logs": [],
            
            # Ensure thread context is passed if available
            "thread_context": email_data.get("thread_context", []),
            
            # Pass attachment data if available
            "attachment_data": email_data.get("attachment_data")
        }
        
        # Run the graph
        # This executes the nodes defined in _build_graph in order
        result = self.graph.invoke(initial_state)
        
        # Extract and log AI usage from node attributes
        self._extract_and_log_ai_usage(email_data.get('db_session'), email_data.get('email_id'))
        
        return result
    
    def _extract_and_log_ai_usage(self, db_session=None, email_id=None):
        """Extract AI usage from node attributes and log to database"""
        if not db_session:
            print(f"[AI USAGE DEBUG] No db_session provided, skipping logging", flush=True)
            return
        
        try:
            from app.services.ai_usage_service import AIUsageTracker
            tracker = AIUsageTracker(db_session)
            
            # Check classification node
            if hasattr(self.classify_node, '_last_usage_data') and self.classify_node._last_usage_data:
                usage = self.classify_node._last_usage_data
                print(f"[AI USAGE] Logging classification: {usage}", flush=True)
                tracker.log_usage(
                    operation_type=usage['operation_type'],
                    model=usage['model'],
                    input_tokens=usage['input_tokens'],
                    output_tokens=usage['output_tokens'],
                    email_id=usage.get('email_id', email_id)
                )
            
            # Check extraction node
            if hasattr(self.extract_node, '_last_usage_data') and self.extract_node._last_usage_data:
                usage = self.extract_node._last_usage_data
                print(f"[AI USAGE] Logging extraction: {usage}", flush=True)
                tracker.log_usage(
                    operation_type=usage['operation_type'],
                    model=usage['model'],
                    input_tokens=usage['input_tokens'],
                    output_tokens=usage['output_tokens'],
                    email_id=usage.get('email_id', email_id),
                    session_id=usage.get('session_id')
                )
            
            # Check response generation node
            if hasattr(self.response_node, '_last_usage_data') and self.response_node._last_usage_data:
                usage = self.response_node._last_usage_data
                print(f"[AI USAGE] Logging response generation: {usage}", flush=True)
                tracker.log_usage(
                    operation_type=usage['operation_type'],
                    model=usage['model'],
                    input_tokens=usage['input_tokens'],
                    output_tokens=usage['output_tokens'],
                    email_id=usage.get('email_id', email_id),
                    session_id=usage.get('session_id')
                )
            
            print(f"[AI USAGE] All usage logs saved successfully", flush=True)
        except Exception as e:
            print(f"[ERROR] Failed to log AI usage: {e}", flush=True)
            import traceback
            traceback.print_exc()
    
    def get_workflow_visualization(self) -> str:
        """Get a text representation of the workflow"""
        return """
Email Processing Workflow:
==========================

1. CLASSIFY
   - Determine if email is a shipping/logistics request
   - Categorize email type
   - Calculate confidence score
   ↓

2. EXTRACT_INFO
   - Extract sender information (Original Sender from forwarded threads)
   - Extract recipient information
   - Extract package details
   - Map Airport Codes (IST, RUH) to Cities
   ↓

3. VALIDATE
   - Check for essential fields (Origin, Destination, Package)
   - Identify missing information
   - Determine if shipment is ready
   ↓

4. GENERATE_RESPONSE
   - If complete: Send confirmation
   - If incomplete: Request missing info
   ↓

5. END
   - Update database
   - Send email response
"""


def create_email_agent(custom_categories: Optional[List[Dict]] = None) -> EmailProcessingAgent:
    """
    Factory function to create an email processing agent with custom categories.
    
    Args:
        custom_categories: List of custom category dictionaries from the database
        
    Returns:
        EmailProcessingAgent instance configured with custom categories
    """
    return EmailProcessingAgent(custom_categories=custom_categories)


# Create default instance for backward compatibility
email_agent = EmailProcessingAgent()