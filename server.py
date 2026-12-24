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
GOAL = 20  # tug: lead needed; sponge: swipes needed
MAX_RATE = 15  # taps per second no thumb can beat
GAMES = ("tug", "sponge", "flush")
REACTIONS = ("plop", "applause", "courtesy")
FIRST = ["Constipates", "Plopocrates", "Diarrhea", "Flatulus", "Stoolios", "Poopiter", "Turdicles", "Gasander"]
LAST = ["of Sparta", "the Wise", "of Athens", "the Unwiped", "of Corinth", "the Patient", "of Delos", "the Thunderous"]
TEST_COUNTRIES = ["GR", "BR", "JP", "CA", "KE", "DE", "IN", "MX", "NO", "AU"]
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/assets/world-map.svg": ("assets/world-map.svg", "image/svg+xml"),
    "/assets/flags.woff2": ("assets/flags.woff2", "font/woff2"),
}

# shortcut: state lives in this process's memory, move to a shared store when one server is not enough
players = {}
lock = threading.Lock()


def leave(p, now):
    p["end"] = {"seconds": int(now - p["joined"]), "by": "you"}
    for other in p["room"]["players"] if p["room"] else []:
        if not other["end"]:
            other["end"] = {"seconds": int(now - other["joined"]), "by": "partner"}


def settle(room, now):
    g = room["game"]
    if not g or g["over"]:
        return
    a, b = g["scores"]
    if g["type"] == "tug":
        done = abs(a - b) >= GOAL
    elif g["type"] == "sponge":
        done = max(a, b) >= GOAL
    else:
        done = None not in (a, b)
    g["over"] = done or now >= g["start"] + ROUND
    if g["over"] and g["type"] != "flush" and a != b:
        room["wins"][0 if a > b else 1] += 1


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
    n = req.get("n")
    if type(n) is int and n >= 0 and g and req.get("game") == g["n"] and not g["over"] and now >= g["start"]:
        me = room["players"].index(p)
        if g["type"] != "flush":
            g["scores"][me] = min(g["scores"][me] + n, int((now - g["start"]) * MAX_RATE))
        elif g["scores"][me] is None:
            # the browser times the press, so network delay does not hurt the harmony score
            g["scores"][me] = min(n, ROUND * 1000)
        settle(room, now)
    if req.get("start") and (not g or g["over"]):
        kind = random.choice([k for k in GAMES if not g or k != g["type"]])
        room["game"] = {"n": g["n"] + 1 if g else 1, "type": kind, "start": now + COUNTDOWN, "over": False,
                        "scores": [None, None] if kind == "flush" else [0, 0]}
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
        if path not in FILES:
            return self.send_error(404)
        name, kind = FILES[path]
        self.reply(Path(__file__).parent.joinpath(name).read_bytes(), kind,
                   "no-cache" if path == "/" else "max-age=86400")

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            if self.path != "/api" or not 0 < size <= 1000:
                return self.send_error(400)
            req = json.loads(self.rfile.read(size))
        except ValueError:
            return self.send_error(400)
        if not isinstance(req, dict):
            return self.send_error(400)
        with lock:
            body = json.dumps(act(req, time.monotonic(), *self.visitor())).encode()
        self.reply(body, "application/json")

    def log_message(self, *args):
        pass  # players poll three times a second


if __name__ == "__main__":
    print(f"Open http://localhost:{PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0" if ONLINE else "127.0.0.1", PORT), Handler).serve_forever()
