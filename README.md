# College Baseball 24/7

A private, personal channel app with a TV guide. 40 channels play full baseball games around the clock, on a
Fire TV Stick or on a Windows PC. Games stream from YouTube's own player and Archive.org. Nothing is downloaded or copied.

- **TV guide:** every channel has a schedule. Games roll straight into each other, and the TV and the PC show the same guide.
- **Your Team:** pick a school and channel 3 plays only its games. Each device keeps its own pick. To change it, open the channel's list and choose Change team.
- **The Greatest Games Ever Played** and **Cinderella Stories:** picked by hand in `tools/special.py`. Add a line there to add a game.
- **All games on a channel:** sort by date, team, decade or most big leaguers.
- **Game info:** players on those teams who reached the majors or the minors, the hidden final score, and a box score link (PC).
- **Search:** any team or pro player.
- **Favorites:** save games from their info page. The list is kept only on the device you are using.

## Desktop
Double-click **College Baseball 24-7** on the desktop. (`desktop/make_shortcut.ps1` puts the shortcut back.)
Click a game to pick it and click it again to watch. Click a channel name to see all of its games.

## Fire TV remote
| Button | Watching a game | In the guide and lists |
|---|---|---|
| OK | opens the guide | watch or open |
| Up / Down | change channel | move |
| Right | game info | move |
| Left | what's on next | move; onto the channel name for all its games |
| Play/Pause | pause | game info |
| Menu | game info | game info |
| Fast-forward / Rewind | ahead 60 seconds / back 30 seconds | next / previous page of a list or the guide |
| Back | leaves the app | goes back one screen |

## Where the player lists come from
[iplayedthatguy.com](https://iplayedthatguy.com/), which credits the Lahman Baseball Database, Chadwick Baseball Bureau,
SportsDataverse, MLB and Retrosheet. It has pro players only, seasons before 2011 are estimates, and it has no full
draft list. Summer league games have no players listed.

## Eras
| Channel | Seasons | Why |
|---|---|---|
| Gorilla Ball | through 1999 | hot aluminum bats |
| BESR Era | 2000-2010 | bats limited by exit speed |
| Dead Bat Era | 2011-2014 | BBCOR bats with the raised-seam ball |
| Live Ball Era | 2015 on | flat-seamed ball |

## Finding new games
    python tools/build_catalog.py
It takes about five minutes and remembers games it found before. The desktop app uses the new list right away. The Fire TV app needs to be rebuilt and
installed again (a new list also starts a new schedule): `python tools/build_apk.py --install 10.0.0.205:5555`

`python tools/check_list.py` checks the list for repeated games, empty channels and other sports.
