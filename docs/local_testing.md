# Local Testing Guide

This guide explains how to run LiveReactionEditor locally with a real LLM (OpenRouter) before moving to the hosted infrastructure.

## Prerequisites

1.  **OpenRouter API Key**: 
    - Create an account at [openrouter.ai](https://openrouter.ai/)
    - Generate an API Key
    - Add at least $1-5 of credits (it's very cheap, but not free)

2.  **Audio Setup**:
    - Ensure your microphone is working.
    - (Optional) Install **VB-Cable** or **BlackHole** for desktop audio capture if you want the AI to "hear" your game/video.

## Setup Instructions

1.  **Configure Environment**:
    - Copy `.env.example` to `.env`:
      ```bash
      cp .env.example .env
      ```
    - Open `.env` and replace `your_openrouter_api_key_here` with your actual key.
    - Ensure `LRE_MOCK_API=false` is set.

2.  **Install Dependencies**:
    ```bash
    pip install -r requirements.txt
    ```

3.  **Run the Live Engine**:
    ```bash
    python main_live.py
    ```

4.  **Connect OBS**:
    - Open OBS.
    - Add a **Browser Source**.
    - Set URL to `http://localhost:8080/overlay`.
    - You should see the chat messages appearing as you speak!

## Monitoring Performance

When running with real API calls, look for the following in your console:
- **Transcription Latency**: How long it takes for your words to be transcribed.
- **Generation Latency**: How long it takes for a chat message to be generated after you speak.

You can view a performance report by stopping the process (Ctrl+C).

## Troubleshooting

- **Empty Chat**: Check if your microphone is detected. The engine only generates chat when it hears speech or desktop audio triggers.
- **401 Unauthorized**: Double-check your API key in `.env`.
- **429 Rate Limit**: OpenRouter might be busy. The engine will automatically retry with backoff.
