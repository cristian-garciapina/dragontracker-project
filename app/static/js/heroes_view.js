// Read-only heroes view: hide broken art so the text fallback shows.
document.querySelectorAll('img[data-img]').forEach(function (img) {
  var hide = function () { img.style.display = 'none'; };
  if (img.complete && img.naturalWidth === 0) hide();
  img.addEventListener('error', hide);
});
