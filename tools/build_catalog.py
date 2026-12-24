"""Builds app/assets/games.js: the list of full college baseball games the app plays.

Run it again any time to pick up new games:   python tools/build_catalog.py
Only titles, lengths and links are collected. No video is downloaded.
"""
import datetime as dt
import http.client
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import build_pros
import scores
import special

OUT = Path(__file__).resolve().parent.parent / "app" / "assets" / "games.js"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140 Safari/537.36"
MIN_MINUTES = 80
MAX_MINUTES = 420

# Every upload of these channels is checked.
CHANNELS = {
    "NCAAChampionships": "ncaa", "ACCDigitalNetwork": "ncaa", "Big12Conference": "ncaa", "BTN": "ncaa",
    "FloCollegeBaseball": "flo", "PeachBeltConference": "d2", "MiddleAtlanticConf": "d3",
    "hiuroyals": "naia", "TAMUVAthletics": "naia", "xsportsnetwork": "naia", "ocustars": "naia",
    "CMUEagles": "naia", "BellevueBruins": "naia",
    "SNSNSports": "summer", "NashuaETV": "summer", "NewportGulls": "summer", "ButlerBlueSox": "summer",
    "capecodbaseballleague1887": "cape", "HyannisHarborHawks": "cape", "ChathamAnglers": "cape",
    "TheBourneBraves": "cape", "FalmouthCommodores": "cape",
}
# People who post old broadcasts of many sports. A video counts only if its teams and date fit a college game.
FANS = ["collegesportsarchive", "ThisIsWhereYouFindBaseball", "vwm8534", "GeauxFightinVids_", "utexgrad", "5150Sooners",
        "volfreak", "tigertv2464", "ARSPORTS668", "sheba021baseball4", "cylonwolf", "ProfHenryT", "sports4107",
        "becamediasfsu", "GamecockRepeats-dl2mm", "game_tapes", "robbyb9638", "clintcapone4556", "Rontype", "NationalSportsArchive",
        "Tyrannis07", "lancesmall8240", "randybobb8021", "planetgator23", "J-G1955", "USAFGamecocks21", "JamesL1940", "wolfvols",
        "madmanmac4", "brahdukes", "KansasSportsHistory"]
SAYS_BASEBALL = re.compile(r"\bbas(?!ket)\w*ball|college world series|\bcws\b|regional|omaha|\bvs\.? .*\bgame [123]$", re.I)
ALL_BASEBALL = {"ThisIsWhereYouFindBaseball", "sheba021baseball4"}
PLAYLISTS = ["PL9ONwqcmdIHBkULHn7Bsud4Wz3CEp_HIi", "PLNbBj4TorBWdJR4SdBG-PQemmfWSWhP5X"]
# A wider search of YouTube. These only count when teams and date match a real game.
SEARCHES = [f"college baseball full game {y}" for y in range(2010, 2027) if y != 2020] + [
    f"{c} baseball full game replay {y}" for c in ("SEC", "ACC", "Big 12", "Big Ten") for y in (2024, 2025, 2026)] + [
    "NCAA baseball regional full game", "NCAA baseball super regional full game", "College World Series full game",
    "SEC baseball tournament full game", "college baseball full game no-hitter", "CWS full game classic"] + [
    # The older decades and the Dead Bat years have the fewest games, so each year is searched by name.
    f"{y} {w}" for y in range(1980, 2015) for w in ("College World Series full game", "NCAA baseball regional full game")] + [
    f"{y} {w}" for y in range(2009, 2015) for w in ("SEC baseball full game", "ACC baseball full game", "Big 12 baseball full game",
                                                  "super regional baseball full game", "college baseball full broadcast")]
# Titles that leave out something the matching needs. The rest was settled from the videos themselves.
BETTER_TITLES = {
    "gJNaTjO5hE8": "2018 NCAA Baseball Gainesville Super Regional Game 3 Auburn vs Florida",
    "gYLfNroIlJg": "2018 NCAA Baseball Austin Super Regional Tennessee Tech vs Texas",
    "HUyc5P5ADa0": "2024 Florida vs. Clemson Baseball Super Regional Game 2",
    "VbCzyX3ojW0": "Belmont vs #24 Alabama NCAA Baseball (4-12-2022)",
    "lzUOTFz_hAc": "North Carolina vs #3 Virginia Tech NCAA Baseball (5-27-2022)",
    "QcSIm37kCEk": "1994 College World Series Oklahoma vs Arizona State (6-9-1994)",
    "ZUP490LhCMM": "Kansas vs Oklahoma State (5-8-2021, Justin Campbell no-hitter)",
    "IJNJOX6j2Ig": "2011 NCAA Tallahassee Super Regional Game 3 Texas A&M vs Florida State (6-13-2011)",
    "0ayu7ZhKV2g": "Texas A&M vs Texas (5-20-2011)",
    "cUDshrYeydA": "East Tennessee State vs Louisville (5-30-2025)",
    "ZGtrgtWuTYg": "Cal State Bakersfield vs UC Santa Barbara (5-16-2025)",
    "CeIoKgWrQ2I": "UT Rio Grande Valley vs TCU (3-1-2016)",
}
# Half a game, one that is already inside a longer video from the same uploader, and one with the wrong day in its title.
LEAVE_OUT = {"3nYcDgHExJQ", "RsZiM1NxE7c", "0t7216_TxGc"}
# Videos the filters would turn away, and where they belong: the High School All-American Game, and the 1984 Olympic
# team, which was made up of college players.
HAND_PICKED = {"sbdV_vL4HmA": "hs", "0kyq5tY_nlw": "summer"}
# This uploader has thousands of pro games too, and titles them all "Team vs Team (month-day-year)".
EVERY_LEVEL = "ThisIsWhereYouFindBaseball"
# Cities with both a minor league club and a college. Two of them against each other is a minor league game.
MINORS = {scores.norm(c) for c in (
    "Akron,Arkansas,Augusta,Binghamton,Binghampton,Bowling Green,Buffalo,Charleston,Charlotte,Columbus,Durham,Fresno,Greensboro,"
    "Hartford,Indianapolis,Iowa,Jacksonville,Las Vegas,Lexington,Louisville,Lynchburg,Memphis,Midland,Nashville,New Hampshire,"
    "New Orleans,Norfolk,Oklahoma City,Omaha,Portland,Richmond,Rochester,Sacramento,Salem,Springfield,Syracuse,Toledo,Tulsa,"
    "West Virginia,Wichita,Winston-Salem").split(",")}
# These channels also stream local school games, so the title has to name the right team.
MUST_SAY = {"xsportsnetwork": r"naia|ut southern", "SNSNSports": r"unicorns|futures", "NashuaETV": r"silver knights|fcbl"}
NOT_WANTED = re.compile(
    r"\dth inning ?-|\bsecn takeover\b|(?:game \d|college world series) replay$|\bbig 12 today\b|\bsunset league\b|\bpodcast\b|"
    r"softball|women|high school|\bhs\b|little league|babe ruth|legion|preview|interview|"
    r"\b1[0-9]u\b|highlights?|press conference|football|basketball|final four|march madness|hockey|volleyball|soccer|lacrosse|gymnastics|wrestling|golf|"
    r"audio only|360 cam|middle school|\bjv\b|juniors|part (2|two)\b|every .*pitch|hours of|wcws|bowl\b|radio|reaction|watch party|simulat|mlb the show|\baaa\b|triple a|show\b|podcast|selection|recap|ceremony|all-star|inspiration academy",
    re.I)


def get(url, timeout=25, must_have="", tries=3):
    """Fetches a page, trying again when YouTube sends an incomplete one."""
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA, "Accept-Language": "en-US", "Cookie": "SOCS=CAI"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                page = r.read().decode("utf-8", "replace")
            if must_have in page:
                return page
            error = ValueError("incomplete page")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404):
                raise
            error = e
        except Exception as e:
            error = e
        time.sleep(1.5 * (attempt + 1))
    raise error


def minutes(text):
    total = 0
    for part in text.split(":"):
        total = total * 60 + int(float(part))
    return total // 60


def walk(node):
    """Yield every videoRenderer inside YouTube's page data."""
    if isinstance(node, dict):
        if "videoRenderer" in node:
            yield node["videoRenderer"]
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def lockups(node, videos, more):
    """Playlist pages use a different layout: collect their videos and the links to further pages."""
    if isinstance(node, dict):
        v = node.get("lockupViewModel")
        if v:
            text = json.dumps(v)
            length = re.search(r'"text": "(\d+:[\d:]+)"', text)
            by = re.search(r'"canonicalBaseUrl": "/@([^"]+)"', text)
            title = v.get("metadata", {}).get("lockupMetadataViewModel", {}).get("title", {}).get("content", "")
            if length:
                videos[v["contentId"]] = (title.strip(), minutes(length[1]), by and by[1])
        if "token" in node.get("continuationCommand", {}):
            more.append(node["continuationCommand"]["token"])
        for x in node.values():
            lockups(x, videos, more)
    elif isinstance(node, list):
        for x in node:
            lockups(x, videos, more)


def playlist(pid):
    page = get("https://www.youtube.com/playlist?list=" + pid, must_have="var ytInitialData")
    key = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', page)[1]
    client = {"clientName": "WEB", "clientVersion": re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', page)[1], "hl": "en"}
    videos, more, done = {}, [], set()
    lockups(json.loads(re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S)[1]), videos, more)
    while True:
        new, before = [t for t in more if t not in done], len(videos)
        for token in new:
            done.add(token)
            req = urllib.request.Request(
                "https://www.youtube.com/youtubei/v1/browse?key=" + key,
                data=json.dumps({"context": {"client": client}, "continuation": token}).encode(),
                headers={"User-Agent": UA, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                lockups(json.load(r), videos, more)
        if len(videos) == before:
            return videos


def list_of(job):
    """All long, baseball-looking videos in a playlist, or in a channel's uploads."""
    name, group = job
    try:
        pid = name
        if group != "list":
            pid = "UU" + re.search(r'"externalId":"UC([^"]+)"', get("https://www.youtube.com/@" + name, must_have="externalId"))[1]
        videos = playlist(pid)
    except Exception as e:
        print(f"  skipped {name}: {e}", file=sys.stderr)
        return []
    found = []
    for vid, (title, length, by) in videos.items():
        title = BETTER_TITLES.get(vid, title)
        if vid in HAND_PICKED:
            found.append({"t": "yt", "id": vid, "title": title, "min": length, "g": HAND_PICKED[vid], "ch": name})
            continue
        if not (90 if group in ("list", "fan") and name != EVERY_LEVEL else MIN_MINUTES) <= length <= MAX_MINUTES or NOT_WANTED.search(title):
            continue
        g = group
        if name == "GamecockRepeats-dl2mm":   # a South Carolina fan, who just says Carolina
            title = re.sub(r"(?<!North )(?<!South )(?<!Coastal )(?<!East )\bCarolina\b", "South Carolina", title)
        if group == "list":
            name, g = by or "", CHANNELS.get(by, "fan")
        if g in ("ncaa", "flo", "naia", "d2", "d3") and not re.search(r"baseball|world series|\bcws\b", title, re.I):
            continue
        if not re.search(r"\b(vs?\.?|versus|at)\b|@|world series|championship", title, re.I):
            continue
        found.append({"t": "yt", "id": vid, "title": title, "min": length, "g": g, "ch": name})
    return found


def wide_search(query):
    try:
        page = get("https://www.youtube.com/results?sp=EgIYAg%3D%3D&search_query=" + urllib.parse.quote(query),
                   must_have="var ytInitialData")
        data = json.loads(re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S)[1])
    except Exception as e:
        print(f"  skipped search '{query}': {e}", file=sys.stderr)
        return []
    found = []
    for v in walk(data):
        title = "".join(r["text"] for r in v.get("title", {}).get("runs", []))
        length = v.get("lengthText", {}).get("simpleText")
        by = re.search(r'"canonicalBaseUrl": "/@([^"]+)"', json.dumps(v.get("ownerText", {})))
        if length and by and 90 <= minutes(length) <= MAX_MINUTES and not NOT_WANTED.search(title):
            group = CHANNELS.get(by[1], "wide")
            if group != "wide" and not re.search(r"baseball|college world series|\bcws\b", title, re.I):
                continue
            found.append({"t": "yt", "id": v["videoId"], "title": title.strip(), "min": minutes(length), "g": group, "ch": by[1]})
    return found


def embeddable(ids):
    """True when YouTube lets other apps play the video, False when it says no, None when it gave no clear answer.

    One connection is kept open for the whole batch, because opening one per video makes YouTube stall."""
    answers, line = {}, None
    for vid in ids:
        answers[vid] = None
        for attempt in range(3):
            try:
                line = line or http.client.HTTPSConnection("www.youtube.com", timeout=10)
                line.request("GET", "/oembed?format=json&url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3D" + vid,
                             headers={"User-Agent": UA, "Cookie": "SOCS=CAI"})
                reply = line.getresponse()
                reply.read()
                if reply.status in (200, 400, 401, 403, 404):
                    answers[vid] = reply.status == 200
                    break
            except (OSError, http.client.HTTPException):
                pass
            if line:
                line.close()
            line = None
            time.sleep(1 + attempt)
    if line:
        line.close()
    return answers


ARCHIVE_QUERIES = [
    'title:(baseball) AND title:(vs OR versus OR v OR at) AND mediatype:movies '
    'AND item_size:[500000000 TO 20000000000]',
    '(subject:"college baseball" OR subject:"cape cod baseball league" OR subject:"cape cod baseball" '
    'OR subject:"ncaa baseball" OR subject:"summer collegiate") AND mediatype:movies '
    'AND item_size:[500000000 TO 20000000000]',
    'title:(gatemen OR anglers OR whitecaps OR kettleers OR mariners OR firebirds OR commodores OR '
    '"harbor hawks") AND title:(vs) AND mediatype:movies AND subject:(baseball) '
    'AND item_size:[500000000 TO 20000000000]',
    'title:("brockton rox" OR bravehearts OR "silver knights" OR "lake monsters" OR "newport gulls" OR '
    '"mystic schooners" OR leprechauns OR "big train" OR fcbl OR necbl) AND mediatype:movies '
    'AND item_size:[500000000 TO 20000000000]',
]
CAPE = re.compile(r"gatemen|anglers|whitecaps|kettleers|firebirds|commodores|harbor hawks|cape cod", re.I)
# Each small-college uploader is listed by name, because a loose search also finds high schools.
SMALL = [
    ("summer", r"brockton rox|bravehearts|silver knights|lake monsters|sea unicorns|newport gulls|mystic schooners|"
               r"leprechauns|big train|\bfcbl\b|\bnecbl\b|prospect league|northwoods"),
    ("juco", r"brookdale|jersey blues|\bdsc\b|daytona state|raptors|csm hawks|csm baseball|cavalier baseball|"
             r"yavapai|avery point|chesapeake college"),
    ("d2", r"csu east bay|monterey bay"),
    ("d3", r"\bulv\b|la verne|whittier|occidental|redlands|waynesburg|beloit|bridgewater state|umass boston|babson|"
           r"umf baseball|carleton"),
]
SMALL = [(k, re.compile(r, re.I)) for k, r in SMALL]


def text(v):
    return " ".join(v) if isinstance(v, list) else str(v or "")


def archive_items():
    items = {}
    for q in ARCHIVE_QUERIES:
        url = ("https://archive.org/advancedsearch.php?q=" + urllib.parse.quote(q) +
               "&fl[]=identifier&fl[]=title&fl[]=subject&fl[]=description&rows=5000&output=json")
        for d in json.loads(get(url, 40))["response"]["docs"]:
            items[d["identifier"]] = d
    keep = []
    for d in items.values():
        title = text(d.get("title"))
        tags = title + " " + text(d.get("subject"))
        if not re.search(r"\b(vs?\.?|versus|at)\b", title, re.I) or NOT_WANTED.search(title):
            continue
        if d["identifier"].startswith("youtube") or re.search(r"academy|high school", title, re.I):
            continue
        group = "cape" if CAPE.search(title) else next((k for k, r in SMALL if r.search(title)), None)
        if group:
            keep.append((d["identifier"], title, group))
    return keep


def seconds(value):
    value = str(value or 0)
    try:
        if ":" in value:
            total = 0
            for p in value.split(":"):
                total = total * 60 + float(p)
            return total
        return float(value)
    except ValueError:
        return 0


def archive_game(item):
    ident, title, group = item
    try:
        meta = json.loads(get("https://archive.org/metadata/" + urllib.parse.quote(ident), 30))
    except Exception:
        return None
    if meta.get("is_dark") or meta.get("metadata", {}).get("access-restricted-item") == "true":
        return None
    files = [f for f in meta.get("files", [])
             if f["name"].lower().endswith(".mp4") and MIN_MINUTES * 60 <= seconds(f.get("length")) <= MAX_MINUTES * 60]
    if not files:
        return None
    # Prefer archive.org's own web-ready h.264 copy; otherwise the smallest mp4.
    files.sort(key=lambda f: (not f.get("format", "").lower().startswith("h.264"), int(f.get("size", 0))))
    f = files[0]
    return {"t": "ia", "id": ident, "f": f["name"], "title": re.sub(r"\s*#\w+", "", title).strip(),
            "min": int(seconds(f["length"]) // 60), "g": group, "ch": "archive.org"}


NAMES = {"d2": "Division II", "d3": "Division III", "naia": "NAIA", "juco": "Junior College",
         "cape": "Cape Cod League", "summer": "Summer Ball", "hs": "High School"}
ORDER = ["Totally Random", special.GREATEST_NAME, "Instant Classics", special.CINDERELLA_NAME, "World Series", "Super Regionals", "Regionals", "Conference Tournaments",
         "Rivalry Games", "Extra Innings", "Shootouts", "Pitchers' Duels", "Future Big Leaguers", "Future All-Stars",
         "Midweek Games", "Quick Games", "The 1980s", "The 1990s", "The 2000s", "The 2010s", "The 2020s",
         "Gorilla Ball", "BESR Era", "Dead Bat Era", "Live Ball Era", "Power 5", "Mid Majors",
         "SEC", "ACC", "Big 12", "Big Ten", "Pac-12", "Division II", "Division III", "NAIA", "Junior College",
         "High School", "Cape Cod League", "Summer Ball"]
COLLEGE = ("ncaa", "d2", "d3", "naia", "juco")
# First season of each era. BESR bat limits were required from 2000, BBCOR bats from January 2011 (less pop), and
# Division I went to the flat-seamed ball in 2015, which brought the home runs back.
ERAS = [(2015, "Live Ball Era"), (2011, "Dead Bat Era"), (2000, "BESR Era"), (0, "Gorilla Ball")]
RIVALS = {frozenset(scores.norm(t) for t in pair.split("/")) for pair in (
    "Texas/Texas A&M,Texas/Oklahoma,Texas/Texas Tech,Texas/TCU,Texas/Rice,Texas A&M/LSU,Oklahoma/Oklahoma State,Clemson/South Carolina,"
    "Florida/Florida State,Florida/Miami,Florida State/Miami,Florida/Georgia,Georgia/Georgia Tech,Georgia/Auburn,Alabama/Auburn,"
    "Alabama/LSU,Alabama/Tennessee,LSU/Ole Miss,LSU/Mississippi State,LSU/Tulane,LSU/Arkansas,LSU/Louisiana,Ole Miss/Mississippi State,"
    "Ole Miss/Southern Miss,Mississippi State/Southern Miss,Ole Miss/Arkansas,Tennessee/Vanderbilt,Kentucky/Louisville,"
    "Missouri/Arkansas,Missouri/Kansas,Kansas/Kansas State,North Carolina/NC State,North Carolina/Duke,Duke/NC State,"
    "Wake Forest/NC State,Virginia/Virginia Tech,Virginia/Maryland,Oregon/Oregon State,Washington/Washington State,"
    "UCLA/Southern California,UCLA/USC,Stanford/California,Arizona/Arizona State,Cal State Fullerton/Long Beach State,Rice/Houston,"
    "Michigan/Ohio State,Michigan/Michigan State,Indiana/Purdue,Iowa/Iowa State,Iowa/Nebraska,Nebraska/Creighton,Illinois/Northwestern,"
    "Coastal Carolina/South Carolina,Louisiana/Louisiana Tech,Wichita State/Oklahoma State,West Virginia/Pittsburgh,"
    "BYU/Utah,East Carolina/NC State,East Carolina/North Carolina").split(",")}


D2 = re.compile(r"\bD ?II\b|division ii\b|gulf south|\bsac baseball|peach belt|lone star conf|sunshine state|"
                r"sf state|csu san marcos|dominguez", re.I)
SUMMER_CLUBS = re.compile(r"sharks|blowfish|mustangs vs peninsula|pilots|winter garden|leesburg|deland|snappers|"
                          r"coastal plain|\bcpl\b|savannah bananas|macon bacon", re.I)
CAPE_CLUBS = ["wareham|gatemen", "chatham|anglers", "brewster|whitecaps", "cotuit|kettleers", "harwich|mariners",
              "orleans|firebirds", "falmouth|commodores", "hyannis|harbor hawks", "bourne|braves", r"yarmouth|red sox|\by-?d\b"]


MLB_CITIES = {"san diego", "cincinnati", "houston", "pittsburgh", "arizona", "minnesota", "washington", "texas",
              "california", "milwaukee", "kansas city", "miami", "florida"}


def sort_into_channels(games):
    games = [g for g in games if g["id"] not in LEAVE_OUT]
    for g in games:
        g["title"] = BETTER_TITLES.get(g["id"], g["title"])
    ids = {g["id"] for g in games if g["g"] != "hs"}
    school = [g for g in games if g["g"] == "hs" and g["id"] not in ids and (
        g["id"] in HAND_PICKED or high_school.wanted(g["title"], True))]
    games = [g for g in games if g["g"] != "hs"]
    today = dt.date.today()
    for g in games:
        if g["g"] in ("ncaa", "flo", "fan"):
            if re.search(r"\bD ?III\b|division iii\b", g["title"], re.I):
                g["g"] = "d3"
            elif D2.search(g["title"]):
                g["g"] = "d2"
    d1 = [g for g in games if g["g"] in ("ncaa", "flo", "fan", "wide")]
    years = {scores.title_year(g["title"]) for g in games if g["g"] in ("ncaa", "flo", "fan", "wide", "d2", "d3")} - {None}
    years = {y for y in years if y <= today.year}
    first, small = scores.load_events(years, today)
    known = {n for es in first.values() for e in es for t in e["teams"] for n in t["names"]}
    # Regular-season scores are fetched only for the days a video of two college teams names.
    days = set()
    for g in d1:
        day, two = scores.title_date(g["title"]), scores.sides(g["title"])
        if day and 2 <= day.month <= 6 and 2010 <= day.year and day <= today and two and all(t in known for t in two):
            days.add(day)
    d1_events, small = scores.load_events(years, today, days)
    known = {n for es in d1_events.values() for e in es for t in e["teams"] for n in t["names"]}
    found = scores.match_all(d1, d1_events)
    for div in small:
        found.update(scores.match_all([g for g in games if g["g"] == div and g["t"] == "yt"], small[div]))

    keep = []
    for g in games:
        if not re.search(MUST_SAY.get(g["ch"], ""), g["title"], re.I) or NOT_WANTED.search(g["title"]):
            continue
        title, e = g["title"], found.get(g["id"])
        if g["g"] == "ncaa" and not re.search(r"baseball|world series|\bcws\b", title, re.I):
            continue
        two = scores.sides(title)
        college = bool(two) and all(t in known for t in two)
        if g["g"] == "flo":
            g["g"] = "ncaa" if college else "summer" if SUMMER_CLUBS.search(title) else "drop"
        elif g["g"] in ("fan", "wide"):
            says = SAYS_BASEBALL.search(title) or g["ch"] in ALL_BASEBALL
            if e:
                # The same schools also play football and basketball, so a title that never says baseball
                # needs a full date in baseball season, outside the weeks of the basketball tournaments.
                day = scores.title_date(title)
                a, b = (scores.conference(t["name"], e["date"].year) for t in e["teams"])
                ok = says or (day == e["date"] and (day >= dt.date(day.year, 4, 10) or
                                                    (a != b and day < dt.date(day.year, 3, 8))))
            else:
                year, day = scores.title_year(title) or 0, scores.title_date(title)
                everything = g["ch"] == EVERY_LEVEL
                # Summer and fall dates, or two big-league cities, mean a professional game.
                if (day and not 1 < day.month < 7) or (
                        two and set(two) <= MINORS if everything else g["ch"] in ALL_BASEBALL and two and set(two) <= MLB_CITIES):
                    g["g"] = "drop"
                    continue
                # Before online scoreboards there is nothing to match, so the title has to be clear.
                ok = g["g"] == "fan" and says and college and (
                    year < 2010 or (everything and day) or re.search(r"college|ncaa|cws|regional|baseball", title, re.I))
            g["g"] = "ncaa" if ok else "drop"
        if g["g"] != "drop":
            keep.append(g)
    keep = playable(keep, "--sort-only" not in sys.argv)
    streamed = broadcast_dates(keep)
    school = high_school.no_repeats(playable(school, "--sort-only" not in sys.argv))
    for g in school:   # kept out of Totally Random, which is for college ball
        g["on"] = ["High School"]
        if scores.title_year(g["title"]):
            g["y"] = scores.title_year(g["title"])
    return label(no_repeats(keep, found, streamed), found, streamed) + school


def no_repeats(games, found, streamed):
    """Keeps one video of each real game. Official uploads win, then the longer video."""
    official = set(CHANNELS) | {"archive.org"}
    games.sort(key=lambda g: (g["id"] not in found, g["ch"] not in official, -g["min"]))
    seen, kept, covered, hosts = set(), [], {}, {}
    for g in games:
        title, e = g["title"], found.get(g["id"])
        two, day, year = scores.sides(title), scores.title_date(title), scores.title_year(title)
        number = re.search(r"\bgame (\d+|one|two|three)\b", title, re.I)
        number = number[1].lower() if number else ""
        keys = {("title", g["ch"], re.sub(r"\W+", "", title.lower()), g["min"])}
        if g["g"] == "cape":
            two = [c for c in CAPE_CLUBS if re.search(c, title, re.I)]
            two = two if len(two) == 2 else None
        if g["g"] in ("cape", "summer") and two:
            # Two clubs often stream the same game. One club twice in a day is a doubleheader if the numbers differ.
            clubs = frozenset(two if g["g"] == "cape" else (t.split()[0] for t in two))
            when = day or streamed.get(g["id"])
            if when:
                match = ("stream", clubs, str(when))
                if hosts.setdefault(match, g["ch"]) != g["ch"] or (match, number) in seen:
                    continue
                seen.add((match, number))
                day = None
        teams = frozenset(two) if two else None
        if e:
            keys.add(("game", e["id"]))
            teams = frozenset(scores.norm(t["name"]) for t in e["teams"])
            keys.add(("day", teams, e["date"], ""))
            if number and day:   # doubleheaders
                keys.discard(("day", teams, e["date"], ""))
        elif teams and day:
            keys.add(("day", teams, day, number))
            # A game finished after midnight or the next day is sometimes dated a day late.
            if g["g"] == "ncaa" and (day.year >= 2010 or day.year <= 2002) and day.month in (5, 6) and (
                    ("day", teams, day - dt.timedelta(1), "") in seen):
                continue
        elif teams and g["g"] in ("ncaa", "d2", "d3"):
            if year:
                keys.add(("year", teams, year, scores.stage(title), number))
            # The same teams in the same round, already here from somebody else: it could be the same game.
            if any(t == teams and (not year or y == year) and (not year or st == scores.stage(title)) and chs - {g["ch"]}
                   for (t, y, st), chs in covered.items()):
                continue
        if keys & seen:
            continue
        seen |= keys
        if teams:
            covered.setdefault((teams, e["date"].year if e else year,
                                scores.stage(title) or (scores.stage(e["note"]) if e else None)), set()).add(g["ch"])
        kept.append(g)
    return kept


def label(games, found, streamed):
    for g in games:
        e = found.get(g["id"])
        g["on"] = ["Totally Random"]
        year = e["date"].year if e else scores.title_year(g["title"]) or int(streamed.get(g["id"], "0")[:4])
        if year:
            g["y"] = year   # the player uses this to mix old and new games
        g["on"] += sorted(c for c in scores.d1_channels(g, e) if c in ORDER) if g["g"] == "ncaa" else [NAMES[g["g"]]]
        if e:
            a, b = sorted(e["teams"], key=lambda t: -t["runs"])
            g["final"] = f"{a['name']} {a['runs']}, {b['name']} {b['runs']}" + (f" ({e['inn']} innings)" if e["inn"] > 9 else "")
            g["date"] = f"{e['date']:%B} {e['date'].day}, {e['date'].year}"
            g["box"], g["src"] = e["box"], e["src"]
        if g["g"] in COLLEGE:
            g["on"] += [c for c in extras(g, e) if c not in g["on"]]
    return games


def extras(g, e):
    """The decade, the era and the fun channels a college game belongs on."""
    out, year = [], g.get("y")
    if year:
        out += [f"The {year // 10 * 10}s"] * (year >= 1980) + [next(name for first, name in ERAS if year >= first)]
    names = [t["name"] for t in e["teams"]] if e else scores.sides(g["title"]) or []
    round_, note = scores.stage(g["title"]) or (scores.stage(e["note"]) if e else None), e["note"] if e else ""
    league = not round_ and (re.search(r"tournament", note, re.I) or (
        re.search(r"tournament|conference championship", g["title"], re.I) and
        not re.search(r"ncaa|naia|national|opening round|invitational", g["title"], re.I)))
    if league and "invitational" not in note.lower():
        out.append("Conference Tournaments")
    if frozenset(map(scores.norm, names)) in RIVALS:
        out.append("Rivalry Games")
    if e and e["inn"] > 9:
        out.append("Extra Innings")
    if g["g"] == "ncaa" and g["min"] <= 150:
        out.append("Quick Games")
    if e and g["g"] == "ncaa" and not round_ and not league and e["date"].weekday() in (1, 2) and e["date"].month < 6:
        a, b = (scores.conference(n, year) for n in names)
        if not a or a != b:
            out.append("Midweek Games")   # a Tuesday or Wednesday against a team from another league
    if g["g"] == "ncaa":
        out += special.channels(g, e, names, bool(round_) or scores.tournament_time(scores.title_date(g["title"])))
    return out


def add_future_pros(games):
    people, info = build_pros.build(games)
    for g in games:
        if g["g"] == "ncaa" and g["id"] in info:
            big = [people[i] for team in info[g["id"]] for i in team[2] if len(people[i]) > 5]
            if len(big) >= 10:
                g["on"].append("Future Big Leaguers")
            if any(a[0] in ("AS", "MVP", "CY") for p in big for a in p[5]):
                g["on"].append("Future All-Stars")


def broadcast_dates(games):
    """The day each undated Cape or summer game was streamed, looked up once per video.

    Both clubs often stream the same game, and the day is the only way to tell."""
    path = scores.CACHE / "dates.json"
    known = json.loads(path.read_text()) if path.exists() else {}
    ask = [g["id"] for g in games if g["g"] in ("cape", "summer") and g["t"] == "yt"
           and not scores.title_date(g["title"]) and g["id"] not in known]

    def look(vid):
        req = urllib.request.Request(
            "https://www.youtube.com/youtubei/v1/player?prettyPrint=false",
            data=json.dumps({"context": {"client": {"clientName": "WEB", "clientVersion": "2.20261201.00.00", "hl": "en"}},
                             "videoId": vid}).encode(),
            headers={"User-Agent": UA, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                info = json.load(r).get("microformat", {}).get("playerMicroformatRenderer", {})
        except Exception:
            return None
        when = info.get("liveBroadcastDetails", {}).get("startTimestamp") or info.get("publishDate")
        if not when:
            return None
        when = dt.datetime.fromisoformat(when.replace("Z", "+00:00"))
        return str((when.astimezone(dt.timezone.utc) - dt.timedelta(hours=5)).date())

    with ThreadPoolExecutor(8) as pool:
        known.update((v, d) for v, d in zip(ask, pool.map(look, ask)) if d)
    path.write_text(json.dumps(known))
    return known


def playable(games, fresh):
    """Drops videos YouTube will not play inside other apps. Without a clear answer, the last known one is kept."""
    path = scores.CACHE / "playable.json"
    known = json.loads(path.read_text()) if path.exists() else {}
    ask = [g["id"] for g in games if g["t"] == "yt" and (fresh or g["id"] not in known)]
    unclear = 0
    with ThreadPoolExecutor(8) as pool:
        for answers in pool.map(embeddable, [ask[i::8] for i in range(8)]):
            unclear += sum(ok is None for ok in answers.values())
            known.update((vid, ok) for vid, ok in answers.items() if ok is not None)
    if unclear:
        print(f"  YouTube gave no clear answer for {unclear} of {len(ask)} videos, so those were kept as they were.")
    path.write_text(json.dumps(known))
    return [g for g in games if g["t"] == "ia" or known.get(g["id"], True)]


def collect():
    scores.CACHE.mkdir(exist_ok=True)
    jobs = [*CHANNELS.items(), *((f, "fan") for f in FANS), *((p, "list") for p in PLAYLISTS)]
    with ThreadPoolExecutor(14) as pool:
        lists = pool.map(list_of, jobs)
        wide = pool.map(wide_search, SEARCHES)
        # Archive.org files do not change, so each one is looked up only once.
        path = scores.CACHE / "archive.json"
        known = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        items = archive_items()
        new = [i for i in items if i[0] not in known]
        known.update((i[0], g) for i, g in zip(new, pool.map(archive_game, new)) if g)
        path.write_text(json.dumps(known), encoding="utf-8")
        archive = [known[i[0]] for i in items if i[0] in known]
        videos = {}
        for found in [*wide, *reversed([*lists])]:   # the most trusted source of a video wins
            videos.update((v["id"], v) for v in found)
    return list(videos.values()) + archive + high_school.collect()


def main():
    global high_school
    import high_school   # here, because it uses this file too
    raw = scores.CACHE / "found.json"
    if "--sort-only" in sys.argv:   # quick rerun after changing the channel rules
        found = json.loads(raw.read_text(encoding="utf-8"))
    else:
        found = collect()
        # YouTube's search leaves out different videos every time, so earlier finds are remembered.
        # Ones that were taken down are dropped by playable().
        seen = {v["id"] for v in found}
        if raw.exists():
            found += [v for v in json.loads(raw.read_text(encoding="utf-8")) if v["id"] not in seen]
        raw.write_text(json.dumps(found), encoding="utf-8")
    games = sort_into_channels(found)
    if len(games) < 300:
        sys.exit(f"Only {len(games)} games found, so the old list was kept.")
    add_future_pros(games)
    for g in games:   # summer, small-college and high school titles often carry the date
        day = None if (g["g"] == "ncaa" and g["ch"] != EVERY_LEVEL) or "date" in g else scores.title_date(g["title"])
        if day and day <= dt.date.today():
            g["date"] = f"{day:%B} {day.day}, {day.year}"
    count = {c: sum(c in g["on"] for g in games) for c in ORDER}
    channels = [c for c in ORDER if count[c]]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(f"window.BUILT = \"{dt.date.today()}\";\nwindow.CHANNELS = " + json.dumps(channels) + ";\nwindow.GAMES = [\n" +
                   ",\n".join(json.dumps(g, ensure_ascii=False) for g in games) + "\n];\n", encoding="utf-8")
    build_pros.write(games)
    print(f"TOTAL {len(games)} games, {sum(g['min'] for g in games) / 1440:.0f} days of baseball")
    for c in ORDER:
        print(f"  {c}: {count[c]}")
    print("Great games without a full video:", "; ".join(special.missing(games)))
    print("With a real box score:", sum("box" in g for g in games))


if __name__ == "__main__":
    main()
