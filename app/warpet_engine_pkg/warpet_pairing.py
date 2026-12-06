"""
warpet_pairing.py — modèle pairing / rage du moteur Warpet (portage codfan).
Règle projet (17/10) : codfan = source de vérité, approximations (modelGaps) incluses.

Recouvré par sondage de POST /api/warpet/stats le 2026-10-18 (session codfan connectée) :

  1) rageCastInterval dépend UNIQUEMENT du nombre d'attaquants (ni cycle, ni targets,
     ni attributs, ni pairing, ni warpet). Loi exacte (3 points vérifiés : a1,a2,a5) :
         rageCastInterval(attackers) = 1000 / (95 + 16 * attackers)
     Vérif : a1 -> 1000/111 = 9.00900..., a2 -> 1000/127 = 7.874015..., a5 -> 1000/175 = 5.714285...

  2) casts_per_cycle = cycleDuration / rageCastInterval   (dérivé, confirmé : a2/c10 -> 1.2700)

  3) heroHits ("Hero skill hits per cycle") = propriété du COUPLE de héros (ordre indifférent),
     indépendante du warpet, du skill, du scénario et des attributs. codfan ne renseigne
     qu'un petit nombre de pairings (c'est son modelGaps.heroCoverage) ; tous les autres = 0.
     Table relevée au 2026-10-18 (balayage des 27 pairings par défaut) :
         {Freya, Agnar}        -> 18
         {Forondil, Theodore}  ->  7
         {Urag, Alistair}      ->  9
     défaut (pairing non couvert par codfan) -> 0

heroHits alimente le modèle proc (cf. warpet_calc.good_fortune) :
    procs = min(floor(heroHits * procChance), 8)
=> sous un pairing non couvert, heroHits=0 => procs=0 (frappe proc muette). C'est le
   comportement de codfan, répliqué tel quel (approximation assumée).
"""

RAGE_BASE_K = 95       # terme constant de la génération de rage /s (universel)
RAGE_PER_ATTACKER = 16 # contribution par attaquant (universel)


def rage_cast_interval(attackers):
    """Intervalle entre deux rage casts (s). Fonction du seul nb d'attaquants."""
    return 1000.0 / (RAGE_BASE_K + RAGE_PER_ATTACKER * attackers)


def casts_per_cycle(cycle_duration, attackers):
    """Nombre de rage casts dans la fenêtre du scénario."""
    return cycle_duration / rage_cast_interval(attackers)


# --- heroHits par pairing (frozenset des 2 noms -> hits/cycle) ---
# Seules les entrées relevées non nulles sont listées ; tout le reste = 0.
HERO_HITS_TABLE = {
    frozenset({"Freya", "Agnar"}): 18,
    frozenset({"Forondil", "Theodore"}): 7,
    frozenset({"Urag", "Alistair"}): 9,
}


def hero_hits(main_hero, deputy_hero):
    """Hero skill hits/cycle du couple (ordre indifférent). 0 si pairing non couvert par codfan."""
    key = frozenset({h for h in (main_hero, deputy_hero) if h and h != "None"})
    return HERO_HITS_TABLE.get(key, 0)


# --- Pairing par défaut de chaque warpet (conditionalDefaults de codfan, relevé 2026-10-18) ---
# (main, deputy) ; "None" = pas de deputy.
DEFAULT_PAIRING = {
    # Cavalry
    "Auric Warhound":   ("Nëya", "Emrys"),
    "Berserk Faedrake": ("Forondil", "Theodore"),
    "Blade Manticore":  ("Urag", "Alistair"),
    "Blazehound":       ("Thanatil", "Shang Ying"),
    "Bullionbeast":     ("Freya", "Agnar"),
    "Golden Roc":       ("Emrys", "Bakshi"),
    # Magic
    "Flaming Manticore":("Yun-Ming", "Tohar"),
    "Ice Lizard":       ("Velyn", "Waldyr"),
    "Magifox":          ("Vardun", "Cantaman"),
    "Sapphire Faedrake":("Liliya", "Velyn"),
    "Seraphic Faedrake":("Thundelyn", "Thaleia"),
    "Shadow Faedrake":  ("Bertrand", "Tohar"),
    "Thunder Lizard":   ("Liliya", "Velyn"),
    # Marksman
    "Barbed Manticore": ("Sibyl", "Kinnara"),
    "Night Roc":        ("Ffraegar", "Syndrion"),
    "Shadow Manticore": ("Maggrat", "Zayda"),
    "Snowpeak Roc":     ("Kinnara", "Nico"),
    "Toxisaur":         ("Kolk", "Mylra"),
    "Windweasel":       ("Ruby", "Kaelan"),
    # Infantry
    "Brimstone Aurochs":("Joren", "None"),
    "Bruinbear":        ("Skogul", "Goresh"),
    "Frostbear":        ("Madeline", "Theia"),
    "Moonbear":         ("Mogro", "Bakhar"),
    "Mossrock Aurochs": ("Kuma", "Lei Kuan"),
    "Stripebear":       ("Garwood", "Indis"),
    # Overall
    "Sand Lizard":      ("Garwood", "Bakhar"),
    "Venomous Lizard":  ("Kinnara", "Skogul"),
}


def default_hero_hits(warpet_name):
    """heroHits du pairing par défaut d'un warpet (0 si pet inconnu ou pairing non couvert)."""
    pr = DEFAULT_PAIRING.get(warpet_name)
    return hero_hits(*pr) if pr else 0


if __name__ == "__main__":
    ok = True

    # -- Test 1 : rageCastInterval = f(attackers), ground truth /api --
    print("== Test 1 : rageCastInterval(attackers) ==")
    rci_truth = [(1, 9.00900900900901), (2, 7.874015748031496), (5, 5.714285714285714)]
    for a, exp in rci_truth:
        got = rage_cast_interval(a)
        flag = "" if abs(got - exp) < 1e-9 else "  <-- ECART"
        if abs(got - exp) >= 1e-9: ok = False
        print(f"  attackers {a}: {got:.12f} vs {exp:.12f}{flag}")

    # -- Test 2 : casts/cycle (le 1.27 du fixture Freya+Agnar, a2, c10) --
    print("== Test 2 : casts_per_cycle ==")
    got = casts_per_cycle(10, 2)
    flag = "" if abs(got - 1.27) < 1e-9 else "  <-- ECART"
    if abs(got - 1.27) >= 1e-9: ok = False
    print(f"  c10 a2: {got:.6f} vs 1.270000{flag}")
    # invariance au cycle (l'interval ne change pas) : c20/a2 -> 2.54 ; c5/a2 -> 0.635
    for c, exp in [(20, 2.54), (5, 0.635)]:
        got = casts_per_cycle(c, 2)
        flag = "" if abs(got - exp) < 1e-9 else "  <-- ECART"
        if abs(got - exp) >= 1e-9: ok = False
        print(f"  c{c} a2: {got:.6f} vs {exp}{flag}")

    # -- Test 3 : heroHits par pairing (ground truth balayage 27 pets) --
    print("== Test 3 : hero_hits(pairing) ==")
    hh_truth = [
        ("Freya", "Agnar", 18), ("Agnar", "Freya", 18),      # ordre indifférent
        ("Forondil", "Theodore", 7), ("Urag", "Alistair", 9),
        ("Liliya", "Velyn", 0), ("Kolk", "Mylra", 0), ("Joren", "None", 0),
    ]
    for m, d, exp in hh_truth:
        got = hero_hits(m, d)
        flag = "" if got == exp else "  <-- ECART"
        if got != exp: ok = False
        print(f"  {m}+{d}: {got} vs {exp}{flag}")

    # -- Test 4 : heroHits par défaut de warpet (les 3 non nuls + un nul) --
    print("== Test 4 : default_hero_hits(warpet) ==")
    dhh_truth = [("Bullionbeast", 18), ("Berserk Faedrake", 7),
                 ("Blade Manticore", 9), ("Toxisaur", 0), ("Sand Lizard", 0)]
    for p, exp in dhh_truth:
        got = default_hero_hits(p)
        flag = "" if got == exp else "  <-- ECART"
        if got != exp: ok = False
        print(f"  {p}: {got} vs {exp}{flag}")

    # -- cohérence : 27 pets dans la table --
    print(f"== Table pairing : {len(DEFAULT_PAIRING)} warpets (attendu 27) ==")
    if len(DEFAULT_PAIRING) != 27: ok = False

    print("\nRESULTAT :", "✓ tous les tests passent" if ok else "✗ écart détecté")
