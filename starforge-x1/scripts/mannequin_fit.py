"""mannequin_fit.py - fit STARFORGE X1 to Roblox's standard R15 mannequin (Marketplace variant).

Why: a layered shoe is caged on the body it is set up on (Avatar Setup / Auto
Setup). Marketplace validation rejects cages from a scaled body, so the shoe
for sale is built around the standard R15 mannequin, not around the
requester's slimmer avatar. Layered clothing then deforms it onto other bodies.

Input   fit/mannequin_left_leg.json (raycast sections of the default R15 body's
        LeftFoot + LeftLowerLeg, written by studio/tryon/measure_left_leg.luau)
Output  $STARFORGE_EXPORT_DIR/params_mannequin.json and FIT_REPORT_mannequin.json

Usage (writes into export/marketplace, leaves export/ alone):
  STARFORGE_EXPORT_DIR=../export/marketplace python mannequin_fit.py
  STARFORGE_EXPORT_DIR=../export/marketplace python build_all.py --params ../export/marketplace/params_mannequin.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sf_common as C  # noqa: E402
import generate_starforge as G  # noqa: E402
import avatar_fitting as F  # noqa: E402
import measured_body as M  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
MEASUREMENT = os.path.join(HERE, "..", "fit", "mannequin_left_leg.json")
TARGET_CLEAR = 0.012


def main():
    data, secs = M.load_sections(MEASUREMENT)
    origin = M.footprint_origin(secs)
    secs = M.shift(secs, origin)
    fw, fh, fl = data["foot_part_size"]
    lw, lh, ld = data["lower_leg_part_size"]
    ref = C.BODY_PRESETS["classic_blocky"]
    body = {
        "label": "Roblox standard R15 mannequin (measured in Studio)",
        "foot": [fw, fh, fl], "lower_leg": [lw, ld, lh],
        "leg_cy": 0.0, "leg_shape": "box", "heel_width_ratio": 1.0, "leg_spacing": 1.0,
        # the feet touch on this body: keep the medial side slim so one shoe does not
        # push into the other leg's cage (Marketplace checks where the outer cage moves)
        "style": dict(ref["style"], side_med=0.03, collar_height=1.05),
        "source": "Default R15 body (blank HumanoidDescription), measured with raycast sections in Studio.",
    }
    base = C.load_params()
    history = []
    for it in range(8):
        C.reset_scene()
        P = dict(base)
        P["body"] = body
        res = G.build_pair(P, "FIT_mannequin")
        vol = F.ShoeVolume(res["L"]["Upper"], res["L"]["Sole"], res["info"]["collar"])
        fit = M.check_measured(vol, secs)
        last = res["info"]["last"]
        print(f"iter {it}: pass={fit['pass']} pokes={fit['poke_foot']}/{fit['poke_leg']} "
              f"min_clear={fit['min_clearance']} open={fit['opening_min_clearance']} "
              f"S={last['S']:.3f} W={last['width']:.3f}")
        history.append({k: fit[k] for k in ("poke_foot", "poke_leg", "min_clearance", "tight")})
        if fit["pass"] and (fit["min_clearance"] or 0) >= TARGET_CLEAR:
            break
        if fit["pass"]:
            for k in ("toe_room", "heel_room", "side_lat", "side_med"):
                body["style"][k] += 0.01
        else:
            print("   widened:", M.widen(body, fit["pokes"]))
    params = dict(base)
    params["body"] = body
    params["shoe_origin_in_foot_part"] = {
        "note": "Shoe-local origin (centre of the foot's footprint, at the foot bottom) in the "
                "LeftFoot part's frame, Roblox axes (X, Y, Z).",
        "xyz": [round(-origin.x, 4), round(data["bottom_rel_foot_centre_y"], 4), round(origin.y, 4)],
    }
    out_dir = C.ensure_dir(C.EXPORT_DIR)
    C.save_json(os.path.join(out_dir, "params_mannequin.json"), params)
    C.save_json(os.path.join(out_dir, "FIT_REPORT_mannequin.json"), {
        "measurement": "fit/mannequin_left_leg.json",
        "body": body,
        "fit_measured_points": {k: v for k, v in fit.items() if k != "pokes"},
        "shoe": {"length": round(last["S"], 3), "width": round(last["width"], 3),
                 "collar_height": round(last["collar_height"], 3)},
        "iterations": history,
    })
    print("shoe", round(last["S"], 3), round(last["width"], 3), "origin", params["shoe_origin_in_foot_part"]["xyz"])


if __name__ == "__main__":
    main()
