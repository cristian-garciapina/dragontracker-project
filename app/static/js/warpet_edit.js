// Saisie Warpet — v4 : pet en carte cliquable (+clear), attributs en barres
// (max par pet), etoiles cliquables, surbrillance attributs recommandes,
// reconstruction dynamique des habilites.
(function () {
  var REC_ATTRS = {"auric-warhound":["strength","agility","luck"],"barbed-manticore":["strength","agility","luck"],"berserk-faedrake":["strength","agility","luck"],"blade-manticore":["strength","agility","luck"],"blazehound":["strength","agility","luck"],"brimstone-aurochs":["strength","agility","endurance"],"bruinbear":["strength","agility","endurance"],"bullionbeast":["strength","agility","luck"],"flaming-manticore":["intelligence","spirit","luck"],"frostbear":["strength","agility","endurance"],"golden-roc":["strength","agility","luck"],"ice-lizard":["agility","intelligence","spirit","luck"],"magifox":["intelligence","spirit","luck"],"moonbear":["strength","agility","endurance"],"mossrock-aurochs":["strength","agility","endurance"],"night-roc":["strength","agility","luck"],"sand-lizard":["strength","agility","intelligence","spirit"],"sapphire-faedrake":["intelligence","spirit","luck"],"seraphic-faedrake":["intelligence","spirit","luck"],"shadow-faedrake":["intelligence","spirit","luck"],"shadow-manticore":["strength","agility","luck"],"snowpeak-roc":["strength","agility","luck"],"stripebear":["strength","agility","endurance"],"thunder-lizard":["agility","intelligence","spirit","luck"],"toxisaur":["strength","agility","luck"],"venomous-lizard":["strength","agility","endurance","luck"],"windweasel":["strength","agility","luck"]};
  var MAX_ATTRS = {"auric-warhound":{"strength":347,"agility":321,"intelligence":200,"endurance":200,"spirit":269,"luck":304},"barbed-manticore":{"strength":304,"agility":321,"intelligence":269,"endurance":200,"spirit":200,"luck":347},"berserk-faedrake":{"strength":321,"agility":347,"intelligence":269,"endurance":200,"spirit":200,"luck":304},"blade-manticore":{"strength":347,"agility":321,"intelligence":200,"endurance":200,"spirit":269,"luck":304},"blazehound":{"strength":347,"agility":321,"intelligence":200,"endurance":200,"spirit":269,"luck":304},"brimstone-aurochs":{"strength":347,"agility":304,"intelligence":200,"endurance":321,"spirit":200,"luck":269},"bruinbear":{"strength":347,"agility":304,"intelligence":200,"endurance":321,"spirit":200,"luck":269},"bullionbeast":{"strength":321,"agility":347,"intelligence":269,"endurance":200,"spirit":200,"luck":304},"flaming-manticore":{"strength":200,"agility":269,"intelligence":347,"endurance":200,"spirit":321,"luck":304},"frostbear":{"strength":347,"agility":304,"intelligence":200,"endurance":321,"spirit":200,"luck":269},"golden-roc":{"strength":347,"agility":321,"intelligence":200,"endurance":200,"spirit":269,"luck":304},"ice-lizard":{"strength":200,"agility":269,"intelligence":347,"endurance":200,"spirit":321,"luck":304},"magifox":{"strength":200,"agility":269,"intelligence":347,"endurance":200,"spirit":321,"luck":304},"moonbear":{"strength":347,"agility":304,"intelligence":200,"endurance":321,"spirit":200,"luck":269},"mossrock-aurochs":{"strength":321,"agility":304,"intelligence":269,"endurance":347,"spirit":200,"luck":200},"night-roc":{"strength":304,"agility":347,"intelligence":200,"endurance":200,"spirit":269,"luck":321},"sand-lizard":{"strength":304,"agility":304,"intelligence":304,"endurance":200,"spirit":304,"luck":200},"sapphire-faedrake":{"strength":200,"agility":269,"intelligence":347,"endurance":200,"spirit":321,"luck":304},"seraphic-faedrake":{"strength":200,"agility":200,"intelligence":321,"endurance":269,"spirit":347,"luck":304},"shadow-faedrake":{"strength":200,"agility":269,"intelligence":347,"endurance":200,"spirit":321,"luck":304},"shadow-manticore":{"strength":304,"agility":321,"intelligence":269,"endurance":200,"spirit":200,"luck":347},"snowpeak-roc":{"strength":304,"agility":321,"intelligence":269,"endurance":200,"spirit":200,"luck":347},"stripebear":{"strength":347,"agility":304,"intelligence":200,"endurance":321,"spirit":200,"luck":269},"thunder-lizard":{"strength":200,"agility":304,"intelligence":304,"endurance":200,"spirit":304,"luck":304},"toxisaur":{"strength":304,"agility":321,"intelligence":269,"endurance":200,"spirit":200,"luck":347},"venomous-lizard":{"strength":304,"agility":304,"intelligence":200,"endurance":304,"spirit":200,"luck":304},"windweasel":{"strength":304,"agility":347,"intelligence":200,"endurance":200,"spirit":269,"luck":321}};
  var DEFAULT_MAX = 347;

  function mkIco(base, val) {
    if (!val) { var s = document.createElement('span'); s.className = 'isel-ico-empty'; return s; }
    var im = document.createElement('img');
    im.className = 'isel-ico'; im.alt = ''; im.loading = 'lazy'; im.src = base + val + '.png';
    im.addEventListener('error', function () { im.style.visibility = 'hidden'; });
    return im;
  }

  function enhance(wrap) {
    var sel = wrap.querySelector('select');
    if (!sel) return;
    if (wrap._iselRefresh) { wrap._iselRefresh(); return; }

    var base = wrap.getAttribute('data-icon-base') || '';
    var withSearch = wrap.getAttribute('data-search') === '1';
    var cardMode = wrap.getAttribute('data-card') === '1';

    var btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'isel-btn' + (cardMode ? ' isel-card' : '');
    var panel = document.createElement('div');
    panel.className = 'isel-panel'; panel.hidden = true;

    var search = null, rows = [];
    if (withSearch) {
      search = document.createElement('input');
      search.type = 'search'; search.placeholder = 'Search…'; search.className = 'isel-srch';
      panel.appendChild(search);
      search.addEventListener('input', filter);
      search.addEventListener('click', function (e) { e.stopPropagation(); });
    }

    function addRow(opt) {
      var row = document.createElement('div');
      row.className = 'isel-opt'; row.setAttribute('role', 'option');
      row.appendChild(mkIco(base, opt.value));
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

    function buildRows() {
      rows = [];
      Array.prototype.slice.call(panel.children).forEach(function (c) { if (c !== search) c.remove(); });
      Array.prototype.forEach.call(sel.children, function (ch) {
        if (ch.tagName === 'OPTGROUP') {
          var h = document.createElement('div'); h.className = 'isel-grp'; h.textContent = ch.label;
          panel.appendChild(h);
          Array.prototype.forEach.call(ch.children, addRow);
        } else if (ch.tagName === 'OPTION') { addRow(ch); }
      });
    }

    function filter() {
      if (!search) return;
      var q = (search.value || '').toLowerCase();
      rows.forEach(function (r) { r.style.display = (!q || r._label.indexOf(q) >= 0) ? '' : 'none'; });
    }

    function renderCard() {
      var opt = sel.options[sel.selectedIndex];
      btn.innerHTML = '';
      var sq = document.createElement('div'); sq.className = 'isel-card-sq';
      if (sel.value) {
        var im = document.createElement('img'); im.className = 'isel-card-img'; im.alt = '';
        im.src = base + sel.value + '.png';
        im.addEventListener('error', function () { im.style.visibility = 'hidden'; });
        sq.appendChild(im);
      } else {
        var pl = document.createElement('span'); pl.className = 'isel-card-empty'; pl.textContent = '+';
        sq.appendChild(pl);
      }
      btn.appendChild(sq);
      var meta = document.createElement('div'); meta.className = 'isel-card-meta';
      var nm = document.createElement('div'); nm.className = 'isel-card-name';
      nm.textContent = sel.value ? (opt ? opt.textContent : '') : 'Select a warpet';
      var ty = document.createElement('div'); ty.className = 'isel-card-type';
      ty.textContent = (sel.value && opt && opt.parentNode && opt.parentNode.tagName === 'OPTGROUP') ? opt.parentNode.label : '';
      meta.appendChild(nm); meta.appendChild(ty); btn.appendChild(meta);
      var ca = document.createElement('span'); ca.className = 'isel-caret'; ca.textContent = '▾'; btn.appendChild(ca);
    }
    function renderRow() {
      var opt = sel.options[sel.selectedIndex];
      btn.innerHTML = '';
      btn.appendChild(mkIco(base, sel.value));
      var tx = document.createElement('span'); tx.className = 'isel-txt'; tx.textContent = opt ? opt.textContent : '';
      btn.appendChild(tx);
      var ca = document.createElement('span'); ca.className = 'isel-caret'; ca.textContent = '▾'; btn.appendChild(ca);
    }
    function renderBtn() { if (cardMode) renderCard(); else renderRow(); }

    function open() { panel.hidden = false; wrap.classList.add('open'); if (search) { search.value = ''; filter(); search.focus(); } }
    function close() { panel.hidden = true; wrap.classList.remove('open'); }

    btn.addEventListener('click', function (e) { e.stopPropagation(); if (panel.hidden) open(); else close(); });
    sel.addEventListener('change', renderBtn);
    document.addEventListener('click', function (e) { if (!wrap.contains(e.target)) close(); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });

    buildRows();
    wrap.appendChild(btn); wrap.appendChild(panel);
    renderBtn();
    wrap._iselRefresh = function () { buildRows(); renderBtn(); if (!panel.hidden) filter(); };
  }

  // --- Barres d'attributs -----------------------------------------------------
  function updateAttrOut(range) {
    var out = document.getElementById(range.id + '_val');
    if (out) out.textContent = range.value;
  }
  function applyAttrMax(petSlug) {
    var mx = MAX_ATTRS[petSlug] || null;
    document.querySelectorAll('.wp-attr-range').forEach(function (r) {
      var a = r.getAttribute('data-attr');
      var max = (mx && mx[a]) ? mx[a] : DEFAULT_MAX;
      r.max = max;
      if ((parseInt(r.value || '0', 10) || 0) > max) r.value = max;
      updateAttrOut(r);
    });
  }

  // --- Etoiles cliquables -----------------------------------------------------
  function buildStars(slot) {
    var nat = slot.querySelector('.wp-stars-native');
    if (!nat || slot._starsBuilt) return;
    slot._starsBuilt = true;
    nat.style.display = 'none';
    var wrap = document.createElement('div'); wrap.className = 'wp-stars';
    var btns = [];
    function render() {
      var v = parseInt(nat.value || '0', 10) || 0;
      btns.forEach(function (b, idx) { b.classList.toggle('on', (idx + 1) <= v); });
    }
    for (var i = 1; i <= 3; i++) {
      (function (i) {
        var b = document.createElement('button');
        b.type = 'button'; b.className = 'wp-star'; b.textContent = '★';
        b.setAttribute('aria-label', i + (i > 1 ? ' stars' : ' star'));
        b.addEventListener('click', function () {
          var cur = parseInt(nat.value || '0', 10) || 0;
          nat.value = (cur === i) ? String(i - 1) : String(i);
          render();
        });
        btns.push(b); wrap.appendChild(b);
      })(i);
    }
    var clr = document.createElement('button');
    clr.type = 'button'; clr.className = 'wp-stars-clear'; clr.textContent = 'clear';
    clr.addEventListener('click', function () { nat.value = '0'; render(); });
    wrap.appendChild(clr);
    nat.parentNode.insertBefore(wrap, nat.nextSibling);
    nat.addEventListener('change', render);
    render();
  }

  // --- Surbrillance attributs recommandes -------------------------------------
  function applyReco(petSlug) {
    var ra = REC_ATTRS[petSlug] || [];
    document.querySelectorAll('.wp-attr[data-attr]').forEach(function (el) {
      var on = ra.indexOf(el.getAttribute('data-attr')) >= 0;
      el.classList.toggle('reco', on);
      var b = el.querySelector('.wp-attr-badge'); if (b) b.hidden = !on;
    });
  }
  function applyPet(petSlug) { applyReco(petSlug); applyAttrMax(petSlug); }

  function refreshFilled() {
    document.querySelectorAll('.wp-slot').forEach(function (slot) {
      var sk = slot.querySelector('select[name^="skill"]:not([name$="_stars"])');
      slot.classList.toggle('filled', !!(sk && sk.value));
    });
  }

  // --- Dynamisme pet -> habilites ---------------------------------------------
  var SKILLMAP = {};
  var mapEl = document.getElementById('warpet-skillmap');
  if (mapEl) { try { SKILLMAP = JSON.parse(mapEl.textContent || '{}'); } catch (e) { SKILLMAP = {}; } }

  function mkOption(slug, name) { var o = document.createElement('option'); o.value = slug; o.textContent = name; return o; }
  function mkGroup(label, key, list) {
    if (!list || !list.length) return null;
    var g = document.createElement('optgroup'); g.label = label; g.setAttribute('data-grp', key);
    list.forEach(function (s) { g.appendChild(mkOption(s.slug, s.name)); });
    return g;
  }
  function rebuildSkillSelect(sel, petSlug) {
    var cur = sel.value;
    Array.prototype.slice.call(
      sel.querySelectorAll('optgroup[data-grp="talent"], optgroup[data-grp="reco"]')
    ).forEach(function (g) { g.remove(); });
    var data = SKILLMAP[petSlug] || { talents: [], recommended: [] };
    var firstAttr = sel.querySelector('optgroup[data-grp="attr"]');
    [mkGroup('Talent skills', 'talent', data.talents),
     mkGroup('Recommended for this pet', 'reco', data.recommended)].forEach(function (g) {
      if (!g) return;
      if (firstAttr) sel.insertBefore(g, firstAttr); else sel.appendChild(g);
    });
    var keep = Array.prototype.some.call(sel.options, function (o) { return o.value === cur; });
    sel.value = keep ? cur : '';
  }

  var petSel = document.getElementById('pet');
  if (petSel) {
    petSel.addEventListener('change', function () {
      var petSlug = petSel.value;
      document.querySelectorAll('select[name^="skill"]:not([name$="_stars"])').forEach(function (sel) {
        rebuildSkillSelect(sel, petSlug);
        var wrap = sel.closest('.isel');
        if (wrap) enhance(wrap);
      });
      applyPet(petSlug);
      refreshFilled();
    });
  }

  var clearBtn = document.getElementById('wp-pet-clear');
  if (clearBtn && petSel) {
    clearBtn.addEventListener('click', function () {
      petSel.value = '';
      petSel.dispatchEvent(new Event('change', { bubbles: true }));
    });
  }

  document.querySelectorAll('img[data-fallback]').forEach(function (img) {
    img.addEventListener('error', function () { img.style.visibility = 'hidden'; });
  });
  document.querySelectorAll('.isel[data-icon-base]').forEach(enhance);
  document.querySelectorAll('.wp-slot').forEach(buildStars);
  document.querySelectorAll('.wp-attr-range').forEach(function (r) {
    r.addEventListener('input', function () { updateAttrOut(r); });
    updateAttrOut(r);
  });
  document.querySelectorAll('select[name^="skill"]:not([name$="_stars"])').forEach(function (sel) {
    sel.addEventListener('change', refreshFilled);
  });
  refreshFilled();
  if (petSel) applyPet(petSel.value);
})();
