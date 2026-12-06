(function () {
  document.querySelectorAll('#decorations-form img[data-img]').forEach(function (img) {
    var hide = function () { img.style.display = 'none'; };
    if (img.complete && img.naturalWidth === 0) hide();
    img.addEventListener('error', hide);
  });
  var form = document.getElementById('decorations-form');
  if (!form) return;
  var maxActive = parseInt(form.getAttribute('data-max-active')) || 5;
  var countEl = document.getElementById('act-count');
  function lvlInput(row){ return row.querySelector('input[name$="_lvl"]'); }
  function getLevel(row){ return parseInt(lvlInput(row).value) || 0; }
  function activeCount(){ return document.querySelectorAll('.act-dot.on').length; }
  function refreshActive(){
    var n = activeCount();
    if (countEl) { countEl.textContent = n; countEl.classList.toggle('full', n >= maxActive); }
    var full = n >= maxActive;
    document.querySelectorAll('.act-dot').forEach(function (dot) {
      if (!dot.classList.contains('on')) dot.classList.toggle('disabled', full);
    });
  }
  function applyFilters(){
    var q = (search && search.value || '').trim().toLowerCase();
    var hm = hideMaxed && hideMaxed.checked;
    document.querySelectorAll('.dc-row').forEach(function (row) {
      var name = row.getAttribute('data-name') || '';
      var max = parseInt(row.getAttribute('data-max')) || 9;
      var isMax = getLevel(row) === max && max > 0;
      row.style.display = ((!q || name.indexOf(q) >= 0) && !(hm && isMax)) ? '' : 'none';
    });
    document.querySelectorAll('.grp-head').forEach(function (h) {
      var any = false, el = h.nextElementSibling;
      while (el && el.classList.contains('dc-row')) { if (el.style.display !== 'none') { any = true; break; } el = el.nextElementSibling; }
      h.style.display = any ? '' : 'none';
    });
  }
  function setLevel(row, lvl){
    var max = parseInt(row.getAttribute('data-max')) || 9;
    lvl = Math.max(0, Math.min(max, lvl));
    var span = row.querySelector('.lvl');
    span.textContent = lvl; lvlInput(row).value = lvl;
    span.classList.toggle('max', lvl === max && lvl > 0);
    applyFilters();
  }
  function setActive(row, on){
    if (on && activeCount() >= maxActive) return;
    var dot = row.querySelector('[data-act]');
    dot.classList.toggle('on', on);
    row.querySelector('input[name$="_active"]').disabled = !on;
    refreshActive();
  }
  document.querySelectorAll('.dc-row').forEach(function (row) {
    row.querySelectorAll('[data-step]').forEach(function (b) {
      b.addEventListener('click', function () { setLevel(row, getLevel(row) + parseInt(b.getAttribute('data-step'))); });
    });
    var act = row.querySelector('[data-act]');
    if (act) act.addEventListener('click', function () { setActive(row, !act.classList.contains('on')); });
    var mx = row.querySelector('.rowbtn .max');
    if (mx) mx.addEventListener('click', function () { setLevel(row, parseInt(row.getAttribute('data-max')) || 9); });
    var rs = row.querySelector('.rowbtn .reset');
    if (rs) rs.addEventListener('click', function () { setLevel(row, 0); setActive(row, false); });
  });
  var search = document.getElementById('deco-search');
  var hideMaxed = document.getElementById('hide-maxed');
  if (search) search.addEventListener('input', applyFilters);
  if (hideMaxed) hideMaxed.addEventListener('change', applyFilters);
  refreshActive();
})();
