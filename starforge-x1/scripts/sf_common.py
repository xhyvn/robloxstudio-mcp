"""Shared constants and helpers for the STARFORGE X1 Blender pipeline.

Units: 1 Blender unit = 1 Roblox stud (export uses FBX "FBX Unit Scale").
Axes (Blender): +Z up, toe points -Y (Blender "front" view), and for the LEFT
shoe +X is the lateral (outer) side, which is the avatar's left.
The shoe origin is the bottom-centre of the body foot it was built around.
"""
import json
import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
DEFAULT_EXPORT_DIR = os.path.join(PROJECT_DIR, "export")
# Set STARFORGE_EXPORT_DIR to build a variant (e.g. export/marketplace) without
# overwriting the main deliverables in export/.
EXPORT_DIR = os.path.abspath(os.environ.get("STARFORGE_EXPORT_DIR") or DEFAULT_EXPORT_DIR)

# Material roles. Every source object uses role-named slots; colorways swap the
# material bound to each role.
ROLES = [
    "Canvas", "LeatherPrimary", "LeatherAccent", "Collar", "Lining", "Midsole",
    "Outsole", "Gap", "Chrome", "Lace", "Tongue", "Strap",
]
RI = {name: i for i, name in enumerate(ROLES)}

# Part ids written to the integer face attribute "sf_part". They drive the
# texture detail pass (stitching, strap holes) and the fitting map.
PART = {
    "upper": 1, "mudguard": 2, "toecap": 3, "split": 4, "eyestay": 5,
    "sidepanel": 6, "heelcounter": 7, "heel2": 8, "collar": 9, "lining": 10,
    "outsole": 11, "gap": 12, "midsole": 13, "window": 14, "tongue": 15,
    "lace": 16, "strap_ankle": 17, "strap_instep": 18, "buckle": 19,
    "eyelet": 20, "starcore": 21, "heel_symbol": 22, "badge": 23,
    "chain": 24, "pendant": 25, "tongue_star": 26, "strap_tail": 27,
    "heelspine": 28, "hidden": 29,
}
RIGID_PARTS = {"outsole", "gap", "midsole", "window", "buckle", "eyelet",
               "starcore", "heel_symbol", "badge", "chain", "pendant",
               "tongue_star", "hidden"}

# Body profiles the shoe "last" is built around (studs; foot centred on the
# origin, foot base at z=0, toe toward -Y). foot = [width X, height Z, length Y];
# lower_leg = [width X, depth Y, height Z] measured just above the ankle;
# leg_cy = Y offset of the leg centre over the foot (human legs sit toward the
# heel); leg_spacing = distance between left and right leg centres.
# "style" holds the default clearances that turn a body into a shoe.
BODY_PRESETS = {
    "user_anime_est": {
        "label": "Requester's avatar - anime-style slim body (ESTIMATED from a screenshot)",
        "foot": [0.38, 0.17, 0.80],
        "lower_leg": [0.26, 0.28, 1.0],
        "leg_cy": 0.17, "leg_shape": "round", "heel_width_ratio": 0.78, "leg_spacing": 0.66,
        "style": {"toe_room": 0.11, "heel_room": 0.05, "side_lat": 0.06, "side_med": 0.04,
                  "shaft_lat": 0.075, "shaft_med": 0.075, "shaft_fb": 0.075, "collar_height": 0.66},
        "source": "Pixel ratios from the requester's avatar screenshot, assuming ~5 stud total "
                  "height. Replace with the real LeftFoot / LeftLowerLeg Size from Studio.",
    },
    "my_avatar_measured": {
        # Derived by scripts/measured_body.py from fit/measured_avatar_left_leg.json
        # (raycast sections of the avatar's LeftFoot + LeftLowerLeg in Roblox Studio).
        "label": "Requester's current avatar (MEASURED in Roblox Studio)",
        "foot": [0.6823, 0.28, 0.8434],   # height = top of the foot's FRONT (sets the toe box)
        "lower_leg": [0.6823, 0.695, 0.995],
        "leg_cy": 0.0875, "leg_shape": "round", "heel_width_ratio": 1.0, "leg_spacing": 1.0,
        "style": {"toe_room": 0.30, "heel_room": 0.1067, "side_lat": 0.0633, "side_med": 0.0422,
                  "shaft_lat": 0.0791, "shaft_med": 0.0791, "shaft_fb": 0.0791, "collar_height": 0.76},
        "source": "Measured in Roblox Studio: horizontal raycast sections of the R15 LeftFoot + "
                  "LeftLowerLeg (collision geometry, PreciseConvexDecomposition). One-leg body: the "
                  "right lower leg and foot are transparent.",
    },
    "classic_blocky": {
        "label": "Classic R15 (Blocky)",
        "foot": [1.0, 0.3, 1.0],
        "lower_leg": [1.0, 1.0, 1.2],
        "leg_cy": 0.0, "leg_shape": "box", "heel_width_ratio": 1.0, "leg_spacing": 1.0,
        "style": {"toe_room": 0.50, "heel_room": 0.20, "side_lat": 0.13, "side_med": 0.05,
                  "shaft_lat": 0.11, "shaft_med": 0.07, "shaft_fb": 0.125, "collar_height": 1.12},
        "source": "Classic R15 default part sizes (LeftFoot 1x0.3x1, LeftLowerLeg 1x1.2x1).",
    },
}

DEFAULT_PARAMS = {
    "body": "my_avatar_measured",  # preset name, or a dict shaped like BODY_PRESETS[...]
    # --- fitting parameters (studs / degrees); None = derived from the body ---
    "shoe_length": None,     # upper toe tip -> heel back
    "shoe_width": None,      # upper max forefoot width (lateral + medial)
    "ankle_opening": 1.0,    # >1 = larger collar opening, <1 = tighter
    "collar_height": None,   # top of collar at the heel, above the foot base
    "ground_sink": None,     # how far the outsole sits below the foot base
    "position": [0.0, 0.0, 0.0],  # extra offset applied to each shoe root
    "rotation": [0.0, 0.0, 0.0],  # extra XYZ euler (deg) on each shoe root
    "scale": 1.0,                 # uniform scale on each shoe root
    "pair_spacing": None,         # distance between the two shoe origins
    # --- options ---
    "with_chain": True,
    "colorway": "MONOCHROME",
}


def resolve_body(P):
    b = P.get("body", "user_anime_est")
    if isinstance(b, str):
        b = BODY_PRESETS[b]
    return json.loads(json.dumps(b))


def make_body(foot, lower_leg, leg_spacing, label, leg_cy=None, leg_shape="round",
              heel_width_ratio=None, source=""):
    """Body profile from foot [w, h, l] and lower leg [w, depth, h] (studs).

    Clearances ("style") are scaled from the reference preset of the same leg
    shape by foot length, so a bigger foot gets proportionally bigger rooms.
    """
    ref = BODY_PRESETS["classic_blocky" if leg_shape == "box" else "user_anime_est"]
    sc = foot[2] / ref["foot"][2]
    style = {k: v * sc for k, v in ref["style"].items()}
    style["collar_height"] = ref["style"]["collar_height"] / (ref["foot"][1] + 0.5 * ref["lower_leg"][2]) \
        * (foot[1] + 0.5 * lower_leg[2])
    return {
        "label": label, "foot": list(foot), "lower_leg": list(lower_leg),
        "leg_cy": (0.21 * foot[2] if leg_shape == "round" else 0.0) if leg_cy is None else leg_cy,
        "leg_shape": leg_shape,
        "heel_width_ratio": ref["heel_width_ratio"] if heel_width_ratio is None else heel_width_ratio,
        "leg_spacing": leg_spacing, "style": style, "source": source,
    }


def body_from_sizes(foot_size, lower_leg_size, leg_spacing, label="custom (Studio sizes)", round_leg=True):
    """Body profile from Roblox Studio Part.Size values.

    Studio sizes are (X width, Y height, Z depth). Read them from the avatar's
    LeftFoot and LeftLowerLeg MeshParts during Play mode; leg_spacing is the X
    distance between the LeftFoot and RightFoot positions.
    """
    fw, fh, fl = foot_size
    lw, lh, ld = lower_leg_size
    # MeshPart sizes are bounding boxes; a round leg's ankle is ~90% of its box depth
    return make_body([fw, fh, fl], [lw, ld * (0.9 if round_leg else 1.0), lh], leg_spacing, label,
                     leg_shape="round" if round_leg else "box",
                     source="Roblox Studio part sizes supplied by the user.")


# Comparison bodies for the fit report. These are ROUGH PROXIES whose sizes
# are estimates (no official mannequin meshes were available offline); they
# show trends, they are not a substitute for testing on the real bodies.
PROXY_BODIES = {
    "classic_blocky": None,  # = BODY_PRESETS["classic_blocky"]
    "rthro_normal_est": ([0.62, 0.32, 1.25], [0.55, 0.60, 1.60], 0.95, "Rthro Normal (estimated proxy)", "round"),
    "rthro_slender_est": ([0.50, 0.28, 1.15], [0.42, 0.46, 1.65], 0.78, "Rthro Slender (estimated proxy)", "round"),
    "woman_est": ([0.72, 0.30, 0.95], [0.72, 0.72, 1.10], 0.86, "R15 Woman (estimated proxy)", "box"),
    "man_est": ([0.95, 0.30, 1.05], [0.95, 0.95, 1.20], 1.00, "R15 Man (estimated proxy)", "box"),
}


def proxy_body(name):
    if name in BODY_PRESETS:
        return json.loads(json.dumps(BODY_PRESETS[name]))
    foot, leg, spacing, label, shape = PROXY_BODIES[name]
    return make_body(foot, leg, spacing, label, leg_shape=shape,
                     source="Estimated proportions (not measured from the official mesh).")


COLORWAYS = ["MONOCHROME", "DARK_CHROME", "BLOOD_MOON", "GHOST_WHITE"]
TRI_BUDGET = 4000          # Roblox layered accessory limit (per shoe)
TRI_TARGET = 3800          # our own head-room target


def script_args():
    """Return CLI args for both `blender -b -P x.py -- a b` and `python x.py a b`."""
    argv = list(sys.argv)
    if "--" in argv:
        return argv[argv.index("--") + 1:]
    if argv and argv[0].endswith(".py"):
        return argv[1:]
    return []


def load_params(path=None, overrides=None):
    p = json.loads(json.dumps(DEFAULT_PARAMS))
    if path and os.path.exists(path):
        with open(path) as fh:
            p.update(json.load(fh))
    if overrides:
        p.update(overrides)
    return p


def ensure_dir(path):
    os.makedirs(path, exist_ok=True)
    return path


# ---------------------------------------------------------------- math utils
def lerp(a, b, t):
    return a + (b - a) * t


def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def smoothstep(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0))
    return t * t * (3.0 - 2.0 * t)


def catmull(tab, v):
    """Catmull-Rom interpolation of values on uniform knots over [0, 1]."""
    n = len(tab) - 1
    x = clamp(v) * n
    i = min(int(x), n - 1)
    t = x - i
    p0, p1, p2, p3 = tab[max(i - 1, 0)], tab[i], tab[i + 1], tab[min(i + 2, n)]
    return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                  + (-p0 + 3 * p1 - 3 * p2 + p3) * t * t * t)


# ------------------------------------------------------------ scene helpers
def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    return sc


def ensure_collection(name, parent=None, hide_render=False, hide_viewport=False):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(col)
    col.hide_render = hide_render
    col.hide_viewport = hide_viewport
    return col


def new_empty(name, collection, location=(0, 0, 0), parent=None, display="PLAIN_AXES", size=0.25):
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_type = display
    ob.empty_display_size = size
    ob.location = location
    collection.objects.link(ob)
    if parent:
        ob.parent = parent
    return ob


class MeshBuilder:
    """Thin bmesh wrapper with per-face tags (role/material, part, wall, side)."""

    def __init__(self):
        self.bm = bmesh.new()
        L = self.bm.faces.layers.int
        self.l_part = L.new("sf_part")
        self.l_wall = L.new("sf_wall")
        self.l_side = L.new("sf_side")      # 1 = top surface of swept straps/laces
        self.l_station = L.new("sf_station")
        self.l_ij = L.new("sf_ij")

    def vert(self, co):
        return self.bm.verts.new(Vector(co))

    def face(self, verts, role, part, wall=0, side=0, station=0, ij=-1, smooth=True):
        f = self.bm.faces.new(verts)
        f.material_index = RI[role]
        f[self.l_part] = PART[part]
        f[self.l_wall] = wall
        f[self.l_side] = side
        f[self.l_station] = station
        f[self.l_ij] = ij
        f.smooth = smooth
        return f

    def tag(self, f, role=None, part=None, wall=None, side=None, smooth=None):
        if role is not None:
            f.material_index = RI[role]
        if part is not None:
            f[self.l_part] = PART[part]
        if wall is not None:
            f[self.l_wall] = wall
        if side is not None:
            f[self.l_side] = side
        if smooth is not None:
            f.smooth = smooth

    def cap(self, verts, role, part, smooth=False):
        """Close a loop with an n-gon, then triangulate it (no n-gons allowed)."""
        f = self.face(verts, role, part, smooth=smooth)
        res = bmesh.ops.triangulate(self.bm, faces=[f], quad_method="BEAUTY", ngon_method="BEAUTY")
        return res["faces"]

    def to_object(self, name, collection, parent=None, sharp_angle=40.0, seams=None):
        me = bpy.data.meshes.new(name)
        self.bm.normal_update()
        self.bm.to_mesh(me)
        self.bm.free()
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(sharp_angle))
        ob = bpy.data.objects.new(name, me)
        collection.objects.link(ob)
        for role in ROLES:  # role slots; compacted later
            ob.data.materials.append(None)
        if parent:
            ob.parent = parent
        return ob


def compact_material_slots(ob):
    """Drop unused role slots, keep a 'sf_roles' list so colorways can rebind."""
    me = ob.data
    used = sorted({p.material_index for p in me.polygons})
    remap = {old: new for new, old in enumerate(used)}
    idx = [remap[p.material_index] for p in me.polygons]
    roles = [ROLES[i] for i in used]
    me.materials.clear()
    for _ in roles:
        me.materials.append(None)
    me.polygons.foreach_set("material_index", idx)
    ob["sf_roles"] = ",".join(roles)
    me.update()


def tri_count(me):
    return sum(len(p.vertices) - 2 for p in me.polygons)


def save_json(path, data):
    ensure_dir(os.path.dirname(path))
    with open(path, "w") as fh:
        json.dump(data, fh, indent=2, sort_keys=False)
