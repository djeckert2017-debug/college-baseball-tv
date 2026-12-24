"""Channels picked by hand: the greatest games, and the underdog runs.

Add a game by adding a line. A game shows up only when a full video of it is in the list, and only when the
year, the teams and the final score all fit, so a line can never pull in the wrong game."""
import re

import scores

GREATEST_NAME, CINDERELLA_NAME = "The Greatest Games Ever Played", "Cinderella Stories"
CLASSICS_NAME = "Instant Classics"

# Year, winner, loser. "NCAA" marks the title games from NCAA.com's list of the 8 greatest.
GREATEST = """
1983 Texas 4, Alabama 3                | Texas wins the title behind Roger Clemens
1996 LSU 9, Miami 8                    | NCAA: Warren Morris
2000 LSU 6, Stanford 5                 | NCAA: walk-off for the title
2009 Texas 3, Boston College 2         | 25 innings, the longest college game
2010 South Carolina 2, UCLA 1          | 11 innings for the title
2016 Coastal Carolina 4, Arizona 3     | NCAA: game 3
2018 Florida 3, Auburn 2               | 11 innings, walk-off off the glove
2019 Vanderbilt 3, Duke 0              | Kumar Rocker's 19-strikeout no-hitter
2023 LSU 2, Wake Forest 0              | Skenes against Lowder, 11 innings
2024 Florida 11, Clemson 10            | 13 innings
2024 Tennessee 12, Florida State 11    | walk-off
2025 Arkansas 3, Murray State 0        | Gage Wood's no-hitter
2026 Saint Mary's 6, UCLA 5            | the No. 1 team loses its own regional
"""

# More great games. These, and the ones above, are always on Instant Classics, whatever the final score was.
CLASSICS = """
1982 Miami 4, Wichita State 3          | the Grand Illusion pickoff trick
1990 Georgia 2, Oklahoma State 1       | title game
1991 Wichita State 3, Creighton 2      | 12 innings
1992 Pepperdine 3, Cal State Fullerton 2 | title game
1993 LSU 6, Long Beach State 5         | walk-off
1998 Southern California 21, Arizona State 14 | NCAA: highest-scoring title game
1999 Alabama 6, Rice 5                 | on Baseball America's list
1999 Miami 6, Florida State 5          | title game
2003 Rice 4, Stanford 3                | 10 innings in the finals
2004 Cal State Fullerton 6, Texas 4    | NCAA: game 1
2004 Cal State Fullerton 3, Texas 2    | NCAA: game 2
2005 Texas 4, Baylor 3                 | walk-off comeback
2006 Oregon State 11, North Carolina 7 | NCAA: game 2
2006 Oregon State 3, North Carolina 2  | NCAA: game 3
2008 Fresno State 19, Georgia 10       | NCAA: game 2
2008 Fresno State 6, Georgia 1         | NCAA: game 3
2009 LSU 7, Texas 6                    | 11 innings in the finals
2009 Arkansas 4, Virginia 3            | 12 innings
2010 South Carolina 3, Oklahoma 2      | 12 innings, down to the last strike
2011 South Carolina 3, Virginia 2      | 13 innings
2011 South Carolina 2, Florida 1       | 11 innings in the finals
2012 Kent State 7, Kentucky 6          | 21 innings
2014 TCU 3, Sam Houston 2              | 22 innings
2014 Virginia 3, TCU 2                 | 15 innings
2014 Vanderbilt 9, Virginia 8          | NCAA: game 1
2014 Vanderbilt 3, Virginia 2          | NCAA: game 3
2015 TCU 5, Texas A&M 4                | 16 innings
2016 TCU 5, Texas Tech 3               | ninth-inning home run
2016 Coastal Carolina 5, Arizona 4     | NCAA: game 2
2018 Mississippi State 10, Vanderbilt 6 | 11 innings
2018 Oregon State 5, Arkansas 3        | the dropped foul ball
2019 UCLA 5, Michigan 4                | 12 innings
2019 Vanderbilt 3, Louisville 2        | ninth-inning comeback
2021 NC State 3, Arkansas 2            | the No. 1 team goes down
2021 Vanderbilt 7, Arizona 6           | 12 innings
2021 Vanderbilt 6, Stanford 5          | walk-off
2021 Mississippi State 4, Texas 3      | walk-off to reach the finals
2022 Ole Miss 2, Arkansas 0            | winner goes to the finals
2023 Stanford 7, Texas 6               | the ball lost in the lights
2023 Oral Roberts 6, TCU 5             | ninth-inning comeback
2023 LSU 4, Florida 3                  | 11 innings in the finals
2024 Kentucky 5, NC State 4            | 10 innings
2024 Tennessee 6, Texas A&M 5          | game 3 for the title
2025 Murray State 5, Duke 4            | a No. 4 seed goes to Omaha
2025 LSU 6, Arkansas 5                 | walk-off
2025 LSU 1, Coastal Carolina 0         | complete-game shutout in the finals
"""

# The underdogs and the year of their run. Only their tournament games count: the wins, and the close losses.
CINDERELLA = {1980: "Hawaii", 1986: "Loyola Marymount", 1991: "Creighton", 2008: "Fresno State", 2012: "Stony Brook/Kent State",
              2014: "UC Irvine", 2016: "Coastal Carolina/UC Santa Barbara", 2017: "Davidson", 2018: "Tennessee Tech", 2019: "Michigan",
              2021: "NC State/South Florida", 2022: "Ole Miss", 2023: "Oral Roberts", 2024: "Evansville",
              2025: "Murray State/Little Rock/UTSA/Wright State",
              2026: "Troy/Little Rock/St. John's/Cal Poly/Saint Mary's/Milwaukee"}

_LINE = re.compile(r"(\d{4}) (.+?) (\d+), (.+?) (\d+)\s*\|")
GREATEST, CLASSICS = ([(int(y), {scores.norm(a): int(x), scores.norm(b): int(z)}) for y, a, x, b, z in _LINE.findall(text)]
                      for text in (GREATEST, CLASSICS))
CINDERELLA = {y: {scores.norm(t) for t in teams.split("/")} for y, teams in CINDERELLA.items()}


def channels(g, event, names, in_tournament):
    """The hand-picked channels this game belongs on."""
    out, year = [], g.get("y")
    runs = {scores.norm(t["name"]): t["runs"] for t in event["teams"]} if event else None
    teams = {scores.norm(n) for n in names}
    # Very old videos have no score to compare, so there the year, the teams and the tournament have to do.
    def on(games):
        return any(y == year and (runs == want if runs else in_tournament and teams == set(want)) for y, want in games)
    if on(GREATEST):
        out.append(GREATEST_NAME)
    if on(GREATEST + CLASSICS):
        out.append(CLASSICS_NAME)
    dogs = teams & CINDERELLA.get(year, set())
    lost_big = runs and all(runs[d] < max(runs.values()) - 3 for d in dogs)
    if dogs and in_tournament and not lost_big:
        out.append(CINDERELLA_NAME)
    return out


def missing(games):
    """The greatest games nobody has posted in full, as far as the list knows."""
    have = [(g.get("y"), g.get("final", ""), g["title"]) for g in games if CLASSICS_NAME in g["on"]]
    lost = []
    for year, want in GREATEST + CLASSICS:
        a, b = sorted(want, key=want.get, reverse=True)
        def fits(final, title):
            two = scores.sides(re.sub(r" \d+(?=,| \(|$)", "", re.sub(r" \(\d+ innings\)", "", final)).replace(", ", " vs ")) if final else scores.sides(title)
            return two and {scores.norm(t) for t in two} == {a, b} and (not final or f" {want[a]}, " in final)
        if not any(y == year and fits(f, t) for y, f, t in have):
            lost.append(f"{year} {a} {want[a]}, {b} {want[b]}")
    return lost
