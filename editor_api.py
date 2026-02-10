import argparse
import json
import sys
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
log = logging.getLogger(__name__)

try:
    from core.video.loader import VideoLoader
except ImportError as e:
    log.error(f"Failed to import VideoLoader: {e}")
    VideoLoader = None

try:
    from core.video.editor_engine import analyze as engine_analyze, AnalysisConfig
except ImportError as e:
    log.error(f"Failed to import editor_engine: {e}")
    engine_analyze = None
    AnalysisConfig = None

try:
    from core.video.exporter import export as exporter_export
except ImportError as e:
    log.error(f"Failed to import exporter: {e}")
    exporter_export = None

try:
    from core.video.shorts_engine import analyze_shorts as shorts_analyze
except ImportError as e:
    log.error(f"Failed to import shorts_engine: {e}")
    shorts_analyze = None

try:
    from core.video.shorts_exporter import export_short as shorts_export_fn
except ImportError as e:
    log.error(f"Failed to import shorts_exporter: {e}")
    shorts_export_fn = None

import cv2
import base64


def _get_frame_base64(video_path: str, timestamp: float = 0.0) -> str:
    """Extract a frame at timestamp and convert to base64."""
    try:
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return ""
        if timestamp > 0:
            fps = cap.get(cv2.CAP_PROP_FPS)
            frame_num = int(timestamp * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
        ret, frame = cap.read()
        cap.release()
        if not ret:
            return ""
        h, w = frame.shape[:2]
        if w > 800:
            scale = 800 / w
            new_dim = (800, int(h * scale))
            frame = cv2.resize(frame, new_dim)
        _, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        return base64.b64encode(buffer).decode('utf-8')
    except Exception as e:
        log.error(f"Error extracting frame: {e}")
        return ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", nargs="?")
    parser.add_argument("--video", "-v")
    parser.add_argument("--output", "-o")
    parser.add_argument("--timestamp", "-t", type=float, default=0.0)
    parser.add_argument("--mic-track", type=int, default=0)
    parser.add_argument("--desktop-track", type=int, default=-1)
    parser.add_argument("--webcam-regions", help="Current regions JSON")
    parser.add_argument("--new-region", help="New region JSON")
    parser.add_argument("--region-id", help="Region ID to delete")

    # Analyze args
    parser.add_argument("--silence-threshold-db", type=float, default=-40.0)
    parser.add_argument("--min-silence-duration", type=float, default=1.5)
    parser.add_argument("--max-zoom", type=float, default=2.5)
    parser.add_argument("--zoom-speed", default="medium")
    parser.add_argument("--use-whisper", action="store_true", default=False)
    parser.add_argument("--whisper-model-size", default="base")

    # Export args
    parser.add_argument("--data-file", help="JSON file with segments + zoom_windows + params")

    # Shorts args
    parser.add_argument("--model-size", default="base", help="Whisper model size")
    parser.add_argument("--max-candidates", type=int, default=5)

    # Shorts export args
    parser.add_argument("--shorts-data-file", help="JSON file with short export data")

    args, unknown = parser.parse_known_args()

    if not args.command:
        print(json.dumps({"success": False, "error": "No command provided"}))
        return

    result = {"success": False, "error": f"Unknown command: {args.command}"}

    try:
        if args.command == "load_video":
            if VideoLoader:
                vid = VideoLoader().load(args.video)
                audio_tracks = []
                for t in vid.audio_tracks:
                    track_title = t.title
                    if not track_title:
                        lang = t.language if t.language and t.language.lower() != "und" else ""
                        if lang:
                            track_title = f"Track {t.index}: {lang}"
                        else:
                            track_title = f"Track {t.index}"
                    audio_tracks.append({
                        "index": t.index,
                        "title": track_title,
                        "name": track_title,
                        "channels": t.channels,
                    })
                result = {
                    "success": True,
                    "duration": vid.duration,
                    "fps": vid.fps,
                    "width": vid.width,
                    "height": vid.height,
                    "audio_tracks": audio_tracks,
                }
            else:
                result = {"success": False, "error": "VideoLoader import failed"}

        elif args.command == "analyze":
            if not engine_analyze or not AnalysisConfig:
                result = {"success": False, "error": "editor_engine import failed"}
            else:
                webcam_regions = []
                if args.webcam_regions:
                    try:
                        webcam_regions = json.loads(args.webcam_regions)
                    except Exception:
                        pass

                config = AnalysisConfig(
                    silence_threshold_db=args.silence_threshold_db,
                    min_silence_duration=args.min_silence_duration,
                    max_zoom=args.max_zoom,
                    zoom_speed=args.zoom_speed,
                    use_whisper=args.use_whisper,
                    whisper_model_size=args.whisper_model_size,
                )
                result = engine_analyze(
                    video_path=args.video,
                    mic_track=args.mic_track,
                    desktop_track=args.desktop_track,
                    webcam_regions=webcam_regions,
                    config=config,
                )

        elif args.command == "export":
            if not exporter_export:
                result = {"success": False, "error": "exporter import failed"}
            elif not args.data_file:
                result = {"success": False, "error": "No --data-file provided"}
            else:
                with open(args.data_file, "r") as f:
                    data = json.load(f)
                result = exporter_export(
                    video_path=data["video_path"],
                    output_path=data["output_path"],
                    segments=data["segments"],
                    zoom_windows=data["zoom_windows"],
                    webcam_regions=data.get("webcam_regions", []),
                    mic_track=data.get("mic_track", 0),
                    desktop_track=data.get("desktop_track", -1),
                    video_width=data.get("video_width", 1920),
                    video_height=data.get("video_height", 1080),
                )

        elif args.command == "preview_frame":
            img = _get_frame_base64(args.video, args.timestamp)
            result = {"success": True, "image_base64": img, "timestamp": args.timestamp}

        elif args.command == "add_webcam_region":
            regions = []
            if args.webcam_regions:
                try:
                    regions = json.loads(args.webcam_regions)
                except Exception:
                    pass

            duration = 1000.0
            if VideoLoader:
                try:
                    vid = VideoLoader().load(args.video)
                    duration = vid.duration
                except Exception:
                    pass

            if args.new_region:
                try:
                    new_r = json.loads(args.new_region)
                    new_r["id"] = f"region_{len(regions)}"
                    start_t = args.timestamp
                    for r in regions:
                        if r.get("end_time", 0) > start_t:
                            r["end_time"] = start_t
                    new_r["start_time"] = start_t
                    new_r["end_time"] = duration
                    regions.append(new_r)
                    regions.sort(key=lambda x: x["start_time"])
                except Exception as e:
                    log.error(f"Failed to add region: {e}")

            result = {"success": True, "regions": regions}

        elif args.command == "shorts_analyze":
            if not shorts_analyze:
                result = {"success": False, "error": "shorts_engine import failed"}
            else:
                result = shorts_analyze(
                    video_path=args.video,
                    mic_track=args.mic_track,
                    desktop_track=args.desktop_track,
                    model_size=args.model_size,
                    max_candidates=args.max_candidates,
                )

        elif args.command == "shorts_export":
            if not shorts_export_fn:
                result = {"success": False, "error": "shorts_exporter import failed"}
            elif not args.shorts_data_file:
                result = {"success": False, "error": "No --shorts-data-file provided"}
            else:
                with open(args.shorts_data_file, "r") as f:
                    data = json.load(f)
                result = shorts_export_fn(
                    video_path=data["video_path"],
                    output_path=data["output_path"],
                    segments=data["segments"],
                    webcam_region=data.get("webcam_region"),
                    desktop_crop=data.get("desktop_crop"),
                    mic_track=data.get("mic_track", 0),
                    desktop_track=data.get("desktop_track", -1),
                    mic_volume=data.get("mic_volume", 1.0),
                    desktop_volume=data.get("desktop_volume", 1.0),
                    video_width=data.get("video_width", 1920),
                    video_height=data.get("video_height", 1080),
                    title=data.get("title", ""),
                )

        elif args.command == "delete_webcam_region":
            regions = []
            if args.webcam_regions:
                try:
                    regions = json.loads(args.webcam_regions)
                except Exception:
                    pass
            if args.region_id:
                regions = [r for r in regions if r.get("id") != args.region_id]
            result = {"success": True, "regions": regions}

    except Exception as e:
        import traceback
        traceback.print_exc(file=sys.stderr)
        result = {"success": False, "error": str(e)}

    print(json.dumps(result))


if __name__ == "__main__":
    main()
