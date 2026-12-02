"""3D layout for gear trains (pure Python, no Streamlit).

Every gear gets a position, a local frame (ex, ez; ey = ez x ex), and a kinematic link to its parent:
    theta_i = c + k * ratio * theta_parent
(c is chosen so that teeth of meshing gears interlock.)  Module is 1 in the 3D view.
There is NO limit on the number of gears.
"""
import math

PI = math.pi
DEPTH = 4.0                 # face width in 3D
MATE_GAP = DEPTH + 1.5      # spacing of two gears on one shaft


def add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def mul(a, s): return (a[0] * s, a[1] * s, a[2] * s)
def neg(a): return (-a[0], -a[1], -a[2])
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(a):
    l = math.sqrt(dot(a, a)) or 1.0
    return (a[0] / l, a[1] / l, a[2] / l)


def rot(v, m, ang):
    """Rodrigues rotation of v about unit axis m."""
    c, s = math.cos(ang), math.sin(ang)
    mv, md = cross(m, v), dot(m, v)
    return tuple(v[i] * c + mv[i] * s + m[i] * md * (1 - c) for i in range(3))


def ang_in(vec, ex, ez):
    ey = cross(ez, ex)
    return math.atan2(dot(vec, ey), dot(vec, ex))


def layout_items(rows, kind, sigma=90.0, q=10.0, reverted=False):
    """rows: list of dicts {Mesh, Teeth, Helix}.  kind: 'simple' or 'compound'.
    Returns (items, note)."""
    n = len(rows)
    note = ""

    def meshing(i):
        return i >= 1 and (kind == "simple" or i % 2 == 1)

    stop = n
    for i in range(1, n):
        if meshing(i) and rows[i]["Mesh"] == "Rack & Pinion":
            stop = i + 1
            if stop < n:
                note = f"Chain ends at the rack (gear {i + 1}); later gears are not drawn."
            break
    rows, n = rows[:stop], stop

    def kind_of(i):
        inc = rows[i]["Mesh"] if meshing(i) else None
        out = rows[i + 1]["Mesh"] if i + 1 < n and meshing(i + 1) else None
        if inc == "Rack & Pinion":
            return "rack"
        if out == "Worm":
            return "worm"
        if inc == "Worm":
            return "wheel"
        if "Bevel" in (inc, out):
            return "bevel"
        if "Helical" in (inc, out):
            return "helical"
        if inc == "Internal":
            return "ring"
        return "spur"

    def beta_of(i):
        if meshing(i) and rows[i]["Mesh"] == "Helical":
            return float(rows[i]["Helix"])
        if i + 1 < n and meshing(i + 1) and rows[i + 1]["Mesh"] == "Helical":
            return float(rows[i + 1]["Helix"])
        return 15.0

    items, C, EX, EZ, TR, HAND = [], [], [], [], [], []
    for i in range(n):
        N = int(round(rows[i]["Teeth"]))
        kd = kind_of(i)
        it = {"kind": kd, "N": N, "parent": -1, "k": 1, "c": 0.0, "ratio": 1.0, "mate": False}
        if i == 0:
            c_, ex, ez, tr, hand = (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), 1
        elif kind != "simple" and i % 2 == 0:                       # same shaft as previous (driven) gear
            c_ = add(C[i - 1], mul(EZ[i - 1], MATE_GAP))
            ex, ez = EX[i - 1], EZ[i - 1]
            tr = neg(TR[i - 1]) if reverted else TR[i - 1]
            hand = -HAND[i - 1]
            it.update(parent=i - 1, k=1, c=0.0, ratio=1.0, mate=True)
        else:                                                         # meshes with gear i-1
            A = i - 1
            mesh = rows[i]["Mesh"]
            NA = int(round(rows[A]["Teeth"]))
            CA, exA, ezA, trA = C[A], EX[A], EZ[A], TR[A]
            rA, rB = NA / 2.0, N / 2.0
            hand = -HAND[A]
            ex, ez, tr = exA, ezA, trA
            if mesh == "Rack & Pinion":
                eyA = cross(ezA, exA)
                c_ = sub(CA, mul(eyA, rA))
                it.update(kind="rack", parent=A, N=NA, s0=PI / 2 + rA * PI / 2, rp=rA)
            elif mesh in ("Spur", "Helical"):
                c_ = add(CA, mul(trA, rA + rB))
                aA, aB = ang_in(trA, exA, ezA), ang_in(neg(trA), ex, ez)
                it.update(parent=A, k=-1, c=aB - PI / N + aA * NA / N, ratio=NA / N)
            elif mesh == "Internal":
                c_ = add(CA, mul(trA, rB - rA))
                aA = ang_in(neg(trA), exA, ezA)
                aB = ang_in(neg(trA), ex, ez)
                it.update(parent=A, k=1, c=aB - PI / N - aA * NA / N, ratio=NA / N)
            elif mesh == "Bevel":
                S = math.radians(sigma)
                dA = math.atan2(math.sin(S), N / NA + math.cos(S))
                dB = S - dA
                O = sub(CA, mul(ezA, rA / math.tan(dA)))
                m = unit(cross(ezA, trA))
                ezB, exB, tr = rot(ezA, m, S), rot(exA, m, S), rot(trA, m, S)
                c_ = add(O, mul(ezB, rB / math.tan(dB)))
                dirA = unit(sub(ezB, mul(ezA, dot(ezB, ezA))))
                dirB = unit(sub(ezA, mul(ezB, dot(ezA, ezB))))
                aA, aB = ang_in(dirA, exA, ezA), ang_in(dirB, exB, ezB)
                ex, ez = exB, ezB
                items[A].setdefault("delta", math.degrees(dA))
                it.update(parent=A, k=-1, c=aB - PI / N + aA * NA / N, ratio=NA / N,
                          delta=math.degrees(dB))
            elif mesh == "Worm":
                s = NA                                                # worm starts
                a = (q + N) / 2.0
                c_ = add(CA, mul(trA, a))
                ex, ez = ezA, unit(cross(ezA, trA))
                aAp = ang_in(trA, exA, ezA)
                aB = ang_in(neg(trA), ex, ez)
                it.update(parent=A, k=-1, c=aB - PI / N + s * aAp / N, ratio=s / N)
                items[A]["N"] = s
            else:
                c_ = add(CA, mul(trA, rA + rB))
                it.update(parent=A, k=-1, ratio=NA / N)
        C.append(c_); EX.append(ex); EZ.append(ez); TR.append(tr); HAND.append(hand)
        it.update(p=list(c_), ex=list(ex), ez=list(ez))
        if kd == "helical":
            r = max(N / 2.0, 1.0)
            it["tw"] = max(-1.2, min(1.2, hand * DEPTH * math.tan(math.radians(beta_of(i))) / r))
        items.append(it)
    for it in items:                                 # a bevel gear that never got a cone angle
        if it["kind"] == "bevel" and "delta" not in it:
            it["delta"] = 45.0
    return items, note
