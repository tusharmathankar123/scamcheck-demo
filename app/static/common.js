// Shared header, demo banner, footer and helpers for all three pages.
(function () {
  var pages = [
    { href: "/", label: "Checker" },
    { href: "/results", label: "Test results" },
    { href: "/governance", label: 'Governance<span class="nav-long"> Card</span>' }
  ];
  var current = location.pathname.replace(/\/$/, "") || "/";

  var header = document.createElement("header");
  header.className = "site-header";
  header.innerHTML =
    '<div class="wrap">' +
      '<a class="brand" href="/"><span class="brand-mark" aria-hidden="true">✓</span>' +
      '<span>ScamCheck <span class="plus">+ Governance Card</span></span></a>' +
      '<nav aria-label="Main"><ul>' +
        pages.map(function (p) {
          var here = p.href === current ? ' aria-current="page"' : "";
          return '<li><a href="' + p.href + '"' + here + ">" + p.label + "</a></li>";
        }).join("") +
      "</ul></nav>" +
    "</div>";

  var banner = document.createElement("div");
  banner.className = "banner";
  banner.setAttribute("role", "note");
  banner.innerHTML = '<div class="wrap"><span aria-hidden="true">⚠️</span><span><strong>Demo only.</strong> ' +
    "Synthetic messages only. Never paste real or confidential data.</span></div>";

  var footer = document.createElement("footer");
  footer.innerHTML = '<div class="wrap">ScamCheck is a demonstration built on synthetic data. ' +
    "It gives advice only and takes no action on any account. “Example Bank” is fictional.</div>";

  // One outer frame holds the header, the demo notice and the page content, so the app reads as one panel.
  var shell = document.createElement("div");
  shell.className = "shell";
  var main = document.querySelector("main");
  document.body.insertBefore(shell, document.body.firstChild);
  // The sticky header sits on a solid strip the colour of the frame, so content scrolling up
  // disappears cleanly behind it instead of showing through gaps and rounded corners.
  var topBar = document.createElement("div");
  topBar.className = "shell-top";
  topBar.appendChild(header);
  shell.appendChild(topBar);
  shell.appendChild(banner);
  if (main) shell.appendChild(main);
  document.body.insertBefore(footer, shell.nextSibling);

  // Release status: which release is running and whether it has been reviewed (signed-in pages only).
  var STATES = {
    reviewed: ["ok", "✓ Reviewed", "all {n} sign-offs recorded"],
    awaiting: ["wait", "Awaiting sign-off", "{s} of {n} sign-offs"],
    re_review: ["bad", "⚠ Re-review needed", "a live trigger fired"],
    not_reviewed: ["bad", "⚠ Not reviewed", "this release has no Governance Card"],
    expired: ["bad", "⚠ Approval ended", "valid until {until}"]
  };
  if (!document.body.classList.contains("login-page")) {
    fetch("/api/status", { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (st) {
      if (!st) return;
      var meta = STATES[st.state] || STATES.not_reviewed;
      var strip = document.createElement("a");
      strip.href = "/governance";
      strip.className = "release-strip release-" + meta[0];
      strip.innerHTML = '<span class="release-id">Release <b>' + SC.escape(st.release_id) + "</b></span>" +
        '<span class="release-state">' + meta[1] + "</span>" +
        '<span class="release-detail">' + SC.escape(meta[2].replace("{n}", st.roles).replace("{s}", st.signoffs)
          .replace("{until}", st.valid_until)) + (st.triggers.length ? " · " + SC.escape(st.triggers[0].text) : "") + "</span>";
      banner.parentNode.insertBefore(strip, banner.nextSibling);
    }).catch(function () { /* offline: no strip */ });

    fetch("/api/me", { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (me) {
      if (!me.access_required || !me.signed_in) return;
      var out = document.createElement("button");
      out.type = "button";
      out.className = "signout";
      out.textContent = "Sign out";
      out.addEventListener("click", function () {
        fetch("/api/logout", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })
          .then(function () { location.href = "/login"; });
      });
      footer.querySelector(".wrap").appendChild(out);
    }).catch(function () { /* offline: no sign-out link */ });
  }

  // --- Installable app ---
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js").catch(function () { /* app still works without it */ });
    });
  }

  function remember(key, value) {
    try { if (value === undefined) return localStorage.getItem(key); localStorage.setItem(key, value); } catch (e) { return null; }
  }
  var standalone = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  if (standalone || remember("sc-install-dismissed")) return;

  var tip = document.createElement("div");
  tip.className = "install-tip";
  tip.setAttribute("role", "region");
  tip.setAttribute("aria-label", "Install the app");
  tip.hidden = true;
  document.body.appendChild(tip);

  function setTip(show) {
    tip.hidden = !show;
    document.body.classList.toggle("has-install-tip", show);
  }

  function showTip(html) {
    tip.innerHTML = '<div class="wrap"><img src="/icons/icon-192.png" alt="" width="36" height="36"><div class="install-text">' + html +
      '</div><button type="button" class="secondary install-close" aria-label="Dismiss">✕</button></div>';
    setTip(true);
    tip.querySelector(".install-close").addEventListener("click", function () { setTip(false); remember("sc-install-dismissed", "1"); });
  }

  // Android and desktop Chrome/Edge: offer the browser's own install prompt.
  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    showTip('<strong>Install ScamCheck</strong><span>Add it to your home screen like an app.</span>' +
      '<button type="button" class="install-go">Install</button>');
    tip.querySelector(".install-go").addEventListener("click", function () {
      e.prompt();
      e.userChoice.then(function () { setTip(false); });
    });
  });

  // iPhone and iPad: Safari has no install prompt, so explain the Share menu.
  var ua = navigator.userAgent;
  var isIOS = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  if (isIOS) {
    showTip("<strong>Install ScamCheck</strong><span>In Safari, tap <b>Share</b> " +
      '<svg class="share-glyph" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12M8 7l4-4 4 4M5 11v9h14v-9" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>' +
      " then <b>Add to Home Screen</b>.</span>");
  }
})();

var SC = {
  escape: function (s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  },

  verdictClass: function (v) {
    return { "Likely scam": "v-scam", "Suspicious": "v-suspicious", "Looks safe": "v-safe" }[v] || "v-unsure";
  },

  verdictBadge: function (v, extra) {
    return '<span class="verdict ' + SC.verdictClass(v) + (extra ? " " + extra : "") + '">' + SC.escape(v) + "</span>";
  },

  gateClass: function (g) {
    return { "Ready for human review": "gate-ready", "Needs fixes": "gate-fixes", "Blocked": "gate-blocked" }[g] || "gate-fixes";
  },

  pct: function (n, d) {
    return d ? Math.round((n / d) * 100) + "%" : "–";
  },

  OFFLINE_MESSAGE: "Can’t reach ScamCheck. Check your connection and try again.",

  toLogin: function () {
    location.href = "/login?next=" + encodeURIComponent(location.pathname);
    return new Promise(function () {});  // the page is leaving; never settle
  },

  getJSON: function (url) {
    return fetch(url, { cache: "no-store" })
      .catch(function () { throw new Error(SC.OFFLINE_MESSAGE); })
      .then(function (r) {
        if (r.status === 401) return SC.toLogin();
        return r.json();
      });
  },

  postJSON: function (url, body) {
    return fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    }).catch(function () {
      throw new Error(SC.OFFLINE_MESSAGE);
    }).then(function (r) {
      if (r.status === 401 && url !== "/api/login") return SC.toLogin();
      return r.json().then(function (data) {
        if (!r.ok) throw new Error(data.error || "Request failed");
        return data;
      });
    });
  }
};
