# AI Provider Configuration Plan

**Last Updated:** February 16, 2026

---

## Current State

| Task | Current Provider | Cost |
|------|-----------------|------|
| Strategy (LLM) | Gemini 3 Pro | $$$$ |
| Classification | Gemini 2.5 Flash | $$ |
| Thumbnails | Gemini 2.5 Flash Image | $$ |
| Routine Chat | Gemini 2.5 Flash Lite | $ |
| Web Search | Brave API | $ |

## Goal

Optimize costs while maintaining performance:
- **Text tasks** → Minimax (from coding plan)
- **Multimodal tasks** → Gemini (for image/video analysis)

---

## Configuration Changes

### 1. Text Tasks → Minimax

Tasks that can use Minimax:
- Strategy/reasoning
- Chat/routine
- Content brief generation
- Research queries

Config change in `config.defaults.yaml`:
```yaml
ai:
  models:
    strategy: minimax/MiniMax-M2.5        # Text reasoning
    routine: minimax/MiniMax-M2.5-Lightning  # Fast text
    # Keep Gemini for multimodal
    multimodal: gemini-2.5-flash-preview
    image_gen: gemini-2.5-flash-image
```

### 2. Multimodal → Gemini (keep)

Tasks that need Gemini:
- Classification (video frames + audio)
- Thumbnail generation
- Video analysis
- Vision tasks

Keep:
```yaml
multimodal: gemini-2.5-flash-preview
image_gen: gemini-2.5-flash-image
```

---

## Provider Setup

### Minimax (Coding Plan)
- Already configured for Bob (this session)
- Need to add to LRE environment
- Model: `minimax/MiniMax-M2.5` or `minimax/MiniMax-M2.5-Lightning`

### Gemini (Multimodal)
- Already configured
- Keep for: classification, thumbnails, vision
- Will use less after switch (only multimodal tasks)

---

## Expected Cost Savings

| Task | Before | After | Savings |
|------|--------|-------|---------|
| Strategy | Gemini 3 Pro | Minimax | ~80% |
| Routine | Gemini 2.5 Lite | Minimax | ~50% |
| Classification | Gemini 2.5 Flash | Gemini 2.5 Flash | Same |
| Thumbnails | Gemini Image | Gemini Image | Same |

**Estimated:** 50-70% cost reduction on text tasks

---

## Implementation Steps

### Step 1: Add Minimax to LRE Environment
```bash
setx MINIMAX_API_KEY "your-key-here"
```

### Step 2: Update Config
Edit `config.defaults.yaml`:
```yaml
ai:
  models:
    strategy: minimax/MiniMax-M2.5
    routine: minimax/MiniMax-M2.5-Lightning
    multimodal: gemini-2.5-flash-preview
    image_gen: gemini-2.5-flash-image
```

### Step 3: Update Fallback Models
```yaml
fallback_models:
  strategy: minimax/MiniMax-M2.5
  multimodal: gemini-2.5-flash-preview
  routine: minimax/MiniMax-M2.5-Lightning
```

### Step 4: Test
- Run research cycle
- Test classification
- Test thumbnail generation

---

## Notes

- Minimax coding plan includes text models (M2.5)
- Gemini needed for multimodal (image/video understanding)
- Thumbnail generation is cheap (~$0.001/image)
- Total Gemini usage will drop significantly

---

## Status

- [ ] Add Minimax API key to environment
- [ ] Update config.defaults.yaml
- [ ] Test research pipeline
- [ ] Test classification
- [ ] Test thumbnails

---

*Plan created for future implementation.*
