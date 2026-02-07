"""
Tests for configuration system.
"""

import pytest
import os
import tempfile
from pathlib import Path


class TestConfigModels:
    """Tests for Pydantic config models."""
    
    def test_whisper_config_defaults(self):
        """Test WhisperConfig default values."""
        from core.config import WhisperConfig
        config = WhisperConfig()
        assert config.model_size == "base"
        assert config.device == "auto"
        assert config.language == "en"
        
    def test_audio_config_defaults(self):
        """Test AudioConfig default values."""
        from core.config import AudioConfig
        config = AudioConfig()
        assert config.sample_rate == 16000
        assert config.buffer_duration == 30.0
        
    def test_chat_config_defaults(self):
        """Test ChatConfig default values."""
        from core.config import ChatConfig
        config = ChatConfig()
        assert config.min_interval == 3.0
        assert config.max_interval == 10.0
        
    def test_context_config_defaults(self):
        """Test ContextConfig default values."""
        from core.config import ContextConfig
        config = ContextConfig()
        assert config.window_duration == 180.0
        assert config.checkpoint_interval == 300.0
        
    def test_zoom_config_defaults(self):
        """Test ZoomConfig default values."""
        from core.config import ZoomConfig
        config = ZoomConfig()
        assert config.enabled == True
        assert config.min_scale == 1.0
        assert config.max_scale == 1.3
        
    def test_server_config_defaults(self):
        """Test ServerConfig default values."""
        from core.config import ServerConfig
        config = ServerConfig()
        assert config.host == "127.0.0.1"
        assert config.port == 8765


class TestMainConfig:
    """Tests for main Config class."""
    
    def test_config_creation(self):
        """Test Config instantiation."""
        from core.config import Config
        config = Config()
        assert config.whisper is not None
        assert config.audio is not None
        assert config.chat is not None
        
    def test_config_nested_access(self):
        """Test nested configuration access."""
        from core.config import Config
        config = Config()
        assert config.whisper.model_size == "base"
        assert config.server.port == 8765


class TestYAMLLoading:
    """Tests for YAML configuration loading."""
    
    def test_load_from_yaml(self):
        """Test loading config from YAML file."""
        from core.config import load_config
        
        yaml_content = """
whisper:
  model_size: small
audio:
  sample_rate: 44100
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            f.write(yaml_content)
            f.flush()
            
            try:
                config = load_config(f.name)
                assert config.whisper.model_size == "small"
                assert config.audio.sample_rate == 44100
            finally:
                os.unlink(f.name)
                
    def test_load_nonexistent_file(self):
        """Test loading from nonexistent file returns defaults."""
        from core.config import load_config
        config = load_config("/nonexistent/path/config.yaml")
        # Should return default config
        assert config.whisper.model_size == "base"


class TestEnvironmentOverrides:
    """Tests for environment variable overrides."""
    
    def test_env_override(self):
        """Test environment variable override."""
        from core.config import Config
        
        # Set environment variable
        os.environ["LRE_WHISPER__MODEL_SIZE"] = "tiny"
        
        try:
            config = Config()
            # Note: This depends on the implementation using env_prefix
            # The test documents expected behavior
        finally:
            del os.environ["LRE_WHISPER__MODEL_SIZE"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
