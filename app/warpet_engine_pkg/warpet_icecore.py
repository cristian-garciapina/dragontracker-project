"""
warpet_icecore.py — modèle Ice Lizard / Icecore reconstruit au chiffre contre codfan (2026-10-29).
Source de vérité : /api/warpet/stats (composition pleine précision) + /api/warpet/meta (values/slope).

Loi Icecore :
  base       = values51[r] + slope51 * intelligence
  casts      = cycleDuration / RAGE_INTERVAL           # rageCastInterval fourni par /stats
  targetsHit = min(targets, 1 + floor(spirit / seuil)) # seuil = values12[rAdv]  (Adv Icecore)
  intMult    = 1 + (values64[rInt] + slope64*int)/100  # Intense Icecore (+% Ice Orb damage)
  df         = base * ICE_ORB_DURATION * casts * targetsHit * intMult

NB: 'casts' et 'targets' sont lus/dérivés du scénario (settings), pas figés.
    targetsHit est plafonné à settings.targets (on ne touche pas plus de légions qu'il n'y en a).
"""

RAGE_INTERVAL = 7.874015748031496   # /stats: rageCastInterval (sources de rage par défaut)
ICE_ORB_DURATION = 3

# Snapshot meta 2026-10-29 (à régénérer depuis /api/warpet/meta quand codfan patche)
SIG51 = {"values": [13, 27, 44, 66],      "slope": 0.1443}     # Icecore
ADV12 = {"values": [320, 250, 200, 150]}                        # Advanced Icecore : seuil spirit/cible
INT64 = {"values": [5.3, 11, 18, 26.6],   "slope": 0.057785}    # Intense Icecore : +% damage


def icecore_df(rank, intelligence, cycle=10, targets=3,
               adv_rank=None, spirit=0, int_rank=None):
    base = SIG51["values"][rank] + SIG51["slope"] * intelligence
    casts = cycle / RAGE_INTERVAL
    if adv_rank is not None:
        seuil = ADV12["values"][adv_rank]
        targets_hit = min(targets, 1 + int(spirit // seuil))
    else:
        targets_hit = 1
    if int_rank is not None:
        int_mult = 1.0 + (INT64["values"][int_rank] + INT64["slope"] * intelligence) / 100.0
    else:
        int_mult = 1.0
    return base * ICE_ORB_DURATION * casts * targets_hit * int_mult
