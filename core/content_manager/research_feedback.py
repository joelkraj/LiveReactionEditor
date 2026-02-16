"""Research Agent Feedback Loop
Tracks which candidates become videos and feeds performance back into the system."""

import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

from core.content_manager.db import CMDatabase

log = logging.getLogger(__name__)


@dataclass
class CandidateFeedback:
    """Feedback data for a single candidate."""
    candidate_id: str
    source_url: str
    video_id: Optional[str] = None  # YouTube video ID once it's created
    content_id: Optional[str] = None
    status: str = "pending"  # pending, created, processing, completed, failed
    video_title: Optional[str] = None
    channel_name: Optional[str] = None
    views: Optional[int] = None
    likes: Optional[int] = None
    comments: Optional[int] = None
    created_at: str = None
    updated_at: str = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now(timezone.utc).isoformat()
        self.updated_at = self.created_at


class ResearchFeedback:
    """Manages feedback loop from candidate → video → performance."""

    def __init__(self, db: CMDatabase):
        self.db = db

    # -------------------------------------------------------------------
    # Candidate → Video Linking
    # -------------------------------------------------------------------

    def link_candidate_to_content(
        self,
        candidate_id: str,
        content_id: str,
        video_id: Optional[str] = None,
        video_title: Optional[str] = None,
        channel_name: Optional[str] = None,
    ) -> bool:
        """
        Link a research candidate to a content/video record.

        Args:
            candidate_id: Candidate ID in cm_research_candidates
            content_id: Content/Video ID in cm_content or sf_clips
            video_id: YouTube video ID (for analytics scraping)

        Returns:
            bool: Success
        """
        try:
            self.db.link_research_to_content(
                candidate_id=candidate_id,
                content_id=content_id,
                video_id=video_id,
                video_title=video_title,
                channel_name=channel_name,
            )
            log.info(
                "Linked candidate %s to content %s (video_id=%s)",
                candidate_id, content_id, video_id
            )
            return True
        except Exception as e:
            log.error("Failed to link candidate %s to content %s: %s", candidate_id, content_id, e)
            return False

    def set_candidate_status(
        self,
        candidate_id: str,
        status: str,
        **kwargs
    ) -> bool:
        """
        Update candidate status and add feedback fields.

        Args:
            candidate_id: Candidate ID
            status: New status (pending, created, processing, completed, failed)
            **kwargs: Additional fields (video_id, video_title, channel_name, etc.)

        Returns:
            bool: Success
        """
        try:
            self.db.update_research_candidate(
                candidate_id,
                status=status,
                **kwargs
            )
            log.debug("Updated candidate %s status to %s", candidate_id, status)
            return True
        except Exception as e:
            log.error("Failed to update candidate %s status to %s: %s", candidate_id, status, e)
            return False

    # -------------------------------------------------------------------
    # Performance Tracking
    # -------------------------------------------------------------------

    def record_video_performance(
        self,
        video_id: str,
        views: int,
        likes: int = None,
        comments: int = None,
        created_at: str = None,
    ) -> bool:
        """
        Record performance metrics for a YouTube video.

        Args:
            video_id: YouTube video ID
            views: View count
            likes: Like count (optional)
            comments: Comment count (optional)
            created_at: Video creation date (ISO format)

        Returns:
            bool: Success
        """
        try:
            self.db.record_video_performance(
                video_id=video_id,
                views=views,
                likes=likes,
                comments=comments,
                created_at=created_at,
            )
            log.info("Recorded performance for video %s: %d views", video_id, views)
            return True
        except Exception as e:
            log.error("Failed to record performance for video %s: %s", video_id, e)
            return False

    # -------------------------------------------------------------------
    # Source Performance Analysis
    # -------------------------------------------------------------------

    def get_source_performance(
        self,
        run_id: str = None,
        days_back: int = 30,
    ) -> List[Dict[str, Any]]:
        """
        Calculate hit rate and performance per source.

        Args:
            run_id: Filter by research run (optional)
            days_back: Days to look back for performance data

        Returns:
            List of dicts with source, total_candidates, promoted, hit_rate, avg_views
        """
        try:
            sources = self.db.get_source_performance(
                run_id=run_id,
                days_back=days_back,
            )
            log.info("Source performance for last %d days: %d sources", days_back, len(sources))
            return sources
        except Exception as e:
            log.error("Failed to get source performance: %s", e)
            return []

    def get_top_sources(
        self,
        min_candidates: int = 10,
        min_hit_rate: float = 0.1,
    ) -> List[Dict[str, Any]]:
        """
        Get top-performing sources for VIP discovery.

        Args:
            min_candidates: Minimum candidates per source
            min_hit_rate: Minimum hit rate (10% default)

        Returns:
            List of top sources with performance metrics
        """
        try:
            sources = self.db.get_top_sources(
                min_candidates=min_candidates,
                min_hit_rate=min_hit_rate,
            )
            log.info("Found %d top sources with hit rate >= %.1f%%", len(sources), min_hit_rate * 100)
            return sources
        except Exception as e:
            log.error("Failed to get top sources: %s", e)
            return []

    def get_underperforming_sources(
        self,
        max_hit_rate: float = 0.05,
        min_candidates: int = 10,
    ) -> List[Dict[str, Any]]:
        """
        Get sources that are underperforming (poor hit rate).

        Args:
            max_hit_rate: Maximum hit rate to be considered "underperforming"
            min_candidates: Minimum candidates per source

        Returns:
            List of underperforming sources
        """
        try:
            sources = self.db.get_underperforming_sources(
                max_hit_rate=max_hit_rate,
                min_candidates=min_candidates,
            )
            log.info("Found %d underperforming sources (hit rate < %.1f%%)", len(sources), max_hit_rate * 100)
            return sources
        except Exception as e:
            log.error("Failed to get underperforming sources: %s", e)
            return []

    # -------------------------------------------------------------------
    # Candidate Re-Ranking
    # -------------------------------------------------------------------

    def adjust_candidate_scores(
        self,
        source_name: str,
        multiplier: float = 1.0,
    ) -> int:
        """
        Adjust scores for candidates from a specific source based on performance.

        Args:
            source_name: Channel/source name (e.g., "T-Series", "MrBeast")
            multiplier: Score multiplier (1.0 = no change, 2.0 = double score)

        Returns:
            int: Number of candidates updated
        """
        try:
            count = self.db.adjust_source_scores(
                source_name=source_name,
                multiplier=multiplier,
            )
            log.info("Adjusted scores for %d candidates from %s (multiplier: %.1f)", count, source_name, multiplier)
            return count
        except Exception as e:
            log.error("Failed to adjust scores for %s: %s", source_name, e)
            return 0

    # -------------------------------------------------------------------
    # Feedback Reporting
    # -------------------------------------------------------------------

    def get_feedback_summary(
        self,
        run_id: str = None,
        days_back: int = 30,
    ) -> Dict[str, Any]:
        """
        Generate comprehensive feedback summary.

        Args:
            run_id: Filter by research run
            days_back: Days to look back

        Returns:
            Dict with overall stats, source breakdown, recommendations
        """
        try:
            sources = self.get_source_performance(run_id=run_id, days_back=days_back)
            top_sources = self.get_top_sources()
            underperforming = self.get_underperforming_sources()

            # Calculate overall metrics
            total_candidates = sum(s.get("total_candidates", 0) for s in sources)
            total_promoted = sum(s.get("promoted", 0) for s in sources)
            overall_hit_rate = total_promoted / total_candidates if total_candidates > 0 else 0

            summary = {
                "time_range_days": days_back,
                "total_candidates": total_candidates,
                "total_promoted": total_promoted,
                "overall_hit_rate": overall_hit_rate,
                "sources": sources,
                "top_sources": top_sources,
                "underperforming_sources": underperforming,
                "recommendations": self._generate_recommendations(sources, top_sources, underperforming),
            }

            log.info("Generated feedback summary: %d candidates, %.1f%% hit rate", total_candidates, overall_hit_rate * 100)
            return summary

        except Exception as e:
            log.error("Failed to generate feedback summary: %s", e)
            return {}

    def _generate_recommendations(
        self,
        sources: List[Dict[str, Any]],
        top_sources: List[Dict[str, Any]],
        underperforming: List[Dict[str, Any]],
    ) -> List[str]:
        """Generate proactive recommendations based on performance data."""
        recommendations = []

        # Suggest new VIPs from top performers
        if top_sources:
            new_vips = [s["source_name"] for s in top_sources[:3]]
            recommendations.append(
                f"Consider adding {', '.join(new_vips)} to VIP poll list (hit rate: {top_sources[0]['hit_rate']:.1%})"
            )

        # Suggest deprioritizing underperformers
        if underperforming:
            deprioritize = [s["source_name"] for s in underperforming[:3]]
            recommendations.append(
                f"Consider deprioritizing or removing {', '.join(deprioritize)} from VIP list"
            )

        # Suggest query refinement
        avg_hit_rate = sum(s.get("hit_rate", 0) for s in sources) / len(sources) if sources else 0
        if avg_hit_rate < 0.05:
            recommendations.append(
                "Overall hit rate is low (<5%). Consider refining queries or adjusting recency windows."
            )

        return recommendations
