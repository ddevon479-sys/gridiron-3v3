import asyncio, json, os, random, time, uuid
from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).parent
app = FastAPI(title="GRIDIRON 3v3")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

rooms = {}
TEAM_SIZE = 3

class Room:
    def __init__(self):
        self.clients = {}
        self.players = {}
        self.ball = {"x": 0.0, "z": 0.0, "holder": None, "vx": 0.0, "vz": 0.0}
        self.score = [0, 0]
        self.started = time.time()
        self.lock = asyncio.Lock()

    async def send_all(self):
        payload = json.dumps({"type":"state","players":self.players,"ball":self.ball,"score":self.score})
        dead = []
        for pid, ws in list(self.clients.items()):
            try: await ws.send_text(payload)
            except Exception: dead.append(pid)
        for pid in dead:
            self.clients.pop(pid, None); self.players.pop(pid, None)

@app.get("/healthz")
async def healthz():
    return {"status": "ok"}

@app.get("/")
async def home():
    return HTMLResponse((ROOT / "static" / "index.html").read_text())

@app.websocket("/ws/{room_id}")
async def websocket_endpoint(ws: WebSocket, room_id: str):
    await ws.accept()
    room = rooms.setdefault(room_id, Room())
    pid = uuid.uuid4().hex[:8]
    try:
        async with room.lock:
            team = len(room.clients) % 2
            slot = sum(1 for p in room.players.values() if p["team"] == team)
            room.clients[pid] = ws
            room.players[pid] = {
                "id":pid, "name":"Rookie", "number":random.randint(1,99), "team":team,
                "x":(-5 if team == 0 else 5), "z":(slot-1)*3.0, "yaw":0,
                "color":"#2478e8" if team == 0 else "#e04444", "helmet":"#eeeeee",
                "visor":"clear", "gloves":"#ffffff", "cleats":"#222222",
                "hasBall":False, "ready":False
            }
            if room.ball["holder"] is None and team == 0: room.ball["holder"] = pid; room.players[pid]["hasBall"] = True
        await ws.send_text(json.dumps({"type":"welcome","id":pid,"team":team,"room":room_id}))
        await room.send_all()
        while True:
            data = json.loads(await ws.receive_text())
            if data.get("type") == "customize":
                async with room.lock:
                    p = room.players.get(pid)
                    if p:
                        for key in ("name","number","color","helmet","visor","gloves","cleats"):
                            if key in data: p[key] = data[key]
            elif data.get("type") == "move":
                async with room.lock:
                    p = room.players.get(pid)
                    if p:
                        p["x"] = max(-17, min(17, float(data.get("x",p["x"]))))
                        p["z"] = max(-8, min(8, float(data.get("z",p["z"]))))
                        p["yaw"] = float(data.get("yaw",p["yaw"]))
            elif data.get("type") == "pass":
                async with room.lock:
                    p = room.players.get(pid)
                    if p and room.ball["holder"] == pid:
                        room.ball.update({"holder":None,"x":p["x"],"z":p["z"],"vx":float(data.get("vx",0))*0.32,"vz":float(data.get("vz",0))*0.32})
                        p["hasBall"] = False
            elif data.get("type") == "catch":
                async with room.lock:
                    p = room.players.get(pid); b=room.ball
                    if p and b["holder"] is None and (p["x"]-b["x"])**2+(p["z"]-b["z"])**2 < 5:
                        b["holder"]=pid; p["hasBall"]=True; b["vx"]=b["vz"]=0
            elif data.get("type") == "tackle":
                async with room.lock:
                    p=room.players.get(pid); holder=room.players.get(room.ball["holder"])
                    if p and holder and p["team"] != holder["team"] and (p["x"]-holder["x"])**2+(p["z"]-holder["z"])**2 < 5:
                        room.ball.update({"holder":None,"x":holder["x"],"z":holder["z"],"vx":0,"vz":0})
                        holder["hasBall"]=False
            await room.send_all()
    except (WebSocketDisconnect, ValueError, KeyError):
        pass
    finally:
        async with room.lock:
            room.clients.pop(pid,None); room.players.pop(pid,None)
            if room.ball["holder"] == pid: room.ball["holder"] = None
        await room.send_all()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "10000")))
