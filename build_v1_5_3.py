#!/usr/bin/env python3
"""Build the 20BAR Ozon Monitor v1.5.3 Preview UI & Full Workspace Update.

Reads the verified v1.5.0 update ZIP from commit 06bdc4014f836f13fdad19ff6ce19d1a7b76d698
(or a local --base-zip), preserves every existing v1.5.0 feature, MySQL query,
Windows Credential Manager setup, persistent settings, and updater files, and
upgrades the live Streamlit desktop app to match the approved 20BAR preview UI:
- Exact 9-item deep-navy sidebar navigation matching the preview
- Light-enforced high-contrast design system (immune to dark OS/browser bleed)
- Redesigned Home, Our Monitor, 6 individual Competitor Monitor pages (live MySQL),
  and dedicated Settings page
- Consistent Plotly theme=None + white cards & blue palettes across every chart
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import urllib.request
import zipfile
from pathlib import Path

REPO = "Tim4ik246/20bar-ozon-monitor-updates"
BASE_VERSION = "1.5.0"
BASE_COMMIT = "06bdc4014f836f13fdad19ff6ce19d1a7b76d698"
NEW_VERSION = "1.5.3"
FILES = {
    "app.py",
    "update_utils.py",
    "requirements.txt",
    "Run_20BAR.bat",
    "Update_20BAR.ps1",
}
EXPECTED_BASE_SHA256 = "eeed329e9844d032f776f8c0205ae495391896ebf28f01a0439248515bbe2649"


def get_bytes(url: str) -> bytes:
    request = urllib.request.Request(
        url, headers={"User-Agent": "20BAR-Release-Builder/1.0"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def replace_once(source: str, old: str, new: str, description: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Expected one {description}; found {count}.")
    return source.replace(old, new, 1)


LIGHT_THEME_CONFIG_HELPER = r'''
def ensure_light_theme_config(app_dir: Path) -> None:
    """Ensure Streamlit defaults to the 20BAR light palette even on dark OS themes."""
    config_text = (
        '[theme]\n'
        'base = "light"\n'
        'primaryColor = "#1664FF"\n'
        'backgroundColor = "#F3F6FA"\n'
        'secondaryBackgroundColor = "#FFFFFF"\n'
        'textColor = "#0F1E36"\n'
    )
    try:
        cfg_dir = app_dir / ".streamlit"
        cfg_file = cfg_dir / "config.toml"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        if not cfg_file.exists() or cfg_file.read_text(encoding="utf-8") != config_text:
            cfg_file.write_text(config_text, encoding="utf-8")
    except OSError:
        pass
    try:
        from streamlit import config as st_config  # type: ignore
        for opt, val in (
            ("theme.base", "light"),
            ("theme.primaryColor", "#1664FF"),
            ("theme.backgroundColor", "#F3F6FA"),
            ("theme.secondaryBackgroundColor", "#FFFFFF"),
            ("theme.textColor", "#0F1E36"),
        ):
            st_config.set_option(opt, val)
    except Exception:
        pass


ensure_light_theme_config(Path(__file__).resolve().parent)
'''


UNIFIED_THEME_CSS = r'''st.markdown(
    """
    <style>
      /* 20BAR Unified Design Standard (v1.5.3) - Preview UI + High-Contrast Light & Navy */
      :root,
      .stApp,
      [data-testid="stAppViewContainer"] {
        color-scheme: light !important;
        --primary-color: #1664FF !important;
        --background-color: #F3F6FA !important;
        --secondary-background-color: #FFFFFF !important;
        --text-color: #0F1E36 !important;
      }

      [data-testid="stAppViewContainer"],
      [data-testid="stMain"],
      .main {
        background-color: #F3F6FA !important;
        color: #0F1E36 !important;
      }
      [data-testid="stHeader"] {
        background-color: rgba(243, 246, 250, 0.94) !important;
        color: #0F1E36 !important;
      }
      [data-testid="stHeader"] button,
      [data-testid="stHeader"] svg {
        color: #0F1E36 !important;
        fill: #0F1E36 !important;
      }
      .block-container {
        padding-top: 1.35rem;
        padding-bottom: 2.5rem;
        max-width: 1420px;
      }

      /* Main area & dialog typography */
      [data-testid="stMain"] h1,
      [data-testid="stMain"] h2,
      [data-testid="stMain"] h3,
      [data-testid="stMain"] h4,
      [data-testid="stDialog"] h1,
      [data-testid="stDialog"] h2,
      [data-testid="stDialog"] h3,
      [data-testid="stDialog"] h4 {
        color: #0F1E36 !important;
        letter-spacing: -0.015em;
      }
      [data-testid="stMain"] p,
      [data-testid="stMain"] li,
      [data-testid="stMain"] label,
      [data-testid="stMain"] [data-testid="stMarkdownContainer"],
      [data-testid="stMain"] [data-testid="stWidgetLabel"] *,
      [data-testid="stMain"] [data-testid="stCheckbox"] label *,
      [data-testid="stDialog"] p,
      [data-testid="stDialog"] li,
      [data-testid="stDialog"] label,
      [data-testid="stDialog"] [data-testid="stMarkdownContainer"],
      [data-testid="stDialog"] [data-testid="stWidgetLabel"] * {
        color: #0F1E36 !important;
      }
      [data-testid="stMain"] [data-testid="stCaptionContainer"],
      [data-testid="stMain"] [data-testid="stCaptionContainer"] *,
      [data-testid="stMain"] .stCaption,
      [data-testid="stDialog"] [data-testid="stCaptionContainer"] * {
        color: #475569 !important;
      }
      [data-testid="stMain"] hr {
        border-color: #E2E8F0 !important;
      }

      /* Deep navy sidebar (#0B1D3A) matching preview Sidebar.tsx */
      [data-testid="stSidebar"] {
        background-color: #0B1D3A !important;
        border-right: 1px solid #162E54 !important;
      }
      [data-testid="stSidebar"] > div:first-child {
        background-color: #0B1D3A !important;
      }
      [data-testid="stSidebar"] [data-testid="stSidebarContent"] {
        padding-top: 1rem !important;
      }
      [data-testid="stSidebar"] p,
      [data-testid="stSidebar"] label,
      [data-testid="stSidebar"] li,
      [data-testid="stSidebar"] [data-testid="stWidgetLabel"] *,
      [data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
      [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] * {
        color: #E2E8F0 !important;
      }
      [data-testid="stSidebar"] [data-testid="stCaptionContainer"],
      [data-testid="stSidebar"] [data-testid="stCaptionContainer"] *,
      [data-testid="stSidebar"] .stCaption {
        color: #94A3B8 !important;
      }
      [data-testid="stSidebar"] h1,
      [data-testid="stSidebar"] h2,
      [data-testid="stSidebar"] h3,
      [data-testid="stSidebar"] strong {
        color: #FFFFFF !important;
      }
      [data-testid="stSidebar"] [data-baseweb="select"] > div,
      [data-testid="stSidebar"] [data-baseweb="input"] > div,
      [data-testid="stSidebar"] input {
        background-color: #13294E !important;
        border-color: #243E6B !important;
        color: #FFFFFF !important;
        -webkit-text-fill-color: #FFFFFF !important;
        border-radius: 10px !important;
      }
      [data-testid="stSidebar"] input::placeholder {
        color: #94A3B8 !important;
        -webkit-text-fill-color: #94A3B8 !important;
      }
      [data-testid="stSidebar"] [data-baseweb="select"] span,
      [data-testid="stSidebar"] [data-baseweb="select"] div,
      [data-testid="stSidebar"] [data-baseweb="select"] svg {
        color: #FFFFFF !important;
        fill: #94A3B8 !important;
      }
      [data-testid="stSidebar"] [data-testid="stExpander"] {
        background-color: #102446 !important;
        border: 1px solid #243E6B !important;
        border-radius: 12px !important;
      }
      [data-testid="stSidebar"] [data-testid="stExpander"] summary,
      [data-testid="stSidebar"] [data-testid="stExpander"] summary *,
      [data-testid="stSidebar"] [data-testid="stExpander"] summary svg {
        color: #FFFFFF !important;
        fill: #FFFFFF !important;
      }
      [data-testid="stSidebar"] [data-testid="stForm"] {
        background-color: #0E2244 !important;
        border: 1px solid #243E6B !important;
        border-radius: 10px !important;
        padding: 0.75rem !important;
      }
      [data-testid="stSidebar"] hr {
        border-color: rgba(255, 255, 255, 0.10) !important;
        margin: 0.55rem 0 !important;
      }

      /* Sidebar navigation & footer buttons */
      [data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"],
      [data-testid="stSidebar"] button[data-testid="stBaseButton-secondaryFormSubmit"],
      [data-testid="stSidebar"] button[kind="secondary"],
      [data-testid="stSidebar"] button[kind="secondaryFormSubmit"] {
        background-color: transparent !important;
        border: 1px solid transparent !important;
        color: #CBD5E1 !important;
        border-radius: 11px !important;
        font-weight: 500 !important;
        justify-content: flex-start !important;
        padding-left: 0.8rem !important;
        padding-right: 0.8rem !important;
        min-height: 2.45rem !important;
      }
      [data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"] *,
      [data-testid="stSidebar"] button[data-testid="stBaseButton-secondaryFormSubmit"] *,
      [data-testid="stSidebar"] button[kind="secondary"] *,
      [data-testid="stSidebar"] button[kind="secondaryFormSubmit"] * {
        color: #CBD5E1 !important;
      }
      [data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"]:hover,
      [data-testid="stSidebar"] button[data-testid="stBaseButton-secondaryFormSubmit"]:hover,
      [data-testid="stSidebar"] button[kind="secondary"]:hover,
      [data-testid="stSidebar"] button[kind="secondaryFormSubmit"]:hover {
        background-color: rgba(255, 255, 255, 0.08) !important;
        border-color: rgba(255, 255, 255, 0.12) !important;
        color: #FFFFFF !important;
      }
      [data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"]:hover *,
      [data-testid="stSidebar"] button[kind="secondary"]:hover * {
        color: #FFFFFF !important;
      }
      [data-testid="stSidebar"] button[data-testid="stBaseButton-primary"],
      [data-testid="stSidebar"] button[data-testid="stBaseButton-primaryFormSubmit"],
      [data-testid="stSidebar"] button[kind="primary"],
      [data-testid="stSidebar"] button[kind="primaryFormSubmit"] {
        background-color: #1664FF !important;
        border: 1px solid #1664FF !important;
        color: #FFFFFF !important;
        border-radius: 11px !important;
        font-weight: 600 !important;
        justify-content: flex-start !important;
        padding-left: 0.8rem !important;
        padding-right: 0.8rem !important;
        min-height: 2.45rem !important;
        box-shadow: 0 2px 6px rgba(22, 100, 255, 0.25) !important;
      }
      [data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] *,
      [data-testid="stSidebar"] button[data-testid="stBaseButton-primaryFormSubmit"] *,
      [data-testid="stSidebar"] button[kind="primary"] *,
      [data-testid="stSidebar"] button[kind="primaryFormSubmit"] * {
        color: #FFFFFF !important;
      }
      [data-testid="stSidebar"] button[data-testid="stBaseButton-primary"]:hover,
      [data-testid="stSidebar"] button[kind="primary"]:hover {
        background-color: #2563EB !important;
        border-color: #3B82F6 !important;
      }

      /* Main-area & dialog inputs, selectboxes, expanders, forms */
      [data-testid="stMain"] [data-baseweb="select"] > div,
      [data-testid="stMain"] [data-baseweb="input"] > div,
      [data-testid="stMain"] [data-baseweb="base-input"],
      [data-testid="stMain"] input,
      [data-testid="stMain"] textarea,
      [data-testid="stDialog"] [data-baseweb="select"] > div,
      [data-testid="stDialog"] [data-baseweb="input"] > div,
      [data-testid="stDialog"] [data-baseweb="base-input"],
      [data-testid="stDialog"] input,
      [data-testid="stDialog"] textarea {
        background-color: #FFFFFF !important;
        border-color: #CBD5E1 !important;
        color: #0F1E36 !important;
        -webkit-text-fill-color: #0F1E36 !important;
        border-radius: 10px !important;
      }
      [data-testid="stMain"] input::placeholder,
      [data-testid="stDialog"] input::placeholder {
        color: #94A3B8 !important;
        -webkit-text-fill-color: #94A3B8 !important;
      }
      [data-testid="stMain"] [data-baseweb="select"] span,
      [data-testid="stMain"] [data-baseweb="select"] div,
      [data-testid="stMain"] [data-baseweb="select"] svg,
      [data-testid="stDialog"] [data-baseweb="select"] span,
      [data-testid="stDialog"] [data-baseweb="select"] svg {
        color: #0F1E36 !important;
        fill: #475569 !important;
      }
      [data-testid="stMain"] [data-baseweb="tag"] {
        background-color: #EFF6FF !important;
        border: 1px solid #BFDBFE !important;
        color: #1664FF !important;
        border-radius: 7px !important;
      }
      [data-testid="stMain"] [data-baseweb="tag"] span,
      [data-testid="stMain"] [data-baseweb="tag"] svg {
        color: #1664FF !important;
        fill: #1664FF !important;
      }
      [data-testid="stMain"] [data-testid="stNumberInputStepUp"],
      [data-testid="stMain"] [data-testid="stNumberInputStepDown"] {
        background-color: #F8FAFC !important;
        border-color: #CBD5E1 !important;
        color: #0F1E36 !important;
      }
      [data-testid="stMain"] [data-testid="stNumberInputStepUp"] svg,
      [data-testid="stMain"] [data-testid="stNumberInputStepDown"] svg {
        fill: #0F1E36 !important;
      }

      /* Dropdown menus (portaled outside sidebar/main) */
      [data-baseweb="popover"],
      [data-baseweb="menu"],
      ul[role="listbox"] {
        background-color: #FFFFFF !important;
        color: #0F1E36 !important;
        border: 1px solid #CBD5E1 !important;
        border-radius: 10px !important;
      }
      [data-baseweb="menu"] li,
      [data-baseweb="menu"] [role="option"],
      ul[role="listbox"] li,
      ul[role="listbox"] [role="option"] {
        background-color: #FFFFFF !important;
        color: #0F1E36 !important;
      }
      [data-baseweb="menu"] [role="option"]:hover,
      ul[role="listbox"] [role="option"]:hover,
      [data-baseweb="menu"] [aria-selected="true"],
      ul[role="listbox"] [aria-selected="true"] {
        background-color: #EFF6FF !important;
        color: #1664FF !important;
      }

      /* Cards, metrics, charts, expanders, tables & dialogs */
      [data-testid="stMetric"] {
        background: #FFFFFF !important;
        border: 1px solid #E2E8F0 !important;
        padding: 15px 18px !important;
        border-radius: 14px !important;
        box-shadow: 0 1px 3px rgba(15, 30, 54, 0.04) !important;
      }
      [data-testid="stMetricValue"],
      [data-testid="stMetricValue"] * {
        color: #0F1E36 !important;
        font-variant-numeric: tabular-nums;
      }
      [data-testid="stMetricLabel"],
      [data-testid="stMetricLabel"] * {
        color: #475569 !important;
      }
      [data-testid="stMain"] [data-testid="stVerticalBlockBorderWrapper"] {
        background: #FFFFFF !important;
        border-color: #E2E8F0 !important;
        border-radius: 16px !important;
        box-shadow: 0 1px 3px rgba(15, 30, 54, 0.04) !important;
      }
      [data-testid="stMain"] [data-testid="stPlotlyChart"] {
        background: #FFFFFF !important;
        border: 1px solid #E2E8F0 !important;
        border-radius: 14px !important;
        padding: 10px 12px !important;
        box-shadow: 0 1px 3px rgba(15, 30, 54, 0.04) !important;
      }
      [data-testid="stMain"] [data-testid="stExpander"] {
        background: #FFFFFF !important;
        border: 1px solid #E2E8F0 !important;
        border-radius: 12px !important;
      }
      [data-testid="stMain"] [data-testid="stExpander"] summary,
      [data-testid="stMain"] [data-testid="stExpander"] summary *,
      [data-testid="stMain"] [data-testid="stExpander"] summary svg {
        color: #0F1E36 !important;
        fill: #0F1E36 !important;
      }
      [data-testid="stDialog"] [role="dialog"] {
        background-color: #FFFFFF !important;
        color: #0F1E36 !important;
        border: 1px solid #E2E8F0 !important;
        border-radius: 16px !important;
      }
      [data-testid="stDialog"] button[aria-label="Close"] svg {
        color: #0F1E36 !important;
        fill: #0F1E36 !important;
      }

      /* DataFrames (force light canvas grid variables) */
      div[data-testid="stDataFrame"],
      div[data-testid="stTable"] {
        background: #FFFFFF !important;
        color: #0F1E36 !important;
        border: 1px solid #E2E8F0 !important;
        border-radius: 12px !important;
        color-scheme: light !important;
        --gdg-bg-cell: #FFFFFF;
        --gdg-bg-cell-medium: #F8FAFC;
        --gdg-bg-header: #F1F5F9;
        --gdg-bg-header-has-focus: #E2E8F0;
        --gdg-bg-header-hovered: #E2E8F0;
        --gdg-text-dark: #0F1E36;
        --gdg-text-medium: #334155;
        --gdg-text-light: #475569;
        --gdg-text-header: #0F1E36;
        --gdg-border-color: #E2E8F0;
      }

      /* Alerts (st.info / st.success / st.warning / st.error) */
      [data-testid="stMain"] [data-testid="stAlert"],
      [data-testid="stDialog"] [data-testid="stAlert"] {
        background-color: #EFF6FF !important;
        border: 1px solid #BFDBFE !important;
        border-radius: 12px !important;
      }
      [data-testid="stMain"] [data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]),
      [data-testid="stDialog"] [data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) {
        background-color: #ECFDF5 !important;
        border-color: #A7F3D0 !important;
      }
      [data-testid="stMain"] [data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]),
      [data-testid="stDialog"] [data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]) {
        background-color: #FFFBEB !important;
        border-color: #FDE68A !important;
      }
      [data-testid="stMain"] [data-testid="stAlert"]:has([data-testid="stAlertContentError"]),
      [data-testid="stDialog"] [data-testid="stAlert"]:has([data-testid="stAlertContentError"]) {
        background-color: #FEF2F2 !important;
        border-color: #FECACA !important;
      }
      [data-testid="stMain"] [data-testid="stAlert"] *,
      [data-testid="stDialog"] [data-testid="stAlert"] * {
        color: #0F1E36 !important;
      }
      [data-testid="stSidebar"] [data-testid="stAlert"] {
        background-color: #162E54 !important;
        border: 1px solid #3B82F6 !important;
        border-radius: 10px !important;
      }
      [data-testid="stSidebar"] [data-testid="stAlert"] * {
        color: #FFFFFF !important;
      }

      /* Code blocks & checkboxes */
      [data-testid="stMain"] [data-testid="stCode"],
      [data-testid="stMain"] pre,
      [data-testid="stMain"] code {
        background-color: #F8FAFC !important;
        color: #0F1E36 !important;
        border-color: #E2E8F0 !important;
      }
      [data-testid="stMain"] [data-baseweb="checkbox"] > div:first-child {
        border-color: #94A3B8 !important;
      }

      /* Main-area & dialog buttons */
      [data-testid="stMain"] button[data-testid="stBaseButton-primary"],
      [data-testid="stMain"] button[data-testid="stBaseButton-primaryFormSubmit"],
      [data-testid="stMain"] button[kind="primary"],
      [data-testid="stMain"] button[kind="primaryFormSubmit"],
      [data-testid="stDialog"] button[data-testid="stBaseButton-primary"],
      [data-testid="stDialog"] button[kind="primary"] {
        background-color: #1664FF !important;
        border: 1px solid #1664FF !important;
        color: #FFFFFF !important;
        border-radius: 10px !important;
        font-weight: 600 !important;
      }
      [data-testid="stMain"] button[data-testid="stBaseButton-primary"] *,
      [data-testid="stMain"] button[data-testid="stBaseButton-primaryFormSubmit"] *,
      [data-testid="stMain"] button[kind="primary"] *,
      [data-testid="stMain"] button[kind="primaryFormSubmit"] *,
      [data-testid="stDialog"] button[data-testid="stBaseButton-primary"] *,
      [data-testid="stDialog"] button[kind="primary"] * {
        color: #FFFFFF !important;
      }
      [data-testid="stMain"] button[data-testid="stBaseButton-primary"]:hover,
      [data-testid="stMain"] button[data-testid="stBaseButton-primaryFormSubmit"]:hover,
      [data-testid="stMain"] button[kind="primary"]:hover,
      [data-testid="stMain"] button[kind="primaryFormSubmit"]:hover {
        background-color: #1254D9 !important;
        border-color: #1254D9 !important;
      }

      [data-testid="stMain"] button[data-testid="stBaseButton-secondary"],
      [data-testid="stMain"] button[data-testid="stBaseButton-secondaryFormSubmit"],
      [data-testid="stMain"] button[kind="secondary"],
      [data-testid="stMain"] button[kind="secondaryFormSubmit"],
      [data-testid="stMain"] [data-testid="stDownloadButton"] button,
      [data-testid="stDialog"] button[data-testid="stBaseButton-secondary"],
      [data-testid="stDialog"] button[kind="secondary"],
      [data-testid="stDialog"] [data-testid="stDownloadButton"] button {
        background-color: #FFFFFF !important;
        border: 1px solid #CBD5E1 !important;
        color: #0F1E36 !important;
        border-radius: 10px !important;
        font-weight: 600 !important;
      }
      [data-testid="stMain"] button[data-testid="stBaseButton-secondary"] *,
      [data-testid="stMain"] button[data-testid="stBaseButton-secondaryFormSubmit"] *,
      [data-testid="stMain"] button[kind="secondary"] *,
      [data-testid="stMain"] button[kind="secondaryFormSubmit"] *,
      [data-testid="stMain"] [data-testid="stDownloadButton"] button *,
      [data-testid="stDialog"] button[data-testid="stBaseButton-secondary"] *,
      [data-testid="stDialog"] button[kind="secondary"] *,
      [data-testid="stDialog"] [data-testid="stDownloadButton"] button * {
        color: #0F1E36 !important;
      }
      [data-testid="stMain"] button[data-testid="stBaseButton-secondary"]:hover,
      [data-testid="stMain"] button[data-testid="stBaseButton-secondaryFormSubmit"]:hover,
      [data-testid="stMain"] button[kind="secondary"]:hover,
      [data-testid="stMain"] [data-testid="stDownloadButton"] button:hover,
      [data-testid="stDialog"] button[data-testid="stBaseButton-secondary"]:hover,
      [data-testid="stDialog"] [data-testid="stDownloadButton"] button:hover {
        border-color: #1664FF !important;
        background-color: #EFF6FF !important;
        color: #1664FF !important;
      }
      [data-testid="stMain"] button[data-testid="stBaseButton-secondary"]:hover *,
      [data-testid="stMain"] [data-testid="stDownloadButton"] button:hover * {
        color: #1664FF !important;
      }

      /* Segmented Pill Tabs matching OurMonitorView.tsx */
      [data-baseweb="tab-list"] {
        background: #FFFFFF !important;
        border: 1px solid #E2E8F0 !important;
        border-radius: 12px !important;
        padding: 4px !important;
        gap: 6px !important;
        box-shadow: 0 1px 2px rgba(15, 30, 54, 0.03) !important;
      }
      [data-baseweb="tab"] {
        border-radius: 8px !important;
        padding: 8px 14px !important;
        font-weight: 600 !important;
        background-color: transparent !important;
        color: #475569 !important;
      }
      [data-baseweb="tab"] *,
      [data-baseweb="tab"] p,
      [data-baseweb="tab"] span,
      [data-baseweb="tab"] div {
        color: #475569 !important;
        font-weight: 600 !important;
      }
      [data-baseweb="tab"]:hover {
        background-color: #F1F5F9 !important;
      }
      [data-baseweb="tab"]:hover * {
        color: #0F1E36 !important;
      }
      [aria-selected="true"][data-baseweb="tab"] {
        background-color: #1664FF !important;
        color: #FFFFFF !important;
      }
      [aria-selected="true"][data-baseweb="tab"] *,
      [aria-selected="true"][data-baseweb="tab"] p,
      [aria-selected="true"][data-baseweb="tab"] span,
      [aria-selected="true"][data-baseweb="tab"] div {
        color: #FFFFFF !important;
      }
      [data-baseweb="tab-highlight"],
      [data-baseweb="tab-border"] {
        display: none !important;
      }

      /* Tooltips */
      [data-baseweb="tooltip"],
      [data-baseweb="tooltip"] * {
        background-color: #0B1D3A !important;
        color: #FFFFFF !important;
      }

      /* Preview-matched custom HTML helper classes */
      .sidebar-brand {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 2px 4px 12px 4px;
      }
      .sidebar-brand-icon {
        width: 32px;
        height: 32px;
        border-radius: 8px;
        background: #1664FF;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
      }
      .sidebar-brand-text {
        font-size: 1.25rem;
        font-weight: 700;
        letter-spacing: -0.02em;
        color: #FFFFFF;
      }
      .page-header-title {
        font-size: 1.65rem;
        font-weight: 700;
        color: #0F1E36;
        letter-spacing: -0.02em;
        line-height: 1.2;
        margin: 0;
      }
      .page-header-sub {
        font-size: 0.875rem;
        color: #64748B;
        margin-top: 0.25rem;
      }
      .preview-kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 14px;
        padding: 15px 16px;
        display: flex;
        align-items: center;
        gap: 13px;
        box-shadow: 0 1px 2px rgba(15, 30, 54, 0.03);
        margin-bottom: 6px;
      }
      .preview-kpi-icon {
        width: 42px;
        height: 42px;
        border-radius: 11px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.15rem;
        font-weight: 700;
        flex-shrink: 0;
      }
      .preview-kpi-value {
        font-size: 1.35rem;
        font-weight: 700;
        color: #0F1E36;
        line-height: 1.15;
        font-variant-numeric: tabular-nums;
      }
      .preview-kpi-label {
        font-size: 0.78rem;
        font-weight: 600;
        color: #334155;
        margin-top: 2px;
      }
      .preview-kpi-sub {
        font-size: 0.72rem;
        color: #64748B;
        margin-top: 1px;
      }
      .preview-notice-banner {
        background: #EEF4FC;
        border: 1px solid #DCE7F7;
        border-radius: 12px;
        padding: 10px 14px;
        color: #3B557D;
        font-size: 0.8rem;
        display: flex;
        align-items: center;
        gap: 8px;
        margin-top: 8px;
      }
      .preview-step-card {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 14px;
        height: 100%;
        margin-bottom: 10px;
      }
      .preview-step-num {
        display: inline-flex;
        width: 24px;
        height: 24px;
        border-radius: 6px;
        background: #1664FF;
        color: #FFFFFF;
        font-size: 0.75rem;
        font-weight: 700;
        align-items: center;
        justify-content: center;
        margin-right: 8px;
      }
      .small-muted {font-size: .88rem; color: #475569 !important; opacity: 1;}
    </style>
    """,
    unsafe_allow_html=True,
)'''


SIDEBAR_BRAND_SVG = (
    '<div class="sidebar-brand">'
    '<div class="sidebar-brand-icon">'
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none">'
    '<rect x="3" y="13" width="4" height="7" rx="1" fill="#FFFFFF"/>'
    '<rect x="10" y="9" width="4" height="11" rx="1" fill="#FFFFFF"/>'
    '<rect x="17" y="4" width="4" height="16" rx="1" fill="#93C5FD"/>'
    '</svg>'
    '</div>'
    '<div class="sidebar-brand-text">20BAR</div>'
    '</div>'
)


UI_HELPERS_BLOCK = r'''
def apply_20bar_chart_theme(fig: go.Figure) -> go.Figure:
    """Apply consistent 20BAR light-surface blue-accent chart styling."""
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(color="#0F1E36", size=12),
        legend=dict(
            font=dict(color="#0F1E36", size=12),
            bgcolor="rgba(255,255,255,0)",
        ),
        hoverlabel=dict(
            bgcolor="#0B1D3A",
            bordercolor="#1664FF",
            font=dict(color="#FFFFFF", size=12),
        ),
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor="#CBD5E1",
        tickfont=dict(color="#475569", size=11),
        title_font=dict(color="#0F1E36", size=12),
        rangeselector=dict(
            bgcolor="#F1F5F9",
            activecolor="#1664FF",
            bordercolor="#CBD5E1",
            borderwidth=1,
            font=dict(color="#0F1E36", size=11),
        ),
        rangeslider=dict(
            bgcolor="#F8FAFC",
            bordercolor="#E2E8F0",
        ),
    )
    fig.update_yaxes(
        gridcolor="#E2E8F0",
        zerolinecolor="#CBD5E1",
        tickfont=dict(color="#475569", size=11),
        title_font=dict(color="#0F1E36", size=12),
    )
    return fig


def render_page_header(title: str, subtitle: str) -> None:
    st.markdown(
        f'<div style="margin-bottom: 0.75rem;">'
        f'<h1 class="page-header-title">{html.escape(title)}</h1>'
        f'<div class="page-header-sub">{html.escape(subtitle)}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def render_kpi_card_html(
    container,
    value: str,
    label: str,
    subtitle: str = "",
    icon: str = "📊",
    icon_bg: str = "#EFF6FF",
    icon_fg: str = "#1664FF",
) -> None:
    sub_html = f'<div class="preview-kpi-sub">{html.escape(subtitle)}</div>' if subtitle else ""
    container.markdown(
        f'<div class="preview-kpi-card">'
        f'<div class="preview-kpi-icon" style="background:{icon_bg};color:{icon_fg};">{icon}</div>'
        f'<div style="min-width:0;">'
        f'<div class="preview-kpi-value">{html.escape(value)}</div>'
        f'<div class="preview-kpi-label">{html.escape(label)}</div>'
        f'{sub_html}'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def parse_ozon_sku_input(raw_text: str) -> str:
    candidate = str(raw_text or "").strip()
    digits = "".join(ch for ch in candidate if ch.isdigit())
    return digits[:14] if digits else candidate[:32]


@st.cache_data(ttl=180, show_spinner=False)
def get_competitor_unread_alerts_count(cache_key: str, _engine) -> int:
    """Return real unread alert count from competitor_alerts if that table exists."""
    try:
        cols = load_table_columns(cache_key, _engine, "competitor_alerts")
        if not cols:
            return 0
        if "acknowledged" in cols:
            sql = text("SELECT COUNT(*) AS cnt FROM competitor_alerts WHERE acknowledged = 0")
        elif "is_read" in cols:
            sql = text("SELECT COUNT(*) AS cnt FROM competitor_alerts WHERE is_read = 0")
        else:
            sql = text("SELECT COUNT(*) AS cnt FROM competitor_alerts")
        df = pd.read_sql(sql, _engine)
        return int(df.iloc[0]["cnt"]) if not df.empty else 0
    except SQLAlchemyError:
        return 0
'''


SIDEBAR_NAV_AND_FOOTER_BLOCK = r'''# ----------------------------- Main navigation (v1.5.3 Preview Sidebar) -----------------------------
def go_to_page(page: str) -> None:
    """Button callback: switch the active workspace section."""
    if page in NAV_PAGES:
        st.session_state["nav_page"] = page


def toggle_home_sales_source(source_name: str) -> None:
    """Toggle a sales source from the Home header pills while keeping >= 1 source."""
    current = [
        src for src in (st.session_state.get("sales_source_choice") or ["Озон"])
        if src in ("Озон", "Озон2")
    ]
    if source_name in current:
        if len(current) > 1:
            current = [src for src in current if src != source_name]
    else:
        current.append(source_name)
    st.session_state["sales_source_choice"] = current or ["Озон"]
    persist_dashboard_settings()


def render_main_navigation(cfg: dict[str, str | int], unread_alerts: int = 0) -> None:
    current_page = st.session_state.get("nav_page", "home")
    main_items = (
        ("home", tr("🏠 Главная", "🏠 Home")),
        ("our_monitor", tr("📊 Наш мониторинг", "📊 Our Monitor")),
    )
    competitor_items = (
        ("competitor_overview", tr("🔎 Мониторинг конкурентов", "🔎 Competitor Monitor")),
        ("competitor_products", tr("📦 Товары", "📦 Products")),
        ("competitor_price_history", tr("🕘 История цен", "🕘 Price History")),
        ("competitor_sales_stock", tr("📈 Продажи и остатки", "📈 Sales & Stock")),
        (
            "competitor_alerts",
            tr("🔔 Уведомления", "🔔 Alerts") + (f" · {unread_alerts}" if unread_alerts > 0 else ""),
        ),
        ("competitor_parser", tr("⚙️ Парсер и схема", "⚙️ Parser & Schema")),
    )

    with st.sidebar:
        st.markdown(SIDEBAR_BRAND_HTML, unsafe_allow_html=True)
        for page, label in main_items:
            st.button(
                label,
                key=f"nav_button_{page}",
                type="primary" if current_page == page else "secondary",
                on_click=go_to_page,
                args=(page,),
                width="stretch",
            )
        st.divider()
        for page, label in competitor_items:
            st.button(
                label,
                key=f"nav_button_{page}",
                type="primary" if current_page == page else "secondary",
                on_click=go_to_page,
                args=(page,),
                width="stretch",
            )
        st.divider()
        st.button(
            tr("⚙️ Настройки", "⚙️ Settings"),
            key="nav_button_settings",
            type="primary" if current_page == "settings" else "secondary",
            on_click=go_to_page,
            args=("settings",),
            width="stretch",
        )
        st.divider()
        st.selectbox(
            tr("Язык интерфейса", "Interface language"),
            options=["ru", "en"],
            format_func=lambda value: "Русский" if value == "ru" else "English",
            key="language_choice",
            on_change=persist_language_choice,
            label_visibility="collapsed",
        )
        st.button(
            tr(f"🟢 Подключено к БД · {cfg['database']}", f"🟢 Connected to DB · {cfg['database']}"),
            key="sidebar_db_status_button",
            type="secondary",
            on_click=go_to_page,
            args=("settings",),
            width="stretch",
        )
        if st.button(tr("↻ Обновить данные", "↻ Refresh data"), key="sidebar_refresh_data", type="secondary", width="stretch"):
            st.cache_data.clear()
            st.rerun()
        st.caption(f"20BAR v{APP_VERSION}")
'''


COMPETITOR_MONITOR_PAGES_BLOCK = r'''
# ----------------------------- 6 Competitor Monitor Pages (Live MySQL + Parser Plan) -----------------------------
if nav_page.startswith("competitor_"):
    comp_products = products.drop_duplicates(subset=["internal_id"]).copy()
    comp_stock_num = pd.to_numeric(comp_products["current_stock"], errors="coerce").fillna(0)
    comp_in_stock = int((comp_stock_num > 0).sum())

    try:
        o_sellers_cols = load_table_columns(db_cache_key, engine, "o_sellers_product")
        wblink_cols = load_table_columns(db_cache_key, engine, "WBLink")
        comp_obs_cols = load_table_columns(db_cache_key, engine, "competitor_observations")
        comp_alerts_cols = load_table_columns(db_cache_key, engine, "competitor_alerts")
    except SQLAlchemyError:
        o_sellers_cols = []
        wblink_cols = []
        comp_obs_cols = []
        comp_alerts_cols = []

    if nav_page == "competitor_overview":
        ov_left, ov_right = st.columns([3, 1])
        with ov_left:
            render_page_header(
                tr("Мониторинг конкурентов", "Competitor Monitor"),
                tr(
                    "Отслеживайте предложения, цены и наличие товаров конкурентов на Ozon (реальные данные 20BAR + статус таблиц конкурентов)",
                    "Track competitor offers, prices and availability on Ozon (live 20BAR MySQL data + competitor table readiness)",
                ),
            )
        with ov_right:
            st.caption(tr(f"Обновлено: {datetime.now().strftime('%H:%M')}", f"Last updated: {datetime.now().strftime('%H:%M')}"))
            if st.button(tr("↻ Обновить", "↻ Refresh"), key="comp_overview_refresh", width="stretch"):
                st.cache_data.clear()
                st.rerun()

        # Filter Bar (4 columns matching CompetitorMonitorView.tsx)
        zavod_values = sorted(
            {
                str(z).strip()
                for z in comp_products["zavod"].dropna().tolist()
                if str(z).strip()
            }
        )
        f1, f2, f3, f4 = st.columns([2.2, 1.3, 1.1, 1.0])
        with f1:
            ov_search = st.text_input(
                tr("Поиск товара", "Search product"),
                placeholder=tr("Поиск товара, SKU или завода...", "Search product, SKU or supplier..."),
                key="comp_overview_search",
                label_visibility="collapsed",
            )
        with f2:
            ov_zavod = st.selectbox(
                tr("Поставщик / завод", "Supplier / plant"),
                options=["__all__", *zavod_values],
                format_func=lambda v: tr("Поставщик: Все", "Supplier: All") if v == "__all__" else v,
                key="comp_overview_zavod",
                label_visibility="collapsed",
            )
        with f3:
            ov_stock_filter = st.selectbox(
                tr("Наличие", "Stock"),
                options=["all", "in_stock", "out_of_stock"],
                format_func=lambda v: {
                    "all": tr("Наличие: Все", "Stock: All"),
                    "in_stock": tr("В наличии (>0)", "In stock (>0)"),
                    "out_of_stock": tr("Нет в наличии (≤0)", "Out of stock (≤0)"),
                }[v],
                key="comp_overview_stock",
                label_visibility="collapsed",
            )
        with f4:
            ov_period_days = st.selectbox(
                tr("Период", "Period"),
                options=[7, 14, 30],
                format_func=lambda d: tr(f"Период: {d} дней", f"Period: {d} days"),
                key="comp_overview_period",
                label_visibility="collapsed",
            )

        # 4 KPI Cards with colored icon badges matching CompetitorMonitorView.tsx
        k1, k2, k3, k4 = st.columns(4)
        render_kpi_card_html(
            k1,
            f"{len(comp_products):,}".replace(",", " "),
            tr("Товаров 20BAR в Product", "20BAR products in Product"),
            tr("Всего позиций для сопоставления", "Total catalog rows in MySQL"),
            icon="📦", icon_bg="#EFF6FF", icon_fg="#1664FF",
        )
        render_kpi_card_html(
            k2,
            f"{comp_in_stock:,}".replace(",", " "),
            tr("Товаров в наличии (>0)", "Products in stock (>0)"),
            tr("По текущему остатку 20BAR", "Available in Product.quantity"),
            icon="🛒", icon_bg="#FFF7ED", icon_fg="#EA580C",
        )
        render_kpi_card_html(
            k3,
            tr("Найдена", "Detected") if o_sellers_cols else tr("Не найдена", "Not found"),
            tr("Таблица o_sellers_product", "o_sellers_product table"),
            tr(f"Полей: {len(o_sellers_cols)}" if o_sellers_cols else "Ожидает настройки связей", f"Columns: {len(o_sellers_cols)}" if o_sellers_cols else "Awaiting mapping"),
            icon="🔗", icon_bg="#ECFDF5", icon_fg="#16A34A",
        )
        render_kpi_card_html(
            k4,
            tr("Подключено", "Connected") if comp_obs_cols else tr("Ожидает парсера", "Awaiting parser"),
            tr("Сборщик конкурентов", "Competitor observations"),
            tr("Таблицы competitor_*", "competitor_* tables"),
            icon="📊", icon_bg="#EEF2FF", icon_fg="#4F46E5",
        )

        # Filtered Catalog Table Card
        filtered_comp = comp_products.copy()
        if ov_search.strip():
            q = ov_search.strip().casefold()
            filtered_comp = filtered_comp[
                filtered_comp["internal_id"].astype(str).str.casefold().str.contains(q, na=False)
                | filtered_comp["name"].astype(str).str.casefold().str.contains(q, na=False)
                | filtered_comp["zavod"].astype(str).str.casefold().str.contains(q, na=False)
            ]
        if ov_zavod != "__all__":
            filtered_comp = filtered_comp[filtered_comp["zavod"].astype(str).str.strip() == ov_zavod]
        if ov_stock_filter == "in_stock":
            filtered_comp = filtered_comp[pd.to_numeric(filtered_comp["current_stock"], errors="coerce").fillna(0) > 0]
        elif ov_stock_filter == "out_of_stock":
            filtered_comp = filtered_comp[pd.to_numeric(filtered_comp["current_stock"], errors="coerce").fillna(0) <= 0]

        with st.container(border=True):
            th_left, th_right = st.columns([4, 1])
            with th_left:
                st.subheader(tr("Товары 20BAR для сопоставления с конкурентами", "20BAR catalog ready for competitor matching"))
            with th_right:
                st.button(
                    tr("Смотреть все →", "View all →"),
                    key="comp_overview_view_all",
                    on_click=go_to_page,
                    args=("competitor_products",),
                    width="stretch",
                )
            ov_table = filtered_comp[["internal_id", "name", "zavod", "price", "current_stock", "total_qty"]].copy()
            ov_table = ov_table.rename(columns={
                "internal_id": tr("Наш SKU", "Our SKU"),
                "name": tr("Товар", "Product"),
                "zavod": tr("Поставщик / завод", "Supplier / plant"),
                "price": tr("Цена Product.price, ₽", "Product.price, ₽"),
                "current_stock": tr("Остаток 20BAR", "20BAR Stock"),
                "total_qty": tr("Общий остаток", "Total qty"),
            })
            st.dataframe(ov_table, width="stretch", hide_index=True)

        # Split Product Details & Price History Card
        overview_ids = sorted(filtered_comp["internal_id"].dropna().astype(str).unique().tolist())
        if overview_ids:
            with st.container(border=True):
                sel_sku = st.selectbox(
                    tr("Выбранный товар для детального просмотра и истории цены", "Selected product for detail & price history preview"),
                    options=overview_ids,
                    key="comp_overview_selected_sku",
                )
                sel_row = comp_products[comp_products["internal_id"] == sel_sku].iloc[0]
                det_left, det_right = st.columns([1, 1.45])
                with det_left:
                    st.markdown(f"**{sel_row.get('name') or sel_sku}**")
                    st.caption(f"SKU: {sel_sku} · {sel_row.get('zavod') or '—'}")
                    sel_stock = pd.to_numeric(pd.Series([sel_row.get("current_stock")]), errors="coerce").iloc[0]
                    avail_label = tr("🟢 В наличии", "🟢 In stock") if pd.notna(sel_stock) and sel_stock > 0 else tr("⚪ Нет в наличии", "⚪ Unavailable")
                    d1, d2 = st.columns(2)
                    d1.metric(tr("Базовая Product.price", "Base Product.price"), "—" if pd.isna(sel_row.get("price")) else f"{float(sel_row['price']):,.0f} ₽".replace(",", " "))
                    d2.metric(tr("Остаток 20BAR", "20BAR stock"), "—" if pd.isna(sel_stock) else f"{int(sel_stock)}")
                    st.write(f"**{tr('Наличие в базе:', 'Database availability:')}** {avail_label}")
                    st.write(f"**{tr('Цена конкурента / Ozon Карта:', 'Competitor / Ozon Card price:')}** {tr('Ожидает competitor_observations', 'Awaiting competitor_observations')}")
                    st.write(f"**{tr('Оценка продаж конкурента:', 'Competitor sales estimate:')}** {tr('Неизвестно / не проверено', 'Unknown / not verified')}")
                with det_right:
                    st.markdown(f"**{tr(f'История цены продажи 20BAR (последние {ov_period_days} дн.)', f'20BAR recorded Sale price history (last {ov_period_days} days)')}**")
                    ov_start = today - timedelta(days=int(ov_period_days) - 1)
                    ov_sales = build_daily_series(daily_raw, sel_sku, ov_start, today)
                    ov_price_pts = ov_sales.dropna(subset=["weighted_avg_price"])
                    if ov_price_pts.empty:
                        st.info(tr(
                            f"За последние {ov_period_days} дн. нет записей Sale.price для {sel_sku}. Выбери больший период или открой вкладку «История цен».",
                            f"No Sale.price entries for {sel_sku} in the last {ov_period_days} days. Try a wider period or open Price History.",
                        ))
                    else:
                        overview_price_fig = go.Figure()
                        overview_price_fig.add_trace(go.Scatter(
                            x=ov_price_pts["sale_date"],
                            y=ov_price_pts["weighted_avg_price"],
                            name=tr("Цена продажи (Sale), ₽", "Recorded Sale price, ₽"),
                            mode="lines+markers",
                            line=dict(color="#1664FF", width=3),
                        ))
                        if pd.notna(sel_row.get("price")):
                            overview_price_fig.add_hline(
                                y=float(sel_row["price"]),
                                line_dash="dash",
                                line_color="#60A5FA",
                                annotation_text=tr("Product.price", "Product.price"),
                                annotation_font_color="#0F1E36",
                            )
                        overview_price_fig.update_layout(
                            height=275,
                            template="plotly_white",
                            hovermode="x unified",
                            margin=dict(l=15, r=20, t=25, b=15),
                            xaxis=dict(title=tr("Дата", "Date"), type="date", tickformat="%d.%m"),
                            yaxis=dict(title=tr("Цена, ₽", "Price, ₽")),
                        )
                        apply_20bar_chart_theme(overview_price_fig)
                        st.plotly_chart(overview_price_fig, width="stretch", theme=None, config={"displaylogo": False, "responsive": True, "locale": LANGUAGE})

        st.markdown(
            f'<div class="preview-notice-banner">ℹ️ <span>{html.escape(tr("Только публично наблюдаемые данные. Остатки и оценки продаж конкурентов помечаются честно; каждое наблюдение сохраняет точное время проверки.", "Publicly observable data only. Competitor stock and sales are labeled transparently; every observation stores a last-checked timestamp."))}</span></div>',
            unsafe_allow_html=True,
        )

    elif nav_page == "competitor_products":
        render_page_header(
            tr("Товары и сопоставление SKU", "Products & SKU Matching"),
            tr(
                "Реальные товары 20BAR из Product, структура существующих таблиц связей (o_sellers_product / WBLink) и шаг регистрации ссылок Ozon.",
                "Live 20BAR products from Product, existing link table structure (o_sellers_product / WBLink), and Ozon listing registration preview.",
            ),
        )
        with st.expander(tr("➕ Шаг 1 · Добавить товар конкурента (предварительная проверка ссылки/SKU)", "➕ Step 1 · Register competitor Ozon URL or SKU (preview)")):
            reg_col1, reg_col2, reg_col3 = st.columns([2, 1.2, 1])
            with reg_col1:
                reg_ozon_input = st.text_input(
                    tr("Ссылка на товар Ozon или Ozon SKU", "Ozon product URL or SKU"),
                    placeholder="https://www.ozon.ru/product/1842901122/",
                    key="comp_register_url_input",
                )
            with reg_col2:
                product_codes_list = sorted(comp_products["internal_id"].dropna().astype(str).unique().tolist())
                reg_our_sku = st.selectbox(
                    tr("Наш SKU 20BAR", "Our 20BAR SKU"),
                    options=product_codes_list or ["TY5043"],
                    key="comp_register_our_sku",
                )
            with reg_col3:
                reg_conf = st.selectbox(
                    tr("Уверенность", "Match confidence"),
                    options=[
                        tr("Высокая (95%+)", "High (95%+)"),
                        tr("Средняя (80%)", "Medium (80%)"),
                        tr("Требует проверки", "Needs review"),
                    ],
                    key="comp_register_conf",
                )
            if st.button(tr("Проверить формат привязки", "Validate match preview"), key="comp_register_validate_btn", type="primary"):
                parsed_sku = parse_ozon_sku_input(reg_ozon_input)
                if not parsed_sku:
                    st.warning(tr("Вставьте ссылку Ozon или цифровой SKU.", "Paste an Ozon URL or numeric SKU."))
                else:
                    st.info(tr(
                        f"Распознан Ozon SKU `{parsed_sku}` → наш код `{reg_our_sku}` ({reg_conf}). Сохранение в БД заработает после создания отдельных таблиц `competitor_products` и `competitor_matches` (таблицы v1.5.0 не изменяются).",
                        f"Parsed Ozon SKU `{parsed_sku}` → 20BAR `{reg_our_sku}` ({reg_conf}). Persistent saving activates once isolated `competitor_products` and `competitor_matches` tables are deployed (v1.5.0 tables remain read-only).",
                    ))

        with st.container(border=True):
            comp_search = st.text_input(
                tr("Поиск по коду или названию товара 20BAR", "Search 20BAR SKU or product name"),
                placeholder=tr("Например: TY5043", "e.g. TY5043"),
                key="comp_product_filter",
            )
            view_df = comp_products[["internal_id", "name", "price", "current_stock", "total_qty", "zavod"]].copy()
            if comp_search.strip():
                q = comp_search.strip().casefold()
                mask = (
                    view_df["internal_id"].astype(str).str.casefold().str.contains(q, na=False)
                    | view_df["name"].astype(str).str.casefold().str.contains(q, na=False)
                )
                view_df = view_df[mask]
            view_df = view_df.rename(columns={
                "internal_id": tr("Наш SKU (internal_id)", "Our SKU (internal_id)"),
                "name": tr("Название товара", "Product name"),
                "price": tr("Цена Product.price, ₽", "Product.price, ₽"),
                "current_stock": tr("Остаток 20BAR", "20BAR Stock"),
                "total_qty": tr("Общий остаток", "Total qty"),
                "zavod": tr("Поставщик / завод", "Supplier / plant"),
            })
            st.dataframe(view_df, width="stretch", hide_index=True)

        with st.expander(tr("Структура существующих таблиц связей (o_sellers_product / WBLink)", "Existing link table structure (o_sellers_product / WBLink)")):
            st.markdown("**o_sellers_product**")
            st.code(", ".join(o_sellers_cols) if o_sellers_cols else tr("Таблица не найдена или нет доступа", "Table not found or access denied"))
            st.markdown("**WBLink**")
            st.code(", ".join(wblink_cols) if wblink_cols else tr("Таблица не найдена или нет доступа", "Table not found or access denied"))

    elif nav_page == "competitor_price_history":
        render_page_header(
            tr("История цен и акций", "Price History & Promotions"),
            tr(
                "Реальная история цен продажи (Sale) и базовой цены Product.price по каждому товару; кривые конкурентов добавятся из competitor_observations.",
                "Actual Sale recorded price history and base Product.price per SKU; competitor & Ozon Card series will overlay from competitor_observations.",
            ),
        )
        comp_ids = sorted(comp_products["internal_id"].dropna().astype(str).unique().tolist())
        if not comp_ids:
            st.info(tr("В таблице Product нет товаров.", "No products found in Product."))
        else:
            with st.container(border=True):
                ph1, ph2 = st.columns([2, 1])
                with ph1:
                    typed_comp_sku = st.text_input(
                        tr("Код товара 20BAR", "20BAR Product ID"),
                        value=comp_ids[0],
                        key="comp_price_history_sku",
                    )
                with ph2:
                    show_base_price = st.checkbox(
                        tr("Показать базовую Product.price", "Overlay base Product.price"),
                        value=True,
                        key="comp_price_history_overlay_base",
                    )
                matched_sku = resolve_product_code(typed_comp_sku, comp_ids)
                if matched_sku is None:
                    st.warning(tr("Товар с таким кодом не найден.", "No product with that ID was found."))
                else:
                    sku_sales = build_daily_series(daily_raw, matched_sku, chart_start, today)
                    sku_price_points = sku_sales.dropna(subset=["weighted_avg_price"])
                    sku_row = comp_products[comp_products["internal_id"] == matched_sku].iloc[0]
                    if sku_price_points.empty:
                        st.info(tr(
                            f"Для {matched_sku} за выбранный период нет записей цены продажи в Sale. Текущая базовая цена Product.price: {sku_row.get('price')}.",
                            f"No recorded Sale.price entries for {matched_sku} in this period. Current Product.price: {sku_row.get('price')}.",
                        ))
                    else:
                        comp_price_fig = go.Figure()
                        comp_price_fig.add_trace(go.Scatter(
                            x=sku_price_points["sale_date"],
                            y=sku_price_points["weighted_avg_price"],
                            name=tr("Средняя цена продажи 20BAR (Sale), ₽", "20BAR avg recorded price (Sale), ₽"),
                            mode="lines+markers",
                            line=dict(color="#1664FF", width=3),
                        ))
                        if show_base_price and pd.notna(sku_row.get("price")):
                            comp_price_fig.add_hline(
                                y=float(sku_row["price"]),
                                line_dash="dash",
                                line_color="#60A5FA",
                                annotation_text=tr("Базовая Product.price", "Base Product.price"),
                                annotation_font_color="#0F1E36",
                            )
                        comp_price_fig.update_layout(
                            height=380,
                            template="plotly_white",
                            hovermode="x unified",
                            margin=dict(l=20, r=25, t=30, b=20),
                            xaxis=dict(title=tr("Дата", "Date"), type="date", tickformat="%d.%m.%Y"),
                            yaxis=dict(title=tr("Цена, ₽", "Price, ₽")),
                        )
                        apply_20bar_chart_theme(comp_price_fig)
                        st.plotly_chart(comp_price_fig, width="stretch", theme=None, config={"displaylogo": False, "responsive": True, "locale": LANGUAGE})

                        st.markdown(f"**{tr('Журнал наблюдений цен (Sale)', 'Recorded Price Snapshots (Sale)')}**")
                        log_view = sku_price_points.sort_values("sale_date", ascending=False).copy()
                        log_view["sale_date"] = pd.to_datetime(log_view["sale_date"]).dt.strftime("%d.%m.%Y")
                        log_view["base_price"] = sku_row.get("price")
                        log_view = log_view.rename(columns={
                            "sale_date": tr("Дата", "Date"),
                            "units": tr("Продано 20BAR, шт.", "20BAR units sold"),
                            "weighted_avg_price": tr("Цена продажи Sale, ₽", "Recorded Sale price, ₽"),
                            "base_price": tr("Базовая Product.price, ₽", "Base Product.price, ₽"),
                        })
                        st.dataframe(log_view, width="stretch", hide_index=True)

        st.caption(tr(
            "Кривые цены конкурента, цены по Ozon Карте и акций будут сохраняться в отдельной таблице competitor_observations.",
            "Competitor price, Ozon Card price, and promotion tags will be recorded in the isolated competitor_observations table.",
        ))

    elif nav_page == "competitor_sales_stock":
        render_page_header(
            tr("Продажи и остатки конкурентов", "Competitor Sales & Stock"),
            tr(
                "Точные наблюдения отделены от оценок: если Ozon не раскрывает точный остаток, отображается «Неизвестно», а не вымышленное число.",
                "Confirmed facts are separated from estimates: when Ozon hides exact stock counts, Unknown is displayed instead of an invented figure.",
            ),
        )
        lvl1, lvl2, lvl3 = st.columns(3)
        with lvl1:
            with st.container(border=True):
                st.markdown(f"**{tr('🟢 Уровень 1 · Факты витрины', '🟢 Level 1 · Confirmed Public Signals')}**")
                st.caption(tr(
                    "Цены, цена по Ozon Карте, старая цена, метки акций и статус наличия (в наличии / недоступен).",
                    "Displayed price, Ozon Card price, old price, promotion labels, and binary availability.",
                ))
        with lvl2:
            with st.container(border=True):
                st.markdown(f"**{tr('🔵 Уровень 2 · Наблюдаемые остатки', '🔵 Level 2 · Observed Stock Snapshots')}**")
                st.caption(tr(
                    "Количество сохраняется только если реально видно на странице, с флагом: Точно / Приблизительно / Недоступно.",
                    "Quantity recorded only when genuinely exposed, tagged Exact, Approximate, or Unavailable.",
                ))
        with lvl3:
            with st.container(border=True):
                st.markdown(f"**{tr('🟠 Уровень 3 · Честная оценка продаж', '🟠 Level 3 · Sales (Strict Honesty)')}**")
                st.caption(tr(
                    "Снижение остатка со 100 до 90 не доказывает 10 продаж (возможны резервы или пополнение). Показываем «Неизвестно» до проверки методики.",
                    "A stock drop from 100 to 90 does not prove 10 units sold. Displays Unknown until a verified method applies.",
                ))

        with st.container(border=True):
            comp_ids_ss = sorted(comp_products["internal_id"].dropna().astype(str).unique().tolist())
            if comp_ids_ss:
                typed_ss_sku = st.text_input(
                    tr("Посмотреть реальную историю остатков 20BAR (Product_History)", "Inspect real 20BAR stock history (Product_History)"),
                    value=comp_ids_ss[0],
                    key="comp_stock_history_sku",
                )
                matched_ss = resolve_product_code(typed_ss_sku, comp_ids_ss)
                if matched_ss:
                    ss_hist = load_product_history(db_cache_key, engine, matched_ss, today + timedelta(days=1))
                    ss_daily = build_daily_stock_series(ss_hist, chart_start, today)
                    if ss_hist.empty or ss_daily[["quantity", "total_qty"]].notna().sum().sum() == 0:
                        st.info(tr(f"Нет записей Product_History для {matched_ss}.", f"No Product_History records for {matched_ss}."))
                    else:
                        ss_fig = go.Figure()
                        ss_fig.add_trace(go.Scatter(
                            x=ss_daily["stock_date"], y=ss_daily["quantity"],
                            name=tr("Остаток 20BAR quantity", "20BAR stock quantity"),
                            mode="lines+markers", line=dict(color="#1664FF", width=3),
                        ))
                        ss_fig.add_trace(go.Scatter(
                            x=ss_daily["stock_date"], y=ss_daily["total_qty"],
                            name=tr("Общий остаток total_qty", "Total stock (total_qty)"),
                            mode="lines+markers", line=dict(color="#0EA5E9", width=2.5, dash="dot"),
                        ))
                        ss_fig.update_layout(
                            height=350, template="plotly_white", hovermode="x unified",
                            margin=dict(l=20, r=25, t=25, b=20),
                            xaxis=dict(title=tr("Дата", "Date"), type="date", tickformat="%d.%m.%Y"),
                            yaxis=dict(title=tr("Количество, шт.", "Quantity, units"), rangemode="tozero"),
                        )
                        apply_20bar_chart_theme(ss_fig)
                        st.plotly_chart(ss_fig, width="stretch", theme=None, config={"displaylogo": False, "responsive": True, "locale": LANGUAGE})

        with st.container(border=True):
            st.markdown(f"**{tr('Текущие остатки 20BAR и статус конкурентов', 'Current 20BAR stock & competitor transparency status')}**")
            ss_table = comp_products[["internal_id", "name", "current_stock", "total_qty"]].copy()
            ss_stock_vals = pd.to_numeric(ss_table["current_stock"], errors="coerce").fillna(0)
            ss_table["availability"] = ss_stock_vals.apply(
                lambda x: tr("В наличии", "In stock") if x > 0 else tr("Нет в наличии", "Unavailable")
            )
            ss_table["comp_sales"] = tr("Неизвестно (ожидает парсера)", "Unknown (awaiting collector)")
            ss_table = ss_table.rename(columns={
                "internal_id": tr("Наш SKU", "Our SKU"),
                "name": tr("Товар", "Product"),
                "current_stock": tr("Остаток 20BAR", "20BAR stock"),
                "total_qty": tr("Общий остаток", "Total qty"),
                "availability": tr("Наличие 20BAR", "20BAR availability"),
                "comp_sales": tr("Продажи конкурента", "Competitor sales"),
            })
            st.dataframe(ss_table, width="stretch", hide_index=True)

    elif nav_page == "competitor_alerts":
        render_page_header(
            tr("Уведомления и сигналы", "Competitor Alerts"),
            tr(
                "Настраиваемые уведомления о снижении/росте цен конкурентов, новых акциях, наличии и ошибках сбора.",
                "Configurable alerts for competitor price drops, price rises, new promotions, availability changes, and collector errors.",
            ),
        )
        with st.container(border=True):
            st.markdown(f"**{tr('Пороги уведомлений и фильтр', 'Alert thresholds & filter')}**")
            al1, al2, al3 = st.columns([1, 1, 1.3])
            with al1:
                st.number_input(
                    tr("Порог снижения цены конкурента, %", "Competitor price drop threshold, %"),
                    min_value=1, max_value=80, step=1,
                    key="comp_alert_drop_pct",
                    on_change=persist_dashboard_settings,
                )
            with al2:
                st.number_input(
                    tr("Порог роста цены конкурента, %", "Competitor price rise threshold, %"),
                    min_value=1, max_value=80, step=1,
                    key="comp_alert_rise_pct",
                    on_change=persist_dashboard_settings,
                )
            with al3:
                st.selectbox(
                    tr("Фильтр типа уведомлений", "Alert category filter"),
                    options=["all", "unread", "price", "stock", "error"],
                    format_func=lambda v: {
                        "all": tr("Все уведомления", "All alerts"),
                        "unread": tr("Непрочитанные", "Unread"),
                        "price": tr("Цены и акции", "Prices & promos"),
                        "stock": tr("Наличие и остатки", "Stock & availability"),
                        "error": tr("Ошибки парсера", "Parser errors"),
                    }[v],
                    key="comp_alert_filter_type",
                )

        if comp_alerts_cols:
            try:
                live_alerts = pd.read_sql(text("SELECT * FROM competitor_alerts ORDER BY 1 DESC LIMIT 100"), engine)
                if live_alerts.empty:
                    st.info(tr("Таблица competitor_alerts подключена, активных уведомлений пока нет.", "competitor_alerts is connected; no alerts have been triggered yet."))
                else:
                    st.dataframe(live_alerts, width="stretch", hide_index=True)
            except SQLAlchemyError as exc:
                st.warning(tr(f"Не удалось прочитать competitor_alerts: {exc}", f"Could not read competitor_alerts: {exc}"))
        else:
            st.info(tr(
                "Активных уведомлений пока нет — таблица competitor_alerts и фоновый сборщик ещё не развёрнуты. После запуска здесь будут отображаться изменения цен, акции, смены наличия и ошибки сбора.",
                "No live alerts yet — the competitor_alerts table and background collector are not active yet. Once enabled, price changes, new promotions, availability drops, and parser errors will appear here.",
            ))

    elif nav_page == "competitor_parser":
        render_page_header(
            tr("Архитектура парсера и схема БД (План)", "Parser Engine & Separate DB Schema (Plan)"),
            tr(
                "Концепция будущего сборщика: только разрешённые публичные данные, проверка качества и полная изоляция от таблиц 20BAR.",
                "Blueprint for the future collector: permitted public data only, strict validation, and full isolation from 20BAR operational tables.",
            ),
        )
        with st.container(border=True):
            st.subheader(tr("6 шагов работы парсера (без обхода блокировок)", "6-Step Parser Pipeline (No Anti-Bot Evasion)"))
            steps = [
                (1, tr("Регистрация товара", "Product registration"), tr("Коллега добавляет ссылку на Ozon или Ozon SKU и указывает связь с нашим internal_id и уверенность.", "A colleague enters an Ozon URL or SKU and maps it to our internal_id with match confidence.")),
                (2, tr("Сбор публичных данных", "Collect public data"), tr("Сборщик запрашивает только разрешённую публичную информацию без обхода CAPTCHA и лимитов.", "Collector accesses permitted public information only without bypassing CAPTCHA or rate limits.")),
                (3, tr("Извлечение полей", "Extract fields"), tr("Извлекаются цена, цена Ozon Карты, старая цена, скидка, акции, метка «Хорошая цена» и наличие.", "Extracts price, Ozon Card price, old price, discount, promotions, Good Price tag, and availability.")),
                (4, tr("Проверка качества", "Validation check"), tr("Ошибки или неполные ответы никогда не перезаписывают предыдущую подтверждённую цену.", "Missing fields or failed fetches are logged and never overwrite previously confirmed valid prices.")),
                (5, tr("Историческая запись", "Historical snapshot"), tr("Каждый успешный сбор сохраняется новой строкой с отметкой времени в отдельные таблицы competitor_*.", "Every valid check is saved as a timestamped row inside isolated competitor_* tables.")),
                (6, tr("Сравнение и сигналы", "Monitor & alerts"), tr("Мониторинг рассчитывает изменения, отображает графики и отправляет уведомления коллегам.", "Monitor computes price/stock deltas, renders historical charts, and triggers colleague alerts.")),
            ]
            row1 = st.columns(3)
            row2 = st.columns(3)
            for col, (num, title, desc) in zip(row1 + row2, steps):
                col.markdown(
                    f'<div class="preview-step-card">'
                    f'<div style="display:flex;align-items:center;margin-bottom:6px;">'
                    f'<span class="preview-step-num">{num}</span>'
                    f'<strong style="color:#0F1E36;font-size:0.88rem;">{html.escape(title)}</strong>'
                    f'</div>'
                    f'<div style="color:#475569;font-size:0.78rem;line-height:1.45;">{html.escape(desc)}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

        p_left, p_right = st.columns([1, 1.35])
        with p_left:
            with st.container(border=True):
                st.subheader(tr("Целевые интервалы сбора", "Proposed Collection Intervals"))
                intervals_df = pd.DataFrame([
                    (tr("Текущая цена", "Price"), tr("Каждые 1–3 часа", "Every 1–3 hours")),
                    (tr("Цена по Ozon Карте", "Ozon Card price"), tr("Каждые 1–3 часа", "Every 1–3 hours")),
                    (tr("Акции и метки", "Promotions"), tr("Каждые 1–3 часа", "Every 1–3 hours")),
                    (tr("Наличие товара", "Availability"), tr("Каждые 1–3 часа", "Every 1–3 hours")),
                    (tr("Количество остатка", "Stock quantity"), tr("Когда доступно легально", "When legitimately exposed")),
                    (tr("Исторические отчёты", "Historical reports"), tr("1 раз в день", "Once per day")),
                ], columns=[tr("Поле", "Signal"), tr("Целевая частота", "Target interval")])
                st.dataframe(intervals_df, width="stretch", hide_index=True)
        with p_right:
            with st.container(border=True):
                st.subheader(tr("Изолированные таблицы БД", "Proposed Separate Tables"))
                proposed_tables_df = pd.DataFrame([
                    ("competitor_products", tr("Отслеживаемые ссылки и Ozon SKU", "Tracked competitor URLs & Ozon SKUs")),
                    ("competitor_matches", tr("Связи с Product.internal_id и уверенность", "Links to Product.internal_id & match confidence")),
                    ("competitor_observations", tr("История цен, Ozon Карты, акций и наличия", "Timestamped price, Ozon Card, promo & availability")),
                    ("competitor_stock_history", tr("Наблюдаемые остатки и надёжность", "Stock snapshots & reliability flags")),
                    ("competitor_sales_estimates", tr("Оценки продаж и методика (Уровень 3)", "Sales estimates & method (Level 3)")),
                    ("competitor_parser_logs", tr("Ошибки и журнал сборов", "Errors and collection history")),
                    ("competitor_alerts", tr("Сформированные уведомления", "Generated alerts")),
                    ("competitor_settings", tr("Интервалы (1–3 ч) и пороги", "Polling intervals (1–3h) & thresholds")),
                ], columns=[tr("Таблица", "Table"), tr("Назначение", "Purpose")])
                st.dataframe(proposed_tables_df, width="stretch", hide_index=True)

        st.info(tr(
            "Предлагаемый первый практический шаг: исследовать одну карточку конкурента на Ozon поле за полем, подтвердить допустимый способ получения данных и протестировать прототип на 1–5 товарах перед масштабированием.",
            "Recommended first practical task: audit one competitor Ozon product field by field, verify permitted access limits, and test a prototype on 1–5 products before scaling.",
        ))

    st.stop()
'''


SETTINGS_PAGE_BLOCK = r'''
if nav_page == "settings":
    render_page_header(
        tr("Настройки", "Settings"),
        tr(
            f"Подключение к базе 20BAR, источники продаж, обновления приложения v{APP_VERSION} и параметры мониторинга конкурентов.",
            f"20BAR database connection, sales sources, v{APP_VERSION} app updates, and Competitor Monitor thresholds.",
        ),
    )
    set_left, set_right = st.columns(2)
    with set_left:
        with st.container(border=True):
            st.subheader(tr("Подключение к MySQL и источники", "MySQL Connection & Sources"))
            st.caption(tr(
                "Все настройки подключения, Windows Credential Manager и источники v1.5.0 полностью сохранены.",
                "All v1.5.0 MySQL connection controls, Windows Credential Manager storage, and sales source rules are preserved.",
            ))
            st.markdown(
                f'<div style="background:#F8FAFC;border:1px solid #E2E8F0;border-radius:12px;padding:12px 14px;font-size:0.84rem;margin-bottom:12px;">'
                f'<div><strong>{html.escape(tr("База данных:", "Database:"))}</strong> {html.escape(str(cfg["database"]))}</div>'
                f'<div><strong>{html.escape(tr("Хост:", "Host:"))}</strong> {html.escape(str(cfg["host"]))}:{int(cfg["port"])}</div>'
                f'<div><strong>{html.escape(tr("Пользователь:", "Username:"))}</strong> {html.escape(str(cfg["username"]))}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
            btn_c1, btn_c2 = st.columns(2)
            with btn_c1:
                if st.button(tr("⚙️ Изменить подключение", "⚙️ Change connection"), key="settings_change_connection_btn", type="primary", width="stretch"):
                    st.session_state["show_db_setup"] = True
                    st.rerun()
            with btn_c2:
                if st.button(tr("🔌 Проверить подключение", "🔌 Test connection"), key="settings_test_connection_btn", width="stretch"):
                    try:
                        with engine.connect() as conn:
                            conn.execute(text("SELECT 1"))
                        st.success(tr("Подключение к MySQL работает (SELECT 1 OK)", "MySQL connection is working (SELECT 1 OK)"))
                    except SQLAlchemyError as exc:
                        st.error(tr(f"Не удалось подключиться: {exc}", f"Connection failed: {exc}"))

            st.divider()
            source_col, source_reset_col = st.columns([3, 1])
            with source_col:
                st.multiselect(
                    tr("Источник продаж (client_from)", "Sales source (client_from)"),
                    options=["Озон", "Озон2"],
                    format_func=lambda value: tr(value, "Ozon" if value == "Озон" else "Ozon 2"),
                    help=tr(
                        "По умолчанию учитывается только client_from = 'Озон'. Добавляй 'Озон2' только если Алексей подтвердит, что это тоже продажи Ozon.",
                        "By default, only client_from = 'Озон' is included. Add 'Озон2' only if Alexey confirms it is also Ozon sales.",
                    ),
                    key="sales_source_choice",
                    on_change=persist_dashboard_settings,
                )
            with source_reset_col:
                st.button(
                    tr("Сброс", "Reset"),
                    key="reset_sales_source_button",
                    help=tr("Вернуть источник продаж по умолчанию: только Ozon.", "Restore the default source: Ozon only."),
                    on_click=reset_sales_source_settings,
                    width="stretch",
                )
            if not st.session_state.get("sales_source_choice"):
                st.warning(tr(
                    "Выбери хотя бы один источник продаж. Для анализа только Ozon оставь «Озон».",
                    "Select at least one sales source. To analyse Ozon only, keep Ozon selected.",
                ))

    with set_right:
        with st.container(border=True):
            st.subheader(tr("Параметры мониторинга конкурентов", "Competitor Monitor Settings"))
            st.caption(tr(
                "Интервалы сбора и пороги уведомлений сохраняются в профиле пользователя Windows.",
                "Tracking intervals and alert thresholds are saved to your Windows user profile.",
            ))
            cs1, cs2 = st.columns(2)
            with cs1:
                st.selectbox(
                    tr("Интервал проверки цен", "Price & availability interval"),
                    options=["1h", "2h", "3h"],
                    format_func=lambda v: {
                        "1h": tr("Каждый 1 час", "Every 1 hour"),
                        "2h": tr("Каждые 2 часа", "Every 2 hours"),
                        "3h": tr("Каждые 3 часа", "Every 3 hours"),
                    }[v],
                    key="comp_poll_interval",
                    on_change=persist_dashboard_settings,
                )
                st.number_input(
                    tr("Порог снижения цены (%)", "Price drop alert threshold (%)"),
                    min_value=1, max_value=80, step=1,
                    key="comp_alert_drop_pct",
                    on_change=persist_dashboard_settings,
                )
            with cs2:
                st.text_input(
                    tr("Время ежедневного отчёта", "Daily historical report"),
                    key="comp_daily_report_time",
                    on_change=persist_dashboard_settings,
                )
                st.number_input(
                    tr("Порог роста цены (%)", "Price rise alert threshold (%)"),
                    min_value=1, max_value=80, step=1,
                    key="comp_alert_rise_pct",
                    on_change=persist_dashboard_settings,
                )
            if st.button(tr("Сохранить параметры конкурентов", "Save competitor preferences"), key="settings_save_comp_prefs", type="primary"):
                persist_dashboard_settings()
                st.success(tr("Настройки мониторинга конкурентов сохранены.", "Competitor preferences saved."))

        with st.container(border=True):
            render_update_controls(in_sidebar=False)

    st.stop()
'''


def patch_v1_5_3(app: str) -> str:
    app = replace_once(
        app,
        "import json\n",
        "import html\nimport json\n",
        "import html insertion",
    )

    app = replace_once(
        app,
        f'APP_VERSION = "{BASE_VERSION}"',
        f'APP_VERSION = "{NEW_VERSION}"',
        "APP_VERSION declaration",
    )

    # Extend DASHBOARD_SETTING_DEFAULTS & persistence cleanly with Competitor preferences
    app = replace_once(
        app,
        '    "pricing_product_search": "",\n}',
        '    "pricing_product_search": "",\n'
        '    "comp_poll_interval": "2h",\n'
        '    "comp_alert_drop_pct": 10,\n'
        '    "comp_alert_rise_pct": 15,\n'
        '    "comp_daily_report_time": "09:00",\n'
        '}',
        "extend DASHBOARD_SETTING_DEFAULTS",
    )
    app = replace_once(
        app,
        '        ("setting_low_stock_days_to_exclude", 1, 30),\n    ):',
        '        ("setting_low_stock_days_to_exclude", 1, 30),\n'
        '        ("comp_alert_drop_pct", 1, 80),\n'
        '        ("comp_alert_rise_pct", 1, 80),\n    ):',
        "extend numeric setting loader",
    )
    app = replace_once(
        app,
        '    for key in ("detail_product_search", "pricing_product_search"):\n        value = loaded.get(key, result[key])',
        '    poll_val = loaded.get("comp_poll_interval", result["comp_poll_interval"])\n'
        '    if poll_val in ("1h", "2h", "3h"):\n'
        '        result["comp_poll_interval"] = poll_val\n'
        '    time_val = loaded.get("comp_daily_report_time", result["comp_daily_report_time"])\n'
        '    if isinstance(time_val, str) and time_val.strip():\n'
        '        result["comp_daily_report_time"] = time_val.strip()[:10]\n'
        '    for key in ("detail_product_search", "pricing_product_search"):\n        value = loaded.get(key, result[key])',
        "extend string setting loader",
    )

    # 1) Force light theme configuration before st.set_page_config
    app = replace_once(
        app,
        "# ----------------------------- Page setup -----------------------------",
        LIGHT_THEME_CONFIG_HELPER + "\n# ----------------------------- Page setup -----------------------------",
        "light theme config helper",
    )

    # 2) Expand NAV_PAGES to the 9-item preview architecture
    app = replace_once(
        app,
        'NAV_PAGES = ("home", "our_monitor", "competitor_monitor")',
        'NAV_PAGES = (\n'
        '    "home",\n'
        '    "our_monitor",\n'
        '    "competitor_overview",\n'
        '    "competitor_products",\n'
        '    "competitor_price_history",\n'
        '    "competitor_sales_stock",\n'
        '    "competitor_alerts",\n'
        '    "competitor_parser",\n'
        '    "settings",\n'
        ')',
        "9-page NAV_PAGES declaration",
    )

    # 3) Upgrade CSS to the 20BAR v1.5.3 Preview UI + High-Contrast Light/Navy Standard
    old_css = '''st.markdown(
    """
    <style>
      .block-container {padding-top: 1.4rem; padding-bottom: 2rem;}
      [data-testid="stMetric"] {background: rgba(128,128,128,.07); padding: 14px 16px; border-radius: 12px;}
      div[data-testid="stDataFrame"] {border: 1px solid rgba(128,128,128,.2); border-radius: 10px;}
      .small-muted {font-size: .88rem; opacity: .75;}
    </style>
    """,
    unsafe_allow_html=True,
)'''
    app = replace_once(app, old_css, UNIFIED_THEME_CSS, "global CSS theme block")

    # 4) Replace top language selectbox & giant global banner (moved into preview sidebar footer + per-page headers)
    old_lang_and_banner = '''# Language selector is available even before the first database connection.
st.sidebar.selectbox(
    tr("Язык интерфейса", "Interface language"),
    options=["ru", "en"],
    format_func=lambda value: "Русский" if value == "ru" else "English",
    key="language_choice",
    on_change=persist_language_choice,
)
LANGUAGE = st.session_state.get("language_choice", "ru")

APP_VERSION = "1.5.3"
APP_DIR = Path(__file__).resolve().parent

st.title("📊 20BAR · " + tr("Бизнес-панель", "Business Dashboard"))
st.caption(tr(
    f"Продажи Ozon · остатки товаров · недельная динамика · ценовые рекомендации · Версия {APP_VERSION}",
    f"Ozon sales · product stock · weekly performance · pricing insights · Version {APP_VERSION}",
))'''
    new_lang_and_banner = f'''LANGUAGE = st.session_state.get("language_choice", "ru")
APP_VERSION = "{NEW_VERSION}"
APP_DIR = Path(__file__).resolve().parent
SIDEBAR_BRAND_HTML = {SIDEBAR_BRAND_SVG!r}'''
    app = replace_once(app, old_lang_and_banner, new_lang_and_banner, "replace old top banner with clean page header system")

    # 5) Support both pre-login sidebar expander and Settings card inside render_update_controls
    old_render_updates = '''def render_update_controls() -> None:
    """Optional update check and one-click update install in the sidebar."""
    with st.sidebar.expander(tr(f"🔄 Обновления приложения · v{APP_VERSION}", f"🔄 App updates · v{APP_VERSION}"), expanded=False):'''
    new_render_updates = '''def render_update_controls(in_sidebar: bool = False) -> None:
    """App update check and one-click installer (shown in Settings or pre-login sidebar)."""
    if in_sidebar:
        container = st.sidebar.expander(tr(f"🔄 Обновления приложения · v{APP_VERSION}", f"🔄 App updates · v{APP_VERSION}"), expanded=False)
    else:
        st.subheader(tr(f"🔄 Обновления приложения · v{APP_VERSION}", f"🔄 App updates · v{APP_VERSION}"))
        container = st.container()
    with container:'''
    app = replace_once(app, old_render_updates, new_render_updates, "render_update_controls container parameter")

    # 6) Wrap connection setup form cleanly inside a white bordered container + preview header
    old_conn_start = '''def render_connection_setup(existing: dict[str, str | int] | None = None) -> None:
    """First-run and edit form. Credentials are tested before being saved."""
    st.header(tr("🔐 Подключение к базе данных", "🔐 Database connection"))'''
    new_conn_start = '''def render_connection_setup(existing: dict[str, str | int] | None = None) -> None:
    """First-run and edit form. Credentials are tested before being saved."""
    render_page_header(
        tr("🔐 20BAR · Подключение к базе данных", "🔐 20BAR · Database connection"),
        tr(
            "Безопасное подключение к MySQL. Пароль хранится в Диспетчере учётных данных Windows.",
            "Secure MySQL connection. Credentials are stored in Windows Credential Manager.",
        ),
    )
    with st.container(border=True):
        _render_connection_setup_inner(existing)


def _render_connection_setup_inner(existing: dict[str, str | int] | None = None) -> None:'''
    app = replace_once(app, old_conn_start, new_conn_start, "connection setup card wrapper")

    # 7) Insert UI & chart helpers right before load_table_columns
    app = replace_once(
        app,
        "@st.cache_data(ttl=300, show_spinner=False)\ndef load_table_columns(",
        UI_HELPERS_BLOCK + "\n\n@st.cache_data(ttl=300, show_spinner=False)\ndef load_table_columns(",
        "UI & chart helpers insertion",
    )

    # 8) Pre-login sidebar (Brand + Language + Updates)
    old_prelogin_check = '''if force_setup or not saved_cfg or not saved_password:
    render_connection_setup(saved_cfg)
    st.stop()'''
    new_prelogin_check = '''if force_setup or not saved_cfg or not saved_password:
    with st.sidebar:
        st.markdown(SIDEBAR_BRAND_HTML, unsafe_allow_html=True)
        st.selectbox(
            tr("Язык интерфейса", "Interface language"),
            options=["ru", "en"],
            format_func=lambda value: "Русский" if value == "ru" else "English",
            key="language_choice",
            on_change=persist_language_choice,
        )
    render_update_controls(in_sidebar=True)
    render_connection_setup(saved_cfg)
    st.stop()'''
    app = replace_once(app, old_prelogin_check, new_prelogin_check, "pre-login sidebar controls")

    # 9) Replace old Sidebar controls + Horizontal Nav + Placeholder block with the Preview 9-Item Sidebar
    old_sidebar_and_top_nav = '''# ----------------------------- Sidebar controls -----------------------------
st.sidebar.header(tr("Настройки", "Settings"))
st.sidebar.caption(tr(f"База: {cfg['database']} · пользователь: {cfg['username']}", f"Database: {cfg['database']} · user: {cfg['username']}"))

with st.sidebar:
    if st.button(tr("⚙️ Изменить подключение", "⚙️ Change connection"), width="stretch"):
        st.session_state["show_db_setup"] = True
        st.rerun()
    if st.button(tr("🔌 Проверить подключение", "🔌 Test connection"), width="stretch"):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            st.success(tr("Подключение к MySQL работает", "MySQL connection is working"))
        except SQLAlchemyError as exc:
            st.error(tr(f"Не удалось подключиться: {exc}", f"Connection failed: {exc}"))

    source_col, source_reset_col = st.columns([3, 1])
    with source_col:
        channel_choice = st.multiselect(
            tr("Источник продаж", "Sales source"),
            options=["Озон", "Озон2"],
            format_func=lambda value: tr(value, "Ozon" if value == "Озон" else "Ozon2"),
            help=tr(
                "По умолчанию учитывается только client_from = 'Озон'. Добавляй 'Озон2' только если Алексей подтвердит, что это тоже продажи Ozon.",
                "By default, only client_from = 'Озон' is included. Add 'Озон2' only if Alexey confirms it is also Ozon sales.",
            ),
            key="sales_source_choice",
            on_change=persist_dashboard_settings,
        )
    with source_reset_col:
        st.button(
            tr("Сброс", "Reset"),
            key="reset_sales_source_button",
            help=tr("Вернуть источник продаж по умолчанию: только Ozon.", "Restore the default source: Ozon only."),
            on_click=reset_sales_source_settings,
            width="stretch",
        )
    refresh = st.button(tr("↻ Обновить данные", "↻ Refresh data"), type="primary", width="stretch")

render_update_controls()

if refresh:
    # Refresh the data cache only; never reset user preferences here.
    st.cache_data.clear()
    st.rerun()

if not channel_choice:
    st.warning(tr("Выбери хотя бы один источник продаж. Для анализа только Ozon оставь «Озон». ", "Select at least one sales source. To analyse Ozon only, keep Ozon selected."))
    st.stop()

# ----------------------------- Main navigation (v1.5.0) -----------------------------
def go_to_page(page: str) -> None:
    """Button callback: switch the main section (runs before the page redraws)."""
    if page in NAV_PAGES:
        st.session_state["nav_page"] = page


def render_main_navigation() -> None:
    current_page = st.session_state.get("nav_page", "home")
    items = (
        ("home", tr("🏠 Главная", "🏠 Home")),
        ("our_monitor", tr("📉 Наш мониторинг", "📉 Our Monitor")),
        ("competitor_monitor", tr("🔎 Мониторинг конкурентов", "🔎 Competitor Monitor")),
    )
    for column, (page, label) in zip(st.columns(len(items)), items):
        with column:
            st.button(
                label,
                key=f"nav_button_{page}",
                type="primary" if current_page == page else "secondary",
                on_click=go_to_page,
                args=(page,),
                width="stretch",
            )
    st.divider()


render_main_navigation()
nav_page = st.session_state["nav_page"]

if nav_page == "competitor_monitor":
    st.subheader(tr("🔎 Мониторинг конкурентов", "🔎 Competitor Monitor"))
    st.info(tr(
        "Раздел в разработке. Он будет работать отдельно от раздела «Наш мониторинг»: свои страницы, свои данные и свои расчёты. Данные конкурентов пока не собираются.",
        "This section is under development. It will work separately from Our Monitor, with its own pages, data and calculations. No competitor data is being collected yet.",
    ))
    st.caption(tr(
        "Раздел «Наш мониторинг» не затронут и работает как раньше.",
        "Our Monitor is unchanged and works as before.",
    ))
    st.stop()'''

    new_sidebar_and_state = SIDEBAR_NAV_AND_FOOTER_BLOCK + r'''
db_cache_key = f"{cfg['host']}:{cfg['port']}/{cfg['database']}:{cfg['username']}"
unread_alerts_count = get_competitor_unread_alerts_count(db_cache_key, engine)
render_main_navigation(cfg, unread_alerts_count)
nav_page = st.session_state["nav_page"]

channel_choice = [
    src for src in (st.session_state.get("sales_source_choice") or [])
    if src in ("Озон", "Озон2")
]
if not channel_choice and nav_page != "settings":
    channel_choice = ["Озон"]
    st.session_state["sales_source_choice"] = ["Озон"]
    persist_dashboard_settings()
'''
    app = replace_once(app, old_sidebar_and_top_nav, new_sidebar_and_state, "replace sidebar & top navigation with preview 9-item sidebar")

    app = replace_once(
        app,
        '        daily_raw = load_daily_sales(db_cache_key, engine, query_start, query_end_exclusive, tuple(channel_choice))',
        '        fetch_sources = tuple(channel_choice) if channel_choice else ("Озон",)\n'
        '        daily_raw = load_daily_sales(db_cache_key, engine, query_start, query_end_exclusive, fetch_sources)',
        "safe fetch_sources tuple",
    )

    # 10) Upgrade Home Page layout to mirror HomeView.tsx
    old_home_header = '''if nav_page == "home":
    st.title(tr("Добро пожаловать в 20BAR 👋", "Welcome to 20BAR 👋"))
    st.markdown(tr(
        "**20BAR — компания по продаже автозапчастей.** Эта панель объединяет показатели продаж на маркетплейсах, наличие товаров, историю остатков и ценовые сигналы, начиная с Ozon.",
        "**20BAR is an automotive-parts business.** This dashboard brings together marketplace sales performance, product availability, stock history and pricing signals, starting with Ozon.",
    ))
    st.caption(tr(
        f"Показатели ниже загружаются из подключённой базы MySQL. Выбранный источник продаж: {', '.join(display_sales_source(source) for source in channel_choice)}.",
        f"The figures below come from your connected MySQL database. Sales source selected in the sidebar: {', '.join(display_sales_source(source) for source in channel_choice)}.",
    ))'''

    new_home_header = '''if nav_page == "home":
    hdr_left, hdr_src1, hdr_src2, hdr_ref = st.columns([3.2, 0.85, 0.9, 1.05])
    with hdr_left:
        render_page_header(
            tr("Добро пожаловать в 20BAR", "Welcome to 20BAR"),
            tr(
                f"Продажи автозапчастей · наличие товаров · история остатков и мониторинг конкурентов · Источники: {', '.join(display_sales_source(s) for s in channel_choice)}",
                f"Automotive-parts performance · stock history · pricing signals and Ozon tracking · Sources: {', '.join(display_sales_source(s) for s in channel_choice)}",
            ),
        )
    with hdr_src1:
        st.button(
            tr("Озон", "Ozon"),
            key="home_toggle_ozon",
            type="primary" if "Озон" in channel_choice else "secondary",
            on_click=toggle_home_sales_source,
            args=("Озон",),
            width="stretch",
        )
    with hdr_src2:
        st.button(
            tr("Озон 2", "Ozon 2"),
            key="home_toggle_ozon2",
            type="primary" if "Озон2" in channel_choice else "secondary",
            on_click=toggle_home_sales_source,
            args=("Озон2",),
            width="stretch",
        )
    with hdr_ref:
        if st.button(tr("↻ Обновить", "↻ Refresh"), key="home_header_refresh", width="stretch"):
            st.cache_data.clear()
            st.rerun()

    entry_left, entry_right = st.columns(2)
    with entry_left:
        with st.container(border=True):
            st.markdown(f"**📊 {tr('Наш мониторинг', 'Our Monitor')}**")
            st.write(tr(
                "Детальный мониторинг падения продаж и остатков, недельные продажи Ozon и осторожные рекомендации по цене. Цены не меняются автоматически.",
                "Detailed monitoring of falling sales and stock history, weekly Ozon sales, and cautious price recommendations. Prices are never changed automatically.",
            ))
            c_l1, c_l2 = st.columns([1.2, 1.4])
            c_l1.caption(tr("3 раздела · MySQL только чтение", "3 tabs · MySQL read-only"))
            with c_l2:
                st.button(
                    tr("Открыть «Наш мониторинг» →", "Open Our Monitor →"),
                    key="home_open_our_monitor",
                    on_click=go_to_page,
                    args=("our_monitor",),
                    type="primary",
                    width="stretch",
                )
    with entry_right:
        with st.container(border=True):
            st.markdown(f"**🔎 {tr('Мониторинг конкурентов', 'Competitor Monitor')}**")
            st.write(tr(
                "Отслеживание товаров из базы Product, истории цен и остатков, порогов уведомлений и архитектуры парсера Ozon.",
                "Track products from Product, price/stock history, alert thresholds, and the upcoming Ozon collector architecture.",
            ))
            c_r1, c_r2 = st.columns([1.2, 1.4])
            c_r1.caption(tr("6 разделов · Данные БД + План", "6 sections · Live DB + Plan"))
            with c_r2:
                st.button(
                    tr("Открыть «Мониторинг конкурентов» →", "Open Competitor Monitor →"),
                    key="home_open_competitor_monitor",
                    on_click=go_to_page,
                    args=("competitor_overview",),
                    width="stretch",
                )'''
    app = replace_once(app, old_home_header, new_home_header, "Home header & workspace cards")

    old_home_bottom = '''    def render_home_metric(container, key: str, label: str, value: str, help_text: str | None = None) -> None:
        container.metric(label, value, help=help_text)
        if container.button(tr("Подробнее ↗", "View details ↗"), key=f"home_metric_detail_{key}", width="stretch"):
            show_home_metric_detail(key)

    st.subheader(tr("Сводка за сегодня", "Today's snapshot"))
    k1, k2, k3, k4, k5 = st.columns(5)
    render_home_metric(k1, "today_units", tr(f"Продано {source_label} сегодня, шт.", f"{source_label} units sold today"), f"{today_units:,}".replace(",", " "))
    render_home_metric(k2, "today_turnover", tr("Сумма продаж по данным базы", "Recorded sales value"), f"{today_turnover:,.0f} ₽".replace(",", " "))
    render_home_metric(k3, "today_products", tr("Товаров продано сегодня", "Products sold today"), f"{today_products:,}".replace(",", " "))
    render_home_metric(k4, "in_stock", tr("Товаров в наличии", "Products in stock"), f"{products_in_stock:,}".replace(",", " "))
    render_home_metric(k5, "stock_units", tr("Всего единиц на остатках", "Total stock units"), f"{total_stock_units:,}".replace(",", " "))
    st.caption(tr(
        "Нажми «Подробнее» под показателем, чтобы увидеть товары и исходные значения. Сумма продаж — это SUM(Sale.price × Sale.quantity), а не выплата Ozon и не чистая прибыль. Данные за сегодня могут быть неполными.",
        "Click 'View details' below a metric to see the products and underlying values. Sales value is SUM(Sale.price × Sale.quantity), not Ozon payout or net profit. Today's data may be incomplete.",
    ))

    st.divider()
    left, right = st.columns([1.7, 1])
    with left:
        st.subheader(tr(f"Продажи {source_label} · последние 14 дней", f"{source_label} sales · last 14 days"))
        last_14_dates = pd.date_range(end=today, periods=14, freq="D")
        if daily_raw.empty:
            daily_14 = pd.DataFrame({"sale_date": last_14_dates, "units": 0})
        else:
            daily_14 = (
                daily_raw[daily_raw["sale_date"].dt.date >= (today - timedelta(days=13))]
                .groupby("sale_date", as_index=False)["units"].sum()
            )
            daily_14 = daily_14.set_index("sale_date").reindex(last_14_dates, fill_value=0)
            daily_14.index.name = "sale_date"
            daily_14 = daily_14.reset_index()
        daily_14["average_7d"] = pd.to_numeric(daily_14["units"], errors="coerce").fillna(0).rolling(7, min_periods=1).mean()
        home_fig = go.Figure()
        home_fig.add_trace(go.Bar(
            x=daily_14["sale_date"], y=daily_14["units"], name=tr("Продажи, шт.", "Units sold"),
            hovertemplate=tr("%{x|%d.%m}<br>Продано: %{y:,.0f} шт.<extra></extra>", "%{x|%d.%m}<br>Units sold: %{y:,.0f}<extra></extra>"),
        ))
        home_fig.add_trace(go.Scatter(
            x=daily_14["sale_date"], y=daily_14["average_7d"], name=tr("Среднее за 7 дней", "7-day average"),
            mode="lines", line=dict(width=3),
            hovertemplate=tr("%{x|%d.%m}<br>Среднее за 7 дней: %{y:.1f}<extra></extra>", "%{x|%d.%m}<br>7-day average: %{y:.1f}<extra></extra>"),
        ))
        home_fig.update_layout(
            height=330, template="plotly_white", hovermode="x unified",
            margin=dict(l=10, r=10, t=25, b=10),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            xaxis=dict(title=tr("Дата", "Date"), type="date", tickformat="%d.%m"),
            yaxis=dict(title=tr("Количество, шт.", "Units"), rangemode="tozero"),
        )
        st.plotly_chart(home_fig, width="stretch", config={"displaylogo": False, "responsive": True, "locale": LANGUAGE})
        st.caption(tr("Сегодняшний день включён в график и может быть неполным.", "Today is included and may be an incomplete day."))

    with right:
        st.subheader(tr("Коротко о главном", "Quick insights"))
        top_product = None
        if not last_30_rows.empty:
            top_product = last_30_rows.groupby("product_id")["units"].sum().sort_values(ascending=False)
        if top_product is not None and not top_product.empty:
            top_id = str(top_product.index[0])
            top_rows = home_products[home_products["internal_id"] == top_id]
            top_name = str(top_rows.iloc[0]["name"]) if not top_rows.empty and pd.notna(top_rows.iloc[0]["name"]) else top_id
            render_home_metric(
                st, "top_products",
                tr("Лидер продаж · последние 30 полных дней", "Top product · last 30 full days"),
                tr(f"{int(top_product.iloc[0])} шт.", f"{int(top_product.iloc[0])} units"),
                help_text=tr(f"Лидер: {top_id} — {top_name}", f"Leader: {top_id} — {top_name}"),
            )
            st.write(f"**{top_id}** — {top_name}")
        else:
            st.info(tr("За последние 30 полных дней продаж товаров не найдено.", "No product sales found in the last 30 full days."))
        render_home_metric(st, "yesterday_units", tr(f"Продано {source_label} вчера, шт.", f"{source_label} units sold yesterday"), f"{yesterday_units:,}".replace(",", " "))
        render_home_metric(st, "yesterday_turnover", tr("Сумма продаж вчера", "Recorded sales value yesterday"), f"{yesterday_turnover:,.0f} ₽".replace(",", " "))
        render_home_metric(st, "yesterday_products", tr("Товаров продано вчера", "Products sold yesterday"), f"{yesterday_products:,}".replace(",", " "))
        render_home_metric(st, "out_of_stock", tr("Товаров сейчас нет в наличии", "Products currently without stock"), f"{products_without_stock:,}".replace(",", " "))
        render_home_metric(st, "tracked_products", tr("Товаров в таблице Product", "Products tracked in Product"), f"{len(home_products):,}".replace(",", " "))
        st.caption(tr(f"Обновлено: {datetime.now().strftime('%d.%m.%Y %H:%M')}", f"Dashboard refreshed: {datetime.now().strftime('%d.%m.%Y %H:%M')}"))

    st.divider()
    st.subheader(tr("Разделы 20BAR", "Explore 20BAR"))
    entry_left, entry_right = st.columns(2)
    with entry_left:
        with st.container(border=True):
            st.markdown(tr("**📉 Наш мониторинг**", "**📉 Our Monitor**"))
            st.write(tr(
                "Детальный мониторинг падения продаж и остатков, недельные продажи Ozon и осторожные ценовые рекомендации. Цены не меняются автоматически.",
                "Detailed monitoring of falling sales and stock, weekly Ozon sales, and cautious price recommendations. Prices are never changed automatically.",
            ))
            st.button(
                tr("Открыть «Наш мониторинг» →", "Open Our Monitor →"),
                key="home_open_our_monitor",
                on_click=go_to_page,
                args=("our_monitor",),
                type="primary",
                width="stretch",
            )
    with entry_right:
        with st.container(border=True):
            st.markdown(tr("**🔎 Мониторинг конкурентов**", "**🔎 Competitor Monitor**"))
            st.write(tr(
                "Отдельный раздел для наблюдения за товарами конкурентов. Сейчас в разработке: данные пока не собираются.",
                "A separate section for watching competitor products. Currently under development: no data is collected yet.",
            ))
            st.button(
                tr("Открыть «Мониторинг конкурентов» →", "Open Competitor Monitor →"),
                key="home_open_competitor_monitor",
                on_click=go_to_page,
                args=("competitor_monitor",),
                width="stretch",
            )'''

    new_home_bottom = '''    HOME_KPI_META = {
        "today_units": ("🛍️", "#EFF6FF", "#1664FF"),
        "today_turnover": ("💳", "#ECFDF5", "#16A34A"),
        "today_products": ("📦", "#EEF2FF", "#6366F1"),
        "in_stock": ("🗃️", "#FFFBEB", "#D97706"),
        "stock_units": ("📚", "#F0F9FF", "#0284C7"),
    }

    def render_home_metric(container, key: str, label: str, value: str, help_text: str | None = None) -> None:
        if key in HOME_KPI_META:
            icon, icon_bg, icon_fg = HOME_KPI_META[key]
            render_kpi_card_html(container, value, label, icon=icon, icon_bg=icon_bg, icon_fg=icon_fg)
        else:
            container.metric(label, value, help=help_text)
        if container.button(tr("Подробнее ↗", "View details ↗"), key=f"home_metric_detail_{key}", width="stretch"):
            show_home_metric_detail(key)

    st.subheader(tr("Сводка за сегодня", "Today's snapshot"))
    k1, k2, k3, k4, k5 = st.columns(5)
    render_home_metric(k1, "today_units", tr(f"Продано {source_label} сегодня, шт.", f"{source_label} units sold today"), f"{today_units:,}".replace(",", " "))
    render_home_metric(k2, "today_turnover", tr("Сумма продаж по данным базы", "Recorded sales value"), f"{today_turnover:,.0f} ₽".replace(",", " "))
    render_home_metric(k3, "today_products", tr("Товаров продано сегодня", "Products sold today"), f"{today_products:,}".replace(",", " "))
    render_home_metric(k4, "in_stock", tr("Товаров в наличии", "Products in stock"), f"{products_in_stock:,}".replace(",", " "))
    render_home_metric(k5, "stock_units", tr("Всего единиц на остатках", "Total stock units"), f"{total_stock_units:,}".replace(",", " "))
    st.caption(tr(
        "Нажми «Подробнее» под показателем, чтобы увидеть товары и исходные значения. Сумма продаж — это SUM(Sale.price × Sale.quantity), а не выплата Ozon и не чистая прибыль. Данные за сегодня могут быть неполными.",
        "Click 'View details' below a metric to see the products and underlying values. Sales value is SUM(Sale.price × Sale.quantity), not Ozon payout or net profit. Today's data may be incomplete.",
    ))

    st.divider()
    left, right = st.columns([1.7, 1])
    with left:
        with st.container(border=True):
            st.subheader(tr(f"Продажи {source_label} · последние 14 дней", f"{source_label} sales · last 14 days"))
            last_14_dates = pd.date_range(end=today, periods=14, freq="D")
            if daily_raw.empty:
                daily_14 = pd.DataFrame({"sale_date": last_14_dates, "units": 0})
            else:
                daily_14 = (
                    daily_raw[daily_raw["sale_date"].dt.date >= (today - timedelta(days=13))]
                    .groupby("sale_date", as_index=False)["units"].sum()
                )
                daily_14 = daily_14.set_index("sale_date").reindex(last_14_dates, fill_value=0)
                daily_14.index.name = "sale_date"
                daily_14 = daily_14.reset_index()
            daily_14["average_7d"] = pd.to_numeric(daily_14["units"], errors="coerce").fillna(0).rolling(7, min_periods=1).mean()
            home_fig = go.Figure()
            home_fig.add_trace(go.Bar(
                x=daily_14["sale_date"], y=daily_14["units"], name=tr("Продажи, шт.", "Units sold"),
                marker=dict(color="#93C5FD"),
                hovertemplate=tr("%{x|%d.%m}<br>Продано: %{y:,.0f} шт.<extra></extra>", "%{x|%d.%m}<br>Units sold: %{y:,.0f}<extra></extra>"),
            ))
            home_fig.add_trace(go.Scatter(
                x=daily_14["sale_date"], y=daily_14["average_7d"], name=tr("Среднее за 7 дней", "7-day average"),
                mode="lines", line=dict(color="#1664FF", width=3),
                hovertemplate=tr("%{x|%d.%m}<br>Среднее за 7 дней: %{y:.1f}<extra></extra>", "%{x|%d.%m}<br>7-day average: %{y:.1f}<extra></extra>"),
            ))
            home_fig.update_layout(
                height=340, template="plotly_white", hovermode="x unified",
                margin=dict(l=10, r=10, t=25, b=10),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
                xaxis=dict(title=tr("Дата", "Date"), type="date", tickformat="%d.%m"),
                yaxis=dict(title=tr("Количество, шт.", "Units"), rangemode="tozero"),
            )
            apply_20bar_chart_theme(home_fig)
            st.plotly_chart(home_fig, width="stretch", theme=None, config={"displaylogo": False, "responsive": True, "locale": LANGUAGE})
            st.caption(tr("Сегодняшний день включён в график и может быть неполным.", "Today is included and may be an incomplete day."))

    with right:
        with st.container(border=True):
            st.subheader(tr("Коротко о главном", "Quick insights"))
            top_product = None
            if not last_30_rows.empty:
                top_product = last_30_rows.groupby("product_id")["units"].sum().sort_values(ascending=False)
            if top_product is not None and not top_product.empty:
                top_id = str(top_product.index[0])
                top_rows = home_products[home_products["internal_id"] == top_id]
                top_name = str(top_rows.iloc[0]["name"]) if not top_rows.empty and pd.notna(top_rows.iloc[0]["name"]) else top_id
                render_home_metric(
                    st, "top_products",
                    tr("Лидер продаж · последние 30 полных дней", "Top product · last 30 full days"),
                    tr(f"{int(top_product.iloc[0])} шт.", f"{int(top_product.iloc[0])} units"),
                    help_text=tr(f"Лидер: {top_id} — {top_name}", f"Leader: {top_id} — {top_name}"),
                )
                st.write(f"**{top_id}** — {top_name}")
            else:
                st.info(tr("За последние 30 полных дней продаж товаров не найдено.", "No product sales found in the last 30 full days."))
            render_home_metric(st, "yesterday_units", tr(f"Продано {source_label} вчера, шт.", f"{source_label} units sold yesterday"), f"{yesterday_units:,}".replace(",", " "))
            render_home_metric(st, "yesterday_turnover", tr("Сумма продаж вчера", "Recorded sales value yesterday"), f"{yesterday_turnover:,.0f} ₽".replace(",", " "))
            render_home_metric(st, "yesterday_products", tr("Товаров продано вчера", "Products sold yesterday"), f"{yesterday_products:,}".replace(",", " "))
            render_home_metric(st, "out_of_stock", tr("Товаров сейчас нет в наличии", "Products currently without stock"), f"{products_without_stock:,}".replace(",", " "))
            render_home_metric(st, "tracked_products", tr("Товаров в таблице Product", "Products tracked in Product"), f"{len(home_products):,}".replace(",", " "))
            st.caption(tr(f"Обновлено: {datetime.now().strftime('%d.%m.%Y %H:%M')}", f"Dashboard refreshed: {datetime.now().strftime('%d.%m.%Y %H:%M')}"))'''

    app = replace_once(app, old_home_bottom, new_home_bottom, "Home snapshot + chart + quick insights")

    # 11) Insert Settings page & 6 Competitor Monitor pages + Our Monitor clean preview header
    old_our_monitor_marker = '''if nav_page == "home":
    st.stop()

# Our Monitor keeps its three original tabs. All three are drawn together on
# this page, exactly as before, so their shared variables keep working.'''
    new_our_monitor_marker = (
        '''if nav_page == "home":
    st.stop()

'''
        + SETTINGS_PAGE_BLOCK
        + "\n"
        + COMPETITOR_MONITOR_PAGES_BLOCK
        + '''

# Our Monitor keeps its three original tabs. All three are drawn together on
# this page, exactly as before, so their shared variables keep working.
render_page_header(
    tr("Наш мониторинг", "Our Monitor"),
    tr(
        f"Источники: {', '.join(display_sales_source(s) for s in channel_choice)} · Режим только чтения MySQL · Версия {APP_VERSION}",
        f"Sources: {', '.join(display_sales_source(s) for s in channel_choice)} · Read-only MySQL · Version {APP_VERSION}",
    ),
)'''
    )
    app = replace_once(app, old_our_monitor_marker, new_our_monitor_marker, "insert Settings, 6 Competitor pages, and Our Monitor header")

    # 12) Style Our Monitor Plotly charts with theme=None + 20BAR blue palette & light surface theme
    app = replace_once(
        app,
        '''        weekly_fig.add_trace(go.Bar(
            x=weekly_totals["week_start"],
            y=weekly_totals["units"],
            name=tr("Продажи за неделю, шт.", "Weekly sales, units"),
            marker=dict(opacity=0.7),
            hovertemplate=tr("Неделя с %{x|%d.%m.%Y}<br>Продано: %{y:,.0f} шт.<extra></extra>", "Week starting %{x|%d.%m.%Y}<br>Sold: %{y:,.0f} units<extra></extra>"),
        ))
        weekly_fig.add_trace(go.Scatter(
            x=weekly_totals["week_start"],
            y=weekly_totals["four_week_avg"],
            name=tr("Среднее за 4 недели", "4-week average"),
            mode="lines+markers",
            line=dict(width=3),''',
        '''        weekly_fig.add_trace(go.Bar(
            x=weekly_totals["week_start"],
            y=weekly_totals["units"],
            name=tr("Продажи за неделю, шт.", "Weekly sales, units"),
            marker=dict(color="#93C5FD", opacity=0.88),
            hovertemplate=tr("Неделя с %{x|%d.%m.%Y}<br>Продано: %{y:,.0f} шт.<extra></extra>", "Week starting %{x|%d.%m.%Y}<br>Sold: %{y:,.0f} units<extra></extra>"),
        ))
        weekly_fig.add_trace(go.Scatter(
            x=weekly_totals["week_start"],
            y=weekly_totals["four_week_avg"],
            name=tr("Среднее за 4 недели", "4-week average"),
            mode="lines+markers",
            line=dict(color="#1664FF", width=3),''',
        "weekly_fig blue colors",
    )
    app = replace_once(
        app,
        '''        st.plotly_chart(
            weekly_fig,
            width="stretch",
            config={"scrollZoom": True, "displaylogo": False, "responsive": True, "locale": LANGUAGE},
        )''',
        '''        apply_20bar_chart_theme(weekly_fig)
        st.plotly_chart(
            weekly_fig,
            width="stretch",
            theme=None,
            config={"scrollZoom": True, "displaylogo": False, "responsive": True, "locale": LANGUAGE},
        )''',
        "weekly_fig theme=None call",
    )

    app = replace_once(
        app,
        '''                    fig.add_trace(go.Bar(
                        x=chart_data["sale_date"],
                        y=chart_data["units"],
                        name=tr("Продажи за день, шт.", "Daily sales, units"),
                        marker=dict(opacity=0.62),
                        hovertemplate=tr("%{x|%d.%m.%Y}<br>Продано: %{y} шт.<extra></extra>", "%{x|%d.%m.%Y}<br>Sold: %{y} units<extra></extra>"),
                    ))
                    fig.add_trace(go.Scatter(
                        x=chart_data["sale_date"],
                        y=chart_data["rolling_7d"],
                        name=tr("Среднее за 7 дней", "7-day average"),
                        mode="lines",
                        line=dict(width=3),''',
        '''                    fig.add_trace(go.Bar(
                        x=chart_data["sale_date"],
                        y=chart_data["units"],
                        name=tr("Продажи за день, шт.", "Daily sales, units"),
                        marker=dict(color="#93C5FD", opacity=0.82),
                        hovertemplate=tr("%{x|%d.%m.%Y}<br>Продано: %{y} шт.<extra></extra>", "%{x|%d.%m.%Y}<br>Sold: %{y} units<extra></extra>"),
                    ))
                    fig.add_trace(go.Scatter(
                        x=chart_data["sale_date"],
                        y=chart_data["rolling_7d"],
                        name=tr("Среднее за 7 дней", "7-day average"),
                        mode="lines",
                        line=dict(color="#1664FF", width=3),''',
        "detail fig blue colors",
    )
    app = replace_once(
        app,
        '''                    if drop_info["first_drop_date"] is not None:
                        fig.add_vline(
                            x=pd.Timestamp(drop_info["first_drop_date"]),
                            line_dash="dash",
                            line_width=2,
                            annotation_text=tr("Начало заметного спада", "Start of notable decline"),
                            annotation_position="top left",
                        )
                    if show_price:
                        price_data = chart_data.dropna(subset=["weighted_avg_price"])
                        fig.add_trace(go.Scatter(
                            x=price_data["sale_date"],
                            y=price_data["weighted_avg_price"],
                            name=tr("Средняя цена продажи, ₽", "Average sale price, ₽"),
                            mode="lines+markers",
                            yaxis="y2",
                            line=dict(width=2, dash="dot"),''',
        '''                    if drop_info["first_drop_date"] is not None:
                        fig.add_vline(
                            x=pd.Timestamp(drop_info["first_drop_date"]),
                            line_dash="dash",
                            line_width=2,
                            line_color="#DC2626",
                            annotation_text=tr("Начало заметного спада", "Start of notable decline"),
                            annotation_position="top left",
                            annotation_font_color="#DC2626",
                        )
                    if show_price:
                        price_data = chart_data.dropna(subset=["weighted_avg_price"])
                        fig.add_trace(go.Scatter(
                            x=price_data["sale_date"],
                            y=price_data["weighted_avg_price"],
                            name=tr("Средняя цена продажи, ₽", "Average sale price, ₽"),
                            mode="lines+markers",
                            yaxis="y2",
                            line=dict(color="#16A34A", width=2.5, dash="dot"),''',
        "detail fig vline and price line colors",
    )
    app = replace_once(
        app,
        '''                    st.plotly_chart(fig, width="stretch", config={"scrollZoom": True, "displaylogo": False, "responsive": True, "locale": LANGUAGE})''',
        '''                    apply_20bar_chart_theme(fig)
                    st.plotly_chart(fig, width="stretch", theme=None, config={"scrollZoom": True, "displaylogo": False, "responsive": True, "locale": LANGUAGE})''',
        "detail fig theme=None call",
    )

    app = replace_once(
        app,
        '''                        stock_fig.add_trace(go.Scatter(
                            x=stock_data["stock_date"],
                            y=stock_data["quantity"],
                            name=tr("Остаток quantity", "Stock quantity"),
                            mode="lines+markers",
                            connectgaps=False,
                            line=dict(width=3),
                            hovertemplate=tr("%{x|%d.%m.%Y}<br>Остаток: %{y} шт.<extra></extra>", "%{x|%d.%m.%Y}<br>Stock: %{y} units<extra></extra>"),
                        ))
                        stock_fig.add_trace(go.Scatter(
                            x=stock_data["stock_date"],
                            y=stock_data["total_qty"],
                            name=tr("Общий остаток total_qty", "Total stock (total_qty)"),
                            mode="lines+markers",
                            connectgaps=False,
                            line=dict(width=3, dash="dot"),''',
        '''                        stock_fig.add_trace(go.Scatter(
                            x=stock_data["stock_date"],
                            y=stock_data["quantity"],
                            name=tr("Остаток quantity", "Stock quantity"),
                            mode="lines+markers",
                            connectgaps=False,
                            line=dict(color="#1664FF", width=3),
                            hovertemplate=tr("%{x|%d.%m.%Y}<br>Остаток: %{y} шт.<extra></extra>", "%{x|%d.%m.%Y}<br>Stock: %{y} units<extra></extra>"),
                        ))
                        stock_fig.add_trace(go.Scatter(
                            x=stock_data["stock_date"],
                            y=stock_data["total_qty"],
                            name=tr("Общий остаток total_qty", "Total stock (total_qty)"),
                            mode="lines+markers",
                            connectgaps=False,
                            line=dict(color="#0EA5E9", width=2.5, dash="dot"),''',
        "stock_fig blue colors",
    )
    app = replace_once(
        app,
        '''                        st.plotly_chart(
                            stock_fig,
                            width="stretch",
                            config={"scrollZoom": True, "displaylogo": False, "responsive": True, "locale": LANGUAGE},
                        )''',
        '''                        apply_20bar_chart_theme(stock_fig)
                        st.plotly_chart(
                            stock_fig,
                            width="stretch",
                            theme=None,
                            config={"scrollZoom": True, "displaylogo": False, "responsive": True, "locale": LANGUAGE},
                        )''',
        "stock_fig theme=None call",
    )

    compile(app, "app.py", "exec")
    return app


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--base-zip",
        type=Path,
        help="Local verified v1.5.0 update ZIP; omit in GitHub Actions to fetch the pinned release.",
    )
    args = parser.parse_args()

    if args.base_zip:
        source_data = args.base_zip.read_bytes()
    else:
        manifest_url = f"https://raw.githubusercontent.com/{REPO}/{BASE_COMMIT}/latest.json"
        source_manifest = json.loads(get_bytes(manifest_url).decode("utf-8"))
        if source_manifest.get("version") != BASE_VERSION:
            raise SystemExit(
                f"Expected source version {BASE_VERSION}; found {source_manifest.get('version')!r}."
            )
        source_zip_url = f"https://raw.githubusercontent.com/{REPO}/{BASE_COMMIT}/20BAR_Ozon_Monitor_Update.zip"
        source_data = get_bytes(source_zip_url)

    source_hash = hashlib.sha256(source_data).hexdigest()
    if source_hash.lower() != EXPECTED_BASE_SHA256.lower():
        raise SystemExit(
            f"Published source ZIP SHA-256 mismatch: expected {EXPECTED_BASE_SHA256}, got {source_hash}."
        )

    with zipfile.ZipFile(io.BytesIO(source_data), "r") as src:
        if set(src.namelist()) != FILES:
            raise SystemExit(f"Unexpected source ZIP contents: {sorted(src.namelist())}")
        bad = src.testzip()
        if bad:
            raise SystemExit(f"Source ZIP CRC failure: {bad}")
        members = {info.filename: (info, src.read(info.filename)) for info in src.infolist()}

    app = members["app.py"][1].decode("utf-8")
    patched_app = patch_v1_5_3(app)
    members["app.py"] = (members["app.py"][0], patched_app.encode("utf-8"))

    output_zip = Path("20BAR_Ozon_Monitor_Update.zip")
    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED) as dst:
        for name in sorted(FILES):
            info, data = members[name]
            dst.writestr(info, data)

    with zipfile.ZipFile(output_zip, "r") as check:
        if set(check.namelist()) != FILES or check.testzip() is not None:
            raise SystemExit("Built ZIP failed inventory or CRC validation.")
        for name in FILES - {"app.py"}:
            if check.read(name) != members[name][1]:
                raise SystemExit(f"{name} changed unexpectedly.")
        built_app = check.read("app.py").decode("utf-8")
        compile(built_app, "app.py", "exec")

    sha256 = hashlib.sha256(output_zip.read_bytes()).hexdigest()
    new_manifest = {
        "version": NEW_VERSION,
        "download_url": f"https://raw.githubusercontent.com/{REPO}/main/20BAR_Ozon_Monitor_Update.zip",
        "sha256": sha256,
        "release_notes": "Full Preview UI upgrade: 9-item deep-navy sidebar (Home, Our Monitor, Competitor Monitor, Products, Price History, Sales & Stock, Alerts, Parser & Schema, Settings), high-contrast light cards, theme=None charts, and 100% preserved v1.5.0 logic.",
        "release_notes_ru": "Новый интерфейс как в макете превью: тёмно-синяя боковая панель с 9 разделами (Главная, Наш мониторинг, Мониторинг конкурентов, Товары, История цен, Продажи и остатки, Уведомления, Парсер и схема, Настройки), высокая контрастность, графики theme=None и полное сохранение всех функций v1.5.0.",
        "release_notes_en": "Full preview UI upgrade with 9-item deep-navy sidebar, dedicated Competitor Monitor & Settings pages, high-contrast light cards, theme=None Plotly charts, and all v1.5.0 features preserved.",
    }
    Path("latest.json").write_text(
        json.dumps(new_manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Built {NEW_VERSION}; SHA-256={sha256}; "
        f"ZIP size={output_zip.stat().st_size} bytes"
    )


if __name__ == "__main__":
    main()
