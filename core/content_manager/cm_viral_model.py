"""
Viral Prediction Model

Predicts which approved videos will perform well based on historical data.
"""

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)


class ViralPredictor:
    """
    Simple viral prediction based on historical patterns.
    
    In production, this would use ML. For now, uses rule-based scoring.
    """
    
    def __init__(self, memory):
        self.memory = memory
        
    def predict_viral_score(
        self,
        candidate: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Predict how well a candidate will perform.
        
        Returns:
            {
                "score": 0-100,
                "potential": "low" | "medium" | "high" | "viral",
                "factors": [...],
                "recommendations": [...]
            }
        """
        score = 0
        factors = []
        recommendations = []
        
        # Factor 1: Base reaction potential (from research)
        base_score = candidate.get("reaction_potential", 5)
        score += base_score * 5  # 0-50 points
        factors.append(f"Base reaction score: {base_score}/10")
        
        # Factor 2: Pillar performance
        pillar = candidate.get("category", "drama")
        pillar_perf = self.memory.get_pillar_performance(pillar)
        if pillar_perf:
            avg_views = pillar_perf.get("avg_views", 0)
            if avg_views > 10000:
                score += 20
                factors.append(f"Pillar '{pillar}' performs well ({avg_views:.0f} avg views)")
            elif avg_views > 5000:
                score += 10
                factors.append(f"Pillar '{pillar}' moderate ({avg_views:.0f} avg views)")
        else:
            score += 5  # Unknown pillar = small bonus
            factors.append(f"New pillar: {pillar}")
        
        # Factor 3: Source channel quality
        source_views = candidate.get("source_views", 0)
        if source_views > 1000000:
            score += 15
            factors.append("High-performing source channel")
        elif source_views > 100000:
            score += 10
            factors.append("Popular source channel")
        
        # Factor 4: Trending topic
        topic = candidate.get("source_title", "")[:30]
        trend = self.memory.get_trend_prediction(topic)
        if trend and trend.get("confidence", 0) > 0.7:
            score += 20
            factors.append(f"Topic trending (confidence: {trend['confidence']})")
            recommendations.append("Post soon - topic is hot")
        
        # Factor 5: Optimal posting time
        optimal = self.memory.get_optimal_post_time(pillar)
        if optimal:
            recommendations.append(f"Best time: {optimal.get('day_of_week')} {optimal.get('hour_of_day')}:00")
        
        # Factor 6: Engagement signals
        likes = candidate.get("likes", 0)
        comments = candidate.get("comments", 0)
        views = candidate.get("source_views", 1)
        
        if views > 0:
            engagement_rate = (likes + comments) / views
            if engagement_rate > 0.05:  # 5%
                score += 10
                factors.append(f"High engagement: {engagement_rate*100:.1f}%")
        
        # Cap score
        score = min(score, 100)
        
        # Determine potential
        if score >= 80:
            potential = "viral"
        elif score >= 60:
            potential = "high"
        elif score >= 40:
            potential = "medium"
        else:
            potential = "low"
        
        return {
            "score": score,
            "potential": potential,
            "factors": factors,
            "recommendations": recommendations,
            "candidate_id": candidate.get("id"),
            "source_title": candidate.get("source_title", "")[:50]
        }
    
    def batch_predict(
        self,
        candidates: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Predict viral potential for multiple candidates."""
        results = []
        
        for candidate in candidates:
            prediction = self.predict_viral_score(candidate)
            results.append(prediction)
        
        # Sort by score
        results.sort(key=lambda x: x["score"], reverse=True)
        
        return results
    
    def get_top_predictions(
        self,
        candidates: List[Dict[str, Any]],
        top_n: int = 5,
    ) -> List[Dict[str, Any]]:
        """Get top N viral predictions."""
        all_predictions = self.batch_predict(candidates)
        return all_predictions[:top_n]
