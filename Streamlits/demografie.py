"""
demografie.py  –  Demografisch dashboard + config-editor + register-export.
Start met:  streamlit run Streamlits/demografie.py
"""

import sys
import json
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent / "Scripts"))

import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import streamlit as st

from generate_register import generate_rijksregister, generate_bisregister

# --------------------------------------------------------------------------- #
# Paden
# --------------------------------------------------------------------------- #
ROOT       = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
SAVE_DIR    = ROOT / "Generated Data"
SAVE_DIR.mkdir(exist_ok=True)

# --------------------------------------------------------------------------- #
# Pagina-config  (moet vóór alle andere st.-aanroepen)
# --------------------------------------------------------------------------- #
st.set_page_config(
    page_title="Fictief Belgisch Register",
    page_icon="🇧🇪",
    layout="wide",
)

COLORS = {
    "M":      "#4878CF",
    "F":      "#E24A33",
    "accent": "#2ecc71",
    "muted":  "#95a5a6",
}
NAT_PALETTE = px.colors.qualitative.Safe


# --------------------------------------------------------------------------- #
# Config helpers
# --------------------------------------------------------------------------- #
def lees_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)

def schrijf_config(cfg: dict) -> None:
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


# --------------------------------------------------------------------------- #
# Data: hulpfuncties
# --------------------------------------------------------------------------- #
def _leeftijd_toevoegen(rr: pd.DataFrame, bis: pd.DataFrame) -> tuple:
    cfg = lees_config()
    ref = pd.Timestamp(cfg["meta"]["creation_date"])
    for df in (rr, bis):
        df["geboortedatum"] = pd.to_datetime(df["geboortedatum"])
        df["leeftijd"] = ((ref - df["geboortedatum"]).dt.days // 365).clip(0, 110)
    return rr, bis


def scan_registers(save_dir: Path) -> list[dict]:
    """Zoekt complete register-paren (RR + BIS) in de opslagmap.
    Geeft een lijst van dicts gesorteerd op meest recent eerst."""
    paren = []
    for rr_pad in sorted(save_dir.glob("*_rijksregister.json")):
        prefix   = rr_pad.name.replace("_rijksregister.json", "")
        bis_pad  = save_dir / f"{prefix}_bisregister.json"
        if bis_pad.exists():
            paren.append({
                "prefix":   prefix,
                "rr_pad":   rr_pad,
                "bis_pad":  bis_pad,
                "opgeslagen": datetime.fromtimestamp(rr_pad.stat().st_mtime),
            })
    return sorted(paren, key=lambda p: p["opgeslagen"], reverse=True)


@st.cache_data(show_spinner="Registers inlezen van schijf…")
def load_van_schijf(rr_pad: str, bis_pad: str, _rr_mtime: float, _bis_mtime: float):
    # convert_dates=False voorkomt dat pandas datumstrings als epoch-integers inleest
    rr  = pd.read_json(rr_pad,  convert_dates=False)
    bis = pd.read_json(bis_pad, convert_dates=False)
    return _leeftijd_toevoegen(rr, bis)


@st.cache_data(show_spinner="Registers genereren…")
def genereer_data(n_rr: int, n_bis: int, _config_mtime: float):
    rr  = generate_rijksregister(n=n_rr)
    bis = generate_bisregister(n=n_bis)
    return _leeftijd_toevoegen(rr, bis)


def leeftijdsbanden(df: pd.DataFrame) -> pd.DataFrame:
    bins   = list(range(0, 116, 5))
    labels = [f"{i}–{i+4}" for i in range(0, 111, 5)]
    out = df.copy()
    out["band"] = pd.cut(out["leeftijd"], bins=bins, labels=labels, right=False)
    return out


# --------------------------------------------------------------------------- #
# Opstartdetectie: scan de opslagmap vóór de sidebar wordt opgebouwd
# --------------------------------------------------------------------------- #
beschikbare_registers = scan_registers(SAVE_DIR)


# --------------------------------------------------------------------------- #
# Sidebar – deel 1: instellingen die vóór data-laden nodig zijn
# --------------------------------------------------------------------------- #
with st.sidebar:
    st.title("⚙️ Instellingen")

    if beschikbare_registers:
        opties   = [p["prefix"] for p in beschikbare_registers]
        labels   = [
            f"{p['prefix']}  ({p['opgeslagen'].strftime('%Y-%m-%d %H:%M')})"
            for p in beschikbare_registers
        ]
        keuze_idx = st.selectbox(
            "Register laden",
            range(len(opties)),
            format_func=lambda i: labels[i],
        )
        prefix = opties[keuze_idx]
    else:
        prefix = "register"

    st.divider()
    st.caption("Grootte bij nieuwe generatie:")
    n_rr = st.slider(
        "Rijksregister – personen",
        min_value=1_000, max_value=100_000, value=10_000, step=1_000,
    )
    n_bis = st.slider(
        "Bisregister – personen",
        min_value=100, max_value=10_000, value=1_000, step=100,
    )
    toon_bis = st.toggle("Toon bisregister-sectie", value=True)


# --------------------------------------------------------------------------- #
# Data laden: bestaand register heeft altijd voorrang op generatie
# --------------------------------------------------------------------------- #
RR_PATH  = SAVE_DIR / f"{prefix}_rijksregister.json"
BIS_PATH = SAVE_DIR / f"{prefix}_bisregister.json"

if RR_PATH.exists() and BIS_PATH.exists():
    rr, bis = load_van_schijf(
        str(RR_PATH), str(BIS_PATH),
        RR_PATH.stat().st_mtime, BIS_PATH.stat().st_mtime,
    )
    data_bron = "schijf"
    data_ts   = datetime.fromtimestamp(RR_PATH.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
else:
    rr, bis = genereer_data(n_rr, n_bis, CONFIG_PATH.stat().st_mtime)
    data_bron = "gegenereerd"
    data_ts   = None

rr_levend = rr[rr["overlijdensdatum"].isna()]


# --------------------------------------------------------------------------- #
# Sidebar – deel 2: databron-status (na laden beschikbaar)
# --------------------------------------------------------------------------- #
with st.sidebar:
    st.divider()
    if data_bron == "schijf":
        st.success("📂 Geladen van schijf")
        st.caption(f"Opgeslagen: **{data_ts}**")
        st.caption(f"RR: **{len(rr):,}** · BIS: **{len(bis):,}** rijen")
    else:
        st.info("⚡ Gegenereerd  (geen bestanden gevonden)")
    cfg_sidebar = lees_config()
    st.caption(f"Seed: **{cfg_sidebar['meta']['seed']}**")
    st.caption(f"Referentiedatum: **{cfg_sidebar['meta']['creation_date']}**")


# --------------------------------------------------------------------------- #
# Paginatitel
# --------------------------------------------------------------------------- #
st.title("Fictief Belgisch Register — Demografisch overzicht")
bron_label = f"📂 opgeslagen {data_ts}" if data_bron == "schijf" else "⚡ gegenereerd"
st.caption(
    f"Rijksregister: **{len(rr):,}** · Bisregister: **{len(bis):,}** · "
    f"Databron: {bron_label} · Alle data is volledig fictief."
)

# --------------------------------------------------------------------------- #
# Tabs
# --------------------------------------------------------------------------- #
tab_dash, tab_cfg, tab_save = st.tabs(["📊 Dashboard", "⚙️ Config aanpassen", "💾 Registers bewaren"])


# =========================================================================== #
# TAB 1 – DASHBOARD
# =========================================================================== #
with tab_dash:

    # KPI-rij
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Rijksregister",          f"{n_rr:,}")
    k2.metric("Bisregister",            f"{n_bis:,}")
    k3.metric("Gemid. leeftijd",        f"{rr_levend['leeftijd'].mean():.1f} jr")
    k4.metric("Vrouwelijk",             f"{(rr['geslacht']=='F').mean():.1%}")
    k5.metric("Buitenlandse geboorte",  f"{(rr['geboorteland']!='België').mean():.1%}")

    st.divider()

    # --- Rij 1: Piramide + Nationaliteit ---
    col_pyr, col_nat = st.columns([3, 2])

    with col_pyr:
        st.subheader("Bevolkingspiramide (levenden)")
        rr_lv  = leeftijdsbanden(rr_levend)
        bands  = [f"{i}–{i+4}" for i in range(0, 111, 5)]
        m_cnt  = rr_lv[rr_lv["geslacht"] == "M"]["band"].value_counts().reindex(bands, fill_value=0)
        f_cnt  = rr_lv[rr_lv["geslacht"] == "F"]["band"].value_counts().reindex(bands, fill_value=0)
        max_val = max(m_cnt.max(), f_cnt.max())

        fig_pyr = go.Figure()
        fig_pyr.add_trace(go.Bar(
            y=bands, x=-m_cnt.values, orientation="h", name="Man",
            marker_color=COLORS["M"],
            hovertemplate="%{customdata}<extra>Man</extra>",
            customdata=m_cnt.values,
        ))
        fig_pyr.add_trace(go.Bar(
            y=bands, x=f_cnt.values, orientation="h", name="Vrouw",
            marker_color=COLORS["F"],
            hovertemplate="%{x}<extra>Vrouw</extra>",
        ))
        fig_pyr.update_layout(
            barmode="relative", height=480,
            margin=dict(l=10, r=10, t=10, b=30),
            legend=dict(orientation="h", y=-0.05),
            xaxis=dict(
                tickvals=[-max_val, -max_val//2, 0, max_val//2, max_val],
                ticktext=[str(max_val), str(max_val//2), "0",
                          str(max_val//2), str(max_val)],
            ),
        )
        st.plotly_chart(fig_pyr, use_container_width=True)

    with col_nat:
        st.subheader("Nationaliteitsgroep")
        nat_cnt = rr["nationaliteit"].value_counts().reset_index()
        nat_cnt.columns = ["nationaliteit", "aantal"]
        fig_nat = px.pie(
            nat_cnt, values="aantal", names="nationaliteit",
            color_discrete_sequence=NAT_PALETTE, hole=0.35,
        )
        fig_nat.update_traces(textposition="inside", textinfo="percent+label")
        fig_nat.update_layout(
            height=480, margin=dict(l=10, r=10, t=10, b=10), showlegend=False,
        )
        st.plotly_chart(fig_nat, use_container_width=True)

    # --- Rij 2: Leeftijdsverdeling + Geboorteland ---
    col_age, col_land = st.columns(2)

    with col_age:
        st.subheader("Leeftijdsverdeling naar geslacht")
        fig_age = go.Figure()
        for gsl, kleur, naam in [("M", COLORS["M"], "Man"), ("F", COLORS["F"], "Vrouw")]:
            fig_age.add_trace(go.Histogram(
                x=rr[rr["geslacht"] == gsl]["leeftijd"],
                nbinsx=40, name=naam, marker_color=kleur, opacity=0.70,
            ))
        fig_age.update_layout(
            barmode="overlay", height=360,
            margin=dict(l=10, r=10, t=10, b=30),
            xaxis_title="Leeftijd", yaxis_title="Aantal",
            legend=dict(orientation="h", y=-0.12),
        )
        st.plotly_chart(fig_age, use_container_width=True)

    with col_land:
        st.subheader("Top-10 geboorteland")
        top_l = rr["geboorteland"].value_counts().head(10).reset_index()
        top_l.columns = ["land", "aantal"]
        fig_land = px.bar(
            top_l.sort_values("aantal"), x="aantal", y="land", orientation="h",
            color="aantal", color_continuous_scale="Teal", text="aantal",
        )
        fig_land.update_traces(textposition="outside")
        fig_land.update_layout(
            height=360, margin=dict(l=10, r=10, t=10, b=30),
            coloraxis_showscale=False, xaxis_title="Aantal", yaxis_title="",
        )
        st.plotly_chart(fig_land, use_container_width=True)

    # --- Rij 3: Overlijdens ---
    st.subheader("Overlijdens")
    col_ov1, col_ov2, col_ov3 = st.columns(3)

    ov_df = rr[rr["overlijdensdatum"].notna()].copy()
    ov_df["overlijdensdatum"] = pd.to_datetime(ov_df["overlijdensdatum"])

    with col_ov1:
        fig_ov = go.Figure(go.Pie(
            labels=["Levend", "Overleden"],
            values=[rr["overlijdensdatum"].isna().sum(), len(ov_df)],
            marker_colors=[COLORS["accent"], COLORS["muted"]],
            hole=0.4, textinfo="percent+label",
        ))
        fig_ov.update_layout(
            height=280, margin=dict(l=10, r=10, t=30, b=10), title="Status",
        )
        st.plotly_chart(fig_ov, use_container_width=True)

    with col_ov2:
        per_jaar = (
            ov_df["overlijdensdatum"].dt.year
            .value_counts().sort_index().reset_index()
        )
        per_jaar.columns = ["jaar", "aantal"]
        fig_jaar = px.line(per_jaar, x="jaar", y="aantal", markers=True)
        fig_jaar.update_layout(
            height=280, margin=dict(l=10, r=10, t=30, b=10),
            title="Overlijdens per jaar",
            xaxis_title="", yaxis_title="Aantal",
        )
        st.plotly_chart(fig_jaar, use_container_width=True)

    with col_ov3:
        ov_lft = (ov_df["overlijdensdatum"] - ov_df["geboortedatum"]).dt.days // 365
        fig_ovl = px.histogram(
            ov_lft, nbins=30, color_discrete_sequence=[COLORS["muted"]],
        )
        fig_ovl.update_layout(
            height=280, margin=dict(l=10, r=10, t=30, b=10),
            title="Leeftijd bij overlijden",
            xaxis_title="Leeftijd", yaxis_title="Aantal", showlegend=False,
        )
        st.plotly_chart(fig_ovl, use_container_width=True)

    # --- Bisregister ---
    if toon_bis:
        st.divider()
        st.header("Bisregister")

        b1, b2, b3, b4 = st.columns(4)
        n_bis_x = (bis["geslacht"] == "X").sum()
        b1.metric("Totaal BIS",             f"{n_bis:,}")
        b2.metric("Geslacht onbekend (X)",  f"{n_bis_x/n_bis:.1%}")
        b3.metric("Gemid. leeftijd",        f"{bis['leeftijd'].mean():.1f} jr")
        b4.metric("In België geboren",      f"{(bis['geboorteland']=='België').mean():.1%}")

        col_b1, col_b2, col_b3 = st.columns(3)

        with col_b1:
            nat_bis = bis["nationaliteit"].value_counts().reset_index()
            nat_bis.columns = ["nationaliteit", "aantal"]
            fig_bn = px.bar(
                nat_bis, x="aantal", y="nationaliteit", orientation="h",
                color_discrete_sequence=["coral"], text="aantal",
                title="Nationaliteitsgroep",
            )
            fig_bn.update_traces(textposition="outside")
            fig_bn.update_layout(
                height=320, margin=dict(l=10, r=10, t=40, b=10),
                yaxis_title="", xaxis_title="Aantal",
            )
            st.plotly_chart(fig_bn, use_container_width=True)

        with col_b2:
            gsl_bis = bis["geslacht"].value_counts().reset_index()
            gsl_bis.columns = ["geslacht", "aantal"]
            fig_bg = px.pie(
                gsl_bis, values="aantal", names="geslacht",
                color="geslacht",
                color_discrete_map={"M": COLORS["M"], "F": COLORS["F"], "X": COLORS["muted"]},
                hole=0.35, title="Geslacht (X = onbekend)",
            )
            fig_bg.update_traces(textinfo="percent+label")
            fig_bg.update_layout(
                height=320, margin=dict(l=10, r=10, t=40, b=10), showlegend=False,
            )
            st.plotly_chart(fig_bg, use_container_width=True)

        with col_b3:
            top_bl = bis["geboorteland"].value_counts().head(8).reset_index()
            top_bl.columns = ["land", "aantal"]
            fig_bl = px.bar(
                top_bl.sort_values("aantal"), x="aantal", y="land", orientation="h",
                color="aantal", color_continuous_scale="Oranges",
                text="aantal", title="Geboorteland (top 8)",
            )
            fig_bl.update_traces(textposition="outside")
            fig_bl.update_layout(
                height=320, margin=dict(l=10, r=10, t=40, b=10),
                coloraxis_showscale=False, yaxis_title="", xaxis_title="Aantal",
            )
            st.plotly_chart(fig_bl, use_container_width=True)


# =========================================================================== #
# TAB 2 – CONFIG AANPASSEN
# =========================================================================== #
with tab_cfg:
    st.header("Config aanpassen")
    st.caption(f"Bestand: `{CONFIG_PATH}`")

    cfg = lees_config()

    # --- Sectie: Algemeen ---
    st.subheader("Algemeen")
    c1, c2, c3 = st.columns(3)
    new_seed = c1.number_input(
        "Seed", value=int(cfg["meta"]["seed"]), step=1, min_value=0,
        help="Verandering van seed genereert een andere fictieve bevolking.",
    )
    new_date = c2.date_input(
        "Referentiedatum",
        value=pd.Timestamp(cfg["meta"]["creation_date"]).date(),
        help="Datum waarop het register als 'huidig' wordt beschouwd.",
    )
    new_max = c3.number_input(
        "Max te genereren personen",
        value=int(cfg["generation"]["max_persons"]),
        step=10_000, min_value=1_000,
    )

    # --- Sectie: Bevolking ---
    st.subheader("Bevolking")
    c1, c2, c3, c4 = st.columns(4)
    new_rr_total = c1.number_input(
        "Rijksregister – totaal",
        value=int(cfg["population"]["rijksregister"]["total"]),
        step=100_000,
    )
    new_bis_total = c2.number_input(
        "Bisregister – totaal",
        value=int(cfg["population"]["bisregister"]["total"]),
        step=10_000,
    )
    new_man_pct = c3.slider(
        "Aandeel man (%)",
        min_value=40.0, max_value=60.0,
        value=round(cfg["demographics"]["gender_ratio"]["male"] * 100, 1),
        step=0.1,
        format="%.1f",
    )
    new_deceased_pct = c4.slider(
        "Overlijdens-fractie (%)",
        min_value=0.0, max_value=5.0,
        value=round(cfg["generation"]["deceased_fraction"] * 100, 2),
        step=0.01,
        format="%.2f",
    )

    # --- Sectie: Nationaliteitsgroepen ---
    st.subheader("Nationaliteitsgroepen rijksregister")
    st.caption("Pas de gewichten aan. Ze worden automatisch genormaliseerd bij opslaan.")

    nat_cfg  = cfg["demographics"]["nationality_groups"]
    nat_keys = [k for k in nat_cfg if k != "comment"]
    nat_df   = pd.DataFrame({
        "Nationaliteitsgroep": nat_keys,
        "Gewicht (%)": [round(nat_cfg[k] * 100, 2) for k in nat_keys],
    })
    edited_nat = st.data_editor(
        nat_df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Nationaliteitsgroep": st.column_config.TextColumn(disabled=True),
            "Gewicht (%)": st.column_config.NumberColumn(
                min_value=0.0, max_value=100.0, step=0.1, format="%.2f",
            ),
        },
    )
    totaal_pct = edited_nat["Gewicht (%)"].sum()
    if abs(totaal_pct - 100) > 0.1:
        st.warning(f"Gewichten tellen op tot **{totaal_pct:.2f}%** — worden genormaliseerd bij opslaan.")
    else:
        st.success(f"Gewichten tellen op tot **{totaal_pct:.2f}%** ✓")

    # --- Sectie: Leeftijdsverdeling (read-only) ---
    with st.expander("Leeftijdsverdeling (banden) — enkel via config.json"):
        bands_df = pd.DataFrame(cfg["demographics"]["age_distribution"]["bands"])
        st.dataframe(bands_df, use_container_width=True, hide_index=True)

    # --- Sectie: Sterftetafel (read-only) ---
    with st.expander("Sterftetafel — enkel via config.json"):
        lt_df = pd.DataFrame(cfg["demographics"]["mortality"]["life_table"])
        st.dataframe(lt_df, use_container_width=True, hide_index=True)

    st.divider()

    # --- Opslaan ---
    if st.button("💾 Sla config op", type="primary", use_container_width=False):
        # Schrijf alle gewijzigde waarden terug
        cfg["meta"]["seed"]            = int(new_seed)
        cfg["meta"]["creation_date"]   = str(new_date)
        cfg["generation"]["max_persons"]       = int(new_max)
        cfg["population"]["rijksregister"]["total"] = int(new_rr_total)
        cfg["population"]["bisregister"]["total"]   = int(new_bis_total)
        cfg["demographics"]["gender_ratio"]["male"]   = round(new_man_pct / 100, 4)
        cfg["demographics"]["gender_ratio"]["female"] = round(1 - new_man_pct / 100, 4)
        cfg["generation"]["deceased_fraction"] = round(new_deceased_pct / 100, 4)

        # Normaliseer nationaliteitsgewichten en schrijf terug
        norm = edited_nat["Gewicht (%)"].sum()
        for _, row in edited_nat.iterrows():
            groep = row["Nationaliteitsgroep"]
            cfg["demographics"]["nationality_groups"][groep] = round(
                row["Gewicht (%)"] / norm, 6
            )

        schrijf_config(cfg)
        st.cache_data.clear()
        st.success("Config opgeslagen. De registers worden opnieuw gegenereerd.")
        st.rerun()


# =========================================================================== #
# TAB 3 – REGISTERS BEWAREN
# =========================================================================== #
with tab_save:
    st.header("Registers bewaren")
    st.caption(f"Opslagmap: `{SAVE_DIR}`  ·  Formaat: JSON")

    def opslaan(df: pd.DataFrame, soort: str) -> Path:
        pad    = SAVE_DIR / f"{prefix}_{soort}.json"
        export = df.drop(columns=["leeftijd"], errors="ignore").copy()
        # Datum-kolommen expliciet naar leesbare string "YYYY-MM-DD" omzetten
        # zodat pandas ze niet als epoch-milliseconden serialiseert
        datumkolommen = export.select_dtypes(include="datetime64").columns
        for col in datumkolommen:
            export[col] = export[col].dt.strftime("%Y-%m-%d")
        export.to_json(pad, orient="records", force_ascii=False, indent=2)
        return pad

    st.markdown(
        f"Bestanden: `{prefix}_rijksregister.json` · `{prefix}_bisregister.json`"
    )

    # Controleer welke bestanden al bestaan
    rr_bestaat  = RR_PATH.exists()
    bis_bestaat = BIS_PATH.exists()

    if rr_bestaat or bis_bestaat:
        bestaande = []
        if rr_bestaat:
            ts = datetime.fromtimestamp(RR_PATH.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            bestaande.append(f"`{RR_PATH.name}` (opgeslagen {ts})")
        if bis_bestaat:
            ts = datetime.fromtimestamp(BIS_PATH.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            bestaande.append(f"`{BIS_PATH.name}` (opgeslagen {ts})")
        st.warning(
            "⚠️ Volgende bestanden bestaan al en worden **overschreven**:\n\n"
            + "\n".join(f"- {b}" for b in bestaande)
        )
        bevestigd = st.checkbox("Ik bevestig het overschrijven van de bestaande bestanden")
    else:
        bevestigd = True

    st.divider()

    b1, b2, b3 = st.columns(3)

    if b1.button("💾 Bewaar rijksregister", use_container_width=True, disabled=not bevestigd):
        pad = opslaan(rr, "rijksregister")
        st.success(f"✓ `{pad.name}` — {len(rr):,} rijen  ({pad.stat().st_size/1024:.0f} KB)")

    if b2.button("💾 Bewaar bisregister", use_container_width=True, disabled=not bevestigd):
        pad = opslaan(bis, "bisregister")
        st.success(f"✓ `{pad.name}` — {len(bis):,} rijen  ({pad.stat().st_size/1024:.0f} KB)")

    if b3.button("💾 Bewaar beide", use_container_width=True, type="primary", disabled=not bevestigd):
        pad_rr  = opslaan(rr,  "rijksregister")
        pad_bis = opslaan(bis, "bisregister")
        sz = (pad_rr.stat().st_size + pad_bis.stat().st_size) / 1024
        st.success(
            f"✓ `{pad_rr.name}` ({len(rr):,} rijen) + "
            f"`{pad_bis.name}` ({len(bis):,} rijen) — "
            f"totaal {sz:.0f} KB"
        )
        st.rerun()

    # Overzicht opgeslagen bestanden
    st.divider()
    st.subheader("Opgeslagen bestanden")

    bestanden = sorted(SAVE_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
    if bestanden:
        bestand_df = pd.DataFrame([
            {
                "Bestand":    p.name,
                "Grootte":    f"{p.stat().st_size / 1024:.0f} KB",
                "Opgeslagen": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
            }
            for p in bestanden
        ])
        st.dataframe(bestand_df, use_container_width=True, hide_index=True)
    else:
        st.info("Nog geen bestanden opgeslagen in deze map.")
