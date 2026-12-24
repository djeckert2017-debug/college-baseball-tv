/* College Baseball 24/7: plays random full games back to back.
   Games come from games.js. Archive.org games use a normal video tag;
   YouTube games use YouTube's own embedded player. */
(function () {
  'use strict';

  var DESKTOP = /[?&]desktop/.test(location.search);
  var RANDOM = 'Totally Random';
  var START_TIMEOUT = 30000;   // give up on a game that has not started by then
  var YT_START_TIMEOUT = 100000;  // YouTube may show ads first, so wait longer
  var STALL_TIMEOUT = 60000;   // or that freezes mid-game for this long
  var BAR_TIME = 9000;

  var $ = function (id) { return document.getElementById(id); };
  var video = $('video'), ytbox = $('ytbox');
  var yt = null, ytReady = false;
  var game = null, history = [], shown = 0,   // 0 hidden, 1 matchup, 2 matchup and final score
      menuAt = 0, started = false, paused = false;
  var failures = 0, barTimer = 0, retryTimer = 0, lastPos = -1, lastMove = 0;

  // ---- small saved state (survives closing the app) ----
  function load(key, fallback) {
    try { var v = JSON.parse(localStorage.getItem(key)); return v === null ? fallback : v; }
    catch (e) { return fallback; }
  }
  function save(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) {} }

  var channel = load('channel', RANDOM);
  if (window.CHANNELS.indexOf(channel) < 0) channel = RANDOM;
  var played = load('played', []);

  function gamesOn(name) {
    return window.GAMES.filter(function (g) { return g.on.indexOf(name) >= 0; });
  }
  function pool() { return gamesOn(channel); }

  // Random, with no repeats until every game on this channel has been played.
  function pick() {
    var all = pool(), seen = {};
    played.forEach(function (id) { seen[id] = 1; });
    var fresh = all.filter(function (g) { return !seen[g.id]; });
    if (!fresh.length) {
      var ids = {};
      all.forEach(function (g) { ids[g.id] = 1; });
      played = played.filter(function (id) { return !ids[id]; });
      fresh = all.filter(function (g) { return !game || g.id !== game.id; });
    }
    // Draw an era first, then a game from it. Otherwise recent seasons, which have the most video, would dominate.
    var eras = {};
    fresh.forEach(function (g) { (eras[era(g.y)] = eras[era(g.y)] || []).push(g); });
    return any(eras[any(Object.keys(eras))]);
  }
  function any(list) { return list[Math.floor(Math.random() * list.length)]; }
  function era(year) {
    return !year ? 'unknown' : year < 2010 ? 'classic' : year < 2020 ? '2010s' : year < 2024 ? 'early 2020s' : 'recent';
  }

  // ---- info bar ----
  function cleanTitle(t) {
    return t.replace(/\s*[|I]?\s*FULL (GAME )?REPLAY\s*/i, ' ').replace(/[\s|]+$/, '').trim();
  }
  function bar(message, sticky) {
    clearTimeout(barTimer);
    $('title').textContent = message || (shown && game ? cleanTitle(game.title) : 'Mystery game');
    var sub = [channel, pool().length + ' games'];
    if (shown && game) sub = [channel, game.date || '', Math.floor(game.min / 60) + ' hr ' + (game.min % 60) + ' min'];
    if (shown === 2 && game) sub = [game.final ? 'Final: ' + game.final : 'No score on file for this game', game.date || channel];
    $('sub').textContent = sub.filter(Boolean).join('  •  ');
    $('bar').hidden = false;
    if (DESKTOP) buttons();
    else if (!sticky) barTimer = setTimeout(function () { $('bar').hidden = true; }, BAR_TIME);
  }
  function buttons() {
    $('pause').textContent = paused ? 'Play' : 'Pause';
    $('reveal').textContent = ['Show matchup', 'Show final score', 'Hide'][shown];
    var link = $('box');
    link.hidden = !game;
    if (!game) return;
    link.textContent = game.box ? 'Box score' : 'Search for box score';
    link.title = game.box ? 'Opens ' + game.src + ' and shows the result' : 'No direct link for this game, so this searches the web';
    link.href = game.box || 'https://www.google.com/search?q=' + encodeURIComponent(cleanTitle(game.title) + ' baseball box score');
  }

  // ---- channel menu ----
  function drawMenu() {
    var list = $('list');
    list.textContent = '';
    window.CHANNELS.forEach(function (name, i) {
      var b = document.createElement('button'), n = document.createElement('span');
      b.textContent = name; n.textContent = gamesOn(name).length; b.appendChild(n);
      b.className = (name === channel ? 'on ' : '') + (!DESKTOP && i === menuAt ? 'at' : '');
      b.onclick = function () { tune(name); };
      list.appendChild(b);
    });
    if (!DESKTOP && list.children[menuAt]) list.children[menuAt].scrollIntoView({ block: 'nearest' });
  }
  function openMenu(open) {
    if (open) menuAt = window.CHANNELS.indexOf(channel);
    $('menu').hidden = !open;
    if (open) drawMenu();
  }
  function tune(name) {
    var same = name === channel;
    channel = name; save('channel', channel);
    if (DESKTOP) drawMenu(); else openMenu(false);
    if (!same) next();
  }

  // ---- playing ----
  function stopAll() {
    video.pause(); video.removeAttribute('src'); video.load(); video.hidden = true;
    if (ytReady) { try { yt.stopVideo(); } catch (e) {} }
    ytbox.hidden = true;
  }

  function play(g) {
    clearTimeout(retryTimer);
    stopAll();
    game = g; shown = 0; started = false; paused = false;
    lastPos = -1; lastMove = Date.now();
    bar('Loading a mystery game…', true);
    if (g.t === 'ia') {
      video.hidden = false;
      video.src = 'https://archive.org/download/' + encodeURIComponent(g.id) + '/' +
        g.f.split('/').map(encodeURIComponent).join('/');
      var p = video.play();
      if (p && p.catch) p.catch(function () {});  // real failures arrive as 'error' events
    } else {
      ytbox.hidden = false;
      if (ytReady) yt.loadVideoById(g.id);
    }
  }

  function onStarted() {
    if (started) return;
    started = true; failures = 0;
    document.title = channel + ' - College Baseball 24/7';
    if (played.indexOf(game.id) < 0) { played.push(game.id); save('played', played); }
    bar();
  }

  function next() {
    if (game) { history.push(game); if (history.length > 30) history.shift(); }
    play(pick());
  }
  function previous() {
    if (history.length) play(history.pop()); else bar('No earlier game yet');
  }
  function failed() {
    failures++;
    // After several misses in a row it is probably the internet, so slow down.
    if (failures >= 5) {
      stopAll();
      game = null;
      bar('Can’t reach the games. Check your Wi-Fi. Trying again…', true);
      clearTimeout(retryTimer);
      retryTimer = setTimeout(function () { play(pick()); }, 20000);
    } else {
      play(pick());
    }
  }

  function position() {
    if (!game) return 0;
    if (game.t === 'ia') return video.currentTime || 0;
    return ytReady && yt.getCurrentTime ? yt.getCurrentTime() || 0 : 0;
  }
  function togglePause() {
    if (!game) return;
    paused = !paused;
    if (game.t === 'ia') { if (paused) video.pause(); else video.play(); }
    else if (ytReady) { if (paused) yt.pauseVideo(); else yt.playVideo(); }
    lastMove = Date.now();
    bar(paused ? 'Paused' : '', paused);
  }
  function skip(seconds) {
    if (!game || !started) return;
    var to = Math.max(0, position() + seconds);
    if (game.t === 'ia') video.currentTime = Math.min(to, (video.duration || to + 1) - 1);
    else yt.seekTo(to, true);
    lastMove = Date.now();
    bar((seconds > 0 ? 'Forward ' : 'Back ') + Math.abs(seconds) + ' seconds');
  }
  // Watchdog: moves on when a game never starts or freezes.
  setInterval(function () {
    if (!game || paused) { lastMove = Date.now(); return; }
    var pos = position();
    if (pos !== lastPos) {
      if (lastPos >= 0 && pos > lastPos) onStarted();
      lastPos = pos; lastMove = Date.now();
    } else if (Date.now() - lastMove > (game.t === 'yt' ? YT_START_TIMEOUT : started ? STALL_TIMEOUT : START_TIMEOUT)) {
      failed();
    }
  }, 1000);

  video.addEventListener('ended', next);
  video.addEventListener('error', function () {
    if (game && game.t === 'ia' && video.getAttribute('src')) failed();
  });

  // YouTube turns captions on by itself for some games, and loads them again with each new video.
  function captionsOff() {
    try { yt.unloadModule('captions'); } catch (e) {}
  }

  window.onYouTubeIframeAPIReady = function () {
    yt = new YT.Player('yt', {
      width: '100%', height: '100%',
      playerVars: { autoplay: 1, controls: 0, rel: 0, playsinline: 1, origin: location.origin },
      events: {
        onReady: function () {
          ytReady = true;
          if (game && game.t === 'yt') yt.loadVideoById(game.id);
        },
        onApiChange: captionsOff,
        onStateChange: function (e) {
          if (e.data === YT.PlayerState.PLAYING) captionsOff();
          if (game && game.t === 'yt' && e.data === YT.PlayerState.ENDED && started) next();
        },
        onError: function () { if (game && game.t === 'yt') failed(); }
      }
    });
  };
  var s = document.createElement('script');
  s.src = 'https://www.youtube.com/iframe_api';
  document.head.appendChild(s);

  // ---- remote buttons (sent by the Android app, or a keyboard when testing) ----
  // Returns false only when Back should close the app.
  window.remote = function (key) {
    if (!DESKTOP && !$('menu').hidden) {
      var n = window.CHANNELS.length;
      if (key === 'down') menuAt = (menuAt + 1) % n;
      else if (key === 'up') menuAt = (menuAt + n - 1) % n;
      else if (key === 'ok' || key === 'right') { tune(window.CHANNELS[menuAt]); return true; }
      else { openMenu(false); return true; }
      drawMenu();
      return true;
    }
    if (key === 'back') return false;
    if (key === 'right') next();
    else if (key === 'left') previous();
    else if (key === 'ok') togglePause();
    else if (key === 'up') { if (game) { shown = (shown + 1) % 3; bar('', paused); } }
    else if (key === 'down') { if (!DESKTOP) openMenu(true); }
    else if (key === 'forward') skip(60);
    else if (key === 'rewind') skip(-30);
    return true;
  };
  Array.prototype.forEach.call(document.querySelectorAll('[data-key]'), function (b) {
    b.onclick = function () { window.remote(b.getAttribute('data-key')); b.blur(); };
  });
  document.addEventListener('keydown', function (e) {
    var map = { ArrowRight: 'right', ArrowLeft: 'left', ArrowUp: 'up', ArrowDown: 'down',
                Enter: 'ok', ' ': 'ok', f: 'forward', r: 'rewind', Escape: 'back' };
    if (DESKTOP && e.key !== ' ' && /^(BUTTON|A)$/.test(document.activeElement.tagName)) return;
    if (map[e.key]) { e.preventDefault(); window.remote(map[e.key]); }
  });
  window.testPick = pick;
  window.appState = function () {
    return { game: game, started: started, paused: paused, pos: position(), channel: channel,
             played: played.length, failures: failures, pool: pool().length };
  };

  if (DESKTOP) { document.body.className = 'desktop'; $('menu').hidden = false; drawMenu(); }
  play(pick());
})();
