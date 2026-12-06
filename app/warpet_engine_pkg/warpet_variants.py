"""
warpet_variants.py — variantes Advanced/Intense + sous-modèles parent du moteur Warpet.
Recouvré par sondage de /api/warpet/stats le 2026-10-17 (session codfan). Règle projet :
codfan = source de vérité, quirks inclus. RIEN d'inventé : chaque terme est lu dans la
`composition` que codfan renvoie, et vérifié au chiffre.

RÈGLE UNIVERSELLE DES VARIANTES
  ampleur = values[rang] × (1 + attrVariante/150)
  appliquée au TERME du parent que codfan nomme dans la composition :
    +damage | +trigger | +proc | +% par Mark | +critRate | nouvelle ligne includedDamage
    | +1 légion (par seuil d'attribut) | +cap de stacks

CRIT (modèle codfan)
  critDamage = 1.5 (150%) fixe. Dégâts attendus ×= (1 + critRate × (critDamage - 1)).
  Le champ global critChance reste 0 (quirk) : le crit est appliqué PAR SKILL dans sa compo.
  Les variantes crit-DAMAGE-seule (Intense Mischief) sont INERTES sans source de critRate.
"""

def mag(values_rank, attr):            # ampleur universelle
    return values_rank * (1.0 + attr / 150.0)

CRIT_DAMAGE = 1.5
def crit_expected_mult(crit_rate):     # multiplicateur attendu
    return 1.0 + crit_rate * (CRIT_DAMAGE - 1.0)

# =====================================================================
# SOUS-MODÈLES PARENT (base, rang 3, vérifiés au chiffre)
# =====================================================================

def puncture(base, final_stack_mult=0.016, instances=4, uptime=1.0):
    # f = base × (1 + finalStackMult × instances × uptime)   ; IntPuncture: finalStackMult += mag
    return base * (1.0 + final_stack_mult * instances * uptime)

def gleaming_blade(base, max_impale=3, imp_mult=0.05, uptime=0.8382):
    # f = base × maxImpale × (1 + impMult × uptime)           ; AdvGB: impMult += mag (0.05->0.5)
    return base * max_impale * (1.0 + imp_mult * uptime)

def quickening(base, stacks=9):        # f = base × stacks     ; AdvQuickening: stacks += ⌊agi/seuil⌋
    return base * stacks

def soul_source(base, max_stack=4, stack_mult=0.08):
    # f = base × (1 + maxStack × stackMult)                    ; IntSoulSource: maxStack += ⌊spi/seuil⌋
    return base * (1.0 + max_stack * stack_mult)

def icecore(base, duration=3, rage_casts=2.54, legions=1):
    # f = base × duration × rageCasts × legions               ; AdvIcecore: legions = 1+⌊spi/seuil⌋
    return base * duration * rage_casts * legions

def outburst(base, marks=5, per_mark=0.05, aoe=1.0):
    # f = base × (1 + marks×perMark) × aoe  ; IntOutburst: perMark += mag ; AoE(t1)=1, (t3)=1.7
    return base * (1.0 + marks * per_mark) * aoe

def arrogance(base, consumed_marks=9):  # f = base × consumedMarks ; IntArrogance relève le cap
    return base * consumed_marks

def rate_line(base, trigger, cycle=10, attackers=1):
    # Counterstrike / Chain Strike / lignes includedDamage "rate" : base×trigger×cycle×attackers
    return base * trigger * cycle * attackers

def moonrage(pct, legion_rage_df=3435, legions=2, targets_hit=2.1):
    # f = pct × LegionRageDF(réf codfan) × légions × targetsHit  (pct = flat×(1+str/150))
    return pct * legion_rage_df * legions * targets_hit


# =====================================================================
# SIGNATURES JALON 2 — recouvrées live le 2026-10-18 (session codfan).
# Scénario Field par défaut : cycle 10, targets 3, attackers 2, pairing par défaut.
# Chaque loi vérifiée sur 2 points (attr 0 et 300, rang 3) au chiffre.
# =====================================================================

def concentration(base, proc_chance=0.30, def_breaks=3):
    # Snowpeak Roc : df = Base × procChance × ExpectedDefBreak/cycle (0.3 × 3).
    return base * proc_chance * def_breaks

def identity(base):
    # Exuberance, Shadow Hunter, Tempest, Foxfire : la ligne directe vaut Base (1:1).
    return base

def infection_rate(base, dot_duration=3, proc_prob=0.2256, cycle=10, crit_mult=1.5):
    # Venomous Lizard (cadence 'rate', DoT crit garanti) :
    #   df = Base × dotDuration × procProb/sec × cycle × expectedCritMult
    # procProb et crit=100% sont des constantes du scénario par défaut (flaggées).
    return base * dot_duration * proc_prob * cycle * crit_mult

def ravage(base, luck, avg0=1.5564942185086346, avg300=1.6481737253658386):
    # Night Roc : proc pairing-couplé (Ffraegar+Syndrion). 'Average cycle proc' est
    # linéaire en luck (via la crit rate luck-scalée), recouvré sur 5 points.
    #   df = Base × avgCycleProc(luck)
    # Non-défaut pairing = résidu assumé (modelGap codfan : uptimes de buff par couple).
    avg = avg0 + (avg300 - avg0) * (luck / 300.0)
    return base * avg

def blowoff(base_initial, strength, proc_per_base=75.0, avg_parries=3.7):
    # Brimstone Aurochs (cadence 'mixed') : Initial + ProcPer × AverageTotalParries.
    #   Initial  = Base directe ; ProcPer = procPerBase × (1 + str/150) ; parries = défaut.
    proc_per = proc_per_base * (1.0 + strength / 150.0)
    return base_initial + proc_per * avg_parries


if __name__ == "__main__":
    ok = True
    def chk(label, got, exp, tol=0.02):
        global ok
        f = "" if abs(got-exp) < tol else "  <-- ECART"
        if abs(got-exp) >= tol: ok = False
        print(f"  {label:<34} {got:11.3f} vs {exp:11.3f}{f}")

    print("== RÈGLE VARIANTE (ampleur) + CRIT ==")
    chk("mag(values16.6667, agi347)", mag(16.6667, 347), 16.6667*(1+347/150))
    chk("crit mult (critRate 0.72)", crit_expected_mult(0.72), 1.36)

    print("== PUNCTURE (Thorned Mark) ==")
    chk("Puncture seul (base300)", puncture(300), 319.2)
    chk("Puncture +IntP (fsm 0.016+0.15)", puncture(300, 0.016+0.15), 499.2)

    print("== GLEAMING BLADE (Impalement) ==")
    chk("GB seul (impMult 0.05)", gleaming_blade(210), 656.403)
    chk("GB +AdvGB (impMult 0.5)", gleaming_blade(210, imp_mult=0.5), 894.033)

    print("== QUICKENING / SOUL SOURCE ==")
    chk("Quickening base75 ×9", quickening(75), 675.0)
    chk("Soul Source base285", soul_source(285), 376.2)

    print("== ICECORE / PAINBLOOM (légions) ==")
    chk("Icecore base99.6 ×1 legion", icecore(99.6, legions=1), 758.952)
    chk("Icecore +AdvIce ×3 legions", icecore(99.6, legions=3), 2276.856)

    print("== OUTBURST (Auric Mark + AoE) ==")
    chk("Outburst t1 (AoE 1.0)", outburst(360), 450.0)
    chk("Outburst t3 (AoE 1.7)", outburst(360, aoe=1.7), 765.0)
    chk("Outburst t3 +IntOut (perMark .20)", outburst(360, per_mark=0.20, aoe=1.7), 1224.0)

    print("== ARROGANCE (Fierce Mark) ==")
    chk("Arrogance base78 ×9", arrogance(78), 702.0)

    print("== LIGNES 'rate' (Counterstrike / Chain Strike / Barbarism) ==")
    chk("Counterstrike base18 t? atk2", rate_line(18, 0.5, 10, 2), 180.0)
    chk("  AdvCS line base54.6 atk2", rate_line(54.6, 0.5, 10, 2), 546.0)
    chk("Chain Strike base51", rate_line(51, 0.5, 10, 1), 255.0)
    chk("  IntCS line base249.8 ×1.25", 249.8*1.25, 312.25)
    chk("  AdvBarb line base60 ×0.8×10", rate_line(60, 0.8, 10, 1), 480.0)

    print("== MOONRAGE (réf LegionRageDF 3435) ==")
    chk("Moonrage pct0.06", moonrage(0.06), 865.62)

    print("== NORTH WIND (crit folds) ==")
    chk("NW base900 × critMult(0.72)", 900*crit_expected_mult(0.72), 1224.0)

    print("\nRESULTAT :", "✓ tous les tests passent" if ok else "✗ écart détecté")
