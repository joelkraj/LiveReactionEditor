"""
Vision processing module for webcam region detection.
"""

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

__all__ = [
    "WebcamDetector",
    "detect_webcam_region",
    "DetectionCandidate",
    "MotionValidator",
    "validate_webcam_region",
    "MotionValidationResult",
]
