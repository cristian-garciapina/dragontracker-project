// Research icons: hide broken ones, and swap art live when the faction dropdown changes.
(function () {
  function frameOf(img) { return img.closest('.q-ico'); }
  function hide(img) { var f = frameOf(img); if (f) f.style.visibility = 'hidden'; }
  function show(img) { var f = frameOf(img); if (f) f.style.visibility = ''; }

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
    return src.split('/').pop();                 // ".../research/{faction}/{slug}.webp"
  }

  function applyFaction(faction) {
    var imgs = document.querySelectorAll('.q-ico img');
    for (var i = 0; i < imgs.length; i++) {
      var img = imgs[i];
      var slug = slugFromSrc(img.getAttribute('src'));
      show(img);
      img.setAttribute('src', '/static/research/' + faction + '/' + slug);
    }
  }

  var imgs = document.querySelectorAll('.q-ico img');
  for (var i = 0; i < imgs.length; i++) wire(imgs[i]);

  var sel = document.getElementById('faction');
  if (sel) {
    sel.addEventListener('change', function () { applyFaction(sel.value); });
  }

  window.addEventListener('load', function () {
    var all = document.querySelectorAll('.q-ico img');
    for (var i = 0; i < all.length; i++) checkBroken(all[i]);
  });
})();
