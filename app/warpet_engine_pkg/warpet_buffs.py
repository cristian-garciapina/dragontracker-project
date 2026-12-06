"""
warpet_buffs.py — Couche BUFF/CRIT du moteur Warpet.

Recouvré par sondage de /api/warpet/stats + /api/warpet/meta le 2026-10-19
(session codfan connectée, build Blazehound Swarmed). Validé AU CHIFFRE :
  dmgInc% 33.1499 · critRate% 100 (cap) · critDmg% 260.4334.

LOI (par type de dégât Physical/Magic) :
  contribution_skill% = values[rang] × (1 + attribut/150)   [attribut = meta.attribute du skill]
  critRate%  = min(100, Σ buff_crit_rate du type)
  critDmg%   = 150 + Σ buff_crit_dmg du type
  dmgInc%    = Σ buff_dmg_phys/magic du type           (PAS les buff_dmg_other = variantes parent)
Application à une ligne de dégât (hors counterattack) :
  df = base × (1 + dmgInc/100) × (1 + critRate/100 × (critDmg/100 − 1))

Les buff_dmg_other (variantes Advanced/Intense "+X% dmg") NE sont PAS ici :
ils multiplient la ligne PARENT (modèle warpet_variants), pas le build global.
"""
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_CAT = {s["_id"]: s for s in
        json.load(open(os.path.join(_HERE, "warpet_skills_catalogue.json"), encoding="utf-8"))["skills"]}

_ATTR = {"Strength": "strength", "Agility": "agility", "Intelligence": "intelligence",
         "Endurance": "endurance", "Spirit": "spirit", "Luck": "luck"}

# Type d'effet des 130 skills (classification meta 2026-10-19 ; cf. warpet-skill-effects.json)
EFFECT_TYPE = {
 1:"buff_dmg_other",2:"damage",3:"heal",4:"buff_dmg_other",5:"damage",6:"damage",7:"buff_dmg_other",
 8:"buff_dmg_other",9:"buff_dmg_other",10:"other",11:"other",12:"damage",13:"damage",14:"damage",
 15:"buff_dmg_other",16:"damage",17:"buff_dmg_other",18:"damage",19:"damage",20:"other",
 21:"buff_dmg_other",22:"heal",23:"buff_dmg_other",24:"buff_crit_rate",25:"damage",26:"heal",
 27:"buff_crit_dmg",28:"buff_crit_rate",29:"buff_crit_rate",30:"other",31:"damage",32:"damage",
 33:"damage",34:"damage",35:"shield",36:"shield",37:"other",38:"buff_crit_dmg",39:"buff_crit_rate",
 40:"damage",41:"buff_crit_dmg",42:"damage",43:"damage",44:"shield",45:"other",46:"damage",47:"heal",
 48:"shield",49:"buff_crit_rate",50:"buff_crit_dmg",51:"damage",52:"damage",53:"damage",
 54:"buff_dmg_other",55:"damage",56:"damage",57:"buff_dmg_other",58:"buff_mitigation",59:"heal",
 60:"damage",61:"damage",62:"buff_crit_rate",63:"buff_dmg_other",64:"buff_dmg_other",
 65:"buff_dmg_other",66:"buff_dmg_other",67:"damage",68:"damage",69:"other",70:"buff_dmg_other",
 71:"buff_dmg_other",72:"buff_dmg_other",73:"other",74:"other",75:"buff_crit_rate",76:"buff_crit_rate",
 77:"buff_crit_dmg",78:"buff_crit_dmg",79:"other",80:"other",81:"damage",82:"other",83:"damage",
 84:"other",85:"damage",86:"other",87:"buff_crit_rate",88:"damage",89:"buff_crit_rate",
 90:"buff_dmg_magic",91:"other",92:"damage",93:"other",94:"heal",95:"heal",96:"other",
 97:"buff_crit_dmg",98:"damage",99:"other",100:"buff_crit_rate",101:"buff_dmg_phys",
 102:"buff_crit_rate",103:"other",104:"other",105:"buff_crit_rate",106:"damage",107:"damage",
 108:"damage",109:"buff_dmg_other",110:"damage",111:"buff_dmg_other",112:"other",113:"damage",
 114:"other",115:"damage",116:"buff_dmg_other",117:"damage",118:"damage",119:"damage",120:"damage",
 121:"damage",122:"buff_dmg_other",123:"damage",124:"damage",125:"buff_dmg_other",126:"other",
 127:"other",128:"other",129:"other",130:"other",
}


def _scaled(sid, rank, attrs):
    """values[rang] × (1 + attribut/150), attribut = meta.attribute du skill."""
    m = _CAT[sid]
    a = attrs.get(_ATTR.get(m["attribute"], ""), 0)
    return m["values"][rank] * (1 + a / 150.0)


def compute_buffs(loadout, attrs):
    """
    loadout = [(skill_id, rank), ...] (rank 0..3).
    -> {"Physical": {crit_rate, crit_dmg, dmg_inc}, "Magic": {...}} en %.
    Un buff de skillType Physical nourrit le bucket Physical ; Magic -> Magic ;
    Overall -> les deux (à confirmer : non observé en live au 2026-10-19).
    """
    out = {dt: {"crit_rate": 0.0, "crit_dmg": 150.0, "dmg_inc": 0.0} for dt in ("Physical", "Magic")}
    for sid, rank in loadout:
        t = EFFECT_TYPE.get(sid)
        m = _CAT.get(sid)
        if not m or t not in ("buff_crit_rate", "buff_crit_dmg", "buff_dmg_phys", "buff_dmg_magic"):
            continue
        st = m.get("type")                       # Physical | Magic | Overall
        targets = ("Physical", "Magic") if st == "Overall" else (st,)
        v = _scaled(sid, rank, attrs)
        for dt in targets:
            if dt not in out:
                continue
            if t == "buff_crit_rate":
                out[dt]["crit_rate"] += v
            elif t == "buff_crit_dmg":
                out[dt]["crit_dmg"] += v
            else:                                # buff_dmg_phys / buff_dmg_magic
                out[dt]["dmg_inc"] += v
    for dt in out:
        out[dt]["crit_rate"] = min(100.0, out[dt]["crit_rate"])
    return out


def multipliers(buffs, damage_type="Physical", counterattack=False):
    """(dmg_mult, crit_mult) à appliquer à une ligne. counterattack -> pas de crit ni dmgInc."""
    if counterattack:
        return 1.0, 1.0
    b = buffs.get(damage_type, {"crit_rate": 0.0, "crit_dmg": 150.0, "dmg_inc": 0.0})
    dmg_mult = 1 + b["dmg_inc"] / 100.0
    crit_mult = 1 + (b["crit_rate"] / 100.0) * ((b["crit_dmg"] / 100.0) - 1)
    return dmg_mult, crit_mult


if __name__ == "__main__":
    # Auto-test : build Blazehound Swarmed (vérité codfan 2026-10-19)
    attrs = {"strength": 347, "agility": 321, "intelligence": 0,
             "endurance": 0, "spirit": 0, "luck": 304}
    loadout = [(124, 3), (34, 3), (6, 3), (101, 3), (24, 3), (41, 3), (29, 3), (42, 3)]
    b = compute_buffs(loadout, attrs)["Physical"]
    print("warpet_buffs auto-test (Blazehound Swarmed) :")
    print(f"  dmgInc%   {b['dmg_inc']:.4f}  (codfan 33.1499)")
    print(f"  critRate% {b['crit_rate']:.4f}  (codfan 100)")
    print(f"  critDmg%  {b['crit_dmg']:.4f}  (codfan 260.4334)")
    ok = (abs(b['dmg_inc']-33.1499)<0.01 and b['crit_rate']==100.0 and abs(b['crit_dmg']-260.4334)<0.01)
    print("  =>", "OK ✓" if ok else "ECHEC ✗")
