"""
Configuration system using Pydantic and YAML.
"""

from __future__ import annotations

import os
import logging
from pathlib import Path
from typing import Optional, Literal
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger(__name__)


class WhisperConfig(BaseModel):
    """Whisper transcription configuration."""
    model_size: Literal["tiny", "base", "small", "medium", "large-v3"] = "base"
    device: Literal["auto", "cuda", "cpu"] = "auto"
    compute_type: Literal["auto", "float16", "float32", "int8"] = "auto"
    language: str = "en"
    chunk_duration: float = 3.0  # seconds
    overlap_duration: float = 0.5
    vad_filter: bool = True
    vad_min_silence: int = 500
    
    def get_compute_type(self, actual_device: str) -> str:
        """Get compute type based on device."""
        if self.compute_type != "auto":
            return self.compute_type
        return "float16" if actual_device == "cuda" else "int8"


class WorkspaceConfig(BaseModel):
    """Workspace directory configuration for v3 pipelines."""
    base_path: str = ""  # User picks via Settings UI; empty = not configured


class AudioConfig(BaseModel):
    """Audio capture configuration."""
    mic_device: Optional[str] = None
    desktop_device: Optional[str] = None
    sample_rate: int = 16000
    chunk_duration: float = 0.1  # seconds


class ChatConfig(BaseModel):
    """Chat generation configuration."""
    base_interval: float = 4.0
    min_interval: float = 1.5
    max_interval: float = 15.0
    max_messages_per_generation: int = 3


class ContextConfig(BaseModel):
    """Context management configuration."""
    transcript_window_seconds: float = 180.0  # 3 minutes
    checkpoint_interval_minutes: int = 5
    max_checkpoints: int = 6


class ZoomConfig(BaseModel):
    """Zoom engine configuration."""
    max_zoom: float = 2.0
    min_zoom_duration: float = 0.5
    max_zoom_duration: float = 5.0
    rms_threshold: float = 0.15


class ServerConfig(BaseModel):
    """Server configuration."""
    host: str = "0.0.0.0"
    websocket_port: int = 8765
    http_port: int = 8080


class ApiConfig(BaseModel):
    """API configuration."""
    base_url: str = "http://localhost:3000/api"
    token: Optional[str] = None
    timeout: float = 30.0


class AiModelsConfig(BaseModel):
    """AI model name mappings."""
    strategy: str = "gemini-3-pro-preview"
    multimodal: str = "gemini-3-flash-preview"
    routine: str = "gemini-2.5-flash-lite"
    image_gen: str = "gemini-2.5-flash-image"


class AiFallbackModelsConfig(BaseModel):
    """Fallback model name mappings (OpenRouter)."""
    strategy: str = "anthropic/claude-4.6-opus"
    multimodal: str = "anthropic/claude-4.5-sonnet"
    routine: str = "google/gemini-2.5-flash-lite"


class AiConfig(BaseModel):
    """AI client configuration."""
    models: AiModelsConfig = Field(default_factory=AiModelsConfig)
    fallback_models: AiFallbackModelsConfig = Field(default_factory=AiFallbackModelsConfig)


class Config(BaseSettings):
    """
    Main application configuration.
    
    Configuration is loaded from (in order of priority):
    1. Environment variables (prefixed with LRE_)
    2. config.yaml in current directory
    3. config.defaults.yaml
    4. Default values
    """
    
    workspace: WorkspaceConfig = Field(default_factory=WorkspaceConfig)
    whisper: WhisperConfig = Field(default_factory=WhisperConfig)
    audio: AudioConfig = Field(default_factory=AudioConfig)
    chat: ChatConfig = Field(default_factory=ChatConfig)
    context: ContextConfig = Field(default_factory=ContextConfig)
    zoom: ZoomConfig = Field(default_factory=ZoomConfig)
    server: ServerConfig = Field(default_factory=ServerConfig)
    api: ApiConfig = Field(default_factory=ApiConfig)
    ai: AiConfig = Field(default_factory=AiConfig)
    
    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_file: Optional[str] = None
    
    # Debug/Mock
    mock_api: bool = True
    
    # Paths
    prompts_dir: str = "prompts/v1"
    
    model_config = SettingsConfigDict(
        env_prefix="LRE_",
        env_nested_delimiter="__",
        case_sensitive=False,
        extra="ignore"
    )


def load_config(config_path: Optional[str] = None) -> Config:
    """
    Load configuration from YAML file(s) and environment.
    
    Args:
        config_path: Optional path to config file. If not provided,
                    looks for config.yaml, then config.defaults.yaml.
    """
    import yaml
    
    # Find config file
    if config_path:
        paths = [Path(config_path)]
    else:
        paths = [
            Path("config.yaml"),
            Path("config.defaults.yaml"),
        ]
    
    config_data = {}
    
    for path in paths:
        if path.exists():
            log.info(f"Loading config from {path}")
            with open(path) as f:
                config_data = yaml.safe_load(f) or {}
            break
    
    # Create config with YAML data as defaults
    return Config(**config_data)


def setup_logging(config: Config) -> None:
    """Set up logging based on configuration."""
    log_format = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    
    handlers = [logging.StreamHandler()]
    
    if config.log_file:
        handlers.append(logging.FileHandler(config.log_file))
    
    logging.basicConfig(
        level=getattr(logging, config.log_level),
        format=log_format,
        handlers=handlers
    )
    
    log.info(f"Logging initialized at {config.log_level} level")
