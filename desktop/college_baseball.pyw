"""Desktop version: opens the same player in its own window, with box score links."""
import functools
import http.server
import os
import subprocess
import threading
import webbrowser
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "app" / "assets"
PORT = 8794   # fixed, so the app remembers what you have already watched
URL = f"http://127.0.0.1:{PORT}/player.html?desktop=1"
PROFILE = Path.home() / ".college-baseball-tv"


class Files(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")   # always use the newest game list
        super().end_headers()


def browser():
    """Chrome if it is here, otherwise Edge as a guest (a normal Edge profile opens with a sign-in pop-up)."""
    places = [os.environ.get(v, "") for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    for program, extra in (("Google/Chrome/Application/chrome.exe", []),
                           ("Microsoft/Edge/Application/msedge.exe", ["--guest"])):
        for place in places:
            path = Path(place) / program
            if place and path.exists():
                return [str(path), *extra]
    return None

def main():
    server = None
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Files, directory=str(ASSETS)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
    except OSError:
        pass   # already running, so just show another window
    program = browser()
    if program:
        subprocess.run([*program, f"--app={URL}", f"--user-data-dir={PROFILE}", "--no-first-run",
                        "--no-default-browser-check", "--disable-background-mode", "--autoplay-policy=no-user-gesture-required",
                        "--window-size=1280,800"])
    else:
        webbrowser.open(URL)
        if server:
            threading.Event().wait()


if __name__ == "__main__":
    main()
