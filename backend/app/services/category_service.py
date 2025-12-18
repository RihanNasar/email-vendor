"""
Service for managing custom email categories with duplicate detection.
Uses AI-powered semantic similarity via OpenAI embeddings.
"""

from typing import List, Dict, Optional, Set
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models.models import CustomCategory
from app.models.schemas import CustomCategoryCreate, CustomCategoryUpdate
from difflib import SequenceMatcher
import re
import numpy as np
from openai import OpenAI
from app.config import settings


class CategoryService:
    """Service for custom category management with AI-powered duplicate detection"""
    
    def __init__(self, db: Session):
        self.db = db
        self.max_categories = 5
        self.openai_client = OpenAI(api_key=settings.openai_api_key) if settings.openai_api_key else None
    
    def get_all_categories(self, active_only: bool = False) -> List[CustomCategory]:
        """Get all custom categories"""
        query = self.db.query(CustomCategory)
        if active_only:
            query = query.filter(CustomCategory.active == True)
        return query.order_by(CustomCategory.created_at.desc()).all()
    
    def get_category_by_id(self, category_id: int) -> Optional[CustomCategory]:
        """Get category by ID"""
        return self.db.query(CustomCategory).filter(CustomCategory.id == category_id).first()
    
    def get_category_count(self) -> int:
        """Get count of active custom categories"""
        return self.db.query(func.count(CustomCategory.id)).filter(CustomCategory.active == True).scalar()
    
    def _normalize_word(self, word: str) -> str:
        """Normalize a word by removing common suffixes"""
        word = word.lower().strip()
        # Remove plural 's', 'es', or 'ies'
        if word.endswith('ies') and len(word) > 4:
            return word[:-3] + 'y'
        elif word.endswith('es') and len(word) > 3 and not word.endswith('ses'):
            return word[:-2]
        elif word.endswith('s') and len(word) > 2 and not word.endswith('ss'):
            return word[:-1]
        return word
    
    def _get_word_tokens(self, text: str) -> Set[str]:
        """Extract and normalize word tokens from text"""
        words = re.findall(r'\w+', text.lower())
        return {self._normalize_word(w) for w in words if len(w) > 1}
    
    def _get_embedding(self, text: str) -> Optional[List[float]]:
        """
        Get OpenAI embedding for text.
        Uses text-embedding-3-small model for cost-effectiveness.
        Returns None if OpenAI is not configured.
        """
        if not self.openai_client:
            return None
        
        try:
            response = self.openai_client.embeddings.create(
                input=text,
                model="text-embedding-3-small"  # Cheaper and faster than ada-002
            )
            return response.data[0].embedding
        except Exception as e:
            print(f"[EMBEDDING ERROR] {str(e)}")
            return None
    
    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """Calculate cosine similarity between two vectors"""
        if not vec1 or not vec2:
            return 0.0
        
        try:
            v1 = np.array(vec1)
            v2 = np.array(vec2)
            
            dot_product = np.dot(v1, v2)
            norm_v1 = np.linalg.norm(v1)
            norm_v2 = np.linalg.norm(v2)
            
            if norm_v1 == 0 or norm_v2 == 0:
                return 0.0
            
            return float(dot_product / (norm_v1 * norm_v2))
        except Exception as e:
            print(f"[COSINE ERROR] {str(e)}")
            return 0.0
    
    def _semantic_similarity(self, name1: str, name2: str) -> float:
        """
        Calculate AI-powered semantic similarity using OpenAI embeddings.
        Returns cosine similarity score (0-1) where:
        - 0.9-1.0: Nearly identical meaning
        - 0.8-0.9: Very similar meaning
        - 0.7-0.8: Similar meaning
        - <0.7: Different meaning
        """
        # Get embeddings for both texts
        emb1 = self._get_embedding(name1)
        emb2 = self._get_embedding(name2)
        
        if not emb1 or not emb2:
            # Fallback to 0 if embeddings fail
            return 0.0
        
        return self._cosine_similarity(emb1, emb2)
    
    def check_duplicate(self, name: str, exclude_id: Optional[int] = None) -> Dict:
        """
        Check if a category name is similar to existing categories.
        Uses semantic similarity with fuzzy matching to detect duplicates.
        
        Detection methods:
        - SequenceMatcher ratio (catches: "Enquiry" vs "Queries", "Payment" vs "Payments")
        - Substring matching (catches: "Ship" vs "Shipping")
        - Plural/singular forms (catches: "Query" vs "Queries")
        - Common word variations
        
        Returns:
            dict with is_similar, similar_to, similarity_scores, and message
        """
        existing_categories = self.get_all_categories(active_only=True)
        
        # Exclude the category being updated
        if exclude_id:
            existing_categories = [c for c in existing_categories if c.id != exclude_id]
        
        similar_categories = []
        similarity_scores = {}
        
        name_lower = name.lower().strip()
        name_tokens = self._get_word_tokens(name)
        
        for category in existing_categories:
            cat_name_lower = category.name.lower().strip()
            cat_tokens = self._get_word_tokens(category.name)
            
            # 1. Fuzzy string matching (catches similar spellings)
            fuzzy_ratio = SequenceMatcher(None, name_lower, cat_name_lower).ratio()
            
            # 2. Normalized comparison (after removing plurals)
            name_norm = ' '.join(sorted([self._normalize_word(w) for w in name.split()]))
            cat_norm = ' '.join(sorted([self._normalize_word(w) for w in category.name.split()]))
            normalized_ratio = SequenceMatcher(None, name_norm, cat_norm).ratio()
            
            # 3. Word overlap (Jaccard similarity)
            if name_tokens and cat_tokens:
                intersection = len(name_tokens & cat_tokens)
                union = len(name_tokens | cat_tokens)
                word_overlap = intersection / union if union > 0 else 0
            else:
                word_overlap = 0
            
            # 4. Substring match
            is_substring = (
                name_lower in cat_name_lower or 
                cat_name_lower in name_lower or
                name_norm in cat_norm or
                cat_norm in name_norm
            )
            
            # 5. AI-Powered Semantic similarity using OpenAI embeddings
            semantic_score = self._semantic_similarity(name, category.name)
            
            # Decision logic: Consider similar if ANY of these conditions are met
            is_similar = (
                fuzzy_ratio > 0.7 or          # High character similarity (Payment vs Payments)
                normalized_ratio > 0.75 or     # Similar after normalization (Query vs Queries)
                word_overlap > 0.6 or          # Significant word overlap (Invoice Request vs Invoice)
                (is_substring and len(name_lower) > 3) or  # Substring (Ship vs Shipping)
                semantic_score > 0.55          # AI semantic similarity (works for ANY words, not just dictionary)
            )
            
            if is_similar:
                similar_categories.append(category.name)
                # Store detailed scores for debugging
                similarity_scores[category.name] = {
                    'fuzzy': round(fuzzy_ratio, 2),
                    'normalized': round(normalized_ratio, 2),
                    'word_overlap': round(word_overlap, 2),
                    'substring': is_substring,
                    'semantic': round(semantic_score, 2),
                    'max_score': round(max(fuzzy_ratio, normalized_ratio, word_overlap, semantic_score), 2)
                }
        
        if similar_categories:
            return {
                "is_similar": True,
                "similar_to": similar_categories,
                "similarity_scores": similarity_scores,
                "message": f"Category name is similar to existing: {', '.join(similar_categories)}"
            }
        
        return {
            "is_similar": False,
            "similar_to": None,
            "similarity_scores": None,
            "message": "No similar categories found"
        }
    
    def create_category(self, category_data: CustomCategoryCreate) -> CustomCategory:
        """Create a new custom category"""
        
        # Check if limit reached
        current_count = self.get_category_count()
        if current_count >= self.max_categories:
            raise ValueError(f"Maximum number of custom categories ({self.max_categories}) reached")
        
        # Check for duplicates
        duplicate_check = self.check_duplicate(category_data.name)
        if duplicate_check["is_similar"]:
            raise ValueError(duplicate_check["message"])
        
        # Create category
        category = CustomCategory(
            name=category_data.name,
            description=category_data.description,
            keywords=category_data.keywords,
            color=category_data.color or "#6366f1"
        )
        
        self.db.add(category)
        self.db.commit()
        self.db.refresh(category)
        
        return category
    
    def update_category(self, category_id: int, update_data: CustomCategoryUpdate) -> CustomCategory:
        """Update an existing category"""
        category = self.get_category_by_id(category_id)
        
        if not category:
            raise ValueError("Category not found")
        
        # If name is being updated, check for duplicates
        if update_data.name and update_data.name != category.name:
            duplicate_check = self.check_duplicate(update_data.name, exclude_id=category_id)
            if duplicate_check["is_similar"]:
                raise ValueError(duplicate_check["message"])
        
        # Update fields
        if update_data.name:
            category.name = update_data.name
        if update_data.description:
            category.description = update_data.description
        if update_data.keywords is not None:
            category.keywords = update_data.keywords
        if update_data.color:
            category.color = update_data.color
        if update_data.active is not None:
            category.active = update_data.active
        
        self.db.commit()
        self.db.refresh(category)
        
        return category
    
    def delete_category(self, category_id: int) -> bool:
        """Soft delete a category by marking as inactive"""
        category = self.get_category_by_id(category_id)
        
        if not category:
            raise ValueError("Category not found")
        
        category.active = False
        self.db.commit()
        
        return True
    
    def get_categories_for_classification(self) -> List[Dict]:
        """
        Get active categories formatted for AI classification prompt.
        Returns both default and custom categories.
        """
        custom_categories = self.get_all_categories(active_only=True)
        
        # Default categories
        categories = [
            {
                "name": "shipping_request",
                "description": "Requests for shipping quotes, rates, or booking arrangements",
                "is_custom": False
            },
            {
                "name": "logistics_inquiry",
                "description": "General questions about logistics, delivery status, or shipping information",
                "is_custom": False
            },
            {
                "name": "spam",
                "description": "Unsolicited marketing, promotional content, or irrelevant messages",
                "is_custom": False
            }
        ]
        
        # Add custom categories
        for cat in custom_categories:
            categories.append({
                "name": cat.name.replace(" ", "_"),  # Preserve original case for better AI understanding
                "description": cat.description,
                "keywords": cat.keywords or [],
                "is_custom": True
            })
        
        return categories
