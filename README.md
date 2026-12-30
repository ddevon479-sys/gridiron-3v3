# GRIDIRON 3V3

A browser-based third-person arcade football prototype with online room multiplayer.

## Current features
- Player creator: name, jersey number, QB/WR/DB position, and play-style presets.
- Attribute builder: speed, arm power, hands, coverage, and tackling with a 20-point budget.
- Locker room: jersey/helmet/glove/cleat colors, visor choices, and XP-gated helmet/cleat finishes.
- Online pre-game lobby with Blue and Red squads, ready-up, and room codes.
- 3v3 matches: human players plus CPU teammates filling open slots.
- Server-authoritative movement, sprint/stamina, ball flight, catches/interceptions, tackles, touchdown scoring, and a match clock.
- Player build and XP are stored in the browser's local storage.

## Controls
- WASD: move relative to the third-person camera
- Shift: sprint (drains stamina)
- Drag mouse horizontally: rotate camera / throwing aim
- Space: throw when carrying the ball
- Q: recover a loose ball
- E: tackle a nearby opposing ball carrier

## Online play
Open the public game, choose a room code under MATCH, and connect. Share the exact same room code with friends. Players are automatically balanced between Blue and Red. A game starts when both teams have a ready player; CPU players fill empty slots to make each side 3v3.

## Local development
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python server.py
```
Then open http://127.0.0.1:10000 (or the port printed by the server).

## Current limitations
This is still an early original prototype, not a recreation of Madden. It does not yet have full NFL downs/first-down rules, play selection and route trees, blocking, player animations, a proper stadium/crowd presentation, account-based cloud saves, ranked matchmaking, or a full gear catalog. CPU teammates use simple movement and pursuit behavior.