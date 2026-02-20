
import unittest
from unittest.mock import MagicMock, patch, ANY
import os
import json
from pathlib import Path

# Create a dummy workspace for testing
WORKSPACE = os.path.join(os.getcwd(), "tests", "mock_workspace")
VIDEO_PATH = os.path.join(WORKSPACE, "test_video.mp4")

class TestShortsPipeline(unittest.TestCase):
    def setUp(self):
        # Setup mock DB and workspace
        os.makedirs(WORKSPACE, exist_ok=True)
        # Create dummy video file
        with open(VIDEO_PATH, "w") as f:
            f.write("dummy video content")

    def tearDown(self):
        # Cleanup
        if os.path.exists(VIDEO_PATH):
            os.remove(VIDEO_PATH)
        if os.path.exists(WORKSPACE):
            import shutil
            shutil.rmtree(WORKSPACE, ignore_errors=True)

    @patch("core.shorts_factory.factory_api._get_db")
    @patch("core.shorts_factory.ingest.validate_session_input")
    @patch("core.shorts_factory.audio_detector.extract_rms_timeline")
    @patch("core.shorts_factory.clip_detector.detect_clips")
    @patch("core.video.shorts_vision.run_vision_pass")
    @patch("core.shorts_factory.compositor.export_clips_batch")
    def test_pipeline_flow(self, mock_export, mock_vision, mock_detect, mock_rms, mock_validate, mock_get_db):
        
        # 1. Setup Mocks
        mock_validate.return_value = (True, "", {"duration": 60.0, "fps": 30})
        mock_rms.return_value = [0.1] * 100
        
        # Mock clips returned by detector
        mock_clips = [
            {"id": "clip_1", "clip_start": 10.0, "clip_end": 20.0, "segments": []},
            {"id": "clip_2", "clip_start": 30.0, "clip_end": 40.0, "segments": []}
        ]
        mock_detect.return_value = mock_clips
        
        # Mock DB
        mock_db = MagicMock()
        mock_get_db.return_value = mock_db
        mock_db.create_session.return_value = "session_123"
        mock_db.get_session.return_value = {"id": "session_123", "file_path": VIDEO_PATH}
        mock_db.get_clips.return_value = mock_clips
        mock_db.get_clips_by_ids.return_value = mock_clips

        # Import commands
        # Note: factory_api must be imported AFTER patches are active or we rely on patch handling imports?
        # patch decoration handles it if we import inside test or if function calls import.
        # But cmd_* functions do local imports.
        
        from core.shorts_factory.factory_api import cmd_analyze_session, cmd_refine_session, cmd_export_clips

        # 2. Test Analyze Session
        print("\n--- Testing Analyze Session ---")
        cmd_analyze_session(WORKSPACE, VIDEO_PATH)
        
        mock_validate.assert_called_once()
        mock_detect.assert_called_once()
        mock_db.create_session.assert_called()
        mock_db.add_clips.assert_called_with("session_123", mock_clips)
        
        # 3. Test Refine Session (Vision Pass)
        print("\n--- Testing Refine Session ---")
        
        # Mock vision response
        mock_vision_results = [
            {
                "candidate_index": 0,
                "desktop_crop": {"x": 0.1, "y": 0.0, "w": 0.5, "h": 0.8},
                "crop_reasoning": "Test reasoning"
            }
        ]
        mock_vision.return_value = mock_vision_results
        
        # Update mock clips to reflect what happens after DB update/fetch
        # We manually simulate the DB update and retrieval
        refined_clips = [c.copy() for c in mock_clips]
        refined_clips[0]["desktop_crop"] = mock_vision_results[0]["desktop_crop"]
        
        def get_clips_side_effect(sid):
            # Return original clips first (for refine), then refined (for next check if any)
            # Actually cmd_refine_session calls get_clips once at start.
            # Then it calls update_clip.
            # We want verification.
            return mock_clips
        
        mock_db.get_clips.side_effect = [mock_clips, refined_clips]
        
        cmd_refine_session(WORKSPACE, "session_123")
        
        mock_vision.assert_called_once()
        mock_db.update_clip.assert_called() 
        
        # 4. Test Export Clips
        print("\n--- Testing Export Clips ---")
        
        # Mock export results
        mock_export.return_value = [
            {"clip_id": "clip_1", "output_path": "out/clip1.mp4", "success": True},
            {"clip_id": "clip_2", "output_path": "out/clip2.mp4", "success": True}
        ]
        
        # Update mock DB to return refined clips
        mock_db.get_clips_by_ids.return_value = refined_clips
        
        cmd_export_clips(WORKSPACE, "session_123", ["clip_1", "clip_2"])
        
        mock_export.assert_called_once()
        # Verify call args
        args, kwargs = mock_export.call_args
        passed_clips = kwargs["clips"]
        self.assertEqual(len(passed_clips), 2)
        # Check that clip_1 has desktop_crop
        self.assertIn("desktop_crop", passed_clips[0])
        self.assertEqual(passed_clips[0]["desktop_crop"], mock_vision_results[0]["desktop_crop"])

        print("\n--- Verification Complete: Pipeline logic holds ---")

if __name__ == "__main__":
    unittest.main()
