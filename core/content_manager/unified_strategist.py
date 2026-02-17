"""
Unified Strategist API

Combines all strategist components into a single interface.
"""

import logging
from typing import Any, Dict, List, Optional

from core.content_manager.memory import StrategyMemory
from core.content_manager.strategist_agents import MultiAgentStrategist
from core.content_manager.strategist_ab_testing import ABTestingEngine
from core.content_manager.strategist_competitors import CompetitorTracker, TrendPredictor, COMPETITOR_CHANNELS

log = logging.getLogger(__name__)


class UnifiedStrategist:
    """
    Unified API for all strategist capabilities.
    
    Combines:
    - Memory system
    - Multi-agent strategy
    - A/B testing
    - Competitor intelligence
    """
    
    def __init__(self, db):
        self.db = db
        self.memory = StrategyMemory(db)
        self.agents = MultiAgentStrategist(self.memory)
        self.ab_testing = ABTestingEngine(self.memory)
        self.competitors = CompetitorTracker(self.memory)
        self.trend_predictor = TrendPredictor(self.memory)
        
    # ==================== MEMORY ====================
    
    def get_pillar_performance(self, pillar: str) -> Dict[str, Any]:
        """Get performance metrics for a pillar."""
        return self.memory.get_pillar_performance(pillar)
    
    def get_all_pillar_performance(self) -> List[Dict[str, Any]]:
        """Get all pillar performance data."""
        return self.memory.get_all_pillar_performance()
    
    def get_creator_performance(self, account_id: str) -> Dict[str, Any]:
        """Get performance metrics for a creator."""
        return self.memory.get_creator_performance(account_id)
    
    def get_optimal_post_time(self, pillar: str = None) -> Dict[str, Any]:
        """Get optimal posting time."""
        return self.memory.get_optimal_post_time(pillar)
    
    def learn_from_upload(
        self,
        pillar: str,
        account_id: str,
        views: int,
        ctr: float,
        watch_time: float,
        title: str = None,
        thumbnail: str = None,
        post_time: str = None,
    ):
        """Learn from an upload's performance."""
        self.memory.learn_from_upload(
            pillar=pillar,
            account_id=account_id,
            views=views,
            ctr=ctr,
            watch_time=watch_time,
            title=title,
            thumbnail=thumbnail,
            post_time=post_time,
        )
    
    # ==================== RESEARCH STRATEGY ====================
    
    def plan_research(self, pillars: List[str] = None, target_count: int = 20) -> Dict[str, Any]:
        """Plan what the research agent should find."""
        return self.agents.research.plan_research(pillars, target_count)
    
    # ==================== CONTENT STRATEGY ====================
    
    def evaluate_candidate(self, candidate: Dict[str, Any]) -> Dict[str, Any]:
        """Evaluate if a candidate should be approved."""
        return self.agents.content.evaluate_candidate(candidate)
    
    def get_full_recommendation(self, candidate: Dict[str, Any]) -> Dict[str, Any]:
        """Get complete recommendation for a candidate."""
        return self.agents.get_full_recommendation(candidate)
    
    # ==================== TIMING STRATEGY ====================
    
    def recommend_post_time(self, pillar: str = None, account_id: str = None) -> Dict[str, Any]:
        """Recommend optimal posting time."""
        return self.agents.timing.recommend_post_time(pillar, account_id)
    
    # ==================== THUMBNAIL STRATEGY ====================
    
    def generate_thumbnail_ideas(self, candidate: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Generate thumbnail ideas."""
        return self.agents.thumbnail.generate_thumbnail_ideas(candidate)
    
    # ==================== TITLE STRATEGY ====================
    
    def generate_title_ideas(self, candidate: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Generate title ideas."""
        return self.agents.title.generate_title_ideas(candidate)
    
    # ==================== A/B TESTING ====================
    
    def create_title_test(self, content_id: str, titles: List[str]) -> str:
        """Create A/B test for titles."""
        return self.ab_testing.create_title_test(content_id, titles)
    
    def create_thumbnail_test(self, content_id: str, thumbnails: List[Dict]) -> str:
        """Create A/B test for thumbnails."""
        return self.ab_testing.create_thumbnail_test(content_id, thumbnails)
    
    def create_timing_test(self, content_id: str, times: List[Dict]) -> str:
        """Create A/B test for posting times."""
        return self.ab_testing.create_timing_test(content_id, times)
    
    def conclude_test(self, test_id: str, performance_data: Dict[str, Dict[str, float]]) -> Dict[str, Any]:
        """Conclude an A/B test."""
        return self.ab_testing.conclude_test(test_id, performance_data)
    
    def get_test_status(self, test_id: str) -> Dict[str, Any]:
        """Get A/B test status."""
        return self.ab_testing.get_test_status(test_id)
    
    def get_recent_tests(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent A/B tests."""
        return self.ab_testing.get_recent_tests(limit)
    
    # ==================== COMPETITOR INTELLIGENCE ====================
    
    def get_competitor_report(self) -> Dict[str, Any]:
        """Get full competitor intelligence report."""
        return self.competitors.get_competitor_report()
    
    def check_competitor_uploads(self) -> List[Dict[str, Any]]:
        """Check competitor uploads."""
        return self.competitors.check_competitor_uploads()
    
    # ==================== TREND PREDICTION ====================
    
    def analyze_topic(self, topic: str, **kwargs) -> Dict[str, Any]:
        """Analyze a topic's trend potential."""
        return self.trend_predictor.analyze_topic(topic, **kwargs)
    
    def predict_batch(self, topics: List[str]) -> List[Dict[str, Any]]:
        """Analyze multiple topics."""
        return self.trend_predictor.predict_batch(topics)
    
    def get_active_trends(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get active trends."""
        return self.memory.get_active_trends(limit)
    
    def add_trend_prediction(self, topic: str, predicted_peak: str, confidence: float):
        """Add a trend prediction."""
        self.memory.add_trend_prediction(topic, predicted_peak, confidence)
    
    # ==================== STATUS ====================
    
    def get_status(self) -> Dict[str, Any]:
        """Get overall strategist status."""
        return {
            "memory": {
                "pillars": len(self.get_all_pillar_performance()),
                "active_trends": len(self.get_active_trends()),
                "ab_tests": len(self.get_recent_tests(limit=100)),
            },
            "competitors": {
                "channels_tracked": sum(len(v) for v in COMPETITOR_CHANNELS.values()),
            },
            "components": {
                "memory": "operational",
                "agents": "operational",
                "ab_testing": "operational",
                "competitors": "operational",
            }
        }


# Singleton instance
_unified_strategist = None


def get_unified_strategist(db=None) -> UnifiedStrategist:
    """Get or create the unified strategist instance."""
    global _unified_strategist
    
    if _unified_strategist is None:
        if db is None:
            from core.content_manager.db import CMDatabase
            db = CMDatabase()
        _unified_strategist = UnifiedStrategist(db)
    
    return _unified_strategist
