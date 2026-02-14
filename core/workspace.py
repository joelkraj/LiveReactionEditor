"""
Workspace directory management for LiveReactionEditor v3.

Creates and manages the standardized workspace folder structure
used by all v3 pipelines (batch automation, shorts factory, content manager, uploader).
"""

import os
import logging
from pathlib import Path
from typing import Dict, Optional

log = logging.getLogger(__name__)

# Workspace subdirectory structure
WORKSPACE_STRUCTURE = {
    "longform": {
        "inbox": "Drop long-form recordings here for batch processing",
        "research_inbox": "Auto-slicer longform output from research sessions",
        "processing": "Currently being analyzed/exported",
        "edited": "Finished edited exports",
        "processed": "Raw recordings moved here after successful export",
    },
    "shorts_factory": {
        "inbox": "Drop scrolling session recordings here",
        "research_inbox": "Auto-slicer shorts output from research sessions",
        "processing": "Being analyzed for clip extraction",
        "exported": "Generated 9:16 short clips",
        "processed": "Raw recordings and markers moved here after successful export",
    },
    "research": {
        "sessions": "Raw OBS recordings + marker files from research sessions",
    },
    "content_manager": {
        "ready": "Approved content ready for upload",
        "scheduled": "Content with assigned upload schedule",
        "uploaded": "Successfully uploaded content",
        "failed": "Content that failed to upload",
    },
    "uploader": {
        "profiles": "Persistent browser profiles per account",
        "artifacts": "Screenshots and logs from upload attempts",
    },
    "logs": {},
}


def ensure_workspace(base_path: str) -> Dict[str, str]:
    """
    Create the full workspace directory structure.

    Args:
        base_path: Root workspace directory path.

    Returns:
        Dictionary mapping logical names to absolute paths.
    """
    base = Path(base_path)
    paths: Dict[str, str] = {"base": str(base)}

    for top_dir, sub_dirs in WORKSPACE_STRUCTURE.items():
        top_path = base / top_dir
        if sub_dirs:
            for sub_dir in sub_dirs:
                full_path = top_path / sub_dir
                full_path.mkdir(parents=True, exist_ok=True)
                key = f"{top_dir}/{sub_dir}"
                paths[key] = str(full_path)
                log.debug("Ensured directory: %s", full_path)
        else:
            top_path.mkdir(parents=True, exist_ok=True)
            paths[top_dir] = str(top_path)
            log.debug("Ensured directory: %s", top_path)

    log.info("Workspace initialized at %s (%d paths)", base, len(paths))
    return paths


def get_workspace_paths(base_path: str) -> Dict[str, str]:
    """
    Return resolved workspace paths without creating directories.

    Args:
        base_path: Root workspace directory path.

    Returns:
        Dictionary mapping logical names to absolute paths.
    """
    base = Path(base_path)
    paths: Dict[str, str] = {"base": str(base)}

    for top_dir, sub_dirs in WORKSPACE_STRUCTURE.items():
        if sub_dirs:
            for sub_dir in sub_dirs:
                key = f"{top_dir}/{sub_dir}"
                paths[key] = str(base / top_dir / sub_dir)
        else:
            paths[top_dir] = str(base / top_dir)

    return paths


def validate_workspace(base_path: str) -> Dict[str, bool]:
    """
    Check which workspace directories exist.

    Args:
        base_path: Root workspace directory path.

    Returns:
        Dictionary mapping logical names to existence status.
    """
    paths = get_workspace_paths(base_path)
    return {key: Path(path).is_dir() for key, path in paths.items()}


def is_workspace_configured(base_path: Optional[str]) -> bool:
    """Check if a workspace path is set and the workspace subdirectories exist."""
    if not base_path:
        return False
    base = Path(base_path)
    if not base.is_dir():
        return False
    # Check that at least the longform/inbox subdirectory exists
    return (base / "longform" / "inbox").is_dir()
