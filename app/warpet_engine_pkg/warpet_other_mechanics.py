"""
warpet_other_mechanics.py — les 6 mécaniques « other » du moteur Warpet.
Recouvré par sondage de /api/warpet/stats le 2026-10-17 (session codfan).
Règle projet (17/10) : codfan = source de vérité, quirks inclus.
TABLES RANG 0-3 COMPLÈTES (échantillonnées + vérifiées au chiffre).

CLASSEMENT des 6 signatures « other » :
  - 4 à DÉGÂTS  : Coil, Firecage, Corrosion, Mischief
  - 2 SANS dégât direct :
        Stone Aura (Sand Lizard)  -> deals=False, heals=True  -> SOIN, 0 DPS
        Friendship (Stripebear)   -> deals=False, heals=False -> BUFF (%), 0 DPS autonome

PATTERN GÉNÉRAL — `includedDamage` :
  Une signature peut porter une (ou +) ligne(s) de dégât SECONDAIRE dans
  damages[i].includedDamage, hors `composition` mais COMPTÉE dans le damageFactor
  top-level. -> capter pour TOUS les skills.
  (Corrosion : "Putrefaction DoT" ; Mischief : "Mischievous Mark follow-up".)

Loi de scaling universelle : valeur(attr) = base × (1 + attr/150).
"""

SCALE = 150.0
def scaled(base, attr): return base * (1.0 + attr / SCALE)

# =====================================================================
# COIL — Mossrock Aurochs (Infantry), Strength.  deals=True
# dmgF = (D1(str) + D2) × trigger_per_sec(2) × window(3s)
#   D1 scale avec str ; D2 CONSTANTE (ne scale pas) ; window = selfBuff "Coil" (3s)
#   HP% affiché = meta.values/100 (informatif). modelGaps codfan : counterattack, uptime
# =====================================================================
COIL = {
    "d1_base": {0: 6.0,  1: 10.0,   2: 17.0,  3: 28.0},
    "d2":      {0: 10.25,1: 17.612, 2: 30.74, 3: 52.8},
    "trigger_per_sec": 2.0, "window": 3.0,
}
def coil(strength, rank=3):
    d1 = scaled(COIL["d1_base"][rank], strength)
    d2 = COIL["d2"][rank]
    return (d1 + d2) * COIL["trigger_per_sec"] * COIL["window"]

# =====================================================================
# FIRECAGE — Flaming Manticore (Magic), Intelligence.  deals=True
# dmgF = Direct(int) × (1 + total_burn) + Molten × 3 × targets
#   Direct = flat + coef×int ; total_burn = burn_stacks(7) × burn_per_stack[rank]
#   Molten : base par rang, tick ×3, par cible
# =====================================================================
FIRECAGE = {
    "direct_flat": {0: 22.0, 1: 36.0, 2: 60.0, 3: 100.0},
    "direct_coef": {0: 0.146667, 1: 0.24, 2: 0.4, 3: 0.666667},
    "molten":      {0: 10.0, 1: 15.0, 2: 24.0, 3: 40.0},
    "burn_per_stack": {0: 0.01, 1: 0.02, 2: 0.03, 3: 0.04},
    "burn_stacks": 7, "molten_ticks": 3.0,
}
def firecage(intelligence, targets=3, rank=3):
    direct = FIRECAGE["direct_flat"][rank] + FIRECAGE["direct_coef"][rank] * intelligence
    total_burn = FIRECAGE["burn_stacks"] * FIRECAGE["burn_per_stack"][rank]
    molten = FIRECAGE["molten"][rank] * FIRECAGE["molten_ticks"] * targets
    return direct * (1.0 + total_burn) + molten

# =====================================================================
# CORROSION — Toxisaur (Marksman), Luck.  deals=True
# Ligne skill  : Direct(luck) × (1 + stacks × putr_per_stack)   [stacks=6 en 3 legions]
# includedDamage "Putrefaction DoT" : dot_base[rank]/stack/s × stacks × cycle × crit_mult
#   DoT crit TOUJOURS (critRate=1) -> ×1.5 ; dot_base = {1,1,2,2} (marches par rang)
# dmgF top = skill + DoT
# =====================================================================
CORROSION = {
    "direct_flat": {0: 46.2, 1: 69.3, 2: 117.6, 3: 195.3},
    "direct_coef": {0: 0.308, 1: 0.462, 2: 0.784, 3: 1.302},
    "putr_per_stack": 0.15, "stacks_3legions": 6,
    "dot_base": {0: 1.0, 1: 1.0, 2: 2.0, 3: 2.0}, "dot_always_crit_mult": 1.5,
}
def corrosion(luck, cycle=10, stacks=6, rank=3):
    direct = CORROSION["direct_flat"][rank] + CORROSION["direct_coef"][rank] * luck
    skill = direct * (1.0 + stacks * CORROSION["putr_per_stack"])
    dot = CORROSION["dot_base"][rank] * stacks * cycle * CORROSION["dot_always_crit_mult"]
    return {"skill": skill, "dot": dot, "total": skill + dot}

# =====================================================================
# MISCHIEF — Blazehound (Cavalry), Agility.  deals=True
# Ligne skill  : base(agi) × (1 + stacks/3)   [base = flat+coef×agi ; stacks=2 ; 3 hits]
# includedDamage "Mischievous Mark follow-up" : base_proc[rank](agi) × procs(6)
#   base_proc = {2,4,6,10} (scale agi)
# dmgF top = skill + follow-up
# =====================================================================
MISCHIEF = {
    "base_flat": {0: 30.0, 1: 48.0, 2: 81.0, 3: 135.0},
    "base_coef": {0: 0.2, 1: 0.32, 2: 0.54, 3: 0.9},
    "stacks": 2, "hits": 3,
    "followup_base_per_proc": {0: 2.0, 1: 4.0, 2: 6.0, 3: 10.0}, "followup_procs": 6,
}
def mischief(agility, rank=3):
    base = MISCHIEF["base_flat"][rank] + MISCHIEF["base_coef"][rank] * agility
    skill = base * (1.0 + MISCHIEF["stacks"] / MISCHIEF["hits"])
    followup = scaled(MISCHIEF["followup_base_per_proc"][rank], agility) * MISCHIEF["followup_procs"]
    return {"skill": skill, "followup": followup, "total": skill + followup}

# =====================================================================
# STONE AURA — Sand Lizard.  deals=False, heals=True  -> 0 DPS (soin)
# FRIENDSHIP — Stripebear.  deals=False, heals=False -> 0 DPS (buff %, values)
# =====================================================================
def stone_aura(*a, **k): return 0.0
def friendship(*a, **k): return 0.0


if __name__ == "__main__":
    ok = True
    def chk(label, got, exp, tol=0.01):
        global ok
        flag = "" if abs(got-exp) < tol else "  <-- ECART"
        if abs(got-exp) >= tol: ok = False
        print(f"  {label:<26} {got:11.3f} vs {exp:11.3f}{flag}")

    print("== COIL (Mossrock Aurochs, Str) — rangs 0-3 (str=0) + scaling ==")
    for rk, exp in [(0,97.5),(1,165.672),(2,286.44),(3,484.8)]: chk(f"str=0  r{rk}", coil(0,rk), exp)
    chk("str=300 r3", coil(300,3), 820.8)

    print("== FIRECAGE (Flaming Manticore, Int) — rangs 0-3 (int=0,t3) + scaling ==")
    for rk, exp in [(0,113.54),(1,176.04),(2,288.6),(3,488.0)]: chk(f"int=0  r{rk} t3", firecage(0,3,rk), exp)
    chk("int=300 r3 t3", firecage(300,3,3), 744.0)
    chk("int=300 r3 t1", firecage(300,1,3), 504.0)

    print("== CORROSION (Toxisaur, Luck) — rangs 0-3 (luck=0) + scaling ==")
    for rk, es, ed, et in [(0,87.78,90,177.78),(1,131.67,90,221.67),(2,223.44,180,403.44),(3,371.07,180,551.07)]:
        c = corrosion(0,rank=rk); chk(f"luck=0 r{rk} skill", c["skill"], es); chk(f"luck=0 r{rk} DoT", c["dot"], ed); chk(f"luck=0 r{rk} total", c["total"], et)
    c3 = corrosion(300,rank=3); chk("luck=300 r3 skill", c3["skill"], 1113.21); chk("luck=300 r3 total", c3["total"], 1293.21)

    print("== MISCHIEF (Blazehound, Agi) — rangs 0-3 (agi=0) + scaling ==")
    for rk, es, ef, et in [(0,50,12,62),(1,80,24,104),(2,135,36,171),(3,225,60,285)]:
        m = mischief(0,rk); chk(f"agi=0 r{rk} skill", m["skill"], es); chk(f"agi=0 r{rk} follow", m["followup"], ef); chk(f"agi=0 r{rk} total", m["total"], et)
    m3 = mischief(300,3); chk("agi=300 r3 skill", m3["skill"], 675.0); chk("agi=300 r3 total", m3["total"], 855.0)

    print("== STONE AURA / FRIENDSHIP (0 DPS) ==")
    chk("stone_aura", stone_aura(), 0.0); chk("friendship", friendship(), 0.0)

    print("\nRESULTAT :", "✓ tous les tests passent" if ok else "✗ écart détecté")
