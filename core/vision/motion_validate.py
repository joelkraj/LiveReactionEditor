"""
Motion validation for webcam region candidates.

Validates that candidate regions have characteristics of a live webcam
(motion, texture) rather than static UI elements or overlays.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple
import numpy as np

try:
    import cv2
    HAS_OPENCV = True
except ImportError:
    HAS_OPENCV = False
    cv2 = None

log = logging.getLogger(__name__)


@dataclass
class MotionValidationResult:
    """Result of motion validation for a region."""
    is_valid: bool
    avg_motion: float
    texture_score: float
    reason: str = ""


class MotionValidator:
    """
    Validates webcam regions by checking for motion and texture.
    
    A valid webcam region should have:
    - Some motion (person moving/breathing)
    - Texture/edges (not blank or solid color)
    - Not extreme motion (that might be video content)
    
    Usage:
        validator = MotionValidator()
        result = validator.validate(video_path, (x, y, w, h))
        
        if result.is_valid:
            print("Region confirmed as webcam")
    """
    
    def __init__(
        self,
        sample_frames: int = 10,
        min_motion: float = 3.0,
        max_motion: float = 60.0,
        min_texture: float = 10.0,
    ):
        """
        Initialize the motion validator.
        
        Args:
            sample_frames: Number of consecutive frames to sample
            min_motion: Minimum average motion to be valid (too low = static)
            max_motion: Maximum average motion to be valid (too high = video content)
            min_texture: Minimum texture score (edge density)
        """
        if not HAS_OPENCV:
            raise ImportError("OpenCV is required for motion validation")
        
        self.sample_frames = sample_frames
        self.min_motion = min_motion
        self.max_motion = max_motion
        self.min_texture = min_texture
    
    def validate(
        self,
        video_path: str | Path,
        region: Tuple[int, int, int, int],
        sample_position: float = 0.25,
    ) -> MotionValidationResult:
        """
        Validate a region for webcam characteristics.
        
        Args:
            video_path: Path to video file
            region: (x, y, w, h) bounding box
            sample_position: Where in video to sample (0-1, default 25%)
            
        Returns:
            MotionValidationResult with validation status
        """
        video_path = Path(video_path)
        
        if not video_path.exists():
            raise FileNotFoundError(f"Video not found: {video_path}")
        
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise ValueError(f"Could not open video: {video_path}")
        
        try:
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            start_frame = int(total_frames * sample_position)
            
            cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
            
            x, y, w, h = region
            
            motion_scores = []
            texture_scores = []
            prev_roi = None
            
            for i in range(self.sample_frames):
                ret, frame = cap.read()
                if not ret:
                    break
                
                # Extract ROI
                roi = self._extract_roi(frame, x, y, w, h)
                if roi is None:
                    continue
                
                # Calculate texture
                texture = self._calculate_texture(roi)
                texture_scores.append(texture)
                
                # Calculate motion (frame difference)
                if prev_roi is not None:
                    motion = self._calculate_motion(prev_roi, roi)
                    motion_scores.append(motion)
                
                prev_roi = roi.copy()
            
            if not motion_scores:
                return MotionValidationResult(
                    is_valid=False,
                    avg_motion=0.0,
                    texture_score=0.0,
                    reason="Could not sample frames"
                )
            
            avg_motion = float(np.mean(motion_scores))
            avg_texture = float(np.mean(texture_scores))
            
            # Validation logic
            if avg_motion < self.min_motion:
                return MotionValidationResult(
                    is_valid=False,
                    avg_motion=avg_motion,
                    texture_score=avg_texture,
                    reason=f"Too little motion ({avg_motion:.1f} < {self.min_motion})"
                )
            
            if avg_motion > self.max_motion:
                return MotionValidationResult(
                    is_valid=False,
                    avg_motion=avg_motion,
                    texture_score=avg_texture,
                    reason=f"Too much motion ({avg_motion:.1f} > {self.max_motion})"
                )
            
            if avg_texture < self.min_texture:
                return MotionValidationResult(
                    is_valid=False,
                    avg_motion=avg_motion,
                    texture_score=avg_texture,
                    reason=f"Low texture ({avg_texture:.1f} < {self.min_texture})"
                )
            
            return MotionValidationResult(
                is_valid=True,
                avg_motion=avg_motion,
                texture_score=avg_texture,
                reason="Valid webcam region"
            )
            
        finally:
            cap.release()
    
    def _extract_roi(
        self,
        frame: np.ndarray,
        x: int, y: int, w: int, h: int
    ) -> Optional[np.ndarray]:
        """Extract region of interest from frame."""
        frame_h, frame_w = frame.shape[:2]
        
        # Clamp to frame bounds
        x = max(0, min(x, frame_w - 1))
        y = max(0, min(y, frame_h - 1))
        x2 = min(x + w, frame_w)
        y2 = min(y + h, frame_h)
        
        if x2 <= x or y2 <= y:
            return None
        
        roi = frame[y:y2, x:x2]
        
        # Convert to grayscale for analysis
        if len(roi.shape) == 3:
            roi = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        
        return roi
    
    def _calculate_motion(
        self,
        prev_frame: np.ndarray,
        curr_frame: np.ndarray
    ) -> float:
        """Calculate motion between two frames as mean absolute difference."""
        if prev_frame.shape != curr_frame.shape:
            return 0.0
        
        diff = cv2.absdiff(prev_frame, curr_frame)
        return float(np.mean(diff))
    
    def _calculate_texture(self, roi: np.ndarray) -> float:
        """Calculate texture score based on edge density."""
        # Use Laplacian for edge detection
        laplacian = cv2.Laplacian(roi, cv2.CV_64F)
        return float(np.var(laplacian))


def validate_webcam_region(
    video_path: str | Path,
    region: Tuple[int, int, int, int],
) -> MotionValidationResult:
    """
    Convenience function to validate a webcam region.
    
    Args:
        video_path: Path to video file
        region: (x, y, w, h) bounding box
        
    Returns:
        MotionValidationResult
    """
    validator = MotionValidator()
    return validator.validate(video_path, region)
