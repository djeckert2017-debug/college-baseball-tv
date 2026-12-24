# College Baseball 24/7

A private, personal channel app. It plays random full college baseball games, one after another, on a Fire TV Stick
or on a Windows PC. Games stream from YouTube's own player and Archive.org. Nothing is downloaded or copied.

## Desktop
Double-click **College Baseball 24-7** on the desktop. (`desktop/make_shortcut.ps1` puts the shortcut back.)
The **Box score** button opens the box score of the game that is on. It shows the result.

## Fire TV remote
| Button | What it does |
|---|---|
| Right / Left | next game / last game |
| Down | channel list |
| Up | matchup, then final score, then hide |
| OK | pause |
| Fast-forward / Rewind | ahead 60 seconds / back 30 seconds |

## Finding new games
    python tools/build_catalog.py
It takes about three minutes and remembers games it found before. The desktop app uses the new list right away. The Fire TV app needs to be rebuilt and
installed again: `python tools/build_apk.py --install 10.0.0.205:5555`

`python tools/check_list.py` checks the list for repeated games, empty channels and other sports.
