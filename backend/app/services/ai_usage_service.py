"""
AI Usage Tracking Service
Tracks and calculates costs for GPT API usage
"""
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from typing import Dict, Optional, List
from app.models.models import AIUsageLog
from sqlalchemy import func, and_


# OpenAI Pricing (USD per 1K tokens) - Updated as of Dec 2024
PRICING = {
    "gpt-4": {
        "input": 0.03,
        "output": 0.06
    },
    "gpt-4o": {
        "input": 0.005,
        "output": 0.015
    },
    "gpt-4o-mini": {
        "input": 0.00015,
        "output": 0.0006
    },
    "gpt-3.5-turbo": {
        "input": 0.0015,
        "output": 0.002
    }
}


class AIUsageTracker:
    """Service for tracking AI API usage and calculating costs"""
    
    def __init__(self, db: Session):
        self.db = db
    
    @staticmethod
    def calculate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
        """
        Calculate the cost of an AI API call based on token usage.
        
        Args:
            model: Model name (e.g., "gpt-4", "gpt-4o-mini")
            input_tokens: Number of input tokens
            output_tokens: Number of output tokens
            
        Returns:
            Cost in USD
        """
        if model not in PRICING:
            # Default to gpt-4o-mini if model not found
            model = "gpt-4o-mini"
        
        pricing = PRICING[model]
        input_cost = (input_tokens / 1000) * pricing["input"]
        output_cost = (output_tokens / 1000) * pricing["output"]
        
        return round(input_cost + output_cost, 6)
    
    def log_usage(
        self,
        operation_type: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        email_id: Optional[int] = None,
        session_id: Optional[int] = None,
        metadata: Optional[Dict] = None
    ) -> AIUsageLog:
        """
        Log an AI API usage event.
        
        Args:
            operation_type: Type of operation (e.g., "email_classification")
            model: AI model used
            input_tokens: Number of input tokens
            output_tokens: Number of output tokens
            email_id: Optional email ID reference
            session_id: Optional session ID reference
            metadata: Optional additional metadata
            
        Returns:
            Created AIUsageLog instance
        """
        total_tokens = input_tokens + output_tokens
        cost = self.calculate_cost(model, input_tokens, output_tokens)
        
        log_entry = AIUsageLog(
            operation_type=operation_type,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            cost=cost,
            email_id=email_id,
            session_id=session_id,
            extra_metadata=metadata,  # FIXED: was 'metadata', should be 'extra_metadata'
            timestamp=datetime.utcnow()
        )
        
        print(f"[AI USAGE] Logging: {operation_type} | {model} | Tokens: {input_tokens}+{output_tokens}={total_tokens} | Cost: ${cost:.6f} | Email: {email_id}", flush=True)
        
        try:
            # Create a NEW independent session to avoid transaction conflicts
            from app.models.database import SessionLocal
            independent_session = SessionLocal()
            
            try:
                independent_session.add(log_entry)
                independent_session.commit()
                independent_session.refresh(log_entry)
                print(f"[AI USAGE] Successfully saved to database (ID: {log_entry.id})", flush=True)
                
                # Verify it was saved
                count = independent_session.query(AIUsageLog).count()
                print(f"[AI USAGE] Verification: Total records in DB: {count}", flush=True)
                
                return log_entry
            finally:
                independent_session.close()
                
        except Exception as e:
            print(f"[AI USAGE ERROR] Failed to add log entry: {e}", flush=True)
            import traceback
            traceback.print_exc()
            raise
    
    def get_total_usage(self, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None) -> Dict:
        """
        Get total usage statistics for a date range.
        
        Args:
            start_date: Start of date range (optional)
            end_date: End of date range (optional)
            
        Returns:
            Dictionary with total tokens, cost, and operation count
        """
        # Debug: Check total count in database
        total_count = self.db.query(AIUsageLog).count()
        print(f"[AI USAGE DEBUG] Total records in database: {total_count}", flush=True)
        
        query = self.db.query(
            func.sum(AIUsageLog.total_tokens).label('total_tokens'),
            func.sum(AIUsageLog.cost).label('total_cost'),
            func.count(AIUsageLog.id).label('operation_count')
        )
        
        if start_date:
            query = query.filter(AIUsageLog.timestamp >= start_date)
            print(f"[AI USAGE DEBUG] Filtering from: {start_date}", flush=True)
        if end_date:
            query = query.filter(AIUsageLog.timestamp <= end_date)
            print(f"[AI USAGE DEBUG] Filtering to: {end_date}", flush=True)
        
        result = query.first()
        
        print(f"[AI USAGE DEBUG] Query result: tokens={result.total_tokens}, cost={result.total_cost}, count={result.operation_count}", flush=True)
        
        return {
            'total_tokens': result.total_tokens or 0,
            'total_cost': round(result.total_cost or 0, 6),
            'operation_count': result.operation_count or 0
        }
    
    def get_usage_by_operation(self, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None) -> List[Dict]:
        """
        Get usage breakdown by operation type.
        
        Args:
            start_date: Start of date range (optional)
            end_date: End of date range (optional)
            
        Returns:
            List of dictionaries with operation breakdown
        """
        query = self.db.query(
            AIUsageLog.operation_type,
            func.sum(AIUsageLog.total_tokens).label('total_tokens'),
            func.sum(AIUsageLog.cost).label('total_cost'),
            func.count(AIUsageLog.id).label('operation_count')
        )
        
        if start_date:
            query = query.filter(AIUsageLog.timestamp >= start_date)
        if end_date:
            query = query.filter(AIUsageLog.timestamp <= end_date)
        
        results = query.group_by(AIUsageLog.operation_type).all()
        
        return [
            {
                'operation_type': r.operation_type,
                'total_tokens': r.total_tokens,
                'total_cost': round(r.total_cost, 6),
                'operation_count': r.operation_count
            }
            for r in results
        ]
    
    def get_daily_usage(self, days: int = 30) -> List[Dict]:
        """
        Get daily usage for the last N days.
        
        Args:
            days: Number of days to retrieve
            
        Returns:
            List of daily usage statistics
        """
        start_date = datetime.utcnow() - timedelta(days=days)
        
        # Group by date (truncate to day)
        query = self.db.query(
            func.date(AIUsageLog.timestamp).label('date'),
            func.sum(AIUsageLog.total_tokens).label('total_tokens'),
            func.sum(AIUsageLog.cost).label('total_cost'),
            func.count(AIUsageLog.id).label('operation_count')
        ).filter(
            AIUsageLog.timestamp >= start_date
        ).group_by(
            func.date(AIUsageLog.timestamp)
        ).order_by(
            func.date(AIUsageLog.timestamp)
        )
        
        results = query.all()
        
        return [
            {
                'date': r.date.isoformat() if r.date else None,
                'total_tokens': r.total_tokens,
                'total_cost': round(r.total_cost, 6),
                'operation_count': r.operation_count
            }
            for r in results
        ]
    
    def get_recent_logs(self, limit: int = 20) -> List[AIUsageLog]:
        """
        Get recent AI usage logs.
        
        Args:
            limit: Number of logs to retrieve
            
        Returns:
            List of AIUsageLog instances
        """
        return self.db.query(AIUsageLog).order_by(
            AIUsageLog.timestamp.desc()
        ).limit(limit).all()
    
    def get_usage_threshold_status(self, monthly_limit: float = 100.0) -> Dict:
        """
        Check usage against a monthly limit and return threshold status.
        
        Args:
            monthly_limit: Monthly budget limit in USD
            
        Returns:
            Dictionary with usage percentage and alert status
        """
        # Get current month usage
        start_of_month = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        usage = self.get_total_usage(start_date=start_of_month)
        
        percentage = (usage['total_cost'] / monthly_limit) * 100 if monthly_limit > 0 else 0
        
        alert_level = "none"
        if percentage >= 95:
            alert_level = "critical"
        elif percentage >= 80:
            alert_level = "warning"
        
        return {
            'current_cost': usage['total_cost'],
            'monthly_limit': monthly_limit,
            'remaining': max(0, monthly_limit - usage['total_cost']),
            'percentage_used': round(percentage, 1),
            'alert_level': alert_level
        }
    
    def get_reconciliation_report(self, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None) -> Dict:
        """
        Generate reconciliation report for manual comparison with OpenAI billing dashboard.
        Validates internal tracking consistency and provides summary data.
        
        Args:
            start_date: Start date for report (default: 30 days ago)
            end_date: End date for report (default: now)
            
        Returns:
            Dictionary with reconciliation data including:
            - Total usage by model
            - Cost breakdown
            - Operation counts
            - Data integrity checks
        """
        if not start_date:
            start_date = datetime.utcnow() - timedelta(days=30)
        if not end_date:
            end_date = datetime.utcnow()
        
        # Get all logs in date range
        logs = self.db.query(AIUsageLog).filter(
            and_(
                AIUsageLog.timestamp >= start_date,
                AIUsageLog.timestamp <= end_date
            )
        ).all()
        
        # Group by model
        model_summary = {}
        operation_summary = {}
        integrity_checks = {
            'total_logs': len(logs),
            'logs_with_missing_tokens': 0,
            'logs_with_zero_cost': 0,
            'recalculated_cost_matches': 0,
            'recalculated_cost_mismatches': 0
        }
        
        total_cost_logged = 0.0
        total_cost_recalculated = 0.0
        
        for log in logs:
            # Model summary
            if log.model not in model_summary:
                model_summary[log.model] = {
                    'total_input_tokens': 0,
                    'total_output_tokens': 0,
                    'total_tokens': 0,
                    'total_cost': 0.0,
                    'operation_count': 0
                }
            
            model_summary[log.model]['total_input_tokens'] += log.input_tokens or 0
            model_summary[log.model]['total_output_tokens'] += log.output_tokens or 0
            model_summary[log.model]['total_tokens'] += log.total_tokens or 0
            model_summary[log.model]['total_cost'] += log.cost or 0.0
            model_summary[log.model]['operation_count'] += 1
            
            # Operation summary
            if log.operation_type not in operation_summary:
                operation_summary[log.operation_type] = {
                    'count': 0,
                    'total_cost': 0.0
                }
            operation_summary[log.operation_type]['count'] += 1
            operation_summary[log.operation_type]['total_cost'] += log.cost or 0.0
            
            # Integrity checks
            if not log.input_tokens or not log.output_tokens:
                integrity_checks['logs_with_missing_tokens'] += 1
            
            if log.cost == 0:
                integrity_checks['logs_with_zero_cost'] += 1
            
            # Recalculate cost and compare
            recalculated_cost = self.calculate_cost(
                log.model,
                log.input_tokens or 0,
                log.output_tokens or 0
            )
            
            total_cost_logged += log.cost or 0.0
            total_cost_recalculated += recalculated_cost
            
            # Check if recalculated cost matches (within 0.0001 tolerance for floating point)
            if abs((log.cost or 0.0) - recalculated_cost) < 0.0001:
                integrity_checks['recalculated_cost_matches'] += 1
            else:
                integrity_checks['recalculated_cost_mismatches'] += 1
        
        # Round costs in model summary
        for model in model_summary:
            model_summary[model]['total_cost'] = round(model_summary[model]['total_cost'], 4)
        
        for operation in operation_summary:
            operation_summary[operation]['total_cost'] = round(operation_summary[operation]['total_cost'], 4)
        
        # Calculate discrepancy
        cost_discrepancy = round(total_cost_recalculated - total_cost_logged, 4)
        
        return {
            'date_range': {
                'start': start_date.isoformat(),
                'end': end_date.isoformat()
            },
            'summary': {
                'total_logged_cost': round(total_cost_logged, 4),
                'total_recalculated_cost': round(total_cost_recalculated, 4),
                'cost_discrepancy': cost_discrepancy,
                'discrepancy_percentage': round((abs(cost_discrepancy) / total_cost_logged * 100) if total_cost_logged > 0 else 0, 2)
            },
            'by_model': model_summary,
            'by_operation': operation_summary,
            'integrity_checks': integrity_checks,
            'status': 'healthy' if integrity_checks['recalculated_cost_mismatches'] == 0 and abs(cost_discrepancy) < 0.01 else 'needs_review'
        }
