# Zoro action plan

The complete numbered sheet (`source/zoro-actions-complete.jpeg`) supplies poses 01–100. The other supplied sheet is retained as a reference. `scripts/zoro_action_atlas.py` extracts every pose once into `frames/atlas.png`; `frames/index.json` maps pose numbers to action names and playback rates. Every sprite stays inside its own transparent cell.

Only one sprite is selected at a time. Priority is: dragging or being thrown; listening, speaking or reminder alert; typing or an active task; research or screen reading; thinking; a deliberate gesture; then idle. A new task state cancels the previous gesture. Idle does not choose random animations.

| Situation | Atlas action | Timing |
| --- | --- | --- |
| Waiting | `idle` (01), blink (02) | Subtle breathing and a blink every 4.2 seconds |
| User speaking | `listen` (48) | Holds for the listening state |
| Reasoning | `think` (31) | Holds until the answer or task result |
| Typing or multistep work | `computer` (35) | Holds while that work is active |
| Research or reading a window | `read` (36) | Holds while reading is active |
| Replying or on a voice call | `talk` / `headset` (101–103) | Closed, small and open mouth shapes at 4 frames per second on one fixed body; no speaking bob or automatic hearts |
| Reminder due | `cheer` (67) | Holds until the reminder clears |
| Free mode stroll | `walk_l` (21, 23) or `walk_r` (22, 24) | 6 frames per second; 0.34 seconds per step |
| Jumping or moving to a target | `jump` (25–29) | Plays once across the actual movement duration |
| Guide pointing | `point` (20, 39) | Plays once after reaching the target |
| Success or study break | `celebrate` (51, 53–55, 80) | Plays once over 1.3 seconds |
| Error | `facepalm` (63) | Plays once |
| Confirmation request | `confused` (44) | Holds during its short gesture |
| Greeting after the user returns | `greet` (11, 12, 100) | Plays once |
| Sword flourish | `sword` (81–90) | Plays once, only when explicitly requested |
| User away | `yawn` (71), then `sleepy` (73) | After 2 minutes (1 at night), drift off (71–72), then lie down (74) after 30 seconds |

All 100 numbered poses belong to at least one of the 66 named action sequences. Additional sequences for bowing, scanning, laughter, fatigue, tea, planning, and bandana appear in the explicit animation showcase or a matching reaction; they are not selected at random. Wander works independently of microphone mode. After a brief survey Zoro explores the desktop floor away from the cursor, rests after exertion, and can sit on a window for 32 seconds. He checks a map after the first trip, writes in a journal on window ledges, and takes tea or meditates after exertion. Prolonged inactivity draws him home. Walking stops when a task, alert, conversation or direct interaction begins.

Hover triggers a glance upward (3–5). Waking triggers a stretch (75, 80, 9). Speaking overrides both.

Dropping Zoro starts a gravity simulation with edge collisions and a damped landing. Each pastime follows one fixed sequence. Voice motion uses ten intensity levels for the mouth and listening indicator. Run scripts/export_voice_motion.py to export 500 three-beat animations per state. The overlay renders live levels directly, with timed speech when audio data is unavailable.
