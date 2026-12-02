import json
import math
from fractions import Fraction

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import gear_engine as ge
import gear_layout as gl
import gear_viewer as gv

# ------------------------------------------------------------------
# PAGE CONFIG
# ------------------------------------------------------------------
st.set_page_config(
    page_title="Gear Train Ratio Calculator | Mr. Pythons",
    page_icon="⚙️",
    layout="wide",
)

# ------------------------------------------------------------------
# TEAM DETAILS  (edit names / enrollment numbers here)
# ------------------------------------------------------------------
TEAM = [
    {"name": "Lalluvadiya Jenil", "enrollment": "25012251210001"},
    {"name": "Valand Akshit", "enrollment": "25012251210007"},
    {"name": "Talsaniya Daksh", "enrollment": "25012251210006"},
    {"name": "Shaikh Mohammed Jalis", "enrollment": "24012250670909"},
]
PROGRAM = "Diploma in Automation & Robotics Engineering"
COLLEGE = "Lok Jagruti Kendra University"
CLASS_NAME = "Mech-Robo-3B"
GUIDE_NAME = ""  # optional: type the guide's name here and it will be shown in the Team tab


# ------------------------------------------------------------------
# HEADER
# ------------------------------------------------------------------
st.title("⚙️ Gear Train Ratio Calculator")
st.caption("Mr. Pythons  |  Simple · Compound · Reverted · Epicyclic trains with Spur, Helical, Bevel, "
           "Rack & Pinion, Worm and Internal gears — any number of gears, full 3D model of every gear type + PNG image export")

# ------------------------------------------------------------------
# SIDEBAR
# ------------------------------------------------------------------
with st.sidebar:
    st.header("Settings")
    mode = st.radio("Gear train type", ["Simple gear train", "Compound gear train",
                                        "Reverted gear train", "Epicyclic (Planetary) gear train"])
    input_rpm = st.number_input("Input speed (RPM)", min_value=0.1, value=1000.0, step=10.0)
    input_torque = st.number_input("Input torque (N·m)", min_value=0.001, value=5.0, step=0.5)
    eff_mesh = st.slider("Efficiency per gear mesh (%)", 80, 100, 98)
    anim_speed = st.slider("3D animation speed", 0.1, 5.0, 1.0, 0.1)
    with st.expander("Special mesh settings"):
        bevel_sigma = st.number_input("Bevel shaft angle Σ (°)", 10.0, 170.0, 90.0)
        worm_q = st.number_input("Worm diameter quotient q (d1 = q·m)", 5.0, 20.0, 10.0)
        mu = st.number_input("Worm friction μ", 0.01, 0.30, 0.05, 0.005, format="%.3f")
        phi_n = st.number_input("Normal pressure angle (°)", 14.5, 25.0, 20.0)

EFF = {k: eff_mesh / 100 for k in ge.DEFAULT_EFF}
P_IN_KW = input_torque * 2 * math.pi * input_rpm / 60 / 1000


# ------------------------------------------------------------------
# TABLE HELPERS (any number of rows)
# ------------------------------------------------------------------
def editor(key, n, builder, finalize, cfg, fill_col=None):
    """Data editor that resizes to n rows while keeping rows already typed."""
    bkey, ekey = f"{key}_base_{n}", f"{key}_ed_{n}"
    if bkey not in st.session_state:
        df = builder(n)
        last = st.session_state.get(f"{key}_last")
        if last is not None:
            k = min(len(last), n)
            df = pd.concat([last.iloc[:k], df.iloc[k:]], ignore_index=True)
        st.session_state[bkey] = finalize(df)
    df = st.session_state[bkey]
    if fill_col:
        with st.expander(f"Quick fill '{fill_col}' (comma-separated, repeats to fill all rows)"):
            txt = st.text_input("Values", "20, 40", key=f"{key}_fill_txt")
            if st.button("Apply", key=f"{key}_fill_btn"):
                try:
                    vals = [int(float(v)) for v in txt.split(",") if v.strip()]
                    new = df.copy()
                    new[fill_col] = [vals[i % len(vals)] for i in range(len(new))]
                    st.session_state[bkey] = new
                    st.session_state.pop(ekey, None)
                    st.rerun()
                except Exception:
                    st.error("Enter numbers separated by commas.")
    edited = st.data_editor(df, key=ekey, num_rows="fixed", hide_index=True,
                            use_container_width=True, column_config=cfg,
                            height=min(600, 38 + 35 * len(df)))
    st.session_state[f"{key}_last"] = edited
    return edited


TEETH_PATTERN = {"simple": [20, 30, 40, 25, 35, 45],
                 "comp": [20, 40, 18, 36, 20, 30, 18, 27],
                 "rev": [20, 60, 30, 50]}


def gear_builder(pat_key):
    def build(n):
        pat = TEETH_PATTERN[pat_key]
        return pd.DataFrame({"Gear": [""] * n, "Role": [""] * n, "Mesh with previous": ["Spur"] * n,
                             "Teeth": [pat[i % len(pat)] for i in range(n)],
                             "Module (mm)": [2.0] * n, "Helix β (°)": [15.0] * n})
    return build


def gear_finalize(kind):
    def fin(df):
        df = df.copy()
        n = len(df)
        df["Gear"] = [f"G{i + 1}" for i in range(n)]
        roles = []
        for i in range(n):
            if i == 0:
                roles.append("Driver (input)")
            elif kind == "simple":
                roles.append("Output" if i == n - 1 else "Idler")
            else:
                roles.append("Driven" if i % 2 else f"Driver (shaft of G{i})")
        df["Role"] = roles
        return df
    return fin


GEAR_CFG = {
    "Gear": st.column_config.TextColumn(disabled=True),
    "Role": st.column_config.TextColumn(disabled=True),
    "Mesh with previous": st.column_config.SelectboxColumn(
        options=ge.MESH_TYPES, required=True,
        help="How this gear is driven by the previous driver. Worm: the driver's 'Teeth' = number of starts. "
             "Rack & Pinion: this row is the rack (it ends the chain)."),
    "Teeth": st.column_config.NumberColumn(min_value=1, step=1, format="%d"),
    "Module (mm)": st.column_config.NumberColumn(min_value=0.05, step=0.05, format="%g"),
    "Helix β (°)": st.column_config.NumberColumn(min_value=0.0, max_value=45.0, step=1.0, format="%g"),
}


def to_rows(df):
    return [{"Gear": r["Gear"], "Mesh": r["Mesh with previous"], "Teeth": r["Teeth"],
             "Module": r["Module (mm)"], "Helix": r["Helix β (°)"]} for _, r in df.iterrows()]


def show_train(df, kind, key):
    rows, summ, warns, extra = ge.compute_train(to_rows(df), kind, input_rpm, P_IN_KW, EFF,
                                                bevel_sigma, worm_q, mu, phi_n)
    for w in dict.fromkeys(warns):
        st.warning(w)
    st.divider()
    st.subheader("Results")
    m1, m2, m3, m4 = st.columns(4)
    cum = summ["ratio"]
    m1.metric("Gear ratio (i)", f"{ge.fmt_frac(1 / cum)} : 1" if cum else "∞")
    if summ["rack"]:
        m2.metric("Rack speed", f"{ge.fmt_log(summ['rack'][0])} m/s")
        m3.metric("Rack force", f"{ge.fmt_log(summ['rack'][1])} N")
    else:
        m2.metric("Output speed", f"{ge.fmt_frac(summ['speed'])} RPM")
        m3.metric("Output torque", f"{ge.fmt_log(summ['lg_t_out'])} N·m")
    m4.metric("Overall efficiency", f"{summ['eff_total'] * 100:.2f} %")
    m5, m6, m7 = st.columns(3)
    m5.metric("Output direction", "Same as input" if summ["sign"] > 0 else "Opposite to input")
    m6.metric("Input power", f"{P_IN_KW * 1000:.1f} W")
    m7.metric("Output power", f"{ge.fmt_log(summ['lg_p_out'] + 3)} W")
    if cum < 1:
        st.info("Speed reduction (torque increases).")
    elif cum > 1:
        st.info("Speed increase (torque decreases).")
    else:
        st.info("Ratio is 1:1.")
    if cum.numerator < 10 ** 15 and cum.denominator < 10 ** 15:
        st.caption(f"Exact velocity ratio (output / input) = {cum.numerator}/{cum.denominator}")

    res = pd.DataFrame(rows)
    cols = [c for c in ["Gear", "Mesh", "Teeth", "Shaft", "Stage ratio", "Speed (rpm)", "Direction",
                        "Power (kW)", "Torque (N·m)", "Efficiency", "Centre dist (mm)", "Note"] if c in res]
    st.dataframe(res[cols], use_container_width=True, hide_index=True, height=min(600, 38 + 35 * len(res)))
    st.download_button("⬇ Download results (CSV)", res[cols].to_csv(index=False), f"{key}_results.csv")

    pl = pd.DataFrame(extra["plot"])
    if not pl.empty:
        if len(pl) <= 60 and pl["Speed (RPM)"].notna().all():
            st.bar_chart(pl.set_index("Gear")["Speed (RPM)"])
        else:
            st.caption("Speed along the train (log10 of |RPM| keeps huge / tiny speeds readable)")
            st.line_chart(pl.set_index("Gear")["log10 |rpm|"])
    return extra


# ------------------------------------------------------------------
# TABS
# ------------------------------------------------------------------
tab_calc, tab_3d, tab_design, tab_formula, tab_about = st.tabs(
    ["🧮 Calculator", "🛠️ 3D Gear Model & Image", "📐 Gear Designer", "📘 Formulas", "👥 Team"]
)

train_df, train_kind, pl_df = None, None, None

with tab_calc:
    # ---------------------------------------------------------- simple
    if mode == "Simple gear train":
        st.write("Enter the number of gears (**any number – try 100**). Gear 1 is the driver, the last gear is the "
                 "output, gears in between are idlers. Choose the mesh type, teeth, module and helix angle for each gear.")
        n = int(st.number_input("Number of gears", 2, 100000, 3, key="n_simple"))
        train_df = editor("simple", n, gear_builder("simple"), gear_finalize("simple"), GEAR_CFG, "Teeth")
        train_kind = "simple"
        if min(train_df["Teeth"]) < 17:
            st.warning("Gears with fewer than 17 teeth may suffer undercutting (20° pressure angle).")
        show_train(train_df, "simple", "simple")

    # ---------------------------------------------------------- compound
    elif mode == "Compound gear train":
        st.write("Each stage has a driver and a driven gear. The driven gear of one stage sits on the same shaft "
                 "as the driver of the next stage. Enter **any number of stages** (each stage = 2 gears).")
        n_st = int(st.number_input("Number of stages", 1, 50000, 2, key="n_comp"))
        train_df = editor("comp", 2 * n_st, gear_builder("comp"), gear_finalize("compound"), GEAR_CFG, "Teeth")
        train_kind = "compound"
        show_train(train_df, "compound", "compound")

    # ---------------------------------------------------------- reverted
    elif mode == "Reverted gear train":
        st.write("A compound train whose input and output shafts are **coaxial**. Every mesh must have the same "
                 "centre distance, e.g. for 2 stages  m(Z₁+Z₂) = m(Z₃+Z₄). Use an even number of stages for coaxial shafts.")
        n_st = int(st.number_input("Number of stages (2 = classic reverted train)", 1, 50000, 2, key="n_rev"))
        train_df = editor("rev", 2 * n_st, gear_builder("rev"), gear_finalize("compound"), GEAR_CFG, "Teeth")
        train_kind = "reverted"
        extra = show_train(train_df, "compound", "reverted")
        cds = extra["cds"]
        if cds:
            if max(cds) - min(cds) < 1e-6:
                st.success(f"✔ All {len(cds)} stage(s) have centre distance {cds[0]:.3f} mm. "
                           + ("Input and output shafts are coaxial." if len(cds) % 2 == 0
                              else "Odd number of stages: input and output shafts are NOT coaxial."))
            else:
                st.error(f"✘ Not a reverted train – centre distances differ (min {min(cds):.3f} mm, "
                         f"max {max(cds):.3f} mm). For 2 stages with equal modules: Z4 = Z1 + Z2 − Z3.")
        with st.expander("🔎 Reverted-train designer – find tooth counts for a target ratio"):
            c1, c2, c3, c4 = st.columns(4)
            tgt = c1.number_input("Target ratio (in : out)", 1.0, 1e6, 10.0, key="rv_t")
            tot = c2.number_input("Z1+Z2 = Z3+Z4", 20, 1000, 100, key="rv_s")
            zlo = c3.number_input("Min teeth", 8, 100, 17, key="rv_lo")
            zhi = c4.number_input("Max teeth", 20, 500, 100, key="rv_hi")
            st.dataframe(pd.DataFrame(ge.solve_reverted(tgt, int(tot), int(zlo), int(zhi))),
                         hide_index=True, use_container_width=True)

    # ---------------------------------------------------------- planetary
    else:
        st.latex(r"Z_s N_s + Z_r N_r = (Z_s + Z_r)\,N_c \qquad Z_p = \dfrac{Z_r - Z_s}{2}")
        st.write("Choose which member (sun / ring / carrier) is the input, which is fixed and which is the output. "
                 "Enter **any number of planetary stages** – the output of each stage drives the next one.")
        ns = int(st.number_input("Number of planetary stages", 1, 100000, 1, key="n_pl"))

        def pl_build(n):
            return pd.DataFrame({"Stage": list(range(1, n + 1)), "Zs": [20] * n, "Zr": [60] * n,
                                 "Planets": [4] * n, "Module": [2.0] * n,
                                 "Mode": ["Sun in · Ring fixed · Carrier out"] * n})

        def pl_fin(df):
            df = df.copy(); df["Stage"] = range(1, len(df) + 1); return df

        pcfg = {"Stage": st.column_config.NumberColumn(disabled=True),
                "Zs": st.column_config.NumberColumn("Sun teeth Zs", min_value=6, step=1, format="%d"),
                "Zr": st.column_config.NumberColumn("Ring teeth Zr", min_value=12, step=1, format="%d"),
                "Planets": st.column_config.NumberColumn("No. of planets", min_value=1, step=1, format="%d"),
                "Module": st.column_config.NumberColumn("Module (mm)", min_value=0.05, step=0.05, format="%g"),
                "Mode": st.column_config.SelectboxColumn(options=list(ge.PLANET_MODES), required=True)}
        pl_df = editor("pl", ns, pl_build, pl_fin, pcfg, "Zs")
        prow, psum, pwarn = ge.planetary_cascade(pl_df.to_dict("records"), input_rpm, P_IN_KW, eff_mesh / 100)
        for w in dict.fromkeys(pwarn):
            st.warning(w)
        st.divider()
        st.subheader("Results")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Overall ratio (out / in)", ge.fmt_frac(psum["ratio"]))
        c2.metric("Final output speed", f"{ge.fmt_frac(psum['speed'])} RPM")
        c3.metric("Output power", f"{ge.fmt_log(psum['lg_p'] + 3)} W")
        c4.metric("Output torque", f"{ge.fmt_log(ge.torque_log(psum['lg_p'], psum['speed']))} N·m")
        if prow:
            pout = pd.DataFrame(prow)
            st.dataframe(pout, use_container_width=True, hide_index=True, height=min(600, 38 + 35 * len(pout)))
            st.download_button("⬇ Download results (CSV)", pout.to_csv(index=False), "planetary_results.csv")
        st.caption("Negative speed = rotation opposite to the first stage's input.")

# ------------------------------------------------------------------
# 3D TAB  –  every gear type, any number of gears, PNG image export
# ------------------------------------------------------------------
def _r3(*a):
    return [{"Mesh": m, "Teeth": t, "Helix": h} for m, t, h in a]


PLANETARY_DEMO = "Planetary (epicyclic) gear set"
DEMOS = {
    "Spur gear pair": (_r3(("Spur", 20, 15), ("Spur", 32, 15)), "simple", False),
    "Helical gear pair": (_r3(("Spur", 20, 20), ("Helical", 32, 20)), "simple", False),
    "Bevel gear pair (shafts at Σ from sidebar)": (_r3(("Spur", 20, 15), ("Bevel", 30, 15)), "simple", False),
    "Rack & pinion": (_r3(("Spur", 20, 15), ("Rack & Pinion", 20, 15)), "simple", False),
    "Worm & worm wheel (2-start worm)": (_r3(("Spur", 2, 15), ("Worm", 30, 15)), "simple", False),
    "Internal (ring) gear + pinion": (_r3(("Spur", 20, 15), ("Internal", 50, 15)), "simple", False),
    "Chain: spur → helical → rack": (_r3(("Spur", 20, 15), ("Spur", 30, 15), ("Helical", 24, 20),
                                         ("Helical", 36, 20), ("Spur", 20, 15), ("Rack & Pinion", 20, 15)),
                                     "simple", False),
    "Compound train (2 stages)": (_r3(("Spur", 20, 15), ("Spur", 40, 15), ("Spur", 18, 15), ("Spur", 36, 15)),
                                  "compound", False),
    "Reverted train (coaxial)": (_r3(("Spur", 20, 15), ("Spur", 60, 15), ("Spur", 30, 15), ("Spur", 50, 15)),
                                 "compound", True),
    PLANETARY_DEMO: None,
}
DEMO_PLANETARY_ROWS = [{"Zs": 20, "Zr": 60, "Planets": 4, "Mode": "Sun in · Ring fixed · Carrier out"}]

with tab_3d:
    st.subheader("Real 3D meshing gears – every gear type, any number of gears")
    st.caption("All gear kinds are modelled in 3D: spur, helical (twisted teeth), bevel (cone), worm (threaded) "
               "+ worm wheel, internal ring gear, rack & pinion and planetary stages. Module = 1 in the 3D view, "
               "so diameters are proportional to tooth counts. There is no limit on the number of gears.")

    c1, c2, c3 = st.columns([3, 1.3, 1])
    src = c1.radio("What to show", ["My gear train (from the Calculator tab)", "Single gear-type demo"],
                   horizontal=True)
    view_h = c2.slider("Viewer height (px)", 400, 1100, 660, 20)
    labels_on = c3.checkbox("Gear labels", value=True)

    cfg, notes = None, []
    if src.startswith("Single"):
        demo = st.selectbox("Gear type / train", list(DEMOS))
        if demo == PLANETARY_DEMO:
            cfg, notes = gv.planetary_cfg(DEMO_PLANETARY_ROWS, input_rpm, 1, title=demo)
        else:
            drows, dkind, drev = DEMOS[demo]
            items, note = gl.layout_items(drows, dkind, sigma=bevel_sigma, q=worm_q, reverted=drev)
            cfg = gv.train_cfg(items, worm_q, title=f"{demo} – {len(items)} gears", note=note)
    elif mode == "Epicyclic (Planetary) gear train":
        nrows = len(pl_df)
        n_draw = int(st.number_input("Planetary stages to draw (stacked along the axis; speeds cascade through all)",
                                     1, max(nrows, 1), min(nrows, 12)))
        cfg, notes = gv.planetary_cfg(pl_df.to_dict("records"), input_rpm, n_draw,
                                      title=f"Planetary train – {n_draw} of {nrows} stage(s) drawn")
        if not cfg["stages"]:
            cfg = None
    else:
        try:
            lrows = [{"Mesh": r["Mesh"], "Teeth": r["Teeth"], "Helix": r["Helix"]} for r in to_rows(train_df)]
            items, note = gl.layout_items(lrows, "simple" if train_kind == "simple" else "compound",
                                          sigma=bevel_sigma, q=worm_q, reverted=(train_kind == "reverted"))
            kinds = {}
            for it in items:
                kinds[it["kind"]] = kinds.get(it["kind"], 0) + 1
            summary = ", ".join(f"{v} {k}" for k, v in kinds.items())
            cfg = gv.train_cfg(items, worm_q, title=f"{len(items)} gears drawn ({summary})", note=note)
            if len(items) > 250:
                notes.append("Large train: shafts / hubs are hidden and each gear models at most 120 teeth so it "
                             "stays smooth. Use the 'Gear #' box in the viewer to jump to any gear.")
        except Exception as exc:                                # never crash the app on a strange input
            st.error(f"Could not build the 3D layout: {exc}")

    for n_ in notes:
        st.info(n_)
    if cfg is not None:
        gv.show(cfg, anim_speed, view_h, labels_on)
        st.download_button("⬇ Download this 3D view as a standalone HTML file (open in any browser)",
                           gv.build_html(cfg, anim_speed, labels_on, standalone=True),
                           "gear_train_3d.html", "text/html")
    else:
        st.warning("Nothing drawable yet – check the inputs in the Calculator tab.")

    with st.expander("📷 How to see each gear in 3D and save an image (steps)", expanded=False):
        st.markdown(
            """
**See a single gear type in 3D** (worm, rack & pinion, bevel, helical, internal, planetary)
1. Open this tab and choose **Single gear-type demo**.
2. Pick e.g. *Worm & worm wheel* or *Rack & pinion* from the list – it appears and starts rotating.
3. Drag with the left mouse button to rotate, right-drag (or the **Pan** button on touch screens) to move,
   mouse-wheel / pinch to zoom. Buttons: **Fit**, **Iso**, **Face** (front view), **Side**, **Pause / Play**.

**See your own train in 3D** (any number of gears – try 100 or 1000)
1. In the **Calculator** tab choose the train type and enter the number of gears.
2. Choose the **Mesh with previous** type of every gear (Spur, Helical, Bevel, Rack & Pinion, Worm, Internal).
   *Worm:* the driver's *Teeth* value is the number of worm starts, the next gear is the wheel.
   *Rack & Pinion:* that row is the rack and ends the chain.
3. Come back to this tab, keep **My gear train** selected. Use **Gear #** + **Go / < / >** to fly to any gear.

**Save a 3D picture (image)**
1. Rotate / zoom until you like the view (pause the animation if you want a still).
2. Click **Save PNG image** inside the viewer – a 2× resolution picture opens.
3. Click **Download PNG** (or right-click the picture → *Save image as…*).
4. Optional: use the **Download … HTML** button below the viewer to keep an interactive copy.
            """
        )


# ------------------------------------------------------------------
# GEAR DESIGNER
# ------------------------------------------------------------------
with tab_design:
    st.subheader("Gear designer – dimensions of one gear / pair")
    kind = st.selectbox("Gear type", ["Spur", "Helical", "Bevel (straight)", "Rack & Pinion",
                                      "Worm & Wheel", "Internal"])
    c = st.columns(4)
    p = {"m": c[0].number_input("Module m (mm)", 0.1, 100.0, 2.0, 0.1),
         "alpha": c[1].number_input("Pressure angle α (°)", 14.5, 25.0, 20.0),
         "Z": int(c[2].number_input("Teeth Z" if kind != "Bevel (straight)" else "Pinion teeth Z1", 1, 10000, 20))}
    if kind == "Helical":
        p["beta"] = c[3].number_input("Helix angle β (°)", 1.0, 45.0, 15.0)
    elif kind == "Bevel (straight)":
        p["Z2"] = int(c[3].number_input("Gear teeth Z2", 1, 10000, 40))
        p["sigma"] = st.number_input("Shaft angle Σ (°)", 10.0, 170.0, 90.0, key="sg_d")
    elif kind == "Rack & Pinion":
        p["rpm"] = c[3].number_input("Pinion rpm", 0.0, 1e6, 100.0)
    elif kind == "Worm & Wheel":
        p["z1"] = int(c[3].number_input("Worm starts z1", 1, 8, 1))
        p["Z"] = int(st.number_input("Wheel teeth Z2", 5, 10000, 40, key="wz"))
        p["q"], p["mu"] = worm_q, mu
        st.caption(f"Using q = {worm_q:g} and μ = {mu:g} from the sidebar.")
    st.dataframe(pd.DataFrame(ge.gear_geometry(kind, p)), hide_index=True, use_container_width=True)

# ------------------------------------------------------------------
# FORMULAS
# ------------------------------------------------------------------
with tab_formula:
    st.subheader("Formulas used")
    st.latex(r"i = \frac{N_{\text{driven}}}{N_{\text{driver}}} = \frac{\omega_{\text{in}}}{\omega_{\text{out}}}")
    st.latex(r"i_{\text{compound}} = \frac{N_2}{N_1} \times \frac{N_4}{N_3} \times \cdots")
    st.latex(r"T_{\text{out}} = T_{\text{in}} \times i \times \eta^{\,m}")
    st.latex(r"P = \frac{2\pi N T}{60}")
    st.markdown("**Reverted train** – coaxial shafts need equal centre distances:")
    st.latex(r"m_1(Z_1 + Z_2) = m_2(Z_3 + Z_4)")
    st.markdown("**Epicyclic (Willis) equation:**")
    st.latex(r"Z_s N_s + Z_r N_r = (Z_s + Z_r) N_c, \qquad N_p = N_c - (N_s - N_c)\frac{Z_s}{Z_p}")
    st.latex(r"\text{Assembly: } \frac{Z_s + Z_r}{\text{planets}} \in \mathbb{Z}")
    st.markdown("**Helical / Bevel / Worm / Rack:**")
    st.latex(r"a_{\text{helical}} = \frac{m_n (Z_1 + Z_2)}{2\cos\beta} \qquad \tan\delta_1 = \frac{\sin\Sigma}{Z_2/Z_1 + \cos\Sigma}")
    st.latex(r"i_{\text{worm}} = \frac{Z_{\text{wheel}}}{z_{\text{starts}}} \qquad \tan\lambda = \frac{z_{\text{starts}}}{q} \qquad "
             r"\eta = \frac{\cos\varphi_n - \mu\tan\lambda}{\cos\varphi_n + \mu\cot\lambda}")
    st.latex(r"v_{\text{rack}} = \frac{\pi\, m\, Z\, n}{60\,000}\ \text{m/s}")
    st.markdown(
        """
- *Simple train:* idler gears change direction but do not change the ratio.
- *Compound train:* two gears on one shaft rotate at the same speed, which gives large ratios in less space.
- *Direction:* every external spur / helical mesh reverses the rotation direction; an internal mesh keeps it.
  Bevel and worm meshes change the shaft axis.
- *η* = efficiency per mesh, *m* = number of meshes.
- *Unlimited gears:* speeds and ratios are kept as exact fractions and power / torque as logarithms,
  so even 1000+ gears never overflow.
- Gear module is taken as 1 in the 3D view, so the gear diameters are proportional to the tooth counts.
"""
    )

# ------------------------------------------------------------------
# TEAM
# ------------------------------------------------------------------
with tab_about:
    st.subheader("Project Team")
    st.write(f"*Program:* {PROGRAM}")
    st.write(f"*College:* {COLLEGE}")
    st.write(f"*Class:* {CLASS_NAME}")
    if GUIDE_NAME:
        st.write(f"*Guide:* {GUIDE_NAME}")
    team_df = pd.DataFrame(
        [{"No.": i + 1, "Name": t["name"], "Enrollment No.": t["enrollment"]}
         for i, t in enumerate(TEAM)]
    )
    st.table(team_df.set_index("No."))
