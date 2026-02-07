"""
Webcam region detection using OpenCV DNN face detector.

Uses multi-frame sampling + clustering to find persistent webcam regions
and distinguish them from faces appearing in watched content.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple
import numpy as np

try:
    import cv2
    HAS_OPENCV = True
except ImportError:
    HAS_OPENCV = False
    cv2 = None

from core.video.types import DetectionResult

log = logging.getLogger(__name__)


# DNN model files (bundled with OpenCV or downloaded separately)
DNN_MODEL_FILE = "res10_300x300_ssd_iter_140000.caffemodel"
DNN_CONFIG_FILE = "deploy.prototxt"


@dataclass
class DetectionCandidate:
    """A candidate webcam region from clustering face detections."""
    center_x: float
    center_y: float
    width: float
    height: float
    detection_count: int = 0
    total_frames: int = 0
    score: float = 0.0
    
    @property
    def bbox(self) -> Tuple[int, int, int, int]:
        """Return (x, y, w, h) bounding box."""
        x = int(self.center_x - self.width / 2)
        y = int(self.center_y - self.height / 2)
        return (x, y, int(self.width), int(self.height))
    
    @property
    def persistence_ratio(self) -> float:
        """How often this region was detected (0-1)."""
        if self.total_frames == 0:
            return 0.0
        return self.detection_count / self.total_frames


class WebcamDetector:
    """
    Detects webcam region in reaction videos using multi-frame face detection.
    
    Uses OpenCV DNN (ResNet SSD) face detector which is more robust than
    Haar cascades. Samples multiple frames across the video, clusters
    face detections, and identifies persistent regions as webcam candidates.
    
    Usage:
        detector = WebcamDetector()
        result = detector.detect("video.mp4")
        
        if result.is_valid:
            x, y, w, h = result.region
            print(f"Webcam found at ({x}, {y}) with size {w}x{h}")
    """
    
    def __init__(
        self,
        sample_count: int = 20,
        min_persistence: float = 0.5,
        confidence_threshold: float = 0.5,
        models_dir: Optional[str] = None,
    ):
        """
        Initialize the webcam detector.
        
        Args:
            sample_count: Number of frames to sample across video
            min_persistence: Minimum fraction of frames where face must appear
            confidence_threshold: DNN confidence threshold for face detection
            models_dir: Directory containing DNN model files (optional)
        """
        if not HAS_OPENCV:
            raise ImportError("OpenCV is required for webcam detection. Install with: pip install opencv-python")
        
        self.sample_count = sample_count
        self.min_persistence = min_persistence
        self.confidence_threshold = confidence_threshold
        self.models_dir = Path(models_dir) if models_dir else None
        
        # Will be loaded on first use
        self._net = None
    
    def _load_dnn_model(self) -> bool:
        """Load the DNN face detection model."""
        if self._net is not None:
            return True
        
        # Try to find model files
        search_paths = []
        
        if self.models_dir:
            search_paths.append(self.models_dir)
        
        # Check common locations
        search_paths.extend([
            Path(__file__).parent / "models",
            Path.cwd() / "models",
            Path.home() / ".cache/opencv_models",
        ])
        
        for base_path in search_paths:
            model_path = base_path / DNN_MODEL_FILE
            config_path = base_path / DNN_CONFIG_FILE
            
            if model_path.exists() and config_path.exists():
                try:
                    self._net = cv2.dnn.readNetFromCaffe(
                        str(config_path),
                        str(model_path)
                    )
                    log.info(f"Loaded DNN model from {base_path}")
                    return True
                except cv2.error as e:
                    log.warning(f"Failed to load model from {base_path}: {e}")
        
        log.warning(
            "DNN model files not found. Falling back to Haar cascade. "
            f"Searched: {[str(p) for p in search_paths]}"
        )
        return False
    
    def detect(self, video_path: str | Path) -> DetectionResult:
        """
        Detect webcam region in a video file.
        
        Args:
            video_path: Path to video file
            
        Returns:
            DetectionResult with detected region and confidence
        """
        video_path = Path(video_path)
        
        if not video_path.exists():
            raise FileNotFoundError(f"Video not found: {video_path}")
        
        # Open video
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise ValueError(f"Could not open video: {video_path}")
        
        try:
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            
            if total_frames == 0:
                return DetectionResult(confidence=0.0)
            
            log.info(f"Detecting webcam in {video_path.name} ({total_frames} frames)")
            
            # Load DNN model
            use_dnn = self._load_dnn_model()
            
            # Sample frames and detect faces
            all_detections = []
            
            for i in range(self.sample_count):
                frame_pos = int(i * total_frames / self.sample_count)
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_pos)
                
                ret, frame = cap.read()
                if not ret:
                    continue
                
                # Detect faces in frame
                if use_dnn:
                    faces = self._detect_faces_dnn(frame)
                else:
                    faces = self._detect_faces_haar(frame)
                
                for bbox in faces:
                    x, y, w, h = bbox
                    all_detections.append({
                        'frame': i,
                        'bbox': bbox,
                        'center': (x + w/2, y + h/2)
                    })
            
            if not all_detections:
                log.info("No faces detected in any sampled frames")
                return DetectionResult(
                    confidence=0.0,
                    detection_count=0,
                    total_frames=self.sample_count
                )
            
            # Cluster detections by spatial proximity
            candidates = self._cluster_detections(
                all_detections,
                frame_width,
                frame_height
            )
            
            # Filter by persistence
            persistent = [
                c for c in candidates
                if c.persistence_ratio >= self.min_persistence
            ]
            
            if not persistent:
                log.info("No persistent face regions found")
                return DetectionResult(
                    confidence=0.2,
                    detection_count=len(all_detections),
                    total_frames=self.sample_count
                )
            
            # Score candidates
            for candidate in persistent:
                candidate.score = self._score_candidate(
                    candidate, frame_width, frame_height
                )
            
            # Select best candidate
            best = max(persistent, key=lambda c: c.score)
            
            log.info(
                f"Webcam detected: {best.bbox}, "
                f"confidence={best.persistence_ratio:.2f}, "
                f"score={best.score:.1f}"
            )
            
            return DetectionResult(
                region=best.bbox,
                confidence=best.persistence_ratio,
                detection_count=best.detection_count,
                total_frames=self.sample_count
            )
            
        finally:
            cap.release()
    
    def _detect_faces_dnn(self, frame: np.ndarray) -> List[Tuple[int, int, int, int]]:
        """Detect faces using OpenCV DNN model."""
        if self._net is None:
            return []
        
        h, w = frame.shape[:2]
        
        # Create blob
        blob = cv2.dnn.blobFromImage(
            frame, 1.0, (300, 300),
            (104.0, 177.0, 123.0)
        )
        
        self._net.setInput(blob)
        detections = self._net.forward()
        
        faces = []
        for i in range(detections.shape[2]):
            confidence = detections[0, 0, i, 2]
            
            if confidence > self.confidence_threshold:
                box = detections[0, 0, i, 3:7] * np.array([w, h, w, h])
                x1, y1, x2, y2 = box.astype(int)
                faces.append((x1, y1, x2 - x1, y2 - y1))
        
        return faces
    
    def _detect_faces_haar(self, frame: np.ndarray) -> List[Tuple[int, int, int, int]]:
        """Fallback face detection using Haar cascades."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Load Haar cascade (bundled with OpenCV)
        cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        )
        
        faces = cascade.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(50, 50)
        )
        
        return [tuple(f) for f in faces]
    
    def _cluster_detections(
        self,
        detections: List[dict],
        frame_width: int,
        frame_height: int
    ) -> List[DetectionCandidate]:
        """Cluster face detections by spatial proximity."""
        if not detections:
            return []
        
        # Simple clustering: group detections within threshold distance
        cluster_threshold = min(frame_width, frame_height) * 0.15
        
        clusters = []
        
        for det in detections:
            cx, cy = det['center']
            bbox = det['bbox']
            
            # Find closest existing cluster
            best_cluster = None
            best_dist = float('inf')
            
            for cluster in clusters:
                dist = math.sqrt(
                    (cx - cluster.center_x) ** 2 +
                    (cy - cluster.center_y) ** 2
                )
                if dist < best_dist:
                    best_dist = dist
                    best_cluster = cluster
            
            if best_cluster and best_dist < cluster_threshold:
                # Update cluster with rolling average
                n = best_cluster.detection_count
                best_cluster.center_x = (best_cluster.center_x * n + cx) / (n + 1)
                best_cluster.center_y = (best_cluster.center_y * n + cy) / (n + 1)
                best_cluster.width = (best_cluster.width * n + bbox[2]) / (n + 1)
                best_cluster.height = (best_cluster.height * n + bbox[3]) / (n + 1)
                best_cluster.detection_count += 1
            else:
                # Create new cluster
                clusters.append(DetectionCandidate(
                    center_x=cx,
                    center_y=cy,
                    width=bbox[2],
                    height=bbox[3],
                    detection_count=1,
                    total_frames=self.sample_count
                ))
        
        return clusters
    
    def _score_candidate(
        self,
        candidate: DetectionCandidate,
        frame_width: int,
        frame_height: int
    ) -> float:
        """
        Score a webcam candidate based on various factors.
        
        Higher score = more likely to be the webcam.
        """
        score = 0.0
        cx, cy = candidate.center_x, candidate.center_y
        
        # Corner proximity (webcams typically in corners) - up to 30 points
        corners = [
            (0, 0),
            (frame_width, 0),
            (0, frame_height),
            (frame_width, frame_height)
        ]
        max_diagonal = math.sqrt(frame_width**2 + frame_height**2)
        
        min_corner_dist = min(
            math.sqrt((cx - cx_)**2 + (cy - cy_)**2)
            for cx_, cy_ in corners
        )
        corner_score = (1 - min_corner_dist / max_diagonal) * 30
        score += corner_score
        
        # Persistence score - up to 40 points
        persistence_score = candidate.persistence_ratio * 40
        score += persistence_score
        
        # Size reasonableness (webcams are usually 10-40% of frame) - up to 20 points
        area_ratio = (candidate.width * candidate.height) / (frame_width * frame_height)
        if 0.05 <= area_ratio <= 0.35:
            size_score = 20
        elif area_ratio < 0.05:
            size_score = area_ratio / 0.05 * 20
        else:
            size_score = max(0, 20 - (area_ratio - 0.35) * 40)
        score += size_score
        
        # Aspect ratio (faces are roughly 3:4) - up to 10 points
        aspect = candidate.width / candidate.height if candidate.height > 0 else 1
        ideal_aspect = 0.75
        aspect_score = max(0, 10 - abs(aspect - ideal_aspect) * 20)
        score += aspect_score
        
        return score


def detect_webcam_region(
    video_path: str | Path,
    sample_count: int = 20,
) -> DetectionResult:
    """
    Convenience function to detect webcam region.
    
    Args:
        video_path: Path to video file
        sample_count: Number of frames to sample
        
    Returns:
        DetectionResult with detected region
    """
    detector = WebcamDetector(sample_count=sample_count)
    return detector.detect(video_path)
