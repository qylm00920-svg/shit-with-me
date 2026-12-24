import random

from server import MAX_PER_IP, act, players


def join(now=0, **extra):
    return act({"do": "join", **extra}, now)


def pair():
    players.clear()
    a, b = join(), join()
    assert a["state"] == "waiting"
    assert b["state"] == "matched" and b["partner"]["name"] == a["name"]
    return a["id"], b["id"]


def start(who, kind, now):
    real, random.choice = random.choice, lambda options: kind
    try:
        return act({"id": who, "start": True}, now)["game"]
    finally:
        random.choice = real


def play(who, n, now, game=1):
    return act({"id": who, "n": n, "game": game}, now)


# tug: early taps ignored, inhuman speed capped, lead of 20 wins, no taps after the end
a, b = pair()
start(a, "tug", 2)
assert play(a, 5, 3)["game"]["mine"] == 0
assert play(a, 999, 6)["game"]["mine"] == 15
s = play(a, 9, 7)
assert s["game"]["over"] and s["wins"] == [1, 0]
s = play(b, 8, 7)
assert s["game"]["mine"] == 0 and s["wins"] == [0, 1]

# replay: never the same game twice, starts clean, ignores late taps from the last game, ends on time
assert all(act({"id": b, "start": True}, 7)["game"]["type"] != "tug" for _ in [0])
players_room = players[a]["room"]
players_room["game"].update(type="tug", scores=[0, 0])
assert play(a, 3, 12, game=1)["game"]["mine"] == 0
assert play(a, 3, 12, game=2)["game"]["mine"] == 3
act({"id": b}, 12), act({"id": a}, 20), act({"id": b}, 20)
s = act({"id": b}, 25.5)
assert s["game"]["over"] and s["wins"] == [0, 2]
assert act({"id": b}, 26)["wins"] == [0, 2]

# sponge duel: pulling alone wins it
def duel():
    a, b = pair()
    start(a, "sponge", 0)
    return a, b


def pull(who, amount, now):
    return act({"id": who, "pull": amount, "game": 1}, now)["game"]


a, b = duel()
assert pull(a, 1, 2)["mine"]["pull"] == 0  # not started
pull(a, 1, 3)
act({"id": b}, 5)
s = act({"id": a}, 6.5)
assert s["game"]["over"] and s["game"]["result"] == "win" and s["wins"] == [1, 0]
assert act({"id": b}, 6.5)["game"]["result"] == "lose"

# letting go drops someone who pulls too hard, but not someone careful
a, b = duel()
pull(a, 0.6, 3), pull(b, 0.9, 3)
assert pull(a, 0, 3.5)["theirs"]["down"] > 1
before = act({"id": a}, 3.6)["game"]["pos"]
pull(a, 0.7, 3.6)
assert act({"id": a}, 4.4)["game"]["pos"] > before
a, b = duel()
pull(a, 0.6, 3), pull(b, 0.7, 3)
assert pull(a, 0, 3.5)["theirs"]["down"] == 0

# pulling flat out tires you until you slip, nonsense input is ignored, and an even duel is a draw
a, b = duel()
pull(a, 1, 3), pull(b, 1, 3)
assert act({"id": a}, 5)["game"]["mine"]["energy"] < 0.5
assert act({"id": a}, 6.2)["game"]["mine"]["down"] > 0
for junk in (2, -1, "1", None, True, float("nan")):
    assert pull(b, junk, 6.2)["mine"]["pull"] == 1
act({"id": a}, 12), act({"id": b}, 12)
s = act({"id": a}, 18)
assert s["game"]["result"] == "draw" and s["wins"] == [0, 0]

# synchronized flush: partner's press stays hidden until both have pressed, nobody "wins"
a, b = pair()
start(a, "flush", 2)
play(a, 5000, 6)
assert act({"id": b}, 6)["game"]["theirs"] is None
s = play(b, 5200, 6)
assert s["game"]["harmony"] == 90 and s["wins"] == [0, 0]

# reactions reach the partner, made-up ones do not
act({"id": a, "react": "plop"}, 6), act({"id": a, "react": "<script>"}, 6)
assert act({"id": b}, 6)["partner"]["reaction"] == {"n": 1, "kind": "plop"}

# leaving ends it for both, and nobody ended is counted
room = act({"id": a, "leave": True}, 7)["room"]
assert act({"id": b}, 7)["by"] == "partner"
assert not act({"do": "world"}, 7)["world"]

# someone new is preferred over the person you just left, who is still better than nobody
c = join(7, avoid=room)
d = join(7, avoid=room)
assert d["state"] == "matched"
act({"id": c["id"], "leave": True}, 7)
players.clear()
ex = join(7, avoid=room)
new = join(7, seat=None, invite=True)  # stands in for a second waiting person
players[new["id"]]["seat"] = None
assert join(7, avoid=room)["partner"]["name"] == new["name"]

# silence for 10 seconds ends it for the partner
a, b = pair()
act({"id": b}, 9)
assert act({"id": b}, 12)["by"] == "partner"
assert act({"id": a}, 12)["state"] == "gone"

# invite: strangers never get the seat, it is held while the link is sent, and only the code opens it
players.clear()
host = join(0, invite=True)
assert join(0)["state"] == "waiting"
assert join(0, seat="wrong")["state"] == "noseat"
friend = join(300, seat=host["seat"])
assert friend["partner"]["name"] == host["name"]
for t in range(305, 350, 5):
    act({"id": friend["id"]}, t)
assert act({"id": host["id"]}, 350)["state"] == "matched"
assert join(350, seat=host["seat"])["state"] == "noseat"

# one address cannot fill the bench
players.clear()
states = [act({"do": "join"}, 0, "GR", "1.2.3.4")["state"] for _ in range(MAX_PER_IP + 1)]
assert states.count("busy") == 1
assert act({"do": "join"}, 0, "GR", "5.6.7.8")["state"] != "busy"

print("all good")
