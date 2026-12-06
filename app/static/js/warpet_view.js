// Masque proprement toute image d'icône manquante (pet/skill/attribut).
document.querySelectorAll('img[data-img]').forEach(function (img) {
  img.addEventListener('error', function () { img.style.display = 'none'; });
  if (img.complete && img.naturalWidth === 0) { img.style.display = 'none'; }
});
