(function () {
  var INSTALL = {
    unix: 'curl -fsSL https://raw.githubusercontent.com/alph-a07/agentic-learning-studio/main/install.sh | bash',
    win: 'irm https://raw.githubusercontent.com/alph-a07/agentic-learning-studio/main/install.ps1 | iex'
  };

  window.toggleDarkMode = function () {
    var dark = document.documentElement.classList.toggle('dark');
    localStorage.setItem('theme', dark ? 'dark' : 'light');
  };

  window.toggleMenu = function (btn) {
    var nav = document.getElementById('mobile-nav');
    var open = nav.getAttribute('data-open') !== 'true';
    nav.setAttribute('data-open', String(open));
    btn.setAttribute('aria-expanded', String(open));
    btn.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
  };

  window.closeMenu = function () {
    var nav = document.getElementById('mobile-nav');
    var btn = document.querySelector('.menu-btn');
    if (!nav || !btn) return;
    nav.setAttribute('data-open', 'false');
    btn.setAttribute('aria-expanded', 'false');
    btn.setAttribute('aria-label', 'Open menu');
  };

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') window.closeMenu();
  });

  window.switchOs = function (os) {
    var code = document.getElementById('install-cmd-text');
    var box = document.getElementById('install-cmd');
    if (!code || !box) return;
    code.textContent = INSTALL[os];
    box.setAttribute('data-shell', os === 'win' ? 'ps' : 'sh');
    document.getElementById('tab-unix').setAttribute('aria-selected', String(os !== 'win'));
    document.getElementById('tab-win').setAttribute('aria-selected', String(os === 'win'));
  };

  if (/Win/.test(navigator.platform || '') && document.getElementById('install-cmd')) {
    window.switchOs('win');
  }

  window.copyText = function (btn) {
    var code = btn.parentElement.querySelector('code');
    var text = code ? code.textContent.trim() : '';
    var done = function () {
      var label = btn.textContent;
      btn.textContent = 'Copied';
      btn.setAttribute('data-copied', 'true');
      setTimeout(function () { btn.textContent = label; btn.removeAttribute('data-copied'); }, 1600);
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done, function () { legacyCopy(text); done(); });
    } else {
      legacyCopy(text);
      done();
    }
  };

  function legacyCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); } catch (e) { /* clipboard unavailable */ }
    document.body.removeChild(ta);
  }

  window.toggleTopicDetails = function (btn) {
    var open = btn.getAttribute('aria-pressed') !== 'true';
    document.querySelectorAll('.topics details').forEach(function (d) { d.open = open; });
    btn.setAttribute('aria-pressed', String(open));
    btn.textContent = open ? 'Hide topic details' : 'Show what each topic covers';
  };

  // Course catalogue: search + category filter, state mirrored in the URL.
  var catalog = document.getElementById('catalog');
  if (!catalog) return;
  var cards = Array.prototype.slice.call(catalog.querySelectorAll('.course:not([data-featured])'));
  var featured = catalog.querySelector('.catalog-featured');
  var groups = Array.prototype.slice.call(catalog.querySelectorAll('.catalog-group'));
  var input = document.getElementById('course-search');
  var buttons = Array.prototype.slice.call(document.querySelectorAll('.filters button'));
  var count = document.getElementById('result-count');
  var empty = document.getElementById('empty-state');
  var params = new URLSearchParams(location.search);
  var state = { q: params.get('q') || '', cat: params.get('category') || 'all' };

  function apply() {
    var q = state.q.trim().toLowerCase();
    var shown = 0;
    cards.forEach(function (card) {
      var okCat = state.cat === 'all' || card.dataset.category === state.cat;
      var okQ = !q || card.dataset.search.indexOf(q) !== -1;
      card.hidden = !(okCat && okQ);
      if (!card.hidden) shown++;
    });
    groups.forEach(function (g) {
      g.hidden = !g.querySelector('.course:not([hidden])');
    });
    if (featured) featured.hidden = state.cat !== 'all' || !!q;
    buttons.forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.filter === state.cat)); });
    count.textContent = shown === cards.length ? cards.length + ' courses' : shown + ' of ' + cards.length + ' courses';
    empty.setAttribute('data-show', String(shown === 0));
    var next = new URLSearchParams();
    if (state.q) next.set('q', state.q);
    if (state.cat !== 'all') next.set('category', state.cat);
    var qs = next.toString();
    history.replaceState(null, '', location.pathname + (qs ? '?' + qs : '') + location.hash);
  }

  input.value = state.q;
  input.addEventListener('input', function () { state.q = input.value; apply(); });
  buttons.forEach(function (b) {
    b.addEventListener('click', function () { state.cat = b.dataset.filter; apply(); });
  });
  apply();

  if (location.hash) {
    var target = document.getElementById(location.hash.slice(1));
    if (target && target.hidden) { state.cat = 'all'; state.q = ''; input.value = ''; apply(); }
  }
})();
