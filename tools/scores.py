"""Matches a replay to its real game (score, innings, box score link) and puts it on channels."""
import datetime as dt
import functools
import gzip
import json
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CACHE = Path(__file__).resolve().parent / "cache"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/baseball/college-baseball/scoreboard?limit=1000&dates="
NCAA = "https://data.ncaa.com/casablanca/scoreboard/baseball/{}/{:%Y/%m/%d}/scoreboard.json"

# ---- conferences: team -> list of (first season, last season, conference) ----
_M = {}


def _add(conf, first, last, names):
    for n in names.split(","):
        _M.setdefault(norm(n), []).append((first, last, conf))


def norm(s):
    s = s.lower().replace("&", " and ").replace("’", "'")
    s = re.sub(r"\bmiami[\s(-]+(oh|ohio)\b\)?", "miamiohio", s)   # not the Miami in Florida
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^a-z0-9 ]", "", s.replace("-", " "))
    s = re.sub(r"\bstate\b", "st", s)
    s = re.sub(r"\bsaint\b", "st", s)
    s = re.sub(r"\s+", " ", s).strip()
    return ALIAS.get(s, s)


ALIAS = {"uga": "georgia", "unc": "north carolina", "southern cal": "usc", "long island": "liu",
         "long island university": "liu", "miami fl": "miami", "nc st": "nc st", "mississippi": "ole miss",
         "connecticut": "uconn", "arkansas little rock": "little rock", "southern mississippi": "southern miss",
         "southern new hampshire": "southern nh", "central missouri": "central mo", "asu": "arizona st",
         "eastern connecticut st": "eastern conn st", "wisconsin stevens point": "wis stevens point",
         "wisconsin whitewater": "wis whitewater", "illinois springfield": "ill springfield",
         "southern arkansas": "southern ark", "st thomas": "st thomas mn", "aggy": "texas a and m",
         "unc charlotte": "charlotte", "pitt": "pittsburgh", "csuf": "cal st fullerton", "lsu tigers": "lsu",
         "south carolina upstate": "usc upstate", "nc st wolfpack": "nc st", "southern california": "usc", "csu fullerton": "cal st fullerton", "uncw": "unc wilmington",
         "dbu": "dallas baptist", "hou christian": "houston christian", "illinois chicago": "uic",
         "appalachian st": "app st", "sam houston st": "sam houston", "central connecticut st": "central connecticut",
         "southwest missouri st": "missouri st", "st louis u": "st louis", "seattle univ": "seattle u", "stjohns": "st johns",
         "hawai'i": "hawaii", "hawaii": "hawaii"}

_add("SEC", 0, 9999, "Alabama,Auburn,Florida,Georgia,Kentucky,LSU,Ole Miss,Mississippi State,"
     "Tennessee,Vanderbilt")
_add("SEC", 1992, 9999, "Arkansas,South Carolina")
_add("Southwest", 0, 1991, "Arkansas")
_add("Southwest", 0, 1996, "Texas,Texas A&M,Texas Tech,Baylor,Rice,TCU,Houston")
_add("Big Eight", 0, 1996, "Kansas,Kansas State,Oklahoma,Oklahoma State,Missouri,Nebraska")
_add("SEC", 2013, 9999, "Texas A&M,Missouri")
_add("SEC", 2025, 9999, "Texas,Oklahoma")
_add("ACC", 0, 9999, "Clemson,Duke,Georgia Tech,North Carolina,NC State,Virginia,Wake Forest")
_add("ACC", 1992, 9999, "Florida State")
_add("ACC", 2005, 9999, "Miami,Virginia Tech")
_add("ACC", 2006, 9999, "Boston College")
_add("ACC", 2014, 9999, "Notre Dame,Pittsburgh")
_add("ACC", 2015, 9999, "Louisville")
_add("ACC", 0, 2014, "Maryland")
_add("ACC", 2025, 9999, "Stanford,California")
_add("Big 12", 1997, 9999, "Baylor,Kansas,Kansas State,Oklahoma State,Texas Tech")
_add("Big 12", 1997, 2024, "Texas,Oklahoma")
_add("Big 12", 1997, 2012, "Texas A&M,Missouri")
_add("Big 12", 1997, 2011, "Nebraska")
_add("Big 12", 2013, 9999, "TCU,West Virginia")
_add("Big 12", 2024, 9999, "BYU,Houston,UCF,Cincinnati")
_add("Big 12", 2025, 9999, "Arizona,Arizona State,Utah")
_add("Big Ten", 0, 9999, "Illinois,Indiana,Iowa,Michigan,Michigan State,Minnesota,Northwestern,Ohio State,"
     "Penn State,Purdue")
_add("Big Ten", 2012, 9999, "Nebraska")
_add("Big Ten", 2015, 9999, "Maryland,Rutgers")
_add("Big Ten", 2025, 9999, "UCLA,USC,Oregon,Washington")
_add("Pac-12", 0, 2024, "Arizona,Arizona State,UCLA,USC,Oregon,Washington,Washington State,Stanford,California")
_add("Pac-12", 2012, 2024, "Utah")
_add("Pac-12", 0, 2024, "Oregon State")


def conference(team, year):
    for first, last, conf in _M.get(norm(team), []):
        if first <= year <= last:
            return conf
    return None


# ---- downloads, kept in tools/cache so a rerun is quick ----
@functools.lru_cache(None)
def fetch(url, name, keep):
    path = CACHE / name
    if keep and path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; score-checker/1.0)"})
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = r.read()
            data = json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)
            break
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                data = {}   # no games that day
                break
            error = e
        except Exception as e:
            error = e
        time.sleep(1 + attempt * 2)
    else:
        # A missing day could attach the wrong score to a game, so stop rather than guess.
        raise SystemExit(f"Could not load scores ({name}): {error}")
    if keep:
        CACHE.mkdir(exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    return data


def espn_events(year, today, days=()):
    """D1 games: June by month, conference tournaments and regionals by day, plus any extra days asked for."""
    keys = {f"{year}06"} | {f"{d:%Y%m%d}" for d in days if d.month != 6}
    if year >= 2022:
        keys |= {f"{year}02", f"{year}03"}
    keys |= {f"{dt.date(year, 5, 17) + dt.timedelta(i):%Y%m%d}" for i in range(15)}
    old = lambda k: dt.date(int(k[:4]), int(k[4:6]), int(k[6:] or 28)) < today - dt.timedelta(10)
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(lambda k: fetch(ESPN + k, f"espn-{k}.json", old(k)), sorted(keys)))


def read_espn(page):
    for e in page.get("events", []):
        c = (e.get("competitions") or [{}])[0]
        st = e.get("status", {})
        if len(c.get("competitors", [])) != 2 or not st.get("type", {}).get("completed"):
            continue
        teams = []
        for t in c["competitors"]:
            names = {norm(t["team"].get(k) or "") for k in ("location", "shortDisplayName", "abbreviation", "displayName")}
            teams.append({"name": t["team"].get("location", ""), "names": names - {""}, "runs": int(t.get("score") or 0)})
        if not teams[0]["runs"] and not teams[1]["runs"]:
            continue   # called off, not a real 0-0 final
        start = dt.datetime.fromisoformat(e["date"].replace("Z", "+00:00")) - dt.timedelta(hours=6)
        links = {tuple(l.get("rel", [])): l["href"] for l in e.get("links", [])}
        box = next((h for r, h in links.items() if "boxscore" in r), None) or next(
            (l["href"] for l in e.get("links", []) if "/boxscore/" in l["href"]), None)
        yield {"id": e["id"], "start": start, "date": start.date(), "teams": teams,
               "note": " ".join(n.get("headline", "") for n in c.get("notes", [])),
               "inn": st.get("period") or 9,
               "box": box or f"https://www.espn.com/college-baseball/game/_/gameId/{e['id']}", "src": "ESPN"}


def read_ncaa(page, date):
    for g in page.get("games", []):
        g = g["game"]
        if g.get("gameState") != "final":
            continue
        teams = []
        for side in ("away", "home"):
            n = g[side]["names"]
            teams.append({"name": n["short"], "names": {norm(n["short"]), norm(n["full"]), norm(n["seo"])},
                          "full": norm(n["full"]), "runs": int(g[side]["score"] or 0)})
        inn = re.search(r"\((\d+)", g.get("finalMessage", ""))
        yield {"id": g["gameID"], "start": dt.datetime.combine(date, dt.time()) + dt.timedelta(
                   seconds=int(g.get("startTimeEpoch") or 0) % 86400),
               "date": date, "teams": teams, "note": g.get("bracketRound") or "", "inn": int(inn[1]) if inn else 9,
               "box": "https://www.ncaa.com" + g["url"], "src": "NCAA.com"}


# Finals from before the online scoreboards. Scores checked against each year's Wikipedia page.
def _old(year, month, day, a, ra, b, rb, inn, n):
    return {"id": f"old{year}{n}", "start": dt.datetime(year, month, day), "date": dt.date(year, month, day),
            "teams": [{"name": a, "names": {norm(a)}, "runs": ra}, {"name": b, "names": {norm(b)}, "runs": rb}],
            "note": f"College World Series Finals - Game {n}", "inn": inn,
            "box": f"https://en.wikipedia.org/wiki/{year}_College_World_Series", "src": "Wikipedia"}


OLD = [_old(2003, 6, 21, "Rice", 4, "Stanford", 3, 10, 1),
       _old(2004, 6, 26, "Cal State Fullerton", 6, "Texas", 4, 9, 1),
       _old(2004, 6, 27, "Cal State Fullerton", 3, "Texas", 2, 9, 2),
       _old(2006, 6, 26, "Oregon State", 3, "North Carolina", 2, 9, 3),
       _old(2008, 6, 23, "Georgia", 7, "Fresno State", 6, 9, 1), _old(2008, 6, 24, "Fresno State", 19, "Georgia", 10, 9, 2),
       _old(2008, 6, 25, "Fresno State", 6, "Georgia", 1, 9, 3), _old(2009, 6, 22, "LSU", 7, "Texas", 6, 11, 1),
       _old(2009, 6, 23, "Texas", 5, "LSU", 1, 9, 2), _old(2009, 6, 24, "LSU", 11, "Texas", 4, 9, 3)]


def wiki_events(year):
    """Every College World Series game of 1975-2002, from the results table on that year's Wikipedia page."""
    page = "{}_NCAA_Division_I_baseball_tournament"
    data = fetch("https://en.wikipedia.org/w/api.php?action=query&prop=revisions&rvprop=content&rvslots=main"
                 "&format=json&formatversion=2&redirects=1&titles=" + "%7C".join(page.format(y) for y in range(1975, 2003)),
                 "wiki-1975-2002.json", True)
    page = page.format(year)
    text = next(p for p in data["query"]["pages"] if p["title"].startswith(str(year)))
    text = text["revisions"][0]["slots"]["main"]["content"]
    text = re.sub(r"\{\{CBSB link[^}]*title=([^}|]*)[^}]*\}\}", r"\1", text)
    text = re.sub(r"\[\[(?:[^]|]*\|)?([^]]*)\]\]", r"\1", text)
    date = None
    for line in text.splitlines():
        day = re.match(r"\|.*?\b(May|June) (\d+)\s*\|\|", line)
        if day:
            date = dt.date(year, MONTHS[day[1][:3].lower()], int(day[2]))
        m = re.search(r"\|+\s*(?:Game (\d+)|(Final))\s*\|\|\s*(.+?)\s*\|\|\s*(\d+)\s*[–-]\s*(\d+)([^|]*)\|\|\s*(.+?)\s*(?:\|\||$)", line)
        if m and date:
            inn = re.search(r"\((\d+)", m[6])
            e = _old(year, date.month, date.day, m[3], int(m[4]), m[7], int(m[5]), int(inn[1]) if inn else 9, m[1] or "Final")
            e["note"] = "College World Series " + (m[2] or "Game " + m[1])
            e["box"] = "https://en.wikipedia.org/wiki/" + page
            yield e


# Titles that do not say which game they are. Each was settled from the video's own description.
PINS = {"Fresno State vs. Georgia: 2008 CWS Finals": dt.date(2008, 6, 25),
        "South Carolina vs. UCLA: 2010 CWS Finals": dt.date(2010, 6, 29),
        "2010 College World Series - Game 10 Oklahoma": dt.date(2010, 6, 24)}


def load_events(years, today, days=()):
    d1, small = {}, {"d2": {}, "d3": {}}
    for y in sorted(years):
        d1[y] = [*wiki_events(y)] if 1975 <= y <= 2002 else [e for e in OLD if e["date"].year == y]
        if y >= 2010:
            seen = {}
            for page in espn_events(y, today, [d for d in days if d.year == y]):
                for e in read_espn(page):
                    seen[e["id"]] = e
            d1[y] += seen.values()
        if y >= 2019:
            for div in small:
                finals = [dt.date(y, 5, 30) + dt.timedelta(i) for i in range(16)]
                with ThreadPoolExecutor(6) as pool:
                    pages = pool.map(lambda d: fetch(NCAA.format(div, d), f"{div}-{d}.json", d < today - dt.timedelta(10)), finals)
                small[div][y] = [e for p, d in zip(pages, finals) for e in read_ncaa(p, d)]
    return d1, small


# ---- reading a title ----
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
DATES = re.compile(
    r"\b(?P<y1>(?:19|20)\d\d)[./-](?P<m1>\d{1,2})[./-](?P<d1>\d{1,2})\b|"
    r"\b(?P<m2>\d{1,2})[./ -](?P<d2>\d{1,2})[./ -](?P<y2>(?:19|20)?\d\d)\b|"
    r"\b(?P<m3>jan|feb|mar|apr|may|june?|july?|aug)[a-z]*\.? (?P<d3>\d{1,2})(?:st|nd|rd|th)?(?:,? (?P<y3>(?:19|20)\d\d))?\b", re.I)


def title_year(title):
    m = re.search(r"\b(19[5-9]\d|20[0-3]\d)\b", title)
    if m:
        return int(m[1])
    m = re.search(r"\b\d{1,2}[./-]\d{1,2}[./-](\d{2})\b", title)
    return None if not m else int(m[1]) + (1900 if int(m[1]) > 50 else 2000)


def title_date(title, year=None):
    m = DATES.search(title)
    if not m:
        return None
    g = m.groupdict()
    month = g["m1"] or g["m2"] or MONTHS[g["m3"].lower()[:3]]
    year = int(g["y1"] or (g["y2"] if len(g["y2"] or "") == 4 else 0) or g["y3"] or 0) or year or title_year(title)
    try:
        return dt.date(year, int(month), int(g["d1"] or g["d2"] or g["d3"]))
    except (TypeError, ValueError):
        return None


def sides(title):
    t = re.sub(r"\s+I\s+Full Replay.*$|\bfull (game )?replay\b.*$", " ", title, flags=re.I)
    t = re.sub(r"\((#|no)[^)]*\)|\(\d+\)|#\s?\d+|\bno\.\s*\d+", " ", DATES.sub(" ; ", t), flags=re.I)
    m = re.search(r"^(.*?)\s(?:vs?\.?|versus|at|@)\s+(.*)$", t, re.I)
    if not m:
        return None
    a = [x for x in re.split(r"[:|!;🏆]|\s-\s", m[1]) if x.strip()]
    b = [x for x in re.split(r"[:|!;\[,]|\s-\s|\s\((?!ohio|oh\b)|\s\d{4}\b", m[2], flags=re.I) if x.strip()]
    if not a or not b:
        return None
    a = re.sub(r"^.*\b(?:game \d+|finals?|tournament|championship|world series|cws|regionals?|baseball|\d{4})\b,?\s+(?=\S)",
               "", a[-1].strip(), flags=re.I)
    out = [norm(re.sub(r"\b(men'?s|baseball|full|game|replay|part \d|ncaa|live|cws|tournament|"
                       r"(super )?regionals?|college (world|baseball|series))\b.*$", "", x, flags=re.I)) for x in (a, b[0])]
    return out if all(out) else None


def stage(text):
    t = re.sub(r"[^-]*\b(advances?|advanced) to\b.*", "", text.lower())   # "Oregon advances to Super Regional"
    if "super regional" in t:
        return "super"
    if "regional" in t:
        return "regional"
    if "world series" in t or "cws" in t:
        return "cws"
    return None


def tournament_time(day):
    """By the last days of May only the NCAA tournament is still being played."""
    return bool(day) and (day.month == 6 or (day.month, day.day) >= (5, 28))


def has_team(team, side):
    return side in team["names"] or bool(team.get("full") and re.search(rf"\b{re.escape(side)}\b", team["full"]))


def pair(event, two):
    x, y = event["teams"]
    return (has_team(x, two[0]) and has_team(y, two[1])) or (has_team(x, two[1]) and has_team(y, two[0]))


def by_team(events):
    """{year: {team name: [games]}}, so a title is only compared with games of its own teams."""
    index = {"days": events}
    for year, games in events.items():
        teams = index[year] = {}
        for e in games:
            for name in {n for t in e["teams"] for n in t["names"] | {t.get("full")}} - {None}:
                teams.setdefault(name, []).append(e)
    return index


def candidates(video, index):
    """Real games this video could be, narrowed by everything the title says."""
    title = video["title"]
    two, year = sides(title), title_year(title)
    if not two or not year:
        return [], 0
    teams = index.get(year, {})
    near = teams.get(two[0]) or teams.get(two[1]) or [e for n, es in teams.items() if two[0] in n for e in es]
    c = sorted({e["id"]: e for e in near if pair(e, two)}.values(), key=lambda e: e["start"])
    for start, date in PINS.items():
        if title.startswith(start):
            return [e for e in c if e["date"] == date], 0
    st, day = stage(title), title_date(title, year)
    if st and any(stage(e["note"]) for e in c):
        c = [e for e in c if stage(e["note"]) == st]
    m = re.search(r"\bgame (\d+)", title, re.I)
    n = int(m[1]) if m else 0
    if day:
        same = [e for e in c if e["date"] == day]
        if not same and tournament_time(day) and any(e["date"] == day for e in index["days"].get(year, [])):
            # The scoreboard has that day but not this game: it ended after midnight, or rain pushed it to the next day.
            same = [e for e in c if e["date"] == day + dt.timedelta(1)]
        c = same
        return (c[n - 1:n] if len(c) > 1 and n else c), n
    t = title.lower()
    if year >= 2010 and not st:
        # Only some regular-season days are loaded, so being the only game found there does not prove it is this one.
        c = [e for e in c if (e["date"].month, e["date"].day) >= (5, 17) or (year >= 2022 and e["date"].month < 4)]
        if n and len(c) == 1 and "champion" not in t:
            return [], n   # "Game 2" of a series, and the rest of the series is not there
    if len(c) < 2:
        return c, n
    if year <= 2002 and re.search(r"finals?\b|championship", t):
        return [e for e in c if e["note"].endswith("Final")], n
    # The 2022 small-college videos number every game of the bracket, so their numbers only give the order.
    bracket = year == 2022 and re.search(r"d(ii|iii) .*championship game \d", t) and "final" not in t
    if "no-hitter" in t:
        c = [e for e in c if min(x["runs"] for x in e["teams"]) == 0]
    elif "opening game" in t:
        c = c[:1]
    elif re.search(r"winner-take-all|deciding|regional finals?\b|semifinal", t):
        if "semifinal" in t and n:
            c = c[-2:][n - 1:n]
        else:
            c = c[-1:]
    elif n and not bracket and (st == "super" or re.search(r"finals? |series|championship game \d", t)):
        named = [e for e in c if re.search(rf"game {n}\b", e["note"], re.I)]
        last = [e for e in c if (c[-1]["date"] - e["date"]).days <= 3]
        c = named if len(named) == 1 else last[n - 1:n]
    return c, n


def match_all(videos, events):
    """Returns {video id: event}. A video that could still be more than one game is left unmatched."""
    result, waiting, index = {}, [], by_team(events)
    for v in videos:
        c, n = candidates(v, index)
        if len(c) == 1:
            result[v["id"]] = c[0]
        elif c:
            waiting.append((n, v, c))
    # One uploader rarely posts a game twice, so what is left over can settle the rest.
    groups = {}
    for n, v, c in waiting:
        used = {result[o["id"]]["id"] for o in videos if o["ch"] == v["ch"] and o["id"] in result}
        left = [e for e in c if e["id"] not in used]
        groups.setdefault((v["ch"], tuple(e["id"] for e in left)), []).append((n, v, left))
    for (ch, ids), vs in groups.items():
        if ids and len(ids) == len(vs) and len({n for n, _, _ in vs}) == len(vs):
            for i, (n, v, left) in enumerate(sorted(vs, key=lambda x: x[0])):
                result[v["id"]] = left[i]
    return result


# ---- channels ----
def d1_channels(video, event):
    title = video["title"]
    year = event["date"].year if event else title_year(title) or 2026
    names = [t["name"] for t in event["teams"]] if event else (sides(title) or [])
    confs = [conference(n, year) for n in names]
    out = {c for c in confs if c}
    # Oregon State after the Pac-12 split, and Miami before the ACC, were independents but power programs.
    power = [bool(c) or norm(n) == "oregon st"
             or (norm(n) == "miami" and year < 2005) for c, n in zip(confs, names)]
    if len(power) == 2:
        out.add("Power 5" if all(power) else "Mid Majors")
    st = stage(title) or (stage(event["note"]) if event else None)
    day = title_date(title)
    if not st and day and day.year >= 1999 and (day.month, day.day) >= (6, 15):
        st = "cws"   # from mid-June on, Omaha is the only place left playing
    elif not st and day and day.year >= 2000 and tournament_time(day):
        # Regionals start on the first Friday from May 29 on, and super regionals a week later.
        friday = dt.date(day.year, 5, 29)
        friday += dt.timedelta((4 - friday.weekday()) % 7)
        st = {0: "regional", 1: "super"}.get((day - friday).days // 7)
    if st:
        out.add({"super": "Super Regionals", "regional": "Regionals", "cws": "World Series"}[st])
    if event:
        a, b = (t["runs"] for t in event["teams"])
        if abs(a - b) == 1 or event["inn"] > 9:
            out.add("Instant Classics")
        if min(a, b) >= 9:
            out.add("Shootouts")
        if a + b <= 3:
            out.add("Pitchers' Duels")
    if re.search("no-hitter|perfect game", title, re.I):
        out.add("Instant Classics")
    return out
