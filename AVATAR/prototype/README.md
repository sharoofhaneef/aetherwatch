# Sentinel Presence

A local 3D conversational-face prototype with a centered, face-only hologram. No account, AI backend, package installation, or runtime internet connection is required.

Double-click **start.cmd**, then open **http://127.0.0.1:8765** in a WebGL 2 browser. Keep the server window open. Do not open index.html directly: browser module and microphone rules require localhost.

Choose one of three samples. Hold **Hold to talk** with a pointer, Space, or Enter to preview microphone responsiveness. Release to stop listening. The microphone drives only an energy meter; it is not recorded, transcribed, or sent anywhere. **Stop** cancels audio and microphone activity. Hiding the tab also stops both.

## Visual and audio design

The face floats in the center of the screen above a compact conversation dock. There is no hair, neck, torso, or back of the skull. Sculpted cheeks, a shorter chin, a shaped nose, almond eyes with iris and eyelid detail, and broad lip surfaces suggest natural anatomy without representing a complete human head. The forehead, temples, and chin dissolve into a permanent point surface. View-dependent edge light, fine scan lines, a soft aura, and sparse halo arcs provide the projection effect.

On load, particles converge and the mask assembles over 3.1 seconds. **Reassemble** replays this sequence without interrupting speech or microphone state. Reduced motion renders the assembled face immediately. The renderer exposes `reassemble()` alongside its existing update and disposal methods. Appearance remains stylized rather than photorealistic.

Microsoft Zira voices three bundled WAV files. The generator records each clip together with System.Speech viseme events, and `speech-motion.js` maps those events to open, wide, round, jaw, lip-press, and cheek weights. Closed-lip consonants, vowels, gaps, and silence are handled separately; the renderer uses the weights for the mouth, jaw, cheeks, and a small tooth glimpse. This is a lightweight viseme system rather than a photorealistic facial rig. The briefing is explicitly fictional; all responses are scripted.

Three.js **0.180.0** is vendored in `vendor/`, with its MIT license. All assets and fonts load locally. The renderer caps pixel density at 1.75 and honors the system reduced-motion preference; the checkbox overrides it for the current visit.

## Integration boundary

`AvatarController` exposes `setState('idle'|'listening'|'thinking'|'speaking')`, `playUtterance({text,audio,cues})`, `stop()`, and `getMouth()`. Cues contain `{start,end,viseme}` in seconds; IDs follow the Windows/SAPI 0–21 viseme range, with legacy shape letters still accepted in `speech-motion.js`. The renderer consumes state, mouth weights, microphone energy, and reduced-motion preference. Future live voice integration should supply audio and aligned cues through this boundary, and call `stop()` on interruption.

`presence-motion.js` keeps behavior separate from rendering. Its pose controller provides asymmetric blinking, gaze glances, listening lean, thinking glance-away, brow lift, speech nod, smile, and settle-back values. The renderer receives those values every frame, so a future live Sentinel state stream can replace the demo controller without changing the face geometry.

Optional WebMCP tools register only when `document.modelContext` is available: `play_sentinel_sample({id})` and `stop_sentinel({})`. They share the visible controls' actions and never activate the microphone.

## Validation

- With Node available: `node --test tests/controller.test.js`.
- With Python: `python tests/check_assets.py`.
- To regenerate clips on Windows: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/generate-voice.ps1`, then `python scripts/prepare-cues.py`. Zira must be installed; the bundled clips are already generated.

Manual acceptance checklist:

1. Confirm the centered face assembles without hair or a body; inspect idle blinking, subtle gaze, and head movement. Replay assembly and verify the forehead and edges remain partially fragmented.
2. Play each sample: thinking → speaking → ready. Check perceived lip sync and a closed mouth in pauses.
3. Select samples rapidly and press Stop during thinking and speaking; no overlap or stale response should remain.
4. Hold to talk, grant permission, and speak. Release and confirm the browser microphone indicator clears. Also test denial and releasing before the permission prompt resolves.
5. Toggle reduced motion, press Reassemble, and verify immediate completion without particle motion. Resize to a narrow screen and test every button with a keyboard.
6. Hide the tab during speech or listening; returning should show Ready.
7. Disable network access after loading; all three samples should still load from localhost.
8. With WebGL disabled, confirm the message and voice controls remain available.

Browser interaction, perceived lip sync, GPU performance, and optional WebMCP registration require manual verification; automated tests do not establish them.
