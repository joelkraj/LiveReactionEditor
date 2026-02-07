# LiveReactionEditor Core Package
"""
Core Python backend for LiveReactionEditor.
Contains modules for audio capture, transcription, chat generation, and video editing.
"""

__version__ = "0.1.0"

# Lazy imports to avoid requiring all dependencies at once
def __getattr__(name):
    if name == "Config":
        from core.config import Config
        return Config
    elif name == "load_config":
        from core.config import load_config
        return load_config
    raise AttributeError(f"module 'core' has no attribute '{name}'")

__all__ = ["Config", "load_config"]

