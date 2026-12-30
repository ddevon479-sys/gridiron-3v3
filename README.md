# GRIDIRON 3v3 — playable prototype

A browser-based third-person 3v3 football prototype with a player creator and WebSocket room multiplayer.

## Run on Chromebook / Linux

From the extracted folder:

```bash
python3 -m venv .venv
.venv/bin/pip install fastapi "uvicorn[standard]"
.venv/bin/python server.py
```

Then open `http://127.0.0.1:8000`.

If `python3` is missing on Debian/ChromeOS:
```bash
sudo apt update && sudo apt install -y python3 python3-venv
```

## Play online with friends
Everyone must be able to reach the same server address. For testing on your home Wi-Fi, run the server on the Chromebook and have friends open `http://CHROMEBOOK-LAN-IP:8000`. Use the same room code. For friends outside your home, deploy the app to a public host with WebSocket support and HTTPS/WSS.

## Controls
- WASD: move
- Shift: sprint
- Space: pass (when holding the ball)
- E: tackle nearby opposing ball carrier
- Q: catch a loose ball

## Prototype notes
- Six player slots are shared per room; each connected browser controls one player.
- The prototype currently includes the creator, third-person field view, room multiplayer, ball possession, passing and tackling.
- It is an early gameplay foundation: AI fill, full scoring/downs/rules, animations, advanced character meshes and persistent unlock progression are not implemented yet.
- Three.js is loaded from jsDelivr and Google Fonts from Google Fonts, so the browser needs internet access.
