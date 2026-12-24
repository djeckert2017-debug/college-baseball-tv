/* The TV schedule. Every channel starts on its own half hour, then each game rolls straight into the next.
   The order is random but worked out from the date the list was built, so the TV and the PC show the same guide. */
window.makeSchedule = function (games, channels, built) {
  'use strict';
  var MIN = 60000, d = built.split('-');
  var first = new Date(+d[0], d[1] - 1, d[2] - 1, 6).getTime();   // 6 AM the day before, so everything is rolling

  function random(seed) {
    var a = 0;
    for (var i = 0; i < seed.length; i++) a = Math.imul(a ^ seed.charCodeAt(i), 2654435761) + i | 0;
    return function () {
      a = a + 0x6D2B79F5 | 0;
      var t = Math.imul(a ^ a >>> 15, 1 | a);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }
  function era(y) { return !y ? 0 : y < 2010 ? 1 : y < 2020 ? 2 : y < 2024 ? 3 : 4; }

  var all = channels.map(function (name, i) {
    return { name: name, games: games.filter(function (g) { return g.on.indexOf(name) >= 0; }),
             next: first + (i * 7 % channels.length) * 30 * MIN, rnd: random(built + name), left: [], recent: [], now: null, list: [] };
  });
  var byName = {};
  all.forEach(function (c) { byName[c.name] = c; });
  var mine = null;   // this device's own channel. It never changes what the shared channels show.

  // Nothing repeats on a channel until all of its games have aired. An era is drawn first, then a game from it.
  function refill(c) {
    var eras = {};
    c.games.forEach(function (g) { var e = era(g.y); (eras[e] = eras[e] || []).push(g); });
    c.left = Object.keys(eras).map(function (e) {
      var l = eras[e];
      for (var i = l.length - 1; i > 0; i--) { var j = Math.floor(c.rnd() * (i + 1)), t = l[i]; l[i] = l[j]; l[j] = t; }
      return l;
    });
  }
  function pick(c, again) {
    if (!c.left.length) refill(c);
    var best = null, e, k, g, tries;
    for (tries = 0; tries < 60; tries++) {
      e = Math.floor(c.rnd() * c.left.length);
      k = c.left[e].length - 1 - tries % c.left[e].length;
      g = c.left[e][k];
      var end = c.next + g.min * MIN, clash = false, close = false;
      if (c.recent.indexOf(g) >= 0) clash = true;   // it aired here not long ago
      for (var i = 0; i < all.length && c !== mine; i++) {
        var o = all[i].now;
        if (!o || all[i] === c || o.end <= c.next) continue;
        if (o.g === g) clash = true;                          // already on another channel
        if (Math.abs(o.end - end) < 2 * MIN) close = true;    // would end together with another channel
      }
      if (!clash && !close) { best = [e, k]; break; }
      if (!clash && !best) best = [e, k];
    }
    // Everything left is on another channel right now, so this channel starts over with all of its games.
    if (!best && !again) { refill(c); return pick(c, true); }
    if (!best) best = [e, k];
    g = c.left[best[0]].splice(best[1], 1)[0];
    if (!c.left[best[0]].length) c.left.splice(best[0], 1);
    return g;
  }
  function air(c, old) {
    var g = pick(c), show = { g: g, ch: c.name, start: c.next, end: c.next + g.min * MIN };
    c.now = show; c.next = show.end;
    c.recent.push(g);   // half of a short channel's games come on before one of them returns
    if (c.recent.length > Math.min(20, Math.floor(c.games.length / 2))) c.recent.shift();
    if (show.end > old) c.list.push(show);
  }
  // Works in time order across the channels, dropping what ended long ago.
  function until(time) {
    var old = Date.now() - 6 * 60 * MIN;
    for (;;) {
      var c = all[0];
      for (var i = 1; i < all.length; i++) if (all[i].next < c.next) c = all[i];
      if (c.next >= time) break;
      air(c, old);
    }
    if (mine) while (mine.next < time) air(mine, old);
    all.concat(mine || []).forEach(function (c) { while (c.list.length && c.list[0].end < old) c.list.shift(); });
  }
  return {
    until: until,
    setMine: function (name, list) {   // an empty list turns the channel off
      delete byName[name];
      mine = list.length ? { name: name, games: list, next: first + 15 * MIN, rnd: random(built + list[0].id + list.length), left: [], recent: [], now: null, list: [] } : null;
      if (mine) byName[name] = mine;
    },
    range: function (name, from, to) {
      until(to + 60 * MIN);
      return !byName[name] ? [] : byName[name].list.filter(function (s) { return s.end > from && s.start < to; });
    },
    at: function (name, time) {
      until(time + 6 * 60 * MIN);
      return byName[name] && byName[name].list.filter(function (s) { return s.start <= time && s.end > time; })[0];
    },
    after: function (show) {
      until(show.end + 6 * 60 * MIN);
      var l = byName[show.ch].list;
      return l[l.indexOf(show) + 1];
    },
    before: function (show) { var l = byName[show.ch].list; return l[l.indexOf(show) - 1]; },
    airing: function (g, from, to) {   // the next time this game is on any channel
      until(to);
      var hit = null;
      all.concat(mine || []).forEach(function (c) { c.list.forEach(function (s) {
        if (s.g === g && s.end > from && s.start < to && (!hit || s.start < hit.start)) hit = s; }); });
      return hit;
    }
  };
};
