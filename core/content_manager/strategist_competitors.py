"""
Competitor Intelligence System

Monitors top reaction channels and alerts on trends.
"""

import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)


# Top reaction channels to track
COMPETITOR_CHANNELS = {
    "reaction": [
        {"name": "NerdCity", "id": "UCtvSp1nFkKqrXjkT8uK5lMw"},
        {"name": "Danny Gonzalez", "id": "UC0M1eB8iP4_1qJ4_8u3lYw"},
        {"name": "Kurtis Conner", "id": "UCq2bGtq3uUe1y6V6Ry7P9qg"},
        {"name": "Mmrva", "id": "UCqFnjVemE_r9iZl5iN4pTtw"},
        {"name": "Biboo Tech", "id": "UCjM3JFVzegKzq0V8yQ2K8RQ"},
        {"name": "No Life Shaq", "id": "UC4bjR3J-5flH3P3r6zN7O_g"},
        {"name": "DangMattSmith", "id": "UCtL4i4Y8S3_e4lP4Y8u3lJw"},
        {"name": "CineDesi", "id": "UCvK5b-U4fAfF-JKF4x8Ptlw"},
        {"name": "OUR STUPID REACTIONS", "id": "UCwKx2Y8Y8S3_e4lP4Y8u3lJw"},
    ],
    "gaming": [
        {"name": "xQc", "id": "UC2t5bjwNCjODx6B2d6Jz3Kw"},
        {"name": "Ludwig", "id": "UCrT8D4NoDBKQJKq7dT2QxZQ"},
        {"name": "Mizkif", "id": "UC2T5bjwNCjODx6B2d6Jz3Kw"},
    ],
    "finance": [
        {"name": "Graham Stephan", "id": "UCJpx_4E0i5d8OGn2a9eX9g"},
        {"name": "Meet Kevin", "id": "UCU5gV7M6xBqwGKv2Y9eX9g"},
    ]
}


class CompetitorTracker:
    """Track competitor channels and detect trends."""
    
    def __init__(self, memory, web_search=None):
        self.memory = memory
        self.web_search = web_search
        
    def check_competitor_uploads(
        self,
        channel_ids: List[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Check if competitors recently uploaded.
        
        Returns list of recent uploads from tracked channels.
        """
        # This would integrate with YouTube API in production
        # For now, return placeholder
        
        alerts = []
        
        # Check last upload time for each channel
        # In production: call YouTube API to get recent uploads
        
        return alerts
    
    def detect_competitor_trends(self) -> List[Dict[str, Any]]:
        """
        Detect what topics competitors are covering.
        
        Returns:
            List of trends with competitor activity
        """
        trends = []
        
        # Get current active trends from memory
        active_trends = self.memory.get_active_trends(limit=10)
        
        # In production: analyze competitor content for patterns
        
        return trends
    
    def generate_alert(
        self,
        alert_type: str,
        channel: str,
        topic: str,
        urgency: str = "medium",
    ) -> Dict[str, Any]:
        """Generate a competitor alert."""
        
        alert = {
            "type": alert_type,
            "channel": channel,
            "topic": topic,
            "urgency": urgency,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "message": f"{channel} just posted about {topic}",
            "recommendation": self._get_recommendation(alert_type, topic)
        }
        
        log.info("Competitor alert: %s - %s", channel, topic)
        
        return alert
    
    def _get_recommendation(self, alert_type: str, topic: str) -> str:
        """Get recommendation based on alert type."""
        
        recommendations = {
            "competitor_upload": "React within 24-48 hours before topic saturates",
            "trend_emerging": "Get ahead of the trend - high potential for views",
            "competitor_viral": "Put your spin on this - opportunity for higher engagement",
            "gap_detected": "No competitors covering this - first mover advantage"
        }
        
        return recommendations.get(alert_type, "Monitor the situation")
    
    def get_competitor_report(self) -> Dict[str, Any]:
        """
        Get a full competitor intelligence report.
        
        Returns:
            {
                "recent_uploads": [...],
                "trending_topics": [...],
                "alerts": [...],
                "opportunities": [...]
            }
        """
        report = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "channels_tracked": sum(len(v) for v in COMPETITOR_CHANNELS.values()),
            "recent_uploads": [],
            "trending_topics": [],
            "alerts": [],
            "opportunities": []
        }
        
        # Check recent uploads
        recent = self.check_competitor_uploads()
        report["recent_uploads"] = recent[:10]
        
        # Detect trends
        trends = self.detect_competitor_trends()
        report["trending_topics"] = trends[:5]
        
        # Generate alerts for urgent items
        for trend in trends:
            if trend.get("urgency") == "high":
                alert = self.generate_alert(
                    alert_type="trend_emerging",
                    channel=trend.get("channel", "Unknown"),
                    topic=trend.get("topic", ""),
                    urgency="high"
                )
                report["alerts"].append(alert)
        
        # Find opportunities (gaps)
        report["opportunities"] = self._find_opportunities()
        
        return report
    
    def _find_opportunities(self) -> List[Dict[str, Any]]:
        """
        Find content gaps - topics competitors aren't covering.
        
        Returns list of potential opportunities.
        """
        opportunities = []
        
        # Get current trends
        trends = self.memory.get_active_trends(limit=20)
        
        # Get pillar performance
        pillar_perf = self.memory.get_all_pillar_performance()
        
        # Find pillars with low performance (opportunity)
        for pillar in pillar_perf:
            if pillar.get("avg_views", 0) < 3000:
                opportunities.append({
                    "type": "underserved_pillar",
                    "pillar": pillar.get("pillar"),
                    "avg_views": pillar.get("avg_views", 0),
                    "recommendation": f"Increase {pillar.get('pillar')} content - low competition"
                })
        
        return opportunities[:5]


class TrendPredictor:
    """Predict which topics will trend."""
    
    def __init__(self, memory):
        self.memory = memory
        
    def analyze_topic(
        self,
        topic: str,
        social_buzz: float = 0,
        search_volume: float = 0,
        competitor_activity: float = 0,
    ) -> Dict[str, Any]:
        """
        Analyze a topic and predict its trend potential.
        
        Returns:
            {
                "topic": str,
                "score": float,
                "predicted_peak": datetime,
                "confidence": float,
                "recommendation": str
            }
        """
        # Calculate trend score
        score = (
            social_buzz * 0.3 +
            search_volume * 0.3 +
            competitor_activity * 0.25 +
            (1 - competitor_activity) * 0.15  # Lower competition = higher score
        )
        
        # Predict peak (simplified - in production would use ML)
        days_until_peak = 3 if score > 0.7 else 7 if score > 0.5 else 14
        predicted_peak = datetime.now(timezone.utc) + timedelta(days=days_until_peak)
        
        # Confidence based on data availability
        confidence = min(0.5 + (social_buzz + search_volume) / 2, 0.9)
        
        # Recommendation
        if score > 0.7:
            recommendation = "POST_NOW - High urgency, trend peaking soon"
        elif score > 0.5:
            recommendation = "SCHEDULE - Good timing, prepare content"
        else:
            recommendation = "MONITOR - Not urgent, track for changes"
        
        return {
            "topic": topic,
            "score": score,
            "predicted_peak": predicted_peak.isoformat(),
            "confidence": confidence,
            "recommendation": recommendation,
            "urgency": "high" if score > 0.7 else "medium" if score > 0.5 else "low"
        }
    
    def predict_batch(
        self,
        topics: List[str],
    ) -> List[Dict[str, Any]]:
        """Analyze multiple topics."""
        
        results = []
        
        for topic in topics:
            # Get existing prediction from memory
            existing = self.memory.get_trend_prediction(topic)
            
            if existing:
                # Use existing prediction
                results.append(existing)
            else:
                # Analyze new topic
                analysis = self.analyze_topic(topic)
                results.append(analysis)
                
                # Store prediction
                self.memory.add_trend_prediction(
                    topic=topic,
                    predicted_peak=analysis["predicted_peak"],
                    confidence=analysis["confidence"],
                )
        
        return results
    
    def update_predictions_with_actual(
        self,
        topic: str,
        actual_peak: datetime,
    ):
        """Update a trend prediction with actual outcome to measure accuracy."""
        
        prediction = self.memory.get_trend_prediction(topic)
        
        if not prediction:
            return
        
        predicted_dt = datetime.fromisoformat(prediction["predicted_peak"].replace("Z", "+00:00"))
        
        # Calculate accuracy (days difference)
        diff_days = abs((actual_peak - predicted_dt).days)
        
        if diff_days == 0:
            accuracy = 1.0
        elif diff_days <= 1:
            accuracy = 0.9
        elif diff_days <= 3:
            accuracy = 0.7
        elif diff_days <= 7:
            accuracy = 0.5
        else:
            accuracy = 0.2
        
        # Update memory
        self.memory.update_trend_accuracy(
            topic=topic,
            actual_peak=actual_peak.isoformat(),
            accuracy_score=accuracy,
        )
        
        log.info("Updated trend accuracy for %s: %.1f%%", topic, accuracy * 100)
