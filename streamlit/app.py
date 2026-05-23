"""Clinical NLP Pipeline — Streamlit Dashboard."""
from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

import httpx
import pandas as pd
import plotly.express as px
import streamlit as st

API_BASE = "http://localhost:8000"

ICD_CHAPTERS = {
    "A": "Infectious & Parasitic Diseases",
    "B": "Infectious & Parasitic Diseases (cont.)",
    "C": "Neoplasms",
    "D": "Diseases of Blood",
    "E": "Endocrine, Nutritional & Metabolic",
    "F": "Mental & Behavioral Disorders",
    "G": "Nervous System Diseases",
    "H": "Eye & Ear Diseases",
    "I": "Circulatory System Diseases",
    "J": "Respiratory System Diseases",
    "K": "Digestive System Diseases",
    "L": "Skin & Subcutaneous Diseases",
    "M": "Musculoskeletal Diseases",
    "N": "Genitourinary Diseases",
    "O": "Pregnancy & Childbirth",
    "P": "Perinatal Conditions",
    "Q": "Congenital Malformations",
    "R": "Symptoms & Abnormal Findings",
    "S": "Injury & Poisoning (S)",
    "T": "Injury & Poisoning (T)",
    "Z": "Factors Influencing Health Status",
}

CONFIDENCE_COLORS = {
    "high": "#28a745",
    "medium": "#ffc107",
    "low": "#dc3545",
}


def _api_get(path: str, params: dict | None = None) -> Any:
    try:
        resp = httpx.get(f"{API_BASE}{path}", params=params, timeout=15.0)
        resp.raise_for_status()
        return resp.json()
    except httpx.ConnectError:
        st.error(f"Cannot connect to API at {API_BASE}. Start it with `make api`.")
        return None
    except Exception as exc:
        st.error(f"API error: {exc}")
        return None


def _api_post(path: str, body: dict) -> Any:
    try:
        resp = httpx.post(f"{API_BASE}{path}", json=body, timeout=60.0)
        resp.raise_for_status()
        return resp.json()
    except httpx.ConnectError:
        st.error(f"Cannot connect to API at {API_BASE}. Start it with `make api`.")
        return None
    except Exception as exc:
        st.error(f"API error: {exc}")
        return None


def confidence_badge(confidence: float) -> str:
    if confidence >= 0.8:
        color = CONFIDENCE_COLORS["high"]
        label = "HIGH"
    elif confidence >= 0.6:
        color = CONFIDENCE_COLORS["medium"]
        label = "MED"
    else:
        color = CONFIDENCE_COLORS["low"]
        label = "LOW"
    return (
        f'<span style="background-color:{color};color:white;padding:2px 8px;'
        f'border-radius:4px;font-size:0.75em;font-weight:bold;">{label} {confidence:.0%}</span>'
    )


def status_badge(status: str) -> str:
    color_map = {"active": "#28a745", "resolved": "#6c757d", "suspected": "#fd7e14"}
    color = color_map.get(status, "#6c757d")
    return (
        f'<span style="background-color:{color};color:white;padding:2px 8px;'
        f'border-radius:4px;font-size:0.75em;font-weight:bold;">{status.upper()}</span>'
    )


def render_kpis(icd_rows: list[dict], med_rows: list[dict], quality_rows: list[dict]) -> None:
    col1, col2, col3, col4 = st.columns(4)

    total_notes = sum(r.get("total_notes", 0) for r in icd_rows) if icd_rows else 0
    unique_icd = len({r["icd_code"] for r in icd_rows}) if icd_rows else 0
    total_meds = len(med_rows) if med_rows else 0

    all_conf = [r.get("avg_confidence", 0) for r in quality_rows] if quality_rows else []
    avg_conf = sum(all_conf) / len(all_conf) if all_conf else 0.0

    col1.metric("Total Notes Processed", f"{total_notes:,}")
    col2.metric("Unique ICD Codes Extracted", f"{unique_icd:,}")
    col3.metric("Medications Identified", f"{total_meds:,}")
    col4.metric("Avg Extraction Confidence", f"{avg_conf:.1%}")


def render_icd_chart(icd_rows: list[dict], chapters_filter: list[str]) -> None:
    st.subheader("ICD-10 Code Frequency")
    if not icd_rows:
        st.info("No ICD frequency data available.")
        return

    df = pd.DataFrame(icd_rows)
    if chapters_filter:
        df = df[df["icd_chapter"].isin(chapters_filter)]

    top15 = df.nlargest(15, "total_notes") if len(df) > 15 else df
    top15 = top15.sort_values("total_notes", ascending=True)

    fig = px.bar(
        top15,
        x="total_notes",
        y="icd_code",
        color="icd_chapter",
        orientation="h",
        hover_data=["description", "total_patients", "wow_pct_change"],
        labels={"total_notes": "Note Count", "icd_code": "ICD-10 Code", "icd_chapter": "Chapter"},
        title="Top 15 ICD Codes by Note Count",
        height=500,
    )
    fig.update_layout(yaxis={"categoryorder": "total ascending"})
    st.plotly_chart(fig, use_container_width=True)


def render_medications(med_rows: list[dict]) -> None:
    st.subheader("Medication Prevalence")
    if not med_rows:
        st.info("No medication data available.")
        return
    df = pd.DataFrame(med_rows)
    df["avg_confidence"] = df["avg_confidence"].map(lambda x: f"{x:.1%}")
    st.dataframe(
        df[
            [
                "medication_name",
                "patient_count",
                "note_count",
                "most_common_dosage",
                "most_common_frequency",
                "avg_confidence",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )


def render_live_extraction(min_confidence: float) -> None:
    st.subheader("Live Extraction Demo")
    default_note = (
        "Patient ID: 123e4567-e89b-12d3-a456-426614174000\n"
        "Date: 2024-03-15\n\n"
        "ASSESSMENT:\n"
        "1. Type 2 diabetes mellitus (E11.9) - poorly controlled\n"
        "2. Essential hypertension (I10)\n\n"
        "PLAN:\n"
        "- Metformin 1000mg twice daily by oral route\n"
        "- Lisinopril 10mg once daily\n"
        "- HbA1c blood test ordered (CPT 83036)\n"
    )
    note_text = st.text_area(
        "Paste a clinical note:",
        value=default_note,
        height=220,
    )

    if st.button("Extract Entities", type="primary"):
        with st.spinner("Extracting clinical entities..."):
            result = _api_post("/extract", {"text": note_text})

        if result:
            col_l, col_r = st.columns(2)

            with col_l:
                st.markdown("**ICD Codes**")
                icds = result.get("icd_codes", [])
                if icds:
                    for icd in icds:
                        if icd["confidence"] >= min_confidence:
                            badge = confidence_badge(icd["confidence"])
                            st.markdown(
                                f"{badge} `{icd['code']}` — {icd['description']}",
                                unsafe_allow_html=True,
                            )
                else:
                    st.write("None extracted")

                st.markdown("**Diagnoses**")
                diags = result.get("diagnoses", [])
                if diags:
                    for d in diags:
                        badge = status_badge(d["status"])
                        st.markdown(
                            f"{badge} {d['text']}"
                            + (f" `{d['icd_code']}`" if d.get("icd_code") else ""),
                            unsafe_allow_html=True,
                        )
                else:
                    st.write("None extracted")

            with col_r:
                st.markdown("**Medications**")
                meds = result.get("medications", [])
                if meds:
                    for med in meds:
                        parts = [med["name"]]
                        if med.get("dosage"):
                            parts.append(med["dosage"])
                        if med.get("frequency"):
                            parts.append(med["frequency"])
                        st.markdown(f"💊 {' · '.join(parts)}")
                else:
                    st.write("None extracted")

                st.markdown("**Procedures**")
                procs = result.get("procedures", [])
                if procs:
                    for p in procs:
                        cpt = f" (CPT {p['cpt_code']})" if p.get("cpt_code") else ""
                        st.markdown(f"🔬 {p['name']}{cpt}")
                else:
                    st.write("None extracted")

            with st.expander("Raw extraction JSON"):
                st.json(result)


def render_quality_tab(quality_rows: list[dict]) -> None:
    st.subheader("Extraction Quality Review")
    if not quality_rows:
        st.success("No notes flagged for review.")
        return

    df = pd.DataFrame(quality_rows)
    st.info(f"{len(df)} note(s) flagged for human review (avg confidence < 60%)")
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.download_button(
        label="Download CSV",
        data=df.to_csv(index=False),
        file_name="quality_review.csv",
        mime="text/csv",
    )


def main() -> None:
    st.set_page_config(
        page_title="Clinical NLP Pipeline",
        layout="wide",
        page_icon="🏥",
    )
    st.title("Clinical NLP Pipeline")
    st.caption("AI-powered ICD code and medication extraction from clinical notes")

    # ── Sidebar ──────────────────────────────────────────────────────────────
    with st.sidebar:
        st.header("Filters")
        min_confidence = st.slider("Min Confidence Threshold", 0.5, 1.0, 0.7, 0.05)
        date_range = st.date_input(
            "Date Range",
            value=(date.today() - timedelta(days=30), date.today()),
        )
        days = (date_range[1] - date_range[0]).days if len(date_range) == 2 else 30
        chapter_options = [f"{k}: {v}" for k, v in ICD_CHAPTERS.items()]
        selected_chapters_raw = st.multiselect("ICD Chapters", chapter_options, default=[])
        selected_chapters = [c.split(":")[0] for c in selected_chapters_raw]

    # ── Fetch data ────────────────────────────────────────────────────────────
    icd_rows = _api_get("/icd-frequency", {"limit": 50, "min_confidence": min_confidence, "days": days}) or []
    med_rows = _api_get("/medications", {"limit": 50}) or []
    quality_rows = _api_get("/quality") or []

    # ── Section 1: KPI row ───────────────────────────────────────────────────
    render_kpis(icd_rows, med_rows, quality_rows)
    st.divider()

    # ── Section 2 & 3: Charts & Medications ──────────────────────────────────
    tab_icd, tab_med, tab_extract, tab_quality = st.tabs(
        ["ICD Frequency", "Medications", "Live Extraction", "Quality Review"]
    )

    with tab_icd:
        render_icd_chart(icd_rows, selected_chapters)

    with tab_med:
        render_medications(med_rows)

    with tab_extract:
        render_live_extraction(min_confidence)

    with tab_quality:
        render_quality_tab(quality_rows)


if __name__ == "__main__":
    main()
