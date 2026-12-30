# GRIDIRON 3V3

An original browser-based 3v3 arcade football game inspired by the player creation, progression, and online Showdown feel of modern football games.

## Current features
- Cinematic front screen and rotatable athlete showcase (drag the preview or use ROTATE ATHLETE).
- Athlete creator with QB, HB, WR, TE, LB, CB, EDGE, and FS positions.
- Playstyle presets and position-weighted overall ratings.
- Attribute builder with a 20-point starting budget; career levels add more skill points.
- Career hub with Core, Physical, Specialty, Mental, and X-Factor-style upgrade paths.
- Locker room with jersey, helmet, glove, cleat colors, visor, and XP-gated cosmetic finishes.
- Online room lobby with Blue/Red squads, ready-up, room codes, and a solo START MATCH option.
- 3v3 matches with five CPU fill-ins when playing solo.
- Offensive play calls: Quick Slants, Deep Routes, and QB Draw (buttons or keys 1/2/3).
- Down-and-distance, first downs, turnovers on downs, interceptions, touchdowns, stamina, and a three-minute match clock.
- Player stats, position-based objectives, post-game grades, XP rewards, and browser-local career totals.
- Third-person follow camera, stadium stands, crowd seating, goalposts, yard numbers, movement, sprinting, targeted passing, catching, tackling, and simple player run cycles.
- Player build, XP, and career totals are stored in browser local storage.

## Controls
- WASD: move relative to the third-person camera
- Shift: sprint (drains stamina)
- Drag mouse horizontally: rotate camera / throwing aim
- Space: throw when carrying the ball
- Q: recover a loose ball
- E: tackle a nearby opposing ball carrier
- Click the field once to focus keyboard controls; WASD or the on-screen D-pad moves your player
- On-screen THROW / TACKLE / RECOVER buttons are available on desktop
- Click START PLAY, move, or throw to snap the play; the clock stays paused before the snap
- THROW auto-targets an open teammate; mouse-drag rotates the camera / manual aim
- 1 / 2 / 3: choose Quick Slants / Deep Routes / QB Draw

## Online play
Open the public game, choose a room code under MATCH, and connect. Share the exact same room code with friends. Players are automatically balanced between Blue and Red. When both teams have a ready player, the match starts. To play alone, click START MATCH; CPU players fill the open slots to create a 3v3 game.

## Local development
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python server.py
```
Then open http://127.0.0.1:10000 (or the port printed by the server).

## Current limitations
This is an original prototype, not a recreation of Madden and does not use EA assets or code. It is not yet at Madden's visual or gameplay fidelity. It still needs full blocking and collision logic, more complete position-specific mechanics, deeper route trees and defensive assignments, tackle/catch animations, stadium and crowd presentation, account-based cloud saves, ranked matchmaking, and a broader gear catalog. CPU teammates use lightweight route and pursuit behavior.
