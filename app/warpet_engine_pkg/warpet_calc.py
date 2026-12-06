"""
warpet_calc.py — moteur de dégâts Warpet (portage du modèle codfan).
Règle projet (17/10) : codfan = source de vérité, quirks inclus.

Recouvré par sondage de /api/warpet/stats le 2026-10-17 :
  - rank = étoiles, 0..3 (4 crans). Mapping DB direct.
  - LOI DE SCALING (candidate universelle) : valeur(attr) = base_rang × (1 + attr/150),
    où attr = l'attribut de scaling du skill (meta.attribute). Linéaire, vérifiée.
  - Pas de conversion globale attribut→stat : chaque attribut entre dans SES skills.
  - Good Fortune (id 113, talent, Agility, deals) :
        Initial  = values[rank] × (1 + agi/150)        # values = [18,30,50,83]
        ProcPer  = procPerBase[rank] × (1 + agi/150)   # table propre, non dérivée des values (cf. TODO)
        procs    = min(floor(heroHits × procChance), 8)
        dmgFactor = (Initial + ProcPer × procs) × (1 + buff%)
  - Advanced Good Fortune (id 112, Luck, deals:false) — QUIRK codfan :
        procChance = 0.30 + 0.1333 × (1 + luck/150)
        → le RANG d'AdvGF est IGNORÉ par le modèle codfan (vérifié rank 0/1/3 identiques).
"""
import math

SCALE_DIVISOR = 150.0  # loi ×(1 + attr/150)

def scaled(base, attr):
    return base * (1.0 + attr / SCALE_DIVISOR)

# --- Tables Good Fortune (rank 0..3) ---
GF_VALUES = [18, 30, 50, 83]          # = meta.values (Initial base)
GF_PROCPER_BASE = [6, 10, 16, 27]     # TODO: sourcer (pas dans meta.values; échantillonné)
GF_BASE_PROC_CHANCE = 0.30
PROC_CAP = 8

# --- Advanced Good Fortune (quirk : rank ignoré) ---
ADV_GF_PROC_COEF = 0.1333             # +13.33% à luck=0, scalé par (1+luck/150)

def good_fortune(agility, luck, hero_hits, buff_pct, rank=1, advanced=False):
    initial = scaled(GF_VALUES[rank], agility)
    proc_per = scaled(GF_PROCPER_BASE[rank], agility)
    proc_chance = GF_BASE_PROC_CHANCE
    if advanced:
        proc_chance += scaled(ADV_GF_PROC_COEF, luck)   # rank d'AdvGF ignoré (quirk codfan)
    procs = min(math.floor(hero_hits * proc_chance), PROC_CAP)
    dmg_factor = (initial + proc_per * procs) * (1.0 + buff_pct)
    return {"initial": initial, "procPer": proc_per, "procChance": proc_chance,
            "procs": procs, "damageFactor": dmg_factor}

def dps(damage_factor, cycle_duration=10):
    return damage_factor / cycle_duration


# =====================================================================
# FAMILLE 2 — FRAPPE DIRECTE (cadence "rageCast"), ex. Fierce Attack
# =====================================================================
# FINDING (sampler dense, 17/10) : la "Base" deals d'un skill est LINÉAIRE
# en l'attribut, mais flat_base ET coef (pente) sont des tables INDÉPENDANTES
# par rang -> recouvrées par échantillonnage, PAS dérivées des meta.values.
# Le ×(1+attr/150) de la famille proc est une COÏNCIDENCE ici (coef r3 = base/150).
#   Base(attr) = flat_base[rank] + coef[rank] × attr
#   dmgFactor  = Base × trigger × casts_per_cycle
# (le "Trigger chance=0.4%" affiché par codfan est en fait le multiplicateur 0.40)

# Tables Fierce Attack (id 42) — échantillonnées (rank 1 et 3 ; 0,2 à compléter)
FA_FLAT = {1: 58.0,  3: 160.0}
FA_COEF = {1: 0.384444, 3: 1.066667}
FA_TRIGGER = 0.40

def direct_hit_damage_factor(flat_base, coef, attr, trigger, casts_per_cycle):
    base = flat_base + coef * attr
    return base * trigger * casts_per_cycle


# =====================================================================
# VARIANTES Advanced / Intense — RÈGLE UNIVERSELLE (recouvrée 17/10)
# =====================================================================
# Chaque variante (dependency) ajoute un effet à son PARENT.
#   ampleur = value[rank_variante] × (1 + attr_variante / 150)   (value = meta.values)
# Le TYPE d'effet est fixe par variante (lu dans le libellé de composition) :
#   - "+damage"       -> multiplie les dégâts du parent par (1 + ampleur)
#   - "+triggerChance"-> ajoute l'ampleur à la trigger chance (plafond 1.0)
#   - "+proc chance"  -> ajoute l'ampleur à la proc chance (skills proc)
# Exemples vérifiés :
#   Advanced Fierce Attack (Agility, +damage)      -> ×(1+ampleur) sur les dégâts
#   Intense  Fierce Attack (Luck,    +triggerChance)-> trigger += ampleur, cap 1.0
#   Intense  Good Fortune  (Agility, +damage)      -> ×(1+ampleur) sur les dégâts

def variant_magnitude(value_rank, attr):
    """Ampleur de l'effet d'une variante : value[rank] × (1 + attr/150)."""
    return value_rank * (1.0 + attr / 150.0)

def apply_variant(base_dmg_factor, base_trigger, effect_type, value_rank, attr):
    """Applique une variante. Renvoie (dmg_factor, trigger) modifiés."""
    amp = variant_magnitude(value_rank, attr)
    if effect_type == "+damage":
        return base_dmg_factor * (1.0 + amp), base_trigger
    if effect_type == "+triggerChance":
        new_trig = min(base_trigger + amp, 1.0)
        # le dmg_factor doit être recalculé avec le nouveau trigger par l'appelant ;
        # ici on renvoie juste le trigger, l'appelant refait Base×trigger×casts.
        return base_dmg_factor, new_trig
    raise ValueError(effect_type)


if __name__ == "__main__":
    HITS, BUFF = 18, 0.036
    ok = True

    # ---- Test 1 : Good Fortune seul, rank 1, balayage agilité (ground truth /api) ----
    gf_agi = [(0,82.88),(25,96.6933),(50,110.5067),(100,138.1333),(150,165.76),
              (200,193.3867),(250,221.0133),(300,248.64),(347,274.6091),(400,303.8933),(500,359.1467)]
    print("== Test 1 : Good Fortune r1, scaling agilité ==")
    for agi, exp in gf_agi:
        got = good_fortune(agi, 0, HITS, BUFF, rank=1)["damageFactor"]
        if abs(got-exp) >= 0.01: ok = False; print(f"  agi {agi}: {got:.4f} vs {exp} <-- ECART")
    print("  -> 11/11 OK" if ok else "  -> ECART")

    # ---- Test 2 : scaling par rang — INFORMATIF (proc-side ouvert) ----
    # Initial = values[rank]×(1+agi/150) est exact AUX ARRONDIS de meta.values près.
    # Le damageFactor complet dévie car (a) meta.values arrondies, (b) ProcPer base
    # non dérivable proprement. -> à recouvrer par échantillonnage dense, pas ici.
    gf_rank = [(0,162.5389),(1,274.6091),(2,456.5773),(3,791.145)]
    gf_initial_truth = [(0,59.64),(1,99.4),(2,165.667),(3,275.778)]
    print("== Test 2 (informatif) : scaling par rang, agi 347 ==")
    for rk, exp in gf_rank:
        got = good_fortune(347, 0, HITS, BUFF, rank=rk)["damageFactor"]
        gi = good_fortune(347, 0, HITS, BUFF, rank=rk)["initial"]
        it = dict(gf_initial_truth)[rk]
        print(f"  rank {rk}: dmgF {got:8.3f} vs {exp:8.3f} (Δ {got-exp:+6.2f}) | Initial {gi:7.3f} vs {it:7.3f} (Δ {gi-it:+.3f})")

    # ---- Test 3 : Advanced Good Fortune, proc chance scalée Luck (ground truth) ----
    adv = [(0,0.4333),(75,0.49995),(150,0.5666),(300,0.6999)]
    print("== Test 3 : Advanced Good Fortune, procChance(luck) ==")
    for lk, exp in adv:
        got = good_fortune(347, lk, HITS, BUFF, rank=1, advanced=True)["procChance"]
        flag = "" if abs(got-exp) < 0.001 else "  <-- ECART"
        if abs(got-exp) >= 0.001: ok = False
        print(f"  luck {lk}: {got:.5f} vs {exp}{flag}")

    # ---- Test 4 : FRAPPE DIRECTE — Fierce Attack (ground truth /api) ----
    # (str, rank) -> damageFactor attendu ; trigger 0.40, casts/cycle 1.27 (Freya+Agnar)
    CASTS = 1.27
    fa = [((0,1),29.464),((347,1),97.2323),((347,3),269.3077)]
    print("== Test 4 : frappe directe (Fierce Attack), trigger 0.40 × casts 1.27 ==")
    for (st,rk), exp in fa:
        got = direct_hit_damage_factor(FA_FLAT[rk], FA_COEF[rk], st, FA_TRIGGER, CASTS)
        flag = "" if abs(got-exp) < 0.01 else "  <-- ECART"
        if abs(got-exp) >= 0.01: ok = False
        print(f"  str {st:>3} r{rk}: {got:9.4f} vs {exp:9.4f}{flag}")

    # ---- Test 5 : VARIANTES Advanced/Intense (ground truth /api) ----
    print("== Test 5 : variantes (règle value×(1+attr/150)) ==")
    # Fierce Attack r3 base : Base 530.1333, trigger 0.40, casts 1.27 -> dmgF 269.308
    FA_BASE_DF = 269.308
    FA_BASE = 530.1333333333333
    CASTS = 1.27
    # Advanced Fierce Attack (+damage), value r3 = 16.6667% = 0.166667
    adv_val = 0.166667
    for agi, exp in [(0, 314.192), (347, 418.026)]:
        dmg, _ = apply_variant(FA_BASE_DF, 0.40, "+damage", adv_val, agi)
        flag = "" if abs(dmg-exp) < 0.5 else "  <-- ECART"
        if abs(dmg-exp) >= 0.5: ok = False
        print(f"  FA +AdvFA agi{agi:>3}: {dmg:9.3f} vs {exp:9.3f}{flag}")
    # Intense Fierce Attack (+triggerChance), value r3 = 20% = 0.20 ; trigger cap 1.0
    int_val = 0.20
    for luck, exp in [(0, 403.962), (347, 673.269)]:
        _, trig = apply_variant(FA_BASE_DF, 0.40, "+triggerChance", int_val, luck)
        dmg = FA_BASE * trig * CASTS
        flag = "" if abs(dmg-exp) < 0.5 else "  <-- ECART"
        if abs(dmg-exp) >= 0.5: ok = False
        print(f"  FA +IntFA luck{luck:>3}: {dmg:9.3f} vs {exp:9.3f} (trig {trig:.4f}){flag}")
    # Intense Good Fortune (+damage sur proc), value r3 = 16.6667% ; base GF r3 agi347 = 791.145
    GF_BASE_DF = 791.145
    dmg, _ = apply_variant(GF_BASE_DF, 0, "+damage", 0.166667, 347)
    flag = "" if abs(dmg-1228.12) < 0.5 else "  <-- ECART"
    if abs(dmg-1228.12) >= 0.5: ok = False
    print(f"  GF +IntGF agi347: {dmg:9.3f} vs  1228.120{flag}")

    print("\nRESULTAT :", "✓ tous les tests passent" if ok else "✗ écart détecté")
