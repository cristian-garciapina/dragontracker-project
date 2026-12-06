/* warpet_dps.js v5 — STATS + Progression Guide (skills par phase) facon codfan. */
(function () {
  "use strict";
  var btn = document.getElementById("wp-calculate");
  var panel = document.getElementById("wp-stats");
  var form = document.getElementById("warpet-form");
  if (!btn || !panel || !form) return;

  var ATTRS = ["strength", "agility", "intelligence", "endurance", "spirit", "luck"];
  var SCEN = {
    duel:  { cycleDuration: 10, targets: 1, attackers: 1, label: "Duel / Rally" },
    field: { cycleDuration: 10, targets: 3, attackers: 2, label: "Field clash" },
    swarm: { cycleDuration: 10, targets: 3, attackers: 5, label: "Swarmed" }
  };
  var curScen = "field";

  var css = `
  #wp-stats .wp2-card{border:1px solid var(--color-border);background:var(--color-bg-card);border-radius:14px;padding:1.3rem 1.4rem;margin-bottom:1rem;}
  #wp-stats .wp2-head{display:flex;align-items:center;justify-content:space-between;gap:1.5rem;flex-wrap:wrap;border-bottom:1px solid var(--color-border);padding-bottom:1rem;margin-bottom:1rem;}
  #wp-stats .wp2-dps b{font-size:2.6rem;font-weight:800;color:var(--color-cyan);line-height:1;}
  #wp-stats .wp2-dps span{font-size:.9rem;color:var(--color-text-muted);margin-left:.35rem;letter-spacing:.08em;}
  #wp-stats .wp2-kpis{display:flex;gap:1.6rem;}
  #wp-stats .wp2-kpis label{display:block;font-size:.62rem;text-transform:uppercase;letter-spacing:.09em;color:var(--color-text-muted);font-family:var(--font-mono);margin-bottom:2px;}
  #wp-stats .wp2-kpis em{font-style:normal;font-size:1.15rem;color:#DCB96E;font-weight:600;}
  #wp-stats .wp2-dmg-h{font-family:var(--font-mono);font-size:.7rem;letter-spacing:.1em;text-transform:uppercase;color:var(--color-text-muted);display:flex;justify-content:space-between;margin-bottom:.7rem;}
  #wp-stats .wp2-dmg-h span{color:var(--color-text-primary);}
  #wp-stats .wp2-lines{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:.55rem;}
  #wp-stats .wp2-line{display:flex;align-items:center;gap:.7rem;}
  #wp-stats .wp2-ico{width:34px;height:34px;border-radius:7px;object-fit:contain;background:rgba(255,255,255,.04);flex:0 0 auto;}
  #wp-stats .wp2-nm{flex:0 0 auto;width:10rem;font-size:.9rem;color:var(--color-text-primary);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
  #wp-stats .wp2-bar{flex:1 1 auto;height:8px;background:rgba(255,255,255,.06);border-radius:5px;overflow:hidden;}
  #wp-stats .wp2-bar i{display:block;height:100%;background:linear-gradient(90deg,var(--color-cyan),#DCB96E);border-radius:5px;}
  #wp-stats .wp2-df{flex:0 0 auto;width:5.5rem;text-align:right;font-family:var(--font-mono);font-size:.9rem;color:var(--color-text-primary);}
  #wp-stats .wp2-gaps{margin-top:1rem;font-size:.75rem;color:var(--color-text-muted);}
  #wp-stats .wp2-gaps summary{cursor:pointer;}
  #wp-stats .wp2-loading{font-size:.85rem;color:var(--color-text-muted);}
  #wp-stats .wp2-pg-h{font-family:var(--font-mono);font-size:.72rem;letter-spacing:.12em;text-transform:uppercase;color:#DCB96E;margin-bottom:.6rem;}
  #wp-stats .wp2-phase{padding:.75rem 0;border-top:1px solid var(--color-border);}
  #wp-stats .wp2-phase:first-of-type{border-top:none;}
  #wp-stats .wp2-ph-top{display:flex;align-items:center;gap:1rem;}
  #wp-stats .wp2-ph-lab{flex:0 0 auto;min-width:11rem;}
  #wp-stats .wp2-ph-lab b{color:var(--color-text-primary);}
  #wp-stats .wp2-ph-bar2{flex:1 1 auto;height:10px;background:rgba(255,255,255,.06);border-radius:6px;overflow:hidden;}
  #wp-stats .wp2-ph-bar2 i{display:block;height:100%;background:linear-gradient(90deg,var(--color-cyan),#DCB96E);border-radius:6px;}
  #wp-stats .wp2-ph-load{flex:0 0 auto;background:var(--color-bg);border:1px solid var(--color-border);border-radius:6px;color:var(--color-cyan);font-family:var(--font-mono);font-size:.62rem;letter-spacing:.06em;padding:.3rem .6rem;cursor:pointer;}
  #wp-stats .wp2-ph-load:hover{border-color:var(--color-cyan);}
  #wp-stats .wp2-ph-skills{display:flex;flex-wrap:wrap;gap:.35rem;margin-top:.55rem;}
  #wp-stats .wp2-ps{display:flex;align-items:center;gap:.25rem;background:rgba(255,255,255,.03);border:1px solid var(--color-border);border-radius:6px;padding:.15rem .4rem;}
  #wp-stats .wp2-ps img{width:24px;height:24px;object-fit:contain;}
  #wp-stats .wp2-ps em{font-style:normal;font-size:.6rem;color:#DCB96E;font-family:var(--font-mono);}
  #wp-stats .wp2-pg-foot{margin-top:.9rem;font-size:.78rem;color:var(--color-text-muted);}
  .wp2-scen{display:flex;align-items:center;gap:.5rem;margin-top:1.2rem;flex-wrap:wrap;}
  .wp2-scen>span{font-family:var(--font-mono);font-size:.7rem;letter-spacing:.08em;text-transform:uppercase;color:var(--color-text-muted);margin-right:.2rem;}
  .wp2-pill{background:var(--color-bg);border:1px solid var(--color-border);border-radius:999px;color:var(--color-text-secondary);padding:.35rem .9rem;font-family:var(--font-mono);font-size:.78rem;cursor:pointer;transition:border-color .12s,color .12s,background .12s;}
  .wp2-pill:hover{border-color:var(--color-cyan);color:var(--color-text-primary);}
  .wp2-pill.active{background:rgba(124,208,255,.12);border-color:var(--color-cyan);color:var(--color-cyan);}
  #wp-optimize{margin-right:auto;}`;
  var st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);

  var scen = document.createElement("div"); scen.className = "wp2-scen";
  scen.innerHTML = "<span>Scénario</span>";
  Object.keys(SCEN).forEach(function (k) {
    var b = document.createElement("button");
    b.type = "button"; b.className = "wp2-pill" + (k === "field" ? " active" : "");
    b.textContent = SCEN[k].label; b.setAttribute("data-k", k);
    b.addEventListener("click", function () {
      curScen = k;
      scen.querySelectorAll(".wp2-pill").forEach(function (p) { p.classList.toggle("active", p.getAttribute("data-k") === k); });
    });
    scen.appendChild(b);
  });
  var actions = btn.parentNode; actions.parentNode.insertBefore(scen, actions);

  var optBtn = document.createElement("button");
  optBtn.type = "button"; optBtn.id = "wp-optimize";
  optBtn.className = "px-5 py-2 border border-cyan-500 text-cyan-300 hover:bg-cyan-600 hover:text-white rounded transition-colors";
  optBtn.textContent = "Optimize";
  actions.insertBefore(optBtn, actions.firstChild);

  var LAST_PHASES = [];

  function val(n, d) { var el = form.elements[n]; return el ? el.value : d; }
  function num(x, d) { var n = parseFloat(x); return isNaN(n) ? d : n; }
  function esc(s) { return String(s).replace(/[&<>]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]; }); }
  function slug(s) { return String(s).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""); }
  function attrsObj() { var a = {}; ATTRS.forEach(function (x) { a[x] = num(val("attr_" + x, "0"), 0); }); return a; }
  function scObj() { var s = SCEN[curScen] || SCEN.field; return { cycleDuration: s.cycleDuration, targets: s.targets, attackers: s.attackers }; }
  function stars(n) { return n > 0 ? "★".repeat(n) : "·"; }

  function loadPhase(idx) {
    var ph = LAST_PHASES[idx]; if (!ph) return;
    for (var i = 0; i < 8; i++) {
      var s = form.elements["skill" + i], stv = form.elements["skill" + i + "_stars"];
      if (s) { s.value = ""; s.dispatchEvent(new Event("change", { bubbles: true })); }
      if (stv) { stv.value = "0"; stv.dispatchEvent(new Event("change", { bubbles: true })); }
    }
    (ph.loadout || []).forEach(function (sk, i) {
      if (i >= 8) return;
      var s = form.elements["skill" + i], stv = form.elements["skill" + i + "_stars"];
      if (s) { s.value = slug(sk.name); s.dispatchEvent(new Event("change", { bubbles: true })); }
      if (stv) { stv.value = String(sk.rank); stv.dispatchEvent(new Event("change", { bubbles: true })); }
    });
    var top = document.querySelector('[data-page="my-profile-warpet"]');
    if (top) top.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function render(d) {
    var lines = (d.damages || []).filter(function (x) { return x.damageFactor != null; })
      .map(function (x) { return { name: x.name, df: +x.damageFactor }; }).sort(function (a, b) { return b.df - a.df; });
    var maxdf = lines.length ? lines[0].df : 1, total = lines.reduce(function (s, x) { return s + x.df; }, 0);
    var rows = lines.map(function (x) {
      var pct = Math.max(2, Math.round(x.df / maxdf * 100));
      return '<li class="wp2-line"><img class="wp2-ico" src="/static/warpet-skills/' + slug(x.name) +
        '.png" alt="" onerror="this.style.visibility=\'hidden\'"><span class="wp2-nm">' + esc(x.name) +
        '</span><span class="wp2-bar"><i style="width:' + pct + '%"></i></span><span class="wp2-df">' + x.df.toFixed(1) + '</span></li>';
    }).join("");
    var crit = d.critChance != null ? Number(d.critChance).toFixed(0) : "0";
    var critd = d.critDamage != null ? Number(d.critDamage).toFixed(0) : "150";
    var dmg = d.damageIncrease != null ? Number(d.damageIncrease).toFixed(1) : "0";
    var gaps = (d.gaps && d.gaps.length) ? '<details class="wp2-gaps"><summary>' + d.gaps.length +
      ' skill(s) pas encore modélisé(s)</summary><ul>' + d.gaps.map(function (g) { return "<li>" + esc(g.name) + "</li>"; }).join("") + "</ul></details>" : "";
    panel.innerHTML = '<div class="wp2-card"><div class="wp2-head"><div class="wp2-dps"><b>' + Number(d.dps || 0).toFixed(1) +
      '</b><span>DPS</span></div><div class="wp2-kpis"><div><label>Crit</label><em>' + crit + '%</em></div>' +
      '<div><label>Crit DMG</label><em>' + critd + '%</em></div><div><label>DMG</label><em>+' + dmg + '%</em></div></div></div>' +
      '<div class="wp2-dmg-h">DAMAGE <span>' + total.toFixed(1) + '</span></div><ul class="wp2-lines">' + rows + '</ul>' + gaps + '</div>';
  }

  function renderPG(d) {
    LAST_PHASES = d.phases || [];
    var rows = LAST_PHASES.map(function (p, idx) {
      var sk = (p.loadout || []).map(function (s) {
        return '<span class="wp2-ps"><img src="/static/warpet-skills/' + slug(s.name) +
          '.png" alt="" onerror="this.style.visibility=\'hidden\'"><em>' + stars(s.rank) + '</em></span>';
      }).join("");
      return '<div class="wp2-phase"><div class="wp2-ph-top"><div class="wp2-ph-lab"><b>' + esc(p.label) +
        '</b> <small style="color:var(--color-text-muted);font-family:var(--font-mono);font-size:.62rem">~' +
        (p.coin || 0).toLocaleString() + ' coin · ' + (p.pct || 0) + '% · ' + (p.dps || 0).toFixed(0) + ' DPS</small></div>' +
        '<div class="wp2-ph-bar2"><i style="width:' + (p.pct || 0) + '%"></i></div>' +
        '<button type="button" class="wp2-ph-load" data-ph="' + idx + '">LOAD</button></div>' +
        '<div class="wp2-ph-skills">' + sk + '</div></div>';
    }).join("");
    panel.innerHTML = '<div class="wp2-card"><div class="wp2-pg-h">Progression Guide — ' + esc(d.warpetName || "") + '</div>' +
      rows + '<div class="wp2-pg-foot">Endgame : <b style="color:var(--color-cyan)">' + (d.finalDps || 0).toFixed(1) +
      ' DPS</b> · coût total ~' + (d.coinTotal || 0).toLocaleString() + ' coin' + (d.amberTotal ? ' + ' + d.amberTotal + ' amber' : '') + '</div></div>';
    panel.querySelectorAll(".wp2-ph-load").forEach(function (b) {
      b.addEventListener("click", function () { loadPhase(parseInt(b.getAttribute("data-ph"), 10)); });
    });
  }

  function post(url, payload, cb) {
    panel.hidden = false; panel.innerHTML = '<p class="wp2-loading">Calcul…</p>';
    fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload), credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(cb).catch(function (e) { panel.innerHTML = '<p class="wp2-loading" style="color:#ff8c8c">Erreur : ' + esc(e.message || e) + '</p>'; });
  }

  btn.addEventListener("click", function () {
    var skills = [];
    for (var i = 0; i < 8; i++) skills.push({ slug: val("skill" + i, "") || "", stars: parseInt(val("skill" + i + "_stars", "0"), 10) || 0 });
    post("/api/warpet/stats-form", { pet: val("pet", "") || "", attributes: attrsObj(), skills: skills, settings: scObj() }, render);
  });

  optBtn.addEventListener("click", function () {
    var pool = [], sel = form.elements["skill0"];
    if (sel) Array.prototype.forEach.call(sel.options, function (o) { if (o.value) pool.push(o.value); });
    post("/api/warpet/optimize-form", { pet: val("pet", "") || "", attributes: attrsObj(), candidates: pool, settings: scObj() }, renderPG);
  });

  // --- Warpet Regenerate (#62) : compare roll actuel vs nouveau roll ---
  var regenSnap = null;
  var regenBtn = document.createElement("button");
  regenBtn.type = "button"; regenBtn.id = "wp-regen";
  regenBtn.className = "px-5 py-2 border border-amber-500 text-amber-300 hover:bg-amber-600 hover:text-white rounded transition-colors";
  regenBtn.textContent = "Regenerate";
  actions.insertBefore(regenBtn, optBtn.nextSibling);

  function curSlots() {
    var a = [];
    for (var i = 0; i < 8; i++) {
      var sl = val("skill" + i, "") || "";
      if (sl) a.push({ slug: sl, stars: parseInt(val("skill" + i + "_stars", "0"), 10) || 0 });
    }
    return a;
  }
  function post2(payload, cb) {
    fetch("/api/warpet/stats-form", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload), credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); }).then(cb)
      .catch(function (e) { panel.innerHTML = '<p class="wp2-loading" style="color:#ff8c8c">Erreur : ' + esc(e.message || e) + '</p>'; });
  }
  function nm(sl) { return sl.split("-").map(function (w) { return w ? w[0].toUpperCase() + w.slice(1) : w; }).join(" "); }

  regenBtn.addEventListener("click", function () {
    regenSnap = curSlots();
    panel.hidden = false;
    panel.innerHTML = '<div class="wp2-card"><div class="wp2-pg-h">Warpet Regenerate</div>' +
      '<p style="font-size:.85rem;color:var(--color-text-secondary)">Roll <b>actuel</b> enregistré (' + regenSnap.length +
      ' skills). Mets ton <b>nouveau roll</b> dans les slots ci-dessus, puis clique Comparer.</p>' +
      '<button type="button" id="wp-regen-cmp" class="px-4 py-2 mt-2 border border-cyan-500 text-cyan-300 hover:bg-cyan-600 hover:text-white rounded transition-colors">Comparer au roll actuel</button></div>';
    document.getElementById("wp-regen-cmp").addEventListener("click", function () {
      var neo = curSlots();
      panel.innerHTML = '<p class="wp2-loading">Comparaison…</p>';
      post2({ pet: val("pet", "") || "", attributes: attrsObj(), skills: regenSnap, settings: scObj() }, function (a) {
        post2({ pet: val("pet", "") || "", attributes: attrsObj(), skills: neo, settings: scObj() }, function (b) {
          renderRegen(a, b, regenSnap, neo);
        });
      });
    });
  });

  function renderRegen(a, b, snapA, snapB) {
    var da = +a.dps || 0, db = +b.dps || 0, delta = da > 0 ? (db - da) / da * 100 : 0;
    var verdict, color;
    if (db > da * 1.02) { verdict = "Prends le NOUVEAU roll"; color = "#7CFFB2"; }
    else if (db < da * 0.98) { verdict = "GARDE l'actuel"; color = "#ff8c8c"; }
    else { verdict = "Trop proche — au choix"; color = "#DCB96E"; }
    var sa = snapA.map(function (x) { return x.slug; }), sb = snapB.map(function (x) { return x.slug; });
    var lost = sa.filter(function (x) { return sb.indexOf(x) < 0; });
    var gain = sb.filter(function (x) { return sa.indexOf(x) < 0; });
    panel.innerHTML = '<div class="wp2-card"><div class="wp2-pg-h">Warpet Regenerate — verdict</div>' +
      '<div style="display:flex;gap:2rem;align-items:flex-end;margin-bottom:.8rem">' +
        '<div><div style="font-size:.62rem;text-transform:uppercase;color:var(--color-text-muted);font-family:var(--font-mono)">Actuel</div>' +
        '<div style="font-size:1.6rem;font-weight:700">' + da.toFixed(1) + '<span style="font-size:.8rem;color:var(--color-text-muted)"> DPS</span></div></div>' +
        '<div><div style="font-size:.62rem;text-transform:uppercase;color:var(--color-text-muted);font-family:var(--font-mono)">Nouveau roll</div>' +
        '<div style="font-size:1.6rem;font-weight:700;color:var(--color-cyan)">' + db.toFixed(1) + '<span style="font-size:.8rem;color:var(--color-text-muted)"> DPS</span></div></div>' +
        '<div style="font-size:1.1rem;font-weight:700;color:' + (delta >= 0 ? "#7CFFB2" : "#ff8c8c") + '">' + (delta >= 0 ? "+" : "") + delta.toFixed(1) + '%</div></div>' +
      '<div style="font-size:1.1rem;font-weight:700;color:' + color + ';margin-bottom:.6rem">' + verdict + '</div>' +
      (lost.length ? '<div style="font-size:.82rem;color:#ff8c8c">Tu perds : ' + lost.map(nm).join(", ") + '</div>' : '') +
      (gain.length ? '<div style="font-size:.82rem;color:#7CFFB2">Tu gagnes : ' + gain.map(nm).join(", ") + '</div>' : '') +
      '<button type="button" id="wp-regen-again" class="px-4 py-2 mt-3 border border-amber-500 text-amber-300 hover:bg-amber-600 hover:text-white rounded transition-colors">Nouveau snapshot</button></div>';
    document.getElementById("wp-regen-again").addEventListener("click", function () { regenBtn.click(); });
  }

})();
