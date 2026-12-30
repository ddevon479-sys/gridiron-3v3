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
        self.clock_running = False
        self.clock = 180.0
        self.score = [0, 0]
        self.possession = 0
        self.down = 1
        self.yards_to_go = 10.0
        self.line_of_scrimmage = -8.0
        self.play_call = "quick_slants"
        self.ball = {"x": 0.0, "z": 0.0, "y": 0.7, "vx": 0.0, "vz": 0.0, "vy": 0.0, "holder": None, "flight": False}
        self.message = "Build your player, pick a position, and ready up."
        self.lock = asyncio.Lock()
        self.loop_started = False
        self.last_tick = time.monotonic()

    def snapshot(self):
        return {"type":"state","phase":self.phase,"clock":self.clock,"score":self.score,
                "players":self.players,"ball":self.ball,"message":self.message,
                "possession":self.possession,"down":self.down,"yardsToGo":self.yards_to_go,"clockRunning":self.clock_running,
                "lineOfScrimmage":self.line_of_scrimmage,"playCall":self.play_call}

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
        self.possession = team
        self.down = 1
        self.yards_to_go = 10.0
        self.line_of_scrimmage = -8.0 if team == 0 else 8.0
        for p in self.players.values(): p["hasBall"] = False
        self.ball = {"x": self.line_of_scrimmage, "z": 0.0, "y": 1.65,
                     "vx": 0.0, "vz": 0.0, "vy": 0.0, "holder": None, "flight": False}
        candidates = [p for p in self.players.values() if p["team"] == team]
        if candidates:
            humans = [p for p in candidates if not p.get("isBot")]
            carrier = min(humans or candidates, key=lambda p: abs(p["z"]))
            self.ball["holder"] = carrier["id"]
            carrier["hasBall"] = True
            carrier["x"] = self.ball["x"]
            carrier["z"] = self.ball["z"]

    def end_play(self, spot, note="Tackle"):
        direction = 1 if self.possession == 0 else -1
        gained = max(-20.0, min(60.0, (spot - self.line_of_scrimmage) * direction))
        self.line_of_scrimmage = max(-FIELD_X + 1, min(FIELD_X - 1, spot))
        if gained >= self.yards_to_go:
            self.down = 1
            self.yards_to_go = 10.0
            self.message = "FIRST DOWN! " + note
        else:
            self.down += 1
            self.yards_to_go = max(1.0, self.yards_to_go - gained)
            self.message = note + f" · {self.down} & {self.yards_to_go:.0f}"
            if self.down > 4:
                self.possession = 1 - self.possession
                self.down = 1
                self.yards_to_go = 10.0
                self.message = "TURNOVER ON DOWNS!"
        for p in self.players.values(): p["hasBall"] = False
        candidates = [p for p in self.players.values() if p["team"] == self.possession]
        if candidates:
            humans = [p for p in candidates if not p.get("isBot")]
            carrier = min(humans or candidates, key=lambda p: abs(p["z"]))
            carrier["hasBall"] = True
            carrier["x"] = self.line_of_scrimmage
            carrier["z"] = 0.0
            self.ball = {"x": self.line_of_scrimmage, "z": 0.0, "y": 1.65,
                         "vx": 0.0, "vz": 0.0, "vy": 0.0,
                         "holder": carrier["id"], "flight": False}
        else:
            self.reset_ball(self.possession)

    def begin_game(self):
        if self.phase != "lobby": return
        self.phase = "live"
        self.clock = 180.0
        self.clock_running = False
        self.score = [0, 0]
        for player in self.players.values():
            if not player.get("isBot"): player["ready"] = True
        self.message = "READY FOR SNAP — MOVE OR PRESS START PLAY."
        # Fill empty slots with lightweight CPU teammates so every match is 3v3.
        for team in (0, 1):
            humans = [p for p in self.players.values() if p["team"] == team and not p.get("isBot")]
            for slot in range(3 - len(humans)):
                bot_id = f"cpu-{team}-{slot+1}"
                if bot_id in self.players: continue
                direction = 1 if team == 0 else -1
                self.players[bot_id] = {
                    "id":bot_id,"name":f"CPU {('BLUE' if team==0 else 'RED')} {slot+1}",
                    "number":80+slot,"team":team,"position":"WR" if slot else "CB",
                    "x":(-9 if team==0 else 9),"z":(slot-1)*4.0,"yaw":math.pi/2 if team==0 else -math.pi/2,
                    "color":"#2879e8" if team==0 else "#e34c4c","helmet":"#f1f4f8",
                    "helmetStyle":"standard","cleatStyle":"standard","visor":"clear",
                    "gloves":"#ffffff","cleats":"#222222","attributes":{
                        "speed":5+slot,"throwPower":4,"catching":5+slot,
                        "coverage":5+slot,"tackle":5+slot},
                    "stamina":100.0,"hasBall":False,"ready":True,"stun":0.0,
                    "stats":{"passes":0,"completions":0,"catches":0,"tackles":0,"touchdowns":0,"interceptions":0},
                    "input":{"x":0.0,"z":0.0,"sprint":False},"isBot":True,"botSlot":slot
                }
        self.reset_ball(0)

    async def game_loop(self):
        while True:
            await asyncio.sleep(1/30)
            now = time.monotonic()
            dt = min(.06, now - self.last_tick)
            self.last_tick = now
            async with self.lock:
                if self.phase == "live" and self.clock_running:
                    self.clock -= dt
                    holder_now = self.players.get(self.ball["holder"])
                    for p in self.players.values():
                        if p["stun"] > 0: p["stun"] = max(0, p["stun"]-dt)
                        if p.get("isBot"):
                            if self.ball["flight"]:
                                tx, tz = self.ball["x"], self.ball["z"]
                            elif holder_now and holder_now["id"] == p["id"]:
                                tx = FIELD_X if p["team"] == 0 else -FIELD_X
                                tz = (p.get("botSlot", 0)-1)*2.0
                            elif holder_now and holder_now["team"] != p["team"]:
                                tx, tz = holder_now["x"], holder_now["z"]
                            elif holder_now:
                                direction = 1 if p["team"] == 0 else -1
                                slot = p.get("botSlot", 0)
                                if self.play_call == "deep_routes":
                                    tx = holder_now["x"] + direction * (10 + slot * 3)
                                    tz = (slot - 1) * 5.5
                                elif self.play_call == "qb_draw":
                                    tx = holder_now["x"] + direction * (2 + slot * 1.5)
                                    tz = (slot - 1) * 2.2
                                else:
                                    tx = holder_now["x"] + direction * (5 + slot * 2)
                                    tz = max(-FIELD_Z+1, min(FIELD_Z-1, (slot - 1) * 4 - direction * 1.5))
                            else:
                                tx, tz = self.ball["x"], self.ball["z"]
                            p["input"] = {"x":max(-1,min(1,(tx-p["x"])*.7)),
                                          "z":max(-1,min(1,(tz-p["z"])*.7)),
                                          "sprint":math.hypot(tx-p["x"],tz-p["z"])>7}
                        dx = p["input"]["x"]; dz = p["input"]["z"]
                        length = math.hypot(dx, dz)
                        if length > 0 and p["stun"] <= 0:
                            speed = 6.6 + (p["attributes"]["speed"]-5)*.42
                            if p.get("isBot"): speed *= .88
                            if p["input"]["sprint"] and p["stamina"] > 0:
                                speed *= 1.42
                                p["stamina"] = max(0, p["stamina"]-22*dt)
                            else: p["stamina"] = min(100, p["stamina"]+13*dt)
                            p["x"] = max(-FIELD_X, min(FIELD_X, p["x"] + dx/length*speed*dt))
                            p["z"] = max(-FIELD_Z, min(FIELD_Z, p["z"] + dz/length*speed*dt))
                            p["yaw"] = math.atan2(dx, dz)
                    # CPU defenders close down the carrier and make nearby tackles.
                    carrier = self.players.get(self.ball["holder"])
                    if carrier and carrier["stun"] <= 0:
                        for defender in self.players.values():
                            if defender.get("isBot") and defender["team"] != carrier["team"] and defender["stun"] <= 0:
                                if math.hypot(defender["x"]-carrier["x"],defender["z"]-carrier["z"]) < 2.75:
                                    carrier["stun"] = .55
                                    defender["stun"] = .9
                                    defender.setdefault("stats", {}).setdefault("tackles", 0)
                                    defender["stats"]["tackles"] += 1
                                    direction = 1 if carrier["team"] == 0 else -1
                                    defender["x"] = max(-FIELD_X, min(FIELD_X, carrier["x"] - direction * 2.5))
                                    self.end_play(carrier["x"], f"{defender['name']} made the tackle!")
                                    break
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
                            self.end_play(self.line_of_scrimmage, "INCOMPLETE PASS")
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
                                    if p["team"] != self.possession:
                                        p.setdefault("stats", {}).setdefault("interceptions", 0)
                                        p["stats"]["interceptions"] += 1
                                        passer = self.players.get(b.get("thrower"))
                                        if passer:
                                            passer.setdefault("stats", {}).setdefault("interceptions", 0)
                                            passer["stats"]["interceptions"] += 1
                                        self.possession = p["team"]
                                        self.down = 1
                                        self.yards_to_go = 10.0
                                        self.line_of_scrimmage = b["x"]
                                        self.message = f"INTERCEPTION! {p['name']} picked it off!"
                                    else:
                                        p.setdefault("stats", {}).setdefault("catches", 0)
                                        p["stats"]["catches"] += 1
                                        passer = self.players.get(b.get("thrower"))
                                        if passer:
                                            passer.setdefault("stats", {}).setdefault("completions", 0)
                                            passer["stats"]["completions"] += 1
                                        self.message = f"{p['name']} made the catch!"
                                    break
                        if abs(b["x"]) > FIELD_X+3 or abs(b["z"]) > FIELD_Z+3:
                            b["flight"] = False
                            self.end_play(self.line_of_scrimmage, "PASS OUT OF BOUNDS")
                    holder = self.players.get(b["holder"])
                    if holder:
                        b["x"], b["z"], b["y"] = holder["x"]+.32, holder["z"], 1.65
                        end = FIELD_X if holder["team"] == 0 else -FIELD_X
                        if (holder["team"] == 0 and holder["x"] >= end-1.2) or (holder["team"] == 1 and holder["x"] <= end+1.2):
                            self.score[holder["team"]] += 6
                            holder.setdefault("stats", {}).setdefault("touchdowns", 0)
                            holder["stats"]["touchdowns"] += 1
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
        if room.phase != "lobby":
            await ws.send_text(json.dumps({"type":"error","message":"This match has already started. Join a new room for the next game."}))
            await ws.close()
            return
        if len(room.clients) >= MAX_PLAYERS:
            await ws.send_text(json.dumps({"type":"error","message":"This lobby is full (6/6)."}))
            await ws.close()
            return
        team = 0 if sum(p["team"]==0 for p in room.players.values()) <= sum(p["team"]==1 for p in room.players.values()) else 1
        player = {"id":pid,"name":"Rookie","number":7,"team":team,"position":"WR",
                  "x":-9 if team==0 else 9,"z":0.0,"yaw":math.pi/2 if team==0 else -math.pi/2,"color":"#2879e8" if team==0 else "#e34c4c",
                  "helmet":"#f1f4f8","helmetStyle":"standard","cleatStyle":"standard","visor":"clear","gloves":"#ffffff","cleats":"#222222",
                  "attributes":dict(DEFAULT_STATS),"stamina":100.0,"hasBall":False,"ready":False,
                  "stats":{"passes":0,"completions":0,"catches":0,"tackles":0,"touchdowns":0,"interceptions":0},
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
                    p["position"]=data.get("position","WR") if data.get("position") in ("QB","HB","WR","TE","LB","CB","EDGE","FS") else "WR"
                    for key in ("color","helmet","helmetStyle","cleatStyle","visor","gloves","cleats"):
                        if isinstance(data.get(key),str): p[key]=data[key][:24]
                    stats=data.get("attributes",{})
                    if isinstance(stats,dict):
                        proposed={k:max(1,min(10,int(stats.get(k,5)))) for k in STAT_KEYS}
                        if sum(v-1 for v in proposed.values()) <= 20: p["attributes"]=proposed
                elif action=="team" and room.phase=="lobby":
                    team=int(data.get("team",p["team"]))
                    if team in (0,1) and sum(1 for q in room.players.values() if q["team"]==team) < 3:
                        p["team"]=team
                        p["x"]=-9 if team==0 else 9
                        p["yaw"]=math.pi/2 if team==0 else -math.pi/2
                elif action=="ready" and room.phase=="lobby":
                    p["ready"]=bool(data.get("ready",True))
                    ready=[q for q in room.players.values() if q["ready"] and not q.get("isBot")]
                    teams={q["team"] for q in ready}
                    if teams == {0, 1}:
                        room.begin_game()
                    else:
                        room.message="Waiting for a ready player on the other team. Use START MATCH to play solo with CPU opponents."
                elif action=="start" and room.phase=="lobby":
                    if len(room.players)>=1: room.begin_game()
                    else: room.message="Join the lobby to start a game."
                elif action=="play" and room.phase in ("lobby", "live"):
                    play = data.get("play")
                    if play in ("quick_slants", "deep_routes", "qb_draw"):
                        room.play_call = play
                        room.message = {"quick_slants":"PLAY CALL: QUICK SLANTS",
                                        "deep_routes":"PLAY CALL: DEEP ROUTES",
                                        "qb_draw":"PLAY CALL: QB DRAW"}[play]
                elif action=="snap" and room.phase=="live":
                    room.clock_running = True
                    room.message = "PLAY LIVE"
                elif action=="input" and room.phase=="live":
                    ix=max(-1,min(1,float(data.get("x",0))))
                    iz=max(-1,min(1,float(data.get("z",0))))
                    sprint=bool(data.get("sprint",False))
                    p["input"]={"x":ix,"z":iz,"sprint":sprint}
                    if not room.clock_running and (abs(ix)>.05 or abs(iz)>.05 or sprint):
                        room.clock_running = True
                        room.message = "PLAY LIVE"
                elif action=="throw" and room.phase=="live" and room.ball["holder"]==pid:
                    room.clock_running = True
                    aim=data.get("aim",{})
                    ax=max(-1,min(1,float(aim.get("x",0)))); az=max(-1,min(1,float(aim.get("z",-1))))
                    length=math.hypot(ax,az) or 1
                    power=p["attributes"]["throwPower"]
                    p.setdefault("stats", {}).setdefault("passes", 0)
                    p["stats"]["passes"] += 1
                    target=room.players.get(data.get("target"))
                    if target and target["team"] == p["team"] and target["id"] != pid:
                        direction = 1 if p["team"] == 0 else -1
                        tx = target["x"] + direction * 2.5
                        tz = target["z"]
                        dx, dz = tx-p["x"], tz-p["z"]
                        distance = math.hypot(dx,dz)
                        flight_time = max(.4,min(1.0,distance/20))
                        vx, vz = dx/(flight_time*.92), dz/(flight_time*.92)
                        vy = 4.9*flight_time
                        room.message=f"{p['name']} passed to {target['name']}!"
                    else:
                        vx=ax/length*(17+power*.9)
                        vz=az/length*(17+power*.9)
                        vy=4.2+power*.17
                        room.message=f"{p['name']} threw the ball!"
                    room.ball.update({"holder":None,"flight":True,"x":p["x"],"z":p["z"],"y":1.65,
                                      "vx":vx,"vz":vz,"vy":vy,"thrower":pid,"age":0.0})
                    p["hasBall"]=False
                elif action=="tackle" and room.phase=="live":
                    room.clock_running = True
                    holder=room.players.get(room.ball["holder"])
                    if holder and holder["team"]!=p["team"]:
                        dist=math.hypot(holder["x"]-p["x"],holder["z"]-p["z"])
                        if dist < 2.25 + p["attributes"]["tackle"]*.045:
                            holder["stun"]=.55
                            p["stun"]=.9
                            p.setdefault("stats", {}).setdefault("tackles", 0)
                            p["stats"]["tackles"] += 1
                            room.end_play(holder["x"], f"{p['name']} made the tackle!")
                elif action=="catch" and room.phase=="live" and room.ball["holder"] is None:
                    room.clock_running = True
                    b=room.ball
                    if math.hypot(p["x"]-b["x"],p["z"]-b["z"])<2.0:
                        b.update({"holder":pid,"flight":False,"vx":0,"vz":0,"vy":0})
                        p["hasBall"]=True
                        if p["team"] != room.possession:
                            room.possession=p["team"]
                            room.down=1
                            room.yards_to_go=10.0
                            room.line_of_scrimmage=b["x"]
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
