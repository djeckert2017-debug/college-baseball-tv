"""Checks app/assets/games.js: no repeated games, no empty channels, no other sports. Exits 1 on a problem."""
import collections
import json
import re
import sys

import scores
from build_catalog import ALL_BASEBALL, OUT, SAYS_BASEBALL

sys.stdout.reconfigure(encoding="utf-8")
text = OUT.read_text(encoding="utf-8")
games = json.loads(text[text.index("window.GAMES = ") + 15:].rstrip().rstrip(";"))
channels = json.loads(re.search(r"window.CHANNELS = (\[.*?\]);", text)[1])
bad = []
for what, key in (("video", lambda g: g["id"]), ("box score", lambda g: g.get("box") if g.get("src") != "Wikipedia" else None),
                  ("final", lambda g: (g["final"], g["date"]) if "final" in g else None)):
    for k, n in collections.Counter(filter(None, map(key, games))).items():
        if n > 1:
            bad.append(f"repeated {what}: {k} x{n}: " + " / ".join(g["title"][:70] for g in games if key(g) == k))
for c in channels:
    if not any(c in g["on"] for g in games):
        bad.append("empty channel: " + c)
for g in games:
    if re.search(r"softball|basketball|football|volleyball|hockey|soccer" + ("" if g["g"] == "hs" else "|high school"), g["title"], re.I):
        bad.append("other sport: " + g["title"])
    # Schools play each other in football and basketball too, and their fans post those games as well.
    day = scores.title_date(g["title"])
    if g["g"] == "ncaa" and g["ch"] not in ALL_BASEBALL and not SAYS_BASEBALL.search(g["title"]) and not (
            day and 2 <= day.month <= 6 and f"{day:%B} {day.day}, {day.year}" == g.get("date")):
        bad.append("maybe another sport: " + g["ch"] + ": " + g["title"])
    if "Shootouts" in g["on"] and min(map(int, re.findall(r" (\d+)(?=,| \(|$)", g["final"]))) < 9:
        bad.append("not a shootout: " + g["final"])
    if "Pitchers' Duels" in g["on"] and sum(map(int, re.findall(r" (\d+)(?=,| \(|$)", g["final"]))) > 3:
        bad.append("not a duel: " + g["final"])
# Worth a look by eye: same teams, same year, different uploaders, and at least one without a score.
pairs = collections.defaultdict(list)
for g in games:
    two = scores.sides(g["title"])
    if g["g"] == "ncaa" and two:
        pairs[frozenset(two), scores.title_year(g["title"])].append(g)
maybe = [v for v in pairs.values() if len({g["ch"] for g in v}) > 1 and any("final" not in g for g in v)]
print(len(games), "games checked,", len(bad), "problems,", len(maybe), "groups to look at")
print("\n".join(bad))
if "-v" in sys.argv:
    for v in maybe:
        print("\n".join(f"  {g['ch'][:16]:16} {g['title'][:80]} => {g.get('final')} {g.get('date')}" for g in v), "\n")
sys.exit(bool(bad))
