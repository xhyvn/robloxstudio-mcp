"""measured_body.py - fit STARFORGE X1 to an avatar leg measured in Roblox Studio.

Input
  fit/measured_avatar_left_leg.json - horizontal raycast sections of the
  avatar's LeftFoot + LeftLowerLeg (written by studio/measure_left_leg.luau).

What it does
  1. converts the sections to shoe-local Blender coordinates
     (x = -Roblox X, y = Roblox Z, z = height above the foot bottom;
     origin = centre of the foot's footprint), so the measured points sit
     where the generator's body proxies sit;
  2. derives a body profile (foot / lower-leg sizes, leg offset, rooms);
  3. builds the shoe and checks every measured point against the closed shoe
     volume: foot points must be inside with clearance, leg points must be
     inside or pass through the collar opening; anything else is a poke;
  4. widens the room that is short wherever a point pokes, and repeats.

Writes export/params_measured.json (for build_all.py --params) and
export/FIT_REPORT_measured.json. The measured points are a collision-hull
approximation of the real mesh (see the JSON's "how"), so the result is
checked again in Studio.

Usage
  python measured_body.py [measurement.json] [--foot-height 0.28] [--toe-room 0.30]
                          [--collar-height 0.76]
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sf_common as C  # noqa: E402
import generate_starforge as G  # noqa: E402
import avatar_fitting as F  # noqa: E402
from mathutils import Vector  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MEASUREMENT = os.path.join(HERE, "..", "fit", "measured_avatar_left_leg.json")
FOOT_TOP = 0.40          # sections at or below this height belong to the foot
TARGET_CLEAR = 0.012     # studs: wanted minimum clearance foot -> outer surface


def load_sections(path):
    with open(path) as fh:
        data = json.load(fh)
    secs = []
    for h, cx, cz, rs in data["sections"]:
        n = len(rs)
        pts = []
        for k, r in enumerate(rs):
            th = 2.0 * math.pi * k / n
            X, Z = cx + r * math.cos(th), cz + r * math.sin(th)
            pts.append(Vector((-X, Z, h)))
        secs.append({"h": h, "centre": Vector((-cx, cz, h)), "pts": pts})
    return data, secs


def footprint_origin(secs):
    foot = [p for s in secs if 0.05 < s["h"] <= FOOT_TOP for p in s["pts"]]
    xs, ys = [p.x for p in foot], [p.y for p in foot]
    return Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, 0.0))


def shift(secs, o):
    for s in secs:
        s["pts"] = [p - o for p in s["pts"]]
        s["centre"] = s["centre"] - o
    return secs


def body_from_sections(secs, label, collar_height, foot_height=FOOT_TOP, toe_room=None):
    foot = [p for s in secs if s["h"] <= FOOT_TOP for p in s["pts"]]
    leg = [p for s in secs if FOOT_TOP < s["h"] <= collar_height + 0.1 for p in s["pts"]]
    fw = 2 * max(abs(p.x) for p in foot)
    fl = 2 * max(abs(p.y) for p in foot)
    ly0, ly1 = min(p.y for p in leg), max(p.y for p in leg)
    cy = (ly0 + ly1) / 2
    lw = 2 * max(abs(p.x) for p in leg)
    ld = ly1 - ly0
    top = max(s["h"] for s in secs)
    body = C.make_body([fw, foot_height, fl], [lw, ld, top - foot_height], 1.0, label,
                       leg_cy=cy, leg_shape="round", heel_width_ratio=1.0,
                       source="Measured in Roblox Studio (raycast sections of LeftFoot + LeftLowerLeg).")
    st = body["style"]
    st["collar_height"] = collar_height
    if toe_room is not None:
        st["toe_room"] = toe_room
    # the calf sits behind the heel on this body: give the heel enough room that
    # the shaft back is not clamped inside the leg
    S_guess = fl + st["toe_room"] + st["heel_room"]
    need = cy + ld / 2 + st["shaft_fb"] + 0.012 * S_guess - fl / 2
    st["heel_room"] = max(st["heel_room"], need)
    return body


def sample_measured(secs):
    """Measured surface points plus interior points (a too-small shoe is caught)."""
    out = []
    for s in secs:
        kind = "foot" if s["h"] <= FOOT_TOP else "leg"
        for p in s["pts"]:
            out.append((p, kind))
            out.append((s["centre"].lerp(p, 0.6), kind))
    return out


def check_measured(vol, secs):
    res = {"points": 0, "poke_foot": 0, "poke_leg": 0, "tight": 0, "in_opening": 0,
           "min_clearance": None, "p05_clearance": None, "opening_min_clearance": None, "pokes": []}
    clear, open_clear = [], []
    for p, kind in sample_measured(secs):
        if kind == "leg" and p.z > vol.top_z:
            continue
        res["points"] += 1
        if vol.inside(p):
            _l, _n, _i, d = vol.exterior.find_nearest(p)
            clear.append(d)
            if d < F.TIGHT:
                res["tight"] += 1
        elif kind == "leg" and vol.in_opening(p):
            res["in_opening"] += 1
            _l, _n, _i, d = vol.all.find_nearest(p)
            open_clear.append(d)
        else:
            res["poke_" + kind] += 1
            res["pokes"].append([round(c, 3) for c in p])
    if clear:
        clear.sort()
        res["min_clearance"] = round(clear[0], 4)
        res["p05_clearance"] = round(clear[int(0.05 * (len(clear) - 1))], 4)
    if open_clear:
        res["opening_min_clearance"] = round(min(open_clear), 4)
    res["pass"] = res["poke_foot"] == 0 and res["poke_leg"] == 0
    return res


def widen(body, pokes, step=0.02):
    """Grow the room on the side where points poke out (shoe-local coords)."""
    st = body["style"]
    fl = body["foot"][2]
    grown = set()
    for x, y, z in pokes:
        if y < -0.3 * fl:
            key = "toe_room"
        elif y > 0.3 * fl:
            key = "heel_room" if z <= FOOT_TOP else "shaft_fb"
        elif z > FOOT_TOP:
            key = "shaft_lat" if x > 0 else "shaft_med"
        else:
            key = "side_lat" if x > 0 else "side_med"
        if key not in grown:
            st[key] += step
            grown.add(key)
    return sorted(grown)


def main():
    args = C.script_args()
    path = args[0] if args and not args[0].startswith("--") else DEFAULT_MEASUREMENT
    data, secs = load_sections(path)
    origin = footprint_origin(secs)
    secs = shift(secs, origin)
    base = C.load_params()
    def opt(name, default):
        return float(args[args.index(name) + 1]) if name in args else default
    # foot_height drives the toe-box height: use the height of the foot's FRONT
    # (where its top meets the toe), not the foot-to-leg transition, or the toe box
    # becomes a wall. toe_room > the bare minimum gives the sneaker its toe.
    body = body_from_sections(secs, data.get("label", "Measured avatar"),
                              collar_height=opt("--collar-height", 0.76),
                              foot_height=opt("--foot-height", 0.28),
                              toe_room=opt("--toe-room", 0.30))
    history = []
    for it in range(8):
        C.reset_scene()
        P = dict(base)
        P["body"] = body
        res = G.build_pair(P, "FIT_measured")
        vol = F.ShoeVolume(res["L"]["Upper"], res["L"]["Sole"], res["info"]["collar"])
        fit = check_measured(vol, secs)
        last = res["info"]["last"]
        print(f"iter {it}: pass={fit['pass']} pokes={fit['poke_foot']}/{fit['poke_leg']} "
              f"min_clear={fit['min_clearance']} open={fit['opening_min_clearance']} tight={fit['tight']} "
              f"S={last['S']:.3f} W={last['width']:.3f}")
        history.append({k: fit[k] for k in ("poke_foot", "poke_leg", "min_clearance", "tight")})
        if fit["pass"] and (fit["min_clearance"] or 0) >= TARGET_CLEAR:
            break
        if fit["pass"]:
            # no pokes but too tight somewhere: add a little everywhere on the foot
            for k in ("toe_room", "heel_room", "side_lat", "side_med"):
                body["style"][k] += 0.01
            print("   tight -> +0.01 on foot rooms")
        else:
            print("   widened:", widen(body, fit["pokes"]), "pokes e.g.", fit["pokes"][:4])
    proxy = F.check_fit(vol, body)
    params = dict(base)
    params["body"] = body
    params["shoe_origin_in_foot_part"] = {
        "note": "Shoe-local origin (centre of the foot's footprint, at the foot bottom) in the "
                "LeftFoot part's frame, Roblox axes (X, Y, Z).",
        "xyz": [round(-origin.x, 4), round(data["bottom_rel_foot_centre_y"], 4), round(origin.y, 4)],
    }
    out_dir = C.ensure_dir(C.EXPORT_DIR)
    C.save_json(os.path.join(out_dir, "params_measured.json"), params)
    report = {
        "measurement": os.path.relpath(path, os.path.join(HERE, "..")),
        "body": body,
        "fit_measured_points": fit,
        "fit_proxy_of_body": {k: proxy[k] for k in ("pass", "poke_foot", "poke_leg", "min_clearance", "tight", "points")},
        "shoe": {"length": round(last["S"], 3), "width": round(last["width"], 3),
                 "collar_height": round(last["collar_height"], 3), "detail_scale_K": round(last["K"], 3)},
        "iterations": history,
        "note": "Measured points are Roblox collision geometry (PreciseConvexDecomposition), which "
                "can be slightly larger than the rendered mesh; the result was also checked visually in Studio.",
    }
    C.save_json(os.path.join(out_dir, "FIT_REPORT_measured.json"), report)
    print(json.dumps(report["shoe"]), "origin", params["shoe_origin_in_foot_part"]["xyz"])


if __name__ == "__main__":
    main()
