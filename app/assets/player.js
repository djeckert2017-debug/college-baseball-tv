/* College Baseball 24/7: a TV guide of full games. schedule.js decides what is on, this file shows and plays it.
   Archive.org games use a normal video tag; YouTube games use YouTube's own embedded player. */
(function () {
  'use strict';

  var DESKTOP = /[?&]desktop/.test(location.search);
  var MIN = 60000, SPAN = 150 * MIN;      // the guide shows two and a half hours
  var START_TIMEOUT = 45000;              // give up on a game that has not started by then
  var YT_START_TIMEOUT = 100000;          // YouTube may show ads first, so wait longer
  var STALL_TIMEOUT = 60000;              // or that freezes mid-game for this long
  var BAR_TIME = 9000;
  var MINE = 'Your Team', CH = window.CHANNELS.slice(0, 1).concat(MINE, window.CHANNELS.slice(1));   // Your Team is this device's own channel
  var GAMES = window.GAMES, PEOPLE = window.PEOPLE, TEAMS = window.TEAMS;
  var AWARDS = { AS: 'All-Star', WS: 'WS champ', GG: 'Gold Glove', SS: 'Silver Slugger', MVP: 'MVP', CY: 'Cy Young', ROY: 'Rookie of the Year' };

  var $ = function (id) { return document.getElementById(id); };
  var now = function () { return Date.now(); };
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function load(key, fallback) {
    try { var v = JSON.parse(localStorage.getItem(key)); return v === null ? fallback : v; } catch (e) { return fallback; }
  }
  function save(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) {} }

  var tv = window.makeSchedule(GAMES, window.CHANNELS, window.BUILT);

  // ---- words ----
  function clock(t) {
    var d = new Date(t), h = d.getHours();
    return (h % 12 || 12) + ':' + ('0' + d.getMinutes()).slice(-2) + (h < 12 ? ' AM' : ' PM');
  }
  function clean(t) { return t.replace(/\s*[|I]?\s*FULL (GAME )?REPLAY\s*/i, ' ').replace(/[\s|]+$/, '').trim(); }
  function teams(g) { return TEAMS[g.id] || []; }
  function name(g) { var t = teams(g); 
    // A title that tells how it ended is not shown.
    return t.length ? t[0][0] + ' vs. ' + t[1][0] : /\b(loss|loses?|wins?|won|beats?|walk-off|advances?|play on)\b/i.test(g.title) ? kind(g) + ' game' : clean(g.title);
  }
  function when(g) { return g.date || (g.y ? String(g.y) : 'Date unknown'); }
  function long(g) { return Math.floor(g.min / 60) + ' hr ' + g.min % 60 + ' min'; }
  function kind(g) {   // the most telling channel a game is on
    var k = ['World Series', 'Super Regionals', 'Regionals', 'Conference Tournaments', 'Instant Classics', 'High School', 'Cape Cod League', 'Summer Ball', 'Junior College',
             'NAIA', 'Division III', 'Division II'].filter(function (c) { return g.on.indexOf(c) >= 0; })[0];
    return { 'World Series': 'College World Series', 'Super Regionals': 'Super Regional', Regionals: 'Regional', 'Conference Tournaments': 'Conference Tournament',
             'Instant Classics': 'Instant Classic' }[k] || k || 'Regular season';
  }
  function big(p) { return p.length > 5; }
  function stars(g) {   // future big leaguers, best known first
    var all = [];
    teams(g).forEach(function (t) { t[2].forEach(function (i) { if (big(PEOPLE[i])) all.push(PEOPLE[i]); }); });
    return all.sort(function (a, b) { return fame(b) - fame(a); });
  }
  function fame(p) {
    return p[5].reduce(function (n, a) { return n + (a[0] === 'WS' ? 1 : a[0] === 'AS' ? 4 : 5) * a[1]; }, 0) + (p[3] - p[2]) / 2 + (p[6] ? 1 : 0);
  }

  // ---- favorites: kept only on this device ----
  var favorites = load('favorites', []);
  function isFav(g) { return favorites.indexOf(g.id) >= 0; }
  function toggleFav(g) {
    if (isFav(g)) favorites.splice(favorites.indexOf(g.id), 1); else favorites.unshift(g.id);   // newest first
    save('favorites', favorites);
  }
  function favGames() {
    var by = {};
    GAMES.forEach(function (g) { by[g.id] = g; });
    return favorites.map(function (id) { return by[id]; }).filter(Boolean);
  }
  function star(g) { return isFav(g) ? '<em class="star">★</em>' : ''; }

  // ---- your team: one school's games on their own channel, kept only on this device ----
  var team = load('team', null), mine = [];
  function level(g) { return g.g === 'hs' ? 'High school' : /cape|summer/.test(g.g) ? 'Summer ball' : 'College'; }
  function teamKey(g, t) { return level(g) + ':' + plain(t[0]); }
  function useTeam(t) {
    team = t;
    mine = !t ? [] : GAMES.filter(function (g) { return teams(g).some(function (x) { return teamKey(g, x) === t.key; }); });
    if (!mine.length) team = null;
    tv.setMine(MINE, mine);
  }
  function setTeam(x) { useTeam({ key: x.key, name: x.name }); save('team', team); tune(MINE); openGuide(); }
  function label(c) { return c === MINE && team ? 'Your Team: ' + team.name : c; }
  function gamesOn(c) { return c === MINE ? mine : GAMES.filter(function (g) { return g.on.indexOf(c) >= 0; }); }
  useTeam(team);

  // ---- playing ----
  var video = $('video'), ytbox = $('ytbox'), yt = null, ytReady = false;
  var channel = load('channel', CH[0]);
  if (CH.indexOf(channel) < 0 || channel === MINE && !team) channel = CH[0];
  var game = null, show = null, from = 0, note = '';   // show: the listing being watched live, if any
  var started = false, paused = false, failures = 0, lastPos = -1, lastMove = 0;
  var standing = false;   // true while another game fills in for one that would not play
  var retryTimer = 0, tuneTimer = 0, barTimer = 0, unplayable = {};

  function stopAll() {
    video.pause(); video.removeAttribute('src'); video.load(); video.hidden = true;
    if (ytReady) { try { yt.stopVideo(); } catch (e) {} }
    ytbox.hidden = true;
  }
  function play(g, seconds, listing, filling) {
    clearTimeout(retryTimer); clearTimeout(tuneTimer);
    stopAll();
    game = g; show = listing || null; standing = !!filling; from = Math.floor(seconds || 0);
    started = false; paused = false; lastPos = -1; lastMove = now();
    if (g.t === 'ia') {
      video.hidden = false;
      video.src = 'https://archive.org/download/' + encodeURIComponent(g.id) + '/' + g.f.split('/').map(encodeURIComponent).join('/') +
        (from ? '#t=' + from : '');
      var p = video.play();
      if (p && p.catch) p.catch(function () {});  // real failures arrive as 'error' events
    } else {
      ytbox.hidden = false;
      if (ytReady) yt.loadVideoById({ videoId: g.id, startSeconds: from });
    }
    bar();
    if (screen !== 'watch') draw();
  }
  // Joins whatever the channel is showing right now. A game in its last minute gives way to the next one.
  function joinLive() {
    var s = tv.at(channel, now());
    if (s && s.end - now() < 90000) s = tv.after(s);
    if (unplayable[s.g.id]) return standIn(s);
    var late = (now() - s.start) / 1000;
    note = '';
    play(s.g, late < 120 ? 0 : late, s);
  }
  function standIn(s) {
    var ok = function (g) { return !unplayable[g.id] && (!s || g !== s.g); }, pool = gamesOn(channel).filter(ok);
    if (!pool.length) pool = GAMES.filter(ok);
    note = 'The scheduled game wouldn’t play, so here’s another one';
    play(pool[Math.floor(Math.random() * pool.length)], 0, null, true);
  }
  function tune(name, soon) {
    channel = name; save('channel', name);
    clearTimeout(tuneTimer);
    if (!soon) return joinLive();
    var s = tv.at(name, now());   // while flipping channels, show the name at once and load the game a moment later
    stopAll(); game = s.g; show = s; started = false; paused = true;
    bar(); tuneTimer = setTimeout(joinLive, 700);
  }
  function flip(by) {
    var i = CH.indexOf(channel);
    do i = (i + by + CH.length) % CH.length; while (CH[i] === MINE && !team);
    tune(CH[i], true);
  }

  function onStarted() {
    if (started) return;
    started = true; failures = 0;
    document.title = (show || standing ? label(channel) : name(game)) + ' - College Baseball 24/7';
  }
  function failed() {
    failures++;
    // After several misses in a row it is probably the internet, so slow down.
    if (failures >= 5) {
      stopAll(); game = null; show = null; failures = 0; unplayable = {};
      note = 'Can’t reach the games. Check your Wi-Fi. Trying again…';
      bar(true);
      clearTimeout(retryTimer);
      retryTimer = setTimeout(joinLive, 20000);
    } else {
      unplayable[game.id] = 1;
      standIn(show);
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
    lastMove = now();
    note = ''; bar(paused);
    if (screen === 'info') draw();
  }
  function skip(seconds) {
    if (!game || !started) return;
    var to = Math.max(0, position() + seconds);
    if (game.t === 'ia') video.currentTime = Math.min(to, (video.duration || to + 1) - 1);
    else yt.seekTo(to, true);
    lastMove = now(); lastPos = -1;
    note = (seconds > 0 ? 'Forward ' : 'Back ') + Math.abs(seconds) + ' seconds'; bar(); note = '';
  }
  // Watchdog: moves on when a game never starts or freezes.
  setInterval(function () {
    if (!game || paused) { lastMove = now(); return; }
    var pos = position();
    if (pos !== lastPos) {
      if (lastPos >= 0 && pos > lastPos) onStarted();
      lastPos = pos; lastMove = now();
    } else if (now() - lastMove > (game.t === 'yt' ? YT_START_TIMEOUT : started ? STALL_TIMEOUT : START_TIMEOUT)) failed();
  }, 1000);
  video.addEventListener('ended', function () { joinLive(); });
  video.addEventListener('error', function () { if (game && game.t === 'ia' && video.getAttribute('src')) failed(); });

  // YouTube turns captions on by itself for some games, and loads them again with each new video.
  function captionsOff() { try { yt.unloadModule('captions'); } catch (e) {} }
  window.onYouTubeIframeAPIReady = function () {
    yt = new YT.Player('yt', {
      width: '100%', height: '100%',
      playerVars: { autoplay: 1, controls: 0, rel: 0, playsinline: 1, origin: location.origin },
      events: {
        onReady: function () {
          ytReady = true;
          if (game && game.t === 'yt' && !paused) yt.loadVideoById({ videoId: game.id, startSeconds: from });
        },
        onApiChange: captionsOff,
        onStateChange: function (e) {
          if (e.data === YT.PlayerState.PLAYING) captionsOff();
          if (game && game.t === 'yt' && e.data === YT.PlayerState.ENDED && started) joinLive();
        },
        onError: function () { if (game && game.t === 'yt') failed(); }
      }
    });
  };
  var s = document.createElement('script');
  s.src = 'https://www.youtube.com/iframe_api';
  document.head.appendChild(s);

  // ---- lower third while watching ----
  function bar(stay) {
    clearTimeout(barTimer);
    var picked = game && !show && !standing;   // a game chosen from a list, not the channel's own
    $('plate').innerHTML = picked ? 'Your pick' : '<small>' + (CH.indexOf(channel) + 2) + '</small>' + esc(label(channel));
    var next = tv.at(channel, now()); next = next && tv.after(next);
    $('title').textContent = game ? name(game) : 'Finding a game…';
    $('sub').textContent = note || (paused && started ? 'Paused' : !game ? '' :
      [kind(game), when(game), show ? clock(show.start) + ' – ' + clock(show.end) : 'Watching from the start'].join('  |  '));
    $('more').innerHTML = DESKTOP
      ? '<div class="does">' + [['guide', 'Guide'], ['up', 'Ch. up'], ['down', 'Ch. down'], ['rewind', '−30s'], ['play', paused ? 'Play' : 'Pause'],
          ['forward', '+60s'], ['fav', game && isFav(game) ? '★ Saved' : '☆ Favorite'], ['menu', 'Info']].map(function (b) { return '<button data-do="' + b[0] + '">' + b[1] + '</button>'; }).join('') + '</div>'
      : (next ? 'Next, ' + clock(next.start) + ': ' + esc(name(next.g)).slice(0, 44) : '') +
        '<br><b>OK</b> guide &nbsp; <b>Up / Down</b> channel &nbsp; <b>Right</b> game info';
    $('bar').hidden = screen !== 'watch';
    if (screen === 'watch') document.body.classList.add('barred');
    if (!DESKTOP && !stay) barTimer = setTimeout(function () { $('bar').hidden = true; document.body.classList.remove('barred'); }, BAR_TIME);
  }

  // ---- screens ----
  var screen = 'guide', back = [], view = {};      // view: what the current screen needs to draw itself
  function go(next, data) { back.push([screen, view]); screen = next; view = data || {}; draw(); }
  function goBack() {
    var b = back.pop() || ['watch', {}];
    screen = b[0]; view = b[1]; draw();
  }
  function watch() { back = []; screen = 'watch'; view = {}; draw(); note = ''; bar(); }
  function openGuide() { back = []; screen = 'guide'; view = { row: CH.indexOf(channel), time: now() }; draw(); }

  function draw() {
    document.body.className = screen === 'watch' ? 'watch' + ($('bar').hidden ? '' : ' barred') : screen;
    if (screen === 'watch') return;
    $('bar').hidden = true;
    $('clock').textContent = clock(now());
    $('left').innerHTML = ''; $('body').className = '';
    ({ guide: drawGuide, info: drawInfo, list: drawList, search: drawSearch })[screen]();
  }
  function tabs(at) {
    $('tabs').innerHTML = (screen === 'guide' ? [['search', 'Search'], ['favs', '★ Favorites'], ['full', 'Full screen']] : [['back', 'Back']].concat(DESKTOP ? [['home', 'TV guide']] : []))
      .map(function (t, i) { return '<button data-do="' + t[0] + '" class="' + (at === i ? 'at' : '') + '">' + t[1] + '</button>'; }).join('');
  }
  function rem() { return parseFloat(getComputedStyle(document.documentElement).fontSize); }
  function fit(size, above) { return Math.max(1, Math.floor(($('body').clientHeight / rem() - above) / size + .02)); }

  // ---- guide ----
  function focused() { return tv.at(CH[view.row], Math.max(view.time, now())); }
  function drawGuide() {
    if (view.row == null) { view.row = CH.indexOf(channel); view.time = now(); }
    var v = view, t = now(), rows = Math.min(CH.length, fit(.9, .46));
    v.time = Math.max(v.time, t);
    var half = 30 * MIN, home = Math.floor(t / half) * half;
    v.left = Math.max(v.left || home, home);
    if (v.time < v.left) v.left = Math.floor(v.time / half) * half;
    v.top = Math.max(Math.min(v.top || 0, v.row), v.row - rows + 1, 0);
    v.rows = rows;
    var L = v.left, R = L + SPAN, h = '<div class="hours">';
    for (var i = 0; i < 5; i++) h += '<span>' + clock(L + i * half) + '</span>';
    if (t >= L && t < R) h += '<i style="left:' + (t - L) / SPAN * 100 + '%"></i>';
    h += '</div>';
    var f = v.head == null ? focused() : null;
    CH.slice(v.top, v.top + rows).forEach(function (c, k) {
      var r = v.top + k;
      h += '<div class="row"><button class="plate ' + (label(c).length > 26 ? 'tiny ' : '') + (v.head == null && v.plate && r === v.row ? 'at' : '') + '" data-list="' + r + '"><small>' + (r + 2) + '</small>' + esc(label(c)) + '</button><div class="lane">';
      if (c === MINE && !team) h += '<div class="cell' + (v.head == null && !v.plate && r === v.row ? ' at' : '') + '" data-do="pick" style="left:0;width:100%"><b>Pick your school</b><i>and this channel plays only its games</i></div>';
      tv.range(c, L, R).forEach(function (s) {
        var a = Math.max(s.start, L), b = Math.min(s.end, R), live = s.start <= t && s.end > t;
        h += '<div class="cell' + (s.start < L ? ' early' : '') + (show === s ? ' on' : '') + (f === s && !v.plate && r === v.row ? ' at' : '') + '" data-row="' + r + '" data-time="' + Math.max(s.start, t) +
          '" style="left:' + (a - L) / SPAN * 100 + '%;width:' + (b - a) / SPAN * 100 + '%">' + (live && t > a ? '<s style="width:' + (t - a) / (b - a) * 100 + '%"></s>' : '') +
          '<b>' + star(s.g) + esc(name(s.g)) + '</b><i>' + (s.g.y ? s.g.y + ' · ' : '') + (s.start < L ? 'ends ' + clock(s.end) : clock(s.start) + ' – ' + clock(s.end)) + '</i></div>';
      });
      h += '</div></div>';
    });
    $('body').innerHTML = h;
    $('where').textContent = 'TV Guide  |  ' + new Date(L).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' });
    tabs(v.head);
    var s = focused();
    if (!s) {
      $('left').innerHTML = '<div class="bug"><div><span>Your Team</span></div><p>Pick a school and this channel plays only its games, day and night. Every device keeps its own pick.</p></div>' +
        (DESKTOP ? '<div class="does"><button data-do="pick">Pick your school</button></div>' : '<div class="keys"><b>OK</b> pick your school</div>');
      return;
    }
    var g = s.g, two = teams(g), best = stars(g), live = s.start <= t;
    $('left').innerHTML = '<div class="bug">' + (two.length ? two.map(function (x) { return '<div><span>' + esc(x[0]) + '</span><span>' + esc(x[1]) + '</span></div>'; }).join('')
        : '<div><span>' + esc(name(g)) + '</span></div>') +
      '<p>' + esc(kind(g)) + ', ' + esc(when(g)) + '<br>' + (live ? 'On now, ' : 'Coming up, ') + clock(s.start) + ' – ' + clock(s.end) + '</p></div>' +
      (best.length ? '<div class="stars"><h3>FUTURE BIG LEAGUERS: ' + best.length + '</h3>' + best.slice(0, 3).map(function (p) { return esc(p[0]) + ', ' + p[1]; }).join('<br>') + '</div>' : '') +
      (DESKTOP ? '<div class="does"><button data-do="ok">' + (live ? 'Watch' : 'Open') + '</button><button data-do="menu">Game info</button><button data-do="all">All games on channel</button></div>'
        : '<div class="keys"><b>OK</b> ' + (v.plate ? 'all games on this channel' : live ? 'watch' : 'game info') + ' &nbsp; <b>Menu</b> game info<br><b>Left</b> to the channel name for all its games</div>');
  }
  function guideKey(key) {
    var v = view, s = focused(), n;
    if (v.head != null) {
      if (key === 'left') v.head = Math.max(0, v.head - 1); else if (key === 'right') v.head = Math.min(2, v.head + 1); else if (key === 'down') v.head = null;
      else if (key === 'ok') return [openSearch, openFavorites, watch][v.head]();
    } else if (!s && /left|right|ok|menu|play/.test(key)) { if (key === 'left') v.plate = true; else if (key === 'right') v.plate = false; else return openPicker(); }
    else if (key === 'up') { if (v.row === 0) v.head = 0; else v.row--; }
    else if (key === 'down') v.row = Math.min(CH.length - 1, v.row + 1);
    else if (key === 'forward' || key === 'rewind') {   // a page of channels at a time
      n = key === 'forward' ? v.rows : -v.rows;
      v.row = Math.max(0, Math.min(CH.length - 1, v.row + n)); v.top = Math.max(0, Math.min(CH.length - v.rows, v.top + n));
    }
    else if (key === 'left') {
      n = tv.before(s);
      if (v.plate) return;
      if (n && n.end > now()) { v.time = Math.max(n.start, now()); if (v.time < v.left) v.left = Math.floor(v.time / 1800000) * 1800000; } else v.plate = true;
    } else if (key === 'right') {
      if (v.plate) v.plate = false;
      else if (s.end < now() + 24 * 60 * MIN) {
        n = tv.after(s); v.time = n.start;
        while (n.start > v.left + SPAN - 40 * MIN) v.left += 30 * MIN;
      }
    } else if (key === 'ok') {
      if (v.plate) return openChannel(CH[v.row]);
      if (s.start > now()) return go('info', { g: s.g, s: s });
      if (show !== s) tune(CH[v.row]);
      return watch();
    } else if (key === 'menu' || key === 'play') return go('info', { g: s.g, s: s });
    draw();
  }

  // ---- game info ----
  function link(url, text) { return DESKTOP && url ? '<a href="' + esc(url) + '" target="_blank" rel="noopener">' + esc(text) + '</a>' : esc(text); }
  function person(p) {
    var b = big(p), id = b ? p[7] : p[4];
    var url = !id ? '' : b ? 'https://www.baseball-reference.com/players/' + id[0] + '/' + id + '.shtml'
      : 'https://www.baseball-reference.com/register/player.fcgi?id=' + encodeURIComponent(id);
    var tags = b ? (p[6] ? ['1st round'] : []).concat(p[5].map(function (a) { return (a[1] > 1 ? a[1] + 'x ' : '') + (AWARDS[a[0]] || a[0]); })) : [];
    var html = tags.map(function (x) { return '<u>' + esc(x) + '</u>'; }).join('');
    return '<div class="pl' + (b ? '' : ' min') + '"><span>' + esc(p[1] || '') + '</span><span>' + link(url, p[0]) + (tags.length < 3 ? html : '') + '</span><small>' +
      (b ? p[4].slice(0, 3).join(', ') + ' ' : '') + p[2] + (p[3] > p[2] ? '–' + String(p[3]).slice(2) : '') + '</small>' +
      (tags.length > 2 ? '<div class="tags">' + html + '</div>' : '') + '</div>';
  }
  function infoMenu() {
    var g = view.g, live = tv.airing(g, now(), now() + 1), m = [];
    if (live && show !== live) m.push(['join', 'Join in progress']);
    if (game === g) m.push(['full', 'Back to the game'], ['play', paused ? 'Play' : 'Pause']);
    m.push(['start', 'Watch from the start'], ['fav', isFav(g) ? '★ Remove from favorites' : '☆ Add to favorites']);
    if (g.g !== 'hs') m.push(['score', view.score ? (g.final ? 'Hide final score' : 'No score on file') : 'Show final score']);
    return m;
  }
  function drawInfo() {
    var g = view.g, m = infoMenu(), on = tv.airing(g, now(), now() + 24 * 60 * MIN), two = teams(g), any = two.some(function (t) { return t[2].length; });
    view.at = Math.min(view.at || 0, m.length - 1);
    $('where').textContent = 'Game info'; tabs();
    $('left').innerHTML = '<div class="menu">' + m.map(function (b, i) { return '<button data-do="' + b[0] + '" class="' + (view.at === i ? 'at' : '') + '">' + b[1] + '</button>'; }).join('') +
      (DESKTOP && g.g !== 'hs' ? '<a href="' + esc(g.box || 'https://www.google.com/search?q=' + encodeURIComponent(clean(g.title) + ' baseball box score')) + '" target="_blank" rel="noopener">' +
        (g.box ? 'Box score' : 'Search for box score') + '</a><a href="https://iplayedthatguy.com/" target="_blank" rel="noopener">I Played That Guy</a>' : '') + '</div>';
    var scroll = [].map.call(document.querySelectorAll('.tm'), function (e) { return e.scrollTop; });
    $('body').innerHTML = '<h1>' + esc(name(g)) + '</h1><div class="about">' + [view.score && g.final ? 'Final: ' + g.final : '', kind(g), when(g), long(g),
        on ? (on.start <= now() ? 'On now: ' : clock(on.start) + ' on ') + label(on.ch) : ''].filter(Boolean).map(esc).join('  |  ') + '</div>' +
      '<div class="two">' + (two.length ? two : [['Players', '', []]]).map(function (t) {
        var p = t[2].map(function (i) { return PEOPLE[i]; }), a = p.filter(big), b = p.filter(function (x) { return !big(x); });
        a.sort(function (x, y) { return fame(y) - fame(x); });
        return '<div class="tm"><h2>' + esc(t[0]) + (g.y ? ' ' + g.y : '') + '</h2>' + (a.length ? '<h4>Reached the majors (' + a.length + ')</h4>' + a.map(person).join('') : '') +
          (b.length ? '<h4>Played in the minors (' + b.length + ')</h4>' + b.map(person).join('') : '') +
          (p.length ? '' : '<p class="none">' + (g.g === 'hs' ? 'High school rosters aren’t in the player lists.' : /cape|summer/.test(g.g) ? 'Summer league rosters aren’t in the player lists.' : 'No pro players on file for this team and season.') + '</p>') + '</div>';
      }).join('') + '</div>' + (any ? '<div class="credit">Players: ' + link('https://iplayedthatguy.com/', 'iplayedthatguy.com') + '. Not everyone listed played in this game. Seasons before 2011 can be a year or two off.' +
        (DESKTOP ? '' : ' Up and Down scroll the lists.') + '</div>' : '');
    [].forEach.call(document.querySelectorAll('.tm'), function (e, i) { e.scrollTop = view.kept ? scroll[i] || 0 : 0; });
    view.kept = true;
  }
  function infoDo(what) {
    var g = view.g;
    if (what === 'join') { var s = tv.airing(g, now(), now() + 1); if (s) tune(s.ch); watch(); }
    else if (what === 'start') { note = ''; play(g, 0, null); watch(); }
    else if (what === 'score') { view.score = !view.score; draw(); }
    else if (what === 'fav') { toggleFav(g); draw(); }
    else if (what === 'full') watch();
    else if (what === 'play') togglePause();
  }
  function infoKey(key) {
    var m = infoMenu(), lists = document.querySelectorAll('.tm'), step = lists[0] ? lists[0].clientHeight * .6 : 0;
    if (key === 'down' && view.at < m.length - 1) view.at++;
    else if (key === 'up' && (lists[0].scrollTop > 0 || lists[1] && lists[1].scrollTop > 0)) return [].forEach.call(lists, function (e) { e.scrollTop -= step; });
    else if (key === 'down') return [].forEach.call(lists, function (e) { e.scrollTop += step; });
    else if (key === 'up') view.at = Math.max(0, view.at - 1);
    else if (key === 'ok') return infoDo(m[view.at][0]);
    else if (key === 'left') return goBack();
    draw();
  }

  // ---- all games on a channel, or of a team or player ----
  var SORTS = [['new', 'Newest first'], ['old', 'Oldest first'], ['team', 'Team A–Z'], ['pros', 'Most big leaguers']];
  function openList(title, games) { go('list', { title: title, games: games, sort: 'new', age: 0, zone: 'rows', i: 0, top: 0, m: 0 }); }
  function openChannel(c) {
    if (c !== MINE) return openList(c, gamesOn(c));
    if (!team) return openPicker();
    openList(label(c), mine); view.mine = true; draw();
  }
  function openFavorites() { openList('Favorites', favGames()); view.fav = true; view.sort = 'added'; draw(); }
  function day(g) { return g.date ? Date.parse(g.date) : g.y ? Date.UTC(g.y, 0, 1) : null; }
  function ages(v) {
    var has = {};
    v.games.forEach(function (g) { if (g.y) has[Math.floor(g.y / 10) * 10] = 1; });
    return Object.keys(has).sort();
  }
  function listed(v) {
    var id = v.sort + v.age + (v.fav ? favorites.join() : '');
    if (v.fav && v.id !== id) v.games = favGames();
    if (v.id === id) return v.shown;
    v.id = id;
    v.shown = v.games.filter(function (g) { return !v.age || g.y && Math.floor(g.y / 10) * 10 === +v.age; }).map(function (g) { return { g: g, d: day(g), n: name(g), p: stars(g).length }; });
    if (v.sort !== 'added') v.shown.sort(function (a, b) {
      if (v.sort === 'team') return a.n.localeCompare(b.n) || (b.d || 0) - (a.d || 0);
      if (v.sort === 'pros' && a.p !== b.p) return b.p - a.p;
      if (a.d === null || b.d === null) return (a.d === null) - (b.d === null);   // undated games go last
      return v.sort === 'old' ? a.d - b.d : b.d - a.d;
    });
    return v.shown;
  }
  function listMenu(v) {
    var pick = v.mine ? [['pick', 'new', 'Change team']] : v.team && !(team && team.key === v.team.key) ? [['pick', 'this', 'Make this Your Team']] : [];
    return pick.concat((v.fav ? [['added', 'Last added first']] : []).concat(SORTS).filter(function (s) { return s[0] !== 'pros' || v.games.some(function (g) { return stars(g).length; }); }).map(function (s) { return ['sort', s[0], s[1]]; }))
      .concat([['age', 0, 'All years']], ages(v).map(function (a) { return ['age', a, a + 's']; }));
  }
  function rowsHtml(list, v, cells) {
    v.fit = fit(.69, v.above);
    v.i = Math.max(0, Math.min(v.i, list.length - 1));
    v.top = Math.max(Math.min(v.top, v.i), v.i - v.fit + 1, 0);
    return list.slice(v.top, v.top + v.fit).map(function (x, k) {
      return '<button class="item ' + (v.zone === 'rows' && v.top + k === v.i ? 'at' : '') + '" data-item="' + (v.top + k) + '">' + cells(x) + '</button>';
    }).join('');
  }
  function drawList() {
    var v = view, list = listed(v), menu = listMenu(v);
    v.above = 1.1;
    $('where').textContent = 'All games'; tabs();
    var put = function (b, i) { return '<button data-menu="' + i + '" class="' + (String(v[b[0]]) === String(b[1]) ? 'set ' : '') + (v.zone === 'menu' && v.m === i ? 'at' : '') + '">' + b[2] + '</button>'; };
    var cut = menu.findIndex(function (b) { return b[0] === 'age'; });
    $('left').innerHTML = '<div class="menu">' + menu.slice(0, cut).map(put).join('') + '<div class="pair">' + menu.slice(cut).map(function (b, i) { return put(b, cut + i); }).join('') + '</div></div>';
    $('body').innerHTML = '<h1>' + esc(v.title) + '</h1><div class="about">' + list.length + (list.length === 1 ? ' game' : ' games') + (list.length ? ', showing ' + (v.top + 1) : '') + '</div>' +
      rowsHtml(list, v, function (x) { return '<span>' + (v.fav ? '' : star(x.g)) + esc(x.n) + '</span><span>' + esc(when(x.g)) + '</span><span>' + long(x.g) + '</span><span>' + (x.p ? x.p + (x.p === 1 ? ' big leaguer' : ' big leaguers') : '') + '</span>'; });
    document.querySelector('.about').textContent = list.length ? 'Games ' + (v.top + 1) + ' to ' + Math.min(list.length, v.top + v.fit) + ' of ' + list.length : v.fav ? 'No favorites yet. Open a game’s info and choose Add to favorites.' : 'No games';
  }
  function choose(v, b) {
    if (b[0] === 'pick') return b[1] === 'new' ? openPicker() : setTeam(v.team);
    v[b[0]] = b[1]; v.i = v.top = 0;
  }
  function listKey(key) {
    var v = view, list = listed(v), menu = listMenu(v), cut = menu.findIndex(function (b) { return b[0] === 'age'; });
    if (v.zone === 'menu') {
      if (key === 'right' && (v.m < cut || (v.m - cut) % 3 === 2 || v.m === menu.length - 1)) v.zone = 'rows';
      else if (key === 'right') v.m++;
      else if (key === 'left') { if (v.m >= cut && (v.m - cut) % 3) v.m--; }
      else if (key === 'down') v.m = v.m < cut ? v.m + 1 : Math.min(menu.length - 1, v.m + 3);
      else if (key === 'up') v.m = v.m < cut ? Math.max(0, v.m - 1) : Math.max(cut - 1, v.m - 3);
      else if (key === 'ok') choose(v, menu[v.m]);
    } else if (key === 'down') v.i++;
    else if (key === 'up') v.i--;
    else if (key === 'forward') { v.i += v.fit; v.top += v.fit; }
    else if (key === 'rewind') { v.i -= v.fit; v.top = Math.max(0, v.top - v.fit); }
    else if (key === 'left') v.zone = 'menu';
    else if ((key === 'ok' || key === 'right' || key === 'menu') && list[v.i]) return go('info', { g: list[v.i].g });
    draw();
  }

  // ---- search ----
  var LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('').concat(['Space', 'Delete', 'Clear']), index = null;
  function plain(s) { return s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').replace(/\s+/g, ' ').trim(); }
  function makeIndex() {   // every team and pro player, with the games they are in
    var t = {}, p = {};
    GAMES.forEach(function (g) {
      teams(g).forEach(function (x) {
        var key = teamKey(g, x), hit = t[key] = t[key] || { key: key, name: x[0], games: [], info: level(g), rank: { College: 2, 'Summer ball': 1, 'High school': 0 }[level(g)] };
        hit.games.push(g);
        if (g.g === 'ncaa') hit.rank = 3;   // the big schools come first when picking a team
        x[2].forEach(function (i) { (p[i] = p[i] || { name: PEOPLE[i][0], games: [], who: PEOPLE[i], at: {} }).games.push(g); p[i].at[x[0]] = 1; });
      });
    });
    var all = Object.keys(t).map(function (k) { return t[k]; });
    Object.keys(p).forEach(function (k) {
      var x = p[k];
      x.rank = big(x.who) ? 2 + fame(x.who) : 1;
      x.info = Object.keys(x.at).join(', ') + ', ' + x.who[1] + (big(x.who) ? ', MLB ' + x.who[2] + '–' + String(x.who[3]).slice(2) : ', minors');
      all.push(x);
    });
    all.forEach(function (x) { x.words = ' ' + plain(x.name); });
    return all;
  }
  function openSearch() { go('search', { q: '', zone: 'keys', k: 0, i: 0, top: 0 }); }
  function openPicker() { go('search', { q: '', zone: DESKTOP ? 'rows' : 'keys', k: 0, i: 0, top: 0, pick: true }); }
  function found(v) {
    if (v.qdone === v.q) return v.hits;
    index = index || makeIndex();
    var words = plain(v.q).split(' ').filter(Boolean);
    v.qdone = v.q; v.i = v.top = 0;
    v.hits = index.filter(function (x) { return (!v.pick || !x.who) && (words.length ? words.every(function (w) { return x.words.indexOf(' ' + w) >= 0; }) : v.pick || x.who && big(x.who)); });
    v.hits.sort(function (a, b) {
      if (v.pick) return b.rank - a.rank || b.games.length - a.games.length || a.name.localeCompare(b.name);
      return words.length ? (!!a.who - !!b.who) || (a.who ? b.rank - a.rank : b.games.length - a.games.length) || a.name.localeCompare(b.name) : b.rank - a.rank;
    });
    return v.hits;
  }
  function drawSearch() {
    var v = view, hits = found(v);
    v.above = 1.32; $('body').className = 'find';
    $('where').textContent = v.pick ? 'Pick your team' : 'Search'; tabs();
    $('left').innerHTML = '<div class="board">' + LETTERS.map(function (l, i) {
      return '<button data-key="' + i + '" class="' + (l.length > 1 ? 'wide ' : '') + (v.zone === 'keys' && v.k === i ? 'at' : '') + '">' + l + '</button>'; }).join('') + '</div>';
    $('body').innerHTML = '<div class="type">' + (v.q ? esc(v.q) : '<em>' + (DESKTOP ? 'Type ' : 'Spell ') + (v.pick ? 'your school' : 'a team or a player') + '</em>') + '<i></i></div>' +
      '<div class="about">' + (v.q ? hits.length + (hits.length === 1 ? ' match' : ' matches') : v.pick ? 'Schools with the most games' : 'Most decorated big leaguers in your games') + '</div>' +
      rowsHtml(hits, v, function (x) { return '<span>' + esc(x.name) + '</span><span>' + esc(x.info) + '</span><span>' + x.games.length + (x.games.length === 1 ? ' game' : ' games') + '</span>'; }) +
      (hits.length ? '' : '<p class="none">No ' + (v.pick ? 'team' : 'team or pro player') + ' by that name in your games.</p>');
  }
  function press(l) {
    var v = view;
    if (l === 'Space') v.q = v.q && v.q.slice(-1) !== ' ' ? v.q + ' ' : v.q; else if (l === 'Delete') v.q = v.q.slice(0, -1); else if (l === 'Clear') v.q = ''; else if (v.q.length < 30) v.q += v.q && v.q.slice(-1) !== ' ' ? l.toLowerCase() : l.toUpperCase();
  }
  function openHit(x) {
    if (view.pick) return setTeam(x);
    openList(x.name, x.games);
    if (x.key) { view.team = x; draw(); }
  }
  function searchKey(key) {
    var v = view, hits = found(v);
    if (v.zone === 'keys') {
      if (key === 'right') { if (v.k % 6 === 5 || v.k === LETTERS.length - 1) { if (hits.length) v.zone = 'rows'; } else v.k++; }
      else if (key === 'left') { if (v.k % 6) v.k--; }
      else if (key === 'down') v.k = Math.min(LETTERS.length - 1, v.k + 6);
      else if (key === 'up') v.k = v.k < 6 ? v.k : v.k - 6;
      else if (key === 'ok') press(LETTERS[v.k]);
      else if (key === 'rewind') press('Delete');
      else if (key === 'play' && hits.length) v.zone = 'rows';
    } else if (key === 'down') v.i++;
    else if (key === 'up') v.i--;
    else if (key === 'left') v.zone = 'keys';
    else if ((key === 'ok' || key === 'right') && hits[v.i]) return openHit(hits[v.i]);
    draw();
  }

  // ---- remote buttons (sent by the Android app, or a keyboard) ----
  // Returns false only when Back should close the app.
  window.remote = function (key) {
    if (key === 'back') {
      if (screen === 'watch') return false;
      if (screen === 'guide') watch(); else goBack();
      return true;
    }
    if (screen !== 'watch') { ({ guide: guideKey, info: infoKey, list: listKey, search: searchKey })[screen](key); return true; }
    if (key === 'ok' || key === 'guide') openGuide();
    else if (key === 'up') flip(1);
    else if (key === 'down') flip(-1);
    else if (key === 'left') { var s = tv.at(channel, now()), n = tv.after(s); note = 'Next: ' + clock(n.start) + ' ' + name(n.g) + ', then ' + clock(n.end) + ' ' + name(tv.after(n).g); bar(); note = ''; }
    else if ((key === 'right' || key === 'menu') && game) go('info', { g: game, s: show });
    else if (key === 'play') togglePause();
    else if (key === 'forward') skip(60);
    else if (key === 'rewind') skip(-30);
    return true;
  };
  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    if (screen === 'search' && (/^[a-z0-9 .'-]$/i.test(e.key) || e.key === 'Backspace')) {
      e.preventDefault(); view.zone = 'keys';
      if (e.key === 'Backspace') press('Delete'); else if (e.key === ' ') press('Space'); else press(e.key);
      return draw();
    }
    if (screen === 'search' && e.key === 'Enter' && view.zone === 'keys' && DESKTOP) { e.preventDefault(); if (view.q && found(view)[0]) openHit(found(view)[0]); return; }
    var key = { ArrowRight: 'right', ArrowLeft: 'left', ArrowUp: 'up', ArrowDown: 'down', Enter: 'ok', ' ': 'play', f: 'forward', r: 'rewind', i: 'menu', g: 'guide', Escape: 'back',
                Backspace: 'back', PageDown: 'forward', PageUp: 'rewind' }[e.key];
    if (key) { e.preventDefault(); window.remote(key); }
  });

  // ---- mouse ----
  document.addEventListener('click', function (e) {
    var el = e.target.closest('[data-do],[data-list],[data-row],[data-menu],[data-item],[data-key]');
    if (!el) return;
    if (el.blur) el.blur();
    var d = el.dataset, v = view;
    if (d.do) {
      if (d.do === 'search') openSearch(); else if (d.do === 'favs') openFavorites();
      else if (d.do === 'fav' && screen === 'watch') { if (game) { toggleFav(game); bar(); } } else if (d.do === 'back') goBack(); else if (d.do === 'home') openGuide();
      else if (d.do === 'pick') openPicker(); else if (d.do === 'all') openChannel(CH[v.row]); else if (screen === 'info') infoDo(d.do); else if (d.do === 'full') watch(); else { if (screen === 'guide') { v.plate = false; v.head = null; } window.remote(d.do); }
    } else if (d.list) openChannel(CH[d.list]);
    else if (d.row) {   // the first click picks a game, a click on the picked one opens it
      var s = tv.at(CH[d.row], +d.time), same = focused() === s && +d.row === v.row && !v.plate && v.head == null;
      v.row = +d.row; v.time = +d.time; v.plate = false; v.head = null;
      if (same) guideKey('ok'); else draw();
    } else if (d.menu) { v.zone = 'menu'; v.m = +d.menu; choose(v, listMenu(v)[v.m]); draw(); }
    else if (d.item) { v.zone = 'rows'; v.i = +d.item; if (screen === 'list') go('info', { g: listed(v)[v.i].g }); else openHit(found(v)[v.i]); }
    else if (d.key) { v.zone = 'keys'; v.k = +d.key; press(LETTERS[v.k]); draw(); }
  });
  document.addEventListener('wheel', function (e) {
    var v = view, by = e.deltaY > 0 ? 1 : -1;
    if (screen === 'guide') { v.head = null; v.row = Math.max(0, Math.min(CH.length - 1, by > 0 ? Math.max(v.row, v.top + v.rows - 1) + 1 : Math.min(v.row, v.top) - 1)); draw(); }
    else if (screen === 'list' || screen === 'search') { v.zone = 'rows'; v.i = by > 0 ? Math.max(v.i, v.top + v.fit - 1) + 3 : Math.min(v.i, v.top) - 3; draw(); }
  }, { passive: true });
  window.addEventListener('resize', function () { if (screen !== 'watch') draw(); });

  // ---- ticker and clock ----
  function ticker() {
    var t = now(), next = CH.filter(function (c) { return c !== MINE || team; }).map(function (c) { return tv.after(tv.at(c, t)); }).sort(function (a, b) { return a.start - b.start; }).slice(0, 10);
    $('tape').innerHTML = next.map(function (s) { return '<em>' + clock(s.start) + '</em>' + esc(label(s.ch)) + ': ' + esc(name(s.g)); }).join('');
  }
  $('tape').addEventListener('animationiteration', ticker);
  setInterval(function () {
    if (screen === 'guide') draw(); else $('clock').textContent = clock(now());
    if (!DESKTOP || screen !== 'watch') return;
    if (!note) bar();
  }, 30000);

  window.appState = function () {
    return { game: game, show: show, started: started, paused: paused, pos: position(), from: from, channel: channel, screen: screen, view: view, failures: failures, note: note };
  };
  window.tvSchedule = tv;

  ticker(); draw(); tune(channel);
})();
