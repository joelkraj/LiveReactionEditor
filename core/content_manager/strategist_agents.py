"""
Multi-Agent Strategist Architecture

Specialized agents for different strategy decisions:
- ResearchStrategist: What content to find
- ContentStrategist: What to make from candidates
- TimingStrategist: When to post
- ThumbnailStrategist: What thumbnail works
- TitleStrategist: What title works
"""

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)


class ResearchStrategist:
    """Decides what the research agent should find."""
    
    def __init__(self, memory):
        self.memory = memory
        
    def plan_research(
        self,
        pillars: List[str] = None,
        target_count: int = 20,
    ) -> Dict[str, Any]:
        """
        Create a research plan based on memory and trends.
        
        Returns:
            {
                "queries": [...],
                "priorities": {...},
                "reasons": {...}
            }
        """
        if not pillars:
            pillars = ["drama", "finance", "gaming", "tech", "commentary"]
        
        plan = {
            "queries": [],
            "priorities": {},
            "reasons": {}
        }
        
        # Get pillar performance from memory
        pillar_perf = self.memory.get_all_pillar_performance()
        pillar_dict = {p["pillar"]: p for p in pillar_perf}
        
        # Get active trends
        trends = self.memory.get_active_trends(limit=5)
        trend_topics = [t["topic"] for t in trends]
        
        # Build queries based on performance + trends
        for pillar in pillars:
            perf = pillar_dict.get(pillar, {})
            avg_views = perf.get("avg_views", 0)
            
            # Higher performing pillars get more quota
            if avg_views > 10000:
                quota = int(target_count * 0.3)
                priority = "high"
            elif avg_views > 5000:
                quota = int(target_count * 0.2)
                priority = "medium"
            else:
                quota = int(target_count * 0.1)
                priority = "low"
            
            plan["queries"].append({
                "pillar": pillar,
                "quota": quota,
                "trending": pillar in trend_topics
            })
            plan["priorities"][pillar] = priority
            plan["reasons"][pillar] = f"{avg_views:.0f} avg views, priority {priority}"
        
        # Add trend-based queries
        for trend in trends[:3]:
            plan["queries"].append({
                "topic": trend["topic"],
                "quota": 5,
                "trending": True,
                "confidence": trend.get("confidence", 0)
            })
        
        log.info("Research plan: %d queries", len(plan["queries"]))
        return plan


class ContentStrategist:
    """Decides what to make from briefed candidates."""
    
    def __init__(self, memory):
        self.memory = memory
        
    def evaluate_candidate(
        self,
        candidate: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Evaluate if a candidate should be approved.
        
        Returns:
            {
                "approved": bool,
                "score": float,
                "reason": str,
                "suggestions": [...]
            }
        ]
        """
        score = candidate.get("reaction_potential", 5)
        pillar = candidate.get("category", "drama")
        
        # Get pillar memory
        pillar_mem = self.memory.get_pillar_performance(pillar)
        
        # Check if this matches what works
        suggestions = []
        
        if pillar_mem:
            best_title = pillar_mem.get("best_title_pattern", "")
            if best_title and best_title not in candidate.get("source_title", ""):
                suggestions.append(f"Similar titles to '{best_title}' perform well")
            
            best_time = pillar_mem.get("best_post_time", "")
            if best_time:
                suggestions.append(f"Post at {best_time} for best performance")
        
        # Boost score if trending
        topic = candidate.get("source_title", "")[:30]
        trend = self.memory.get_trend_prediction(topic)
        if trend and trend.get("confidence", 0) > 0.7:
            score += 1
            suggestions.append("Topic is trending - high urgency")
        
        # Final decision
        approved = score >= 6
        
        return {
            "approved": approved,
            "score": min(score, 10),
            "reason": f"Score {score}/10" + (", trending" if trend else ""),
            "suggestions": suggestions
        }


class TimingStrategist:
    """Decides when to post for maximum reach."""
    
    def __init__(self, memory):
        self.memory = memory
        
    def recommend_post_time(
        self,
        pillar: str = None,
        account_id: str = None,
    ) -> Dict[str, Any]:
        """
        Recommend optimal posting time.
        
        Returns:
            {
                "day_of_week": "Saturday",
                "hour": 14,
                "timezone": "EST",
                "reason": str
            }
        """
        # Get optimal from memory
        optimal = self.memory.get_optimal_post_time(pillar)
        
        if optimal:
            return {
                "day_of_week": optimal.get("day_of_week", "Saturday"),
                "hour": optimal.get("hour_of_day", 14),
                "timezone": "America/New_York",
                "avg_ctr": optimal.get("avg_ctr", 0.05),
                "reason": f"Historical data shows {optimal.get('day_of_week')}s at {optimal.get('hour_of_day')} performs best"
            }
        
        # Default fallback
        return {
            "day_of_week": "Saturday",
            "hour": 14,
            "timezone": "America/New_York",
            "avg_ctr": 0.05,
            "reason": "Default recommendation"
        }


class ThumbnailStrategist:
    """Decides what thumbnail will work."""
    
    def __init__(self, memory):
        self.memory = memory
        
    def generate_thumbnail_ideas(
        self,
        candidate: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """
        Generate thumbnail ideas based on memory.
        
        Returns:
            [
                {"type": "face_reaction", "prompt": "..."},
                {"type": "text_overlay", "prompt": "..."},
                {"type": "collage", "prompt": "..."}
            ]
        """
        pillar = candidate.get("category", "drama")
        
        # Get pillar memory
        pillar_mem = self.memory.get_pillar_performance(pillar)
        
        ideas = []
        
        # Based on what works
        best_thumb = pillar_mem.get("best_thumbnail_pattern", "")
        
        # Generate ideas
        ideas.append({
            "type": "face_reaction",
            "prompt": f"Reacting to {candidate.get('source_title', 'this')[:50]} - shocked expression",
            "variant": 1
        })
        
        ideas.append({
            "type": "text_overlay",
            "prompt": f"NOT CLICKBAIT: {candidate.get('source_title', 'This')[:40]}",
            "variant": 2
        })
        
        ideas.append({
            "type": "collage",
            "prompt": f"Before and after reaction to {candidate.get('source_title', 'this')[:30]}",
            "variant": 3
        })
        
        return ideas


class TitleStrategist:
    """Decides what title will work."""
    
    def __init__(self, memory):
        self.memory = memory
        
    def generate_title_ideas(
        self,
        candidate: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """
        Generate title ideas based on memory.
        
        Returns:
            [
                {"title": "...", "style": "clickbait"},
                {"title": "...", "style": "curiosity"},
                ...
            ]
        """
        pillar = candidate.get("category", "drama")
        source_title = candidate.get("source_title", "")
        
        # Get pillar memory
        pillar_mem = self.memory.get_pillar_performance(pillar)
        
        ideas = []
        
        # Style 1: Reaction-focused
        ideas.append({
            "title": f"I Can't Believe This {source_title[:30]}...",
            "style": "reaction"
        })
        
        # Style 2: Curiosity
        ideas.append({
            "title": f"Why Is Everyone Talking About This? ({source_title[:25]})",
            "style": "curiosity"
        })
        
        # Style 3: Direct
        ideas.append({
            "title": f"Reacting to {source_title}",
            "style": "direct"
        })
        
        # Style 4: Drama
        ideas.append({
            "title": f"This Is Why We Can't Have Nice Things ({source_title[:25]})",
            "style": "drama"
        })
        
        # Style 5: Question
        ideas.append({
            "title": f"Is This The Most Insane {source_title[:30]} Yet?",
            "style": "question"
        })
        
        return ideas


class MultiAgentStrategist:
    """Main coordinator for all strategy agents."""
    
    def __init__(self, memory):
        self.memory = memory
        self.research = ResearchStrategist(memory)
        self.content = ContentStrategist(memory)
        self.timing = TimingStrategist(memory)
        self.thumbnail = ThumbnailStrategist(memory)
        self.title = TitleStrategist(memory)
        
    def get_full_recommendation(
        self,
        candidate: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Get complete recommendation for a candidate.
        
        Returns all strategy decisions:
        - Content approval
        - Post time
        - Thumbnail ideas
        - Title ideas
        """
        # Evaluate content
        content_eval = self.content.evaluate_candidate(candidate)
        
        # Get timing recommendation
        timing = self.timing.recommend_post_time(
            pillar=candidate.get("category")
        )
        
        # Get thumbnail ideas
        thumbnails = self.thumbnail.generate_thumbnail_ideas(candidate)
        
        # Get title ideas
        titles = self.title.generate_title_ideas(candidate)
        
        return {
            "content": content_eval,
            "timing": timing,
            "thumbnails": thumbnails,
            "titles": titles,
            "candidate_id": candidate.get("id"),
            "source_title": candidate.get("source_title")
        }
