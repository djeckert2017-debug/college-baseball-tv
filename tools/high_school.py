"""Finds full high school baseball games on YouTube and Archive.org for the High School channel.

Used by build_catalog.py. Only game titles, lengths and links are kept."""
import json
import re
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import build_catalog as web
import scores

SHORTEST, LONGEST = 70, 270
# State associations, public TV and local stations that post whole games. Each one is searched for baseball.
CHANNELS = ["NFHSNetwork", "IHSAArchives", "KSL5Sports", "arkansastv", "NSAA1910", "IHSAAtv", "theihsaa", "CCXMedia",
            "SHNSports", "WIAAChampionships-ts2ih", "iTALKSPORTS", "spanishfork_city", "WRNRTV", "WATCHitNetwork",
            "MyMilfordTV", "WoodbridgeTv", "DNHWolverines", "Prepspin", "thedayct", "HoffmanEstatesIL", "CTNCoonRapids",
            "duffjr", "wvmetronewstv", "usaselect", "daleleech4191", "OnFocusNews", "CapeCodm", "nashuaetvclassics6097",
            "flashsportstv", "WHSNETWORK", "EpicVueStudio", "derekreed3554", "Buffluft", "AHSMassMedia", "IowaPBS",
            "SumrallAthletics", "BRBCLivestream"]
ASKS = ["baseball championship", "baseball full game", "high school baseball vs", "baseball semifinal"]
STATES = ("Texas Florida California Georgia Ohio Pennsylvania Louisiana Tennessee Alabama Mississippi Oklahoma Indiana Illinois "
          "Iowa Kentucky Virginia Arizona Nevada Missouri Kansas Nebraska Michigan Wisconsin Minnesota Utah Idaho Oregon "
          "Washington Colorado Massachusetts Connecticut Maine Vermont Arkansas Maryland Delaware Montana").split() + [
          "New York", "New Jersey", "North Carolina", "South Carolina", "West Virginia", "New Hampshire", "New Mexico",
          "South Dakota", "North Dakota", "Rhode Island"]
SEARCHES = [f"{s} high school baseball state championship full game" for s in STATES] + [
    f"high school baseball full game {y}" for y in range(2008, 2027)] + [
    "high school baseball full game vs varsity", "high school baseball playoffs full game", "varsity baseball full game live stream",
    "IMG Academy baseball full game", "National High School Invitational baseball full game",
    "classic high school baseball full game 1990s", "high school baseball state final full broadcast 1980s"]
ARCHIVE = ('mediatype:movies AND title:(baseball) AND (title:("high school" OR varsity OR hs) OR subject:("high school" OR '
           '"high school baseball" OR "high school sports" OR varsity)) AND item_size:[300000000 TO 20000000000]')

SAYS_SCHOOL = re.compile(
    r"high school|varsity|\bh\.?s\.?\b|\bprep\b|\bstate (baseball )?(championships?|finals?|tournament|semi-?finals?|title)|"
    r"\b(class|division|div\.?) ?([1-7]|[a-d]{1,5}|[iv]+)\b|\b[1-7]-?a(aa?)?\b|sectional|"
    r"\b(ihsaa?|fhsaa|ghsa|uil|khsaa|uhsaa|wiaa|osaa|ohsaa|piaa|miaa|mhsaa|tssaa|ahsaa|nsaa|lhsaa|cif|nchsaa|vhsl|wvssac|mshsaa|kshsaa|"
    r"njsiaa|ciac|chsaa|nmaa|aia|niaa)\b", re.I)
NOT_WANTED = re.compile(
    r"softball|\bvfw\b|\bcccaa\b|metro minny|community college|football|basketball|volleyball|soccer|lacrosse|hockey|wrestling|\bjv\b|junior varsity|freshm[ae]n|sophomore|middle school|"
    r"little league|babe ruth|legion|\b1[0-9]u\b|ncaa|naia|njcaa|\bcollege\b(?! (station|park))|collegiate|university|\bmlb\b|chukars|"
    r"\bregion 18\b|highlights?|podcast|preview|recap|interview|press conference|radio|audio|part (2|two|ii)\b|all[- ]star|"
    r"all[- ]american|perfect game|ceremony|banquet|signing|alumni|draft|practice|scrimmage|tryouts?|coaches|cape cod|"
    r"summer league|men'?s league|show\b|wba\b|unified|special olympics|wiffle|mlb the show|reaction|adult|womens?", re.I)
RADIO = re.compile(r"radio|fm$|fm\d|^bsmedia$|sports?talk|podcast|^mlb|^ncaa|perfectgame|statechampsnet|TMSports", re.I)
A_GAME = re.compile(r"\b(vs?\.?|versus|at)\b|@|championship|finals?\b", re.I)


def wanted(title, trusted=False):
    return bool(A_GAME.search(title) and not NOT_WANTED.search(title) and
                (re.search("baseball", title, re.I) if trusted else SAYS_SCHOOL.search(title)))


def youtube(url, trusted):
    try:
        page = web.get(url, must_have="var ytInitialData")
        data = json.loads(re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S)[1])
    except Exception as e:
        print(f"  skipped {url[24:90]}: {e}", file=sys.stderr)
        return []
    found = []
    for v in web.walk(data):
        title = "".join(r["text"] for r in v.get("title", {}).get("runs", [])).strip()
        length = v.get("lengthText", {}).get("simpleText")
        by = re.search(r'"canonicalBaseUrl": "/@([^"]+)"', json.dumps(v.get("ownerText") or v.get("longBylineText") or {}))
        by = trusted or (by and by[1])
        if length and by and SHORTEST <= web.minutes(length) <= LONGEST and not RADIO.search(by) and (
                wanted(title, by in CHANNELS)) and (by in CHANNELS or re.search("baseball", title, re.I)):
            found.append({"t": "yt", "id": v["videoId"], "title": title, "min": web.minutes(length), "g": "hs", "ch": by})
    return found


def archive_items():
    url = ("https://archive.org/advancedsearch.php?q=" + urllib.parse.quote(ARCHIVE) +
           "&fl[]=identifier&fl[]=title&rows=5000&output=json")
    out = []
    for d in json.loads(web.get(url, 60))["response"]["docs"]:
        title = web.text(d.get("title"))
        if wanted(title, True) and not d["identifier"].startswith("youtube"):
            out.append((d["identifier"], title, "hs"))
    return out


def collect():
    links = [("https://www.youtube.com/results?sp=EgIYAg%3D%3D&search_query=" + urllib.parse.quote(q), "") for q in SEARCHES] + [
        (f"https://www.youtube.com/@{c}/search?query=" + urllib.parse.quote(q), c) for c in CHANNELS for q in ASKS]
    path = scores.CACHE / "archive-hs.json"
    known = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    with ThreadPoolExecutor(12) as pool:
        found = [v for l in pool.map(lambda x: youtube(*x), links) for v in l]
        items = archive_items()
        new = [i for i in items if i[0] not in known]
        known.update((i[0], g) for i, g in zip(new, pool.map(web.archive_game, new)))   # None: no full game in it
    path.write_text(json.dumps(known), encoding="utf-8")
    found += [known[i[0]] for i in items if known.get(i[0])]
    return list({v["id"]: v for v in found}.values())


MONTH = r"(?:jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec)[a-z]*\.?"


def clean(name):
    """'Hiller Boys Varsity Baseball' -> 'Hiller'."""
    name = re.sub(rf"\([^)]*\)|\[[^\]]*\]|#\s?\d+|\b{MONTH} \d{{1,2}}(st|nd|rd|th)?\b|\b(19|20)\d\d\b|\b\d{{1,2}}[-/. ]\d{{1,2}}([-/. ]\d{{2,4}})?\b|"
                  r"\bgame of (the )?week\b|\b(division|div|class|region|district|section) [\w-]{1,4}\b|\b[1-7]-?a+\b", " ", name, flags=re.I)
    name = re.sub(r"\b(boys?'?s?|varsity|baseball|high school|h\.?s\.?|full game|game( (\d|one|two|three))?|g[123]|live|presents|the|legacy video|"
                  r"state|semi-? ?finals?|finals?|championships?|playoffs?|tournament|regionals?|sectionals?|az|prep(?= baseball)|reupload|"
                  r"ihsaa?|fhsaa|ghsa|uil|khsaa|uhsaa|wiaa|osaa|ohsaa|piaa|miaa|mhsaa|tssaa|ahsaa|nsaa)\b", " ", name, flags=re.I)
    name = re.sub(r"\s+", " ", name).strip(" -,.:;'|/&*~")
    return name.title() if name.isupper() and len(name) > 5 else name


def teams(title):
    """The two schools in a title, or an empty list."""
    title = re.sub(r"[–—│┃•]|//", "|", title)
    m = re.search(r"^(.*?)\s(?:vs?\.?|versus|at|@)\s+(.*)$", title, re.I)
    if not m:
        return []
    a = [x for x in re.split(r"[:|!]|\s-\s|\bbaseball\b(?=.*\w)", m[1], flags=re.I) if clean(x)]
    b = [x for x in re.split(r"[:|!;,\[(]|\s-\s?|\s(?=\d)|\b(?:baseball|varsity|state|class|division|district|region|section|high school|hs|"
                             r"championship|playoffs?|game|full|live|miaa|ihsaa?|piaa|uhsaa|on|in)\b", m[2], flags=re.I) if clean(x)]
    two = [clean(a[-1]), clean(b[0])] if a and b else []
    return two if len(two) == 2 and all(2 < len(t) <= 32 and re.search("[a-z]{2}", t, re.I) for t in two) else []


def no_repeats(games):
    """One video of each game: the same two schools on the same day, or in the same year without a day."""
    seen, kept = set(), []
    for g in sorted(games, key=lambda g: (g["ch"] not in CHANNELS, -g["min"])):
        two = frozenset(re.sub(r"\W", "", t.lower()) for t in teams(g["title"]))
        when = scores.title_date(g["title"]) or scores.title_year(g["title"])
        number = re.search(r"\b(?:game|g) ?#?(\d|one|two|three)\b", g["title"], re.I)
        keys = {("title", re.sub(r"\W", "", g["title"].lower()), g["min"])}
        if len(two) == 2 and when:
            keys.add((two, str(when), number and number[1].lower()))
        if not keys & seen:
            seen |= keys
            kept.append(g)
    return kept


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    import collections
    games = no_repeats(collect())
    (scores.CACHE / "hs-try.json").write_text(json.dumps(games), encoding="utf-8")
    print(len(games), collections.Counter(g["t"] for g in games), "with teams", sum(bool(teams(g["title"])) for g in games),
          "with year", sum(bool(scores.title_year(g["title"])) for g in games))
    print(collections.Counter(g["ch"] for g in games).most_common(40))
