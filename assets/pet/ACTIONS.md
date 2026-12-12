# Zoro action plan

The complete numbered sheet (`source/zoro-actions-complete.jpeg`) supplies poses 01–100. The other supplied sheet is retained as a reference. `scripts/zoro_action_atlas.py` extracts every pose once into `frames/atlas.png`; `frames/index.json` maps pose numbers to action names and playback rates. Every sprite stays inside its own transparent cell.

Only one sprite is selected at a time. Priority is: dragging or being thrown; listening, speaking or reminder alert; typing or an active task; research or screen reading; thinking; a deliberate gesture; then idle. A new task state cancels the previous gesture. Idle does not choose random animations.

| Situation | Atlas action | Timing |
| --- | --- | --- |
| Waiting | `idle` (01), blink (02) | Holds until state changes; blink every 4.2 seconds |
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
| User away | `yawn` (71), then `sleepy` (73) | Starts after 2 minutes, or 1 minute late at night |

All 100 numbered poses belong to at least one of the 57 named action sequences. Additional sequences for bowing, scanning, laughter, fatigue, tea, planning, and bandana appear in the explicit animation showcase or a matching reaction; they are not selected at random. Free mode takes a short walk after 45 seconds of quiet and returns home on its next interval. Walking stops when a task, alert, conversation or direct interaction begins.
