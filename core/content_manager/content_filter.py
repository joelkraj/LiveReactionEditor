"""
Content Filter — 3-Stage Reaction-Optimized Funnel.

Stage 1: Friction Math (5000 → 500)
  - Controversy Ratio (comments/views)
  - Like Ratio (likes/views) — low = polarizing
  - Friction Score composite

Stage 2: Semantic Trigger Filter (500 → 100)
  - Two-tiered regex: Universal Multipliers + Niche Modifiers
  - Title/description keyword matching for reaction-worthy content

Stage 3: AI Vibe Check (100 → 40)
  - Transcript-based Gemini analysis (handled in research_agent.py)
  - Reaction Potential scoring (1-10)

The strategy: scandals sell regardless of niche. A fraud in tech, a scam in 
gaming, a breakdown in politics — the STAKES are the hook, not the vertical.
"""

import logging
import math
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Stage 2: Semantic Trigger Dictionary (Two-Tiered)
# ---------------------------------------------------------------------------

# Tier 1: Universal Multipliers — always trigger massive score boost
# These words signal scandal, conflict, or high stakes regardless of niche
TIER1_UNIVERSAL = [
    # Drama / Scandal
    r"\bexposed\b", r"\bapology\b", r"\btruth about\b", r"\bresponse to\b",
    r"\bquitting\b", r"\bscam\b", r"\bcancelled\b", r"\bcanceled\b",
    r"\bdrama\b", r"\bbeef\b", r"\bcalled out\b", r"\bconfronted\b",
    r"\bruined\b", r"\bdestroyed\b", r"\bbackfired\b", r"\bhypocri",
    r"\blie[sd]?\b", r"\blying\b", r"\bfake\b", r"\bfraud\b",
    # Shock / Outrage
    r"\bcaught\b", r"\barrested\b", r"\bleaked\b", r"\bbanned\b",
    r"\bfired\b", r"\bsued\b", r"\bhumiliated\b", r"\broasted\b",
    r"\bexploded\b", r"\brage\b", r"\bmeltdown\b", r"\bwent wrong\b",
    r"\bgone wrong\b", r"\bgoes wrong\b",
    # Stakes / Consequences
    r"\$\d", r"\bmillion\b", r"\bbillion\b", r"\blost everything\b",
    r"\bbankrupt\b", r"\bwarning\b", r"\bcrash\b", r"\bstealing\b",
    r"\bstole\b", r"\bthief\b", r"\bprison\b", r"\bjail\b",
    # Emotional / Narrative
    r"\bcrying\b", r"\bbreaks? down\b", r"\bemotional\b",
    r"\bheartbreaking\b", r"\bdevastating\b", r"\blife.?changing\b",
    r"\binsane\b", r"\bunhinged\b", r"\bdelusional\b", r"\bobsessed\b",
    # Debate / Opinion
    r"\bworst\b", r"\bbest\b", r"\bnever\b", r"\bever\b",
    r"\bcontrovers", r"\boutrage", r"\bbacklash\b",
    r"\brant\b", r"\bwent off\b", r"\bgoes off\b",
]

# Tier 2: Niche Modifiers — catch vertical-specific jargon
# Smaller boost, but catches things universals miss
TIER2_NICHE = {
    "gaming": [
        r"\bpay[- ]?to[- ]?win\b", r"\bpatch notes\b", r"\bdev response\b",
        r"\bnerfed\b", r"\bbuffed\b", r"\bcheat(s|ing|er)?\b",
        r"\bhack(s|ed|ing|er)?\b", r"\banti[- ]?cheat\b", r"\bp2w\b",
        r"\bdead game\b", r"\bworse? game\b", r"\bgame[- ]?breaking\b",
        r"\bswatted\b", r"\bstream snip",
    ],
    "finance": [
        r"\bbubble\b", r"\brug ?pull\b", r"\bponzi\b", r"\bpyramid\b",
        r"\bmarket crash\b", r"\brecession\b", r"\binflation\b",
        r"\bcrypto\b", r"\bnft\b", r"\bbitcoin\b", r"\bmoon\b",
        r"\bgme\b", r"\bwall ?street\b", r"\bsec\b",
    ],
    "tech": [
        r"\bdata breach\b", r"\bprivacy\b", r"\bspyware\b", r"\bmalware\b",
        r"\bmonopoly\b", r"\bantitrust\b", r"\blayoffs?\b", r"\bfired\b",
        r"\bai replac", r"\bai tak", r"\brobot\b", r"\bdeepfake\b",
        r"\bopen.?source\b", r"\bshutdown\b", r"\bbricked\b",
    ],
    "politics": [
        r"\belection\b", r"\bvote\b", r"\bcorrupt", r"\bscandal\b",
        r"\bimpeach", r"\bprotest\b", r"\briot\b", r"\bbill\b",
        r"\bban\b", r"\bcensor", r"\bfreedom\b", r"\bright[s ]?\b",
        r"\bwar\b", r"\bsanction", r"\bpropaganda\b",
    ],
    "ai": [
        r"\bai\b", r"\bgpt\b", r"\bchatgpt\b", r"\bgemini\b",
        r"\bclaude\b", r"\bllm\b", r"\bmachine learn",
        r"\bsentien", r"\bconscious", r"\breplac(e|ing) (human|job|worker)",
        r"\bai generat", r"\bdeepfake\b", r"\bai art\b",
        r"\bcopyright\b", r"\bskynet\b",
    ],
    "culture": [
        r"\binfluencer\b", r"\byoutuber\b", r"\bstreamer\b",
        r"\btiktoker?\b", r"\bclout\b", r"\bfollowers?\b",
        r"\bsubscribers?\b", r"\bsponsor", r"\bbrand deal\b",
        r"\bsell ?out\b", r"\bclickbait\b", r"\bgrif?t(er)?\b",
    ],
}

TIER_ABSURDITY = {
    "cringe": [
        r"\bcringe\b", r"\bkaren\b", r"\bfreakout\b", r"\bfailed\b",
        r"\bembarrassing\b", r"\bentitled\b", r"\bpublic\b",
    ],
    "weird": [
        r"\bbizarre\b", r"\binsane\b", r"\bdisturbing\b",
        r"\brabbit hole\b", r"\bweirdest\b",
    ],
    "observational": [
        r"\blife hack\b", r"\btiktok compilation\b",
        r"\bwhy did they\b", r"\bcaught on camera\b"
    ]
}

# Pre-compile all patterns for performance
_TIER1_COMPILED = [re.compile(p, re.IGNORECASE) for p in TIER1_UNIVERSAL]
_TIER2_COMPILED = {
    cat: [re.compile(p, re.IGNORECASE) for p in patterns]
    for cat, patterns in {**TIER2_NICHE, **TIER_ABSURDITY}.items()
}


class ContentFilter:
    """3-stage reaction-optimized content funnel."""

    def __init__(self, workspace_path: str):
        self.workspace_path = workspace_path

    # -------------------------------------------------------------------
    # Stage 1: Friction Math
    # -------------------------------------------------------------------

    @staticmethod
    def calculate_velocity(views: int, published_at: str) -> float:
        """Calculate views per hour since publication."""
        try:
            now = datetime.now(timezone.utc)
            pub_dt = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
            age_seconds = (now - pub_dt).total_seconds()
            age_hours = max(age_seconds / 3600, 0.5)
            return round(views / age_hours, 2)
        except (ValueError, TypeError):
            return 0.0

    @staticmethod
    def calculate_controversy_ratio(comments: int, views: int) -> float:
        """Calculate comment-to-view ratio. 
        Normal ~0.5%, polarizing ≥1.5%, viral controversy ≥3%.
        """
        if views > 100:
            return round(comments / views, 6)
        return 0.0

    @staticmethod
    def calculate_like_ratio(likes: int, views: int) -> float:
        """Calculate like-to-view ratio.
        Healthy ~3-5%, hate-watched <2% with high views.
        """
        if views > 100:
            return round(likes / views, 6)
        return 0.0

    @staticmethod
    def calculate_engagement_rate(metrics: Dict[str, Any]) -> float:
        """Calculate (likes + comments) / views."""
        views = metrics.get("source_views", 0)
        likes = metrics.get("likes", 0) or 0
        comments = metrics.get("comments", 0) or 0
        if views > 100:
            return round((likes + comments) / views, 4)
        return 0.0

    @staticmethod
    def calculate_outlier_multiplier(views: int, channel_avg: int) -> float:
        """Calculate how many times larger views are vs channel average."""
        if channel_avg > 0:
            return round(views / channel_avg, 2)
        return 1.0

    @staticmethod
    def calculate_friction_score(views: int, likes: int, comments: int) -> float:
        """Composite friction score combining controversy and like ratio.
        
        High friction = lots of commenting + low like ratio = polarizing content.
        This is the exact fuel a reaction channel needs.
        """
        if views < 100:
            return 0.0

        controversy = comments / views  # Higher = more arguing
        like_ratio = likes / views if likes > 0 else 0.0

        # Friction = controversy * inverse-like-ratio * scale
        # More comments + fewer likes = higher friction
        inverse_like = max(1.0 - like_ratio, 0.1)  # Never fully zero
        
        # Log scale views to avoid huge numbers dominating
        view_scale = math.log10(max(views, 10))
        
        return round(controversy * inverse_like * view_scale * 1000, 2)

    # -------------------------------------------------------------------
    # Stage 2: Semantic Trigger Scoring
    # -------------------------------------------------------------------

    @staticmethod
    def score_title_triggers(title: str) -> Dict[str, Any]:
        """Score a video title for reaction-worthy trigger words.
        
        Returns dict with:
          - trigger_score: numeric boost (0-25+)
          - matched_tier1: list of matched universal triggers
          - matched_tiers: dict of matched niche categories
          - category_count: how many unique niche cats matched (diversity bonus)
        """
        if not title:
            return {"trigger_score": 0, "matched_tier1": [], "matched_tiers": {}, "category_count": 0}

        title_lower = title.lower()
        
        # Tier 1: Universal multipliers (+5 each, capped at 25)
        tier1_matches = []
        for pattern in _TIER1_COMPILED:
            if pattern.search(title_lower):
                tier1_matches.append(pattern.pattern)
        
        tier1_score = min(len(tier1_matches) * 5, 25)

        # Tier 2: Niche modifiers (+3 each, capped at 15)
        tier2_matches = {}
        tier2_count = 0
        for category, patterns in _TIER2_COMPILED.items():
            cat_matches = []
            for pattern in patterns:
                if pattern.search(title_lower):
                    cat_matches.append(pattern.pattern)
                    tier2_count += 1
            if cat_matches:
                tier2_matches[category] = cat_matches

        tier2_score = min(tier2_count * 3, 15)

        # Diversity bonus: multiple niche categories = extra +5
        diversity_bonus = 5 if len(tier2_matches) >= 2 else 0

        total = tier1_score + tier2_score + diversity_bonus

        return {
            "trigger_score": total,
            "matched_tier1": tier1_matches,
            "matched_tiers": tier2_matches,
            "category_count": len(tier2_matches),
        }

    # -------------------------------------------------------------------
    # Main Filter Pipeline
    # -------------------------------------------------------------------

    def filter_candidates(
        self,
        candidates: List[Dict[str, Any]],
        min_velocity: float = 0.0,
        min_outlier: float = 1.0,
        min_duration: float = 0.0,
        max_duration: float = 0.0,
        max_age_hours: float = 0.0,
        max_results: int = 100,
    ) -> List[Dict[str, Any]]:
        """
        Apply Stage 1 (Friction Math) + Stage 2 (Semantic Triggers) and rank.
        
        Returns candidates sorted by composite goldilocks_score.
        Stage 3 (AI Vibe Check) is handled separately in research_agent.py.
        """
        results = []
        for c in candidates:
            # --- Recency filter (Pillar-specific) ---
            if max_age_hours > 0:
                pub_at = c.get("source_published_at", "")
                
                # STRICT: If date is missing, we must reject to prevent "years old" leaks
                if not pub_at:
                    continue
                
                if pub_at:
                    try:
                        now = datetime.now(timezone.utc)
                        if "-" in pub_at:
                            pub_dt = datetime.fromisoformat(pub_at.replace("Z", "+00:00"))
                        elif len(pub_at) == 8:
                            pub_dt = datetime.strptime(pub_at, "%Y%m%d").replace(tzinfo=timezone.utc)
                        else:
                            pub_dt = None

                        # Ensure timezone-aware comparison
                        if pub_dt and pub_dt.tzinfo is None:
                            pub_dt = pub_dt.replace(tzinfo=timezone.utc)

                        if pub_dt:
                            age_hours = (now - pub_dt).total_seconds() / 3600
                            if age_hours > max_age_hours:
                                continue
                        else:
                            continue  # Couldn't parse → reject
                    except Exception:
                        continue  # Parse error → reject (no silent pass)

            # --- Duration filter ---
            duration = c.get("source_duration_seconds") or 0
            if min_duration > 0 and duration < min_duration:
                continue
            if max_duration > 0 and duration > max_duration:
                continue

            # --- Reaction content filter: Skip videos that are themselves reactions ---
            title = (c.get("source_title") or "").lower()
            channel = (c.get("source_channel") or "").lower()
            combined = title + " " + channel
            
            # Skip if title/channel indicates this is a reaction video (not source content)
            reaction_patterns = [
                r"\breact(?:s|ing|ion)?\s+(to|on|with|at)",
                r"\breaction\s+(to|on|video|post|clip)",
                r"\bmy\s+reaction",
                r"\bwatching\s+my\s+",
                r"\breacted\s+to",
                r"\breacting\s+to",
                r"\breviewer\b",
                r"\breview\s+reactor\b",
                r"\breact\s+compilation\b",
            ]
            is_reaction = False
            for pattern in reaction_patterns:
                if re.search(pattern, combined):
                    is_reaction = True
                    break
            if is_reaction:
                continue  # Skip reaction content

            # --- Stage 1: Friction Math ---
            views = c.get("source_views") or 0
            likes = c.get("likes", 0) or 0
            comments = c.get("comments", 0) or 0

            velocity = self.calculate_velocity(views, c.get("source_published_at", ""))
            c["velocity"] = velocity
            if min_velocity > 0 and velocity < min_velocity:
                continue

            channel_avg = c.get("channel_avg_views", 0)
            multiplier = self.calculate_outlier_multiplier(views, channel_avg)
            c["outlier_multiplier"] = multiplier
            if min_outlier > 1.0 and multiplier < min_outlier:
                continue

            # Friction metrics
            c["controversy_ratio"] = self.calculate_controversy_ratio(comments, views)
            c["like_ratio"] = self.calculate_like_ratio(likes, views)
            c["friction_score"] = self.calculate_friction_score(views, likes, comments)

            # --- Stage 2: Semantic Triggers ---
            trigger_result = self.score_title_triggers(c.get("source_title", ""))
            c["trigger_score"] = trigger_result["trigger_score"]
            c["trigger_categories"] = trigger_result["category_count"]

            # --- Composite Score ---
            c["goldilocks_score"] = self._compute_score(c)
            results.append(c)

        # Sort by composite score
        results.sort(key=lambda x: x.get("goldilocks_score", 0), reverse=True)
        return results[:max_results]

    def _compute_score(self, c: Dict[str, Any]) -> float:
        """Composite Goldilocks Score (0-100+).
        
        Breakdown:
          - Views component:    0-15 (log scale, ensures minimum popularity)
          - Velocity component: 0-20 (views/hour, rewards trending)
          - Outlier component:  0-15 (vs channel avg, rewards breakout)
          - Friction component: 0-25 (controversy + hate-watch signal)
          - Trigger component:  0-25 (semantic title matching)
        
        A "certified banger" scores 60+.
        """
        velocity = c.get("velocity", 0)
        multiplier = c.get("outlier_multiplier", 1.0)
        views = c.get("source_views", 0)
        friction = c.get("friction_score", 0)
        trigger = c.get("trigger_score", 0)
        controversy = c.get("controversy_ratio", 0)
        like_ratio = c.get("like_ratio", 0)

        # Views component (0-15): Log scale baseline
        view_score = min(math.log10(max(views, 1)) / 7.0, 1.0) * 15

        # Velocity component (0-20): Log scale, peaks at 50k/hr
        vel_score = min(math.log10(max(velocity, 1)) / 4.7, 1.0) * 20

        # Outlier component (0-15): Linear up to 10x
        out_score = min(multiplier / 10.0, 1.0) * 15

        # Friction component (0-25): 
        # High controversy ratio = big boost
        controversy_boost = min(controversy / 0.03, 1.0) * 15  # Maxes at 3% ratio
        # Low like ratio with high views = hate-watched bonus
        hate_watch_boost = 0
        if views > 100000 and like_ratio < 0.02 and like_ratio > 0:
            hate_watch_boost = 10  # "Getting ratioed" bonus
        friction_component = min(controversy_boost + hate_watch_boost, 25)

        # Trigger component (0-25): Direct from semantic matching
        trigger_component = min(trigger, 25)

        total = view_score + vel_score + out_score + friction_component + trigger_component
        return round(total, 2)

    # -------------------------------------------------------------------
    # Pillar Selection (unchanged)
    # -------------------------------------------------------------------

    def select_diverse_candidates(
        self,
        pillared_results: Dict[str, List[Dict[str, Any]]],
        quota: int = 100,
    ) -> List[Dict[str, Any]]:
        """Select candidates round-robin from pillars to ensure diversity."""
        final_list = []
        pillars = list(pillared_results.keys())
        if not pillars:
            return []

        for p in pillars:
            pillared_results[p].sort(key=lambda x: x.get("goldilocks_score", 0), reverse=True)

        idx = 0
        while len(final_list) < quota:
            added_any = False
            for p in pillars:
                if idx < len(pillared_results[p]):
                    final_list.append(pillared_results[p][idx])
                    added_any = True
                if len(final_list) >= quota:
                    break
            if not added_any:
                break
            idx += 1

        return final_list
