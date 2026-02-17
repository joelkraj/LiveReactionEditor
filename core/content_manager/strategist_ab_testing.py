"""
A/B Testing Engine for Content Strategy

Automatically tests variants and learns from results.
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)


class ABTestingEngine:
    """
    A/B testing engine for titles, thumbnails, and timing.
    
    Flow:
    1. Create test with variants
    2. Track impressions and engagement
    3. Auto-conclude after N hours/days
    4. Update memory with winner
    """
    
    def __init__(self, memory):
        self.memory = memory
        
    def create_title_test(
        self,
        content_id: str,
        titles: List[str],
    ) -> str:
        """
        Create an A/B test for titles.
        
        Args:
            content_id: The content to test
            titles: List of title variants (2-5)
            
        Returns:
            test_id
        """
        variants = [{"id": f"title_{i}", "text": t, "type": "title"} for i, t in enumerate(titles)]
        
        test_id = self.memory.create_ab_test(
            test_type="title",
            content_id=content_id,
            variants=variants,
        )
        
        log.info("Created title A/B test %s with %d variants", test_id, len(variants))
        return test_id
    
    def create_thumbnail_test(
        self,
        content_id: str,
        thumbnails: List[Dict],
    ) -> str:
        """
        Create an A/B test for thumbnails.
        
        Args:
            content_id: The content to test
            thumbnails: List of thumbnail variants
            
        Returns:
            test_id
        """
        variants = [{"id": f"thumb_{i}", "data": t, "type": "thumbnail"} for i, t in enumerate(thumbnails)]
        
        test_id = self.memory.create_ab_test(
            test_type="thumbnail",
            content_id=content_id,
            variants=variants,
        )
        
        log.info("Created thumbnail A/B test %s with %d variants", test_id, len(variants))
        return test_id
    
    def create_timing_test(
        self,
        content_id: str,
        times: List[Dict],
    ) -> str:
        """
        Create an A/B test for posting times.
        
        Args:
            content_id: The content to test
            times: List of time options
            
        Returns:
            test_id
        """
        variants = [{"id": f"time_{i}", "data": t, "type": "timing"} for i, t in enumerate(times)]
        
        test_id = self.memory.create_ab_test(
            test_type="timing",
            content_id=content_id,
            variants=variants,
        )
        
        log.info("Created timing A/B test %s with %d variants", test_id, len(variants))
        return test_id
    
    def record_impression(
        self,
        test_id: str,
        variant_id: str,
    ):
        """
        Record that a variant was shown to a user.
        """
        # In a real implementation, this would track analytics
        log.debug("Impression: test=%s variant=%s", test_id, variant_id)
        
    def record_engagement(
        self,
        test_id: str,
        variant_id: str,
        metrics: Dict[str, float],
    ):
        """
        Record engagement metrics for a variant.
        
        Metrics could include:
        - ctr: click-through rate
        - watch_time: average watch time
        - likes: like count
        - shares: share count
        """
        log.info("Engagement: test=%s variant=%s metrics=%s", test_id, variant_id, metrics)
        
    def conclude_test(
        self,
        test_id: str,
        performance_data: Dict[str, Dict[str, float]],
    ) -> Dict[str, Any]:
        """
        Conclude an A/B test and determine winner.
        
        Args:
            test_id: The test to conclude
            performance_data: Dict of {variant_id: {metric: value}}
            
        Returns:
            {
                "test_id": str,
                "winner": str,
                "improvement_pct": float,
                "metrics": {...}
            }
        """
        test = self.memory.get_ab_test(test_id)
        
        if not test:
            log.warning("Test %s not found", test_id)
            return {"success": False, "error": "Test not found"}
        
        # Determine winner based on primary metric
        # For titles/thumbnails: CTR is primary
        # For timing: watch time is primary
        
        test_type = test.get("test_type", "title")
        
        if test_type in ["title", "thumbnail"]:
            primary_metric = "ctr"
        else:
            primary_metric = "watch_time"
        
        best_variant = None
        best_score = -1
        scores = {}
        
        for variant_id, metrics in performance_data.items():
            score = metrics.get(primary_metric, 0)
            scores[variant_id] = score
            
            if score > best_score:
                best_score = score
                best_variant = variant_id
        
        # Calculate improvement vs control (first variant)
        variants = test.get("variants", [])
        control_id = variants[0]["id"] if variants else None
        control_score = scores.get(control_id, 0)
        
        if control_score > 0:
            improvement = ((best_score - control_score) / control_score) * 100
        else:
            improvement = 0
        
        # Store result
        self.memory.conclude_ab_test(
            test_id=test_id,
            winner=best_variant,
            improvement_pct=improvement,
        )
        
        # Update memory with what worked
        self._learn_from_test(test, best_variant, scores)
        
        log.info("Concluded test %s: winner=%s improvement=%.1f%%", 
                  test_id, best_variant, improvement)
        
        return {
            "test_id": test_id,
            "winner": best_variant,
            "improvement_pct": improvement,
            "all_scores": scores,
            "success": True
        }
    
    def _learn_from_test(
        self,
        test: Dict,
        winner_id: str,
        scores: Dict[str, float],
    ):
        """Update memory with learnings from the test."""
        
        test_type = test.get("test_type", "title")
        content_id = test.get("content_id")
        
        # Get the winning variant
        variants = test.get("variants", [])
        winner_variant = next((v for v in variants if v["id"] == winner_id), None)
        
        if not winner_variant:
            return
        
        # Update memory based on test type
        if test_type == "title":
            # Extract title pattern
            title = winner_variant.get("text", "")
            # Store as best pattern (simplified - in real impl would analyze patterns)
            log.info("Learned winning title: %s", title[:50])
            
        elif test_type == "thumbnail":
            log.info("Learned winning thumbnail type for content %s", content_id)
            
        elif test_type == "timing":
            timing_data = winner_variant.get("data", {})
            log.info("Learned optimal timing: %s", timing_data)
    
    def get_test_status(self, test_id: str) -> Dict[str, Any]:
        """Get the status of a test."""
        test = self.memory.get_ab_test(test_id)
        if not test:
            return {"status": "not_found"}
        
        return {
            "test_id": test_id,
            "type": test.get("test_type"),
            "status": test.get("status"),
            "variants": test.get("variants", []),
            "winner": test.get("winner"),
            "improvement": test.get("improvement_pct")
        }
    
    def get_recent_tests(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent A/B tests."""
        return self.memory.get_recent_ab_tests(limit)
    
    def auto_conclude_due_tests(
        self,
        performance_data: Dict[str, Dict[str, Dict[str, float]]],
    ) -> List[Dict[str, Any]]:
        """
        Auto-conclude tests that are ready.
        
        Args:
            performance_data: Dict of {test_id: {variant_id: {metric: value}}}
            
        Returns:
            List of conclusion results
        """
        results = []
        
        # Get all running tests
        recent = self.memory.get_recent_ab_tests(limit=20)
        running = [t for t in recent if t.get("status") == "running"]
        
        for test in running:
            test_id = test.get("test_id")
            
            if test_id in performance_data:
                result = self.conclude_test(test_id, performance_data[test_id])
                results.append(result)
        
        return results
