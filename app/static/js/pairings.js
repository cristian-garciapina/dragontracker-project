// Menus deroulants a images pour Pairings (icone portee par chaque <option data-icon>).
(function () {
  function mkIco(src) {
    if (!src) { var s = document.createElement('span'); s.className = 'isel-ico-empty'; return s; }
    var im = document.createElement('img');
    im.className = 'isel-ico'; im.alt = ''; im.loading = 'lazy'; im.src = src;
    im.addEventListener('error', function () { im.style.visibility = 'hidden'; });
    return im;
  }
  function enhance(wrap) {
    var sel = wrap.querySelector('select');
    if (!sel) return;
    var rows = [];
    var btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'isel-btn';
    var panel = document.createElement('div');
    panel.className = 'isel-panel'; panel.hidden = true;
    var search = document.createElement('input');
    search.type = 'search'; search.placeholder = 'Search\u2026'; search.className = 'isel-srch';
    panel.appendChild(search);
    search.addEventListener('input', filter);
    search.addEventListener('click', function (e) { e.stopPropagation(); });

    function addRow(opt) {
      var row = document.createElement('div');
      row.className = 'isel-opt'; row.setAttribute('role', 'option');
      row.appendChild(mkIco(opt.getAttribute('data-icon')));
      var tx = document.createElement('span'); tx.className = 'isel-txt'; tx.textContent = opt.textContent;
      row.appendChild(tx);
      row._label = opt.textContent.toLowerCase();
      row.addEventListener('click', function () {
        sel.value = opt.value;
        sel.dispatchEvent(new Event('change', { bubbles: true }));
        close();
      });
      rows.push(row);
      panel.appendChild(row);
    }
    Array.prototype.forEach.call(sel.options, addRow);

    function filter() {
      var q = (search.value || '').toLowerCase();
      rows.forEach(function (r) { r.style.display = (!q || r._label.indexOf(q) >= 0) ? '' : 'none'; });
    }
    function renderBtn() {
      var opt = sel.options[sel.selectedIndex];
      btn.innerHTML = '';
      btn.appendChild(mkIco(opt ? opt.getAttribute('data-icon') : ''));
      var tx = document.createElement('span'); tx.className = 'isel-txt'; tx.textContent = opt ? opt.textContent : '';
      btn.appendChild(tx);
      var ca = document.createElement('span'); ca.className = 'isel-caret'; ca.textContent = '\u25BE';
      btn.appendChild(ca);
    }
    function open() { panel.hidden = false; search.value = ''; filter(); search.focus(); }
    function close() { panel.hidden = true; }
    btn.addEventListener('click', function (e) { e.stopPropagation(); if (panel.hidden) open(); else close(); });
    sel.addEventListener('change', renderBtn);
    document.addEventListener('click', function (e) { if (!wrap.contains(e.target)) close(); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });
    wrap.appendChild(btn); wrap.appendChild(panel);
    renderBtn();
  }
  document.querySelectorAll('.isel').forEach(enhance);
})();
