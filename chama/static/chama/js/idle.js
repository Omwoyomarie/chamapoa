// Signs the user out (page jumps to the login screen) after they have been idle.
// While they ARE active it quietly pings the server so the server session stays alive too.
(function () {
  var body = document.body;
  var IDLE = parseInt(body.dataset.idle, 10) * 1000;
  var WARN = Math.min(60000, IDLE / 2);
  var pingUrl = body.dataset.ping, logoutUrl = body.dataset.logout;
  var last = Date.now(), pinged = Date.now();
  var box = document.getElementById('idleWarn'), secs = document.getElementById('idleSecs');

  function activity() { last = Date.now(); if (box) box.hidden = true; }
  ['mousemove', 'mousedown', 'keydown', 'scroll', 'touchstart', 'click'].forEach(function (ev) {
    window.addEventListener(ev, activity, { passive: true });
  });

  setInterval(function () {
    var now = Date.now(), idleFor = now - last;
    if (idleFor >= IDLE) { window.location.href = logoutUrl; return; }
    if (box) {
      if (IDLE - idleFor <= WARN) { secs.textContent = Math.ceil((IDLE - idleFor) / 1000); box.hidden = false; }
      else { box.hidden = true; }
    }
    if (last > pinged && now - pinged > 30000) {        // active since the last ping
      pinged = now;
      fetch(pingUrl, { credentials: 'same-origin' }).then(function (r) {
        if (r.redirected || r.status === 401 || r.status === 403) window.location.href = logoutUrl;
      }).catch(function () {});
    }
  }, 1000);
})();
