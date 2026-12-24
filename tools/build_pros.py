"""Adds the pro players to each game: app/assets/pros.js.

The players come from iplayedthatguy.com's two free lists (big leaguers and minor leaguers, with the seasons each
one was at a college). Its credits: Lahman Baseball Database, Chadwick Baseball Bureau, SportsDataverse, Retrosheet,
MLB. The lists are kept in tools/cache; delete them there to fetch new ones."""
import collections
import json
import re
import sys
import urllib.request

import scores

SITE = "https://iplayedthatguy.com/"
OUT = scores.CACHE.parent.parent / "app" / "assets" / "pros.js"
# Names in titles and box scores that the player lists spell another way.
ALSO = {"ulv": "La Verne", "university of la verne": "La Verne", "a and m victoria": "Texas A&M-Victoria",
        "uhv": "Houston-Victoria", "southern miss": "Southern Mississippi", "louisiana": "Louisiana (Lafayette)",
        "flagler": "Flagler College", "valley city": "Valley City State", "occidental college": "Occidental",
        "oxy": "Occidental", "point loma": "Point Loma Nazarene", "chapman": "Chapman University",
        "eastern conn st": "Eastern Connecticut State", "cal lutheran university": "Cal Lutheran",
        "southern ark": "Southern Arkansas", "marietta": "Marietta College", "bowling green": "Bowling Green State",
        "wingate": "Wingate University", "yhc": "Young Harris", "ollu": "Our Lady of the Lake",
        "viterbo": "Viterbo University", "central mo": "Central Missouri", "ill springfield": "Illinois-Springfield",
        "belmont": "Belmont University", "central connecticut": "Central Connecticut State",
        "ul monroe": "Louisiana-Monroe", "ut arlington": "Texas-Arlington", "ung": "North Georgia",
        "lenoir rhyne": "Lenoir-Rhyne University", "liberty": "Liberty University", "mcneese": "McNeese State",
        "university of redlands": "Redlands", "doane university": "Doane", "bridgewater st university": "Bridgewater State",
        "fitchburg st university": "Fitchburg State", "wis stevens point": "Wisconsin-Stevens Point",
        "wis whitewater": "Wisconsin-Whitewater", "waynesburg university yellow jackets": "Waynesburg",
        "allegheny college gators": "Allegheny", "st marys": "Saint Mary's (CA)"}
UPPER = {"lsu", "tcu", "ucla", "usc", "ucf", "byu", "smu", "vcu", "utsa", "unc", "nc", "uc", "ut", "fiu", "fau", "ulv",
         "uhv", "ollu", "cmu", "yhc", "gsw", "macu", "ung", "csu", "ucsb", "umbc", "unlv", "liu", "njit", "csm", "dsc",
         "uconn", "umf", "gc", "yd", "ulm", "etsu", "uab", "utrgv", "ccbc", "umass", "iup", "bc", "sf", "mcc", "jccc", "rcsj", "fcbl", "cms", "sfsc"}


# Summer clubs, found by nickname first and by town second. The channel's own club fills in a missing name.
CLUBS = [(n, re.compile(rf"\b(?:{a})\b", re.I), re.compile(rf"\b(?:{b})\b", re.I) if b else None) for n, a, b in (
    ("Wareham Gatemen", "gatem[ae]n", "wareham"), ("Chatham Anglers", "anglers", "chatham"),
    ("Brewster Whitecaps", "white ?caps", "brewster"), ("Cotuit Kettleers", "kettleers", "cotuit|cotiut"),
    ("Harwich Mariners", "mariners", "harwich"), ("Orleans Firebirds", "firebirds", "orleans"),
    ("Falmouth Commodores", "commodores?", "falmouth"), ("Hyannis Harbor Hawks", "harbor ?hawks", "hyannis"),
    ("Bourne Braves", "bourne braves|braves", "bourne"),
    ("Yarmouth-Dennis Red Sox", "y-?d red ?sox|red ?sox", "y[- ]?d|yarmouth[- ]dennis"),
    ("Newport Gulls", "gulls", "newport"), ("Norwich Sea Unicorns", "sea ?unicorns", "norwich"),
    ("Nashua Silver Knights", "silver knights", "nashua"), ("Danbury Westerners", "westerners", "danbury"),
    ("Mystic Schooners", "schooners", "mystic"), ("Ocean State Waves", "ocean state( waves)?", ""),
    ("Worcester Bravehearts", "bravehearts", "worcester"), ("North Adams SteepleCats", "steeple ?cats", "north adams"),
    ("Sanford Mainers", "mainers", "sanford"), ("New Britain Bees", "bees", "new britain"),
    ("Martha's Vineyard Sharks", "sharks", "martha.?s vineyard|vineyard"), ("Butler BlueSox", "butler blue ?sox", "butler"),
    ("North Shore Navigators", "navigators", "north shore"), ("Valley Blue Sox", "valley blue ?sox", ""),
    ("Vermont Mountaineers", "vermont mountaineers|mountaineers", ""), ("New Bedford Bay Sox", "bay sox", "new bedford"),
    ("Bristol Blues", "bristol blues", "bristol"), ("Manchester Silkworms", "silk ?worms", "manchester"),
    ("Vermont Lake Monsters", "lake monsters", ""), ("Pittsfield Suns", "suns", ""), ("Pittsfield Dukes", "pittsfield dukes", ""),
    ("Torrington Twisters", "twisters", "torrington"), ("Westfield Starfires", "starfires", "westfield"),
    ("Keene Swamp Bats", "swamp ?bats", "keene"), ("Plymouth Pilgrims", "pilgrims", "plymouth"),
    ("Upper Valley Nighthawks", "night ?hawks", "upper ?valley"), ("Brockton Rox", "rox", "brockton"),
    ("Lowell Spinners", "(?:lowell )?spinners", ""), ("Lowell All-Americans", "all[- ]americans", "lowell"),
    ("Laconia Muskrats", "laconia( muskrats)?", ""), ("Road Warriors", "(?:fcbl )?road warriors", ""),
    ("Champion City Kings", "champion city( kings)?", ""), ("Chillicothe Paints", "paints", "chillicothe"))]
HOME = {"ChathamAnglers": "Chatham Anglers", "HyannisHarborHawks": "Hyannis Harbor Hawks", "TheBourneBraves": "Bourne Braves",
        "FalmouthCommodores": "Falmouth Commodores", "NewportGulls": "Newport Gulls", "NashuaETV": "Nashua Silver Knights",
        "SNSNSports": "Norwich Sea Unicorns", "ButlerBlueSox": "Butler BlueSox"}


def clubs(game):
    title = re.sub(r"\bon the cape cod\b.*", "", game["title"], flags=re.I)
    spots = {}
    for part in (1, 2):
        for club in CLUBS:
            hit = club[part] and club[0] not in spots and club[part].search(title)
            if hit and not any(a < hit.end() and hit.start() < b for a, b in spots.values()):
                spots[club[0]] = hit.span()
    two = sorted(spots, key=spots.get)
    if len(two) == 1 and HOME.get(game["ch"], two[0]) != two[0]:
        two.append(HOME[game["ch"]])
    return two if len(two) == 2 else []


def players(name):
    path = scores.CACHE / f"pros-{name}.json"
    if not path.exists():
        req = urllib.request.Request(SITE + {"mlb": "data", "minors": "minors"}[name] + ".json",
                                     headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            path.write_bytes(r.read())
    return json.loads(path.read_text(encoding="utf-8"))


def key(name):
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\bst(ate)?\b\.?", "state", name.lower().replace("&", "and")))


SHOW = {"ulv": "La Verne", "university of la verne": "La Verne", "oxy": "Occidental", "occidental college": "Occidental",
        "uhv": "Houston-Victoria", "ung": "North Georgia", "yhc": "Young Harris", "ollu": "Our Lady of the Lake",
        "uncp": "UNC Pembroke", "a and m victoria": "Texas A&M-Victoria", "cal lutheran university": "Cal Lutheran"}


def tidy(name):
    """'nc state' -> 'NC State'; names that already have capitals are left alone."""
    if name != name.lower():
        return name
    if name in SHOW:
        return SHOW[name]
    name = re.sub(r"(\s+(dh|cc dh|\d+ (jan|feb|march|april|may|june|july)\w*|playoffs?|games? \d.*|\d{6}|\d{1,2}))+$", "", name)
    words = [w.upper() if w in UPPER else w if w in ("of", "and", "the", "at") else w.capitalize() for w in name.split()]
    if len(words) > 1 and words[-1] == "St":
        words[-1] = "State"
    out = " ".join(words)
    return out.replace("A and M", "A&M").replace("A and T", "A&T").replace("Miamiohio", "Miami (Ohio)")


# One name for each school, so all of its games are together in search and on Your Team.
ONE_NAME = {"Miami (FL)": "Miami", "Southern California": "USC", "Cal St Fullerton": "Cal State Fullerton", "Fullerton": "Cal State Fullerton",
            "Cal St Bakersfield": "Cal State Bakersfield", "Miami (OH)": "Miami (Ohio)", "St Louis": "Saint Louis",
            "UCONN": "UConn", "Hawai'i": "Hawaii", "William & Mary": "William and Mary", "USC Upstate": "South Carolina Upstate",
            "St Johns": "St. John's", "Central Mo": "Central Mo.", "NC A&T": "North Carolina A&T", "NC St Acc": "NC State",
            "Arkansas Razorbacks": "Arkansas", "Georgia Bulldogs": "Georgia", "Virginia Tech Hokies": "Virginia Tech",
            "Oklahoma St Cowboys": "Oklahoma State", "Wichita St Shockers": "Wichita State", "Valley City": "Valley City State",
            "Whittier College": "Whittier", "Whittier College G1": "Whittier", "University of Redlands": "Redlands", "Oxy G2": "Occidental",
            "Chapman G1": "Chapman", "Doane University": "Doane", "Butler Bluesox": "Butler BlueSox"}


def one_name(name):
    return "Brookdale" if "Brookdale" in name or name == "Jersey Blues" else ONE_NAME.get(name, name)


def teams(game):
    if game.get("final"):
        final = re.sub(r"\s*\(\d+ innings\)", "", game["final"])
        return [re.sub(r"\s+\d+$", "", part).strip() for part in final.split(", ")][:2]
    if game["g"] == "hs":
        import high_school
        return high_school.teams(game["title"])
    if game["g"] in ("cape", "summer") and clubs(game):
        return clubs(game)
    if game["ch"] == "CMUEagles" and (m := re.match(r"baseball vs\.? ([^|\-(]+)", game["title"], re.I)):
        return ["Central Methodist", re.sub(r"\s+game \d.*", "", m[1], flags=re.I).strip()]
    # A team name longer than this is a sentence from the title, not a team.
    two = [tidy(s) for s in scores.sides(game["title"]) or []]
    if game["ch"] == "CMUEagles":
        two = ["Central Methodist" if t == "CMU" else t for t in two]
    if len(two) == 2 and all(len(s) <= 34 and re.search("[a-z]", s, re.I) for s in two):
        return two
    if m := re.match(r"(.+?)(?: roughrider)? baseball(?: game)? vs\.? ([a-z .&]+)", game["title"], re.I):
        return [m[1], m[2].strip()]   # "Brookdale Baseball vs Rowan College"
    if m := re.match(r"(.+?)'s .* plays .* vs\.? ([^|]+)", game["title"], re.I):
        return [m[1], m[2].strip()]   # "Georgia Tech's Vahn Lackey Plays 8 Positions vs. West Georgia"
    return []


def build(games):
    mlb, minors = players("mlb"), players("minors")
    schools = [s[0] for s in mlb["schools"]]
    find = {key(s): i for i, s in enumerate(schools)}
    find.update({key(k): v for k, v in mlb["alias"].items()})
    find.update({key(k): find[key(v)] for k, v in ALSO.items()})
    at = collections.defaultdict(list)
    for p in mlb["players"]:
        clubs = list(dict.fromkeys(mlb["fr"][c[0]] for c in p[7] if mlb["fr"][c[0]] != "TBD"))
        row = [p[1], p[2], p[3], p[4], clubs, p[10], p[8], p[5]]
        for school, first, last in p[6]:
            at[school].append((-p[9], first, last, row))
    for p in minors["players"]:
        for school, first, last in p[6]:
            at[school].append((1, first, last, [p[1], p[2], p[3], p[4], p[5]]))
    people, number, out = [], {}, {}
    for g in games:
        two, year = teams(g), g.get("y")
        if not two:
            continue
        college = g["g"] in ("ncaa", "d2", "d3", "naia", "juco")
        info = []
        for name in two:
            school, ids, seen = find.get(key(name)) if college else None, [], set()
            for _, first, last, row in sorted(at.get(school, []) if year else [], key=lambda x: (x[0], x[3][0])):
                if first <= year <= last and row[0] not in seen:   # someone in both lists is shown once, as a big leaguer
                    seen.add(row[0])
                    ids.append(number.setdefault(id(row), len(people)))
                    if ids[-1] == len(people):
                        people.append(row)
            info.append([one_name(name), (scores.conference(name, year or 2020) or "") if g["g"] == "ncaa" else "", ids])
        out[g["id"]] = info
    return people, out


def write(games):
    people, info = build(games)
    dump = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text(f"window.PEOPLE = {dump(people)};\nwindow.TEAMS = {dump(info)};\n", encoding="utf-8")
    some = sum(any(t[2] for t in two) for two in info.values())
    print(f"Pro players: {len(people)} people in {some} games ({sum(len(p) > 5 for p in people)} reached the majors)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    text = (OUT.parent / "games.js").read_text(encoding="utf-8")
    write(json.loads(text[text.index("window.GAMES = ") + 15:].rstrip().rstrip(";")))
