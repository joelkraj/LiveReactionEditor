"""
Research Agent — orchestrates the content discovery pipeline.

Stages:
  A. Demand Matrix: Strategist → JSON demand orders per channel.
  B. Data Ingestion: Apify scrape → raw video list.
  C. Outlier Math: Filter by outlier multiplier, duration, recency.
  D. Gemini Briefs: (Longform only) reaction angle, pause timestamps, thumbnail.

The agent writes all results to cm_research_* tables via CMDatabase.
"""

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .apify_adapter import ApifyAdapter
from .db import CMDatabase

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Outlier Math defaults
# ---------------------------------------------------------------------------

LONGFORM_DEFAULTS = {
    "min_outlier_multiplier": 3.0,
    "min_duration_seconds": 240,
    "max_duration_seconds": 720,
    "daily_target": 20,
}

SHORTS_DEFAULTS = {
    "min_views": 500_000,
    "max_age_hours": 48,
    "daily_target": 100,
}


class ResearchAgent:
    """Orchestrates the full research pipeline."""

    def __init__(
        self,
        db: CMDatabase,
        apify: Optional[ApifyAdapter] = None,
        longform_config: Optional[Dict[str, Any]] = None,
        shorts_config: Optional[Dict[str, Any]] = None,
    ):
        self.db = db
        self.apify = apify or ApifyAdapter()
        self.longform_cfg = {**LONGFORM_DEFAULTS, **(longform_config or {})}
        self.shorts_cfg = {**SHORTS_DEFAULTS, **(shorts_config or {})}

    # -------------------------------------------------------------------
    # Main entry points
    # -------------------------------------------------------------------

    async def run_longform(
        self,
        queries: List[str],
        account_id: Optional[str] = None,
        quota: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Run a longform research pipeline.

        1. Scrape YouTube via Apify.
        2. Apply outlier math + duration filter.
        3. Dedupe against existing candidates.
        4. Store survivors in DB.
        5. Optionally generate Gemini briefs.

        Returns summary dict.
        """
        target_quota = quota or self.longform_cfg["daily_target"]
        run_id = self.db.create_research_run(
            mode="longform",
            account_id=account_id,
            query_terms=queries,
            quota=target_quota,
        )

        try:
            # Stage B: Apify scrape
            log.info("Stage B: Scraping YouTube for longform candidates...")
            raw_videos = await self.apify.search_youtube(queries)
            log.info("Raw results: %d videos", len(raw_videos))

            # Stage C: Outlier Math + Duration filter
            survivors = self._filter_longform(raw_videos)
            log.info("After outlier math: %d survivors", len(survivors))

            # Dedupe against existing candidates
            survivors = self._dedupe(survivors, run_id)
            log.info("After dedupe: %d new candidates", len(survivors))

            # Trim to quota
            survivors = survivors[:target_quota]

            # Compute goldilocks score
            for s in survivors:
                s["goldilocks_score"] = self._goldilocks_score(s, mode="longform")
                if account_id:
                    s["target_account_id"] = account_id

            # Store in DB
            count = self.db.add_research_candidates_bulk(run_id, survivors)

            self.db.update_research_run(
                run_id,
                status="completed",
                candidates_found=count,
                completed_at=datetime.now(timezone.utc).isoformat(),
            )

            summary = {
                "run_id": run_id,
                "mode": "longform",
                "raw_scraped": len(raw_videos),
                "after_filter": len(survivors),
                "stored": count,
                "queries": queries,
            }
            log.info("Longform research run complete: %s", summary)
            return summary

        except Exception as e:
            log.exception("Longform research run %s failed", run_id)
            self.db.update_research_run(
                run_id,
                status="failed",
                error_message=str(e),
                completed_at=datetime.now(timezone.utc).isoformat(),
            )
            return {"run_id": run_id, "error": str(e)}

    async def run_shorts(
        self,
        queries: List[str],
        account_id: Optional[str] = None,
        quota: Optional[int] = None,
        platforms: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Run a shorts research pipeline.

        1. Scrape YouTube Shorts + TikTok via Apify.
        2. Apply view threshold + recency filter.
        3. Dedupe.
        4. Store survivors (no Gemini briefs for shorts).

        Returns summary dict.
        """
        target_quota = quota or self.shorts_cfg["daily_target"]
        target_platforms = platforms or ["youtube", "tiktok"]
        run_id = self.db.create_research_run(
            mode="shorts",
            account_id=account_id,
            query_terms=queries,
            quota=target_quota,
        )

        try:
            raw_videos: List[Dict[str, Any]] = []

            # Stage B: Apify scrape (parallel)
            log.info("Stage B: Scraping for shorts candidates...")
            if "youtube" in target_platforms:
                yt_results = await self.apify.search_youtube_shorts(queries)
                raw_videos.extend(yt_results)

            if "tiktok" in target_platforms:
                tt_results = await self.apify.search_tiktok(queries)
                raw_videos.extend(tt_results)

            log.info("Raw results: %d videos", len(raw_videos))

            # Stage C: Shorts filter (views + recency)
            survivors = self._filter_shorts(raw_videos)
            log.info("After shorts filter: %d survivors", len(survivors))

            # Dedupe
            survivors = self._dedupe(survivors, run_id)
            log.info("After dedupe: %d new candidates", len(survivors))

            # Trim to quota
            survivors = survivors[:target_quota]

            # Compute goldilocks score
            for s in survivors:
                s["goldilocks_score"] = self._goldilocks_score(s, mode="shorts")
                if account_id:
                    s["target_account_id"] = account_id

            # Store in DB
            count = self.db.add_research_candidates_bulk(run_id, survivors)

            self.db.update_research_run(
                run_id,
                status="completed",
                candidates_found=count,
                completed_at=datetime.now(timezone.utc).isoformat(),
            )

            summary = {
                "run_id": run_id,
                "mode": "shorts",
                "raw_scraped": len(raw_videos),
                "after_filter": len(survivors),
                "stored": count,
                "queries": queries,
                "platforms": target_platforms,
            }
            log.info("Shorts research run complete: %s", summary)
            return summary

        except Exception as e:
            log.exception("Shorts research run %s failed", run_id)
            self.db.update_research_run(
                run_id,
                status="failed",
                error_message=str(e),
                completed_at=datetime.now(timezone.utc).isoformat(),
            )
            return {"run_id": run_id, "error": str(e)}

    # -------------------------------------------------------------------
    # Gemini Briefs (Longform only)
    # -------------------------------------------------------------------

    async def generate_briefs(
        self,
        run_id: Optional[str] = None,
        limit: int = 50,
        model: str = "gemini-2.0-flash",
    ) -> int:
        """
        Generate Gemini briefs for unbriefed longform candidates.

        Returns count of candidates briefed.
        """
        candidates = self.db.list_research_candidates(
            run_id=run_id, status="discovered", mode="longform", limit=limit
        )
        if not candidates:
            log.info("No unbriefed candidates to process")
            return 0

        briefed = 0
        for candidate in candidates:
            try:
                brief = await self._call_gemini_brief(candidate, model)
                if brief:
                    self.db.update_research_candidate(
                        candidate["id"],
                        gemini_brief=brief,
                        status="briefed",
                    )
                    briefed += 1
            except Exception as e:
                log.warning(
                    "Brief generation failed for %s: %s",
                    candidate["id"], e,
                )

        log.info("Generated %d/%d briefs", briefed, len(candidates))
        return briefed

    async def _call_gemini_brief(
        self, candidate: Dict[str, Any], model: str
    ) -> Optional[Dict[str, Any]]:
        """Call Gemini to generate a reaction brief for a candidate."""
        from core.ai_client import get_client

        prompt = f"""Analyze this video for a reaction content creator.

VIDEO:
- Title: {candidate.get('source_title', '')}
- Channel: {candidate.get('source_channel', '')}
- Views: {candidate.get('source_views', 0):,}
- Duration: {candidate.get('source_duration_seconds', 0):.0f}s
- Outlier Multiplier: {candidate.get('outlier_multiplier', 1.0):.1f}x (vs channel average)

TASK: Generate a reaction brief as JSON with these fields:
- reaction_angle: A specific take/perspective for the reactor (1-2 sentences)
- viral_hook: An attention-grabbing opening line for the reaction (< 10 words)
- pause_timestamps: Estimated good pause points as ["M:SS", ...] (3-5 points evenly spread)
- suggested_thumbnail_text: Bold text for thumbnail (2-4 words, ALL CAPS)
- confidence: 0.0-1.0 how confident this will perform well

Respond ONLY with valid JSON, no markdown."""

        try:
            client = get_client(provider="google")
            response = await client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=500,
            )

            text = response.choices[0].message.content.strip()
            # Strip markdown code fences if present
            if text.startswith("```"):
                text = text.split("\n", 1)[1] if "\n" in text else text[3:]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()

            brief = json.loads(text)
            return brief

        except json.JSONDecodeError as e:
            log.warning("Failed to parse Gemini brief JSON: %s", e)
            return None
        except Exception as e:
            log.warning("Gemini brief call failed: %s", e)
            return None

    # -------------------------------------------------------------------
    # Filtering
    # -------------------------------------------------------------------

    def _filter_longform(self, videos: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Apply outlier math + duration Goldilocks zone for longform."""
        min_outlier = self.longform_cfg["min_outlier_multiplier"]
        min_dur = self.longform_cfg["min_duration_seconds"]
        max_dur = self.longform_cfg["max_duration_seconds"]

        survivors = []
        for v in videos:
            views = v.get("source_views", 0)
            channel_avg = v.get("channel_avg_views", 0)
            duration = v.get("source_duration_seconds", 0)

            # Calculate outlier multiplier
            if channel_avg > 0:
                multiplier = views / channel_avg
            elif views > 0:
                multiplier = float(views) / max(views * 0.1, 1)
            else:
                multiplier = 0.0

            v["outlier_multiplier"] = round(multiplier, 2)

            # Duration Goldilocks zone
            if duration < min_dur or duration > max_dur:
                continue

            # Outlier threshold
            if multiplier < min_outlier:
                continue

            survivors.append(v)

        # Sort by outlier multiplier descending
        survivors.sort(key=lambda x: x.get("outlier_multiplier", 0), reverse=True)
        return survivors

    def _filter_shorts(self, videos: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Apply view threshold + recency filter for shorts."""
        min_views = self.shorts_cfg["min_views"]
        max_age_hours = self.shorts_cfg["max_age_hours"]

        survivors = []
        now = datetime.now(timezone.utc)

        for v in videos:
            views = v.get("source_views", 0)

            # View threshold
            if views < min_views:
                continue

            # Recency filter (if published_at available)
            published = v.get("source_published_at", "")
            if published and max_age_hours > 0:
                try:
                    pub_dt = datetime.fromisoformat(
                        published.replace("Z", "+00:00")
                    )
                    age_hours = (now - pub_dt).total_seconds() / 3600
                    if age_hours > max_age_hours:
                        continue
                except (ValueError, TypeError):
                    pass  # Skip recency check if unparseable

            # Calculate outlier multiplier for shorts
            channel_avg = v.get("channel_avg_views", 0)
            if channel_avg > 0:
                v["outlier_multiplier"] = round(views / channel_avg, 2)
            else:
                v["outlier_multiplier"] = 1.0

            survivors.append(v)

        # Sort by views descending
        survivors.sort(key=lambda x: x.get("source_views", 0), reverse=True)
        return survivors

    def _dedupe(
        self, videos: List[Dict[str, Any]], run_id: str
    ) -> List[Dict[str, Any]]:
        """Remove videos that already exist as candidates (any run)."""
        unique = []
        for v in videos:
            url = v.get("source_url", "")
            if not url:
                continue
            if not self.db.candidate_url_exists(url):
                unique.append(v)
        return unique

    # -------------------------------------------------------------------
    # Goldilocks Score
    # -------------------------------------------------------------------

    @staticmethod
    def _goldilocks_score(video: Dict[str, Any], mode: str = "longform") -> float:
        """
        Composite score for ranking candidates.

        Longform: weighted combination of outlier multiplier, duration fit, views.
        Shorts: primarily views-based.
        """
        outlier = video.get("outlier_multiplier", 1.0)
        views = video.get("source_views", 0)
        duration = video.get("source_duration_seconds", 0)

        if mode == "longform":
            # Outlier component (0-40 points): log scale, capped at 10x
            outlier_score = min(outlier / 10.0, 1.0) * 40

            # Duration fit (0-30 points): peak at 5min (300s), drops off
            ideal_duration = 300
            duration_diff = abs(duration - ideal_duration)
            duration_score = max(0, 1.0 - (duration_diff / 420)) * 30

            # View magnitude (0-30 points): log scale
            import math
            view_score = min(math.log10(max(views, 1)) / 7, 1.0) * 30

            return round(outlier_score + duration_score + view_score, 2)

        else:  # shorts
            # Views are king for shorts
            import math
            view_score = min(math.log10(max(views, 1)) / 8, 1.0) * 70

            # Outlier bonus (0-30 points)
            outlier_score = min(outlier / 5.0, 1.0) * 30

            return round(view_score + outlier_score, 2)
