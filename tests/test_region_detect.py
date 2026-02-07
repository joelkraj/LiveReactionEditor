"""
Tests for vision detection modules.
"""

import pytest
import numpy as np
from pathlib import Path
from unittest.mock import patch, MagicMock, PropertyMock

# These tests will be skipped if OpenCV is not available
pytest.importorskip("cv2")

from core.vision.region_detect import (
    WebcamDetector,
    detect_webcam_region,
    DetectionCandidate,
)
from core.vision.motion_validate import (
    MotionValidator,
    validate_webcam_region,
    MotionValidationResult,
)
from core.video.types import DetectionResult


class TestDetectionCandidate:
    """Tests for DetectionCandidate dataclass."""
    
    def test_bbox_property(self):
        """Test bounding box calculation."""
        candidate = DetectionCandidate(
            center_x=100,
            center_y=100,
            width=50,
            height=60,
        )
        
        x, y, w, h = candidate.bbox
        assert x == 75  # 100 - 50/2
        assert y == 70  # 100 - 60/2
        assert w == 50
        assert h == 60
    
    def test_persistence_ratio(self):
        """Test persistence ratio calculation."""
        candidate = DetectionCandidate(
            center_x=100,
            center_y=100,
            width=50,
            height=50,
            detection_count=15,
            total_frames=20
        )
        
        assert candidate.persistence_ratio == 0.75
    
    def test_persistence_ratio_zero_frames(self):
        """Test persistence ratio with zero frames."""
        candidate = DetectionCandidate(
            center_x=100,
            center_y=100,
            width=50,
            height=50,
            detection_count=0,
            total_frames=0
        )
        
        assert candidate.persistence_ratio == 0.0


class TestWebcamDetector:
    """Tests for WebcamDetector class."""
    
    def test_init(self):
        """Test detector initialization."""
        detector = WebcamDetector(sample_count=10)
        
        assert detector.sample_count == 10
        assert detector.min_persistence == 0.5
    
    def test_detect_file_not_found(self):
        """Test with non-existent file."""
        detector = WebcamDetector()
        
        with pytest.raises(FileNotFoundError):
            detector.detect("/nonexistent/path.mp4")
    
    def test_score_candidate_corner(self):
        """Test that corner candidates score higher."""
        detector = WebcamDetector()
        
        # Top-left corner candidate
        corner = DetectionCandidate(
            center_x=50,
            center_y=50,
            width=100,
            height=100,
            detection_count=15,
            total_frames=20
        )
        
        # Center candidate
        center = DetectionCandidate(
            center_x=960,
            center_y=540,
            width=100,
            height=100,
            detection_count=15,
            total_frames=20
        )
        
        corner_score = detector._score_candidate(corner, 1920, 1080)
        center_score = detector._score_candidate(center, 1920, 1080)
        
        # Corner should score higher
        assert corner_score > center_score
    
    def test_cluster_detections_empty(self):
        """Test clustering with no detections."""
        detector = WebcamDetector()
        
        result = detector._cluster_detections([], 1920, 1080)
        
        assert result == []
    
    def test_cluster_detections_single(self):
        """Test clustering with single detection."""
        detector = WebcamDetector()
        
        detections = [{
            'frame': 0,
            'bbox': (100, 100, 50, 50),
            'center': (125, 125)
        }]
        
        result = detector._cluster_detections(detections, 1920, 1080)
        
        assert len(result) == 1
        assert result[0].detection_count == 1
    
    def test_cluster_detections_nearby(self):
        """Test that nearby detections are clustered together."""
        detector = WebcamDetector()
        
        # Two detections close together
        detections = [
            {'frame': 0, 'bbox': (100, 100, 50, 50), 'center': (125, 125)},
            {'frame': 1, 'bbox': (105, 105, 50, 50), 'center': (130, 130)},
        ]
        
        result = detector._cluster_detections(detections, 1920, 1080)
        
        # Should cluster into one
        assert len(result) == 1
        assert result[0].detection_count == 2
    
    def test_cluster_detections_distant(self):
        """Test that distant detections create separate clusters."""
        detector = WebcamDetector()
        
        # Two detections far apart
        detections = [
            {'frame': 0, 'bbox': (100, 100, 50, 50), 'center': (125, 125)},
            {'frame': 1, 'bbox': (1800, 950, 50, 50), 'center': (1825, 975)},
        ]
        
        result = detector._cluster_detections(detections, 1920, 1080)
        
        # Should create two clusters
        assert len(result) == 2


class TestMotionValidator:
    """Tests for MotionValidator class."""
    
    def test_init(self):
        """Test validator initialization."""
        validator = MotionValidator(
            sample_frames=5,
            min_motion=5.0,
            max_motion=50.0
        )
        
        assert validator.sample_frames == 5
        assert validator.min_motion == 5.0
        assert validator.max_motion == 50.0
    
    def test_validate_file_not_found(self):
        """Test with non-existent file."""
        validator = MotionValidator()
        
        with pytest.raises(FileNotFoundError):
            validator.validate("/nonexistent/path.mp4", (0, 0, 100, 100))
    
    def test_calculate_motion(self):
        """Test motion calculation between frames."""
        validator = MotionValidator()
        
        # Identical frames = no motion
        frame1 = np.ones((100, 100), dtype=np.uint8) * 128
        frame2 = np.ones((100, 100), dtype=np.uint8) * 128
        
        motion = validator._calculate_motion(frame1, frame2)
        assert motion == 0.0
        
        # Different frames = some motion
        frame2 = np.ones((100, 100), dtype=np.uint8) * 200
        motion = validator._calculate_motion(frame1, frame2)
        assert motion == 72.0  # 200 - 128
    
    def test_calculate_texture_flat(self):
        """Test texture calculation on flat image."""
        validator = MotionValidator()
        
        # Flat image = low texture
        flat = np.ones((100, 100), dtype=np.uint8) * 128
        texture = validator._calculate_texture(flat)
        
        assert texture < 1.0
    
    def test_calculate_texture_edges(self):
        """Test texture calculation on image with edges."""
        validator = MotionValidator()
        
        # Image with strong edges
        edges = np.zeros((100, 100), dtype=np.uint8)
        edges[50, :] = 255  # Horizontal line
        edges[:, 50] = 255  # Vertical line
        
        texture = validator._calculate_texture(edges)
        
        assert texture > 100.0  # Should have significant texture


class TestMotionValidationResult:
    """Tests for MotionValidationResult dataclass."""
    
    def test_create_valid_result(self):
        """Test creating a valid result."""
        result = MotionValidationResult(
            is_valid=True,
            avg_motion=15.0,
            texture_score=25.0,
            reason="Valid webcam region"
        )
        
        assert result.is_valid is True
        assert result.avg_motion == 15.0
    
    def test_create_invalid_result(self):
        """Test creating an invalid result."""
        result = MotionValidationResult(
            is_valid=False,
            avg_motion=1.0,
            texture_score=5.0,
            reason="Too little motion"
        )
        
        assert result.is_valid is False


class TestDetectionResult:
    """Tests for DetectionResult dataclass."""
    
    def test_is_valid_with_region(self):
        """Test is_valid with valid region."""
        result = DetectionResult(
            region=(100, 100, 200, 150),
            confidence=0.8,
            detection_count=16,
            total_frames=20
        )
        
        assert result.is_valid is True
    
    def test_is_valid_low_confidence(self):
        """Test is_valid with low confidence."""
        result = DetectionResult(
            region=(100, 100, 200, 150),
            confidence=0.3,
            detection_count=6,
            total_frames=20
        )
        
        assert result.is_valid is False
    
    def test_is_valid_no_region(self):
        """Test is_valid with no region."""
        result = DetectionResult(
            region=None,
            confidence=0.0
        )
        
        assert result.is_valid is False
