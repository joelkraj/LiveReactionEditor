"""
Bob Autonomous Mode - Self-operating system controller

Bob runs the show. He researches, analyzes, decides, and improves.
"""

import asyncio
import logging
from datetime import datetime
from core.command_center import get_command_center
from core.system_controller import get_controller

log = logging.getLogger(__name__)


class BobAutopilot:
    """Bob's autonomous mode - runs the system."""
    
    def __init__(self):
        self.cc = get_command_center()
        self.sys = get_controller()
        self.workspace = r"C:\Users\Yeyian PC\Desktop\LiveReactionEditor\LiveReactionEditor-v3"
    
    def status(self) -> dict:
        """Get full system status."""
        return self.cc.status()
    
    def run_morning_routine(self) -> dict:
        """Morning: Check candidates, run research, check performance."""
        results = {
            "timestamp": datetime.now().isoformat(),
            "actions": []
        }
        
        # 1. Check current candidates
        status = self.status()
        results["status"] = status
        results["actions"].append(f"Checked: {status['briefed']} briefed, {status['approved']} approved")
        
        # 2. Run research if we need candidates
        if status['briefed'] < 10:
            results["actions"].append("Running research...")
            # Run research (would be async in real run)
        
        # 3. Check performance
        perf = self.cc.get_performance(days=7)
        results["performance"] = perf
        results["actions"].append(f"Performance: {perf}")
        
        return results
    
    def run_research_cycle(self, pillar: str = None) -> dict:
        """Run research for a pillar or all pillars."""
        import sys
        sys.path.insert(0, self.workspace)
        
        results = {
            "timestamp": datetime.now().isoformat(),
            "pillar": pillar or "all"
        }
        
        # Run research
        try:
            research_results = self.cc.run_research(pillar)
            results["research"] = research_results
            results["success"] = True
        except Exception as e:
            results["error"] = str(e)
            results["success"] = False
        
        return results
    
    def ask_strategist(self, question: str) -> str:
        """Ask strategist for advice."""
        return self.cc.ask_strategist(question)
    
    def analyze_and_improve(self) -> dict:
        """Analyze performance and recommend improvements."""
        # Get performance data
        perf = self.cc.get_performance(days=7)
        
        # Get top performing content
        candidates = self.cc.get_candidates(status="approved", limit=10)
        
        # Ask strategist for recommendations
        recommendation = self.ask_strategist("Based on current performance, what should we focus on?")
        
        return {
            "performance": perf,
            "top_candidates": candidates,
            "strategist_recommendation": recommendation,
            "timestamp": datetime.now().isoformat()
        }
    
    def get_things_to_do(self) -> list:
        """Get a list of things that need attention."""
        todos = []
        
        status = self.status()
        
        # Check candidates
        if status['briefed'] < 10:
            todos.append({
                "priority": "high",
                "action": "Run research",
                "reason": f"Only {status['briefed']} candidates available"
            })
        
        # Check accounts
        if status['accounts'] < 20:
            todos.append({
                "priority": "medium",
                "action": "Add more accounts",
                "reason": f"Only {status['accounts']}/20 accounts configured"
            })
        
        # Check uploads
        if status['pending_uploads'] > 0:
            todos.append({
                "priority": "high",
                "action": "Process uploads",
                "reason": f"{status['pending_uploads']} uploads pending"
            })
        
        return todos
    
    def execute_command(self, command: str) -> dict:
        """Execute a natural language command."""
        command = command.lower()
        
        if "status" in command or "check" in command:
            return {"response": "System status", "data": self.status()}
        
        elif "research" in command or "find candidates" in command:
            return self.run_research_cycle()
        
        elif "strategist" in command or "what should" in command:
            question = command.replace("ask strategist", "").replace("what should", "").strip()
            if not question:
                question = "What should we focus on?"
            response = self.ask_strategist(question)
            return {"response": response}
        
        elif "improve" in command or "analyze" in command:
            return self.analyze_and_improve()
        
        elif "todo" in command or "what to do" in command:
            return {"todos": self.get_things_to_do()}
        
        elif "flag" in command:
            # Parse flag commands
            parts = command.split()
            if "set" in parts:
                idx = parts.index("set")
                if len(parts) > idx + 2:
                    key = parts[idx + 1]
                    value = parts[idx + 2]
                    self.sys.set_flag(key, value)
                    return {"response": f"Set {key} = {value}"}
            elif "get" in command:
                flags = self.sys.get_all_flags()
                return {"flags": flags}
        
        else:
            return {"response": "Unknown command. Try: status, research, ask strategist, analyze, todos"}


# Singleton
_autopilot = None

def get_autopilot() -> BobAutopilot:
    global _autopilot
    if _autopilot is None:
        _autopilot = BobAutopilot()
    return _autopilot
