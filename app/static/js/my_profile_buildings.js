(function () {
  function applyNames() {
    var sel = document.getElementById('faction');
    if (!sel) return;
    var f = sel.value;
    document.querySelectorAll('.bld-name').forEach(function (el) {
      var n = el.getAttribute('data-name-' + f);
      if (n) el.textContent = n;
    });
  }
  function onReady() {
    var sel = document.getElementById('faction');
    if (sel) sel.addEventListener('change', applyNames);
    var mx = document.getElementById('maxall');
    if (mx) mx.addEventListener('click', function () {
      document.querySelectorAll('input[name^="b_"]').forEach(function (i) {
        i.value = i.getAttribute('data-max') || 0;
      });
    });
    var cl = document.getElementById('clearall');
    if (cl) cl.addEventListener('click', function () {
      document.querySelectorAll('input[name^="b_"]').forEach(function (i) { i.value = 0; });
    });
    applyNames();
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', onReady);
  } else { onReady(); }
})();
