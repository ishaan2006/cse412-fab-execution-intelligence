// Static demo (GitHub Pages): map app URLs to the pre-rendered pages and explain
// anything that needs the live database. The slug rule matches tools/build_pages.py.
(function () {
  var pages = null;
  fetch('pages.json').then(function (r) { return r.json(); }).then(function (j) { pages = new Set(j); });

  function slug(path, params) {
    var base = path.replace(/^\/+|\/+$/g, '').replace(/[^A-Za-z0-9._-]+/g, '-') || 'index';
    var keys = [];
    params.forEach(function (v, k) { if (k !== 'page' || v !== '1') keys.push([k, v]); });
    keys.sort(function (a, b) { return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : (a[1] < b[1] ? -1 : 1); });
    var q = keys.filter(function (kv) { return kv[1] !== ''; })
                .map(function (kv) { return (kv[0] + '-' + kv[1]).replace(/[^A-Za-z0-9._-]+/g, '-'); });
    return base + (q.length ? '--' + q.join('--') : '') + '.html';
  }
  function toast(msg) {
    var t = document.getElementById('demo-toast');
    t.textContent = msg; t.hidden = false; window.scrollTo({ top: 0, behavior: 'smooth' });
  }
  function go(path, params) {
    var f = slug(path, params);
    if (pages && pages.has(f)) { location.href = f; return; }
    toast('That view is not in the static demo (it has runs 12-18-6-1541, 27-0-9-1496 and 0-6-0-235 with their default views). Run the app locally to see everything.');
  }

  document.addEventListener('submit', function (e) {
    var form = e.target;
    e.preventDefault();
    if ((form.method || 'get').toLowerCase() === 'post') {
      toast('Changes are disabled in the static demo. Run the app locally to add, edit or delete records.');
      return;
    }
    var params = new URLSearchParams(new FormData(form));
    var action = form.getAttribute('data-path') || location.pathname;
    if (action.indexOf('/go') >= 0 || form.getAttribute('role') === 'search') {
      var q = (params.get('q') || '').trim().replace(/^#/, '');
      var tries = [['/events/' + q, new URLSearchParams()], ['/runs/' + q, new URLSearchParams()],
                   ['/events', new URLSearchParams({ machine: q.toLowerCase() })]];
      for (var i = 0; i < tries.length; i++) {
        var f = slug(tries[i][0], tries[i][1]);
        if (pages && pages.has(f)) { location.href = f; return; }
      }
      toast('"' + q + '" is not in the static demo. Try event 126, run 12-18-6-1541 or machine c1.');
      return;
    }
    go(action, params);
  }, true);

  document.addEventListener('click', function (e) {
    var a = e.target.closest('a[data-missing]');
    if (a) { e.preventDefault(); toast('That page needs the live database, so it is not in the static demo. Run the app locally to open it.'); }
  });
})();
