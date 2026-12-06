// Building icons: hide broken ones, and swap art live when the faction dropdown changes.
(function () {
  function frameOf(img) { return img.closest('.b-ico'); }
  function hide(img) { var f = frameOf(img); if (f) f.style.display = 'none'; }
  function show(img) { var f = frameOf(img); if (f) f.style.display = ''; }

  function checkBroken(img) {
    if (img.complete && img.naturalWidth === 0) hide(img);
  }

  function wire(img) {
    img.addEventListener('error', function (e) { hide(e.target); });
    img.addEventListener('load', function (e) {
      if (e.target.naturalWidth > 0) show(e.target);
    });
    checkBroken(img);
  }

  function slugFromSrc(src) {
    return src.split('/').pop();                 // ".../buildings/{faction}/{slug}.webp"
  }

  function applyFaction(faction) {
    var imgs = document.querySelectorAll('.b-ico img');
    for (var i = 0; i < imgs.length; i++) {
      var img = imgs[i];
      var slug = slugFromSrc(img.getAttribute('src'));
      show(img);                                 // reset; load/error will settle it
      img.setAttribute('src', '/static/buildings/' + faction + '/' + slug);
    }
  }

  var imgs = document.querySelectorAll('.b-ico img');
  for (var i = 0; i < imgs.length; i++) wire(imgs[i]);

  var sel = document.getElementById('faction');
  if (sel) {
    sel.addEventListener('change', function () { applyFaction(sel.value); });
  }

  window.addEventListener('load', function () {
    var all = document.querySelectorAll('.b-ico img');
    for (var i = 0; i < all.length; i++) checkBroken(all[i]);
  });
})();
