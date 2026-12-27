"""Tinderblox (Rob Sparks, Alley Cat Games) - dexterity stacking.

Digital translation: the campfire is a full 3D scene.  Coordinates:
x east, y up, z south; the campfire card is the square
|x| <= CARD_HALF, |z| <= CARD_HALF with its top at y=0, and the
table beside it is at y=TABLE_Y.  Logs and fire cubes are 3D boxes
(pos + quaternion), and every placement is a server-authoritative,
deterministic rigid-body simulation (OBB-OBB SAT on 15 axes,
vertex-in-box contact points with an edge-edge fallback, sequential
impulses with friction, angular motion, sleeping tower that wakes on
a real impact or when its support is knocked away).  The simulation
runs once, at placement time, on the server; its keyframes are
stored as ``last_replay`` so every client (placer, opponents,
spectators, TV) plays back the identical fall/settle.  Final settled
positions are the state.

Orientation convention: a card piece's quaternion is
q = qYaw(Y) * qPitch(Z) * qRoll(X), angles in degrees, so an
upright log is pitch=90.  Placing rotates the whole arrangement by
the player's yaw around Y.

The exact 23-card distribution of the physical game is not published
in the sources available here, so DECK below is a plausible 23-card
recreation (mix of 1/2/3-piece log/cube arrangements, some
switch-hands), not a claim about the printed deck.  Its piece totals
fit the physical supply (20 logs incl. the 3 base logs, 10 red and
10 yellow cubes).
"""
import copy
import math
import random

MIN_PLAYERS, MAX_PLAYERS = 2, 6

# World units: x east, y up, z south.  Campfire card top is y=0,
# the table beside it is y=TABLE_Y.
CARD_HALF = 3.2          # campfire card spans |x|,|z| <= 3.2
TABLE_Y = -0.4
LOG_W, LOG_H = 2.4, 0.42
CUBE = 0.55
SIZES = {"log": (2.4, 0.42, 0.42), "red": (0.55, 0.55, 0.55),
         "yellow": (0.55, 0.55, 0.55)}
SUPPLY_TOTAL = {"log": 20, "red": 10, "yellow": 10}
GRAVITY = 6.0
DROP_GAP = 0.05          # tweezers lower the piece, then let go
DROP_VY = -0.20
X_RANGE = (-2.8, 2.8)
Z_RANGE = (-2.8, 2.8)
YAW_RANGE = (-90.0, 90.0)   # degrees, whole-arrangement yaw
ANGLE_RANGE = YAW_RANGE
SIM_DT = 1.0 / 120.0
SIM_MAX_SECONDS = 3.6
KEYFRAME_SECONDS = 0.08
WAKE_SPEED = 0.45        # sleeping tower wakes on a real hit
WAKE_PEN = 0.025
SUPPORT_LOST_DIST = 0.12  # support shoved this far wakes the piece

RULES = """🔥 <b>Tinderblox</b> (2-6 players) - build the campfire, don't knock it over.
• The campfire starts with 3 logs on the card (hard side: two logs with the third laid across them at an angle - lobby toggle).
• On your turn a card is revealed showing 1-3 logs / fire cubes in an arrangement. Drag the ghost piece in the plane above the fire, rotate it with the yaw control, then tap <b>Place</b>. Drag elsewhere to orbit the camera and check the tower from any side. Multi-piece cards drop in one go, exactly as arranged.
• Placement is simulated with real 3D physics on the server and replayed on everyone's screen - where it settles is where it stays.
• Pieces must land on the fire, never directly on the campfire card. If any piece, new or existing, falls off the fire or onto the card, you are eliminated and the fallen pieces return to the supply.
• 🖐 Switch-hands cards: in the physical game you place with your non-dominant hand; here the tweezers shake - the server adds a small random offset in x and z and a yaw twist to your placement. You are warned before you place.
• Last player remaining wins. If the deck runs out, everyone still in shares the victory.
• Placement is Mini-App-first (drag on the board); chat has join/start/cancel/rematch."""


def _piece(kind, dx=0.0, dy=0.0, dz=0.0, yaw=0.0, pitch=0.0, roll=0.0):
    return {"kind": kind, "dx": dx, "dy": dy, "dz": dz,
            "yaw": yaw, "pitch": pitch, "roll": roll}


def _card(label, pieces, switch=False):
    return {"label": label, "pieces": pieces, "switch": switch}


_CUBE_ON_LOG = LOG_H / 2 + CUBE / 2 + 0.02     # 0.505
_CUBE_STACK = CUBE / 2 + 0.01                  # 0.285
# Plausible 23-card recreation (see module docstring).  Piece totals:
# 17 logs (20 minus the 3 base logs), 10 red, 10 yellow - exactly supply.
DECK = (
    # 12 singles
    [_card("1 log", [_piece("log")])] * 5
    + [_card("1 log upright", [_piece("log", pitch=90.0)])]
    + [_card("1 log", [_piece("log")], switch=True)]
    + [_card("1 red cube", [_piece("red")])]
    + [_card("1 red cube", [_piece("red")], switch=True)]
    + [_card("1 yellow cube", [_piece("yellow")])] * 3
    # 8 pairs
    + [_card("log + red cube on top",
             [_piece("log"), _piece("red", dy=_CUBE_ON_LOG)])] * 2
    + [_card("log + yellow cube on top",
             [_piece("log"), _piece("yellow", dy=_CUBE_ON_LOG)])]
    + [_card("log + yellow cube on top",
             [_piece("log"), _piece("yellow", dy=_CUBE_ON_LOG)],
             switch=True)]
    + [_card("2 logs crossed",
             [_piece("log", dy=-LOG_H / 2 - 0.01),
              _piece("log", dy=LOG_H / 2 + 0.01, yaw=90.0)])]
    + [_card("2 logs side by side",
             [_piece("log", dz=-0.30), _piece("log", dz=0.30)])]
    + [_card("red + yellow cube side by side",
             [_piece("red", dz=-0.30), _piece("yellow", dz=0.30)])]
    + [_card("red cube on yellow cube",
             [_piece("yellow", dy=-_CUBE_STACK),
              _piece("red", dy=_CUBE_STACK)])]
    # 3 triples
    + [_card("log + red and yellow cubes on top",
             [_piece("log"), _piece("red", dx=-0.62, dy=_CUBE_ON_LOG),
              _piece("yellow", dx=0.62, dy=_CUBE_ON_LOG)])]
    + [_card("3 cubes in a pyramid",
             [_piece("red", dx=-0.30, dy=-_CUBE_STACK),
              _piece("yellow", dx=0.30, dy=-_CUBE_STACK),
              _piece("red", dy=_CUBE_STACK)])]
    + [_card("log across red and yellow cubes",
             [_piece("red", dx=-0.85, dy=-0.50),
              _piece("yellow", dx=0.85, dy=-0.50),
              _piece("log", dy=0.02)], switch=True)]
)
assert len(DECK) == 23, len(DECK)


def deck_piece_totals():
    totals = {"log": 0, "red": 0, "yellow": 0}
    for card in DECK:
        for p in card["pieces"]:
            totals[p["kind"]] += 1
    return totals


def new_player(user_id, name):
    return {"user_id": user_id, "name": name, "out": False}


def new_game(chat_id, creator_id, creator_name):
    return {"chat_id": chat_id, "created_by": creator_id, "phase": "lobby",
            "players": [new_player(creator_id, creator_name)],
            "current_index": 0, "hard": False, "seed": None,
            "deck": [], "card": None, "bodies": [], "supply": {},
            "turn": 0, "next_body_id": 1, "replay_id": 0,
            "last_replay": None, "replay_history": [],
            "winners": [], "log": []}


def toggle_option(g, option):
    if g["phase"] != "lobby":
        return "Game already started."
    if option != "hard":
        return "Unknown option."
    g["hard"] = not g.get("hard")
    return None


# ------------------------------------------------------------- quaternions

def _qmul(a, b):
    """Quaternion product a*b (apply b first, then a).  [w,x,y,z]."""
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return [aw * bw - ax * bx - ay * by - az * bz,
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw]


def _q_axis(axis, deg):
    half = math.radians(deg) / 2.0
    s = math.sin(half)
    return [math.cos(half), axis[0] * s, axis[1] * s, axis[2] * s]


def piece_quat(yaw=0.0, pitch=0.0, roll=0.0):
    """q = qYaw(Y) * qPitch(Z) * qRoll(X), degrees."""
    return _qmul(_q_axis((0, 1, 0), yaw),
                 _qmul(_q_axis((0, 0, 1), pitch),
                       _q_axis((1, 0, 0), roll)))


def _axes_from_quat(q):
    """Local axes (columns of the rotation matrix) in world space."""
    w, x, y, z = q
    return ((1 - 2 * (y * y + z * z), 2 * (x * y + w * z),
             2 * (x * z - w * y)),
            (2 * (x * y - w * z), 1 - 2 * (x * x + z * z),
             2 * (y * z + w * x)),
            (2 * (x * z + w * y), 2 * (y * z - w * x),
             1 - 2 * (x * x + y * y)))


def _half(kind):
    sx, sy, sz = SIZES[kind]
    return (sx / 2, sy / 2, sz / 2)


def _y_extent(kind, quat):
    """Half-height of the box's corners above/below its centre."""
    axes = _axes_from_quat(quat)
    h = _half(kind)
    return sum(h[i] * abs(axes[i][1]) for i in range(3))


def _body(g, kind, pos, quat, base=False, ground_base=False, home=None):
    body = {"id": g["next_body_id"], "kind": kind,
            "pos": [round(v, 4) for v in pos],
            "quat": [round(v, 4) for v in quat]}
    g["next_body_id"] += 1
    if base:
        body["base"] = True
    if ground_base:
        body["ground_base"] = True
    if home is not None:
        body["home"] = [round(v, 4) for v in home]
    return body


def base_bodies(g):
    """The 3 setup logs.  Easy: 3 logs parallel along x at
    z=-0.55,0,0.55 resting on the card.  Hard: 2 parallel ground
    logs at z=+-0.55 with the third laid across on top at yaw 35°."""
    if g.get("hard"):
        return [
            _body(g, "log", [0.0, LOG_H / 2, -0.55], piece_quat(),
                  base=True, ground_base=True,
                  home=[0.0, LOG_H / 2, -0.55]),
            _body(g, "log", [0.0, LOG_H / 2, 0.55], piece_quat(),
                  base=True, ground_base=True,
                  home=[0.0, LOG_H / 2, 0.55]),
            _body(g, "log", [0.0, LOG_H * 1.5, 0.0], piece_quat(yaw=35.0),
                  base=True),
        ]
    return [
        _body(g, "log", [0.0, LOG_H / 2, z], piece_quat(),
              base=True, ground_base=True, home=[0.0, LOG_H / 2, z])
        for z in (-0.55, 0.0, 0.55)
    ]


def start_game(g, seed=None):
    if g["phase"] != "lobby":
        return "Game already started."
    if not MIN_PLAYERS <= len(g["players"]) <= MAX_PLAYERS:
        return "Tinderblox needs 2-6 players."
    g["seed"] = seed if seed is not None else random.randrange(1 << 30)
    rng = random.Random(g["seed"])
    deck = list(range(len(DECK)))
    rng.shuffle(deck)
    g["deck"] = deck
    g["next_body_id"] = 1
    g["bodies"] = base_bodies(g)
    g["supply"] = {"log": SUPPLY_TOTAL["log"] - 3,
                   "red": SUPPLY_TOTAL["red"],
                   "yellow": SUPPLY_TOTAL["yellow"]}
    for p in g["players"]:
        p["out"] = False
    g["phase"] = "playing"
    g["current_index"] = 0
    g["turn"] = 0
    g["replay_id"] = 0
    g["last_replay"] = None
    g["replay_history"] = []
    g["winners"] = []
    _reveal(g)
    return None


def _reveal(g):
    if g["deck"]:
        idx = g["deck"].pop(0)
        card = copy.deepcopy(DECK[idx])
        card["id"] = idx
        g["card"] = card
    else:
        g["card"] = None


def alive_seats(g):
    return [i for i, p in enumerate(g["players"]) if not p.get("out")]


def tower_top(bodies):
    return max((b["pos"][1] + _y_extent(b["kind"], b["quat"])
                for b in bodies), default=0.0)


def fallen_ids(bodies):
    """Pieces that fell off the fire: centre beyond the campfire
    card, or lowest corner touching the card/table without being a
    ground base log, or a ground base log shoved >0.9 horizontally
    from home or tipped over (up-axis y < 0.5)."""
    fallen = []
    for b in bodies:
        x, y, z = b["pos"]
        if abs(x) > CARD_HALF or abs(z) > CARD_HALF:
            fallen.append(b["id"])
        elif b.get("ground_base"):
            home = b.get("home") or [x, y, z]
            up_y = _axes_from_quat(b["quat"])[1][1]
            if (math.hypot(x - home[0], z - home[2]) > 0.9
                    or up_y < 0.5):
                fallen.append(b["id"])
        elif y - _y_extent(b["kind"], b["quat"]) < 0.045:
            fallen.append(b["id"])
    return fallen


# ---------------------------------------------------------------- physics
# Pure-stdlib deterministic fixed-timestep rigid bodies.  Only pairs
# involving an awake body are solved (the settled tower sleeps until
# a real impact or a lost support wakes it), with an AABB broadphase
# in front of the 15-axis SAT narrowphase.

_CORNER_SIGNS = tuple((sx, sy, sz) for sx in (-1, 1)
                      for sy in (-1, 1) for sz in (-1, 1))
_EDGES = tuple((i, j) for i in range(8) for j in range(i + 1, 8)
               if sum(1 for k in range(3)
                      if _CORNER_SIGNS[i][k] != _CORNER_SIGNS[j][k]) == 1)


class _Body:
    __slots__ = ("id", "kind", "pos", "quat", "vel", "ang", "half",
                 "inv_mass", "inv_inertia", "axes", "corners", "edges",
                 "aabb_min", "aabb_max", "sleep", "sleep_t", "contact",
                 "dirty", "supports", "ground_support", "ground_base",
                 "start_pos", "is_new")

    def __init__(self, src, awake):
        self.id = src["id"]
        self.kind = src["kind"]
        self.ground_base = bool(src.get("ground_base"))
        self.pos = [float(v) for v in src["pos"]]
        self.start_pos = tuple(self.pos)
        self.is_new = awake
        q = [float(v) for v in src["quat"]]
        norm = math.sqrt(sum(v * v for v in q)) or 1.0
        self.quat = [v / norm for v in q]
        self.vel = [0.0, DROP_VY if awake else 0.0, 0.0]
        self.ang = [0.0, 0.0, 0.0]
        sx, sy, sz = SIZES[self.kind]
        self.half = (sx / 2, sy / 2, sz / 2)
        mass = sx * sy * sz * 3.0
        self.inv_mass = 1.0 / mass
        self.inv_inertia = (12.0 / (mass * (sy * sy + sz * sz)),
                            12.0 / (mass * (sx * sx + sz * sz)),
                            12.0 / (mass * (sx * sx + sy * sy)))
        self.sleep = not awake
        self.sleep_t = 0.0
        self.contact = False
        self.dirty = True
        self.supports = []        # [(body, x, y, z, below), ...]
        self.ground_support = False
        self._update_geometry()

    def _update_geometry(self):
        self.axes = _axes_from_quat(self.quat)
        (ax, ay, az) = self.axes
        hx, hy, hz = self.half
        px, py, pz = self.pos
        corners = []
        for sx, sy, sz in _CORNER_SIGNS:
            corners.append((px + sx * hx * ax[0] + sy * hy * ay[0]
                            + sz * hz * az[0],
                            py + sx * hx * ax[1] + sy * hy * ay[1]
                            + sz * hz * az[1],
                            pz + sx * hx * ax[2] + sy * hy * ay[2]
                            + sz * hz * az[2]))
        self.corners = corners
        self.edges = [(corners[i], corners[j]) for i, j in _EDGES]
        ext = [hx * abs(ax[k]) + hy * abs(ay[k]) + hz * abs(az[k])
               for k in range(3)]
        self.aabb_min = [self.pos[k] - ext[k] for k in range(3)]
        self.aabb_max = [self.pos[k] + ext[k] for k in range(3)]
        self.dirty = False


class _Point:
    __slots__ = ("r_a", "r_b", "kn", "kt1", "kt2", "wa_n", "wa_t1",
                 "wa_t2", "wb_n", "wb_t1", "wb_t2", "acc_n")

    def __init__(self):
        self.acc_n = 0.0


class _Contact:
    __slots__ = ("a", "b", "n", "t1", "t2", "pen", "mu", "points")

    def __init__(self, a, b, n, pen, mu):
        self.a, self.b, self.n, self.pen, self.mu = a, b, n, pen, mu
        # Tangent basis.
        ref = (1.0, 0.0, 0.0) if abs(n[0]) < 0.9 else (0.0, 0.0, 1.0)
        t1 = _cross(n, ref)
        ln = math.sqrt(_dot(t1, t1)) or 1.0
        self.t1 = (t1[0] / ln, t1[1] / ln, t1[2] / ln)
        self.t2 = _cross(n, self.t1)
        self.points = []


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _sat(a, b):
    """15-axis SAT for two OBBs.  Returns (normal, penetration) with
    the normal pointing from a to b, or None when separated by more
    than a small contact margin."""
    dx = b.pos[0] - a.pos[0]
    dy = b.pos[1] - a.pos[1]
    dz = b.pos[2] - a.pos[2]
    a0, a1, a2 = a.axes
    b0, b1, b2 = b.axes
    axes = [a0, a1, a2, b0, b1, b2]
    for u in (a0, a1, a2):
        for v in (b0, b1, b2):
            cx = u[1] * v[2] - u[2] * v[1]
            cy = u[2] * v[0] - u[0] * v[2]
            cz = u[0] * v[1] - u[1] * v[0]
            ln2 = cx * cx + cy * cy + cz * cz
            if ln2 < 1e-8:      # near-parallel: face axes cover it
                continue
            ln = math.sqrt(ln2)
            axes.append((cx / ln, cy / ln, cz / ln))
    ah0, ah1, ah2 = a.half
    bh0, bh1, bh2 = b.half
    best_pen = None
    best_axis = None
    for axis in axes:
        x, y, z = axis
        ra = (ah0 * abs(x * a0[0] + y * a0[1] + z * a0[2])
              + ah1 * abs(x * a1[0] + y * a1[1] + z * a1[2])
              + ah2 * abs(x * a2[0] + y * a2[1] + z * a2[2]))
        rb = (bh0 * abs(x * b0[0] + y * b0[1] + z * b0[2])
              + bh1 * abs(x * b1[0] + y * b1[1] + z * b1[2])
              + bh2 * abs(x * b2[0] + y * b2[1] + z * b2[2]))
        overlap = ra + rb - abs(dx * x + dy * y + dz * z)
        if overlap <= -0.004:
            return None
        if best_pen is None or overlap < best_pen:
            best_pen, best_axis = overlap, axis
    if dx * best_axis[0] + dy * best_axis[1] + dz * best_axis[2] < 0:
        best_axis = (-best_axis[0], -best_axis[1], -best_axis[2])
    return best_axis, best_pen


def _inside(p, body, eps=0.02):
    dx = p[0] - body.pos[0]
    dy = p[1] - body.pos[1]
    dz = p[2] - body.pos[2]
    for i in range(3):
        axis = body.axes[i]
        if abs(dx * axis[0] + dy * axis[1] + dz * axis[2]) \
                > body.half[i] + eps:
            return False
    return True


def _seg_seg_closest(p1, p2, q1, q2):
    """Closest points between segments p1p2 and q1q2 -> (cp, cq)."""
    d1x, d1y, d1z = p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2]
    d2x, d2y, d2z = q2[0] - q1[0], q2[1] - q1[1], q2[2] - q1[2]
    rx, ry, rz = p1[0] - q1[0], p1[1] - q1[1], p1[2] - q1[2]
    a = d1x * d1x + d1y * d1y + d1z * d1z
    e = d2x * d2x + d2y * d2y + d2z * d2z
    f = d2x * rx + d2y * ry + d2z * rz
    c = d1x * rx + d1y * ry + d1z * rz
    b = d1x * d2x + d1y * d2y + d1z * d2z
    denom = a * e - b * b
    s = max(0.0, min(1.0, (b * f - c * e) / denom)) if denom > 1e-12 \
        else 0.0
    t = (b * s + f) / e if e > 1e-12 else 0.0
    if t < 0.0:
        t = 0.0
        s = max(0.0, min(1.0, -c / a)) if a > 1e-12 else 0.0
    elif t > 1.0:
        t = 1.0
        s = max(0.0, min(1.0, (b - c) / a)) if a > 1e-12 else 0.0
    return ((p1[0] + d1x * s, p1[1] + d1y * s, p1[2] + d1z * s),
            (q1[0] + d2x * t, q1[1] + d2y * t, q1[2] + d2z * t))


def _manifold(a, b, n, pen):
    """Contact points: vertices of each box inside the other, plus
    edge-edge closest points when that yields too few (crossed logs,
    cube wider than the log under it, ...).  Up to 4 spread points."""
    points = [p for p in a.corners if _inside(p, b)]
    points += [p for p in b.corners if _inside(p, a)]
    if len(points) < 3:
        margin = max(pen, 0.0) + 0.03
        nx, ny, nz = n
        # Only edges on the facing side of each body can touch.
        a_edges = []
        for e in a.edges:
            mx = (e[0][0] + e[1][0]) / 2 - a.pos[0]
            my = (e[0][1] + e[1][1]) / 2 - a.pos[1]
            mz = (e[0][2] + e[1][2]) / 2 - a.pos[2]
            if mx * nx + my * ny + mz * nz >= -0.15:
                a_edges.append(e)
        b_edges = []
        for e in b.edges:
            mx = (e[0][0] + e[1][0]) / 2 - b.pos[0]
            my = (e[0][1] + e[1][1]) / 2 - b.pos[1]
            mz = (e[0][2] + e[1][2]) / 2 - b.pos[2]
            if mx * nx + my * ny + mz * nz <= 0.15:
                b_edges.append(e)
        for p1, p2 in a_edges:
            for q1, q2 in b_edges:
                # Segment AABB reject.
                if (min(p1[0], p2[0]) > max(q1[0], q2[0]) + margin
                        or min(q1[0], q2[0]) > max(p1[0], p2[0]) + margin
                        or min(p1[1], p2[1]) > max(q1[1], q2[1]) + margin
                        or min(q1[1], q2[1]) > max(p1[1], p2[1]) + margin
                        or min(p1[2], p2[2]) > max(q1[2], q2[2]) + margin
                        or min(q1[2], q2[2]) > max(p1[2], p2[2]) + margin):
                    continue
                cp, cq = _seg_seg_closest(p1, p2, q1, q2)
                dist2 = ((cp[0] - cq[0]) ** 2 + (cp[1] - cq[1]) ** 2
                         + (cp[2] - cq[2]) ** 2)
                if dist2 <= margin * margin:
                    points.append(((cp[0] + cq[0]) / 2,
                                   (cp[1] + cq[1]) / 2,
                                   (cp[2] + cq[2]) / 2))
    if not points:
        points = [((a.pos[0] + b.pos[0]) / 2,
                   (a.pos[1] + b.pos[1]) / 2,
                   (a.pos[2] + b.pos[2]) / 2)]
    # Dedupe, then greedily pick up to 4 well-spread points.
    uniq = []
    for p in points:
        for q in uniq:
            if (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 \
                    + (p[2] - q[2]) ** 2 <= 1e-4:
                break
        else:
            uniq.append(p)
    if len(uniq) <= 4:
        return uniq
    chosen = [uniq[0]]
    while len(chosen) < 4:
        best, best_d = None, -1.0
        for p in uniq:
            d = min((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2
                    + (p[2] - q[2]) ** 2 for q in chosen)
            if d > best_d:
                best, best_d = p, d
        chosen.append(best)
    return chosen


def _ang_response(body, r, direction):
    """Delta angular velocity per unit impulse along direction at
    offset r: I^-1 (r x direction), in world space."""
    if body.sleep:
        return (0.0, 0.0, 0.0)
    tx = r[1] * direction[2] - r[2] * direction[1]
    ty = r[2] * direction[0] - r[0] * direction[2]
    tz = r[0] * direction[1] - r[1] * direction[0]
    a0, a1, a2 = body.axes
    i0, i1, i2 = body.inv_inertia
    l0 = (tx * a0[0] + ty * a0[1] + tz * a0[2]) * i0
    l1 = (tx * a1[0] + ty * a1[1] + tz * a1[2]) * i1
    l2 = (tx * a2[0] + ty * a2[1] + tz * a2[2]) * i2
    return (l0 * a0[0] + l1 * a1[0] + l2 * a2[0],
            l0 * a0[1] + l1 * a1[1] + l2 * a2[1],
            l0 * a0[2] + l1 * a1[2] + l2 * a2[2])


def _kterm(w, r, d):
    """d . (w x r): angular part of a contact point's effective
    inverse mass along d."""
    return (d[0] * (w[1] * r[2] - w[2] * r[1])
            + d[1] * (w[2] * r[0] - w[0] * r[2])
            + d[2] * (w[0] * r[1] - w[1] * r[0]))


def _make_point(contact, p):
    a, b = contact.a, contact.b
    pt = _Point()
    pt.r_a = (p[0] - a.pos[0], p[1] - a.pos[1], p[2] - a.pos[2])
    ima = 0.0 if a.sleep else a.inv_mass
    pt.wa_n = _ang_response(a, pt.r_a, contact.n)
    pt.wa_t1 = _ang_response(a, pt.r_a, contact.t1)
    pt.wa_t2 = _ang_response(a, pt.r_a, contact.t2)
    pt.kn = ima + _kterm(pt.wa_n, pt.r_a, contact.n)
    pt.kt1 = ima + _kterm(pt.wa_t1, pt.r_a, contact.t1)
    pt.kt2 = ima + _kterm(pt.wa_t2, pt.r_a, contact.t2)
    if b is None:
        pt.r_b = (0.0, 0.0, 0.0)
        pt.wb_n = pt.wb_t1 = pt.wb_t2 = (0.0, 0.0, 0.0)
    else:
        pt.r_b = (p[0] - b.pos[0], p[1] - b.pos[1], p[2] - b.pos[2])
        imb = 0.0 if b.sleep else b.inv_mass
        pt.wb_n = _ang_response(b, pt.r_b, contact.n)
        pt.wb_t1 = _ang_response(b, pt.r_b, contact.t1)
        pt.wb_t2 = _ang_response(b, pt.r_b, contact.t2)
        pt.kn += imb + _kterm(pt.wb_n, pt.r_b, contact.n)
        pt.kt1 += imb + _kterm(pt.wb_t1, pt.r_b, contact.t1)
        pt.kt2 += imb + _kterm(pt.wb_t2, pt.r_b, contact.t2)
    return pt


def _solve_contact(contact, dt):
    a, b = contact.a, contact.b
    nx, ny, nz = contact.n
    t1x, t1y, t1z = contact.t1
    t2x, t2y, t2z = contact.t2
    # Baumgarte bias: desired separation velocity from penetration.
    bias = min(0.8, 0.15 / dt * max(0.0, contact.pen - 0.005))
    a_sleep = a.sleep
    b_sleep = b is None or b.sleep
    avel, aang = a.vel, a.ang
    bvel = b.vel if b is not None else None
    bang = b.ang if b is not None else None
    for pt in contact.points:
        rax, ray, raz = pt.r_a
        rbx, rby, rbz = pt.r_b
        if a_sleep:
            vax = vay = vaz = 0.0
        else:
            vax = avel[0] + aang[1] * raz - aang[2] * ray
            vay = avel[1] + aang[2] * rax - aang[0] * raz
            vaz = avel[2] + aang[0] * ray - aang[1] * rax
        if b_sleep:
            vbx = vby = vbz = 0.0
        else:
            vbx = bvel[0] + bang[1] * rbz - bang[2] * rby
            vby = bvel[1] + bang[2] * rbx - bang[0] * rbz
            vbz = bvel[2] + bang[0] * rby - bang[1] * rbx
        vn = (vbx - vax) * nx + (vby - vay) * ny + (vbz - vaz) * nz
        if pt.kn > 0:
            new_acc = pt.acc_n + (bias - vn) / pt.kn
            if new_acc < 0.0:
                new_acc = 0.0
            jn = new_acc - pt.acc_n
            pt.acc_n = new_acc
            if jn:
                if not a_sleep:
                    im = -jn * a.inv_mass
                    avel[0] += nx * im
                    avel[1] += ny * im
                    avel[2] += nz * im
                    aang[0] -= jn * pt.wa_n[0]
                    aang[1] -= jn * pt.wa_n[1]
                    aang[2] -= jn * pt.wa_n[2]
                if not b_sleep:
                    im = jn * b.inv_mass
                    bvel[0] += nx * im
                    bvel[1] += ny * im
                    bvel[2] += nz * im
                    bang[0] += jn * pt.wb_n[0]
                    bang[1] += jn * pt.wb_n[1]
                    bang[2] += jn * pt.wb_n[2]
        if pt.acc_n <= 0:
            continue
        if a_sleep:
            vax = vay = vaz = 0.0
        else:
            vax = avel[0] + aang[1] * raz - aang[2] * ray
            vay = avel[1] + aang[2] * rax - aang[0] * raz
            vaz = avel[2] + aang[0] * ray - aang[1] * rax
        if b_sleep:
            vbx = vby = vbz = 0.0
        else:
            vbx = bvel[0] + bang[1] * rbz - bang[2] * rby
            vby = bvel[1] + bang[2] * rbx - bang[0] * rbz
            vbz = bvel[2] + bang[0] * rby - bang[1] * rbx
        rvx, rvy, rvz = vbx - vax, vby - vay, vbz - vaz
        jt1 = -(rvx * t1x + rvy * t1y + rvz * t1z) / pt.kt1 \
            if pt.kt1 > 0 else 0.0
        jt2 = -(rvx * t2x + rvy * t2y + rvz * t2z) / pt.kt2 \
            if pt.kt2 > 0 else 0.0
        mag = math.hypot(jt1, jt2)
        limit = contact.mu * pt.acc_n
        if mag > limit and mag > 0:
            jt1 *= limit / mag
            jt2 *= limit / mag
        if jt1 or jt2:
            jx = jt1 * t1x + jt2 * t2x
            jy = jt1 * t1y + jt2 * t2y
            jz = jt1 * t1z + jt2 * t2z
            if not a_sleep:
                im = -a.inv_mass
                avel[0] += jx * im
                avel[1] += jy * im
                avel[2] += jz * im
                aang[0] -= jt1 * pt.wa_t1[0] + jt2 * pt.wa_t2[0]
                aang[1] -= jt1 * pt.wa_t1[1] + jt2 * pt.wa_t2[1]
                aang[2] -= jt1 * pt.wa_t1[2] + jt2 * pt.wa_t2[2]
            if not b_sleep:
                im = b.inv_mass
                bvel[0] += jx * im
                bvel[1] += jy * im
                bvel[2] += jz * im
                bang[0] += jt1 * pt.wb_t1[0] + jt2 * pt.wb_t2[0]
                bang[1] += jt1 * pt.wb_t1[1] + jt2 * pt.wb_t2[1]
                bang[2] += jt1 * pt.wb_t1[2] + jt2 * pt.wb_t2[2]


def _ground_level(x, z):
    return 0.0 if abs(x) <= CARD_HALF and abs(z) <= CARD_HALF else TABLE_Y


def _ground_contact(body):
    """Contact with card top (y=0 inside the square) / table
    (y=TABLE_Y outside), sampled at corners and face centres so a
    face straddling the card edge cannot sink through."""
    if body.aabb_min[1] > 0.006:
        return None
    samples = list(body.corners)
    for i in range(3):
        axis, h = body.axes[i], body.half[i]
        for sign in (-1, 1):
            samples.append((body.pos[0] + sign * h * axis[0],
                            body.pos[1] + sign * h * axis[1],
                            body.pos[2] + sign * h * axis[2]))
    hits = []
    max_depth = None
    for p in samples:
        depth = _ground_level(p[0], p[2]) - p[1]
        if depth > -0.004:
            hits.append(p)
            if max_depth is None or depth > max_depth:
                max_depth = depth
    if not hits:
        return None
    # Normal points from the body toward the ground (a -> b).
    contact = _Contact(body, None, (0.0, -1.0, 0.0), max_depth, 0.9)
    # Cap points: lowest samples carry the load.
    hits.sort(key=lambda p: p[1])
    contact.points = [_make_point(contact, p) for p in hits[:6]]
    return contact


def _initial_supports(sim):
    """Record what each sleeping body rests on, so knocking a
    support away wakes it instead of leaving it floating."""
    for body in sim:
        body.supports = []
        body.ground_support = False
        for p in body.corners:
            if _ground_level(p[0], p[2]) - p[1] > -0.02:
                body.ground_support = True
                break
    for i in range(len(sim)):
        a = sim[i]
        for j in range(i + 1, len(sim)):
            b = sim[j]
            if (a.aabb_min[0] > b.aabb_max[0] + 0.02
                    or b.aabb_min[0] > a.aabb_max[0] + 0.02
                    or a.aabb_min[1] > b.aabb_max[1] + 0.02
                    or b.aabb_min[1] > a.aabb_max[1] + 0.02
                    or a.aabb_min[2] > b.aabb_max[2] + 0.02
                    or b.aabb_min[2] > a.aabb_max[2] + 0.02):
                continue
            hit = _sat(a, b)
            if not hit:
                continue
            n, pen = hit
            if pen <= -0.02:
                continue
            a.supports.append((b, b.pos[0], b.pos[1], b.pos[2],
                               n[1] < -0.3))   # b below a
            b.supports.append((a, a.pos[0], a.pos[1], a.pos[2],
                               n[1] > 0.3))    # a below b


def _wake(body):
    body.sleep = False
    body.sleep_t = 0.0
    body.supports = []
    body.ground_support = False


def simulate(bodies, new_ids, dt=SIM_DT, max_seconds=SIM_MAX_SECONDS,
             record=True, stop_when_fallen=False):
    """Run the rigid-body sim.  ``bodies`` are state dicts; ids in
    ``new_ids`` start awake (just released by the tweezers), the rest
    start asleep as the settled tower.  Deterministic: same input,
    same output.  Returns (settled_bodies, frames) where frames are
    [t, [[x, y, z, qw, qx, qy, qz], ...]] aligned with the input
    order, every ~80ms, the final frame exactly the settled state."""
    sim = [_Body(b, b["id"] in new_ids) for b in bodies]
    frames = []

    def frame(t):
        frames.append([round(t, 3),
                       [[round(b.pos[0], 3), round(b.pos[1], 3),
                         round(b.pos[2], 3)] + [round(v, 4)
                                                 for v in b.quat]
                        for b in sim]])

    if record:
        frame(0.0)
    if not sim:
        return [], frames
    _initial_supports(sim)
    # Existing pieces with nothing under them are not settled: wake.
    for body in sim:
        if body.sleep and not body.supports and not body.ground_support:
            _wake(body)
    iterations = 6 if dt <= 1.0 / 100.0 else 4
    steps = int(max_seconds / dt)
    frame_every = max(1, int(round(KEYFRAME_SECONDS / dt)))
    quiet_t = 0.0
    step = 0
    for step in range(1, steps + 1):
        # Wake sleepers whose support was knocked away.
        for body in sim:
            if not body.sleep or body.ground_support or not body.supports:
                continue
            lost_below = False
            all_lost = True
            for other, ox, oy, oz, below in body.supports:
                moved = math.sqrt((other.pos[0] - ox) ** 2
                                  + (other.pos[1] - oy) ** 2
                                  + (other.pos[2] - oz) ** 2)
                if moved > SUPPORT_LOST_DIST:
                    if below:
                        lost_below = True
                else:
                    all_lost = False
            if lost_below or all_lost:
                _wake(body)
        for body in sim:
            body.contact = False
            if body.sleep:
                continue
            if body.dirty:
                body._update_geometry()
            body.vel[1] -= GRAVITY * dt
            damp = 1.0 - 0.08 * dt
            body.vel[0] *= damp
            body.vel[2] *= damp
            adamp = 1.0 - 0.40 * dt
            body.ang[0] *= adamp
            body.ang[1] *= adamp
            body.ang[2] *= adamp
        # Detect contacts (awake-involved pairs only); wake sleeping
        # bodies hit hard enough that the tower can be knocked over.
        raw = []
        for i in range(len(sim)):
            a = sim[i]
            if a.sleep:
                continue
            for j in range(len(sim)):
                if j == i:
                    continue
                b = sim[j]
                if j < i and not b.sleep:
                    continue    # pair already done from b's side
                if (a.aabb_min[0] > b.aabb_max[0] + 0.01
                        or b.aabb_min[0] > a.aabb_max[0] + 0.01
                        or a.aabb_min[1] > b.aabb_max[1] + 0.01
                        or b.aabb_min[1] > a.aabb_max[1] + 0.01
                        or a.aabb_min[2] > b.aabb_max[2] + 0.01
                        or b.aabb_min[2] > a.aabb_max[2] + 0.01):
                    continue
                hit = _sat(a, b)
                if not hit:
                    continue
                n, pen = hit
                for sleeper, other in ((a, b), (b, a)):
                    if sleeper.sleep and not other.sleep:
                        speed = math.sqrt(sum(v * v for v in other.vel))
                        if speed > WAKE_SPEED or pen > WAKE_PEN:
                            _wake(sleeper)
                a.contact = b.contact = True
                raw.append((a, b, n, pen))
        contacts = []
        for a, b, n, pen in raw:
            contact = _Contact(a, b, n, pen, 0.7)
            contact.points = [_make_point(contact, p)
                              for p in _manifold(a, b, n, pen)]
            contacts.append(contact)
        for body in sim:
            if body.sleep:
                continue
            ground = _ground_contact(body)
            if ground:
                body.contact = True
                contacts.append(ground)
        # Sequential impulses.
        for _ in range(iterations):
            for contact in contacts:
                _solve_contact(contact, dt)
        # Integrate positions and orientation.
        for body in sim:
            if body.sleep:
                continue
            body.pos[0] += body.vel[0] * dt
            body.pos[1] += body.vel[1] * dt
            body.pos[2] += body.vel[2] * dt
            wx, wy, wz = body.ang
            if wx or wy or wz:
                qw, qx, qy, qz = body.quat
                dq = [0.5 * (-wx * qx - wy * qy - wz * qz),
                      0.5 * (wx * qw + wy * qz - wz * qy),
                      0.5 * (-wx * qz + wy * qw + wz * qx),
                      0.5 * (wx * qy - wy * qx + wz * qw)]
                q = [body.quat[k] + dq[k] * dt for k in range(4)]
                norm = math.sqrt(sum(v * v for v in q)) or 1.0
                body.quat = [v / norm for v in q]
            body.dirty = True
            # Runaway pieces (rolled off the table) freeze: fallen.
            if (abs(body.pos[0]) > 6.0 or abs(body.pos[2]) > 6.0
                    or body.pos[1] < -1.0):
                body.vel = [0.0, 0.0, 0.0]
                body.ang = [0.0, 0.0, 0.0]
                body.sleep = True
        # Positional correction (split by inverse mass, small slop).
        for contact in contacts:
            a, b = contact.a, contact.b
            if b is None:
                if not a.sleep and contact.pen > 0.005:
                    a.pos[1] += min(0.01, (contact.pen - 0.005) * 0.5)
                continue
            ima = 0.0 if a.sleep else a.inv_mass
            imb = 0.0 if b.sleep else b.inv_mass
            total = ima + imb
            if not total or contact.pen <= 0.005:
                continue
            corr = min(0.01, (contact.pen - 0.005) * 0.25) / total
            n = contact.n
            a.pos[0] -= n[0] * corr * ima
            a.pos[1] -= n[1] * corr * ima
            a.pos[2] -= n[2] * corr * ima
            b.pos[0] += n[0] * corr * imb
            b.pos[1] += n[1] * corr * imb
            b.pos[2] += n[2] * corr * imb
        # Sleeping / settling.
        all_quiet = True
        for body in sim:
            if body.sleep:
                continue
            speed = math.sqrt(sum(v * v for v in body.vel))
            aspeed = math.sqrt(sum(v * v for v in body.ang))
            if speed < 0.09 and aspeed < 0.15 and body.contact:
                body.sleep_t += dt
                if body.sleep_t >= 0.15:
                    body.sleep = True
                    body.vel = [0.0, 0.0, 0.0]
                    body.ang = [0.0, 0.0, 0.0]
                    # Record supports for later knock-away waking.
                    body.supports = []
                    body.ground_support = False
                    for contact in contacts:
                        if contact.b is None:
                            if contact.a is body:
                                body.ground_support = True
                        elif contact.a is body:
                            o = contact.b
                            body.supports.append(
                                (o, o.pos[0], o.pos[1], o.pos[2],
                                 contact.n[1] < -0.3))
                        elif contact.b is body:
                            o = contact.a
                            body.supports.append(
                                (o, o.pos[0], o.pos[1], o.pos[2],
                                 contact.n[1] > 0.3))
            else:
                body.sleep_t = 0.0
            if not body.sleep and (speed >= 0.035 or aspeed >= 0.06):
                all_quiet = False
        if record and step % frame_every == 0:
            frame(step * dt)
        if stop_when_fallen and step % 6 == 0:
            # NPC candidate scoring only: once a piece is clearly
            # fallen the candidate is bad; don't simulate the tumble.
            for body in sim:
                if body.ground_base:
                    continue
                ext_y = sum(body.half[i] * abs(body.axes[i][1])
                            for i in range(3)) if not body.dirty \
                    else _y_extent(body.kind, body.quat)
                if (abs(body.pos[0]) > CARD_HALF
                        or abs(body.pos[2]) > CARD_HALF
                        or body.pos[1] - ext_y < 0.02
                        or (not body.is_new
                            and (body.pos[0] - body.start_pos[0]) ** 2
                            + (body.pos[1] - body.start_pos[1]) ** 2
                            + (body.pos[2] - body.start_pos[2]) ** 2
                            > 1.44)):
                    break
            else:
                body = None
            if body is not None:
                break
        if all(body.sleep for body in sim):
            break
        if all_quiet:
            quiet_t += dt
            if quiet_t >= 0.25:
                break
        else:
            quiet_t = 0.0
    settled = []
    for src, body in zip(bodies, sim):
        out = dict(src)
        out["pos"] = [round(v, 4) for v in body.pos]
        out["quat"] = [round(v, 4) for v in body.quat]
        settled.append(out)
    if record:
        # Final keyframe is exactly the settled state.
        frames.append([round(min(max_seconds, step * dt) + 0.001, 3),
                       [b["pos"] + b["quat"] for b in settled]])
    return settled, frames


def arrangement_extent(card, yaw_deg=0.0):
    """(min_y, max_y) of the arrangement's corners relative to its
    centre.  Yaw around Y does not change corner heights, so this
    is independent of yaw_deg (accepted for the caller's symmetry)."""
    ys = []
    for p in card["pieces"]:
        extent = _y_extent(p["kind"],
                           piece_quat(p["yaw"], p["pitch"], p["roll"]))
        ys.append(p["dy"] - extent)
        ys.append(p["dy"] + extent)
    return min(ys), max(ys)


def drop_y(g, yaw_deg=0.0):
    """Centre height the arrangement spawns at: just above the tower."""
    if not g.get("card"):
        return tower_top(g["bodies"]) + 1.0
    min_y, _ = arrangement_extent(g["card"], yaw_deg)
    return tower_top(g["bodies"]) - min_y + DROP_GAP


def spawn_bodies(g, x, z, yaw_deg):
    """New state bodies for the current card at placement x/z/yaw
    (ids assigned from g, supply not yet deducted).  The arrangement
    is rotated by yaw around Y at drop height just above the tower."""
    card = g["card"]
    rot = math.radians(yaw_deg)
    cos_r, sin_r = math.cos(rot), math.sin(rot)
    cy = drop_y(g, yaw_deg)
    q_yaw = _q_axis((0, 1, 0), yaw_deg)
    out = []
    for p in card["pieces"]:
        # Ry(yaw): x' = dx*cos + dz*sin, z' = -dx*sin + dz*cos.
        bx = x + p["dx"] * cos_r + p["dz"] * sin_r
        bz = z - p["dx"] * sin_r + p["dz"] * cos_r
        quat = _qmul(q_yaw, piece_quat(p["yaw"], p["pitch"], p["roll"]))
        out.append(_body(g, p["kind"], [bx, cy + p["dy"], bz], quat))
    return out


def place(g, seat, x, z, yaw_deg, events):
    """Validate and resolve one placement.  Returns an error string
    (state untouched) or None."""
    events_start = len(events)
    if g["phase"] != "playing":
        return "Game is not in progress."
    if not isinstance(seat, int) or isinstance(seat, bool) \
            or not 0 <= seat < len(g["players"]):
        return "Join Tinderblox first."
    if seat != g["current_index"]:
        return "Not your turn."
    if g["players"][seat].get("out"):
        return "You are out of this game."
    if not g.get("card"):
        return "No card revealed."
    try:
        x = float(x)
        z = float(z)
        yaw_deg = float(yaw_deg)
    except (TypeError, ValueError):
        return "Placement needs a position and yaw."
    if not (math.isfinite(x) and math.isfinite(z)
            and math.isfinite(yaw_deg)):
        return "Placement needs a position and yaw."
    if not X_RANGE[0] <= x <= X_RANGE[1] \
            or not Z_RANGE[0] <= z <= Z_RANGE[1]:
        return "Place above the campfire card."
    if not YAW_RANGE[0] <= yaw_deg <= YAW_RANGE[1]:
        return "Yaw at most 90 degrees either way."
    card = g["card"]
    needed = {}
    for p in card["pieces"]:
        needed[p["kind"]] = needed.get(p["kind"], 0) + 1
    for kind, count in needed.items():
        if g["supply"].get(kind, 0) < count:
            return f"No {kind} pieces left in the supply."
    # Switch-hands: seeded tweezers shake (deterministic per game).
    jitter = None
    eff_x, eff_z, eff_yaw = x, z, yaw_deg
    if card.get("switch"):
        rng = random.Random(
            f"tinderblox:{g.get('seed')}:{g['turn']}:{seat}")
        jitter = {"dx": round(rng.uniform(-0.22, 0.22), 3),
                  "dz": round(rng.uniform(-0.22, 0.22), 3),
                  "dyaw": round(rng.uniform(-7.0, 7.0), 2)}
        eff_x = max(X_RANGE[0], min(X_RANGE[1], x + jitter["dx"]))
        eff_z = max(Z_RANGE[0], min(Z_RANGE[1], z + jitter["dz"]))
        eff_yaw = max(YAW_RANGE[0],
                      min(YAW_RANGE[1], yaw_deg + jitter["dyaw"]))
    # Simulate on copies; commit only the settled result.
    new_bodies = spawn_bodies(g, eff_x, eff_z, eff_yaw)
    for p in card["pieces"]:
        g["supply"][p["kind"]] -= 1
    all_bodies = [dict(b) for b in g["bodies"]] + new_bodies
    settled, frames = simulate(
        all_bodies, {b["id"] for b in new_bodies})
    fallen = fallen_ids(settled)
    fallen_set = set(fallen)
    survivors = [b for b in settled if b["id"] not in fallen_set]
    for b in settled:
        if b["id"] in fallen_set:
            g["supply"][b["kind"]] += 1
    g["bodies"] = survivors
    g["replay_id"] += 1
    # Replay meta aligns frames with the simulated body order; the
    # final frame is trimmed to the survivors so playback ends
    # exactly at the authoritative settled state.
    keep = [i for i, b in enumerate(settled) if b["id"] not in fallen_set]
    if frames:
        t_last, last = frames[-1]
        frames[-1] = [t_last, [last[i] for i in keep]]
    g["last_replay"] = {
        "id": g["replay_id"], "seat": seat, "turn": g["turn"],
        "card": {"label": card["label"],
                 "switch": bool(card.get("switch"))},
        "bodies": [{"id": b["id"], "kind": b["kind"]} for b in settled],
        "survivor_ids": [b["id"] for b in survivors],
        "frames": frames, "fallen": fallen,
        "jitter": jitter, "x": round(eff_x, 3), "z": round(eff_z, 3),
        "yaw": round(eff_yaw, 2),
    }
    # Pollers (opponents, spectators, TV) may miss intermediate
    # turns when NPCs chain, so keep a bounded history of recent
    # physics replays for clients to catch up in order.
    g["replay_history"] = (g.get("replay_history") or [])[-5:] \
        + [g["last_replay"]]
    name = g["players"][seat]["name"]
    msg = f"{name} placed {card['label']}."
    if jitter:
        msg += (f" 🖐 Switch-hands shake: {jitter['dx']:+.2f} x, "
                f"{jitter['dz']:+.2f} z, {jitter['dyaw']:+.1f}° yaw.")
    events.append(msg)
    g["turn"] += 1
    if fallen:
        g["players"][seat]["out"] = True
        events.append(
            f"💥 {len(fallen)} piece(s) fell - {name} is eliminated!")
    alive = alive_seats(g)
    if len(alive) <= 1:
        g["phase"] = "game_end"
        g["winners"] = alive
        g["card"] = None
        if alive:
            events.append(
                f"🏆 {g['players'][alive[0]]['name']} wins Tinderblox!")
    elif not g["deck"]:
        g["phase"] = "game_end"
        g["winners"] = alive
        g["card"] = None
        names = ", ".join(g["players"][i]["name"] for i in alive)
        events.append(f"🏆 Deck exhausted - joint winners: {names}!")
    else:
        nxt = seat
        while True:
            nxt = (nxt + 1) % len(g["players"])
            if not g["players"][nxt].get("out"):
                break
        g["current_index"] = nxt
        _reveal(g)
    g["log"] = (g.get("log") or []) + events[events_start:]
    g["log"] = g["log"][-14:]
    return None


def _candidate_score(g, x, z, yaw_deg):
    """Simulate a candidate placement (coarse settings, no
    keyframes) and score it: fallen pieces dominate, then tower
    disturbance."""
    probe = dict(g)
    probe["next_body_id"] = g["next_body_id"]
    new_bodies = spawn_bodies(probe, x, z, yaw_deg)
    all_bodies = [dict(b) for b in g["bodies"]] + new_bodies
    # Coarser still on a tall tower, so the scan stays bounded.
    dt, max_seconds = (1.0 / 45.0, 1.2) if len(g["bodies"]) <= 12 \
        else (1.0 / 36.0, 1.0)
    settled, _ = simulate(all_bodies, {b["id"] for b in new_bodies},
                          dt=dt, max_seconds=max_seconds, record=False,
                          stop_when_fallen=True)
    fallen = fallen_ids(settled)
    moved = 0.0
    before = {b["id"]: b for b in g["bodies"]}
    for b in settled:
        old = before.get(b["id"])
        if old:
            moved += math.dist(b["pos"], old["pos"])
            dot = abs(sum(b["quat"][k] * old["quat"][k]
                          for k in range(4)))
            moved += (1.0 - min(1.0, dot)) * 2.0
    centre_x = sum(b["pos"][0] for b in settled) / max(1, len(settled))
    centre_z = sum(b["pos"][2] for b in settled) / max(1, len(settled))
    return (len(fallen) * 100.0 + moved * 2.0
            + math.hypot(centre_x, centre_z) * 0.5
            + math.hypot(x, z) * 0.05)


def npc_choose(g, seat):
    """Heuristic placement: scan a few candidate spots around the
    tower's centre of mass at yaw 0/90, running coarse physics
    internally, pick a stable one.  Occasional seeded imperfection
    so NPCs can fall.  Returns (x, z, yaw)."""
    bodies = g["bodies"]
    com_x = sum(b["pos"][0] for b in bodies) / max(1, len(bodies))
    com_z = sum(b["pos"][2] for b in bodies) / max(1, len(bodies))

    def clamp(v, rng):
        return max(rng[0], min(rng[1], v))

    card = g["card"]
    single_cube = (len(card["pieces"]) == 1
                   and card["pieces"][0]["kind"] != "log")
    candidates = [(clamp(com_x, X_RANGE), clamp(com_z, Z_RANGE), 0.0)]
    if not single_cube:
        candidates.append((candidates[0][0], candidates[0][1], 90.0))
    for dx, dz in ((0.5, 0.0), (-0.5, 0.0), (0.0, 0.5), (0.0, -0.5)):
        candidates.append((clamp(com_x + dx, X_RANGE),
                           clamp(com_z + dz, Z_RANGE), 0.0))
    scored = sorted((_candidate_score(g, x, z, yaw), x, z, yaw)
                    for x, z, yaw in candidates)
    best_score, best_x, best_z, best_yaw = scored[0]
    rng = random.Random(
        f"tinderblox-npc:{g.get('seed')}:{g['turn']}:{seat}")
    if rng.random() < 0.16:
        # Tweezers slip: shove the chosen spot sideways a little.
        best_x = clamp(best_x + rng.uniform(-0.45, 0.45), X_RANGE)
        best_z = clamp(best_z + rng.uniform(-0.45, 0.45), Z_RANGE)
        best_yaw = clamp(best_yaw + rng.uniform(-10.0, 10.0), YAW_RANGE)
    return round(best_x, 3), round(best_z, 3), round(best_yaw, 2)


def autoplay_npcs(g, events, on_step=None):
    """Play NPC turns until a human is to move or the game ends.
    on_step(g) snapshots the board before the first NPC placement
    (so the human's own replay is in the sequence) and after each
    NPC placement."""
    stepped = False
    for _ in range(30):
        if g["phase"] != "playing":
            break
        seat = g["current_index"]
        if not g["players"][seat].get("npc"):
            break
        if on_step and not stepped:
            on_step(g)
            stepped = True
        x, z, yaw = npc_choose(g, seat)
        err = place(g, seat, x, z, yaw, events)
        if err:  # never soft-lock on an NPC error
            events.append(f"NPC placement failed: {err}")
            break
        if on_step:
            on_step(g)
