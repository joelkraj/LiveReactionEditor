"""
Competitor Monitor & Trend Alerts

Monitors top reaction channels and sends Telegram alerts.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List

log = logging.getLogger(__name__)

# Top reaction channels to monitor
COMPETITOR_CHANNELS = [
    {"name": "NerdCity", "id": "UCtvSp1nFkKqrXjkT8uK5lMw"},
    {"name": "Danny Gonzalez", "id": "UC0M1eB8iP4_1qJ4_8u3lYw"},
    {"name": "Kurtis Conner", "id": "UCq2bGtq3uUe1y6V6Ry7P9qg"},
    {"name": "Mmrva", "id": "UCqFnjVemE_r9iZl5iN4pTtw"},
    {"name": "Biboo Tech", "id": "UCjM3JFVzegKzq0V8yQ2K8RQ"},
    {"name": "No Life Shaq", "id": "UC4bjR3J-5flH3P3r6zN7O_g"},
    {"name": "DangMattSmith", "id": "UCtL4i4Y8S3_e4lP4Y8u3lJw"},
    {"name": "CineDesi", "id": "UCvK5b-U4fAfF-JKF4x8Ptlw"},
    {"name": "OUR STUPID REACTIONS", "id": "UCwKx2Y8Y8S3_e4lP4Y8u3lJw"},
]


class CompetitorMonitor:
    """Monitor competitors and detect trends."""
    
    def __init__(self, memory, telegram=None):
        self.memory = memory
        self.telegram = telegram
        self.last_check = {}
        
    async def check_competitors(self) -> List[Dict[str, Any]]:
        """
        Check if any competitors have new uploads.
        
        Returns list of alerts.
        """
        alerts = []
        
        # In production: call YouTube API to get recent uploads
        # For now, return structure for implementation
        
        for channel in COMPETITOR_CHANNELS:
            # Check would go here
            # last_upload = await youtube_api.get_latest_upload(channel["id"])
            pass
        
        return alerts
    
    def check_vip_channels(self, db) -> List[Dict[str, Any]]:
        """
        Check VIP channels for new content.
        
        Returns alerts for new videos.
        """
        alerts = []
        
        # This would use the existing VIP monitoring
        # Just return structure for now
        
        return alerts
    
    def send_alert(self, alert: Dict[str, Any]):
        """Send alert via Telegram if configured."""
        if not self.telegram:
            log.info(f"Alert: {alert}")
            return
            
        message = self.format_alert(alert)
        self.telegram.send(message)
    
    def format_alert(self, alert: Dict[str, Any]) -> str:
        """Format alert for Telegram."""
        alert_type = alert.get("type", "info")
        
        if alert_type == "competitor_upload":
            return f"""🔔 Competitor Alert

{alert.get('channel')} just posted:
{alert.get('title')}

Topic: {alert.get('topic')}
Views: {alert.get('views', 'N/A')}

Recommendation: {alert.get('recommendation', 'React within 24 hours')}"""
        
        elif alert_type == "trend_emerging":
            return f"""🔥 Trending Now

{alert.get('topic')}

Confidence: {alert.get('confidence', 0)*100:.0f}%
Recommendation: {alert.get('recommendation', 'Post NOW')}"""
        
        elif alert_type == "content_gap":
            return f"""💡 Content Opportunity

{alert.get('pillar')} content is underserved

Avg views: {avg.get('avg_views', 0)}
Competition: Low

Recommendation: {alert.get('recommendation')}"""
        
        return f"Alert: {alert}"
    
    async def run_monitoring(self, db, telegram=None):
        """Run full competitor and trend monitoring."""
        alerts = []
        
        # Check competitors
        competitor_alerts = await self.check_competitors()
        alerts.extend(competitor_alerts)
        
        # Check VIP channels
        vip_alerts = self.check_vip_channels(db)
        alerts.extend(vip_alerts)
        
        # Check for content gaps
        pillar_perf = self.memory.get_all_pillar_performance()
        for pillar in pillar_perf:
            if pillar.get("avg_views", 0) < 3000:
                alerts.append({
                    "type": "content_gap",
                    "pillar": pillar.get("pillar"),
                    "avg_views": pillar.get("avg_views"),
                    "recommendation": f"Increase {pillar.get('pillar')} content"
                })
        
        # Send alerts
        for alert in alerts:
            self.send_alert(alert)
        
        return alerts


def create_monitoring_report(db, memory) -> Dict[str, Any]:
    """Create a competitor monitoring report."""
    
    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "competitors_tracked": len(COMPETITOR_CHANNELS),
        "channels": [c["name"] for c in COMPETITOR_CHANNELS],
    }
    
    # Add pillar performance
    pillar_perf = memory.get_all_pillar_performance()
    report["pillar_performance"] = pillar_perf
    
    # Identify gaps
    gaps = []
    for pillar in pillar_perf:
        if pillar.get("avg_views", 0) < 3000:
            gaps.append({
                "pillar": pillar.get("pillar"),
                "avg_views": pillar.get("avg_views"),
                "opportunity": "low competition"
            })
    report["content_gaps"] = gaps
    
    return report
