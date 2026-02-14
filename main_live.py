"""
LiveReactionEditor - Live Chat Engine

Runs the real-time chat simulation during recording.
Captures audio, transcribes, and generates chat messages via WebSocket.
"""

import asyncio
import argparse
import logging
import signal
import sys
import os
from datetime import datetime

# Load .env before anything reads environment variables
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv not installed, rely on system env vars

from core.config import load_config, setup_logging, Config
from core.audio.capture import AudioCapture
from core.audio.detector import AudioDetector
from core.audio.ringbuffer import RingBuffer
from core.audio.types import AudioChunk
from core.whisper.streaming import StreamingTranscriber
from core.context.transcript_window import TranscriptWindow
from core.context.checkpoints import CheckpointManager
from core.chat.generator import ChatGenerator
from core.chat.prompts import ChatContext
from core.chat.pacing import PacingEngine
from core.server.websocket import ChatServer
from core.server.http import create_app

log = logging.getLogger(__name__)


class LiveChatEngine:
    """
    Main engine for live chat simulation.
    
    Orchestrates:
    - Audio capture (mic + desktop)
    - Real-time transcription
    - Context management
    - Chat generation with pacing
    - WebSocket broadcasting
    """
    
    def __init__(
        self, 
        config: Config,
        extra_context: str = None,
        youtube_url: str = None
    ):
        self.config = config
        self._running = False
        self._last_mic_transcribe = 0.0
        self._last_desktop_transcribe = 0.0
        self._pending_mic_samples = 0
        self._pending_desktop_samples = 0
        
        # User-provided extra context (optional)
        self._extra_context = extra_context or ""
        self._youtube_url = youtube_url or ""
        self._youtube_title = ""  # Set via context_update from UI
        
        if self._extra_context:
            log.info(f"Extra context provided: {self._extra_context[:100]}...")
        
        # Initialize components
        self.audio_capture = AudioCapture(
            mic_device=config.audio.mic_device,
            desktop_device=config.audio.desktop_device,
            sample_rate=config.audio.sample_rate,
        )
        
        self.mic_buffer = RingBuffer(
            duration_seconds=config.context.transcript_window_seconds,
            sample_rate=config.audio.sample_rate
        )
        self.desktop_buffer = RingBuffer(
            duration_seconds=config.context.transcript_window_seconds,
            sample_rate=config.audio.sample_rate
        )
        
        self.detector = AudioDetector()
        self.transcriber = StreamingTranscriber(config=config.whisper)
        
        self.transcript_window = TranscriptWindow(
            max_duration_seconds=config.context.transcript_window_seconds
        )
        
        self.chat_generator = ChatGenerator(
            api_base_url=config.api.base_url,
            auth_token=config.api.token,
            mock_mode=getattr(config, 'mock_api', True),
            prompts_dir=config.prompts_dir
        )
        
        self.checkpoint_manager = CheckpointManager(
            interval_minutes=config.context.checkpoint_interval_minutes,
            summarize_fn=self.chat_generator.summarize,
            facts_fn=self.chat_generator.extract_facts,
        )
        self.pacing = PacingEngine(
            base_interval=config.chat.base_interval,
            min_interval=config.chat.min_interval,
            max_interval=config.chat.max_interval,
        )
        
        self.server = ChatServer(
            host=config.server.host,
            port=config.server.websocket_port
        )
        
        # Register update handlers from UI
        self.server.on_context_update = self._on_context_update
        self.server.on_chat_style_update = self._on_chat_style_update
        
        # Chat style settings (live tunable)
        self._chat_style = {
            "frequency": 0.5,
            "energy": 0.5,
            "roast_level": 0.5,
            "questions": 0.5,
            "confusion": 0.5,
            "spam_bursts": 0.5,
            "callbacks": 0.5,
        }
        
        self.http_app = create_app(
            websocket_handler=self.server._handle_client
        )
        
        # Session log file - overwrites each session, no clutter
        self._session_log_path = os.path.join(os.path.dirname(__file__), "session_log.txt")
        self._session_log = None
        
    async def start(self):
        """Start the live chat engine."""
        log.info("Starting LiveReactionEditor Live Chat Engine")
        self._running = True
        
        # Open session log (overwrites previous)
        self._session_log = open(self._session_log_path, "w", encoding="utf-8")
        self._session_log.write(f"=== SESSION START: {datetime.now().isoformat()} ===\n\n")
        log.info(f"Session log: {self._session_log_path}")
        
        # Start WebSocket server
        await self.server.start()
        
        # Start HTTP server in a separate task
        # DISABLED to avoid uvicorn crashes on restart
        # import uvicorn
        # self.http_task = asyncio.create_task(
        #     asyncio.to_thread(
        #         uvicorn.run, 
        #         self.http_app, 
        #         host=self.config.server.host, 
        #         port=self.config.server.http_port,
        #         log_level="error"
        #     )
        # )
        # log.info(f"HTTP server running on http://{self.config.server.host}:{self.config.server.http_port}")
        
        # Start transcriber
        self.transcriber.load()
        self.transcriber.set_callback(self._on_transcript)
        
        # Start audio capture
        self.audio_capture.start(on_audio=self._on_audio)
        
        log.info(f"WebSocket server running on ws://{self.config.server.host}:{self.config.server.websocket_port}")
        log.info("Ready for OBS Browser Source connection")
        
        # Main loop
        while self._running:
            await self._tick()
            await asyncio.sleep(0.1)
            
    async def stop(self):
        """Stop the live chat engine."""
        log.info("Stopping Live Chat Engine")
        self._running = False
        
        self.audio_capture.stop()
        self.transcriber.stop()
        await self.server.stop()
        
        # Close session log
        if self._session_log:
            self._session_log.write(f"\n=== SESSION END: {datetime.now().isoformat()} ===\n")
            self._session_log.close()
            self._session_log = None
            log.info(f"Session log saved: {self._session_log_path}")
        
    def _on_chat_style_update(self, style: dict):
        """Handle chat style update from UI - applies to next generation cycle."""
        self._chat_style = style
        # Update pacing engine with new style (mechanical effect)
        self.pacing.update_style(style)
        log.info(f"Chat style updated: freq={style['frequency']:.2f} energy={style['energy']:.2f} roast={style['roast_level']:.2f}")
        
        if self._session_log:
            ts = datetime.now().strftime("%H:%M:%S")
            self._session_log.write(f"[{ts}] [STYLE] {style}\n")
            self._session_log.flush()
    
    def _on_context_update(self, extra_context: str, youtube_url: str, youtube_title: str):
        """Handle context update from UI."""
        self._extra_context = extra_context
        self._youtube_url = youtube_url
        self._youtube_title = youtube_title
        
        # Log context update
        if extra_context or youtube_title:
            log.info(f"Context updated - Stream: '{extra_context[:50]}...' YouTube: '{youtube_title}'")
            if self._session_log:
                ts = datetime.now().strftime("%H:%M:%S")
                self._session_log.write(f"[{ts}] [CTX] Stream context: {extra_context}\n")
                if youtube_title:
                    self._session_log.write(f"[{ts}] [CTX] YouTube: {youtube_title}\n")
                self._session_log.flush()
        else:
            log.info("Context cleared")
            if self._session_log:
                ts = datetime.now().strftime("%H:%M:%S")
                self._session_log.write(f"[{ts}] [CTX] Context cleared\n")
                self._session_log.flush()
            
    def _on_audio(self, chunk: AudioChunk):
        """Handle incoming audio chunk in audio thread."""
        if chunk.source == "mic":
            self.mic_buffer.write(chunk.samples)
            self._pending_mic_samples += len(chunk.samples)
        else:
            self.desktop_buffer.write(chunk.samples)
            self._pending_desktop_samples += len(chunk.samples)
            # Debug: log every 10th desktop chunk to avoid spam
            if self._pending_desktop_samples % (48000 * 3) < len(chunk.samples):  # ~every 3 seconds
                log.info(f"Desktop audio received: {len(chunk.samples)} samples, pending={self._pending_desktop_samples}")
            
    def _on_transcript(self, segment):
        """Handle new transcript segment."""
        # Clean segment text
        text = segment.text.strip()
        if not text:
            return
        
        # Filter garbage desktop transcripts (audio glitches produce very short text)
        if segment.source == "desktop" and len(text) < 10:
            log.debug(f"Filtered short desktop transcript: '{text}'")
            return
        
        # Log to session file
        if self._session_log:
            ts = datetime.now().strftime("%H:%M:%S")
            src = "MIC" if segment.source == "mic" else "DESK"
            self._session_log.write(f"[{ts}] [{src}] {text}\n")
            self._session_log.flush()

        self.transcript_window.add(
            text=text,
            source=segment.source,
            confidence=segment.confidence
        )
    def _process_audio(self):
        """Process pending audio chunks in a separate thread (executor)."""
        target_chunk_samples = int(self.config.audio.sample_rate * self.config.whisper.chunk_duration)
        
        # Check mic
        if self._pending_mic_samples >= target_chunk_samples:
            try:
                # Read duration matches what triggered the threshold
                audio_chunk = self.mic_buffer.read(duration=self.config.whisper.chunk_duration)
                self.transcriber.transcribe_chunk(audio_chunk, source="mic")
                self._pending_mic_samples = 0
            except Exception as e:
                log.error(f"Mic transcription failed: {e}")
                
        # Check desktop
        if self._pending_desktop_samples >= target_chunk_samples:
            try:
                audio_chunk = self.desktop_buffer.read(duration=self.config.whisper.chunk_duration)
                # Debug: log desktop audio levels
                import numpy as np
                rms = np.sqrt(np.mean(audio_chunk ** 2))
                peak = np.max(np.abs(audio_chunk))
                log.info(f"Desktop audio: RMS={rms:.4f}, Peak={peak:.4f}, samples={len(audio_chunk)}")
                
                result = self.transcriber.transcribe_chunk(audio_chunk, source="desktop")
                if result:
                    log.info(f"Desktop transcript: '{result.text}'")
                self._pending_desktop_samples = 0
            except Exception as e:
                log.error(f"Desktop transcription failed: {e}")

    async def _tick(self):
        """Main loop tick - check pacing and generate chat."""
        # 1. Run transcription in executor to avoid blocking main loop
        if self._pending_mic_samples > 0 or self._pending_desktop_samples > 0:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, self._process_audio)

        # Get current activity
        mic_audio = self.mic_buffer.read(duration=1.0)
        desktop_audio = self.desktop_buffer.read(duration=1.0)
        
        metrics = self.detector.analyze(mic_audio)
        desktop_metrics = self.detector.analyze(desktop_audio)
        
        # Audio debug logging
        # log.info(f"RMS - Mic: {metrics.rms:.4f}, Desktop: {desktop_metrics.rms:.4f}")
        
        # Check checkpoint
        context = self.transcript_window.get_context()
        await self.checkpoint_manager.tick(context)
        
        # Broadcast transcript to connected clients for UI preview
        try:
            mic_text = self.transcript_window.get_mic_only(last_n_seconds=10)
            desktop_text = self.transcript_window.get_desktop_only(last_n_seconds=10)
            
            # Debug log to verify what we are trying to send
            if mic_text or desktop_text:
               log.info(f"Sending transcript update: Mic='{mic_text[:20]}...', Desk='{desktop_text[:20]}...'")
            
            await self.server.send_transcript(mic_text, desktop_text)
        except Exception as e:
            log.error(f"Transcript broadcast failed: {e}")
        
        # Check if we should generate
        decision = self.pacing.tick(
            activity_level=metrics.activity_level,
            is_spike=metrics.is_spike
        )
        
        if decision.should_generate:
            await self._generate_chat(decision.message_count)
            
    async def _generate_chat(self, count: int, intensity: str = "medium"):
        """Generate and broadcast chat messages."""
        # Get transcript context - use longer window for better context
        mic_text = self.transcript_window.get_mic_only(last_n_seconds=60)
        desktop_text = self.transcript_window.get_desktop_only(last_n_seconds=60)
        
        # Log what we're sending to the LLM for debugging
        mic_preview = mic_text[:80] if mic_text else "(none)"
        desk_preview = desktop_text[:80] if desktop_text else "(none)"
        log.info(f"Chat context - Mic: '{mic_preview}' Desktop: '{desk_preview}'")
        
        # Compute mechanical values from pacing engine
        is_burst = intensity == "high"
        self.pacing.set_burst_window(is_burst)
        num_lines = self.pacing.compute_line_count(is_burst)
        spam_allowed = self.pacing.is_spam_allowed()
        
        context = ChatContext(
            mic_transcript=mic_text if mic_text else "(reactor is silent)",
            desktop_transcript=desktop_text if desktop_text else "(no video audio detected)",
            intensity=intensity,
            session_history=self.checkpoint_manager.get_history(),
            running_facts=self.checkpoint_manager.get_running_facts(),
            pacing_mode=self.pacing.current_mode.value if hasattr(self.pacing, 'current_mode') else "normal",
            extra_context=self._extra_context,
            video_title=self._youtube_title,
            # Chat style from live tuning
            frequency=self._chat_style.get("frequency", 0.5),
            energy=self._chat_style.get("energy", 0.5),
            roast_level=self._chat_style.get("roast_level", 0.5),
            questions=self._chat_style.get("questions", 0.5),
            confusion=self._chat_style.get("confusion", 0.5),
            spam_bursts=self._chat_style.get("spam_bursts", 0.5),
            callbacks=self._chat_style.get("callbacks", 0.5),
            # Computed mechanical values
            num_lines=num_lines,
            spam_allowed=spam_allowed,
        )
        
        async for message in self.chat_generator.generate(context, max_messages=num_lines):
            await self.server.send_chat(
                username=message.username,
                text=message.text,
                color=message.color
            )
            log.info(f"[CHAT] {message.username}: {message.text}")
            
            # Log to session file
            if self._session_log:
                ts = datetime.now().strftime("%H:%M:%S")
                self._session_log.write(f"[{ts}] [CHAT] {message.username}: {message.text}\n")
                self._session_log.flush()


async def main():
    parser = argparse.ArgumentParser(description="LiveReactionEditor Live Chat")
    parser.add_argument("--config", "-c", help="Path to config file")
    parser.add_argument("--device-mic", help="Microphone device name")
    parser.add_argument("--device-desktop", help="Desktop audio device name")
    parser.add_argument("--ws-port", type=int, help="WebSocket port")
    parser.add_argument("--http-port", type=int, help="HTTP port")
    parser.add_argument("--mock-api", action="store_true", help="Use mock API/data")
    parser.add_argument("--extra-context", help="User-provided stream context (short)")
    parser.add_argument("--extra-context-file", help="Path to file containing extra context")
    parser.add_argument("--youtube-url", help="YouTube video URL for metadata")
    args = parser.parse_args()
    
    # Load config
    config = load_config(args.config)
    
    # Override with CLI args
    if args.device_mic:
        config.audio.mic_device = args.device_mic
    if args.device_desktop:
        config.audio.desktop_device = args.device_desktop
    if args.ws_port:
        config.server.websocket_port = args.ws_port
    if args.http_port:
        config.server.http_port = args.http_port
    
    config.mock_api = args.mock_api or os.getenv("LRE_MOCK_API", "false").lower() == "true"
    
    # Setup logging
    setup_logging(config)
    
    # Read extra context from file or CLI
    extra_context = args.extra_context
    if args.extra_context_file:
        try:
            with open(args.extra_context_file, 'r', encoding='utf-8') as f:
                extra_context = f.read()
        except Exception as e:
            log.warning(f"Failed to read extra context file: {e}")
    
    # Create and run engine with extra context
    engine = LiveChatEngine(
        config,
        extra_context=extra_context,
        youtube_url=args.youtube_url
    )
    
    # Handle shutdown signals
    loop = asyncio.get_event_loop()
    
    def shutdown():
        log.info("Shutdown signal received")
        asyncio.create_task(engine.stop())
        
    if sys.platform != "win32":
        loop.add_signal_handler(signal.SIGINT, shutdown)
        loop.add_signal_handler(signal.SIGTERM, shutdown)
    
    try:
        await engine.start()
    except KeyboardInterrupt:
        await engine.stop()


if __name__ == "__main__":
    asyncio.run(main())
