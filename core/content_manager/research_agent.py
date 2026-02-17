"""
Research Agent — orchestrates the content discovery pipeline.

3-Stage Reaction-Optimized Funnel:
  Stage 1: Friction Math (controversy ratio, like ratio, friction score)
  Stage 2: Semantic Triggers (two-tiered regex title scoring)
  Stage 3: AI Vibe Check (transcript + Gemini Pro reaction_potential 1-10)

Pipeline:
  A. Flat Scrape: yt-dlp bulk search → 5000+ raw video URLs.
  B. Bank Storage: Upsert all results into candidate bank.
  C. Enrichment: Fetch views, likes, comments, dates (throttled).
  D. Filter & Score: Stage 1 + 2 math/regex scoring.
  E. AI Vibe Check: Gemini Pro evaluates top 100 transcripts.
  F. Gemini Briefs: Final briefs for passed candidates.

The agent writes all results to cm_research_* tables via CMDatabase.
"""

import json
import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import re

from .scraper_adapter import ScraperAdapter
from .content_filter import ContentFilter
from .db import CMDatabase
from .memory import StrategyMemory

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Memory-Enhanced Scoring
# ---------------------------------------------------------------------------

def get_memory_bonus(db, pillar: str, topic: str = None) -> float:
    """
    Calculate a score bonus based on historical performance.
    
    Returns a float bonus (0.0 to 0.5) based on:
    - Pillar historical performance
    - Trend prediction confidence
    - Optimal post time match
    """
    try:
        memory = StrategyMemory(db)
        bonus = 0.0
        
        # Pillar performance bonus
        pillar_mem = memory.get_pillar_performance(pillar)
        if pillar_mem and pillar_mem.get("avg_views"):
            # More views = higher bonus (capped at 0.2)
            views_bonus = min(pillar_mem["avg_views"] / 50000, 0.2)
            bonus += views_bonus
        
        # Trend prediction bonus
        if topic:
            trend = memory.get_trend_prediction(topic)
            if trend and trend.get("confidence"):
                # Higher confidence = higher bonus (capped at 0.2)
                trend_bonus = trend["confidence"] * 0.2
                bonus += trend_bonus
        
        # Optimal post time bonus (always a small bonus for now)
        optimal = memory.get_optimal_post_time(pillar)
        if optimal:
            bonus += 0.05  # Small bonus just for having data
        
        return min(bonus, 0.5)  # Cap at 0.5 (half a point)
        
    except Exception as e:
        log.warning("Memory bonus calculation failed: %s", e)
        return 0.0

# ---------------------------------------------------------------------------
# Content category blocklist — titles matching these are auto-rejected
# ---------------------------------------------------------------------------
TITLE_BLOCKLIST = re.compile(
    r"""(?ix)                 # case-insensitive, verbose
    \b(
        official\s*(music\s*)?video   |  # "Official Music Video"
        music\s*video                 |  # "Music Video"
        lyric\s*video                 |  # "Lyric Video"
        full\s*album                  |  # "Full Album"
        audio\s*only                  |  # "Audio Only"
        asmr                          |  # ASMR content
        lofi\b                        |  # "lofi beats"
        \bslowed\s*\+?\s*reverb\b     |  # "slowed + reverb"
        compilation\s*\#?\d*          |  # "Compilation #4"
        \bhow\s+to\b                  |  # "How to" tutorials
        \btutorial\b                  |  # Tutorials
        \bdiy\b                       |  # DIY projects
        \brecipe\b                    |  # Cooking recipes
        \bcooking\b                   |  # Cooking
        \bmeditation\b                |  # Meditation
        \bworkout\b                   |  # Workout videos
        \bwhite\s*noise\b             |  # White noise
        \brain\s*sounds?\b            |  # Rain sounds
        \bsleep\s*music\b                # Sleep music
    )\b
    """,
)

# Maximum age (days) for a video to be banked
MAX_AGE_DAYS = 30

# ---------------------------------------------------------------------------
# Outlier Math defaults
# ---------------------------------------------------------------------------

LONGFORM_DEFAULTS = {
    "min_outlier_multiplier": 1.5,
    "min_duration_seconds": 180,    # 3 minutes minimum
    "max_duration_seconds": 2700,   # 45 minutes maximum
    "min_views": 1000,              # Minimum view gate
    "max_age_hours": 48,            # 2 days - reject older videos
    "daily_target": 200,            # 50 → 200 winners for manual review
    "fallback_enabled": True,
    "fallback_outlier_multiplier": 1.0,
}

SHORTS_DEFAULTS = {
    "min_views": 100_000,
    "max_age_hours": 48,
    "daily_target": 200,            # 100-200 auto-selected per day
}

# How many flat results per query (yt-dlp max ~500 per search)
FLAT_RESULTS_PER_QUERY = 500

# (No enrichment cap — enrich ALL candidates that need it)

# Stage 3: AI Vibe Check thresholds
VIBE_CHECK_BATCH = 400         # Max candidates to send to Gemini Pro
VIBE_CHECK_PROMOTE = 6         # Score >= 6 → auto-promote to 'briefed'
VIBE_CHECK_REJECT = 5          # Score < 5 → auto-delete (aggressive cull)
VIBE_CHECK_MODEL = None  # Resolved lazily from centralized config (see _get_vibe_model)


class ResearchAgent:
    """Orchestrates the full research pipeline."""

    def __init__(
        self,
        db: CMDatabase,
        scraper: Optional[ScraperAdapter] = None,
        workspace_path: str = "",
    ):
        self.db = db
        self.scraper = scraper or ScraperAdapter()
        self.content_filter = ContentFilter(workspace_path)
        self.longform_cfg = LONGFORM_DEFAULTS
        self.shorts_cfg = SHORTS_DEFAULTS

    # -------------------------------------------------------------------
    # Main entry points
    # -------------------------------------------------------------------

    async def run_longform(
        self,
        queries: List[str],
        account_id: Optional[str] = None,
        quota: Optional[int] = None,
        on_progress: Optional[callable] = None,
        pillar: str = "general",
        max_age_hours: Optional[int] = None,
        run_id: Optional[str] = None,
        min_duration: Optional[int] = None,
        max_duration: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        High-volume longform research pipeline with 3-stage funnel.

        1. Flat scrape: 500 results/query × N queries = thousands of URLs.
        2. Store ALL raw results in candidate bank.
        3. Enrich top candidates with views, likes, comments (throttled).
        4. Stage 1+2: Friction Math + Semantic Triggers → score & rank.
        5. Stage 3: AI Vibe Check → top 100 get Gemini Pro evaluation.

        Returns summary dict.
        """
        target_quota = quota or self.longform_cfg["daily_target"]
        if not run_id:
            run_id = self.db.create_research_run(
                mode="longform",
                account_id=account_id,
                query_terms=queries,
                quota=target_quota,
            )
        else:
            # We already have a run_id, but we should make sure query_terms are updated
            # Actually, pillared research might have many queries, just logging them is fine
            log.info("Continuing research under existing run_id: %s", run_id)

        try:
            # ── Phase 1: Bulk Flat Scrape ─────────────────────────────
            msg = f"Phase 1: Flat scraping {len(queries)} queries ({FLAT_RESULTS_PER_QUERY}/query)..."
            log.info(msg)
            if on_progress:
                on_progress("scraping", msg)

            # Scrape by both relevance and date for maximum coverage
            raw_rel = await self.scraper.search_youtube(
                queries, max_results=FLAT_RESULTS_PER_QUERY, sort_by="relevance"
            )
            raw_date = await self.scraper.search_youtube(
                queries, max_results=FLAT_RESULTS_PER_QUERY, sort_by="upload_date"
            )
            raw_videos = raw_rel + raw_date
            raw_videos = self._dedupe_list_by_url(raw_videos)
            log.info("Phase 1 complete: %d unique videos", len(raw_videos))

            # ── Phase 2: Bank All + Stage 2 Title Pre-Score ───────────
            msg = f"Phase 2: Banking {len(raw_videos)} candidates (with trigger scoring)..."
            log.info(msg)
            if on_progress:
                on_progress("banking", msg)

            banked_count = 0
            skipped_old = 0
            skipped_blocked = 0
            for v in raw_videos:
                # Duration pre-filter: reject if KNOWN and out of range (3-20 min)
                # Unknown (0) still passes — Phase 3 post-enrichment will catch it
                dur = v.get("source_duration_seconds") or 0
                if dur > 0 and (dur < 180 or dur > 1200):
                    continue

                # ── HARD GATE: Title blocklist ──
                title = v.get("source_title", "")
                if TITLE_BLOCKLIST.search(title):
                    skipped_blocked += 1
                    continue

                # ── HARD GATE: Recency filter ──
                # Only reject if date IS KNOWN and too old.
                # No date = allow through to enrichment (Phase 3 will enforce strict gate)
                recency_limit = max_age_hours if max_age_hours is not None else self.longform_cfg.get("max_age_hours", MAX_AGE_DAYS * 24)
                pub_date = v.get("source_published_at", "")
                if pub_date and self._is_too_old(pub_date, recency_limit):
                    skipped_old += 1
                    continue

                # Stage 2: Score title triggers at bank time (free, no API)
                trigger_result = self.content_filter.score_title_triggers(
                    v.get("source_title", "")
                )
                trigger_score = trigger_result["trigger_score"]

                self.db.upsert_research_candidate(
                    run_id=run_id,
                    source_url=v["source_url"],
                    source_platform=v["source_platform"],
                    source_title=v["source_title"],
                    source_channel=v.get("source_channel", ""),
                    source_views=v.get("source_views", 0),
                    source_duration_seconds=dur,
                    source_published_at=v.get("source_published_at", ""),
                    channel_avg_views=v.get("channel_avg_views", 0),
                    outlier_multiplier=v.get("outlier_multiplier", 1.0),
                    goldilocks_score=v.get("goldilocks_score", 0.0),
                    target_account_id=account_id,
                    source_channel_url=v.get("source_channel_url"),
                    likes=v.get("likes", 0),
                    comments=v.get("comments", 0),
                    trigger_score=trigger_score,
                    category=pillar,
                )
                banked_count += 1

            log.info(
                "Phase 2 complete: %d banked, %d skipped (old), %d skipped (blocked category)",
                banked_count, skipped_old, skipped_blocked,
            )

            # ── Phase 3: Enrich Top Candidates ────────────────────────
            # Enrich candidates missing dates OR views (need dates for recency filter)
            needs_enrich = [
                v for v in raw_videos
                if not v.get("source_published_at") or v.get("source_views", 0) == 0
            ]
            to_enrich = needs_enrich

            if to_enrich:
                msg = f"Phase 3: Enriching {len(to_enrich)} candidates (views, likes, comments)..."
                log.info(msg)
                if on_progress:
                    on_progress("enriching", msg)

                enriched = await self.scraper.enrich_candidates(
                    to_enrich, on_progress=on_progress
                )

                # Update enriched data in DB (now with likes/comments)
                # Also apply post-enrichment recency + blocklist filter
                # CRITICAL: Sync enriched data back to raw_videos list so Phase 4 sees it
                enriched_map = {v["source_url"]: v for v in enriched if v.get("_enriched")}
                for v in raw_videos:
                    if v["source_url"] in enriched_map:
                        ev = enriched_map[v["source_url"]]
                        v.update(ev)

                enrichment_rejected = 0
                reject_reasons = {"not_enriched": 0, "too_old": 0, "no_duration": 0, "no_views": 0, "bad_duration": 0, "blocklist": 0}
                enrichment_passed = 0
                for v in enriched:
                    if not (v.get("_enriched") and v.get("source_views", 0) > 0):
                        reject_reasons["not_enriched"] += 1
                        continue

                    # Post-enrichment recency gate: now we have the real date
                    recency_limit = max_age_hours if max_age_hours is not None else self.longform_cfg.get("max_age_hours", MAX_AGE_DAYS * 24)
                    pub_date = v.get("source_published_at", "")
                    # STRICT: No date after enrichment = reject
                    if not pub_date or self._is_too_old(pub_date, recency_limit):
                        cid = self._get_candidate_id(v.get("source_url", ""))
                        if cid:
                            self.db.reject_research_candidate(cid)
                        enrichment_rejected += 1
                        reject_reasons["too_old"] += 1
                        continue

                    # Post-enrichment strict gate: reject if metadata still missing
                    real_dur = v.get("source_duration_seconds") or 0
                    real_views = v.get("source_views") or 0

                    if real_dur == 0:
                        log.debug("Rejecting deep search candidate with missing duration: %s", v.get("source_title", "?")[:50])
                        cid = self._get_candidate_id(v.get("source_url", ""))
                        if cid:
                            self.db.reject_research_candidate(cid)
                        enrichment_rejected += 1
                        reject_reasons["no_duration"] += 1
                        continue

                    if real_views == 0:
                        log.debug("Rejecting deep search candidate with missing views: %s", v.get("source_title", "?")[:50])
                        cid = self._get_candidate_id(v.get("source_url", ""))
                        if cid:
                            self.db.reject_research_candidate(cid)
                        enrichment_rejected += 1
                        reject_reasons["no_views"] += 1
                        continue

                    # Post-enrichment DURATION gate (real duration now known)
                    cfg_min_dur = min_duration if min_duration is not None else self.longform_cfg.get("min_duration_seconds", 180)
                    cfg_max_dur = max_duration if max_duration is not None else self.longform_cfg.get("max_duration_seconds", 2700)
                    if real_dur < cfg_min_dur or real_dur > cfg_max_dur:
                        cid = self._get_candidate_id(v.get("source_url", ""))
                        if cid:
                            self.db.reject_research_candidate(cid)
                        enrichment_rejected += 1
                        reject_reasons["bad_duration"] += 1
                        continue

                    # Post-enrichment blocklist (in case title changed during enrichment)
                    title = v.get("source_title", "")
                    if TITLE_BLOCKLIST.search(title):
                        cid = self._get_candidate_id(v.get("source_url", ""))
                        if cid:
                            self.db.reject_research_candidate(cid)
                        enrichment_rejected += 1
                        reject_reasons["blocklist"] += 1
                        continue

                    # ── Passed all gates — compute metrics and upsert ──
                    enrichment_passed += 1
                    likes = v.get("likes") or 0
                    comments = v.get("comments") or 0
                    controversy = self.content_filter.calculate_controversy_ratio(comments, real_views)
                    friction = self.content_filter.calculate_friction_score(real_views, likes, comments)

                    # Re-compute trigger score
                    trigger_result = self.content_filter.score_title_triggers(
                        v.get("source_title", "")
                    )

                    self.db.upsert_research_candidate(
                        run_id=run_id,
                        source_url=v["source_url"],
                        source_platform=v["source_platform"],
                        source_title=v["source_title"],
                        source_channel=v.get("source_channel", ""),
                        source_views=real_views,
                        source_duration_seconds=real_dur,
                        source_published_at=v.get("source_published_at", ""),
                        channel_avg_views=v.get("channel_avg_views") or 0,
                        source_channel_url=v.get("source_channel_url"),
                        likes=likes,
                        comments=comments,
                        controversy_score=controversy,
                        trigger_score=trigger_result["trigger_score"],
                        category=pillar,
                    )

                log.info(
                    "Phase 3 enrichment filter: %d passed, %d rejected (%s)",
                    enrichment_passed, enrichment_rejected, reject_reasons,
                )

            # ── Phase 4: Filter & Score Winners ───────────────────────
            # Pull ALL enriched candidates from the bank for scoring
            all_enriched = [v for v in raw_videos if v.get("source_views", 0) > 0]
            msg = f"Phase 4: Stage 1+2 scoring {len(all_enriched)} enriched candidates..."
            log.info(msg)
            if on_progress:
                on_progress("filtering", msg)

            # Ensure max_age_hours is never None for the filter
            filter_age = max_age_hours if max_age_hours is not None else self.longform_cfg.get("max_age_hours", MAX_AGE_DAYS * 24)
            # Use passed params or config defaults for duration
            min_dur = min_duration if min_duration is not None else self.longform_cfg.get("min_duration_seconds", 180)
            max_dur = max_duration if max_duration is not None else self.longform_cfg.get("max_duration_seconds", 2700)
            winners = self.content_filter.filter_candidates(
                all_enriched,
                min_velocity=0.0,
                min_outlier=1.0,
                min_duration=min_dur,
                max_duration=max_dur,
                max_age_hours=filter_age,
                max_results=VIBE_CHECK_BATCH,  # Top 100 for AI vibe check
            )

            # Update scored candidates in DB
            for w in winners:
                self.db.upsert_research_candidate(
                    run_id=run_id,
                    source_url=w["source_url"],
                    source_platform=w.get("source_platform", "youtube"),
                    source_title=w.get("source_title", ""),
                    source_channel=w.get("source_channel", ""),
                    source_views=w.get("source_views", 0),
                    source_duration_seconds=w.get("source_duration_seconds", 0),
                    source_published_at=w.get("source_published_at", ""),
                    channel_avg_views=w.get("channel_avg_views", 0),
                    source_channel_url=w.get("source_channel_url"),
                    outlier_multiplier=w.get("outlier_multiplier", 1.0),
                    goldilocks_score=w.get("goldilocks_score", 0.0),
                    likes=w.get("likes", 0),
                    comments=w.get("comments", 0),
                    controversy_score=w.get("controversy_ratio", 0.0),
                    trigger_score=w.get("trigger_score", 0.0),
                    category=pillar,
                )

            log.info("Phase 4 complete: %d candidates scored for vibe check", len(winners))

            # ── Phase 4b: Source Reputation Boost ─────────────────────
            # Boost/penalize candidates based on their source channel's
            # historical hit rate (from feedback loop)
            try:
                source_perf = self.db.get_source_performance(days_back=30)
                if source_perf:
                    perf_map = {s["source_name"]: s["hit_rate"] for s in source_perf}
                    boosted = 0
                    for w in winners:
                        ch = w.get("source_channel", "")
                        if ch in perf_map:
                            hit_rate = perf_map[ch]
                            # Boost high performers (>30% hit rate) by up to 1.5x
                            # Penalize low performers (<5% hit rate) by 0.7x
                            if hit_rate > 0.3:
                                w["goldilocks_score"] = w.get("goldilocks_score", 0) * 1.5
                                boosted += 1
                            elif hit_rate < 0.05 and hit_rate >= 0:
                                w["goldilocks_score"] = w.get("goldilocks_score", 0) * 0.7
                                boosted += 1
                    if boosted:
                        # Re-sort by boosted scores
                        winners.sort(key=lambda x: x.get("goldilocks_score", 0), reverse=True)
                        log.info("Phase 4b: Adjusted %d candidates based on source reputation", boosted)
            except Exception as e:
                log.debug("Source reputation boost skipped: %s", e)

            # ── Phase 5: AI Vibe Check (Top 100 → 20-40 bangers) ──────
            vibe_checked = 0
            vibe_promoted = 0
            vibe_rejected = 0

            if winners:
                msg = f"Phase 5: AI Vibe Check on {len(winners)} top candidates (Parallel 5x)..."
                log.info(msg)
                if on_progress:
                    on_progress("vibe_check", msg)

                import asyncio
                semaphore = asyncio.Semaphore(5)  # Run 5 checks in parallel to avoid hitting rate limits too hard

                async def check_one(w):
                    nonlocal vibe_checked, vibe_promoted, vibe_rejected
                    async with semaphore:
                        try:
                            score = await self._ai_vibe_check(w, pillar=pillar)
                            if score is not None:
                                vibe_checked += 1
                                cid = w.get("_db_id") or self._get_candidate_id(w["source_url"])
                                if cid:
                                    self.db.update_research_candidate(
                                        cid,
                                        reaction_potential=score,
                                    )
                                    if score >= VIBE_CHECK_PROMOTE:
                                        vibe_promoted += 1
                                    elif score < VIBE_CHECK_REJECT:
                                        # Auto-reject mediocre content
                                        self.db.reject_research_candidate(cid)
                                        vibe_rejected += 1
                        except Exception as e:
                            log.warning("Vibe check failed for %s: %s", w.get("source_url"), e)

                # Run vibe checks in parallel
                tasks = [check_one(w) for w in winners]
                await asyncio.gather(*tasks)

                log.info(
                    "Phase 5 complete: %d checked, %d promoted (≥%d), %d rejected (<%d)",
                    vibe_checked, vibe_promoted, VIBE_CHECK_PROMOTE,
                    vibe_rejected, VIBE_CHECK_REJECT,
                )

            # ── Phase 6: Purge unchecked candidates ───────────────────
            # Any candidate still in 'discovered' status for THIS run
            # was never scored by the AI — remove them from the UI
            purged = self.db.reject_unchecked_candidates(run_id)
            log.info("Phase 6: Purged %d unchecked candidates from run %s", purged, run_id)

            if on_progress:
                on_progress(
                    "complete",
                    f"Done! {vibe_promoted} bangers from {banked_count} scraped "
                    f"({vibe_rejected} auto-rejected, {vibe_checked} AI-checked)"
                )

            # ── Phase 7: Auto-VIP Discovery ─────────────────────────
            # Check if any source channels consistently produce bangers
            # and suggest adding them to the VIP poll list
            try:
                top_sources = self.db.get_top_sources(min_candidates=5, min_hit_rate=0.3)
                for src in top_sources:
                    ch_name = src.get("source_name", "")
                    ch_url = src.get("channel_url", "")
                    if ch_name and ch_url:
                        # Check if already a VIP
                        existing = self.db.get_vip_channel_by_id(ch_url)
                        if not existing:
                            log.info(
                                "Phase 7: VIP candidate found — %s (hit rate: %.0f%%, %d promoted)",
                                ch_name, src["hit_rate"] * 100, src["promoted"],
                            )
            except Exception as e:
                log.debug("Auto-VIP discovery skipped: %s", e)

            self.db.update_research_run(
                run_id,
                status="completed",
                candidates_found=banked_count,
                candidates_approved=vibe_promoted,
                completed_at=datetime.now(timezone.utc).isoformat(),
            )

            return {
                "run_id": run_id,
                "mode": "longform",
                "raw_scraped": len(raw_videos),
                "banked": banked_count,
                "enriched": len(to_enrich) if to_enrich else 0,
                "stage1_2_passed": len(winners),
                "vibe_checked": vibe_checked,
                "vibe_promoted": vibe_promoted,
                "vibe_rejected": vibe_rejected,
                "queries": queries,
            }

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
        quota: Optional[int] = None,
        on_progress: Optional[callable] = None,
        pillar: str = "shorts",
        run_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        High-volume shorts research pipeline (fully automatic).

        1. Flat scrape YouTube Shorts (duration ≤ 60s filter).
        2. Bank all results with trigger scoring.
        3. Enrich with view counts, likes, comments.
        4. Auto-select 100-200 best shorts — no manual review.

        Returns summary dict.
        """
        target_quota = quota or self.shorts_cfg["daily_target"]
        if not run_id:
            run_id = self.db.create_research_run(
                mode="shorts",
                account_id=account_id,
                query_terms=queries,
                quota=target_quota,
            )
        else:
            log.info("Shorts Research: using existing run_id %s", run_id)

        try:
            # ── Phase 1: Flat Scrape YouTube Shorts ───────────────────
            msg = f"Phase 1: Flat scraping {len(queries)} shorts queries..."
            log.info(msg)
            if on_progress:
                on_progress("scraping", msg)

            # Scrape by date (trending now) and relevance (proven performers)
            raw_date = await self.scraper.search_youtube_shorts(
                queries, max_results=FLAT_RESULTS_PER_QUERY, sort_by="upload_date"
            )
            raw_rel = await self.scraper.search_youtube_shorts(
                queries, max_results=FLAT_RESULTS_PER_QUERY, sort_by="relevance"
            )
            raw_videos = raw_date + raw_rel
            raw_videos = self._dedupe_list_by_url(raw_videos)
            log.info("Phase 1 complete: %d unique shorts", len(raw_videos))

            # ── Phase 2: Bank All ─────────────────────────────────────
            msg = f"Phase 2: Banking {len(raw_videos)} shorts candidates..."
            log.info(msg)
            if on_progress:
                on_progress("banking", msg)

            banked_count = 0
            for v in raw_videos:
                trigger_result = self.content_filter.score_title_triggers(
                    v.get("source_title", "")
                )
                self.db.upsert_research_candidate(
                    run_id=run_id,
                    source_url=v["source_url"],
                    source_platform=v["source_platform"],
                    source_title=v["source_title"],
                    source_channel=v.get("source_channel", ""),
                    source_views=v.get("source_views", 0),
                    source_duration_seconds=v.get("source_duration_seconds", 0),
                    source_published_at=v.get("source_published_at", ""),
                    channel_avg_views=v.get("channel_avg_views", 0),
                    target_account_id=account_id,
                    source_channel_url=v.get("source_channel_url"),
                    likes=v.get("likes", 0),
                    comments=v.get("comments", 0),
                    trigger_score=trigger_result["trigger_score"],
                    category=pillar,
                )
                banked_count += 1

            # ── Phase 3: Enrich ───────────────────────────────────────
            needs_enrich = [
                v for v in raw_videos
                if not v.get("source_published_at") or v.get("source_views", 0) == 0
            ]
            to_enrich = needs_enrich

            if to_enrich:
                msg = f"Phase 3: Enriching {len(to_enrich)} shorts..."
                log.info(msg)
                if on_progress:
                    on_progress("enriching", msg)

                enriched = await self.scraper.enrich_candidates(
                    to_enrich, on_progress=on_progress
                )

                # Sync enriched data back to raw_videos list
                enriched_map = {v["source_url"]: v for v in enriched if v.get("_enriched")}
                for v in raw_videos:
                    if v["source_url"] in enriched_map:
                        ev = enriched_map[v["source_url"]]
                        v.update(ev)

                for v in enriched:
                    if v.get("_enriched") and v.get("source_views", 0) > 0:
                        views = v.get("source_views", 0)
                        likes = v.get("likes", 0)
                        comments = v.get("comments", 0)
                        controversy = self.content_filter.calculate_controversy_ratio(comments, views)

                        self.db.upsert_research_candidate(
                            run_id=run_id,
                            source_url=v["source_url"],
                            source_platform=v["source_platform"],
                            source_title=v["source_title"],
                            source_channel=v.get("source_channel", ""),
                            source_views=views,
                            source_duration_seconds=v.get("source_duration_seconds", 0),
                            source_published_at=v.get("source_published_at", ""),
                            channel_avg_views=v.get("channel_avg_views", 0),
                            source_channel_url=v.get("source_channel_url"),
                            likes=likes,
                            comments=comments,
                            controversy_score=controversy,
                            category=pillar,
                        )

            # ── Phase 4: Auto-Select Winners ──────────────────────────
            all_enriched = [v for v in raw_videos if v.get("source_views", 0) > 0]
            msg = f"Phase 4: Auto-selecting top {target_quota} shorts from {len(all_enriched)} candidates..."
            log.info(msg)
            if on_progress:
                on_progress("filtering", msg)

            winners = self.content_filter.filter_candidates(
                all_enriched,
                min_velocity=50.0,
                min_outlier=1.0,
                min_duration=0,
                max_duration=65,
                max_results=target_quota,
            )
            log.info("Phase 4 complete: %d shorts auto-selected", len(winners))

            if on_progress:
                on_progress("complete", f"Done! {len(winners)} shorts selected from {banked_count} banked")

            self.db.update_research_run(
                run_id,
                status="completed",
                candidates_found=banked_count,
                completed_at=datetime.now(timezone.utc).isoformat(),
            )

            return {
                "run_id": run_id,
                "mode": "shorts",
                "raw_scraped": len(raw_videos),
                "banked": banked_count,
                "enriched": len(to_enrich) if to_enrich else 0,
                "winners": len(winners),
                "queries": queries,
            }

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
    # Helpers
    # -------------------------------------------------------------------

    def _dedupe_list_by_url(self, videos: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        seen = set()
        unique = []
        for v in videos:
            url = v.get("source_url")
            if url and url not in seen:
                seen.add(url)
                unique.append(v)
        return unique

    def _get_candidate_id(self, source_url: str) -> Optional[str]:
        """Look up the DB candidate ID by source_url."""
        try:
            with self.db._connect() as conn:
                row = conn.execute(
                    "SELECT id FROM cm_research_candidates WHERE source_url = ?",
                    (source_url,)
                ).fetchone()
                return row["id"] if row else None
        except Exception:
            return None

    @staticmethod
    def _is_too_old(date_str: str, max_age_hours: int) -> bool:
        """Check if a date string is older than max_age_hours.
        
        Accepts ISO-style dates (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS) or yt-dlp dates (YYYYMMDD).
        """
        try:
            clean = date_str.strip().replace("Z", "")
            pub = None
            
            # 1. Try YYYYMMDD (yt-dlp default)
            if len(clean) == 8 and clean.isdigit():
                pub = datetime.strptime(clean, "%Y%m%d")
            # 2. Try ISO format (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS)
            else:
                try:
                    pub = datetime.fromisoformat(clean)
                except ValueError:
                    pub = datetime.fromisoformat(clean[:10])

            # Ensure offset-naive for comparison (assume local/server time match or close enough)
            if pub.tzinfo:
                pub = pub.replace(tzinfo=None)

            # Use total_seconds for hour-level precision
            age_seconds = (datetime.now() - pub).total_seconds()
            return (age_seconds / 3600) > max_age_hours

        except (ValueError, TypeError):
            # If we can't parse the date, assume it's TOO OLD (Strict Mode)
            # We don't want potential garbage or ancient videos leaking in.
            return True


    async def run_vip_poll(
        self,
        account_id: Optional[str] = None,
        max_age_hours: int = 168,
        on_progress: Optional[callable] = None,
        run_id: Optional[str] = None,
        min_duration: Optional[int] = None,
        max_duration: Optional[int] = None,
        min_views: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Poll all VIP source channels for new uploads and bank them directly.
        Skip Stage 1 (Math) since these are trusted sources.
        Default max_age_hours = 168 (7 days).
        """
        # Apply defaults if not provided
        if min_duration is None:
            min_duration = self.longform_cfg.get("min_duration_seconds", 180)
        if max_duration is None:
            max_duration = self.longform_cfg.get("max_duration_seconds", 2700)
        if min_views is None:
            min_views = self.longform_cfg.get("min_views", 1000)
        vip_channels = self.db.list_vip_channels()
        if not vip_channels:
            log.info("VIP Poll: no source channels to poll.")
            return {"channels_polled": 0, "banked": 0}

        log.info("VIP Poll: polling %d channels", len(vip_channels))
        if on_progress:
            on_progress("vip_poll", f"Polling {len(vip_channels)} VIP channels...")

        if not run_id:
            # Create a research run for this poll
            run_id = self.db.create_research_run(
                mode="longform",
                account_id=account_id,
                query_terms=["VIP_POLL"],
                quota=100,
            )
        else:
            log.info("VIP Poll: using existing run_id %s", run_id)

        total_banked = 0
        for channel in vip_channels:
            channel_id = channel["channel_id"]
            try:
                videos = await asyncio.to_thread(self.scraper.fetch_channel_uploads, channel_id, max_results=20)
                if not videos:
                    continue

                # Enrich ALL videos to get views, duration, and dates
                log.info("VIP Poll: Enriching %d videos from %s...", len(videos), channel["channel_name"])
                enriched_videos = await self.scraper.enrich_candidates(videos, delay=1.0)

                for v in enriched_videos:
                    # check age STRICTLY
                    pub_at = v.get("source_published_at", "")
                    if self._is_too_old(pub_at, max_age_hours):
                        log.debug("Skipping old VIP video: %s (%s)", v.get("source_title"), pub_at)
                        continue

                    # Duration gate (VIP: lenient — unknown duration is OK)
                    dur = v.get("source_duration_seconds") or 0
                    if dur > 0:
                        if min_duration and dur < min_duration:
                            log.debug("Skipping VIP video too short (%ds < %ds): %s", dur, min_duration, v.get("source_title"))
                            continue
                        if max_duration and dur > max_duration:
                            log.debug("Skipping VIP video too long (%ds > %ds): %s", dur, max_duration, v.get("source_title"))
                            continue

                    # View gate (VIP: lenient — 0 views OK, trusted source)
                    views = v.get("source_views") or 0
                    # Skip min_views check for VIP — these are qualified candidates

                    # Title triggers
                    triggers = self.content_filter.score_title_triggers(v.get("source_title", ""))
                    
                    # Bank as discovered with full metadata
                    self.db.upsert_research_candidate(
                        run_id=run_id,
                        source_url=v["source_url"],
                        source_title=v["source_title"],
                        source_channel=channel["channel_name"],
                        source_views=views,
                        source_published_at=pub_at,
                        source_duration_seconds=dur,
                        trigger_score=triggers["trigger_score"],
                        status="discovered",
                        source_channel_url=channel.get("channel_url", ""),
                        category="vip",
                    )
                    total_banked += 1
            except Exception as e:
                log.error("VIP Poll: failed to poll channel %s: %s", channel_id, e)

        # Mark the run as completed
        self.db.update_research_run(
            run_id,
            status="completed",
            candidates_found=total_banked,
            completed_at=datetime.now(timezone.utc).isoformat(),
        )

        summary = {
            "channels_polled": len(vip_channels),
            "banked": total_banked,
            "run_id": run_id
        }
        log.info("VIP Poll complete: %s", summary)
        return summary

    async def refresh_bank(
        self,
        mode: str = "longform",
        pillar: str = "refresh",
        on_progress: Optional[callable] = None,
    ) -> Dict[str, Any]:
        """
        Re-enrich stale candidates and re-score the entire bank.
        
        This is meant to run nightly or on-demand to catch videos
        that are going viral (views rising fast).
        """
        log.info("Starting bank refresh for mode=%s", mode)
        if on_progress:
            on_progress("refreshing", "Refreshing candidate bank metrics...")

        # Get candidates with stale metrics (older than 24h)
        stale = self.db.get_stale_candidates(mode=mode, stale_hours=24)
        if not stale:
            log.info("No stale candidates to refresh")
            return {"refreshed": 0, "new_winners": 0}

        # Convert DB rows to enrichment-compatible dicts
        to_enrich = []
        for row in stale:
            to_enrich.append({
                "source_url": row["source_url"],
                "source_platform": row.get("source_platform", "youtube"),
                "source_title": row.get("source_title", ""),
                "source_channel": row.get("source_channel", ""),
                "source_views": 0,  # Force re-fetch
                "source_duration_seconds": row.get("source_duration_seconds", 0),
                "source_published_at": row.get("source_published_at", ""),
                "channel_avg_views": row.get("channel_avg_views", 0),
                "source_channel_url": row.get("source_channel_url", ""),
                "_enriched": False,
            })

        msg = f"Refreshing metrics for {len(to_enrich)} stale candidates..."
        log.info(msg)
        if on_progress:
            on_progress("enriching", msg)

        enriched = await self.scraper.enrich_candidates(
            to_enrich, on_progress=on_progress
        )

        refreshed = 0
        for v in enriched:
            if v.get("_enriched") and v.get("source_views", 0) > 0:
                views = v.get("source_views", 0)
                likes = v.get("likes", 0)
                comments = v.get("comments", 0)
                controversy = self.content_filter.calculate_controversy_ratio(comments, views)
                trigger_result = self.content_filter.score_title_triggers(
                    v.get("source_title", "")
                )

                self.db.upsert_research_candidate(
                    run_id="refresh",
                    source_url=v["source_url"],
                    source_platform=v["source_platform"],
                    source_title=v["source_title"],
                    source_channel=v.get("source_channel", ""),
                    source_views=views,
                    source_duration_seconds=v.get("source_duration_seconds", 0),
                    source_published_at=v.get("source_published_at", ""),
                    channel_avg_views=v.get("channel_avg_views", 0),
                    source_channel_url=v.get("source_channel_url"),
                    likes=likes,
                    comments=comments,
                    controversy_score=controversy,
                    trigger_score=trigger_result["trigger_score"],
                    category=pillar,
                )
                refreshed += 1

        log.info("Bank refresh complete: %d candidates updated", refreshed)
        return {"refreshed": refreshed}

    async def run_pillared_research(
        self,
        mode: str,
        pillar_queries: Dict[str, List[str]],
        account_id: Optional[str] = None,
        deep_search: bool = True,
        min_duration: Optional[int] = None,
        max_duration: Optional[int] = None,
        min_views: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Run research across multiple pillars with specific recency windows.
        """
        # Create a Global Run ID for the entire pillared session
        # This ensures the UI can trace ALL results (VIP + Searching) as a single unit
        all_queries = ["VIP_POLL"]
        if deep_search:
            for qs in pillar_queries.values():
                all_queries.extend(qs)
        
        run_id = self.db.create_research_run(
            mode=mode,
            account_id=account_id,
            query_terms=all_queries,
            quota=100, # Pillared runs are bulk
        )
        log.info("Initiated GLOBAL Pillared Research: run_id=%s, mode=%s, deep_search=%s", run_id, mode, deep_search)

        # --- VIP Direct Poll ---
        # Polling VIP channels first to ensure we catch high-priority curated content
        log.info("Pillared Research: starting VIP poll...")
        vip_results = await self.run_vip_poll(
            account_id=account_id, run_id=run_id,
            min_duration=min_duration, max_duration=max_duration, min_views=min_views
        )

        results = {
            "vip_discovered": vip_results["banked"], # Poll returns count as 'banked' in its summary dict, but we know they are discovered
            "pillars": {},
            "total_discovered": vip_results["banked"],
            "total_winners": 0,
            "run_id": run_id,
        }

        if not deep_search:
            log.info("Deep Search disabled: skipping keyword pillars.")
            return results

        # Define time windows (hours) — loaded from config/research_queries.yaml if available
        PILLAR_CONFIGS = {
            "drama": 72,        # 3 days
            "politics": 48,     # 2 days (news moves fast)
            "tech": 168,        # 7 days
            "finance": 168,     # 7 days
            "documentary": 336, # 14 days (evergreen)
            "viral": 72,        # 3 days
            "gaming": 168,      # 7 days
            "commentary": 168,  # 7 days
            "absurdity": 336,   # 14 days (wide net)
        }
        # Override from config file if available
        try:
            import yaml, os
            config_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "config", "research_queries.yaml")
            if os.path.exists(config_path):
                with open(config_path, "r", encoding="utf-8") as f:
                    qdata = yaml.safe_load(f)
                for pname, pcfg in qdata.get("pillars", {}).items():
                    if "max_age_hours" in pcfg:
                        PILLAR_CONFIGS[pname] = pcfg["max_age_hours"]
        except Exception:
            pass

        total_banked = vip_results["banked"]
        for pillar, queries in pillar_queries.items():
            run_config = PILLAR_CONFIGS.get(pillar, 168) # Default 7 days
            log.info("Running %s research for Pillar: %s (limit %dh)", mode, pillar, run_config)

            if mode == "shorts":
                res = await self.run_shorts(queries, account_id=account_id, pillar=pillar, run_id=run_id)
            else:
                res = await self.run_longform(
                    queries,
                    account_id=account_id,
                    pillar=pillar,
                    max_age_hours=run_config,
                    run_id=run_id,
                    min_duration=min_duration,
                    max_duration=max_duration
                )

            results["pillars"][pillar] = res
            total_banked += res.get("banked", 0)

        results["total_banked"] = total_banked
        return results

    # -------------------------------------------------------------------
    # Stage 3: AI Vibe Check
    # -------------------------------------------------------------------

    async def _ai_vibe_check(self, candidate: Dict[str, Any], pillar: str = "general") -> Optional[int]:
        """
        Use Gemini Pro to evaluate reaction potential (1-10).
        
        This is the heavyweight qualitative filter. Only called on the
        top ~100 candidates that passed Stage 1+2 math/regex.
        
        Gemini Pro understands irony, narrative tension, and whether
        a video has a clear antagonist you can mock or debate.
        
        Returns reaction_potential score (1-10) or None on failure.
        """
        from core.ai_client import get_client

        title = candidate.get("source_title", "")
        channel = candidate.get("source_channel", "")
        views = candidate.get("source_views", 0)
        likes = candidate.get("likes", 0)
        comments = candidate.get("comments", 0)
        controversy = candidate.get("controversy_ratio", 0)
        trigger_score = candidate.get("trigger_score", 0)
        duration = candidate.get("source_duration_seconds", 0)

        # Fetch transcript (first 3 minutes) if possible
        transcript_text = ""
        try:
            transcript_text = await self._fetch_transcript(
                candidate.get("source_url", "")
            )
        except Exception as e:
            log.debug("Transcript fetch failed for %s: %s", title, e)

        transcript_section = ""
        if transcript_text:
            # Limit to ~2000 chars (roughly first 3 minutes)
            transcript_section = f"""
TRANSCRIPT (first 3 minutes):
{transcript_text[:2000]}
"""

        if pillar == "absurdity":
            # Comedic Friction Prompt
            prompt = f"""You are a comedy writer for a Twitch streamer/reaction channel like MoistCr1TiKaL or Joe Bartolozzi. 
Read this transcript intro. We are looking for 'Comedic Friction'—videos that are so absurd, weird, or cringe-inducing that a streamer can easily mock them, laugh at them, or point out how stupid the situation is.

VIDEO DETAILS:
- Title: {title}
- Channel: {channel}
- Views: {views:,}
- Trigger Score: {trigger_score}
- Duration: {duration:.0f}s
{transcript_section}

TASK: Score its 'Reaction Potential' from 1 to 10 and write a 1-sentence brief on what the comedic angle should be.

Scoring guide:
- 1-3: Boring, no cringe, no absurdity.
- 4-5: Mildly weird but forced or dull.
- 6: Funny but maybe too niche or short.
- 7-8: Solid gold cringe/absurdity — easy to roast.
- 9-10: God-tier weirdness — impossible not to laugh at.

Respond with ONLY a JSON object:
{{"reaction_potential": <1-10>, "angle": "<one sentence: comedic angle>", "controversy_type": "absurdity"}}"""
            
            system_prompt = "You are a professional comedy writer looking for content to roast."

        else:
            # Default "Ruthless Strategist" Prompt
            prompt = f"""You are a content strategist for a reaction channel like MoistCr1TiKaL or Asmongold.

Your job: evaluate whether this video is worth reacting to. The best reaction videos have:
- A clear antagonist, villain, or punching bag (someone doing something wrong/dumb)
- A controversial claim that demands pushback or commentary
- A shocking reveal, twist, or escalation
- A narrative arc with stakes (not just "interesting info")
- Absurdity, hypocrisy, or unhinged behavior

VIDEO DETAILS:
- Title: {title}
- Channel: {channel}
- Views: {views:,}
- Likes: {likes:,} | Comments: {comments:,}
- Controversy Ratio: {controversy:.4f} (comments/views, >0.015 = polarizing)
- Trigger Score: {trigger_score} (semantic match, higher = more reaction-worthy keywords)
- Duration: {duration:.0f}s
{transcript_section}
TASK: Score this video's REACTION POTENTIAL from 1 to 10.

Scoring guide:
- 1-3: Boring, informational, no conflict, nothing to react to
- 4-5: Mildly interesting but no clear angle, lukewarm takes
- 6: Decent but not a "banger" — could fill a slow day
- 7-8: Strong reaction material — clear antagonist, controversy, or absurdity
- 9-10: Certified banger — this will go viral as a reaction, must-react

Respond with ONLY a JSON object:
{{"reaction_potential": <1-10>, "angle": "<one sentence: what's the reaction angle?>", "controversy_type": "<drama|shock|stakes|emotional|absurdity|none>"}}

No markdown, no explanation. Just the JSON."""
            
            system_prompt = "You are a ruthless content strategist. Only certify bangers. Mediocre content is worse than no content."

        try:
            client = get_client()
            response = client.chat(
                task="strategy",  # Routes via centralized config (ai_client → config.py)
                prompt=prompt,
                system=system_prompt,
                max_tokens=500,
                temperature=0.3,
                caller="vibe_check",
            )

            if not response:
                return None

            # Parse JSON response — robust extraction
            text = response.strip()
            # Strip markdown fences
            if "```" in text:
                import re as _re
                fence_match = _re.search(r'```(?:json)?\s*\n?(.*?)\n?\s*```', text, _re.DOTALL)
                if fence_match:
                    text = fence_match.group(1).strip()
                else:
                    text = text.replace("```json", "").replace("```", "").strip()
            # Try to find JSON object in the text
            brace_start = text.find("{")
            brace_end = text.rfind("}")
            if brace_start != -1 and brace_end != -1:
                text = text[brace_start:brace_end + 1]
            text = text.strip()

            try:
                result = json.loads(text)
            except json.JSONDecodeError:
                # Fallback: try to extract score with regex
                import re as _re
                score_match = _re.search(r'"?reaction_potential"?\s*:\s*(\d+)', text)
                if score_match:
                    fallback_score = int(score_match.group(1))
                    log.info("Vibe check JSON malformed, extracted score via regex: %d", fallback_score)
                    result = {"reaction_potential": fallback_score, "angle": "parse error", "controversy_type": "unknown"}
                else:
                    log.warning("Failed to parse vibe check response: %s", text[:200])
                    return None
            score = int(result.get("reaction_potential", 0))

            # Add memory-based bonus for scoring
            pillar = candidate.get("category", "drama")
            topic = candidate.get("source_title", "")[:50]  # Use title as topic proxy
            memory_bonus = get_memory_bonus(self.db, pillar, topic)
            final_score = min(score + int(memory_bonus * 10), 10)  # Cap at 10
            
            if memory_bonus > 0:
                log.info("Memory bonus applied: +%.1f (pillar: %s)", memory_bonus * 10, pillar)

            # Also update the gemini brief with the vibe check results
            cid = candidate.get("_db_id") or self._get_candidate_id(
                candidate.get("source_url", "")
            )
            if cid:
                # Auto-approve high-scoring candidates
                if final_score >= 8:
                    # Score 8+ = auto-approve (high confidence)
                    self.db.update_research_candidate(
                        cid,
                        reaction_potential=final_score,
                        gemini_brief=result,
                        status="approved",
                    )
                    log.info("Auto-approved candidate: %s (score: %d)", title[:30], final_score)
                elif final_score >= VIBE_CHECK_PROMOTE:
                    # Score 6-7 = brief for review
                    self.db.update_research_candidate(
                        cid,
                        reaction_potential=final_score,
                        gemini_brief=result,
                        status="briefed",
                    )

            log.info(
                "Vibe check: %s → %d/10 (%s) [base: %d + memory: %.1f]",
                title[:50], final_score, result.get("controversy_type", "?"), score, memory_bonus * 10
            )
            return final_score

        except json.JSONDecodeError as e:
            log.warning("Failed to parse vibe check JSON: %s", e)
            return None
        except Exception as e:
            log.warning("Vibe check failed: %s", e)
            return None

    async def _fetch_transcript(self, url: str) -> str:
        """
        Fetch auto-generated English subtitles for a video.
        Returns transcript text (first ~3 minutes), or empty string.
        Uses yt-dlp's subtitle extraction — milliseconds, zero bandwidth.
        """
        import asyncio

        cookie_browser = getattr(self.scraper, "cookies_from_browser", None)

        def _fetch_sync():
            import yt_dlp
            import tempfile
            import os

            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                "skip_download": True,
                "no_color": True,
                "writeautomaticsub": True,
                "subtitleslangs": ["en"],
                "subtitlesformat": "vtt",
                "outtmpl": os.path.join(tempfile.gettempdir(), "lre_sub_%(id)s"),
            }
            if cookie_browser:
                ydl_opts["cookiesfrombrowser"] = (cookie_browser,)

            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=True)

                if not info:
                    return ""

                video_id = info.get("id", "")
                sub_path = os.path.join(
                    tempfile.gettempdir(), f"lre_sub_{video_id}.en.vtt"
                )

                if not os.path.exists(sub_path):
                    return ""

                with open(sub_path, "r", encoding="utf-8") as f:
                    raw = f.read()

                # Clean up
                os.remove(sub_path)

                # Parse VTT: strip timestamps and metadata, keep text
                lines = []
                for line in raw.split("\n"):
                    line = line.strip()
                    # Skip timestamps, WEBVTT header, position tags
                    if not line or line == "WEBVTT" or "-->" in line:
                        continue
                    if line.startswith("Kind:") or line.startswith("Language:"):
                        continue
                    # Strip HTML-like tags
                    import re
                    clean = re.sub(r"<[^>]+>", "", line)
                    if clean and clean not in lines[-1:]:  # Dedupe consecutive
                        lines.append(clean)

                return " ".join(lines[:200])  # ~3 minutes of speech

            except Exception as e:
                log.debug("Transcript fetch error: %s", e)
                return ""

        return await asyncio.to_thread(_fetch_sync)

    # -------------------------------------------------------------------
    # Gemini Briefs (Longform only) — now with enhanced prompt
    # -------------------------------------------------------------------

    async def generate_briefs(
        self,
        run_id: Optional[str] = None,
        limit: int = 50,
        model: str = "",  # unused — task-based routing picks the model from config
    ) -> int:
        """
        Generate Gemini briefs for unbriefed longform candidates.

        Returns count of candidates briefed.
        """
        # Collect both banked and discovered candidates
        candidates = self.db.list_research_candidates(
            run_id=run_id, status="banked", mode="longform", limit=limit
        )
        discovered = self.db.list_research_candidates(
            run_id=run_id, status="discovered", mode="longform", limit=limit
        )
        # Merge: banked first, then discovered (dedup by id)
        seen_ids = {c["id"] for c in candidates}
        for d in discovered:
            if d["id"] not in seen_ids:
                candidates.append(d)
                seen_ids.add(d["id"])

        if not candidates:
            log.info("No unbriefed candidates to process")
            return 0

        log.info("Briefing %d candidates (banked + discovered)", len(candidates))

        # Cache VIP pillars for prompt switching
        vip_channels = self.db.list_vip_channels()
        channel_pillar_map = {vc["channel_name"]: vc.get("pillar", "general") for vc in vip_channels}

        briefed = 0
        failed = 0
        skipped = 0
        for candidate in candidates:
            try:
                # Skip candidates that don't meet duration thresholds (stale DB junk)
                dur = candidate.get("source_duration_seconds") or 0
                if dur > 0 and dur < self.longform_cfg.get("min_duration_seconds", 180):
                    log.debug("Skipping brief for too-short video (%ds): %s", dur, candidate.get("source_title", "?")[:60])
                    skipped += 1
                    continue
                if dur > 0 and dur > self.longform_cfg.get("max_duration_seconds", 2700):
                    log.debug("Skipping brief for too-long video (%ds): %s", dur, candidate.get("source_title", "?")[:60])
                    skipped += 1
                    continue

                # Determine pillar for prompt selection
                pillar = channel_pillar_map.get(candidate.get("source_channel"), "general")
                
                log.info("Briefing: %s [%s] views=%s dur=%ss",
                    candidate.get("source_title", "?")[:60],
                    candidate.get("status"),
                    candidate.get("source_views", 0),
                    dur)
                
                # Ensure target_account_id is set (assign if missing)
                # Smart routing: source mapping -> capacity check -> round-robin fallback
                account_id = candidate.get("target_account_id")
                account_info = None
                if not account_id:
                    source_channel = candidate.get("source_channel", "")
                    
                    # 1. Check source mapping first
                    mapped_account = None
                    if source_channel:
                        mapped_account = self.db.get_source_mapping(source_channel)
                    
                    # 2. Check if mapped account has capacity
                    if mapped_account and self.db.get_account_available_capacity(mapped_account) > 0:
                        account_id = mapped_account
                    else:
                        # 3. Fallback: find account with capacity (round-robin)
                        accounts = self.db.list_accounts()
                        for acc in accounts:
                            if self.db.get_account_available_capacity(acc["id"]) > 0:
                                account_id = acc["id"]
                                break
                        
                    # 4. If still no account, just assign round-robin (will queue)
                    if not account_id and accounts:
                        account_id = accounts[briefed % len(accounts)]["id"]
                    
                    if account_id:
                        self.db.update_research_candidate(candidate["id"], target_account_id=account_id)
                
                # Fetch account info for persona-aware brief
                if account_id:
                    account_info = self.db.get_account(account_id)
                
                # Call briefing with pillar, transcript, and account support
                brief = await self._call_gemini_brief(candidate, model, pillar=pillar, account_info=account_info)
                
                if brief:
                    # Use explicit reaction_potential from brief, or fallback to confidence * 10
                    score = brief.get("reaction_potential", 0)
                    if score == 0 and brief.get("confidence"):
                        score = brief.get("confidence", 0) * 10
                        
                    self.db.update_research_candidate(
                        candidate["id"],
                        gemini_brief=brief,
                        status="briefed",
                        reaction_potential=score,
                    )
                    briefed += 1
                else:
                    failed += 1
                    log.warning("Brief returned None for: %s", candidate.get("source_title", "?")[:60])
            except Exception as e:
                failed += 1
                log.warning(
                    "Brief generation failed for %s: %s",
                    candidate["id"], e,
                )

        log.info("Generated %d/%d briefs (%d failed, %d skipped)", briefed, len(candidates), failed, skipped)
        return briefed

    async def _call_gemini_brief(
        self,
        candidate: Dict[str, Any],
        model: str,
        pillar: str = "general",
        account_info: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Generate a reaction brief using Gemini Flash.
        Now includes transcript fetching and grading (Vibe Check).
        Now includes channel-aware persona from target account.
        """
        from core.ai_client import get_client, get_models
        import json

        # Log what model will be used
        models = get_models()
        actual_model = models.get("routine", "unknown")
        log.info("Briefing with model: %s (config routine=%s)", actual_model, models.get("routine"))

        # Fetch Account Persona (Channel-aware)
        channel_persona = ""
        if account_info:
            persona = account_info.get("description_append", "")
            if persona:
                channel_persona = f"\nTARGET CHANNEL PERSONA: {persona}\n"

        # Fetch Transcript (First 3 mins)
        transcript_text = ""
        try:
            transcript_text = await self._fetch_transcript(candidate.get("source_url", ""))
        except Exception as e:
            log.debug("Transcript fetch failed needed for brief: %s", e)

        transcript_section = ""
        if transcript_text:
             transcript_section = f"\nTRANSCRIPT (first 3 minutes):\n{transcript_text[:2500]}\n"

        # Determine Prompt based on Pillar
        system_prompt = "You are a ruthless content strategist. Only certify bangers."

        if pillar == "absurdity":
            # Comedy Writer Prompt
            prompt = f"""You are a comedy writer for a Twitch streamer. We are looking for 'Comedic Friction' — videos that are absurd, weird, or cringe-inducing.

VIDEO DETAILS:
- Title: {candidate.get('source_title', '')}
- Channel: {candidate.get('source_channel', '')}
- Views: {candidate.get('source_views', 0):,}
- Duration: {candidate.get('source_duration_seconds', 0):.0f}s
{transcript_section}
{channel_persona}

TASK: Grade this video's REACTION POTENTIAL (1-10) and write a brief.

Required JSON Output:
{{
  "reaction_potential": <1-10 integer>,
  "confidence": <0.0-1.0 float>,
  "reaction_angle": "<1-2 sentences on the comedic/mocking angle>",
  "viral_hook": "<attention-grabbing opening line for the reaction>",
  "pause_timestamps": ["M:SS", "M:SS"],
  "suggested_thumbnail_text": "<BOLD CAPS TEXT>",
  "controversy_type": "absurdity"
}}"""
        else:
            # Standard Strategist Prompt
            prompt = f"""You are a content strategist for a reaction channel. Evaluate if this video is a "Banger" (high views, retention, drama).

VIDEO DETAILS:
- Title: {candidate.get('source_title', '')}
- Channel: {candidate.get('source_channel', '')}
- Views: {candidate.get('source_views', 0):,}
- Duration: {candidate.get('source_duration_seconds', 0):.0f}s
{transcript_section}
{channel_persona}

TASK: Grade this video's REACTION POTENTIAL (1-10) and write a brief.

Required JSON Output:
{{
  "reaction_potential": <1-10 integer>,
  "confidence": <0.0-1.0 float>,
  "reaction_angle": "<1-2 sentences on the strategic angle/opinion>",
  "viral_hook": "<attention-grabbing opening line>",
  "pause_timestamps": ["M:SS", "M:SS"],
  "suggested_thumbnail_text": "<BOLD CAPS TEXT>",
  "controversy_type": "<drama|shock|stakes|emotional|none>"
}}"""

        # Retry logic for JSON parse failures
        max_retries = 2
        for attempt in range(max_retries):
            try:
                client = get_client()
                response = client.chat(
                    task="routine",  # Use Flash Lite (no thinking) for reliability and speed
                    prompt=prompt,
                    max_tokens=600,
                    temperature=0.7,
                    caller="gemini_brief",
                    system=system_prompt
                )

                if not response:
                    log.warning("Brief attempt %d: empty response", attempt + 1)
                    if attempt < max_retries - 1:
                        continue
                    return None

                text = response.strip()
                # Strip markdown code fences if present
                if text.startswith("```"):
                    text = text.split("\n", 1)[1] if "\n" in text else text[3:]
                if text.endswith("```"):
                    text = text[:-3]
                text = text.strip()

                brief = json.loads(text)
                return brief

            except json.JSONDecodeError as e:
                log.warning("Brief attempt %d: JSON parse failed: %s", attempt + 1, e)
                if attempt < max_retries - 1:
                    continue
                return None
            except Exception as e:
                log.warning("Brief attempt %d: failed: %s", attempt + 1, e)
                if attempt < max_retries - 1:
                    continue
                return None

        return None
