"""Calculation engine for the Gear Train Ratio Calculator.

Speeds / ratios are kept as exact Fractions and power / torque as log10 values,
so the number of gears is effectively unlimited (no float overflow/underflow).
"""
import math
from fractions import Fraction

MESH_TYPES = ["Spur", "Helical", "Bevel", "Rack & Pinion", "Worm", "Internal"]
FLIP_SENSE = {"Spur", "Helical", "Rack & Pinion"}      # external parallel-shaft meshes reverse rotation
DEFAULT_EFF = {"Spur": 0.98, "Helical": 0.97, "Bevel": 0.97,
               "Rack & Pinion": 0.98, "Internal": 0.98}

PLANET_MODES = {
    "Sun in · Ring fixed · Carrier out": ("sun", "ring", "carrier"),
    "Ring in · Sun fixed · Carrier out": ("ring", "sun", "carrier"),
    "Sun in · Carrier fixed · Ring out": ("sun", "carrier", "ring"),
    "Carrier in · Ring fixed · Sun out": ("carrier", "ring", "sun"),
    "Carrier in · Sun fixed · Ring out": ("carrier", "sun", "ring"),
    "Ring in · Carrier fixed · Sun out": ("ring", "carrier", "sun"),
}


# ---------- formatting helpers ----------
def flog(x: Fraction) -> float:
    """log10 of a positive Fraction of any size."""
    return math.log10(x.numerator) - math.log10(x.denominator)


def fmt_log(l):
    if l is None or l != l:
        return "—"
    if l == -math.inf:
        return "0"
    if -4 <= l < 9:
        return f"{10 ** l:,.6g}"
    e = math.floor(l)
    return f"{10 ** (l - e):.4f}e{e:+d}"


def fmt_frac(x: Fraction) -> str:
    if x == 0:
        return "0"
    return ("-" if x < 0 else "") + fmt_log(flog(abs(x)))


def torque_log(lg_p_kw, speed: Fraction):
    """log10 of torque [N·m] from power [kW] and speed [rpm]."""
    if speed == 0:
        return None
    return math.log10(9549.296586) + lg_p_kw - flog(abs(speed))


# ---------- worm ----------
def worm_efficiency(starts, q, mu, phi_n_deg=20.0):
    lam = math.atan(starts / q)
    phi = math.radians(phi_n_deg)
    eta = (math.cos(phi) - mu * math.tan(lam)) / (math.cos(phi) + mu / math.tan(lam))
    self_lock = mu >= math.cos(phi) * math.tan(lam)
    return max(eta, 0.01), math.degrees(lam), self_lock


# ---------- simple / compound / reverted trains ----------
def compute_train(rows, kind, n_in, p_in, eff, bevel_sigma, worm_q, mu, phi_n):
    """rows: list of dicts with Gear, Mesh, Teeth, Module, Helix.
    kind: 'simple' or 'compound'. Returns (table_rows, summary, warnings, extras)."""
    n = len(rows)
    out, warns, cds, plot = [], [], [], []
    speed = Fraction(str(n_in))
    cum = Fraction(1)
    lg_p = math.log10(p_in)
    sign, ended = 1, False
    z_min = 2 / math.sin(math.radians(20)) ** 2
    last_eff_log = 0.0
    rack_info = None

    for i, r in enumerate(rows):
        Z = int(round(r["Teeth"]))
        shaft = i + 1 if kind == "simple" else (i + 1) // 2 + 1
        rec = {"Gear": r["Gear"], "Teeth": Z, "Shaft": shaft}
        if ended:
            rec.update({"Mesh": "—", "Note": "after rack – chain ended"})
            out.append(rec); continue

        if i == 0:
            rec.update({"Mesh": "Input", "Stage ratio": "—", "Efficiency": "—",
                        "Centre dist (mm)": "—", "Note": ""})
        elif kind == "compound" and i % 2 == 0:
            rec.update({"Mesh": "Same shaft", "Stage ratio": "1", "Efficiency": "1",
                        "Centre dist (mm)": "—", "Note": f"fixed to shaft of {rows[i-1]['Gear']}"})
        else:
            d = rows[i - 1]
            Zd = int(round(d["Teeth"]))
            md, mn = float(d["Module"]), float(r["Module"])
            mesh = r["Mesh"]
            beta = math.radians(float(r["Helix"]))
            note, cd = "", None
            if mesh == "Worm":
                ratio = Fraction(Zd, Z)                      # starts / wheel teeth
                et, lam, lock = worm_efficiency(Zd, worm_q, mu, phi_n)
                cd = md * (worm_q + Z) / 2
                note = f"worm {Zd} start(s) → wheel; lead angle {lam:.2f}°" + ("; SELF-LOCKING" if lock else "")
            else:
                ratio = Fraction(Zd, Z)
                et = eff.get(mesh, 0.98)
                if abs(md - mn) > 1e-9:
                    warns.append(f"{d['Gear']}–{r['Gear']}: modules differ ({md} vs {mn}) – meshing gears must share the module.")
                if mesh == "Spur":
                    cd = md * (Zd + Z) / 2
                elif mesh == "Helical":
                    cd = md * (Zd + Z) / (2 * math.cos(beta))
                    if abs(float(d["Helix"]) - float(r["Helix"])) > 1e-9:
                        warns.append(f"{d['Gear']}–{r['Gear']}: helix angles should be equal (opposite hand) for parallel shafts.")
                    note = f"β = {r['Helix']}° (opposite hand)"
                elif mesh == "Internal":
                    if Z <= Zd:
                        warns.append(f"{r['Gear']}: internal gear must have more teeth than its pinion ({Zd}).")
                    cd = md * abs(Z - Zd) / 2
                    note = "internal mesh – same rotation sense"
                elif mesh == "Bevel":
                    sg = math.radians(bevel_sigma)
                    d1 = md * Zd
                    delta1 = math.atan2(math.sin(sg), Z / Zd + math.cos(sg))
                    cd = d1 / (2 * math.sin(delta1))
                    note = f"cone dist; δ1 = {math.degrees(delta1):.2f}°, δ2 = {bevel_sigma - math.degrees(delta1):.2f}°; shafts at {bevel_sigma:g}°"
                elif mesh == "Rack & Pinion":
                    note = ""
                # undercut check on the driving pinion
                zv = Zd / (math.cos(beta) ** 3) if mesh == "Helical" else Zd
                if mesh != "Rack & Pinion" and zv < z_min:
                    warns.append(f"{d['Gear']}: {zv:.1f} (virtual) teeth < {z_min:.0f} – undercutting likely at 20° pressure angle.")

            if mesh == "Rack & Pinion":
                lg_p += math.log10(et)
                v_log = math.log10(math.pi * md * Zd / 60000) + (flog(abs(speed)) if speed else -math.inf)
                f_log = math.log10(1000) + lg_p - v_log if v_log > -math.inf else None
                rec.update({"Teeth": "rack", "Mesh": mesh, "Stage ratio": "linear",
                            "Efficiency": f"{et:.3f}", "Centre dist (mm)": "—",
                            "Speed (rpm)": "—", "Power (kW)": fmt_log(lg_p),
                            "Torque (N·m)": "—",
                            "Note": f"RACK: v = {fmt_log(v_log)} m/s, F = {fmt_log(f_log)} N (pinion d = {md*Zd:g} mm)"})
                rack_info = (v_log, f_log)
                out.append(rec); ended = True
                continue

            speed = speed * ratio
            cum *= ratio
            lg_p += math.log10(et)
            if mesh in FLIP_SENSE:
                sign = -sign
            if mesh in ("Bevel", "Worm"):
                note += "; axes not parallel – sense by view / hand"
            if cd is not None:
                cds.append(cd)
            rec.update({"Mesh": mesh, "Stage ratio": f"{ratio.numerator}/{ratio.denominator}",
                        "Efficiency": f"{et:.3f}",
                        "Centre dist (mm)": f"{cd:.3f}" if cd is not None else "—",
                        "Note": note.strip("; ")})

        lg_t = torque_log(lg_p, speed)
        rec["Speed (rpm)"] = fmt_frac(speed)
        rec["Direction"] = "CW" if sign > 0 else "CCW"
        rec["Power (kW)"] = fmt_log(lg_p)
        rec["Torque (N·m)"] = fmt_log(lg_t)
        out.append(rec)
        try:
            rpm_f = float(abs(speed))
        except OverflowError:
            rpm_f = None
        plot.append({"Gear": rec["Gear"], "Speed (RPM)": rpm_f,
                     "log10 |rpm|": (math.log10(float(n_in)) + flog(abs(cum))) if cum else None})

    summary = {"speed": speed, "ratio": cum, "lg_p_out": lg_p,
               "eff_total": 10 ** (lg_p - math.log10(p_in)) if lg_p - math.log10(p_in) > -300 else 0.0,
               "sign": sign, "rack": rack_info,
               "lg_t_out": torque_log(lg_p, speed)}
    return out, summary, warns, {"cds": cds, "plot": plot}


# ---------- epicyclic ----------
def planetary_stage(Zs, Zr, mode, n_in: Fraction):
    inp, fix, outm = PLANET_MODES[mode]
    sp = {inp: n_in, fix: Fraction(0)}
    if outm == "carrier":
        sp["carrier"] = (Zs * sp["sun"] + Zr * sp["ring"]) / (Zs + Zr)
    elif outm == "sun":
        sp["sun"] = ((Zs + Zr) * sp["carrier"] - Zr * sp["ring"]) / Zs
    else:
        sp["ring"] = ((Zs + Zr) * sp["carrier"] - Zs * sp["sun"]) / Zr
    zp = Fraction(Zr - Zs, 2)
    sp["planet"] = sp["carrier"] - (sp["sun"] - sp["carrier"]) * Zs / zp
    return sp, inp, outm


def planetary_cascade(stages, n_in, p_in, eff):
    """stages: list of dicts Zs, Zr, Planets, Module, Mode. Output of stage k feeds stage k+1."""
    rows, warns = [], []
    cur = Fraction(str(n_in))
    lg_p = math.log10(p_in)
    total = Fraction(1)
    for k, s in enumerate(stages, 1):
        Zs, Zr, npl, m = int(s["Zs"]), int(s["Zr"]), int(s["Planets"]), float(s["Module"])
        if Zr <= Zs or (Zr - Zs) % 2:
            warns.append(f"Stage {k}: need Zr > Zs and (Zr − Zs) even so the planet has an integer tooth count (Zp = (Zr − Zs)/2).")
            if Zr <= Zs:
                continue
        zp = (Zr - Zs) / 2
        sp, inp, outm = planetary_stage(Zs, Zr, s["Mode"], cur)
        ratio = sp[outm] / sp[inp] if sp[inp] != 0 else Fraction(0)
        lg_p += math.log10(eff)
        total *= ratio
        if (Zs + Zr) % npl:
            warns.append(f"Stage {k}: assembly condition fails – (Zs+Zr)/planets = {(Zs+Zr)/npl:.2f} is not an integer.")
        if npl > 1 and (Zs + zp) * math.sin(math.pi / npl) <= zp + 2:
            warns.append(f"Stage {k}: {npl} planets of {zp:g} teeth would touch each other – use fewer planets.")
        rows.append({
            "Stage": k, "Mode": s["Mode"], "Zp": f"{zp:g}",
            "Sun (rpm)": fmt_frac(sp["sun"]), "Ring (rpm)": fmt_frac(sp["ring"]),
            "Carrier (rpm)": fmt_frac(sp["carrier"]), "Planet abs (rpm)": fmt_frac(sp["planet"]),
            "Planet spin rel. carrier (rpm)": fmt_frac(sp["planet"] - sp["carrier"]),
            "Stage ratio out/in": fmt_frac(ratio),
            "Output torque (N·m)": fmt_log(torque_log(lg_p, sp[outm])),
            "Carrier radius (mm)": f"{m * (Zs + zp) / 2:.3f}",
            "Ring pitch Ø (mm)": f"{m * Zr:g}",
        })
        cur = sp[outm]
    return rows, {"speed": cur, "ratio": total, "lg_p": lg_p}, warns


# ---------- reverted-train designer ----------
def solve_reverted(target, total_teeth, zmin, zmax, top=10):
    """2-stage reverted train: Z1+Z2 = Z3+Z4 = total_teeth (same module).
    ratio (input/output) = (Z2/Z1)*(Z4/Z3)."""
    res = []
    for z1 in range(zmin, min(zmax, total_teeth - zmin) + 1):
        z2 = total_teeth - z1
        if z2 < zmin or z2 > zmax:
            continue
        for z3 in range(zmin, min(zmax, total_teeth - zmin) + 1):
            z4 = total_teeth - z3
            if z4 < zmin or z4 > zmax:
                continue
            r = (z2 / z1) * (z4 / z3)
            res.append((abs(r - target), z1, z2, z3, z4, r))
    res.sort()
    return [{"Z1 (driver)": a[1], "Z2 (driven)": a[2], "Z3 (driver)": a[3], "Z4 (driven)": a[4],
             "Ratio": round(a[5], 5), "Error": round(a[0], 5)} for a in res[:top]]


# ---------- single-gear geometry ----------
def gear_geometry(kind, p):
    m, a = p["m"], math.radians(p["alpha"])
    rows = []
    add = lambda name, val, note="": rows.append({"Parameter": name, "Value": val, "Formula / note": note})
    if kind in ("Spur", "Internal"):
        Z = p["Z"]
        d = m * Z
        add("Pitch diameter d (mm)", round(d, 4), "m·Z")
        if kind == "Spur":
            add("Outside diameter (mm)", round(d + 2 * m, 4), "m(Z+2)")
            add("Root diameter (mm)", round(d - 2.5 * m, 4), "m(Z−2.5)")
        else:
            add("Inside (tip) diameter (mm)", round(d - 2 * m, 4), "m(Z−2)")
            add("Root diameter (mm)", round(d + 2.5 * m, 4), "m(Z+2.5)")
        add("Base circle diameter (mm)", round(d * math.cos(a), 4), "d·cos α")
        add("Circular pitch (mm)", round(math.pi * m, 4), "π·m")
        add("Whole depth (mm)", round(2.25 * m, 4), "2.25 m")
        add("Min. teeth without undercut", math.ceil(2 / math.sin(a) ** 2), "2 / sin²α")
    elif kind == "Helical":
        Z, b = p["Z"], math.radians(p["beta"])
        mt = m / math.cos(b)
        d = mt * Z
        at = math.atan(math.tan(a) / math.cos(b))
        add("Transverse module mt (mm)", round(mt, 4), "mn / cos β")
        add("Pitch diameter d (mm)", round(d, 4), "mt·Z")
        add("Outside diameter (mm)", round(d + 2 * m, 4), "d + 2 mn")
        add("Root diameter (mm)", round(d - 2.5 * m, 4), "d − 2.5 mn")
        add("Transverse pressure angle (°)", round(math.degrees(at), 4), "atan(tan αn / cos β)")
        add("Base circle diameter (mm)", round(d * math.cos(at), 4), "d·cos αt")
        add("Lead (mm)", round(math.pi * d / math.tan(b), 4) if b else "∞", "π d / tan β")
        add("Virtual teeth Zv", round(Z / math.cos(b) ** 3, 3), "Z / cos³β")
    elif kind == "Bevel (straight)":
        Z1, Z2, sg = p["Z"], p["Z2"], math.radians(p["sigma"])
        d1, d2 = m * Z1, m * Z2
        dl1 = math.atan2(math.sin(sg), Z2 / Z1 + math.cos(sg))
        dl2 = sg - dl1
        A0 = d1 / (2 * math.sin(dl1))
        add("Pinion pitch Ø d1 (mm)", round(d1, 4), "m·Z1")
        add("Gear pitch Ø d2 (mm)", round(d2, 4), "m·Z2")
        add("Pinion pitch-cone angle δ1 (°)", round(math.degrees(dl1), 4), "atan(sinΣ / (Z2/Z1 + cosΣ))")
        add("Gear pitch-cone angle δ2 (°)", round(math.degrees(dl2), 4), "Σ − δ1")
        add("Outer cone distance A0 (mm)", round(A0, 4), "d1 / (2 sin δ1)")
        add("Max. face width (mm)", round(A0 / 3, 4), "≈ A0 / 3")
        add("Pinion outside Ø (mm)", round(d1 + 2 * m * math.cos(dl1), 4), "d1 + 2 m cos δ1")
        add("Gear outside Ø (mm)", round(d2 + 2 * m * math.cos(dl2), 4), "d2 + 2 m cos δ2")
        add("Virtual teeth (pinion)", round(Z1 / math.cos(dl1), 3), "Z1 / cos δ1")
        add("Virtual teeth (gear)", round(Z2 / math.cos(dl2), 3), "Z2 / cos δ2")
    elif kind == "Rack & Pinion":
        Z = p["Z"]
        add("Pinion pitch Ø (mm)", round(m * Z, 4), "m·Z")
        add("Rack pitch (mm)", round(math.pi * m, 4), "π·m")
        add("Rack tooth depth (mm)", round(2.25 * m, 4), "addendum m + dedendum 1.25 m")
        add("Rack travel per pinion rev (mm)", round(math.pi * m * Z, 4), "π·m·Z")
        add("Pinion outside Ø (mm)", round(m * (Z + 2), 4), "m(Z+2)")
        if p.get("rpm"):
            add("Rack speed (m/s)", round(math.pi * m * Z * p["rpm"] / 60000, 6), "π m Z n / 60000")
    elif kind == "Worm & Wheel":
        z1, Z2, q = p["z1"], p["Z"], p["q"]
        d1, d2 = q * m, m * Z2
        lam = math.atan(z1 / q)
        add("Worm pitch Ø d1 (mm)", round(d1, 4), "q·m")
        add("Wheel pitch Ø d2 (mm)", round(d2, 4), "m·Z2")
        add("Lead (mm)", round(math.pi * m * z1, 4), "π·m·z1")
        add("Lead angle λ (°)", round(math.degrees(lam), 4), "atan(z1 / q)")
        add("Centre distance (mm)", round((d1 + d2) / 2, 4), "(d1 + d2)/2")
        add("Ratio (worm : wheel)", f"1 : {Z2 / z1:g}", "Z2 / z1")
        add("Worm outside Ø (mm)", round(d1 + 2 * m, 4), "d1 + 2m")
        add("Wheel throat Ø (mm)", round(d2 + 2 * m, 4), "d2 + 2m")
        eta, _, lock = worm_efficiency(z1, q, p["mu"], p["alpha"])
        add("Efficiency (worm driving)", round(eta, 4), "(cosφn − μ tanλ)/(cosφn + μ cotλ)")
        add("Self-locking?", "Yes" if lock else "No", "μ ≥ cosφn·tanλ")
    return rows
