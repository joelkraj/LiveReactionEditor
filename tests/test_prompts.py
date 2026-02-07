"""
Tests for PromptTemplate.
"""

import pytest
from core.chat.prompts import PromptTemplate, ChatContext


class TestChatContext:
    """Tests for ChatContext dataclass."""
    
    def test_create_context(self):
        """Test creating a context."""
        context = ChatContext(
            mic_transcript="Hello world",
            intensity="high"
        )
        assert context.mic_transcript == "Hello world"
        
    def test_to_dict(self):
        """Test context serialization."""
        context = ChatContext(mic_transcript="Test")
        d = context.to_dict()
        
        assert "mic_transcript" in d
        assert d["mic_transcript"] == "Test"


class TestPromptTemplateBasic:
    """Basic template tests."""
    
    def test_init(self):
        """Test template initialization."""
        template = PromptTemplate()
        assert template is not None
        
    def test_has_default_templates(self):
        """Test default templates are loaded."""
        template = PromptTemplate()
        
        assert template.get_template("chat") != ""
        assert template.get_template("checkpoint") != ""


class TestBuildChatPrompt:
    """Tests for building chat prompts."""
    
    def test_build_chat_prompt(self):
        """Test building chat prompt."""
        template = PromptTemplate()
        context = ChatContext(
            mic_transcript="Wow that was crazy",
            desktop_transcript="Video audio here",
            intensity="high",
            pacing_mode="burst"
        )
        
        prompt = template.build_chat_prompt(context)
        
        assert "Wow that was crazy" in prompt
        assert "Video audio here" in prompt
        assert "high" in prompt
        
    def test_build_prompt_empty_context(self):
        """Test building prompt with empty context."""
        template = PromptTemplate()
        context = ChatContext()
        
        prompt = template.build_chat_prompt(context)
        
        # Should still produce valid prompt
        assert "chat messages" in prompt.lower()


class TestBuildCheckpointPrompt:
    """Tests for checkpoint prompt building."""
    
    def test_build_checkpoint_prompt(self):
        """Test building checkpoint prompt."""
        template = PromptTemplate()
        
        prompt = template.build_checkpoint_prompt("Some transcript here")
        
        assert "Some transcript here" in prompt
        assert "summary" in prompt.lower() or "summarize" in prompt.lower()


class TestSubstitution:
    """Tests for variable substitution."""
    
    def test_substitution(self):
        """Test variable substitution."""
        template = PromptTemplate()
        
        result = template._substitute(
            "Hello {name}, you are {role}",
            {"name": "Alice", "role": "admin"}
        )
        
        assert result == "Hello Alice, you are admin"
        
    def test_substitution_missing_var(self):
        """Test substitution with missing variable."""
        template = PromptTemplate()
        
        result = template._substitute(
            "Hello {name}",
            {"other": "value"}
        )
        
        # Missing var should remain as placeholder
        assert "{name}" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
