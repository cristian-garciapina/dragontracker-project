"""
warpet_optimizer.py — Progression Guide codfan (jalon 3), 2 passes.
Pass 1 : selectionne les meilleurs `slots` skills (au max r3), signature verrouillée,
         variante inerte sans son parent (compute_build_full gate déjà).
Pass 2 : floor = signature + variantes amber retenues ; ladder coin sur les skills coin
         retenus. Coût coin = costs[0] × [1,4,20,100] (verifie : Blazehound = 296750 = codfan).
"""
import warpet_damage as dmg
import warpet_engine as eng

RANK_MULT = [1, 4, 20, 100]


def _base_coin(sid):
    c = eng.CATALOGUE.get(sid, {}).get("costs") or [0]
    return c[0] if c else 0

def _coin(sid, rank):
    return _base_coin(sid) * RANK_MULT[rank]

def is_amber(sid):
    return bool(eng.CATALOGUE.get(sid, {}).get("dependency"))

def _dps(warpet, attrs, settings, owned):
    build = {"warpetName": warpet, "attributes": attrs,
             "skills": [{"id": s, "rank": r} for s, r in owned.items()],
             "settings": settings, "pairing": None}
    return dmg.compute_build_full(build)["dps"]


def optimize(warpet, attrs, settings, candidate_ids, locked_ids, slots=8):
    # ---- PASS 1 : selection des meilleurs skills (au max) ----
    owned = {s: 3 for s in locked_ids}
    cur = _dps(warpet, attrs, settings, owned) if owned else 0.0
    cand = [s for s in candidate_ids if s not in owned]
    while len(owned) < slots:
        best = None
        for sid in cand:
            if sid in owned:
                continue
            trial = dict(owned); trial[sid] = 3
            g = _dps(warpet, attrs, settings, trial) - cur
            if g > 1e-9 and (best is None or g > best["g"]):
                best = {"sid": sid, "g": g}
        if best is None:
            break
        owned[best["sid"]] = 3
        cur = _dps(warpet, attrs, settings, owned)
    selected = list(owned.keys())
    sel_coin = [s for s in selected if s not in locked_ids and not is_amber(s)]
    sel_amber = [s for s in selected if s not in locked_ids and is_amber(s)]
    amber_total = sum(_base_coin(s) for s in sel_amber)

    # ---- PASS 2 : ladder coin (floor = signature + amber retenus) ----
    owned2 = {s: 3 for s in locked_ids}
    for s in sel_amber:
        owned2[s] = 3
    cur2 = _dps(warpet, attrs, settings, owned2)
    floor_dps = cur2
    rungs, coin_total = [], 0
    while True:
        best = None
        for sid in sel_coin:
            r = owned2.get(sid, -1)
            if r >= 3:
                continue
            nr = r + 1
            trial = dict(owned2); trial[sid] = nr
            g = _dps(warpet, attrs, settings, trial) - cur2
            if g <= 1e-9:
                continue
            cost = _coin(sid, nr); score = g / (cost if cost > 0 else 1)
            if best is None or score > best["score"]:
                best = {"sid": sid, "nr": nr, "g": g, "cost": cost, "d": trial and None, "score": score}
                best["d"] = _dps(warpet, attrs, settings, trial)
        if best is None:
            break
        owned2[best["sid"]] = best["nr"]; cur2 = best["d"]; coin_total += best["cost"]
        m = eng.CATALOGUE.get(best["sid"], {})
        rungs.append({"skillId": best["sid"], "skillName": m.get("name", "#" + str(best["sid"])),
                      "rank": best["nr"], "coin": best["cost"], "coinTotal": coin_total,
                      "gain": round(best["g"], 2), "metric": round(best["d"], 2)})
    return {"floor": [{"id": s, "rank": 3} for s in owned2 if s in locked_ids or s in sel_amber],
            "floorDps": round(floor_dps, 2), "coinTotal": coin_total, "amberTotal": amber_total,
            "finalDps": round(cur2, 2), "slots": owned2, "rungs": rungs}


def phases(result):
    rungs = result["rungs"]
    if not rungs:
        return []
    floor = {f["id"]: f["rank"] for f in result["floor"]}
    cmax = result["coinTotal"] or 1
    bounds = [cmax * 0.012, cmax * 0.223, cmax]
    labels, out = ["Start", "Mid-game", "Endgame"], []
    for b, lab in zip(bounds, labels):
        owned = dict(floor); last = None
        for r in rungs:
            if r["coinTotal"] <= b:
                owned[r["skillId"]] = r["rank"]; last = r
        dps = last["metric"] if last else result.get("floorDps", 0)
        loadout = [{"id": s, "name": eng.CATALOGUE.get(s, {}).get("name", "#" + str(s)), "rank": rk}
                   for s, rk in owned.items()]
        out.append({"label": lab, "coin": last["coinTotal"] if last else 0, "dps": dps,
                    "pct": round(dps / (result["finalDps"] or 1) * 100), "loadout": loadout})
    return out


if __name__ == "__main__":
    attrs = {"strength": 347, "agility": 321, "intelligence": 0, "endurance": 0, "spirit": 0, "luck": 304}
    settings = {"cycleDuration": 10, "targets": 3, "attackers": 5}
    # pool complet Blazehound (toutes variantes incluses) pour reproduire le cas page
    pool = [s for s, m in eng.CATALOGUE.items()
            if (not m.get("petExclusive") or m.get("petExclusive") == "Blazehound")]
    res = optimize("Blazehound", attrs, settings, [s for s in pool if s != 124], [124])
    print(f"floorDps {res['floorDps']} (codfan 89.49) · amberTotal {res['amberTotal']} (codfan 3) · coinTotal {res['coinTotal']} (codfan 296750)")
    print("skills retenus:", [eng.CATALOGUE[s]['name'] for s in res['slots']])
    print(f"FINAL dps {res['finalDps']} (974) · slots {len(res['slots'])}/8")
    for p in phases(res):
        print(f"  {p['label']:<9} ~{p['coin']} coin · {p['pct']}% dps · {p['dps']}")
