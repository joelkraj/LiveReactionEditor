"""System Health Check - Extended"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

print("=== Module Tests ===")

modules = [
    ("core.content_manager.db", "CMDatabase"),
    ("core.content_manager.research_agent", "ResearchAgent"),
    ("core.content_manager.classifier", "classify_content"),
    ("core.uploader.worker", "UploadWorker"),
    ("core.video.shorts_exporter", "export_short"),
    ("core.content_manager.scheduler", "schedule_content"),
    ("core.content_manager.strategist", "Strategist"),
]

for module, item in modules:
    try:
        exec(f"from {module} import {item}")
        print(f"[OK] {module}.{item}")
    except Exception as e:
        print(f"[FAIL] {module}.{item}: {str(e)[:50]}")

print()
print("=== DB Stats ===")
import sqlite3
conn = sqlite3.connect(r'C:\Users\Yeyian PC\Videos\ContentBot\lre.db')
cur = conn.cursor()

stats = {
    "Briefed candidates": cur.execute('SELECT COUNT(*) FROM cm_research_candidates WHERE status=?', ('briefed',)).fetchone()[0],
    "Approved": cur.execute('SELECT COUNT(*) FROM cm_research_candidates WHERE status=?', ('approved',)).fetchone()[0],
    "Accounts": cur.execute('SELECT COUNT(*) FROM cm_accounts').fetchone()[0],
    "VIPs": cur.execute('SELECT COUNT(*) FROM cm_vip_source_channels').fetchone()[0],
    "Source Mappings": cur.execute('SELECT COUNT(*) FROM cm_source_mappings').fetchone()[0],
    "Blacklist": cur.execute('SELECT COUNT(*) FROM cm_research_blacklist').fetchone()[0],
}

for k, v in stats.items():
    print(f"[OK] {k}: {v}")

print()
print("=== Config ===")
import yaml
with open('config.defaults.yaml', 'r') as f:
    config = yaml.safe_load(f)
print(f"[OK] Longform target: {config['research']['longform']['daily_target']}/day")
print(f"[OK] Shorts target: {config['research']['shorts']['daily_target']}/day")

print()
print("=== Research Agent Settings ===")
from core.content_manager.research_agent import VIBE_CHECK_PROMOTE, VIBE_CHECK_REJECT
print(f"[OK] Vibe promote threshold: >= {VIBE_CHECK_PROMOTE}")
print(f"[OK] Vibe reject threshold: < {VIBE_CHECK_REJECT}")

print()
print("=== DONE ===")
