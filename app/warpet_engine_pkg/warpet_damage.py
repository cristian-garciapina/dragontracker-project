"""
warpet_damage.py — Lignes de degats generiques + composition bufee (jalon 2).

compute_build_full(build) :
  1) reutilise warpet_engine.compute_build pour les lignes SIGNATURES (bases brutes
     validees au chiffre) ;
  2) applique la couche BUFF (warpet_buffs) a chaque ligne Physical/Magic ;
  3) ajoute les degats GENERIQUES/VARIANTES (Counterstrike, Advanced Counterstrike,
     Fierce Attack — formules des compositions /api/warpet/stats du 2026-10-19), bufes ;
  4) applique les MODELES PET-COMPLETS (PET_MODELS) : signature + ses variantes,
     reconstruits exactement contre codfan (ex. Ice Lizard / Icecore, 2026-10-29).
     Ils remplacent la ligne signature perimee et consomment leurs variantes.

Sortie = meme forme que compute_build (superset) -> branchement route transparent.
Valide (Blazehound Swarmed) : 9739.86 / DPS 973.99 vs codfan 9795.52 / 979.55
(ecart ~56 = arrondi meta `values` Adv Counterstrike, a sonder).

RESTE (grind jalon 2) : 1 formule pour chaque autre skill de degat generique/variante
(Chain Strike + ~40 variantes Advanced/Intense "damage"). Les non modelises -> gaps.
"""
import warpet_engine as eng
import warpet_buffs as bf
import warpet_pairing as wp
import warpet_icecore as ice


def _base(sid, rank, attrs):
    m = eng.CATALOGUE[sid]
    a = attrs.get(bf._ATTR.get(m["attribute"], ""), 0)
    return m["values"][rank] * (1 + a / 150.0)


def m_counterstrike(rank, attrs, ctx):
    return _base(34, rank, attrs) / 2 * ctx["cycle"] * ctx["attackers"], True      # contre: pas de crit/dmgInc

def m_advanced_counterstrike(rank, attrs, ctx):
    return _base(6, rank, attrs) * 0.5 * ctx["cycle"] * ctx["attackers"], False

def m_fierce_attack(rank, attrs, ctx):
    return _base(42, rank, attrs) * 0.4 * ctx["casts"], False


GENERIC_MODELS = {34: m_counterstrike, 6: m_advanced_counterstrike, 42: m_fierce_attack}


# =====================================================================
# MODELES PET-COMPLETS (signature + variantes), exacts contre codfan.
# Chaque fn(ld, attrs, st) -> (list[line], set[sid_consommes]).
#   ld   = {sid: rank} du loadout
#   line = {"id", "name", "df", "src"}  (df BRUT, buffe ensuite par la couche)
# Les sid consommes sont exclus des signatures, generiques ET gaps.
# =====================================================================

def pm_icecore(ld, attrs, st):
    # Ice Lizard / Icecore (#51) + Advanced Icecore (#12) + Intense Icecore (#64).
    # Reconstruit au chiffre 2026-10-29 (cf. warpet_icecore.py, 11/11 tests).
    if 51 not in ld:
        return [], set()
    df = ice.icecore_df(
        ld[51], attrs.get("intelligence", 0),
        cycle=st["cycleDuration"], targets=st["targets"],
        adv_rank=ld.get(12), spirit=attrs.get("spirit", 0), int_rank=ld.get(64),
    )
    consumed = {51} | ({12} if 12 in ld else set()) | ({64} if 64 in ld else set())
    return [{"id": 51, "name": "Icecore", "df": df, "src": "pet:icecore"}], consumed


PET_MODELS = [pm_icecore]


def compute_build_full(build):
    st = build["settings"]
    cycle, attackers = st["cycleDuration"], st["attackers"]
    attrs = build["attributes"]
    loadout = [(s["id"], s["rank"]) for s in build["skills"] if s]
    ld = {sid: rank for sid, rank in loadout}

    buffs = bf.compute_buffs(loadout, attrs)
    ctx = {"cycle": cycle, "attackers": attackers, "casts": wp.casts_per_cycle(cycle, attackers)}

    base = eng.compute_build(build)
    lines = []

    # (0) MODELES PET-COMPLETS d'abord : lignes exactes + sid consommes
    pet_consumed = set()
    for pm in PET_MODELS:
        pm_lines, consumed = pm(ld, attrs, st)
        for pl in pm_lines:
            meta = eng.CATALOGUE.get(pl["id"], {})
            dm, cm = bf.multipliers(buffs, meta.get("type", "Physical"))
            lines.append({"id": pl["id"], "name": pl["name"], "df": pl["df"] * dm * cm, "src": pl["src"]})
        pet_consumed |= consumed

    for d in base["damages"]:                      # signatures (brutes) -> bufees
        if d["damageFactor"] is None or d["id"] in pet_consumed:
            continue
        meta = eng.CATALOGUE.get(d["id"], {})
        dm, cm = bf.multipliers(buffs, meta.get("type", "Physical"))
        lines.append({"id": d["id"], "name": d["name"], "df": d["damageFactor"] * dm * cm, "src": "signature"})

    handled = {l["id"] for l in lines} | pet_consumed
    slotted_names = {eng.CATALOGUE.get(s, {}).get("name") for s, _ in loadout}
    for sid, rank in loadout:                      # generiques / variantes "damage"
        if sid in handled or bf.EFFECT_TYPE.get(sid) != "damage":
            continue
        meta = eng.CATALOGUE.get(sid, {})
        if meta.get("talent"):
            continue
        dep = meta.get("dependency")
        if dep and dep not in slotted_names:       # variante inerte sans son parent slotté
            continue
        model = GENERIC_MODELS.get(sid)
        if model is None:
            continue
        raw, counter = model(rank, attrs, ctx)
        dm, cm = bf.multipliers(buffs, meta.get("type", "Physical"), counterattack=counter)
        lines.append({"id": sid, "name": meta["name"], "df": raw * dm * cm, "src": "generic"})
        handled.add(sid)

    gaps = []
    for sid, rank in loadout:
        if bf.EFFECT_TYPE.get(sid) == "damage" and sid not in handled:
            meta = eng.CATALOGUE.get(sid, {})
            gaps.append({"id": sid, "name": meta.get("name", f"#{sid}"),
                         "reason": "degat non modelise (variante/generique) — grind jalon 2"})

    total = sum(l["df"] for l in lines)
    b = buffs["Physical"]
    out = dict(base)
    out.update({
        "damageFactor": total,
        "dps": total / cycle if cycle else 0.0,
        "critChance": b["crit_rate"], "critDamage": b["crit_dmg"], "damageIncrease": b["dmg_inc"],
        "damages": [{"id": l["id"], "name": l["name"], "damageFactor": l["df"],
                     "coverage": "full", "note": l["src"]} for l in lines],
        "gaps": gaps,
    })
    return out


if __name__ == "__main__":
    def run(title, build, expect=None):
        r = compute_build_full(build)
        print(f"\n== {title} ==")
        for l in r["damages"]:
            print(f"  [{l['note']:<11}] {l['name']:<20} {l['damageFactor']:10.2f}")
        print(f"  DPS {r['dps']:.2f} | crit {r['critChance']}%/{r['critDamage']}% dmg +{r['damageIncrease']:.2f}%")
        print("  gaps:", [g["name"] for g in r["gaps"]] or "aucun")
        if expect:
            for name, exp in expect.items():
                got = next((l["damageFactor"] for l in r["damages"] if l["name"] == name), None)
                flag = "OK" if got is not None and abs(got - exp) < 0.5 else "<-- ECART"
                print(f"  check {name}: {got} vs {exp}  {flag}")

    run("Blazehound (ref jalon 2)",
        {"warpetName": "Blazehound",
         "attributes": {"strength": 347, "agility": 321, "intelligence": 0,
                        "endurance": 0, "spirit": 0, "luck": 304},
         "skills": [{"id": i, "rank": 3} for i in (124, 34, 6, 101, 24, 41, 29, 42)],
         "settings": {"cycleDuration": 10, "targets": 3, "attackers": 5}, "pairing": None})

    run("Ice Lizard / Icecore (base int300)",
        {"warpetName": "Ice Lizard",
         "attributes": {"strength": 0, "agility": 0, "intelligence": 300,
                        "endurance": 0, "spirit": 0, "luck": 0},
         "skills": [{"id": 51, "rank": 3}] + [None] * 7,
         "settings": {"cycleDuration": 10, "targets": 3, "attackers": 2}, "pairing": None},
        expect={"Icecore": 416.3949})

    run("Ice Lizard / Icecore + Adv + Int (sp300 int300)",
        {"warpetName": "Ice Lizard",
         "attributes": {"strength": 0, "agility": 0, "intelligence": 300,
                        "endurance": 0, "spirit": 300, "luck": 0},
         "skills": [{"id": 51, "rank": 3}, {"id": 12, "rank": 3}, {"id": 64, "rank": 3}] + [None] * 5,
         "settings": {"cycleDuration": 10, "targets": 3, "attackers": 2}, "pairing": None},
        expect={"Icecore": 1798.0202})
