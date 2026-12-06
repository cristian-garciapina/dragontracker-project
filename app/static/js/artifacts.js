(function () {
  document.querySelectorAll('#artifacts-form img[data-img]').forEach(function (img) {
    var hide = function () { img.style.display = 'none'; };
    if (img.complete && img.naturalWidth === 0) hide();
    img.addEventListener('error', hide);
  });
  function lvlInput(row){ return row.querySelector('input[name$="_lvl"]'); }
  function getLevel(row){ return parseInt(lvlInput(row).value) || 0; }
  function setLevel(row, lvl){
    var max = parseInt(row.getAttribute('data-max')) || 5;
    lvl = Math.max(0, Math.min(max, lvl));
    var span = row.querySelector('.lvl');
    span.textContent = lvl; lvlInput(row).value = lvl;
    span.classList.toggle('max', lvl === max && lvl > 0);
    applyFilters();
  }
  function setEx(row, on){
    row.querySelector('[data-ex]').classList.toggle('on', on);
    row.querySelector('input[name$="_ex"]').disabled = !on;
  }
  document.querySelectorAll('.ar-row').forEach(function (row) {
    row.querySelectorAll('[data-step]').forEach(function (b) {
      b.addEventListener('click', function () { setLevel(row, getLevel(row) + parseInt(b.getAttribute('data-step'))); });
    });
    var ex = row.querySelector('[data-ex]');
    if (ex) ex.addEventListener('click', function () { setEx(row, !ex.classList.contains('on')); });
    var mx = row.querySelector('.rowbtn .max');
    if (mx) mx.addEventListener('click', function () { setLevel(row, parseInt(row.getAttribute('data-max')) || 5); });
    var rs = row.querySelector('.rowbtn .reset');
    if (rs) rs.addEventListener('click', function () { setLevel(row, 0); setEx(row, false); });
  });
  var search = document.getElementById('art-search');
  var hideMaxed = document.getElementById('hide-maxed');
  function applyFilters(){
    var q = (search && search.value || '').trim().toLowerCase();
    var hm = hideMaxed && hideMaxed.checked;
    document.querySelectorAll('.ar-row').forEach(function (row) {
      var name = row.getAttribute('data-name') || '';
      var max = parseInt(row.getAttribute('data-max')) || 5;
      var isMax = getLevel(row) === max && max > 0;
      row.style.display = ((!q || name.indexOf(q) >= 0) && !(hm && isMax)) ? '' : 'none';
    });
    document.querySelectorAll('.grp-head').forEach(function (h) {
      var any = false, el = h.nextElementSibling;
      while (el && el.classList.contains('ar-row')) { if (el.style.display !== 'none') { any = true; break; } el = el.nextElementSibling; }
      h.style.display = any ? '' : 'none';
    });
  }
  if (search) search.addEventListener('input', applyFilters);
  if (hideMaxed) hideMaxed.addEventListener('change', applyFilters);
})();
