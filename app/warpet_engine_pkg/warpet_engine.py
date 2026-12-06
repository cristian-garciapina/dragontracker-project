"""
warpet_engine.py — ORCHESTRATEUR du moteur Warpet (jalon 1).
Règle projet (17/10) : codfan = source de vérité, quirks et approximations inclus.

RÔLE
----
Prend un BUILD complet (pet + 8 skills {id,rank} + 6 attributs + scénario + pairing)
et sort le DPS total en reproduisant codfan. Contrat d'entrée/sortie aligné sur
POST /api/warpet/stats pour que la validation soit 1:1 et que l'intégration site
(route + DB) soit un simple branchement.

PRINCIPE D'ASSEMBLAGE
---------------------
Chaque signature (talent) a un ADAPTATEUR dans MODEL_REGISTRY qui :
  - route vers la bonne fonction physique (warpet_calc / _other_mechanics / _variants),
  - déclare sa COUVERTURE : "full" | "partial" | "gap",
  - renvoie le damageFactor de base (hors buffs build-wide), ou None si non modélisé.
L'orchestrateur agrège les lignes couvertes, applique les buffs connus, calcule le DPS,
et DRESSE LA LISTE DES TROUS (`gaps`) : signatures non modélisées, buffs non modélisés,
variantes au type d'effet non relevé. C'est le livrable clé du jalon 1 : prouver
l'assemblage ET borner automatiquement ce qui reste à sonder (jalon 2).

COUVERTURE (rappel ENGINE-PLAN §2)
  full    : physique vérifiée au chiffre contre codfan (éventuellement au scénario par défaut).
  partial : base calculable (flat/coef du catalogue) mais un facteur reste à sonder
            (cadence, buff propre, sous-modèle hors scénario par défaut).
  gap     : signature/variante non encore modélisée -> à sonder au jalon 2.
"""
import json
import os

import warpet_calc as wc
import warpet_other_mechanics as wom
import warpet_variants as wv
import warpet_pairing as wp

_HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    with open(os.path.join(_HERE, name), encoding="utf-8") as f:
        return json.load(f)


CATALOGUE = {s["_id"]: s for s in _load("warpet_skills_catalogue.json")["skills"]}
SIGNATURES = {s["id"]: s for s in _load("warpet_signatures.json")["signatures"]}

ATTR_KEY = {
    "Strength": "strength", "Agility": "agility", "Intelligence": "intelligence",
    "Endurance": "endurance", "Spirit": "spirit", "Luck": "luck",
}

# --- buffs "Warpet Skill Damage" connus (id signature -> {rank: %}) -----------
# Seule donnée relevée au chiffre : Good Fortune r1 = 3.6% (fixture Bullionbeast).
# Tout le reste est un modelGap codfan (buff propre des skills non tabulé) -> flaggé.
KNOWN_SKILL_DMG_BUFF = {
    113: {1: 0.036},   # Good Fortune / Auspicious Mark
}


class Line:
    """Une ligne de dégât produite par un skill du loadout."""
    def __init__(self, skill_id, name, damage_factor, coverage, note=""):
        self.skill_id = skill_id
        self.name = name
        self.damage_factor = damage_factor      # None si non calculable (gap)
        self.coverage = coverage                 # full | partial | gap
        self.note = note


# =====================================================================
# ADAPTATEURS PAR SIGNATURE
# Chacun : (ctx) -> Line.  ctx fournit attributs, rank, scénario, pairing.
# =====================================================================

def _attr(ctx, name):
    return ctx["attributes"].get(ATTR_KEY[name], 0)

def _base_direct(ctx, sig):
    """Base(attr) = flat[rank] + coef[rank] × attr (famille directe, loi recouvrée)."""
    r = str(ctx["rank"])
    attr = _attr(ctx, sig["attr"])
    return sig["flat"][r] + sig["coef"][r] * attr


def ad_good_fortune(ctx, sig):
    # proc : Initial + ProcPer×procs, procs = min(floor(heroHits×procChance),8)
    agi = _attr(ctx, "Agility"); luck = _attr(ctx, "Luck")
    res = wc.good_fortune(agi, luck, ctx["heroHits"], 0.0, rank=ctx["rank"])
    # couverture : exacte r1 (fixture) ; table ProcPer échantillonnée -> partial au global
    cov = "full" if ctx["rank"] == 1 else "partial"
    return Line(113, "Good Fortune", res["damageFactor"], cov,
                "" if cov == "full" else "ProcPer base échantillonné (rangs 0/2/3 à affiner)")

def ad_coil(ctx, sig):
    return Line(32, "Coil", wom.coil(_attr(ctx, "Strength"), ctx["rank"]), "full")

def ad_firecage(ctx, sig):
    df = wom.firecage(_attr(ctx, "Intelligence"), ctx["targets"], ctx["rank"])
    return Line(43, "Firecage", df, "full")

def ad_corrosion(ctx, sig):
    df = wom.corrosion(_attr(ctx, "Luck"), ctx["cycle"], rank=ctx["rank"])["total"]
    return Line(121, "Corrosion", df, "full", "stacks=6 (3 légions, scénario par défaut)")

def ad_mischief(ctx, sig):
    df = wom.mischief(_attr(ctx, "Agility"), ctx["rank"])["total"]
    return Line(124, "Mischief", df, "full")

def ad_stone_aura(ctx, sig):
    return Line(95, "Stone Aura", 0.0, "full", "soin -> 0 DPS")

def ad_friendship(ctx, sig):
    return Line(128, "Friendship", 0.0, "full", "buff % -> 0 DPS autonome")

# --- directes à sous-modèle parent vérifié (Base -> damageFactor) -------------
def ad_puncture(ctx, sig):
    return Line(85, "Puncture", wv.puncture(_base_direct(ctx, sig)), "full")

def ad_gleaming_blade(ctx, sig):
    return Line(46, "Gleaming Blade", wv.gleaming_blade(_base_direct(ctx, sig)), "full",
                "uptime 0.8382 (scénario par défaut)")

def ad_quickening(ctx, sig):
    return Line(88, "Quickening", wv.quickening(_base_direct(ctx, sig)), "full")

def ad_soul_source(ctx, sig):
    return Line(94, "Soul Source", wv.soul_source(_base_direct(ctx, sig)), "full")

def ad_icecore(ctx, sig):
    casts = sig.get("casts") or wp.casts_per_cycle(ctx["cycle"], ctx["attackers"])
    return Line(51, "Icecore", wv.icecore(_base_direct(ctx, sig), rage_casts=casts), "full",
                "légions=1 (sans variante Advanced)")

def ad_painbloom(ctx, sig):
    casts = sig.get("casts") or wp.casts_per_cycle(ctx["cycle"], ctx["attackers"])
    return Line(83, "Painbloom", wv.icecore(_base_direct(ctx, sig), rage_casts=casts), "partial",
                "modèle Icecore-like (légions) — à confirmer au chiffre")

def ad_outburst(ctx, sig):
    aoe = 1.7 if ctx["targets"] >= 3 else 1.0
    return Line(81, "Outburst", wv.outburst(_base_direct(ctx, sig), aoe=aoe), "full",
                "marks=5, perMark=0.05 (scénario par défaut)")

def ad_arrogance(ctx, sig):
    return Line(25, "Arrogance", wv.arrogance(_base_direct(ctx, sig)), "full",
                "consumedMarks=9 (cap par défaut)")

def ad_north_wind(ctx, sig):
    # crit fold : inerte sans source de critRate -> Base seule (quirk codfan)
    return Line(107, "North Wind", _base_direct(ctx, sig), "partial",
                "crit fold inerte sans critRate source")

def ad_barbarism(ctx, sig):
    # ligne "rate" : base×trigger×cycle×attackers — trigger non tabulé -> partial
    base = _base_direct(ctx, sig)
    return Line(26, "Barbarism", base, "partial", "ligne rate : trigger×cycle×attackers à sonder")

# --- signatures sondées au jalon 2 (live 2026-10-18, scénario Field par défaut) ---
def _ad_identity(sid, name):
    def ad(ctx, sig):
        return Line(sid, name, wv.identity(_base_direct(ctx, sig)), "full", "df = Base (ligne directe 1:1)")
    return ad

def ad_concentration(ctx, sig):
    return Line(33, "Concentration", wv.concentration(_base_direct(ctx, sig)), "full",
                "procChance 0.3 × defBreaks 3 (scénario par défaut)")

def ad_infection(ctx, sig):
    return Line(52, "Infection", wv.infection_rate(_base_direct(ctx, sig)), "full",
                "rate DoT : procProb 0.2256 × cycle × crit garanti ×1.5 (scénario par défaut)")

def ad_ravage(ctx, sig):
    return Line(89, "Ravage", wv.ravage(_base_direct(ctx, sig), _attr(ctx, "Luck")), "full",
                "avgCycleProc linéaire(luck), pairing Ffraegar+Syndrion par défaut")

def ad_moonrage(ctx, sig):
    pct = round(_base_direct(ctx, sig), 2)   # codfan arrondit le pct au centième (quirk)
    return Line(80, "Moonrage", wv.moonrage(pct, legions=2, targets_hit=2.1), "full",
                "pct × 3435 × 2 légions × 2.1 cibles (réf LegionRageDF codfan)")

def ad_blowoff(ctx, sig):
    return Line(110, "Blowoff", wv.blowoff(_base_direct(ctx, sig), _attr(ctx, "Strength")), "full",
                "Initial + ProcPer×(1+str/150) × 3.7 parries (scénario par défaut)")

def ad_frost_armor(ctx, sig):
    base = _base_direct(ctx, sig)
    return Line(117, "Frost Armor", wv.rate_line(base, 0.4, ctx["cycle"], ctx["attackers"]), "full",
                "rate : procChance 0.4 × cycle × attackers (bouclier réf Madeline)")


MODEL_REGISTRY = {
    # other (fonctions dédiées)
    32: ad_coil, 43: ad_firecage, 121: ad_corrosion, 124: ad_mischief,
    95: ad_stone_aura, 128: ad_friendship,
    # proc
    113: ad_good_fortune,
    # directes à sous-modèle vérifié
    85: ad_puncture, 46: ad_gleaming_blade, 88: ad_quickening, 94: ad_soul_source,
    51: ad_icecore, 83: ad_painbloom, 81: ad_outburst, 25: ad_arrogance,
    107: ad_north_wind, 26: ad_barbarism,
    # sondées au jalon 2 (live 2026-10-18)
    33: ad_concentration, 40: _ad_identity(40, "Exuberance"),
    52: ad_infection, 89: ad_ravage,
    92: _ad_identity(92, "Shadow Hunter"), 98: _ad_identity(98, "Tempest"),
    115: _ad_identity(115, "Foxfire"),
    80: ad_moonrage, 110: ad_blowoff, 117: ad_frost_armor,
}


# =====================================================================
# ORCHESTRATEUR
# =====================================================================

def _classify(skill_id):
    """talent(signature) | variant | support(0 DPS) | unknown, d'après le catalogue."""
    meta = CATALOGUE.get(skill_id)
    if meta is None:
        return "unknown", None
    if meta.get("talent"):
        return "signature", meta
    if meta.get("dependency"):
        return "variant", meta
    return "support", meta


def compute_build(build):
    """
    build = {
      warpetName, attributes{strength..luck}, skills[8]({id,rank}|None),
      settings{cycleDuration,targets,attackers}, pairing{main,deputy}|None
    }
    -> dict aligné codfan : rageCastInterval, castsPerCycle, heroHits,
       damageFactor, dps, damages[], buffs, gaps[].
    """
    st = build["settings"]
    cycle = st["cycleDuration"]; targets = st["targets"]; attackers = st["attackers"]

    # pairing -> rci / casts / heroHits
    pairing = build.get("pairing")
    if pairing and pairing.get("main"):
        main, deputy = pairing["main"], pairing.get("deputy", "None")
    else:
        pr = wp.DEFAULT_PAIRING.get(build["warpetName"], (None, None))
        main, deputy = pr
    hero_hits = wp.hero_hits(main, deputy)
    rci = wp.rage_cast_interval(attackers)
    casts = wp.casts_per_cycle(cycle, attackers)

    ctx = {
        "attributes": build["attributes"], "cycle": cycle, "targets": targets,
        "attackers": attackers, "heroHits": hero_hits, "castsPerCycle": casts, "rci": rci,
    }

    lines, gaps = [], []
    buff_pct = 0.0
    buff_notes = []

    loadout = [s for s in build["skills"] if s]
    for s in loadout:
        sid, rank = s["id"], s["rank"]
        kind, meta = _classify(sid)
        name = meta["name"] if meta else f"#{sid}"

        if kind == "unknown":
            gaps.append({"id": sid, "name": name, "reason": "skill absent du catalogue"})
            continue

        if kind == "support":
            # 0 DPS ; peut porter un buff "Warpet Skill Damage" non modélisé
            if meta.get("deals") is False:
                gaps.append({"id": sid, "name": name,
                             "reason": "support (buff/soin) : contribution buff non modélisée"})
            continue

        if kind == "variant":
            # le type d'effet des 61 variantes n'est pas relevé (ENGINE-PLAN §2)
            gaps.append({"id": sid, "name": name,
                         "reason": f"variante de {meta.get('dependency')} : type d'effet non relevé (jalon 2)"})
            continue

        # --- signature ---
        sig = SIGNATURES.get(sid)
        adapter = MODEL_REGISTRY.get(sid)
        if adapter is None or sig is None:
            gaps.append({"id": sid, "name": name, "reason": "signature sans adaptateur"})
            continue
        ctx["rank"] = rank
        line = adapter(ctx, sig)
        lines.append(line)
        if line.coverage == "gap" or line.damage_factor is None:
            gaps.append({"id": sid, "name": name, "reason": line.note or "non modélisée"})
        elif line.coverage == "partial":
            gaps.append({"id": sid, "name": name, "reason": "partiel : " + line.note})

        # buff propre connu
        bt = KNOWN_SKILL_DMG_BUFF.get(sid, {})
        if rank in bt:
            buff_pct += bt[rank]
            buff_notes.append(f"{name} r{rank}: +{bt[rank]*100:.1f}% (Warpet Skill Damage)")

    # agrégation (lignes calculables uniquement)
    base_df = sum(l.damage_factor for l in lines if l.damage_factor is not None)
    damage_factor = base_df * (1.0 + buff_pct)
    dps = damage_factor / cycle if cycle else 0.0

    return {
        "warpetName": build["warpetName"],
        "pairing": {"main": main, "deputy": deputy},
        "rageCastInterval": rci,
        "castsPerCycle": casts,
        "heroHits": hero_hits,
        "damageFactorBase": base_df,
        "buffPct": buff_pct,
        "buffNotes": buff_notes,
        "damageFactor": damage_factor,
        "dps": dps,
        "damages": [{"id": l.skill_id, "name": l.name, "damageFactor": l.damage_factor,
                     "coverage": l.coverage, "note": l.note} for l in lines],
        "gaps": gaps,
    }


def _fmt(res):
    out = [f"Warpet: {res['warpetName']}  pairing={res['pairing']['main']}+{res['pairing']['deputy']}"
           f"  heroHits={res['heroHits']}  rci={res['rageCastInterval']:.4f}  casts/cycle={res['castsPerCycle']:.4f}"]
    for d in res["damages"]:
        df = "—" if d["damageFactor"] is None else f"{d['damageFactor']:.4f}"
        out.append(f"  [{d['coverage']:<7}] {d['name']:<16} df={df:>12}  {d['note']}")
    if res["buffNotes"]:
        out.append("  buffs: " + "; ".join(res["buffNotes"]))
    out.append(f"  => damageFactor={res['damageFactor']:.4f}  dps={res['dps']:.4f}")
    if res["gaps"]:
        out.append("  GAPS:")
        for g in res["gaps"]:
            out.append(f"    - {g['name']} (#{g['id']}): {g['reason']}")
    return "\n".join(out)


if __name__ == "__main__":
    print("warpet_engine chargé :", len(CATALOGUE), "skills,", len(SIGNATURES), "signatures,",
          len(MODEL_REGISTRY), "adaptateurs.")
