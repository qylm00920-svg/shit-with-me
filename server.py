import base64
import hashlib
import json
import os
import random
import re
import secrets
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ONLINE = "RENDER" in os.environ  # set by the host, render.com
PORT = int(os.environ.get("PORT", 8000))
GONE_AFTER = 10  # seconds without a poll before a player counts as having left
INVITE_HELD = 600  # an inviter leaves the page to send the link, so their seat is held longer
INVITE_RETURN = 60  # and they get this long to come back once the friend sits down
MAX_PLAYERS, MAX_PER_IP = 1000, 10
COUNTDOWN, ROUND = 3, 15
GOAL = 20  # tug: lead needed
MAX_RATE = 15  # taps per second no thumb can beat
# Sponge Duel: pull is 0..1, energy is 0..1, the sponge is won at -1 or 1
STEP = 0.05  # seconds of physics at a time
SPEED = 0.6  # distance per second when one side pulls fresh and alone
REST = 0.35  # pulling harder than this tires you, softer lets you recover
TIRE, RECOVER = 0.5, 1.0
HARD = 0.75  # pulling harder than this makes you fall if the other side lets go
FALLEN, SLIPPED = 1.4, 1.0  # seconds on the floor
GAMES = ("tug", "sponge", "flush")
REACTIONS = ("plop", "applause", "courtesy")
FIRST = ["Constipates", "Plopocrates", "Diarrhea", "Flatulus", "Stoolios", "Poopiter", "Turdicles", "Gasander"]
LAST = ["of Sparta", "the Wise", "of Athens", "the Unwiped", "of Corinth", "the Patient", "of Delos", "the Thunderous"]
TEST_COUNTRIES = ["GR", "BR", "JP", "CA", "KE", "DE", "IN", "MX", "NO", "AU"]
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/scene.js": ("scene.js", "text/javascript; charset=utf-8"),
    "/assets/world-map.svg": ("assets/world-map.svg", "image/svg+xml"),
    "/assets/flags.woff2": ("assets/flags.woff2", "font/woff2"),
}

# shortcut: state lives in this process's memory, move to a shared store when one server is not enough
players = {}
lock = threading.Lock()
sockets = threading.Semaphore(300)  # each one holds a thread; players over the limit use /api instead


def leave(p, now):
    p["end"] = {"seconds": int(now - p["joined"]), "by": "you"}
    for other in p["room"]["players"] if p["room"] else []:
        if not other["end"]:
            other["end"] = {"seconds": int(now - other["joined"]), "by": "partner"}


def new_duel(start):
    return {"t": start, "pos": 0, "pull": [0, 0], "energy": [1, 1], "down": [0, 0]}


def run_duel(d, until):
    while d["t"] + STEP <= until and abs(d["pos"]) < 1:
        d["t"] += STEP
        force = [0, 0]
        for i in (0, 1):
            pull = 0 if d["t"] < d["down"][i] else d["pull"][i]
            force[i] = pull * (0.4 + 0.6 * d["energy"][i])
            change = (REST - pull) * (TIRE if pull > REST else RECOVER)
            d["energy"][i] = min(1, d["energy"][i] + change * STEP)
            if d["energy"][i] <= 0:
                d["energy"][i] = 0.4
                d["down"][i] = d["t"] + SLIPPED
        d["pos"] = max(-1, min(1, d["pos"] + SPEED * (force[0] - force[1]) * STEP))


def set_pull(d, me, pull, now):
    other = 1 - me
    let_go = d["pull"][me] >= 0.4 and pull <= 0.05 and now >= d["down"][me]
    if let_go and d["pull"][other] > HARD and now >= d["down"][other]:
        d["down"][other] = now + FALLEN
    d["pull"][me] = pull


def lead(g):
    """Above zero when the first player is ahead."""
    if g["type"] == "sponge":
        return g["duel"]["pos"] if abs(g["duel"]["pos"]) > 0.05 else 0
    return g["scores"][0] - g["scores"][1] if g["type"] == "tug" else 0


def settle(room, now):
    g = room["game"]
    if not g or g["over"]:
        return
    ends = g["start"] + ROUND
    if g["type"] == "tug":
        done = abs(lead(g)) >= GOAL
    elif g["type"] == "sponge":
        run_duel(g["duel"], min(now, ends))
        done = abs(g["duel"]["pos"]) >= 1
    else:
        done = None not in g["scores"]
    g["over"] = done or now >= ends
    if g["over"] and lead(g):
        room["wins"][0 if lead(g) > 0 else 1] += 1


def view(p, now):
    if p["end"]:
        out = {"state": "end", **p["end"]}
    else:
        out = {"state": "matched" if p["room"] else "waiting", "seconds": int(now - p["joined"])}
    out.update(id=p["id"], name=p["name"], country=p["country"], seat=p["seat"])
    room = p["room"]
    if not room:
        return out
    me = room["players"].index(p)
    partner = room["players"][1 - me]
    out.update(room=room["token"], wins=[room["wins"][me], room["wins"][1 - me]],
               partner={k: partner[k] for k in ("name", "country", "reaction")})
    g = room["game"]
    if g:
        mine, theirs = g["scores"][me], g["scores"][1 - me]
        out["game"] = {"n": g["n"], "type": g["type"], "over": g["over"], "mine": mine, "theirs": theirs,
                       "startIn": g["start"] - now, "left": max(0, g["start"] + ROUND - now)}
        ahead = lead(g) * (1 if me == 0 else -1)
        if g["over"] and g["type"] != "flush":
            out["game"]["result"] = "win" if ahead > 0 else "lose" if ahead < 0 else "draw"
        if g["type"] == "sponge":
            d = g["duel"]
            out["game"]["pos"] = d["pos"] * (1 if me == 0 else -1)
            for key, i in (("mine", me), ("theirs", 1 - me)):
                out["game"][key] = {"pull": d["pull"][i], "energy": d["energy"][i], "down": max(0, d["down"][i] - now)}
        if g["type"] == "flush":
            if not g["over"]:
                out["game"]["theirs"] = None
            elif None not in (mine, theirs):
                out["game"]["harmony"] = max(0, 100 - abs(mine - theirs) // 20)
    return out


def join(req, now, country, ip):
    if len(players) >= MAX_PLAYERS or sum(q["ip"] == ip and not q["end"] for q in players.values()) >= MAX_PER_IP:
        return {"state": "busy"}
    waiting = [q for q in players.values() if not q["room"] and not q["end"]]
    if req.get("seat"):
        match = [q for q in waiting if q["seat"] == req["seat"]]
        if not match:
            return {"state": "noseat"}
    elif req.get("invite"):
        match = []
    else:
        strangers = [q for q in waiting if not q["seat"]]
        # someone you just sat with comes last
        match = [q for q in strangers if not q["avoid"] or q["avoid"] != req.get("avoid")] or strangers
    p = {"id": secrets.token_urlsafe(16), "name": f"{random.choice(FIRST)} {random.choice(LAST)}",
         "country": country, "ip": ip, "joined": now, "seen": now, "away": GONE_AFTER, "room": None, "end": None,
         "seat": None, "avoid": req.get("avoid"), "reaction": {"n": 0, "kind": None}}
    if match:
        q = random.choice(match)
        if q["seat"]:
            q.update(seen=now, away=INVITE_RETURN)
        p["room"] = q["room"] = {"players": [q, p], "game": None, "wins": [0, 0], "token": secrets.token_urlsafe(8)}
    elif req.get("invite"):
        p.update(seat=secrets.token_urlsafe(8), away=INVITE_HELD)
    players[p["id"]] = p
    return view(p, now)


def act(req, now, country="XX", ip=""):
    # shortcut: scans every player on each request, index them when hundreds are seated at once
    for pid, p in list(players.items()):
        if now - p["seen"] > p["away"]:
            if not p["end"]:
                leave(p, now)
            del players[pid]

    if req.get("do") == "world":
        return {"world": Counter(p["country"] for p in players.values() if not p["end"])}
    if req.get("do") == "join":
        return join(req, now, country, ip)

    p = players.get(str(req.get("id")))
    if not p:
        return {"state": "gone"}
    p["seen"] = now
    room = p["room"]
    if room or p["end"]:
        p["away"] = GONE_AFTER
    if not p["end"] and req.get("leave"):
        leave(p, now)
    if p["end"] or not room:
        return view(p, now)

    settle(room, now)
    g = room["game"]
    if req.get("react") in REACTIONS:
        p["reaction"] = {"n": p["reaction"]["n"] + 1, "kind": req["react"]}
    n, pull = req.get("n"), req.get("pull")
    if g and req.get("game") == g["n"] and not g["over"] and now >= g["start"]:
        me = room["players"].index(p)
        if g["type"] == "sponge":
            if type(pull) in (int, float) and 0 <= pull <= 1:
                set_pull(g["duel"], me, pull, now)
        elif type(n) is not int or n < 0:
            pass
        elif g["type"] == "tug":
            g["scores"][me] = min(g["scores"][me] + n, int((now - g["start"]) * MAX_RATE))
        elif g["scores"][me] is None:
            # the browser times the press, so network delay does not hurt the harmony score
            g["scores"][me] = min(n, ROUND * 1000)
        settle(room, now)
    if req.get("start") and (not g or g["over"]):
        kind = random.choice([k for k in GAMES if not g or k != g["type"]])
        room["game"] = {"n": g["n"] + 1 if g else 1, "type": kind, "start": now + COUNTDOWN, "over": False,
                        "scores": [None, None] if kind == "flush" else [0, 0], "duel": new_duel(now + COUNTDOWN)}
    return view(p, now)


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def reply(self, body, kind, cache="no-store"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def visitor(self):
        if not ONLINE:
            return random.choice(TEST_COUNTRIES), ""
        # Cloudflare, in front of the host, sets both headers. The address stays in memory only while seated.
        country = self.headers.get("CF-IPCountry", "")
        return (country if re.fullmatch("[A-Z]{2}", country) else "XX",
                self.headers.get("CF-Connecting-IP", self.client_address[0]))

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/ws":
            return self.talk()
        if path not in FILES:
            return self.send_error(404)
        name, kind = FILES[path]
        cache = "max-age=86400" if name.startswith("assets/") else "no-cache"
        self.reply(Path(__file__).parent.joinpath(name).read_bytes(), kind, cache)

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            if self.path != "/api" or not 0 < size <= 1000:
                return self.send_error(400)
            body = self.answer(self.rfile.read(size))
        except ValueError:
            return self.send_error(400)
        self.reply(body, "application/json")

    def answer(self, raw):
        req = json.loads(raw)
        if not isinstance(req, dict):
            raise ValueError("not an object")
        with lock:
            return json.dumps(act(req, time.monotonic(), *self.visitor())).encode()

    def talk(self):
        """WebSocket: the same questions and answers as /api, without a new connection for each one."""
        self.close_connection = True
        key = self.headers.get("Sec-WebSocket-Key")
        if not key or self.headers.get("Upgrade", "").lower() != "websocket":
            return self.send_error(400)
        if not sockets.acquire(blocking=False):
            return self.send_error(503)
        try:
            self.converse(key)
        except (OSError, ValueError, IndexError):
            pass  # gone, silent for too long, or not our page
        finally:
            sockets.release()

    def converse(self, key):
        accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest())
        self.wfile.write(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                         b"Sec-WebSocket-Accept: " + accept + b"\r\n\r\n")
        while True:
            head = self.rfile.read(2)
            if len(head) < 2:
                return
            size = head[1] & 127
            if size == 126:
                size = int.from_bytes(self.rfile.read(2), "big")
            # our page only sends short, whole, masked text messages: anything else ends the connection
            if head[0] != 0x81 or not head[1] & 128 or size > 1000:
                return
            mask = self.rfile.read(4)
            body = self.answer(bytes(b ^ mask[i % 4] for i, b in enumerate(self.rfile.read(size))))
            length = bytes([len(body)]) if len(body) < 126 else b"\x7e" + len(body).to_bytes(2, "big")
            self.wfile.write(b"\x81" + length + body)

    def log_message(self, *args):
        pass  # players poll three times a second


if __name__ == "__main__":
    print(f"Open http://localhost:{PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0" if ONLINE else "127.0.0.1", PORT), Handler).serve_forever()
