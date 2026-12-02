#!/usr/bin/env python3
"""Build the 20BAR Ozon Monitor v1.5.2 contrast, tabs, buttons & charts fix.

Reads the verified v1.5.0 update ZIP from commit 06bdc4014f836f13fdad19ff6ce19d1a7b76d698
(or a local --base-zip), preserves every existing v1.5.0 feature, MySQL query,
Windows Credential Manager setup, persistent settings, and updater files, and
fixes Streamlit dark-mode bleed, button/tab/input/table/alert contrast, and
Plotly chart theming (theme=None + preview-matched white cards & blue palettes).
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
NEW_VERSION = "1.5.2"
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
      /* 20BAR Unified Design Standard (v1.5.2) - High-Contrast Light Surface + Navy Sidebar */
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
        padding-top: 1.4rem;
        padding-bottom: 2.2rem;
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

      /* Deep navy sidebar */
      [data-testid="stSidebar"] {
        background-color: #0B1D3A !important;
        border-right: 1px solid #162E54 !important;
      }
      [data-testid="stSidebar"] > div:first-child {
        background-color: #0B1D3A !important;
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
        color: #CBD5E1 !important;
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
        border-color: #2A4A7F !important;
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
        fill: #E2E8F0 !important;
      }
      [data-testid="stSidebar"] [data-baseweb="tag"] {
        background-color: #1664FF !important;
        color: #FFFFFF !important;
        border-radius: 6px !important;
      }
      [data-testid="stSidebar"] [data-baseweb="tag"] span,
      [data-testid="stSidebar"] [data-baseweb="tag"] svg {
        color: #FFFFFF !important;
        fill: #FFFFFF !important;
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
        border-color: rgba(255, 255, 255, 0.14) !important;
      }

      /* Sidebar buttons (Streamlit 1.49+ data-testid & legacy kind) */
      [data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"],
      [data-testid="stSidebar"] button[data-testid="stBaseButton-secondaryFormSubmit"],
      [data-testid="stSidebar"] button[kind="secondary"],
      [data-testid="stSidebar"] button[kind="secondaryFormSubmit"] {
        background-color: #13294E !important;
        border: 1px solid #2A4A7F !important;
        color: #F1F5F9 !important;
        border-radius: 10px !important;
        font-weight: 500 !important;
      }
      [data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"] *,
      [data-testid="stSidebar"] button[data-testid="stBaseButton-secondaryFormSubmit"] *,
      [data-testid="stSidebar"] button[kind="secondary"] *,
      [data-testid="stSidebar"] button[kind="secondaryFormSubmit"] * {
        color: #F1F5F9 !important;
      }
      [data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"]:hover,
      [data-testid="stSidebar"] button[data-testid="stBaseButton-secondaryFormSubmit"]:hover,
      [data-testid="stSidebar"] button[kind="secondary"]:hover,
      [data-testid="stSidebar"] button[kind="secondaryFormSubmit"]:hover {
        background-color: #1D3C70 !important;
        border-color: #60A5FA !important;
        color: #FFFFFF !important;
      }
      [data-testid="stSidebar"] button[data-testid="stBaseButton-primary"],
      [data-testid="stSidebar"] button[data-testid="stBaseButton-primaryFormSubmit"],
      [data-testid="stSidebar"] button[kind="primary"],
      [data-testid="stSidebar"] button[kind="primaryFormSubmit"] {
        background-color: #1664FF !important;
        border: 1px solid #1664FF !important;
        color: #FFFFFF !important;
        border-radius: 10px !important;
        font-weight: 600 !important;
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
        border-radius: 14px !important;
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

      /* Main-area & dialog buttons (Streamlit 1.49+ data-testid & legacy kind) */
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

      /* Tabs (override inner <p> text color and remove Streamlit's red underline) */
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

      /* Sidebar brand */
      .sidebar-brand {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 4px 2px 10px 2px;
      }
      .sidebar-brand-icon {
        width: 32px;
        height: 32px;
        border-radius: 8px;
        background: #1664FF;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 700;
        color: #FFFFFF;
        font-size: 14px;
      }
      .sidebar-brand-text {
        font-size: 1.2rem;
        font-weight: 700;
        letter-spacing: -0.02em;
        color: #FFFFFF;
      }
      .small-muted {font-size: .88rem; color: #475569 !important; opacity: 1;}
    </style>
    """,
    unsafe_allow_html=True,
)'''


SIDEBAR_BRAND_BLOCK = r'''
st.sidebar.markdown(
    '<div class="sidebar-brand"><div class="sidebar-brand-icon">20</div><div class="sidebar-brand-text">20BAR</div></div>',
    unsafe_allow_html=True,
)
'''


CHART_THEME_HELPER = r'''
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
'''


SIDEBAR_NAV_BLOCK = r'''# ----------------------------- Main navigation (v1.5.2) -----------------------------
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
    with st.sidebar:
        st.markdown(f"**{tr('Навигация', 'Navigation')}**")
        for page, label in items:
            st.button(
                label,
                key=f"nav_button_{page}",
                type="primary" if current_page == page else "secondary",
                on_click=go_to_page,
                args=(page,),
                width="stretch",
            )
        st.divider()
'''


COMPETITOR_MONITOR_BLOCK = r'''if nav_page == "competitor_monitor":
    st.subheader(tr("🔎 Мониторинг конкурентов", "🔎 Competitor Monitor"))
    st.caption(tr(
        "Отдельный раздел от «Нашего мониторинга». Отображает реальные товары из вашей базы Product и состояние таблиц o_sellers_product / WBLink без вымышленных данных.",
        "Separate section from Our Monitor. Shows real products from your Product table and o_sellers_product / WBLink status without fabricated data.",
    ))

    comp_products = products.drop_duplicates(subset=["internal_id"]).copy()
    comp_stock_num = pd.to_numeric(comp_products["current_stock"], errors="coerce").fillna(0)
    comp_in_stock = int((comp_stock_num > 0).sum())

    try:
        o_sellers_cols = load_table_columns(db_cache_key, engine, "o_sellers_product")
        wblink_cols = load_table_columns(db_cache_key, engine, "WBLink")
        comp_obs_cols = load_table_columns(db_cache_key, engine, "competitor_observations")
    except SQLAlchemyError:
        o_sellers_cols = []
        wblink_cols = []
        comp_obs_cols = []

    comp_tabs = st.tabs([
        tr("📊 Обзор", "📊 Overview"),
        tr("📦 Товары и SKU", "📦 Products & SKUs"),
        tr("💰 История цен", "💰 Price History"),
        tr("📈 Продажи и остатки", "📈 Sales & Stock"),
        tr("🔔 Уведомления", "🔔 Alerts"),
        tr("⚙️ Парсер и схема БД", "⚙️ Parser & DB Plan"),
    ])

    with comp_tabs[0]:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric(tr("Товаров 20BAR в Product", "20BAR products in Product"), f"{len(comp_products):,}".replace(",", " "))
        c2.metric(tr("Товаров в наличии (>0)", "Products in stock (>0)"), f"{comp_in_stock:,}".replace(",", " "))
        c3.metric(
            tr("Таблица o_sellers_product", "o_sellers_product table"),
            tr("Найдена", "Detected") if o_sellers_cols else tr("Не найдена", "Not found"),
            help=", ".join(o_sellers_cols) if o_sellers_cols else None,
        )
        c4.metric(
            tr("Наблюдения конкурентов", "Competitor observations"),
            tr("Подключено", "Connected") if comp_obs_cols else tr("Ожидает парсера", "Awaiting parser"),
        )

        st.info(tr(
            "Сбор публичных данных конкурентов Ozon и таблицы competitor_* запланированы для следующего этапа. Все цифры выше загружены в реальном времени из вашей базы MySQL.",
            "Public Ozon competitor collection and competitor_* tables are scheduled for the next stage. All metrics above are loaded live from your MySQL database.",
        ))

    with comp_tabs[1]:
        comp_search = st.text_input(
            tr("Поиск по коду или названию товара 20BAR", "Search 20BAR SKU or product name"),
            placeholder=tr("Например: TY5043", "e.g. TY5043"),
            key="comp_product_filter",
        )
        view_df = comp_products[["internal_id", "name", "price", "current_stock", "zavod"]].copy()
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
            "zavod": tr("Поставщик / завод", "Supplier / plant"),
        })
        st.dataframe(view_df, width="stretch", hide_index=True)

        with st.expander(tr("Структура существующих таблиц связей (o_sellers_product / WBLink)", "Existing link table structure (o_sellers_product / WBLink)")):
            st.markdown("**o_sellers_product**")
            st.code(", ".join(o_sellers_cols) if o_sellers_cols else tr("Таблица не найдена или нет доступа", "Table not found or access denied"))
            st.markdown("**WBLink**")
            st.code(", ".join(wblink_cols) if wblink_cols else tr("Таблица не найдена или нет доступа", "Table not found or access denied"))

    with comp_tabs[2]:
        st.markdown(tr("**Реальная история цен продажи (Sale) и цены Product по выбранному товару**", "**Actual Sale recorded price & Product.price for selected product**"))
        comp_ids = sorted(comp_products["internal_id"].dropna().astype(str).unique().tolist())
        if not comp_ids:
            st.info(tr("В таблице Product нет товаров.", "No products found in Product."))
        else:
            typed_comp_sku = st.text_input(
                tr("Код товара 20BAR", "20BAR Product ID"),
                value=comp_ids[0],
                key="comp_price_history_sku",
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
                    if pd.notna(sku_row.get("price")):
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
        st.caption(tr(
            "Кривая цены конкурента появится на этом графике после подключения таблицы competitor_observations.",
            "Competitor price series will overlay on this chart once competitor_observations is populated.",
        ))

    with comp_tabs[3]:
        st.markdown(tr("**Прозрачность по остаткам и продажам конкурентов**", "**Competitor stock & sales transparency policy**"))
        st.info(tr(
            "Мы разделяем точные факты и оценки: если Ozon не раскрывает точный остаток, отображается «Неизвестно», а не вымышленное число. Продажи конкурентов также помечаются как «Неизвестно» до проверки надёжной методики.",
            "We separate confirmed facts from estimates: if Ozon does not expose an exact stock count, Unknown is shown rather than an invented figure. Competitor sales remain Unknown until a validated method is established.",
        ))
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

    with comp_tabs[4]:
        st.markdown(tr("**Настраиваемые пороги уведомлений (подготовка)**", "**Configurable alert thresholds (preparation)**"))
        a1, a2 = st.columns(2)
        a1.number_input(tr("Порог снижения цены конкурента, %", "Competitor price drop threshold, %"), min_value=1, max_value=80, value=10, key="comp_alert_drop_pct")
        a2.number_input(tr("Порог роста цены конкурента, %", "Competitor price rise threshold, %"), min_value=1, max_value=80, value=15, key="comp_alert_rise_pct")
        st.info(tr(
            "Активных уведомлений пока нет — фоновый парсер ещё не запущен. После запуска здесь будут отображаться изменения цен, появление акций, пропадание наличия и ошибки сбора.",
            "No live alerts yet — the background collector is not active. Once enabled, price changes, new promotions, availability drops, and parser errors will appear here.",
        ))

    with comp_tabs[5]:
        st.markdown(tr("**План архитектуры парсера и раздельных таблиц БД**", "**Parser architecture & isolated DB tables plan**"))
        st.write(tr(
            "1. Регистрация ссылки/SKU и связка с нашим internal_id (уровень уверенности).\n"
            "2. Сбор только разрешённой публичной информации (без обхода CAPTCHA и блокировок).\n"
            "3. Извлечение цены, цены Ozon Карты, старой цены, акций и наличия.\n"
            "4. Валидация результата (сбой никогда не перезаписывает предыдущую валидную цену).\n"
            "5. Сохранение исторического снимка с отметкой времени в отдельные таблицы `competitor_*`.\n"
            "6. Расчёт изменений и отправка уведомлений коллегам.",
            "1. Register Ozon URL/SKU and match to our internal_id with match confidence.\n"
            "2. Collect permitted public information only (no CAPTCHA or anti-bot bypasses).\n"
            "3. Extract current price, Ozon Card price, old price, promotions, and availability.\n"
            "4. Validate observation (failures never overwrite valid previous prices).\n"
            "5. Save timestamped snapshots into isolated `competitor_*` tables.\n"
            "6. Compute deltas and trigger colleague alerts.",
        ))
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

    st.stop()
'''


def patch_v1_5_2(app: str) -> str:
    app = replace_once(
        app,
        f'APP_VERSION = "{BASE_VERSION}"',
        f'APP_VERSION = "{NEW_VERSION}"',
        "APP_VERSION declaration",
    )

    # 1) Force light theme configuration before st.set_page_config
    app = replace_once(
        app,
        "# ----------------------------- Page setup -----------------------------",
        LIGHT_THEME_CONFIG_HELPER + "\n# ----------------------------- Page setup -----------------------------",
        "light theme config helper",
    )

    # 2) Upgrade CSS to the 20BAR v1.5.2 high-contrast light/navy design standard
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

    # 3) Add brand header at the top of the deep navy sidebar
    app = replace_once(
        app,
        "# Language selector is available even before the first database connection.",
        SIDEBAR_BRAND_BLOCK + "\n# Language selector is available even before the first database connection.",
        "sidebar brand insertion",
    )

    # 4) Wrap connection setup form cleanly inside a white bordered container
    old_conn_start = '''def render_connection_setup(existing: dict[str, str | int] | None = None) -> None:
    """First-run and edit form. Credentials are tested before being saved."""
    st.header(tr("🔐 Подключение к базе данных", "🔐 Database connection"))'''
    new_conn_start = '''def render_connection_setup(existing: dict[str, str | int] | None = None) -> None:
    """First-run and edit form. Credentials are tested before being saved."""
    with st.container(border=True):
        _render_connection_setup_inner(existing)


def _render_connection_setup_inner(existing: dict[str, str | int] | None = None) -> None:
    st.header(tr("🔐 Подключение к базе данных", "🔐 Database connection"))'''
    app = replace_once(app, old_conn_start, new_conn_start, "connection setup card wrapper")

    # 5) Insert chart theme helper right before load_table_columns
    app = replace_once(
        app,
        "@st.cache_data(ttl=300, show_spinner=False)\ndef load_table_columns(",
        CHART_THEME_HELPER + "\n\n@st.cache_data(ttl=300, show_spinner=False)\ndef load_table_columns(",
        "chart theme helper insertion",
    )

    # 6) Move main navigation into the deep navy sidebar (before Settings header)
    old_sidebar_start = '''# ----------------------------- Sidebar controls -----------------------------
st.sidebar.header(tr("Настройки", "Settings"))'''
    app = replace_once(
        app,
        old_sidebar_start,
        SIDEBAR_NAV_BLOCK + "\nrender_main_navigation()\nnav_page = st.session_state[\"nav_page\"]\n\n# ----------------------------- Sidebar controls -----------------------------\nst.sidebar.header(tr(\"Настройки\", \"Settings\"))",
        "move navigation to sidebar",
    )

    # 7) Remove the old horizontal top-bar navigation & placeholder block from before Fetch data
    old_top_nav_and_placeholder = '''# ----------------------------- Main navigation (v1.5.0) -----------------------------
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
    app = replace_once(app, old_top_nav_and_placeholder, "", "remove old horizontal top nav")

    # 8) Update Home Competitor Monitor card description to reflect live Product & table inspection
    app = replace_once(
        app,
        '''            st.write(tr(
                "Отдельный раздел для наблюдения за товарами конкурентов. Сейчас в разработке: данные пока не собираются.",
                "A separate section for watching competitor products. Currently under development: no data is collected yet.",
            ))''',
        '''            st.write(tr(
                "Отдельный 6-вкладочный раздел для анализа товаров из базы Product, истории цен и остатков, а также архитектуры будущего парсера Ozon.",
                "A separate 6-tab workspace connected to your live Product table, price/stock history, and the upcoming Ozon collector architecture.",
            ))''',
        "home competitor card description",
    )

    # 9) Insert the real-DB-backed 6-section Competitor Monitor right before Our Monitor tabs
    old_our_monitor_marker = '''if nav_page == "home":
    st.stop()

# Our Monitor keeps its three original tabs.'''
    new_our_monitor_marker = '''if nav_page == "home":
    st.stop()

''' + COMPETITOR_MONITOR_BLOCK + '''

# Our Monitor keeps its three original tabs.'''
    app = replace_once(app, old_our_monitor_marker, new_our_monitor_marker, "insert live-DB Competitor Monitor")

    # 10) Style existing Plotly charts with theme=None + 20BAR blue palette & light surface theme
    app = replace_once(
        app,
        '''        home_fig.add_trace(go.Bar(
            x=daily_14["sale_date"], y=daily_14["units"], name=tr("Продажи, шт.", "Units sold"),
            hovertemplate=tr("%{x|%d.%m}<br>Продано: %{y:,.0f} шт.<extra></extra>", "%{x|%d.%m}<br>Units sold: %{y:,.0f}<extra></extra>"),
        ))
        home_fig.add_trace(go.Scatter(
            x=daily_14["sale_date"], y=daily_14["average_7d"], name=tr("Среднее за 7 дней", "7-day average"),
            mode="lines", line=dict(width=3),
            hovertemplate=tr("%{x|%d.%m}<br>Среднее за 7 дней: %{y:.1f}<extra></extra>", "%{x|%d.%m}<br>7-day average: %{y:.1f}<extra></extra>"),
        ))''',
        '''        home_fig.add_trace(go.Bar(
            x=daily_14["sale_date"], y=daily_14["units"], name=tr("Продажи, шт.", "Units sold"),
            marker=dict(color="#93C5FD"),
            hovertemplate=tr("%{x|%d.%m}<br>Продано: %{y:,.0f} шт.<extra></extra>", "%{x|%d.%m}<br>Units sold: %{y:,.0f}<extra></extra>"),
        ))
        home_fig.add_trace(go.Scatter(
            x=daily_14["sale_date"], y=daily_14["average_7d"], name=tr("Среднее за 7 дней", "7-day average"),
            mode="lines", line=dict(color="#1664FF", width=3),
            hovertemplate=tr("%{x|%d.%m}<br>Среднее за 7 дней: %{y:.1f}<extra></extra>", "%{x|%d.%m}<br>7-day average: %{y:.1f}<extra></extra>"),
        ))''',
        "home_fig blue colors",
    )
    app = replace_once(
        app,
        '''        st.plotly_chart(home_fig, width="stretch", config={"displaylogo": False, "responsive": True, "locale": LANGUAGE})''',
        '''        apply_20bar_chart_theme(home_fig)
        st.plotly_chart(home_fig, width="stretch", theme=None, config={"displaylogo": False, "responsive": True, "locale": LANGUAGE})''',
        "home_fig theme=None call",
    )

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
    patched_app = patch_v1_5_2(app)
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
        "release_notes": "Fixes contrast across dark/light Windows themes, updates Streamlit 1.49+ buttons and tabs, forces preview-matched white backgrounds and blue palettes on every Plotly chart (theme=None), and preserves every v1.5.0 feature.",
        "release_notes_ru": "Исправлена контрастность текста, полей, таблиц, вкладок и кнопок (в том числе при тёмной теме Windows) и включена единая светлая палитра графиков как в превью. Все функции, настройки и расчёты v1.5.0 полностью сохранены.",
        "release_notes_en": "Fixed text/button/tab/table contrast under dark OS themes and applied light preview chart colors with theme=None while preserving every v1.5.0 feature.",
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
