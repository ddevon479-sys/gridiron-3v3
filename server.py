import asyncio, json, math, os, random, time, uuid
from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).parent
app = FastAPI(title="GRIDIRON 3v3")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
rooms = {}
MAX_PLAYERS = 6
FIELD_X, FIELD_Z = 24.0, 10.0
STAT_KEYS = ("speed", "throwPower", "catching", "coverage", "tackle")
DEFAULT_STATS = {"speed": 5, "throwPower": 5, "catching": 5, "coverage": 5, "tackle": 5}

def clean_name(value):
    return str(value or "Rookie")[:16].strip() or "Rookie"

class Room:
    def __init__(self, code):
        self.code = code
        self.clients = {}
        self.players = {}
        self.phase = "lobby"
        self.clock = 120.0
        self.score = [0, 0]
        self.ball = {"x": 0.0, "z": 0.0, "y": 0.7, "vx": 0.0, "vz": 0.0, "vy": 0.0, "holder": None, "flight": False}
        self.message = "Build your player, pick a position, and ready up."
        self.lock = asyncio.Lock()
        self.loop_started = False
        self.last_tick = time.monotonic()

    def snapshot(self):
        return {"type":"state","phase":self.phase,"clock":self.clock,"score":self.score,
                "players":self.players,"ball":self.ball,"message":self.message}

    async def broadcast(self):
        payload = json.dumps(self.snapshot())
        dead = []
        for pid, ws in list(self.clients.items()):
            try: await ws.send_text(payload)
            except Exception: dead.append(pid)
        for pid in dead:
            self.clients.pop(pid, None)
            self.players.pop(pid, None)

    def reset_ball(self, team):
        for p in self.players.values(): p["hasBall"] = False
        self.ball = {"x": -15.0 if team == 0 else 15.0, "z": 0.0, "y": .7,
                     "vx": 0.0, "vz": 0.0, "vy": 0.0, "holder": None, "flight": False}
        candidates = [p for p in self.players.values() if p["team"] == team]
        if candidates:
            carrier = min(candidates, key=lambda p: abs(p["z"]))
            self.ball["holder"] = carrier["id"]
            carrier["hasBall"] = True
            carrier["x"] = self.ball["x"]
            carrier["z"] = self.ball["z"]

    def begin_game(self):
        if self.phase != "lobby": return
        self.phase = "live"
        self.clock = 120.0
        self.score = [0, 0]
        self.message = "KICKOFF! Get open and move the ball."
        self.reset_ball(0)

    async def game_loop(self):
        while True:
            await asyncio.sleep(1/30)
            now = time.monotonic()
            dt = min(.06, now - self.last_tick)
            self.last_tick = now
            async with self.lock:
                if self.phase == "live":
                    self.clock -= dt
                    for p in self.players.values():
                        if p["stun"] > 0: p["stun"] = max(0, p["stun"]-dt)
                        if p["team"] == 0: dx = p["input"]["x"]; dz = p["input"]["z"]
                        else: dx = p["input"]["x"]; dz = p["input"]["z"]
                        length = math.hypot(dx, dz)
                        if length > 0 and p["stun"] <= 0:
                            speed = 6.6 + (p["attributes"]["speed"]-5)*.42
                            if p["input"]["sprint"] and p["stamina"] > 0:
                                speed *= 1.42
                                p["stamina"] = max(0, p["stamina"]-22*dt)
                            else: p["stamina"] = min(100, p["stamina"]+13*dt)
                            p["x"] = max(-FIELD_X, min(FIELD_X, p["x"] + dx/length*speed*dt))
                            p["z"] = max(-FIELD_Z, min(FIELD_Z, p["z"] + dz/length*speed*dt))
                            p["yaw"] = math.atan2(-dx, -dz)
                    b = self.ball
                    if b["flight"]:
                        b["age"] = b.get("age", 0.0) + dt
                        b["x"] += b["vx"]*dt
                        b["z"] += b["vz"]*dt
                        b["y"] += b["vy"]*dt
                        b["vy"] -= 9.8*dt
                        b["vx"] *= .995
                        b["vz"] *= .995
                        if b["y"] <= .65:
                            b["y"] = .65
                            b["flight"] = False
                            b["vx"] = b["vz"] = b["vy"] = 0
                            self.message = "Incomplete pass. Loose ball!"
                        # Automatic catch window: receiver must be close to the ball in the air.
                        for p in self.players.values():
                            if b["flight"] and b["age"] > .18 and (p["id"] != b.get("thrower") or b["age"] > .65) and p["attributes"]["catching"] >= 1:
                                dist = math.sqrt((p["x"]-b["x"])**2 + (p["z"]-b["z"])**2)
                                thrower_team = self.players.get(b.get("thrower"), {}).get("team")
                                reach = 1.15 + p["attributes"]["catching"]*.055
                                if thrower_team is not None and p["team"] != thrower_team:
                                    reach += p["attributes"]["coverage"]*.06
                                if dist < reach and .45 <= b["y"] <= 3.4:
                                    b.update({"holder":p["id"],"flight":False,"vx":0,"vz":0,"vy":0})
                                    p["hasBall"] = True
                                    self.message = f"{p['name']} made the catch!"
                                    break
                        if abs(b["x"]) > FIELD_X+3 or abs(b["z"]) > FIELD_Z+3:
                            b["flight"] = False
                            self.message = "Pass out of bounds."
                    holder = self.players.get(b["holder"])
                    if holder:
                        b["x"], b["z"], b["y"] = holder["x"]+.32, holder["z"], 1.65
                        end = FIELD_X if holder["team"] == 0 else -FIELD_X
                        if (holder["team"] == 0 and holder["x"] >= end-1.2) or (holder["team"] == 1 and holder["x"] <= end+1.2):
                            self.score[holder["team"]] += 6
                            self.message = f"TOUCHDOWN {holder['name']}!"
                            self.reset_ball(1-holder["team"])
                    if self.clock <= 0:
                        self.phase = "final"
                        self.message = "FINAL WHISTLE"
                await self.broadcast()

@app.get("/healthz")
async def healthz(): return {"status":"ok"}

@app.get("/")
async def home(): return HTMLResponse((ROOT/"static"/"index.html").read_text())

@app.websocket("/ws/{room_id}")
async def websocket_endpoint(ws: WebSocket, room_id: str):
    await ws.accept()
    code = "".join(c for c in room_id.upper() if c.isalnum() or c in "-_")[:20] or "OPEN-GAME"
    room = rooms.setdefault(code, Room(code))
    pid = uuid.uuid4().hex[:8]
    async with room.lock:
        if len(room.clients) >= MAX_PLAYERS:
            await ws.send_text(json.dumps({"type":"error","message":"This lobby is full (6/6)."}))
            await ws.close()
            return
        team = 0 if sum(p["team"]==0 for p in room.players.values()) <= sum(p["team"]==1 for p in room.players.values()) else 1
        player = {"id":pid,"name":"Rookie","number":7,"team":team,"position":"WR",
                  "x":-9 if team==0 else 9,"z":0.0,"yaw":0,"color":"#2879e8" if team==0 else "#e34c4c",
                  "helmet":"#f1f4f8","helmetStyle":"standard","cleatStyle":"standard","visor":"clear","gloves":"#ffffff","cleats":"#222222",
                  "attributes":dict(DEFAULT_STATS),"stamina":100.0,"hasBall":False,"ready":False,
                  "stun":0.0,"input":{"x":0.0,"z":0.0,"sprint":False}}
        room.clients[pid]=ws
        room.players[pid]=player
        if not room.loop_started:
            room.loop_started=True
            asyncio.create_task(room.game_loop())
    await ws.send_text(json.dumps({"type":"welcome","id":pid,"room":code,"team":team}))
    await room.broadcast()
    try:
        while True:
            data=json.loads(await ws.receive_text())
            action=data.get("type")
            async with room.lock:
                p=room.players.get(pid)
                if not p: continue
                if action=="customize" and room.phase=="lobby":
                    p["name"]=clean_name(data.get("name"))
                    p["number"]=max(0,min(99,int(data.get("number",7))))
                    p["position"]=data.get("position","WR") if data.get("position") in ("QB","WR","DB") else "WR"
                    for key in ("color","helmet","helmetStyle","cleatStyle","visor","gloves","cleats"):
                        if isinstance(data.get(key),str): p[key]=data[key][:24]
                    stats=data.get("attributes",{})
                    if isinstance(stats,dict):
                        proposed={k:max(1,min(10,int(stats.get(k,5)))) for k in STAT_KEYS}
                        if sum(v-1 for v in proposed.values()) <= 20: p["attributes"]=proposed
                elif action=="team" and room.phase=="lobby":
                    team=int(data.get("team",p["team"]))
                    if team in (0,1) and sum(1 for q in room.players.values() if q["team"]==team) < 3: p["team"]=team
                elif action=="ready" and room.phase=="lobby":
                    p["ready"]=bool(data.get("ready",True))
                    ready=[q for q in room.players.values() if q["ready"]]
                    teams={q["team"] for q in ready}
                    if len(ready)>=2 and teams=={0,1}: room.begin_game()
                    else: room.message="Waiting for at least one ready player on each team."
                elif action=="start" and room.phase=="lobby":
                    if len(room.players)>=2 and len({q["team"] for q in room.players.values()})==2: room.begin_game()
                    else: room.message="Need at least one player on each team to start."
                elif action=="input" and room.phase=="live":
                    p["input"]={"x":max(-1,min(1,float(data.get("x",0)))),"z":max(-1,min(1,float(data.get("z",0)))),"sprint":bool(data.get("sprint",False))}
                elif action=="throw" and room.phase=="live" and room.ball["holder"]==pid:
                    aim=data.get("aim",{})
                    ax=max(-1,min(1,float(aim.get("x",0)))); az=max(-1,min(1,float(aim.get("z",-1))))
                    length=math.hypot(ax,az) or 1
                    power=p["attributes"]["throwPower"]
                    room.ball.update({"holder":None,"flight":True,"x":p["x"],"z":p["z"],"y":1.65,
                                      "vx":ax/length*(17+power*.9),"vz":az/length*(17+power*.9),
                                      "vy":4.2+power*.17,"thrower":pid,"age":0.0})
                    p["hasBall"]=False
                    room.message=f"{p['name']} threw the ball!"
                elif action=="tackle" and room.phase=="live":
                    holder=room.players.get(room.ball["holder"])
                    if holder and holder["team"]!=p["team"]:
                        dist=math.hypot(holder["x"]-p["x"],holder["z"]-p["z"])
                        if dist < 2.25 + p["attributes"]["tackle"]*.045:
                            holder["hasBall"]=False
                            holder["stun"]=.75
                            room.ball.update({"holder":None,"flight":False,"x":holder["x"],"z":holder["z"],"y":.65,"vx":0,"vz":0,"vy":0})
                            room.message=f"{p['name']} made the tackle!"
                elif action=="catch" and room.phase=="live" and room.ball["holder"] is None:
                    b=room.ball
                    if math.hypot(p["x"]-b["x"],p["z"]-b["z"])<2.0:
                        b.update({"holder":pid,"flight":False,"vx":0,"vz":0,"vy":0})
                        p["hasBall"]=True
                        room.message=f"{p['name']} recovered the ball!"
            if action != "input": await room.broadcast()
    except (WebSocketDisconnect, ValueError, TypeError):
        pass
    finally:
        async with room.lock:
            room.clients.pop(pid,None)
            room.players.pop(pid,None)
            if room.ball["holder"]==pid: room.ball["holder"]=None
        await room.broadcast()
