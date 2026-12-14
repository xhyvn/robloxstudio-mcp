"""SHADOW VELOCITY - shared design + construction parameters.

Units: 1 Blender unit = 1 Roblox stud. Z is up, the avatar faces -Y
(Blender's front view). The avatar is the blocky R15 body:
  torso  x[-1,1]  y[-0.5,0.5] z[2,4]
  arms   x[1,2] / x[-2,-1]    z[2,4]   (character's LEFT arm is +X)
  head   z[4,5.2]
"""

NAME = "ShadowVelocityShirt"

# ---- garment shell ---------------------------------------------------------
W_B = 1.04      # body half width (torso is 1.00)
W_S = 2.14      # outer sleeve wall (arm outer face is 2.00)
D = 0.64        # half depth (torso is 0.50) -> oversized volume
Z_TOP = 4.10    # shoulder line (torso top is 4.00)
Z_SLV = 3.05    # short-sleeve opening (elbow joint is ~3.10)
Z_HEM = 2.14    # cropped hem (torso bottom is 2.00)
R = 0.14        # soft edge radius
THICK = 0.03    # fabric thickness

# crew neck (no collar): rectangular hole in the grid warped to an ellipse
HOLE_X, HOLE_Y = 0.62, 0.50
NECK_A, NECK_B = 0.66, 0.54

# grid knots (dense where edges get rounded)
X_KNOTS_POS = [0.31, 0.62, 0.83, 0.90, 0.97, 1.04, 1.28, 1.52, 1.76, 2.00, 2.07, 2.14]
Y_KNOTS = [-0.64, -0.57, -0.50, -0.25, 0.0, 0.25, 0.50, 0.57, 0.64]
Z_KNOTS = [2.14, 2.36, 2.58, 2.81, 3.05, 3.30, 3.54, 3.76, 3.96, 4.03, 4.10]

# layered under-sleeve (white) that peeks out of the short sleeve
INNER_CX, INNER_HX, INNER_HY, INNER_R = 1.57, 0.49, 0.58, 0.12
INNER_Z = [2.92, 3.04, 3.18]

PANEL = dict(FRONT=0, BACK=1, TOP=2, END_L=3, END_R=4, SIDE_L=5, SIDE_R=6,
             INNER_L=7, INNER_R=8)

# ---- texture atlas -----------------------------------------------------------
TEX_MASTER = 2048   # authored / rendered
TEX_GAME = 1024     # Roblox upload size

# ---- palette (sRGB 0..1) -----------------------------------------------------
BLACK = (0.068, 0.070, 0.077)
BLACK_MESH = (0.105, 0.108, 0.118)
HOLE = (0.022, 0.022, 0.026)
SILVER = (0.600, 0.612, 0.636)
SILVER_MESH = (0.500, 0.512, 0.536)
WHITE = (0.905, 0.905, 0.895)
EMBLEM_WHITE = (0.945, 0.945, 0.940)
