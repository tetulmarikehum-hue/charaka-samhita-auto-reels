# Premium Animation Upgrades

This version includes a full set of visual and motion upgrades over the original pipeline.

## What changed

### characters.py
- Expanded mouth visemes (0–7): added `ee` and `oo` shapes
- Independent brow sprites (neutral / raised / furrow)
- Better hand anatomy (longer fingers, improved fist/point/pen)
- Soft torso shading
- Girl necklace detail

### animator.py
- Easing functions (`smoothstep`, `ease_out_cubic`, `ease_in_out_sine`)
- Anticipation + follow-through on gestures
- Soft ground shadows under every character
- Warm atmospheric light grade + radial vignette
- Gentle Ken Burns camera (slow zoom + micro pan)
- Extra push-in on hook and CTA
- Brow state driven by speech energy
- Double-blink variation
- Glowing progress-bar tip
- Caption scale-pop on appearance
- Slightly higher video quality (crf 20)

### visuals.py
- Soft glow around hook banner and title
- Card depth (shadow + inner highlight)
- Stronger multi-layer caption shadows
- Refined board frame with highlight
- Better fallback herb/background

## New assets generated
- `*_brows_neutral.png`, `*_brows_raised.png`, `*_brows_furrow.png`
- `*_mouth_6.png` (ee), `*_mouth_7.png` (oo)

## How to use
Same as before. Just replace the original files with these.

```bash
python characters.py   # only needed if you want to regenerate all sprites
OFFLINE_DEMO=1 CUSTOM_TEXT=अश्वगंधा python main.py
```

## Notes
- Render is still CPU-bound. Expect similar or slightly higher time (~4–6 min) because of vignette + camera.
- All changes are backward-compatible with the existing `main.py` and workflow.
