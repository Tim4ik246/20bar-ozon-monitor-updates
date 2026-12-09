#!/usr/bin/env python3
"""Build the 20BAR Ozon Monitor v1.5.9 Release Update.

Reads the verified v1.5.0 update ZIP from commit 06bdc4014f836f13fdad19ff6ce19d1a7b76d698
(or a local --base-zip), preserves every existing v1.5.0 feature, MySQL query,
Windows Credential Manager setup, persistent settings, Home header spacing fix,
and 9-item navigation, and upgrades Ozon product card tracking with:
- Exact WBLink bridge (Product, OZON, ozon_id, ozon_sku, barcode, name, fbo)
- Automatic grouping by 20BAR SKU (WBLink.Product) showing all unique linked Ozon cards
- Side-by-side Product.price vs live ozon.ru Buyer / Ozon Card prices + Sale realized price check
- Explicit price-drop & Ozon auto-action flagging (no Seller/Client API keys required)
- Unified WBLink + Ozon catalog search lookup by SKU, article, barcode, or URL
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
NEW_VERSION = "1.5.10"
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
      /* 20BAR Unified Design Standard (v1.5.8) - Preview UI + High-Contrast Light & Navy */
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
        background-color: rgba(243, 246, 250, 0.92) !important;
        backdrop-filter: blur(6px);
        height: 2.85rem !important;
        color: #0F1E36 !important;
      }
      [data-testid="stHeader"] button,
      [data-testid="stHeader"] svg {
        color: #0F1E36 !important;
        fill: #0F1E36 !important;
      }
      .block-container {
        padding-top: 3.75rem !important;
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
      [data-testid="stMain"] [data-testid="stWidgetLabel"] *,
      [data-testid="stMain"] [data-testid="stCheckbox"] label *,
      [data-testid="stDialog"] p,
      [data-testid="stDialog"] li,
      [data-testid="stDialog"] label,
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
      .sku-group-hdr {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 14px;
        padding: 12px 16px;
        margin-bottom: 12px;
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        align-items: center;
        gap: 10px;
      }
      .ozon-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 16px;
        padding: 16px;
        box-shadow: 0 1px 3px rgba(15, 30, 54, 0.05);
        margin-bottom: 12px;
      }
      .ozon-card-head {
        display: flex;
        align-items: flex-start;
        gap: 12px;
        margin-bottom: 12px;
      }
      .ozon-card-thumb {
        width: 72px;
        height: 72px;
        border-radius: 12px;
        border: 1px solid #E2E8F0;
        background: #F8FAFC;
        object-fit: contain;
        flex-shrink: 0;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.5rem;
      }
      .ozon-card-price-box {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 10px 12px;
        margin-bottom: 10px;
      }
      .ozon-card-badge {
        display: inline-flex;
        align-items: center;
        padding: 2px 8px;
        border-radius: 6px;
        font-size: 0.72rem;
        font-weight: 600;
        line-height: 1.4;
      }
      .ozon-drop-flag {
        background: #FEF2F2;
        border: 1px solid #FECACA;
        color: #991B1B;
        border-radius: 9px;
        padding: 7px 10px;
        font-size: 0.74rem;
        font-weight: 600;
        margin-bottom: 8px;
        line-height: 1.35;
      }
      .ozon-warn-flag {
        background: #FFFBEB;
        border: 1px solid #FDE68A;
        color: #92400E;
        border-radius: 9px;
        padding: 7px 10px;
        font-size: 0.74rem;
        font-weight: 600;
        margin-bottom: 8px;
        line-height: 1.35;
      }
      .ozon-ok-flag {
        background: #ECFDF5;
        border: 1px solid #A7F3D0;
        color: #065F46;
        border-radius: 9px;
        padding: 7px 10px;
        font-size: 0.74rem;
        font-weight: 600;
        margin-bottom: 8px;
        line-height: 1.35;
      }
      .ozon-card-btn {
        display: inline-flex;
        align-items: center;
        gap: 4px;
        color: #1664FF !important;
        font-size: 0.78rem;
        font-weight: 600;
        text-decoration: none;
      }
      .ozon-card-btn:hover {
        text-decoration: underline;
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
    m = re.search(r"/product/(?:[^/?#]*-)?(\d{5,14})(?:[/?#]|$)", candidate)
    if m:
        return "" if set(m.group(1)) == {"0"} else m.group(1)
    digits = "".join(ch for ch in candidate if ch.isdigit())
    return digits[:14] if digits and set(digits) != {"0"} else candidate[:32]


def _extract_ozon_sku_from_text(value: object) -> str:
    txt = _clean_id_str(value)
    if not txt:
        return ""
    m = re.search(r"/product/(?:[^/?#]*-)?(\d{5,14})(?:[/?#]|$)", txt)
    if m:
        found = m.group(1)
        return "" if set(found) == {"0"} else found
    if txt.isdigit() and 5 <= len(txt) <= 14:
        return "" if set(txt) == {"0"} else txt
    m2 = re.search(r"\b(\d{6,14})\b", txt)
    if m2:
        found2 = m2.group(1)
        return "" if set(found2) == {"0"} else found2
    return ""


def build_ozon_product_url(ozon_sku: object) -> str:
    """Construct https://www.ozon.ru/product/{ozon_sku} only for valid non-empty ozon_sku values."""
    sku = _extract_ozon_sku_from_text(ozon_sku)
    if not sku:
        return ""
    return f"https://www.ozon.ru/product/{sku}"


def parse_ozon_query_tokens(raw_text: str) -> tuple[list[str], list[str]]:
    """Split user search input into raw query tokens and recognized Ozon SKUs."""
    tokens: list[str] = []
    ozon_skus: list[str] = []
    for part in re.split(r"[\s,;]+", str(raw_text or "").strip()):
        part = part.strip()
        if not part:
            continue
        if part not in tokens:
            tokens.append(part)
        sku = _extract_ozon_sku_from_text(part)
        if sku and sku not in ozon_skus:
            ozon_skus.append(sku)
    return tokens, ozon_skus


def _clean_price_number(raw_val: object) -> float | None:
    if raw_val is None or (isinstance(raw_val, float) and pd.isna(raw_val)):
        return None
    if isinstance(raw_val, (int, float)):
        val = float(raw_val)
        return val if val > 0 else None
    txt = str(raw_val).replace("\xa0", " ").replace(" ", "").replace(",", ".")
    m = re.search(r"(\d+(?:\.\d+)?)", txt)
    if not m:
        return None
    try:
        val = float(m.group(1))
        return val if val > 0 else None
    except ValueError:
        return None


def _clean_id_str(raw_val: object) -> str:
    if raw_val is None or (isinstance(raw_val, float) and pd.isna(raw_val)):
        return ""
    txt = str(raw_val).strip()
    if not txt or txt.lower() in ("none", "nan", "null", "0"):
        return ""
    if txt.endswith(".0") and txt[:-2].isdigit():
        txt = txt[:-2]
    return re.sub(r"[\r\n\t]+", "", txt).strip()


def _first_matching_col(cols: list[str], candidates: tuple[str, ...]) -> str | None:
    lower_map = {str(c).lower(): str(c) for c in cols}
    for cand in candidates:
        if cand in lower_map:
            return lower_map[cand]
    for col in cols:
        cl = str(col).lower()
        for cand in candidates:
            if cand in cl:
                return str(col)
    return None


def compute_latest_sale_price_map(_daily_raw: pd.DataFrame) -> dict[str, dict]:
    """Extract the most recent realized Sale unit price per 20BAR internal_id (read-only)."""
    out: dict[str, dict] = {}
    if _daily_raw is None or _daily_raw.empty:
        return out
    pts = _daily_raw.dropna(subset=["weighted_avg_price"]).copy()
    if pts.empty:
        return out
    pts = pts.sort_values("sale_date", ascending=False)
    for pid, grp in pts.groupby("product_id", sort=False):
        r = grp.iloc[0]
        p_val = _clean_price_number(r.get("weighted_avg_price"))
        if p_val is not None:
            dt_val = pd.to_datetime(r.get("sale_date"), errors="coerce")
            out[str(pid).strip()] = {
                "sale_price": round(p_val, 2),
                "sale_date": dt_val.strftime("%d.%m.%Y") if pd.notna(dt_val) else "",
                "units": int(r.get("units") or 0),
            }
    return out


@st.cache_data(ttl=180, show_spinner=False)
def lookup_wblink_and_mysql_cards(
    cache_key: str,
    _engine,
    query_text: str,
    _products_df: pd.DataFrame,
    _daily_raw: pd.DataFrame | None = None,
) -> dict:
    """Resolve 20BAR SKU -> WBLink (OZON/ozon_id/ozon_sku/barcode) + o_sellers_product + Sale."""
    tokens, ozon_skus = parse_ozon_query_tokens(query_text)
    if not tokens:
        return {
            "cards": [],
            "ozon_skus": [],
            "matched_our_skus": [],
            "sale_price_map": {},
            "tables_checked": [],
        }

    sale_price_map = compute_latest_sale_price_map(_daily_raw) if _daily_raw is not None else {}

    all_products_map: dict[str, dict] = {}
    matched_our_rows: dict[str, dict] = {}
    if _products_df is not None and not _products_df.empty:
        df_p = _products_df.drop_duplicates(subset=["internal_id"]).copy()
        for _, r in df_p.iterrows():
            iid = str(r.get("internal_id") or "").strip()
            if not iid:
                continue
            sale_info = sale_price_map.get(iid, {})
            all_products_map[iid] = {
                "internal_id": iid,
                "name": str(r.get("name") or iid),
                "price": _clean_price_number(r.get("price")),
                "current_stock": r.get("current_stock"),
                "zavod": str(r.get("zavod") or ""),
                "latest_sale_price": sale_info.get("sale_price"),
                "latest_sale_date": sale_info.get("sale_date", ""),
            }
        for tok in tokens:
            tf = tok.casefold()
            mask = (
                df_p["internal_id"].astype(str).str.casefold().str.contains(tf, regex=False, na=False)
                | df_p["name"].astype(str).str.casefold().str.contains(tf, regex=False, na=False)
            )
            for _, r in df_p[mask].head(12).iterrows():
                iid = str(r.get("internal_id") or "").strip()
                if iid and iid in all_products_map:
                    matched_our_rows[iid] = all_products_map[iid]

    search_terms = list(dict.fromkeys(tokens + ozon_skus + list(matched_our_rows.keys())))[:12]
    cards: list[dict] = []
    discovered_skus = list(ozon_skus)
    tables_checked: list[str] = []

    def _safe_ident(name: str) -> str:
        return "`" + str(name).replace("`", "") + "`"

    # 1) Exact WBLink Bridge Lookup (grouping all Ozon cards for matched 20BAR Products)
    try:
        wb_cols = load_table_columns(cache_key, _engine, "WBLink")
    except SQLAlchemyError:
        wb_cols = []

    if wb_cols:
        tables_checked.append(f"WBLink ({len(wb_cols)} cols)")
        wb_lower = {str(c).lower(): str(c) for c in wb_cols}
        wb_search_cols = [
            wb_lower[c]
            for c in ("product", "ozon", "ozon_sku", "ozon_id", "barcode", "name")
            if c in wb_lower
        ]
        if not wb_search_cols:
            wb_search_cols = wb_cols[:6]

        where_parts: list[str] = []
        params: dict[str, str] = {}
        p_idx = 0
        for col in wb_search_cols:
            col_sql = _safe_ident(col)
            for term in search_terms[:8]:
                pname = f"w{p_idx}"
                p_idx += 1
                where_parts.append(f"CAST({col_sql} AS CHAR) LIKE :{pname}")
                params[pname] = f"%{term}%"

        col_wb_id = wb_lower.get("id")
        order_sql = f" ORDER BY {_safe_ident(col_wb_id)} ASC" if col_wb_id else ""

        wb_rows_df = pd.DataFrame()
        if where_parts:
            sql_wb1 = text(
                f"SELECT * FROM `WBLink` WHERE {' OR '.join(where_parts)}{order_sql} LIMIT 80"
            )
            try:
                wb_rows_df = pd.read_sql(sql_wb1, _engine, params=params)
            except SQLAlchemyError:
                wb_rows_df = pd.DataFrame()

        # Expand to ALL sibling WBLink Ozon rows belonging to the resolved 20BAR SKU(s)
        col_wb_prod = wb_lower.get("product") or _first_matching_col(wb_cols, ("product", "internal_id"))
        if col_wb_prod:
            resolved_prods = list(matched_our_rows.keys())
            if not wb_rows_df.empty and col_wb_prod in wb_rows_df.columns:
                for pval in wb_rows_df[col_wb_prod].dropna().tolist():
                    ps = _clean_id_str(pval)
                    if ps and ps not in resolved_prods:
                        resolved_prods.append(ps)
            if resolved_prods:
                in_params = {f"rp{i}": p for i, p in enumerate(resolved_prods[:10])}
                in_clause = ", ".join(f":{k}" for k in in_params)
                sql_wb2 = text(
                    f"SELECT * FROM `WBLink` WHERE TRIM(CAST({_safe_ident(col_wb_prod)} AS CHAR)) IN ({in_clause}){order_sql} LIMIT 120"
                )
                try:
                    expanded_df = pd.read_sql(sql_wb2, _engine, params=in_params)
                    if not expanded_df.empty:
                        wb_rows_df = expanded_df
                except SQLAlchemyError:
                    pass

        if not wb_rows_df.empty:
            col_id = wb_lower.get("id")
            col_prod = wb_lower.get("product")
            col_ozon_offer = wb_lower.get("ozon")
            col_name = wb_lower.get("name")
            col_barcode = wb_lower.get("barcode")
            col_ozon_id = wb_lower.get("ozon_id")
            col_ozon_sku = wb_lower.get("ozon_sku")
            col_fbo = wb_lower.get("fbo")

            seen_wb_keys: set[tuple[str, str, str, str]] = set()
            for _, row in wb_rows_df.iterrows():
                our_sku = _clean_id_str(row.get(col_prod)) if col_prod else ""
                ozon_offer = _clean_id_str(row.get(col_ozon_offer)) if col_ozon_offer else ""
                ozon_id = _clean_id_str(row.get(col_ozon_id)) if col_ozon_id else ""
                ozon_sku = _extract_ozon_sku_from_text(row.get(col_ozon_sku)) if col_ozon_sku else ""
                barcode = _clean_id_str(row.get(col_barcode)) if col_barcode else ""
                fbo_val = _clean_id_str(row.get(col_fbo)) if col_fbo else ""
                wb_name = str(row.get(col_name) or "").strip() if col_name else ""

                # Skip pure WB-only rows with zero Ozon identifiers
                if not ozon_sku and not ozon_id and not ozon_offer:
                    continue

                dedup_key = (
                    our_sku.casefold(),
                    ozon_sku or "",
                    ozon_id if not ozon_sku else "",
                    ozon_offer.casefold() if not ozon_sku and not ozon_id else "",
                )
                if dedup_key in seen_wb_keys:
                    continue
                seen_wb_keys.add(dedup_key)

                if ozon_sku and ozon_sku not in discovered_skus:
                    discovered_skus.append(ozon_sku)

                our_info = all_products_map.get(our_sku) or matched_our_rows.get(our_sku) or {}
                if our_sku and our_info and our_sku not in matched_our_rows:
                    matched_our_rows[our_sku] = our_info

                ozon_url = build_ozon_product_url(ozon_sku)
                search_hint = ozon_offer or barcode or our_sku
                search_url = (
                    f"https://www.ozon.ru/search/?text={urllib.parse.quote_plus(search_hint)}"
                    if search_hint
                    else ""
                )

                cards.append({
                    "wb_link_id": _clean_id_str(row.get(col_id)) if col_id else "",
                    "our_sku": our_sku,
                    "our_name": our_info.get("name") or wb_name,
                    "our_price": our_info.get("price"),
                    "latest_sale_price": our_info.get("latest_sale_price"),
                    "latest_sale_date": our_info.get("latest_sale_date", ""),
                    "ozon_offer_id": ozon_offer,
                    "ozon_id": ozon_id,
                    "ozon_sku": ozon_sku,
                    "barcode": barcode,
                    "fbo": fbo_val,
                    "ozon_url": ozon_url,
                    "search_url": search_url,
                    "title": wb_name or our_info.get("name") or "",
                    "seller": "",
                    "brand": "",
                    "image_url": "",
                    "current_price": None,
                    "ozon_card_price": None,
                    "old_price": None,
                    "discount_pct": None,
                    "promotion": "",
                    "good_price": False,
                    "availability": "",
                    "source_label": "MySQL · WBLink",
                    "last_checked": "",
                    "live_status": "mysql_only" if ozon_sku else "pending_sku",
                })

    # 2) Optional enrichment from o_sellers_product / competitor_products / competitor_observations
    extra_tables = [
        ("o_sellers_product", "MySQL · o_sellers_product"),
        ("competitor_products", "MySQL · competitor_products"),
        ("competitor_observations", "MySQL · competitor_observations"),
    ]
    extra_terms = list(
        dict.fromkeys(
            search_terms
            + discovered_skus
            + [c["ozon_id"] for c in cards if c.get("ozon_id")]
            + [c["ozon_offer_id"] for c in cards if c.get("ozon_offer_id")]
        )
    )[:14]

    for table_name, source_label in extra_tables:
        try:
            cols = load_table_columns(cache_key, _engine, table_name)
        except SQLAlchemyError:
            cols = []
        if not cols:
            continue
        tables_checked.append(f"{table_name} ({len(cols)} cols)")
        search_cols = [
            c for c in cols
            if any(
                k in str(c).lower()
                for k in (
                    "internal_id", "product_id", "sku", "ozon", "offer",
                    "article", "item", "link", "url", "name", "title", "barcode",
                )
            )
        ] or cols[:6]

        where_parts = []
        params = {}
        p_idx = 0
        for col in search_cols[:8]:
            col_sql = _safe_ident(col)
            for term in extra_terms[:8]:
                pname = f"p{p_idx}"
                p_idx += 1
                where_parts.append(f"CAST({col_sql} AS CHAR) LIKE :{pname}")
                params[pname] = f"%{term}%"
        if not where_parts:
            continue

        sql = text(
            f"SELECT * FROM {_safe_ident(table_name)} "
            f"WHERE {' OR '.join(where_parts)} LIMIT 40"
        )
        try:
            rows_df = pd.read_sql(sql, _engine, params=params)
        except SQLAlchemyError:
            continue
        if rows_df.empty:
            continue

        col_ozon_sku = _first_matching_col(cols, ("ozon_sku", "sku_ozon", "sku"))
        col_ozon_id = _first_matching_col(cols, ("ozon_id", "product_id", "item_id"))
        col_offer = _first_matching_col(cols, ("offer_id", "ozon", "article"))
        col_url = _first_matching_col(cols, ("ozon_url", "product_url", "url", "link"))
        col_our = _first_matching_col(cols, ("internal_id", "our_sku", "20bar_sku", "product"))
        col_title = _first_matching_col(cols, ("name", "title", "product_name"))
        col_seller = _first_matching_col(cols, ("seller", "seller_name", "competitor", "shop", "cabinet", "account"))
        col_brand = _first_matching_col(cols, ("brand", "manufacturer"))
        col_price = _first_matching_col(cols, ("current_price", "marketing_price", "ozon_price", "price"))
        col_card_price = _first_matching_col(cols, ("ozon_card_price", "card_price", "ozoncard"))
        col_old_price = _first_matching_col(cols, ("old_price", "base_price", "prev_price", "original_price"))
        col_discount = _first_matching_col(cols, ("discount_pct", "discount"))
        col_promo = _first_matching_col(cols, ("promotion", "promo", "action", "badge"))
        col_good_price = _first_matching_col(cols, ("good_price",))
        col_image = _first_matching_col(cols, ("image_url", "image", "photo", "img", "pic", "primary_image"))
        col_stock = _first_matching_col(cols, ("stock", "quantity", "qty", "availability", "in_stock"))
        col_checked = _first_matching_col(cols, ("last_checked", "updated_at", "checked_at", "date"))

        for _, row in rows_df.iterrows():
            raw_url = str(row.get(col_url) or "").strip() if col_url else ""
            raw_sku_val = _clean_id_str(row.get(col_ozon_sku)) if col_ozon_sku else ""
            raw_oid_val = _clean_id_str(row.get(col_ozon_id)) if col_ozon_id else ""
            raw_offer_val = _clean_id_str(row.get(col_offer)) if col_offer else ""
            ozon_sku = _extract_ozon_sku_from_text(raw_url) or _extract_ozon_sku_from_text(raw_sku_val)
            if ozon_sku and ozon_sku not in discovered_skus:
                discovered_skus.append(ozon_sku)

            cur_price = _clean_price_number(row.get(col_price)) if col_price else None
            card_price = _clean_price_number(row.get(col_card_price)) if col_card_price else None
            old_price = _clean_price_number(row.get(col_old_price)) if col_old_price else None
            disc = _clean_price_number(row.get(col_discount)) if col_discount else None
            if disc is None and cur_price and old_price and old_price > cur_price:
                disc = round((old_price - cur_price) / old_price * 100)

            row_title = str(row.get(col_title) or "").strip() if col_title else ""
            row_seller = str(row.get(col_seller) or "").strip() if col_seller else ""
            row_brand = str(row.get(col_brand) or "").strip() if col_brand else ""
            row_img = str(row.get(col_image) or "").strip() if col_image else ""
            row_promo = str(row.get(col_promo) or "").strip() if col_promo else ""
            row_checked = str(row.get(col_checked) or "").strip() if col_checked else ""

            # Try merging into an existing WBLink card first
            merged_into_wb = False
            for wc in cards:
                if (
                    (ozon_sku and wc.get("ozon_sku") == ozon_sku)
                    or (raw_oid_val and wc.get("ozon_id") == raw_oid_val)
                    or (raw_offer_val and wc.get("ozon_offer_id") and raw_offer_val.casefold() == wc["ozon_offer_id"].casefold())
                ):
                    merged_into_wb = True
                    if not wc.get("title") and row_title:
                        wc["title"] = row_title
                    if not wc.get("seller") and row_seller:
                        wc["seller"] = row_seller
                    if not wc.get("brand") and row_brand:
                        wc["brand"] = row_brand
                    if not wc.get("image_url") and row_img:
                        wc["image_url"] = row_img
                    if cur_price and not wc.get("current_price"):
                        wc["current_price"] = cur_price
                    if card_price and not wc.get("ozon_card_price"):
                        wc["ozon_card_price"] = card_price
                    if old_price and not wc.get("old_price"):
                        wc["old_price"] = old_price
                    if disc and not wc.get("discount_pct"):
                        wc["discount_pct"] = int(disc)
                    if row_promo and not wc.get("promotion"):
                        wc["promotion"] = row_promo
                    if row_checked and not wc.get("last_checked"):
                        wc["last_checked"] = row_checked
                    if source_label not in wc["source_label"]:
                        wc["source_label"] = f"{wc['source_label']} + {table_name}"
                    break

            if merged_into_wb:
                continue

            our_sku = _clean_id_str(row.get(col_our)) if col_our else ""
            if not our_sku and len(matched_our_rows) == 1:
                our_sku = next(iter(matched_our_rows))
            our_info = all_products_map.get(our_sku) or matched_our_rows.get(our_sku) or {}
            ozon_url = raw_url if raw_url.startswith("http") else build_ozon_product_url(ozon_sku)

            stock_raw = row.get(col_stock) if col_stock else None
            availability = ""
            if stock_raw is not None and not (isinstance(stock_raw, float) and pd.isna(stock_raw)):
                st_str = str(stock_raw).strip()
                num_st = _clean_price_number(st_str)
                if st_str.lower() in ("0", "false", "no", "unavailable", "нет", "нет в наличии"):
                    availability = "unavailable"
                elif num_st is not None and num_st > 0:
                    availability = f"in_stock ({int(num_st)})"
                elif st_str:
                    availability = st_str

            cards.append({
                "wb_link_id": "",
                "our_sku": our_sku,
                "our_name": our_info.get("name") or row_title,
                "our_price": our_info.get("price"),
                "latest_sale_price": our_info.get("latest_sale_price"),
                "latest_sale_date": our_info.get("latest_sale_date", ""),
                "ozon_offer_id": raw_offer_val,
                "ozon_id": raw_oid_val,
                "ozon_sku": ozon_sku or raw_sku_val,
                "barcode": "",
                "fbo": "",
                "ozon_url": ozon_url,
                "search_url": f"https://www.ozon.ru/search/?text={urllib.parse.quote_plus(our_sku or ozon_sku or query_text)}",
                "title": row_title,
                "seller": row_seller,
                "brand": row_brand,
                "image_url": row_img,
                "current_price": cur_price,
                "ozon_card_price": card_price,
                "old_price": old_price,
                "discount_pct": int(disc) if disc is not None else None,
                "promotion": row_promo,
                "good_price": bool(row.get(col_good_price)) if col_good_price and pd.notna(row.get(col_good_price)) else False,
                "availability": availability,
                "source_label": source_label,
                "last_checked": row_checked,
                "live_status": "mysql_only",
            })

    return {
        "cards": cards,
        "ozon_skus": discovered_skus[:8],
        "matched_our_skus": list(matched_our_rows.values()),
        "sale_price_map": sale_price_map,
        "tables_checked": tables_checked,
    }


def _scan_json_for_ozon_fields(obj: object, result: dict) -> None:
    """Recursively inspect Ozon widgetStates JSON payloads for public price/seller/image/promo fields."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if kl in ("cardprice", "ozoncardprice") and not result.get("ozon_card_price"):
                p = _clean_price_number(v)
                if p:
                    result["ozon_card_price"] = p
            elif kl in ("price", "finalprice") and not result.get("current_price"):
                p = _clean_price_number(v)
                if p:
                    result["current_price"] = p
            elif kl in ("originalprice", "oldprice") and not result.get("old_price"):
                p = _clean_price_number(v)
                if p:
                    result["old_price"] = p
            elif kl in ("coverimage", "imageurl") and isinstance(v, str) and v.startswith("http") and not result.get("image_url"):
                result["image_url"] = v
            elif kl in ("sellername",) and isinstance(v, str) and v.strip() and not result.get("seller"):
                result["seller"] = v.strip()
            elif kl == "title" and isinstance(v, str) and v.strip():
                if any(tag in v.lower() for tag in ("хорошая цена", "good price")):
                    result["good_price"] = True
                elif any(tag in v.lower() for tag in ("распродажа", "акция", "скидк", "sale", "суперцена", "баллы")):
                    if not result.get("promotion"):
                        result["promotion"] = v.strip()[:48]
            elif kl in ("isoutofstock", "outofstock") and v is True:
                result["availability"] = "unavailable"
            elif kl == "name" and isinstance(v, str) and v.strip():
                if obj.get("sellerId") or obj.get("rating") is not None:
                    if not result.get("seller"):
                        result["seller"] = v.strip()
            _scan_json_for_ozon_fields(v, result)
    elif isinstance(obj, list):
        for item in obj:
            _scan_json_for_ozon_fields(item, result)


def _ozon_http_error_detail(stage: str, exc: urllib.error.HTTPError) -> str:
    """Describe the failed public request and safe redirect metadata for diagnostics."""
    detail = f"{stage}: HTTP {exc.code}"
    location = ""
    try:
        location = str(exc.headers.get("Location") or "").strip() if exc.headers else ""
    except Exception:
        location = ""
    if location:
        try:
            target = urllib.parse.urlsplit(urllib.parse.urljoin(exc.geturl(), location))
            host = target.hostname or "unknown-host"
            path = target.path or "/"
            # Deliberately omit query strings and fragments: redirect URLs may contain tokens.
            detail += f" (redirect target: {host}{path[:100]})"
        except Exception:
            detail += " (redirect target present but could not be parsed)"
    else:
        detail += " (no Location header)"
    return detail[:180]


@st.cache_data(ttl=60, show_spinner=False)
def fetch_ozon_public_card(sku_or_url: str) -> dict:
    """Best-effort public Ozon listing read (no CAPTCHA/anti-bot bypass)."""
    sku = _extract_ozon_sku_from_text(sku_or_url)
    if not sku:
        return {"ozon_sku": "", "live_status": "invalid", "error": "Invalid Ozon SKU"}

    ozon_url = build_ozon_product_url(sku)
    if not ozon_url:
        return {"ozon_sku": "", "live_status": "invalid", "error": "Invalid Ozon SKU"}
    result: dict = {
        "ozon_sku": sku,
        "ozon_url": ozon_url,
        "title": "",
        "seller": "",
        "brand": "",
        "image_url": "",
        "current_price": None,
        "ozon_card_price": None,
        "old_price": None,
        "discount_pct": None,
        "promotion": "",
        "good_price": False,
        "availability": "",
        "source_label": "Live ozon.ru",
        "last_checked": datetime.now().strftime("%d.%m %H:%M"),
        "live_status": "ok",
        "error": "",
    }
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Accept": "application/json, text/html;q=0.9,*/*;q=0.8",
        "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8",
    }

    api_url = f"https://www.ozon.ru/api/entrypoint-api.bx/page/json/v2?url=/product/{sku}/"
    try:
        req = urllib.request.Request(api_url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
        widget_states = payload.get("widgetStates") or {}
        if isinstance(widget_states, dict):
            for w_key, w_raw in widget_states.items():
                if not isinstance(w_raw, str):
                    continue
                try:
                    w_obj = json.loads(w_raw)
                except ValueError:
                    continue
                if "webProductHeading" in w_key and isinstance(w_obj, dict):
                    result["title"] = str(w_obj.get("title") or result["title"]).strip()
                if "webGallery" in w_key and isinstance(w_obj, dict):
                    cover = w_obj.get("coverImage")
                    if isinstance(cover, str) and cover.startswith("http"):
                        result["image_url"] = cover
                    elif isinstance(w_obj.get("images"), list) and w_obj["images"]:
                        first_img = w_obj["images"][0]
                        if isinstance(first_img, dict) and str(first_img.get("src", "")).startswith("http"):
                            result["image_url"] = str(first_img["src"])
                _scan_json_for_ozon_fields(w_obj, result)
        seo = payload.get("seo") or {}
        if isinstance(seo, dict):
            if not result["title"] and seo.get("title"):
                result["title"] = str(seo["title"]).strip()
            for scr in seo.get("script") or []:
                if isinstance(scr, dict) and scr.get("innerHTML"):
                    try:
                        ld = json.loads(scr["innerHTML"])
                        if isinstance(ld, dict):
                            if not result["title"] and ld.get("name"):
                                result["title"] = str(ld["name"]).strip()
                            if not result["brand"] and isinstance(ld.get("brand"), dict):
                                result["brand"] = str(ld["brand"].get("name") or "").strip()
                            if not result["image_url"] and ld.get("image"):
                                img_val = ld["image"][0] if isinstance(ld["image"], list) else ld["image"]
                                if isinstance(img_val, str) and img_val.startswith("http"):
                                    result["image_url"] = img_val
                            offers = ld.get("offers")
                            if isinstance(offers, dict):
                                if not result["current_price"]:
                                    result["current_price"] = _clean_price_number(offers.get("price"))
                                avail = str(offers.get("availability") or "")
                                if "InStock" in avail and not result["availability"]:
                                    result["availability"] = "in_stock"
                                elif "OutOfStock" in avail:
                                    result["availability"] = "unavailable"
                    except ValueError:
                        pass
    except urllib.error.HTTPError as exc:
        result["live_status"] = "blocked" if exc.code in (403, 429) else "error"
        result["error"] = _ozon_http_error_detail("Ozon API", exc)
    except Exception as exc:
        result["live_status"] = "error"
        result["error"] = f"Ozon API: {str(exc)[:65]}"

    if result["live_status"] not in ("blocked", "invalid") and not result["current_price"]:
        try:
            req_html = urllib.request.Request(ozon_url, headers=headers)
            with urllib.request.urlopen(req_html, timeout=12) as resp_h:
                page_html = resp_h.read().decode("utf-8", errors="replace")

            # Extract metadata independently: a title may exist even when price is absent.
            meta_patterns = {
                "title": r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
                "image_url": r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
                "current_price": r'<meta[^>]+property=["\']product:price:amount["\'][^>]+content=["\']([^"\']+)["\']',
            }
            for target, pattern in meta_patterns.items():
                match = re.search(pattern, page_html, re.I)
                if match:
                    value = html.unescape(match.group(1)).strip()
                    if target == "current_price":
                        result[target] = _clean_price_number(value) or result[target]
                    elif not result[target]:
                        result[target] = value

            # Read public JSON-LD Product/Offer price data if present.
            for script_match in re.finditer(r'<script\b[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', page_html, re.I | re.S):
                try:
                    ld_obj = json.loads(html.unescape(script_match.group(1)).strip())
                except (TypeError, ValueError):
                    continue
                _scan_json_for_ozon_fields(ld_obj, result)
                offer_items = ld_obj.get("offers") if isinstance(ld_obj, dict) else None
                for offer in (offer_items if isinstance(offer_items, list) else [offer_items]):
                    if isinstance(offer, dict) and not result["current_price"]:
                        result["current_price"] = _clean_price_number(offer.get("price"))
        except urllib.error.HTTPError as exc:
            result["live_status"] = "blocked" if exc.code in (403, 429) else "error"
            result["error"] = _ozon_http_error_detail("Ozon product page", exc)
        except Exception as exc:
            if not result["current_price"]:
                result["live_status"] = "error"
                result["error"] = f"Ozon product page: {str(exc)[:55]}"

    if not result["availability"] and result["current_price"]:
        result["availability"] = "in_stock"
    if result["current_price"] and result["old_price"] and result["old_price"] > result["current_price"]:
        result["discount_pct"] = round((result["old_price"] - result["current_price"]) / result["old_price"] * 100)
    if not result["current_price"] and result["live_status"] == "ok":
        result["live_status"] = "price_not_found"
        result["error"] = "Ozon page loaded, but no public price field was found"
    return result


def _extract_search_tiles_recursive(obj: object, items: list[dict], seen_skus: set[str]) -> None:
    """Parse public Ozon search tile objects from widgetStates JSON without bypassing protections."""
    if len(items) >= 10:
        return
    if isinstance(obj, dict):
        action = obj.get("action")
        link_str = ""
        if isinstance(action, dict) and isinstance(action.get("link"), str):
            link_str = action["link"]
        elif isinstance(obj.get("link"), str):
            link_str = obj["link"]
        sku = _extract_ozon_sku_from_text(link_str) if "/product/" in link_str else ""
        if sku and sku not in seen_skus:
            tile_info: dict = {
                "ozon_sku": sku,
                "ozon_url": build_ozon_product_url(sku),
                "title": "",
                "seller": "",
                "brand": "",
                "image_url": "",
                "current_price": None,
                "ozon_card_price": None,
                "old_price": None,
                "discount_pct": None,
                "promotion": "",
                "good_price": False,
                "availability": "in_stock",
                "source_label": "Ozon Search",
                "last_checked": datetime.now().strftime("%d.%m %H:%M"),
                "live_status": "ok",
            }
            _scan_json_for_ozon_fields(obj, tile_info)
            # Extract text atoms often used in Ozon tile mainState
            main_state = obj.get("mainState")
            if isinstance(main_state, list):
                for st_item in main_state:
                    if not isinstance(st_item, dict):
                        continue
                    atom = st_item.get("atom")
                    if isinstance(atom, dict):
                        txt_atom = atom.get("textAtom")
                        if isinstance(txt_atom, dict) and isinstance(txt_atom.get("text"), str):
                            tval = txt_atom["text"].strip()
                            if tval and not tile_info["title"] and len(tval) >= 8 and "₽" not in tval:
                                tile_info["title"] = tval
                        price_atom = atom.get("priceV2") or atom.get("price")
                        if isinstance(price_atom, dict):
                            _scan_json_for_ozon_fields(price_atom, tile_info)
            if tile_info["current_price"] and tile_info["old_price"] and tile_info["old_price"] > tile_info["current_price"]:
                tile_info["discount_pct"] = round((tile_info["old_price"] - tile_info["current_price"]) / tile_info["old_price"] * 100)
            if tile_info["title"] or tile_info["current_price"]:
                seen_skus.add(sku)
                items.append(tile_info)
                return
        for v in obj.values():
            _extract_search_tiles_recursive(v, items, seen_skus)
    elif isinstance(obj, list):
        for elem in obj:
            _extract_search_tiles_recursive(elem, items, seen_skus)


@st.cache_data(ttl=300, show_spinner=False)
def fetch_ozon_public_search(query_text: str) -> dict:
    """Best-effort public Ozon catalog search by ID/SKU/article/name (zero anti-bot bypass)."""
    clean_q = str(query_text or "").strip()
    search_url = f"https://www.ozon.ru/search/?text={urllib.parse.quote_plus(clean_q)}" if clean_q else "https://www.ozon.ru/"
    if not clean_q:
        return {"status": "empty", "error": "", "search_url": search_url, "items": []}

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        "Accept": "application/json, text/html;q=0.9,*/*;q=0.8",
        "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8",
    }
    encoded_path = urllib.parse.quote(f"/search/?text={clean_q}", safe="/?=&")
    api_url = f"https://www.ozon.ru/api/entrypoint-api.bx/page/json/v2?url={encoded_path}"
    items: list[dict] = []
    seen_skus: set[str] = set()
    status = "ok"
    err_msg = ""

    try:
        req = urllib.request.Request(api_url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
        widget_states = payload.get("widgetStates") or {}
        if isinstance(widget_states, dict):
            for w_key, w_raw in widget_states.items():
                if not isinstance(w_raw, str):
                    continue
                if "searchResults" not in w_key and "tile" not in w_key.lower():
                    continue
                try:
                    w_obj = json.loads(w_raw)
                except ValueError:
                    continue
                _extract_search_tiles_recursive(w_obj, items, seen_skus)
        if not items:
            status = "blocked"
            err_msg = "No public search tiles returned (rate-limit / antibot)"
    except urllib.error.HTTPError as exc:
        status = "blocked" if exc.code in (403, 429) else "error"
        err_msg = f"HTTP {exc.code}"
    except Exception as exc:
        status = "error"
        err_msg = str(exc)[:80]

    return {"status": status, "error": err_msg, "search_url": search_url, "items": items}


def compute_price_drop_flags(card: dict, drop_threshold_pct: float = 5.0) -> dict:
    """Compare live Ozon buyer price / Ozon Card / recent Sale against 20BAR Product.price."""
    our_p = _clean_price_number(card.get("our_price"))
    cur_p = _clean_price_number(card.get("current_price"))
    card_p = _clean_price_number(card.get("ozon_card_price"))
    sale_p = _clean_price_number(card.get("latest_sale_price"))

    flag_level = "unknown"
    diff_rub = None
    diff_pct = None

    if our_p and cur_p:
        diff_rub = cur_p - our_p
        diff_pct = round((diff_rub / our_p) * 100.0, 1)
        if cur_p < our_p * (1.0 - max(0.0, float(drop_threshold_pct)) / 100.0):
            flag_level = "ozon_lower"
        elif cur_p < our_p:
            flag_level = "ozon_slightly_lower"
        elif card_p and card_p < our_p * (1.0 - max(0.0, float(drop_threshold_pct)) / 100.0):
            flag_level = "card_lower"
        else:
            flag_level = "ok"
    elif our_p and card_p:
        diff_rub = card_p - our_p
        diff_pct = round((diff_rub / our_p) * 100.0, 1)
        if card_p < our_p * (1.0 - max(0.0, float(drop_threshold_pct)) / 100.0):
            flag_level = "card_lower"
        else:
            flag_level = "ok"
    elif our_p and sale_p:
        diff_rub = sale_p - our_p
        diff_pct = round((diff_rub / our_p) * 100.0, 1)
        if sale_p < our_p * (1.0 - max(0.0, float(drop_threshold_pct)) / 100.0):
            flag_level = "sale_lower"

    out = dict(card)
    out["drop_flag"] = flag_level
    out["diff_vs_product_rub"] = diff_rub
    out["diff_vs_product_pct"] = diff_pct
    return out


def merge_ozon_cards(
    mysql_cards: list[dict],
    live_cards: list[dict],
    products_df: pd.DataFrame,
    drop_threshold_pct: float = 5.0,
) -> list[dict]:
    """Combine WBLink/MySQL rows with live Ozon card data and compute Product.price drop flags."""
    live_by_sku = {c["ozon_sku"]: c for c in live_cards if c.get("ozon_sku")}
    merged: list[dict] = []
    seen_skus: set[str] = set()

    for m in mysql_cards:
        c = dict(m)
        sku = str(c.get("ozon_sku") or "").strip()
        if sku and sku in live_by_sku:
            lv = live_by_sku[sku]
            seen_skus.add(sku)
            c["live_status"] = lv.get("live_status", "ok")
            c["live_error"] = lv.get("error", "")
            if lv.get("live_status") == "ok":
                c["source_label"] = f"{c.get('source_label', 'MySQL')} + Live ozon.ru"
                for field in ("title", "seller", "brand", "image_url", "promotion", "availability", "ozon_url"):
                    if lv.get(field) and (field != "title" or not c.get("title")):
                        c[field] = lv[field]
                if lv.get("title") and "WBLink" in str(c.get("source_label", "")):
                    c["title"] = lv["title"]
                for num_field in ("current_price", "ozon_card_price", "old_price", "discount_pct"):
                    if lv.get(num_field) is not None:
                        c[num_field] = lv[num_field]
                if lv.get("good_price"):
                    c["good_price"] = True
                if lv.get("last_checked"):
                    c["last_checked"] = lv["last_checked"]
        merged.append(compute_price_drop_flags(c, drop_threshold_pct))

    for sku, lv in live_by_sku.items():
        if sku not in seen_skus:
            merged.append(compute_price_drop_flags(dict(lv), drop_threshold_pct))

    return merged


def render_ozon_card_html(container, card: dict, tr_fn, drop_threshold_pct: float = 5.0) -> None:
    """Render one Ozon product card with WBLink metadata, live Ozon price vs Product.price, and drop flags."""
    sku = str(card.get("ozon_sku") or "").strip()
    ozon_id = str(card.get("ozon_id") or "").strip()
    offer_id = str(card.get("ozon_offer_id") or "").strip()
    barcode = str(card.get("barcode") or "").strip()
    fbo_val = str(card.get("fbo") or "").strip()

    display_id = f"Ozon SKU #{sku}" if sku else (f"ozon_id #{ozon_id}" if ozon_id else f"OZON: {offer_id or '—'}")
    title = str(card.get("title") or card.get("our_name") or tr_fn(f"Карточка {display_id}", f"Listing {display_id}"))
    seller = str(card.get("seller") or ("20BAR · WBLink" if card.get("wb_link_id") else "—"))
    brand = str(card.get("brand") or "").strip()
    seller_line = f"{seller} · {brand}" if brand else seller
    img_url = str(card.get("image_url") or "").strip()
    ozon_url = str(card.get("ozon_url") or "").strip()
    search_url = str(card.get("search_url") or "").strip()
    source_label = str(card.get("source_label") or "MySQL")

    if img_url.startswith("http"):
        thumb_html = (
            f'<img src="{html.escape(img_url)}" alt="" class="ozon-card-thumb" '
            f'onerror="this.style.display=\'none\';" />'
        )
    else:
        thumb_html = '<div class="ozon-card-thumb">📦</div>'

    avail = str(card.get("availability") or "").lower()
    if card.get("live_status") == "pending_sku":
        avail_badge = f'<span class="ozon-card-badge" style="background:#FEF3C7;color:#B45309;">{html.escape(tr_fn("Нет ozon_sku", "Pending ozon_sku"))}</span>'
    elif "unavailable" in avail or "нет" in avail:
        avail_badge = f'<span class="ozon-card-badge" style="background:#F1F5F9;color:#475569;">{html.escape(tr_fn("Нет в наличии", "Unavailable"))}</span>'
    elif avail:
        avail_badge = f'<span class="ozon-card-badge" style="background:#DCFCE7;color:#15803D;">{html.escape(tr_fn("В наличии", "In stock"))}</span>'
    else:
        avail_badge = f'<span class="ozon-card-badge" style="background:#EFF6FF;color:#1D4ED8;">{html.escape(source_label)}</span>'

    cur_p = _clean_price_number(card.get("current_price"))
    card_p = _clean_price_number(card.get("ozon_card_price"))
    old_p = _clean_price_number(card.get("old_price"))
    disc = card.get("discount_pct")
    our_p = _clean_price_number(card.get("our_price"))
    sale_p = _clean_price_number(card.get("latest_sale_price"))
    sale_dt = str(card.get("latest_sale_date") or "").strip()

    if cur_p:
        cur_txt = f"{cur_p:,.0f} ₽".replace(",", " ")
    elif card.get("live_status") == "blocked":
        cur_txt = tr_fn("Ozon ограничил запрос", "Ozon request blocked")
    elif card.get("live_status") == "error":
        cur_txt = tr_fn("Ошибка загрузки цены", "Price request failed")
    elif card.get("live_status") == "price_not_found":
        cur_txt = tr_fn("Цена не найдена в открытых данных", "Price not found in public data")
    else:
        cur_txt = tr_fn("Цена Ozon пока недоступна", "Ozon price unavailable")
    old_txt = f'<span style="color:#94A3B8;text-decoration:line-through;font-size:0.8rem;margin-left:8px;">{old_p:,.0f} ₽</span>'.replace(",", " ") if old_p else ""
    disc_txt = f'<span class="ozon-card-badge" style="background:#FEE2E2;color:#B91C1C;">-{int(disc)}%</span>' if disc else ""
    ozon_card_txt = f"{card_p:,.0f} ₽".replace(",", " ") if card_p else "—"

    badges_html = ""
    promo = str(card.get("promotion") or "").strip()
    if promo:
        badges_html += f'<span class="ozon-card-badge" style="background:#EEF2FF;color:#4338CA;margin-right:6px;">{html.escape(promo)}</span>'
    if card.get("good_price"):
        badges_html += f'<span class="ozon-card-badge" style="background:#DCFCE7;color:#15803D;">{html.escape(tr_fn("Хорошая цена", "Good price"))}</span>'
    if not badges_html:
        badges_html = f'<span style="font-size:0.72rem;color:#94A3B8;">{html.escape(tr_fn("Нет метки акции", "No promo badge detected"))}</span>'

    # WBLink bridge details line
    wb_meta_parts = []
    if offer_id:
        wb_meta_parts.append(f"OZON: {offer_id}")
    if ozon_id:
        wb_meta_parts.append(f"ozon_id: {ozon_id}")
    if barcode:
        wb_meta_parts.append(f"ШК: {barcode}")
    if fbo_val:
        wb_meta_parts.append(f"FBO: {fbo_val}")
    wb_meta_html = (
        f'<div style="font-size:0.71rem;color:#475569;margin-top:3px;font-family:monospace;">{html.escape(" · ".join(wb_meta_parts))}</div>'
        if wb_meta_parts
        else ""
    )

    # Side-by-side Product.price vs Ozon Buyer Price + Sale Price
    our_p_txt = f"{our_p:,.0f} ₽".replace(",", " ") if our_p else "—"
    sale_p_txt = f"{sale_p:,.0f} ₽ ({sale_dt})".replace(",", " ") if sale_p else "—"
    our_sku = str(card.get("our_sku") or "").strip()

    cmp_html = (
        f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;font-size:0.74rem;margin-bottom:8px;padding:8px 10px;background:#FFFFFF;border:1px solid #E2E8F0;border-radius:10px;">'
        f'  <div><div style="color:#64748B;">{html.escape(tr_fn("Product.price (20BAR)", "Product.price (20BAR)"))}</div><strong style="color:#0F1E36;font-size:0.84rem;">{html.escape(our_p_txt)}</strong></div>'
        f'  <div><div style="color:#64748B;">{html.escape(tr_fn("Посл. заказ Sale", "Latest Sale price"))}</div><strong style="color:#334155;font-size:0.82rem;">{html.escape(sale_p_txt)}</strong></div>'
        f'</div>'
    ) if (our_sku or our_p or sale_p) else ""

    # Explicit price-drop / auto-action flag banner
    drop_flag = str(card.get("drop_flag") or "unknown")
    d_rub = card.get("diff_vs_product_rub")
    d_pct = card.get("diff_vs_product_pct")
    drop_banner = ""
    if drop_flag == "ozon_lower" and d_rub is not None and d_pct is not None:
        drop_banner = (
            f'<div class="ozon-drop-flag">'
            f'🚨 {html.escape(tr_fn(f"Ozon снизил цену ниже Product.price: {d_rub:,.0f} ₽ ({d_pct:+.1f}%) · Возможна авто-акция / СПП", f"Ozon price below Product.price: {d_rub:,.0f} ₽ ({d_pct:+.1f}%) · Action / Co-investment"))}'.replace(",", " ")
            + f'</div>'
        )
    elif drop_flag == "ozon_slightly_lower" and d_rub is not None and d_pct is not None:
        drop_banner = (
            f'<div class="ozon-warn-flag">'
            f'⚠️ {html.escape(tr_fn(f"Цена Ozon чуть ниже Product.price: {d_rub:,.0f} ₽ ({d_pct:+.1f}%)", f"Ozon price slightly below Product.price: {d_rub:,.0f} ₽ ({d_pct:+.1f}%)"))}'.replace(",", " ")
            + f'</div>'
        )
    elif drop_flag == "card_lower" and d_rub is not None and d_pct is not None:
        drop_banner = (
            f'<div class="ozon-warn-flag">'
            f'💳 {html.escape(tr_fn(f"Цена по Ozon Карте ниже Product.price на {abs(d_rub):,.0f} ₽ ({d_pct:+.1f}%)", f"Ozon Card price is {abs(d_rub):,.0f} ₽ ({d_pct:+.1f}%) below Product.price"))}'.replace(",", " ")
            + f'</div>'
        )
    elif drop_flag == "sale_lower" and d_rub is not None and d_pct is not None:
        drop_banner = (
            f'<div class="ozon-warn-flag">'
            f'📉 {html.escape(tr_fn(f"Живой ответ Ozon недоступен, но по заказам Sale цена была ниже Product.price на {abs(d_rub):,.0f} ₽ ({d_pct:+.1f}%)", f"Live Ozon unavailable, but recent Sale orders closed {abs(d_rub):,.0f} ₽ ({d_pct:+.1f}%) below Product.price"))}'.replace(",", " ")
            + f'</div>'
        )
    elif drop_flag == "ok" and cur_p and our_p:
        drop_banner = (
            f'<div class="ozon-ok-flag">'
            f'✓ {html.escape(tr_fn("Цена витрины Ozon не ниже Product.price", "Ozon buyer price is at or above Product.price"))}'
            f'</div>'
        )

    status_note = ""
    if card.get("live_status") == "blocked":
        status_note = (
            f'<div style="font-size:0.72rem;color:#B45309;background:#FFFBEB;border:1px solid #FDE68A;border-radius:8px;padding:6px 8px;margin-bottom:8px;">'
            f'{html.escape(tr_fn("Ozon ограничил автоматический запрос с этого IP — проверьте реальную цену витрины по прямой ссылке ниже.", "Ozon rate-limited automated live fetch from this IP — open the direct link below to verify buyer price."))}'
            f'</div>'
        )
    elif card.get("live_status") == "pending_sku":
        status_note = (
            f'<div style="font-size:0.72rem;color:#475569;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px;padding:6px 8px;margin-bottom:8px;">'
            f'{html.escape(tr_fn("В WBLink заполнены ozon_id / OZON, но не указан публичный ozon_sku — воспользуйтесь поиском Ozon ниже.", "WBLink has ozon_id / OZON article but empty ozon_sku — use the Ozon search link below."))}'
            f'</div>'
        )
    elif card.get("live_status") in ("error", "price_not_found") and card.get("error"):
        status_note = (
            f'<div style="font-size:0.72rem;color:#64748B;margin-bottom:6px;">'
            f'{html.escape(tr_fn("Результат запроса Ozon:", "Ozon request result:"))} {html.escape(str(card.get("error")))}'
            f'</div>'
        )

    links_parts = []
    if ozon_url:
        links_parts.append(
            f'<a href="{html.escape(ozon_url)}" target="_blank" rel="noopener noreferrer" class="ozon-card-btn">{html.escape(tr_fn("Открыть на Ozon ↗", "Open on Ozon ↗"))}</a>'
        )
    if search_url:
        links_parts.append(
            f'<a href="{html.escape(search_url)}" target="_blank" rel="noopener noreferrer" class="ozon-card-btn">{html.escape(tr_fn("Найти в поиске Ozon ↗", "Search on Ozon ↗"))}</a>'
        )
    links_html = " · ".join(links_parts) if links_parts else f'<span style="font-size:0.72rem;color:#94A3B8;">{html.escape(tr_fn("Нет ссылки", "No URL"))}</span>'

    container.markdown(
        f'<div class="ozon-card">'
        f'  <div class="ozon-card-head">'
        f'    {thumb_html}'
        f'    <div style="min-width:0;flex:1;">'
        f'      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:4px;">'
        f'        <span class="ozon-card-badge" style="background:#F1F5F9;color:#334155;">{html.escape(display_id)}</span>'
        f'        {avail_badge}'
        f'      </div>'
        f'      <div style="font-size:0.86rem;font-weight:700;color:#0F1E36;line-height:1.3;margin-bottom:3px;">{html.escape(title)}</div>'
        f'      <div style="font-size:0.75rem;color:#64748B;">{html.escape(tr_fn("Продавец / источник:", "Seller / store:"))} <strong style="color:#334155;">{html.escape(seller_line)}</strong></div>'
        f'      {wb_meta_html}'
        f'    </div>'
        f'  </div>'
        f'  <div class="ozon-card-price-box">'
        f'    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">'
        f'      <div><span style="font-size:1.12rem;font-weight:700;color:#0F1E36;">{html.escape(cur_txt)}</span>{old_txt}</div>'
        f'      {disc_txt}'
        f'    </div>'
        f'    <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.78rem;padding-top:6px;border-top:1px solid #E2E8F0;margin-bottom:6px;">'
        f'      <span style="color:#475569;">{html.escape(tr_fn("Цена с Ozon Картой:", "Ozon Card price:"))}</span>'
        f'      <strong style="color:#1664FF;">{html.escape(ozon_card_txt)}</strong>'
        f'    </div>'
        f'    <div>{badges_html}</div>'
        f'  </div>'
        f'  {cmp_html}'
        f'  {drop_banner}'
        f'  {status_note}'
        f'  <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;padding-top:6px;border-top:1px solid #F1F5F9;font-size:0.72rem;color:#64748B;">'
        f'    <span>{html.escape(source_label)}</span>'
        f'    <span>{links_html}</span>'
        f'  </div>'
        f'</div>',
        unsafe_allow_html=True,
    )


@st.cache_data(ttl=300, show_spinner=False)
def load_wblink_ozon_index(cache_key: str, _engine) -> dict:
    """Build deterministic mapping 20BAR internal_id -> ordered WBLink ozon_sku entries + URLs."""
    empty_res = {
        "by_product": {},
        "table_found": False,
        "has_ozon_sku": False,
        "row_count": 0,
    }
    try:
        wb_cols = load_table_columns(cache_key, _engine, "WBLink")
    except SQLAlchemyError:
        return empty_res
    if not wb_cols:
        return empty_res

    wb_lower = {str(c).lower(): str(c) for c in wb_cols}
    col_prod = wb_lower.get("product") or _first_matching_col(wb_cols, ("product", "internal_id"))
    col_sku = wb_lower.get("ozon_sku")
    if not col_prod or not col_sku:
        return {
            "by_product": {},
            "table_found": True,
            "has_ozon_sku": bool(col_sku),
            "row_count": 0,
        }

    col_id = wb_lower.get("id")
    col_offer = wb_lower.get("ozon")
    col_ozon_id = wb_lower.get("ozon_id")
    col_name = wb_lower.get("name")
    col_barcode = wb_lower.get("barcode")
    col_fbo = wb_lower.get("fbo")

    selected_cols = [c for c in (col_id, col_prod, col_sku, col_offer, col_ozon_id, col_name, col_barcode, col_fbo) if c]
    cols_sql = ", ".join(f"`{str(c).replace('`', '')}`" for c in selected_cols)
    order_sql = f" ORDER BY `{str(col_id).replace('`', '')}` ASC" if col_id else ""
    sql = text(f"SELECT {cols_sql} FROM `WBLink`{order_sql}")
    try:
        df = pd.read_sql(sql, _engine)
    except SQLAlchemyError:
        return empty_res

    by_product: dict[str, dict] = {}
    seen_sku_by_prod: dict[str, set[str]] = {}
    for _, row in df.iterrows():
        prod_id = _clean_id_str(row.get(col_prod))
        if not prod_id:
            continue
        bucket = by_product.setdefault(
            prod_id,
            {"primary_ozon_sku": "", "primary_ozon_url": "", "cards": [], "pending_rows": 0},
        )
        sku = _extract_ozon_sku_from_text(row.get(col_sku))
        if not sku:
            bucket["pending_rows"] += 1
            continue
        seen_set = seen_sku_by_prod.setdefault(prod_id, set())
        if sku in seen_set:
            continue
        seen_set.add(sku)
        url = build_ozon_product_url(sku)
        entry = {
            "wb_link_id": _clean_id_str(row.get(col_id)) if col_id else "",
            "our_sku": prod_id,
            "ozon_sku": sku,
            "ozon_url": url,
            "ozon_offer_id": _clean_id_str(row.get(col_offer)) if col_offer else "",
            "ozon_id": _clean_id_str(row.get(col_ozon_id)) if col_ozon_id else "",
            "barcode": _clean_id_str(row.get(col_barcode)) if col_barcode else "",
            "fbo": _clean_id_str(row.get(col_fbo)) if col_fbo else "",
            "title": str(row.get(col_name) or "").strip() if col_name else "",
        }
        bucket["cards"].append(entry)
        if not bucket["primary_ozon_sku"]:
            bucket["primary_ozon_sku"] = sku
            bucket["primary_ozon_url"] = url

    return {
        "by_product": by_product,
        "table_found": True,
        "has_ozon_sku": True,
        "row_count": len(df),
    }


def render_internal_sku_ozon_panel(
    internal_id: str,
    wb_index: dict,
    product_meta: dict | None,
    sale_price_map: dict,
    drop_flag_pct: float,
    tr_fn,
    key_prefix: str,
    default_fetch_parser: bool = True,
) -> None:
    """Display generated Ozon URL for internal_id (first ozon_sku by default + selector) and parser card preview."""
    iid = str(internal_id or "").strip()
    if not iid:
        return
    entry = (wb_index.get("by_product") or {}).get(iid, {})
    cards = entry.get("cards") or []
    pending_rows = int(entry.get("pending_rows") or 0)

    if not cards:
        msg = (
            tr_fn(
                f"Для товара {iid} в WBLink найдено строк без ozon_sku: {pending_rows}. Ссылка не создана, чтобы избежать битого URL.",
                f"Found {pending_rows} WBLink row(s) for {iid} with empty/NULL ozon_sku. No Ozon link was generated.",
            )
            if pending_rows > 0
            else tr_fn(
                f"Для товара {iid} пока нет заполненного ozon_sku в WBLink.",
                f"No populated ozon_sku in WBLink for {iid} yet.",
            )
        )
        search_url = f"https://www.ozon.ru/search/?text={urllib.parse.quote_plus(iid)}"
        st.info(msg)
        st.markdown(
            f'<a href="{html.escape(search_url)}" target="_blank" rel="noopener noreferrer" class="ozon-card-btn">{html.escape(tr_fn("Найти на Ozon по коду 20BAR ↗", "Search Ozon by 20BAR ID ↗"))}</a>',
            unsafe_allow_html=True,
        )
        return

    c_sel, c_live = st.columns([2.2, 1.3])
    with c_sel:
        if len(cards) > 1:
            sku_options = [c["ozon_sku"] for c in cards]
            label_by_sku = {
                c["ozon_sku"]: (
                    f"{c['ozon_sku']} · WBLink #{c['wb_link_id']}"
                    + (f" · {c['ozon_offer_id']}" if c.get("ozon_offer_id") else "")
                )
                for c in cards
            }
            chosen_sku = st.selectbox(
                tr_fn(
                    f"Ozon SKU из WBLink для {iid} (по умолчанию первый, всего {len(cards)})",
                    f"WBLink Ozon SKU for {iid} (first by default, {len(cards)} total)",
                ),
                options=sku_options,
                index=0,
                format_func=lambda s: label_by_sku.get(s, s),
                key=f"{key_prefix}_ozon_sku_sel_{iid}",
            )
            chosen_card = next((c for c in cards if c["ozon_sku"] == chosen_sku), cards[0])
        else:
            chosen_card = cards[0]
            st.caption(tr_fn(
                f"WBLink ozon_sku для {iid}: {chosen_card['ozon_sku']} (строка #{chosen_card.get('wb_link_id') or '—'})",
                f"WBLink ozon_sku for {iid}: {chosen_card['ozon_sku']} (row #{chosen_card.get('wb_link_id') or '—'})",
            ))
    with c_live:
        fetch_parser = st.checkbox(
            tr_fn("Загрузить превью парсером Ozon", "Load Ozon parser preview"),
            value=default_fetch_parser,
            key=f"{key_prefix}_parser_fetch_{iid}",
        )

    chosen_url = build_ozon_product_url(chosen_card.get("ozon_sku"))
    st.markdown(
        f'<div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;padding:8px 12px;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:10px;margin-bottom:8px;">'
        f'  <span style="font-size:0.78rem;color:#334155;"><strong>{html.escape(tr_fn("URL карточки Ozon:", "Ozon product URL:"))}</strong> <code>{html.escape(chosen_url)}</code></span>'
        f'  <a href="{html.escape(chosen_url)}" target="_blank" rel="noopener noreferrer" class="ozon-card-btn">{html.escape(tr_fn("Открыть на Ozon ↗", "Open on Ozon ↗"))}</a>'
        f'</div>',
        unsafe_allow_html=True,
    )

    sale_info = sale_price_map.get(iid, {}) if isinstance(sale_price_map, dict) else {}
    our_price = _clean_price_number((product_meta or {}).get("price"))
    our_name = str((product_meta or {}).get("name") or chosen_card.get("title") or iid)
    base_card = {
        "wb_link_id": chosen_card.get("wb_link_id", ""),
        "our_sku": iid,
        "our_name": our_name,
        "our_price": our_price,
        "latest_sale_price": sale_info.get("sale_price"),
        "latest_sale_date": sale_info.get("sale_date", ""),
        "ozon_offer_id": chosen_card.get("ozon_offer_id", ""),
        "ozon_id": chosen_card.get("ozon_id", ""),
        "ozon_sku": chosen_card.get("ozon_sku", ""),
        "barcode": chosen_card.get("barcode", ""),
        "fbo": chosen_card.get("fbo", ""),
        "ozon_url": chosen_url,
        "search_url": f"https://www.ozon.ru/search/?text={urllib.parse.quote_plus(chosen_card.get('ozon_offer_id') or iid)}",
        "title": chosen_card.get("title") or our_name,
        "seller": "",
        "brand": "",
        "image_url": "",
        "current_price": None,
        "ozon_card_price": None,
        "old_price": None,
        "discount_pct": None,
        "promotion": "",
        "good_price": False,
        "availability": "",
        "source_label": "MySQL · WBLink",
        "last_checked": "",
        "live_status": "mysql_only",
    }

    if fetch_parser:
        live_card = fetch_ozon_public_card(chosen_card["ozon_sku"])
        merged = merge_ozon_cards([base_card], [live_card], pd.DataFrame(), drop_flag_pct)
        display_card = merged[0]
    else:
        display_card = compute_price_drop_flags(base_card, drop_flag_pct)
    render_ozon_card_html(st, display_card, tr_fn, drop_flag_pct)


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


SIDEBAR_NAV_AND_FOOTER_BLOCK = r'''# ----------------------------- Main navigation (v1.5.8 Preview Sidebar) -----------------------------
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
# ----------------------------- 6 Competitor Monitor Pages (WBLink + Live Ozon + Parser Plan) -----------------------------
if nav_page.startswith("competitor_"):
    comp_products = products.drop_duplicates(subset=["internal_id"]).copy()
    comp_stock_num = pd.to_numeric(comp_products["current_stock"], errors="coerce").fillna(0)
    comp_in_stock = int((comp_stock_num > 0).sum())
    wb_ozon_index = load_wblink_ozon_index(db_cache_key, engine)
    comp_sale_price_map = compute_latest_sale_price_map(daily_raw)
    drop_flag_pct = float(st.session_state.get("comp_price_drop_flag_pct", 5))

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
                    "Отслеживайте предложения, цены и наличие товаров конкурентов на Ozon (реальные данные 20BAR + связи WBLink)",
                    "Track competitor offers, prices and availability on Ozon (live 20BAR MySQL data + WBLink card links)",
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
            tr("Подключена", "Connected") if wblink_cols else tr("Не найдена", "Not found"),
            tr("Таблица связей WBLink", "WBLink mapping table"),
            tr(f"Полей: {len(wblink_cols)} · o_sellers: {len(o_sellers_cols)}", f"Cols: {len(wblink_cols)} · o_sellers: {len(o_sellers_cols)}"),
            icon="🔗", icon_bg="#ECFDF5", icon_fg="#16A34A",
        )
        render_kpi_card_html(
            k4,
            tr("Подключено", "Connected") if comp_obs_cols else tr("Живой Ozon + Sale", "Live Ozon + Sale"),
            tr("Контроль цены Ozon", "Ozon price check"),
            tr("WBLink + ozon.ru + Sale", "WBLink + ozon.ru + Sale"),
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
                st.subheader(tr("Товары 20BAR для сопоставления с карточками Ozon", "20BAR catalog ready for Ozon card matching"))
            with th_right:
                st.button(
                    tr("Смотреть все →", "View all →"),
                    key="comp_overview_view_all",
                    on_click=go_to_page,
                    args=("competitor_products",),
                    width="stretch",
                )
            wb_map = wb_ozon_index.get("by_product") or {}
            ov_table = filtered_comp[["internal_id", "name", "zavod", "price", "current_stock", "total_qty"]].copy()
            ov_table["ozon_sku"] = ov_table["internal_id"].astype(str).map(
                lambda iid: (wb_map.get(str(iid).strip()) or {}).get("primary_ozon_sku") or None
            )
            ov_table["ozon_url"] = ov_table["internal_id"].astype(str).map(
                lambda iid: (wb_map.get(str(iid).strip()) or {}).get("primary_ozon_url") or None
            )
            ov_col_ozon_sku = tr("ozon_sku (первый)", "ozon_sku (default)")
            ov_col_ozon_url = tr("Карточка Ozon", "Ozon URL")
            ov_table = ov_table[["internal_id", "name", "ozon_sku", "ozon_url", "zavod", "price", "current_stock", "total_qty"]].rename(columns={
                "internal_id": tr("Наш SKU", "Our SKU"),
                "name": tr("Товар", "Product"),
                "ozon_sku": ov_col_ozon_sku,
                "ozon_url": ov_col_ozon_url,
                "zavod": tr("Поставщик / завод", "Supplier / plant"),
                "price": tr("Цена Product.price, ₽", "Product.price, ₽"),
                "current_stock": tr("Остаток 20BAR", "20BAR Stock"),
                "total_qty": tr("Общий остаток", "Total qty"),
            })
            st.dataframe(
                ov_table,
                width="stretch",
                hide_index=True,
                column_config={
                    ov_col_ozon_url: st.column_config.LinkColumn(
                        ov_col_ozon_url,
                        display_text=r"https://www\.ozon\.ru/product/(\d+)",
                    )
                },
            )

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
                det_left, det_right = st.columns([1.05, 1.4])
                with det_left:
                    st.markdown(f"**{sel_row.get('name') or sel_sku}**")
                    st.caption(f"SKU: {sel_sku} · {sel_row.get('zavod') or '—'}")
                    sel_stock = pd.to_numeric(pd.Series([sel_row.get("current_stock")]), errors="coerce").iloc[0]
                    avail_label = tr("🟢 В наличии", "🟢 In stock") if pd.notna(sel_stock) and sel_stock > 0 else tr("⚪ Нет в наличии", "⚪ Unavailable")
                    d1, d2 = st.columns(2)
                    d1.metric(tr("Базовая Product.price", "Base Product.price"), "—" if pd.isna(sel_row.get("price")) else f"{float(sel_row['price']):,.0f} ₽".replace(",", " "))
                    d2.metric(tr("Остаток 20BAR", "20BAR stock"), "—" if pd.isna(sel_stock) else f"{int(sel_stock)}")
                    st.write(f"**{tr('Наличие в базе:', 'Database availability:')}** {avail_label}")
                    render_internal_sku_ozon_panel(
                        sel_sku,
                        wb_ozon_index,
                        {"name": sel_row.get("name"), "price": sel_row.get("price")},
                        comp_sale_price_map,
                        drop_flag_pct,
                        tr,
                        key_prefix="comp_ov",
                        default_fetch_parser=True,
                    )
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
            f'<div class="preview-notice-banner">ℹ️ <span>{html.escape(tr("Только публично наблюдаемые данные. Product.price (каталог), фактические продажи Sale и живая цена витрины ozon.ru всегда разделяются явно.", "Publicly observable data only. Catalog Product.price, realized Sale prices, and live ozon.ru buyer prices are always displayed separately."))}</span></div>',
            unsafe_allow_html=True,
        )

    elif nav_page == "competitor_products":
        render_page_header(
            tr("Товары и карточки Ozon (WBLink + Поиск)", "Products & Ozon Cards (WBLink + Search)"),
            tr(
                "Введите код 20BAR (например TY5043), артикул OZON, штрихкод, ozon_sku или ссылку — все связанные карточки сгруппируются под своим SKU 20BAR и проверятся против Product.price.",
                "Enter a 20BAR SKU (e.g. TY5043), OZON article, barcode, ozon_sku, or URL — linked cards group under each 20BAR SKU with Ozon buyer prices compared side-by-side against Product.price.",
            ),
        )

        drop_flag_pct = float(st.session_state.get("comp_price_drop_flag_pct", 5))

        # Ozon Card Lookup by Item ID / WBLink / Ozon Search
        with st.container(border=True):
            st.subheader(tr("🔍 Поиск карточек Ozon через WBLink и каталог Ozon", "🔍 Ozon Card Lookup via WBLink & Ozon Search"))
            st.caption(tr(
                "Сравнивает базовую цену Product.price, последнюю реальную цену заказа Sale и живую цену покупателя на ozon.ru (включая акции и Ozon Карту).",
                "Compares MySQL Product.price, recent realized Sale order prices, and live ozon.ru buyer & Ozon Card prices to flag automatic Ozon price drops.",
            ))
            lk_c1, lk_c2, lk_c3, lk_c4 = st.columns([2.4, 1.05, 1.05, 1.0])
            with lk_c1:
                ozon_lookup_query = st.text_input(
                    tr("ID товара / WBLink OZON / Штрихкод / Ozon SKU / ссылка", "Item ID / OZON article / Barcode / Ozon SKU / URL"),
                    placeholder=tr("Например: TY5043, TYSL6144, Z2014, 2483840436 или ссылка Ozon", "e.g. TY5043, TYSL6144, Z2014, 2483840436, or Ozon URL"),
                    key="comp_ozon_card_lookup_input",
                    label_visibility="collapsed",
                )
            with lk_c2:
                fetch_live_ozon = st.checkbox(
                    tr("Цены с ozon.ru", "Live ozon.ru"),
                    value=True,
                    key="comp_ozon_live_fetch_toggle",
                )
            with lk_c3:
                include_ozon_search = st.checkbox(
                    tr("Поиск по Ozon", "Ozon search"),
                    value=True,
                    key="comp_ozon_search_toggle",
                )
            with lk_c4:
                lookup_clicked = st.button(
                    tr("Найти", "Search"),
                    key="comp_ozon_card_lookup_btn",
                    type="primary",
                    width="stretch",
                )

            sample_skus = [
                str(s).strip()
                for s in comp_products["internal_id"].dropna().head(5).tolist()
                if str(s).strip()
            ]
            f_row1, f_row2 = st.columns([2.2, 1.2])
            with f_row1:
                if sample_skus:
                    st.caption(tr(
                        f"Примеры кодов из Product: {', '.join(sample_skus)} (также работают артикул OZON, штрихкод и ozon_id из WBLink)",
                        f"Sample IDs from Product: {', '.join(sample_skus)} (WBLink OZON article, barcode, and ozon_id also supported)",
                    ))
            with f_row2:
                only_drops_filter = st.checkbox(
                    tr("Только со снижением цены Ozon", "Only flagged Ozon price drops"),
                    value=False,
                    key="comp_ozon_only_drops_toggle",
                )

            active_lookup_q = str(ozon_lookup_query or "").strip()
            if lookup_clicked and not active_lookup_q:
                st.warning(tr("Введите код товара 20BAR, артикул WBLink, штрихкод, Ozon SKU или ссылку Ozon.", "Enter a 20BAR SKU, WBLink article, barcode, Ozon SKU, or Ozon URL."))
            elif active_lookup_q:
                mysql_res = lookup_wblink_and_mysql_cards(
                    db_cache_key, engine, active_lookup_q, comp_products, daily_raw
                )
                raw_cards = list(mysql_res["cards"])

                # Deduplicate linked cards per 20BAR SKU by ozon_sku (preserving WBLink id ASC order so first stays first)
                grouped_raw: dict[str, list[dict]] = {}
                seen_sku_in_grp: dict[str, set[str]] = {}
                for c in raw_cards:
                    gkey = str(c.get("our_sku") or "").strip() or "__direct_ozon__"
                    c_sku = str(c.get("ozon_sku") or "").strip()
                    seen_g = seen_sku_in_grp.setdefault(gkey, set())
                    if c_sku:
                        if c_sku in seen_g:
                            continue
                        seen_g.add(c_sku)
                    grouped_raw.setdefault(gkey, []).append(c)

                show_all_group_cards = st.checkbox(
                    tr(
                        "Показывать все ozon_sku группы сразу (по умолчанию показан первый с переключением)",
                        "Show all ozon_sku cards per group (defaults to first with switcher)",
                    ),
                    value=False,
                    key="comp_ozon_show_all_group_cards",
                )

                # Determine which ozon_sku is selected in each 20BAR SKU group, then parse it live
                selected_sku_by_group: dict[str, str] = {}
                skus_to_fetch: list[str] = []
                for gkey, g_list in grouped_raw.items():
                    valid_skus = [str(c.get("ozon_sku") or "").strip() for c in g_list if c.get("ozon_sku")]
                    if valid_skus:
                        sel_state_key = f"comp_prod_sku_sel_{gkey}"
                        chosen_g_sku = str(st.session_state.get(sel_state_key) or valid_skus[0]).strip()
                        if chosen_g_sku not in valid_skus:
                            chosen_g_sku = valid_skus[0]
                        selected_sku_by_group[gkey] = chosen_g_sku
                        if chosen_g_sku not in skus_to_fetch:
                            skus_to_fetch.append(chosen_g_sku)
                        if show_all_group_cards:
                            for vs in valid_skus[:6]:
                                if vs not in skus_to_fetch:
                                    skus_to_fetch.append(vs)
                for ds in mysql_res.get("ozon_skus", []):
                    if ds and ds not in skus_to_fetch and len(skus_to_fetch) < 8:
                        skus_to_fetch.append(ds)

                live_cards: list[dict] = []
                if fetch_live_ozon and skus_to_fetch:
                    for target_sku in skus_to_fetch[:8]:
                        live_cards.append(fetch_ozon_public_card(target_sku))

                combined_cards = merge_ozon_cards(
                    raw_cards, live_cards, comp_products, drop_flag_pct
                )
                if only_drops_filter:
                    combined_cards = [
                        c for c in combined_cards
                        if c.get("drop_flag") in ("ozon_lower", "ozon_slightly_lower", "card_lower", "sale_lower")
                    ]

                ozon_search_res = (
                    fetch_ozon_public_search(active_lookup_q)
                    if include_ozon_search
                    else {"status": "disabled", "error": "", "search_url": f"https://www.ozon.ru/search/?text={urllib.parse.quote_plus(active_lookup_q)}", "items": []}
                )

                # Group linked cards by 20BAR SKU (WBLink.Product), keeping first ozon_sku first
                grouped_cards: dict[str, list[dict]] = {}
                seen_merged_sku: dict[str, set[str]] = {}
                for c in combined_cards:
                    gkey = str(c.get("our_sku") or "").strip() or "__direct_ozon__"
                    c_sku = str(c.get("ozon_sku") or "").strip()
                    seen_m = seen_merged_sku.setdefault(gkey, set())
                    if c_sku:
                        if c_sku in seen_m:
                            continue
                        seen_m.add(c_sku)
                    grouped_cards.setdefault(gkey, []).append(c)

                flagged_count = sum(
                    1 for c in combined_cards
                    if c.get("drop_flag") in ("ozon_lower", "ozon_slightly_lower", "card_lower", "sale_lower")
                )

                sm1, sm2, sm3, sm4 = st.columns(4)
                render_kpi_card_html(sm1, str(len([k for k in grouped_cards if k != "__direct_ozon__"])), tr("SKU 20BAR", "20BAR SKUs"), tr("Сгруппировано по Product", "Grouped by WBLink.Product"), icon="🏷️", icon_bg="#EFF6FF", icon_fg="#1664FF")
                render_kpi_card_html(sm2, str(len(combined_cards)), tr("Карточек Ozon", "Linked Ozon cards"), tr("Из WBLink и прямых URL", "From WBLink & direct URLs"), icon="📦", icon_bg="#EEF2FF", icon_fg="#4F46E5")
                render_kpi_card_html(sm3, str(flagged_count), tr("Снижение ниже Product.price", "Price drop alerts"), tr(f"Порог: {drop_flag_pct:.0f}%", f"Threshold: {drop_flag_pct:.0f}%"), icon="🚨", icon_bg="#FEF2F2", icon_fg="#DC2626")
                render_kpi_card_html(sm4, str(len(ozon_search_res.get("items", []))), tr("Поиск Ozon", "Ozon search hits"), tr("Найдено в каталоге Ozon", "Discovered in Ozon search"), icon="🔎", icon_bg="#ECFDF5", icon_fg="#16A34A")

                if combined_cards:
                    for group_sku, g_cards in grouped_cards.items():
                        sample_card = g_cards[0]
                        if group_sku == "__direct_ozon__":
                            grp_title = tr("Прямые карточки Ozon (без привязки к Product)", "Direct Ozon listings (unlinked to 20BAR Product)")
                            grp_meta = tr(f"Карточек: {len(g_cards)}", f"Cards: {len(g_cards)}")
                            part_search_q = active_lookup_q
                        else:
                            g_name = str(sample_card.get("our_name") or group_sku)
                            g_price = _clean_price_number(sample_card.get("our_price"))
                            g_sale = _clean_price_number(sample_card.get("latest_sale_price"))
                            g_sale_dt = str(sample_card.get("latest_sale_date") or "")
                            g_drops = sum(
                                1 for gc in g_cards
                                if gc.get("drop_flag") in ("ozon_lower", "ozon_slightly_lower", "card_lower", "sale_lower")
                            )
                            grp_title = f"{group_sku} — {g_name}"
                            meta_bits = [
                                f"Product.price: {g_price:,.0f} ₽".replace(",", " ") if g_price else "Product.price: —",
                                tr(
                                    f"Посл. Sale: {g_sale:,.0f} ₽ ({g_sale_dt})".replace(",", " ") if g_sale else "Sale: —",
                                    f"Latest Sale: {g_sale:,.0f} ₽ ({g_sale_dt})".replace(",", " ") if g_sale else "Sale: —",
                                ),
                                tr(f"Карточек Ozon: {len(g_cards)}", f"Ozon cards: {len(g_cards)}"),
                            ]
                            if g_drops > 0:
                                meta_bits.append(tr(f"🚨 Снижений цены: {g_drops}", f"🚨 Price drops: {g_drops}"))
                            grp_meta = " · ".join(meta_bits)
                            part_search_q = f"{group_sku} {sample_card.get('barcode') or ''}".strip()

                        group_ozon_search_url = f"https://www.ozon.ru/search/?text={urllib.parse.quote_plus(part_search_q)}"
                        st.markdown(
                            f'<div class="sku-group-hdr">'
                            f'  <div style="min-width:0;flex:1;">'
                            f'    <div style="font-size:0.95rem;font-weight:700;color:#0F1E36;">{html.escape(grp_title)}</div>'
                            f'    <div style="font-size:0.77rem;color:#475569;margin-top:2px;">{html.escape(grp_meta)}</div>'
                            f'  </div>'
                            f'  <a href="{html.escape(group_ozon_search_url)}" target="_blank" rel="noopener noreferrer" class="ozon-card-btn">{html.escape(tr("Искать эту деталь на Ozon ↗", "Search this part on Ozon ↗"))}</a>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )

                        valid_g_cards = [c for c in g_cards if c.get("ozon_sku")]
                        if valid_g_cards and not show_all_group_cards:
                            sku_choices = [c["ozon_sku"] for c in valid_g_cards]
                            label_map = {
                                c["ozon_sku"]: (
                                    f"{c['ozon_sku']} · WBLink #{c.get('wb_link_id') or '—'}"
                                    + (f" · {c['ozon_offer_id']}" if c.get("ozon_offer_id") else "")
                                )
                                for c in valid_g_cards
                            }
                            if len(valid_g_cards) > 1:
                                chosen_sku = st.selectbox(
                                    tr(
                                        f"Выберите ozon_sku для {group_sku} (по умолчанию первый из {len(valid_g_cards)})",
                                        f"Choose ozon_sku for {group_sku} (first by default of {len(valid_g_cards)})",
                                    ),
                                    options=sku_choices,
                                    index=0,
                                    format_func=lambda s: label_map.get(s, s),
                                    key=f"comp_prod_sku_sel_{group_sku}",
                                )
                            else:
                                chosen_sku = sku_choices[0]
                            active_card = next((c for c in valid_g_cards if c["ozon_sku"] == chosen_sku), valid_g_cards[0])
                            active_url = build_ozon_product_url(active_card.get("ozon_sku"))
                            if active_url:
                                st.markdown(
                                    f'<div style="font-size:0.79rem;color:#334155;margin-bottom:8px;">'
                                    f'<strong>{html.escape(tr("Сгенерированная ссылка Ozon:", "Generated Ozon URL:"))}</strong> '
                                    f'<a href="{html.escape(active_url)}" target="_blank" rel="noopener noreferrer" class="ozon-card-btn">{html.escape(active_url)} ↗</a>'
                                    f'</div>',
                                    unsafe_allow_html=True,
                                )
                            render_ozon_card_html(st, active_card, tr, drop_flag_pct)
                        else:
                            for idx in range(0, len(g_cards), 2):
                                row_cols = st.columns(2)
                                for col_obj, card_item in zip(row_cols, g_cards[idx : idx + 2]):
                                    render_ozon_card_html(col_obj, card_item, tr, drop_flag_pct)
                else:
                    tables_info = ", ".join(mysql_res["tables_checked"]) if mysql_res["tables_checked"] else tr("таблицы связей не найдены", "no mapping tables detected")
                    st.info(tr(
                        f"По запросу «{active_lookup_q}» в ({tables_info}) карточек WBLink не найдено (или они скрыты фильтром снижений).",
                        f"No WBLink Ozon cards matched '{active_lookup_q}' across ({tables_info}) or filter.",
                    ))

                # Ozon Search Discovery Section (Competitors & Unlinked Cards)
                if include_ozon_search:
                    st.divider()
                    sh1, sh2 = st.columns([3, 1.2])
                    with sh1:
                        st.markdown(f"**{tr('🔎 Результаты поиска на Ozon по запросу', '🔎 Ozon Catalog Search Results')}: `{active_lookup_q}`**")
                    with sh2:
                        st.markdown(
                            f'<div style="text-align:right;"><a href="{html.escape(ozon_search_res["search_url"])}" target="_blank" rel="noopener noreferrer" class="ozon-card-btn">{html.escape(tr("Открыть поиск на ozon.ru ↗", "Open search on ozon.ru ↗"))}</a></div>',
                            unsafe_allow_html=True,
                        )
                    search_items = ozon_search_res.get("items") or []
                    if search_items:
                        linked_skus_set = {str(c.get("ozon_sku") or "") for c in combined_cards if c.get("ozon_sku")}
                        our_ref_price = (
                            mysql_res["matched_our_skus"][0].get("price")
                            if mysql_res["matched_our_skus"]
                            else None
                        )
                        our_ref_sku = (
                            mysql_res["matched_our_skus"][0].get("internal_id")
                            if mysql_res["matched_our_skus"]
                            else ""
                        )
                        decorated_search = []
                        for s_item in search_items[:6]:
                            sc = dict(s_item)
                            if sc.get("ozon_sku") in linked_skus_set:
                                sc["source_label"] = "Ozon Search · WBLink match"
                            sc["our_sku"] = our_ref_sku
                            sc["our_price"] = our_ref_price
                            decorated_search.append(compute_price_drop_flags(sc, drop_flag_pct))
                        for idx in range(0, len(decorated_search), 2):
                            row_cols = st.columns(2)
                            for col_obj, s_card in zip(row_cols, decorated_search[idx : idx + 2]):
                                render_ozon_card_html(col_obj, s_card, tr, drop_flag_pct)
                    else:
                        st.caption(tr(
                            "Ozon ограничил автоматическое чтение страницы поиска с этого IP (без Seller API). Нажмите «Открыть поиск на ozon.ru ↗» справа или используйте быструю сверку цены ниже.",
                            "Ozon rate-limited automated search reads from this IP (no Seller API). Use 'Open search on ozon.ru ↗' or the manual price check below.",
                        ))

                # Quick Zero-API Observed Price Check (if user looks at ozon.ru in browser)
                if mysql_res["matched_our_skus"]:
                    with st.expander(tr("🧮 Быстрая сверка цены с витрины Ozon против Product.price", "🧮 Quick check: compare observed Ozon browser price vs Product.price")):
                        ref_item = mysql_res["matched_our_skus"][0]
                        mc1, mc2, mc3 = st.columns([1.4, 1.2, 1.2])
                        with mc1:
                            st.write(f"**{ref_item['internal_id']}** · Product.price: **{ref_item['price']:,.0f} ₽**" if ref_item.get("price") else f"**{ref_item['internal_id']}**")
                        with mc2:
                            obs_ozon_p = st.number_input(
                                tr("Цена покупателя на Ozon, ₽", "Observed Ozon buyer price, ₽"),
                                min_value=0.0, step=10.0, value=0.0,
                                key="comp_manual_ozon_price_cmp",
                            )
                        with mc3:
                            if obs_ozon_p > 0 and ref_item.get("price"):
                                diff_m = obs_ozon_p - float(ref_item["price"])
                                pct_m = (diff_m / float(ref_item["price"])) * 100.0
                                if diff_m < 0:
                                    st.error(tr(f"Ниже Product.price: {diff_m:,.0f} ₽ ({pct_m:+.1f}%)", f"Below Product.price: {diff_m:,.0f} ₽ ({pct_m:+.1f}%)").replace(",", " "))
                                else:
                                    st.success(tr(f"Разница: {diff_m:+,.0f} ₽ ({pct_m:+.1f}%)", f"Delta: {diff_m:+,.0f} ₽ ({pct_m:+.1f}%)").replace(",", " "))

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
                placeholder=tr("Например: TY5043, Z2010", "e.g. TY5043, Z2010"),
                key="comp_product_filter",
            )
            wb_map_tbl = wb_ozon_index.get("by_product") or {}
            view_df = comp_products[["internal_id", "name", "price", "current_stock", "total_qty", "zavod"]].copy()
            view_df["ozon_sku"] = view_df["internal_id"].astype(str).map(
                lambda iid: (wb_map_tbl.get(str(iid).strip()) or {}).get("primary_ozon_sku") or None
            )
            view_df["ozon_url"] = view_df["internal_id"].astype(str).map(
                lambda iid: (wb_map_tbl.get(str(iid).strip()) or {}).get("primary_ozon_url") or None
            )
            if comp_search.strip():
                q = comp_search.strip().casefold()
                mask = (
                    view_df["internal_id"].astype(str).str.casefold().str.contains(q, na=False)
                    | view_df["name"].astype(str).str.casefold().str.contains(q, na=False)
                    | view_df["ozon_sku"].astype(str).str.casefold().str.contains(q, na=False)
                )
                view_df = view_df[mask]
            col_lbl_ozon_sku = tr("ozon_sku (первый)", "ozon_sku (default)")
            col_lbl_ozon_url = tr("Карточка Ozon", "Ozon URL")
            view_df = view_df[["internal_id", "name", "ozon_sku", "ozon_url", "price", "current_stock", "total_qty", "zavod"]].rename(columns={
                "internal_id": tr("Наш SKU (internal_id)", "Our SKU (internal_id)"),
                "name": tr("Название товара", "Product name"),
                "ozon_sku": col_lbl_ozon_sku,
                "ozon_url": col_lbl_ozon_url,
                "price": tr("Цена Product.price, ₽", "Product.price, ₽"),
                "current_stock": tr("Остаток 20BAR", "20BAR Stock"),
                "total_qty": tr("Общий остаток", "Total qty"),
                "zavod": tr("Поставщик / завод", "Supplier / plant"),
            })
            st.dataframe(
                view_df,
                width="stretch",
                hide_index=True,
                column_config={
                    col_lbl_ozon_url: st.column_config.LinkColumn(
                        col_lbl_ozon_url,
                        display_text=r"https://www\.ozon\.ru/product/(\d+)",
                    )
                },
            )

        with st.expander(tr("Структура существующих таблиц связей (WBLink / o_sellers_product)", "Existing link table structure (WBLink / o_sellers_product)")):
            st.markdown("**WBLink**")
            st.code(", ".join(wblink_cols) if wblink_cols else tr("Таблица не найдена или нет доступа", "Table not found or access denied"))
            st.markdown("**o_sellers_product**")
            st.code(", ".join(o_sellers_cols) if o_sellers_cols else tr("Таблица не найдена или нет доступа", "Table not found or access denied"))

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
                "Настраиваемые уведомления о снижении/росте цен конкурентов, авто-снижении Ozon ниже Product.price, акциях и ошибках сбора.",
                "Configurable alerts for competitor price changes, Ozon price drops below Product.price, new promotions, availability changes, and collector errors.",
            ),
        )
        with st.container(border=True):
            st.markdown(f"**{tr('Пороги уведомлений и фильтр', 'Alert thresholds & filter')}**")
            al1, al2, al3, al4 = st.columns([1, 1, 1, 1.2])
            with al1:
                st.number_input(
                    tr("Порог снижения цены конкурента, %", "Competitor drop threshold, %"),
                    min_value=1, max_value=80, step=1,
                    key="comp_alert_drop_pct",
                    on_change=persist_dashboard_settings,
                )
            with al2:
                st.number_input(
                    tr("Порог флага Ozon ниже Product.price, %", "Ozon < Product.price flag, %"),
                    min_value=0, max_value=50, step=1,
                    key="comp_price_drop_flag_pct",
                    on_change=persist_dashboard_settings,
                )
            with al3:
                st.number_input(
                    tr("Порог роста цены конкурента, %", "Competitor rise threshold, %"),
                    min_value=1, max_value=80, step=1,
                    key="comp_alert_rise_pct",
                    on_change=persist_dashboard_settings,
                )
            with al4:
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

        # Live MySQL Sale vs Product.price check across top products
        sale_map_all = compute_latest_sale_price_map(daily_raw)
        drop_pct_cfg = float(st.session_state.get("comp_price_drop_flag_pct", 5))
        auto_sale_alerts = []
        for _, pr_row in comp_products.iterrows():
            iid = str(pr_row.get("internal_id") or "").strip()
            p_base = _clean_price_number(pr_row.get("price"))
            s_info = sale_map_all.get(iid)
            if p_base and s_info and s_info.get("sale_price"):
                s_val = float(s_info["sale_price"])
                if s_val < p_base * (1.0 - drop_pct_cfg / 100.0):
                    diff_s = s_val - p_base
                    pct_s = round((diff_s / p_base) * 100.0, 1)
                    auto_sale_alerts.append({
                        tr("Наш SKU", "Our SKU"): iid,
                        tr("Товар", "Product"): str(pr_row.get("name") or iid),
                        tr("Product.price, ₽", "Product.price, ₽"): round(p_base, 0),
                        tr("Цена заказа Sale, ₽", "Recorded Sale price, ₽"): round(s_val, 0),
                        tr("Отклонение, %", "Delta, %"): f"{pct_s:+.1f}%",
                        tr("Дата Sale", "Sale date"): s_info.get("sale_date", ""),
                    })
        if auto_sale_alerts:
            with st.container(border=True):
                st.markdown(f"**{tr('📉 Сигналы по заказам Sale: фактическая цена ниже Product.price', '📉 MySQL Sale Signals: Realized Sale Price Below Product.price')}**")
                st.dataframe(pd.DataFrame(auto_sale_alerts), width="stretch", hide_index=True)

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
                "Таблица competitor_alerts и фоновый сборщик ещё не развёрнуты. Проверка по WBLink + ozon.ru и сигналам Sale уже работает в разделе «Товары» и выше.",
                "competitor_alerts and the background collector are not active yet. Instant WBLink + ozon.ru and Sale drop checks are already live in Products and above.",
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
                (1, tr("Регистрация / WBLink", "Registration / WBLink"), tr("Связывает WBLink (Product, OZON, ozon_id, ozon_sku, barcode) и добавляет ссылки конкурентов.", "Links WBLink (Product, OZON, ozon_id, ozon_sku, barcode) and registers competitor URLs.")),
                (2, tr("Сбор публичных данных", "Collect public data"), tr("Запрашивает разрешённую публичную витрину Ozon и сверяет заказы Sale без обхода CAPTCHA и без Seller API.", "Queries permitted public Ozon data and cross-checks Sale without CAPTCHA bypass or Seller API keys.")),
                (3, tr("Извлечение полей", "Extract fields"), tr("Извлекаются цена, цена Ozon Карты, старая цена, скидка, акции, метка «Хорошая цена» и наличие.", "Extracts price, Ozon Card price, old price, discount, promotions, Good Price tag, and availability.")),
                (4, tr("Проверка качества", "Validation check"), tr("Ошибки или ограничения IP никогда не перезаписывают предыдущую подтверждённую цену.", "Missing fields or IP rate-limits are flagged and never overwrite confirmed valid history.")),
                (5, tr("Историческая запись", "Historical snapshot"), tr("Каждый успешный сбор сохраняется новой строкой с отметкой времени в отдельные таблицы competitor_*.", "Every valid check is saved as a timestamped row inside isolated competitor_* tables.")),
                (6, tr("Сравнение и сигналы", "Monitor & alerts"), tr("Сравнивает цену Ozon с Product.price и уведомляет об авто-акциях и изменениях конкурентов.", "Compares Ozon buyer price against Product.price and triggers action/competitor alerts.")),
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
            "Текущий этап: точное связывание по WBLink, сверка с Product.price / Sale и поиск карточек на ozon.ru уже работают во вкладке «Товары».",
            "Current stage: exact WBLink mapping, Product.price / Sale comparison, and live ozon.ru card & search lookup are already active in Products.",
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
                "Интервалы сбора, порог флага Ozon < Product.price и уведомления сохраняются в профиле Windows.",
                "Tracking intervals, Ozon < Product.price drop threshold, and alert preferences are saved in your Windows profile.",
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
                st.number_input(
                    tr("Порог флага Ozon < Product.price (%)", "Flag Ozon below Product.price (%)"),
                    min_value=0, max_value=50, step=1,
                    key="comp_price_drop_flag_pct",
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




COMPETITOR_TRACKER_PAGE = r'''
    elif nav_page == "competitor_parser":
        render_page_header(
            tr("Ozon Competitor Tracker", "Ozon Competitor Tracker"),
            tr(
                "Добавляйте публичные карточки Ozon, вручную проверяйте цены и сохраняйте историю отдельно от рабочей базы 20BAR.",
                "Track public Ozon product cards, check prices manually, and keep price history separate from the 20BAR operational database.",
            ),
        )
        _ct_initialize()

        with st.container(border=True):
            st.subheader(tr("Добавить карточку и проверить цену", "Add a product card and check its price"))
            with st.form("ct_add_product_form", clear_on_submit=False):
                ct_url_input = st.text_input(
                    tr("Ссылка Ozon или числовой SKU", "Ozon product URL or numeric SKU"),
                    placeholder="https://www.ozon.ru/product/123456789/",
                    key="ct_product_url_input",
                )
                ct_submit = st.form_submit_button(
                    tr("Проверить и сохранить", "Check and save"),
                    type="primary",
                    width="stretch",
                )

            if ct_submit:
                ct_sku = _ct_normalize_sku(ct_url_input)
                if not ct_sku:
                    st.error(tr(
                        "Укажи числовой SKU или HTTPS-ссылку на карточку именно ozon.ru.",
                        "Enter a numeric SKU or an HTTPS product-card URL on ozon.ru.",
                    ))
                else:
                    with st.spinner(tr("Проверяем публичную карточку Ozon…", "Checking the public Ozon product page…")):
                        ct_result = fetch_ozon_public_card(ct_sku)
                    if _ct_save_observation(ct_result):
                        st.success(tr(
                            f"Цена сохранена в историю для SKU {ct_sku}.",
                            f"Price observation saved for SKU {ct_sku}.",
                        ))
                    else:
                        ct_error = str(ct_result.get("error") or "")
                        st.warning(tr(
                            "Надёжная цена не получена. Новая запись в историю не добавлена. "
                            + (f"Причина: {ct_error}" if ct_error else "Проверь статус карточки и попробуй позже."),
                            "No reliable price was obtained. No history record was added. "
                            + (f"Reason: {ct_error}" if ct_error else "Check the card status and try again later."),
                        ))

        ct_products = _ct_list_products()
        ct_total = len(ct_products)
        ct_with_price = sum(
            1 for item in ct_products
            if item.get("current_price") is not None or item.get("card_price") is not None
        )
        k1, k2, k3 = st.columns(3)
        k1.metric(tr("Отслеживаемых карточек", "Tracked cards"), f"{ct_total}")
        k2.metric(tr("Карточек с ценой", "Cards with a price"), f"{ct_with_price}")
        k3.metric(tr("Хранилище", "Storage"), "SQLite · Local")

        if ct_products:
            ct_table = pd.DataFrame(ct_products)
            ct_display = ct_table[[
                "sku", "title", "current_price", "card_price",
                "original_price", "availability", "collected_at",
            ]].copy()
            ct_display = ct_display.rename(columns={
                "sku": tr("Ozon SKU", "Ozon SKU"),
                "title": tr("Товар", "Product"),
                "current_price": tr("Цена витрины, ₽", "Buyer price, ₽"),
                "card_price": tr("Цена Ozon Карты, ₽", "Ozon Card price, ₽"),
                "original_price": tr("Старая цена, ₽", "Original price, ₽"),
                "availability": tr("Наличие", "Availability"),
                "collected_at": tr("Последняя проверка", "Last checked"),
            })
            st.subheader(tr("Отслеживаемые товары", "Tracked products"))
            st.dataframe(ct_display, width="stretch", hide_index=True)

            ct_labels = {
                item["sku"]: f'{item["sku"]} — {item.get("title") or item["sku"]}'
                for item in ct_products
            }
            ct_selected = st.selectbox(
                tr("История цены товара", "Product price history"),
                options=[item["sku"] for item in ct_products],
                format_func=lambda sku: ct_labels.get(sku, sku),
                key="ct_history_sku",
            )
            ct_history = _ct_list_history(ct_selected)
            if ct_history:
                ct_hist_df = pd.DataFrame(ct_history)
                ct_hist_df["collected_at"] = pd.to_datetime(
                    ct_hist_df["collected_at"], errors="coerce"
                )
                ct_hist_df["current_price"] = pd.to_numeric(
                    ct_hist_df["current_price"], errors="coerce"
                )
                ct_hist_df["card_price"] = pd.to_numeric(
                    ct_hist_df["card_price"], errors="coerce"
                )
                ct_fig = go.Figure()
                ct_regular = ct_hist_df.dropna(subset=["current_price"])
                if not ct_regular.empty:
                    ct_fig.add_trace(go.Scatter(
                        x=ct_regular["collected_at"],
                        y=ct_regular["current_price"],
                        mode="lines+markers",
                        name=tr("Цена витрины", "Buyer price"),
                    ))
                ct_card = ct_hist_df.dropna(subset=["card_price"])
                if not ct_card.empty:
                    ct_fig.add_trace(go.Scatter(
                        x=ct_card["collected_at"],
                        y=ct_card["card_price"],
                        mode="lines+markers",
                        name=tr("Цена Ozon Карты", "Ozon Card price"),
                    ))
                ct_fig.update_layout(
                    height=330,
                    hovermode="x unified",
                    margin=dict(l=15, r=20, t=25, b=15),
                    xaxis=dict(title=tr("Дата проверки", "Check date")),
                    yaxis=dict(title=tr("Цена, ₽", "Price, ₽")),
                )
                apply_20bar_chart_theme(ct_fig)
                st.plotly_chart(
                    ct_fig,
                    width="stretch",
                    theme=None,
                    config={"displaylogo": False, "responsive": True, "locale": LANGUAGE},
                )
        else:
            st.info(tr(
                "Пока нет сохранённых карточек. Добавь первую ссылку Ozon выше.",
                "No cards have been saved yet. Add your first Ozon product URL above.",
            ))

        st.caption(tr(
            "Проверка запускается вручную. История хранится в профиле Windows (LocalAppData), отдельно от MySQL 20BAR. Если Ozon ограничивает доступ или цена не найдена, запись не создаётся.",
            "Checks are manual. History is stored in the Windows user profile (LocalAppData), separate from 20BAR MySQL. If Ozon restricts access or no reliable price is found, no observation is saved.",
        ))
'''


COMPETITOR_TRACKER_SQLITE_HELPERS = r'''
# ----------------------------- Local Competitor Tracker storage -----------------------------
def _ct_database_path() -> str:
    """Return a per-Windows-user SQLite path, separate from the 20BAR MySQL database."""
    base = os.environ.get("LOCALAPPDATA") or os.path.join(
        os.path.expanduser("~"), "AppData", "Local"
    )
    folder = os.path.join(base, "20BAR", "OzonSalesMonitor")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "competitor_tracker.sqlite3")


def _ct_connect():
    connection = sqlite3.connect(_ct_database_path(), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _ct_initialize() -> None:
    connection = _ct_connect()
    try:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS tracked_products (
                sku TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS price_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sku TEXT NOT NULL REFERENCES tracked_products(sku),
                collected_at TEXT NOT NULL,
                current_price REAL,
                card_price REAL,
                original_price REAL,
                availability TEXT
            );
            CREATE INDEX IF NOT EXISTS ix_ct_snapshots_sku_time
                ON price_snapshots(sku, collected_at);
        """)
        connection.commit()
    finally:
        connection.close()


def _ct_normalize_sku(value: str) -> str | None:
    """Accept only a numeric SKU or an HTTPS product URL on the official Ozon host."""
    raw = str(value or "").strip()
    if re.fullmatch(r"\d{5,16}", raw):
        return raw
    try:
        parsed = urllib.parse.urlsplit(raw)
        host = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme.lower() != "https"
        or host not in {"ozon.ru", "www.ozon.ru"}
        or parsed.username
        or parsed.password
        or port not in (None, 443)
        or not parsed.path.startswith("/product/")
    ):
        return None
    segment = parsed.path.rstrip("/").split("/")[-1]
    match = re.search(r"(\d{5,16})$", segment)
    return match.group(1) if match else None


def _ct_save_observation(product: dict) -> bool:
    """Persist only successful observations containing at least one valid price."""
    sku = str(product.get("ozon_sku") or "").strip()
    if not re.fullmatch(r"\d{5,16}", sku):
        return False
    if str(product.get("live_status") or "").lower() != "ok":
        return False
    current = _clean_price_number(product.get("current_price"))
    card = _clean_price_number(product.get("ozon_card_price"))
    original = _clean_price_number(product.get("old_price"))
    if not any(value is not None and value > 0 for value in (current, card)):
        return False

    now = datetime.now().isoformat(timespec="seconds")
    url = build_ozon_product_url(sku)
    title = str(product.get("title") or f"Ozon SKU {sku}")[:500]
    availability = str(product.get("availability") or "")[:120]
    connection = _ct_connect()
    try:
        connection.execute("""
            INSERT INTO tracked_products (sku, url, title, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(sku) DO UPDATE SET
                url=excluded.url, title=excluded.title, updated_at=excluded.updated_at
        """, (sku, url, title, now, now))
        connection.execute("""
            INSERT INTO price_snapshots
                (sku, collected_at, current_price, card_price, original_price, availability)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (sku, now, current, card, original, availability))
        connection.commit()
        return True
    finally:
        connection.close()


def _ct_list_products() -> list[dict]:
    _ct_initialize()
    connection = _ct_connect()
    try:
        rows = connection.execute("""
            SELECT p.sku, p.title, p.url, p.updated_at,
                   s.current_price, s.card_price, s.original_price,
                   s.availability, s.collected_at
            FROM tracked_products AS p
            LEFT JOIN price_snapshots AS s
              ON s.id = (
                  SELECT s2.id FROM price_snapshots AS s2
                  WHERE s2.sku = p.sku ORDER BY s2.id DESC LIMIT 1
              )
            ORDER BY p.updated_at DESC
        """).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def _ct_list_history(sku: str) -> list[dict]:
    connection = _ct_connect()
    try:
        rows = connection.execute("""
            SELECT collected_at, current_price, card_price, original_price
            FROM price_snapshots
            WHERE sku = ?
            ORDER BY collected_at, id
        """, (str(sku),)).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()
'''

def patch_v1_5_7(app: str) -> str:
    app = replace_once(
        app,
        "import json\n",
        "import html\nimport json\nimport re\nimport urllib.error\nimport urllib.parse\nimport urllib.request\n",
        "import stdlib insertion",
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
        '    "comp_price_drop_flag_pct": 5,\n'
        '    "comp_daily_report_time": "09:00",\n'
        '}',
        "extend DASHBOARD_SETTING_DEFAULTS",
    )
    app = replace_once(
        app,
        '        ("setting_low_stock_days_to_exclude", 1, 30),\n    ):',
        '        ("setting_low_stock_days_to_exclude", 1, 30),\n'
        '        ("comp_alert_drop_pct", 1, 80),\n'
        '        ("comp_alert_rise_pct", 1, 80),\n'
        '        ("comp_price_drop_flag_pct", 0, 50),\n    ):',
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

    # 3) Upgrade CSS to the 20BAR v1.5.8 Preview UI + High-Contrast Light/Navy Standard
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

    # 4) Replace top language selectbox & giant global banner
    old_lang_and_banner = '''# Language selector is available even before the first database connection.
st.sidebar.selectbox(
    tr("Язык интерфейса", "Interface language"),
    options=["ru", "en"],
    format_func=lambda value: "Русский" if value == "ru" else "English",
    key="language_choice",
    on_change=persist_language_choice,
)
LANGUAGE = st.session_state.get("language_choice", "ru")

APP_VERSION = "1.5.8"
APP_DIR = Path(__file__).resolve().parent

st.title("📊 20BAR · " + tr("Бизнес-панель", "Business Dashboard"))
st.caption(tr(
    f"Продажи Ozon · остатки товаров · недельная динамика · ценовые рекомендации · Версия {APP_VERSION}",
    f"Ozon sales · product stock · weekly performance · pricing insights · Version {APP_VERSION}",
))'''
    # APP_VERSION is upgraded earlier in this patch function, so match the current release version.
    old_lang_and_banner = old_lang_and_banner.replace(
        'APP_VERSION = "1.5.8"',
        f'APP_VERSION = "{NEW_VERSION}"',
    )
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

    # 10) Upgrade Home Page layout to mirror HomeView.tsx (non-overlapping header + clean source selection)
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
    render_page_header(
        tr("Добро пожаловать в 20BAR", "Welcome to 20BAR"),
        tr(
            f"Продажи автозапчастей · наличие товаров · история остатков и мониторинг конкурентов · Источники: {', '.join(display_sales_source(s) for s in channel_choice)}",
            f"Automotive-parts performance · stock history · pricing signals and Ozon tracking · Sources: {', '.join(display_sales_source(s) for s in channel_choice)}",
        ),
    )
    src_lbl_col, hdr_src1, hdr_src2, hdr_ref, hdr_time = st.columns([1.45, 0.9, 0.95, 1.15, 2.15])
    with src_lbl_col:
        st.markdown(
            f'<div style="padding-top:8px;font-size:0.84rem;font-weight:600;color:#475569;">{html.escape(tr("Источник продаж:", "Sales source:"))}</div>',
            unsafe_allow_html=True,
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
    with hdr_time:
        home_refreshed_at = datetime.now().strftime("%d.%m %H:%M")
        st.markdown(
            f'<div style="padding-top:8px;text-align:right;font-size:0.8rem;color:#64748B;">{html.escape(tr(f"Обновлено: {home_refreshed_at}", f"Last updated: {home_refreshed_at}"))}</div>',
            unsafe_allow_html=True,
        )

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
                "Отслеживание товаров из базы Product, карточек Ozon через WBLink, контроля снижения цены Ozon и архитектуры парсера.",
                "Track products from Product, WBLink-mapped Ozon cards, automatic Ozon price-drop flags, and the collector architecture.",
            ))
            c_r1, c_r2 = st.columns([1.2, 1.4])
            c_r1.caption(tr("6 разделов · WBLink + Live Ozon", "6 sections · WBLink + Live Ozon"))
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
our_wb_ozon_index = load_wblink_ozon_index(db_cache_key, engine)
our_sale_price_map = compute_latest_sale_price_map(daily_raw)
render_page_header(
    tr("Наш мониторинг", "Our Monitor"),
    tr(
        f"Источники: {', '.join(display_sales_source(s) for s in channel_choice)} · Режим только чтения MySQL · Версия {APP_VERSION}",
        f"Sources: {', '.join(display_sales_source(s) for s in channel_choice)} · Read-only MySQL · Version {APP_VERSION}",
    ),
)'''
    )
    app = replace_once(app, old_our_monitor_marker, new_our_monitor_marker, "insert Settings, 6 Competitor pages, and Our Monitor header")

    # 11b) Add ozon_sku & clickable Ozon URLs + parser card preview in Our Monitor (Declining table, Detail chart, Price recommendations)
    app = replace_once(
        app,
        '''                display_columns = [
                    "product_id", "name", "sold_previous_30", "sold_last_30", "drop_percent",
                    "lost_sales", "current_stock", "cost", "price", "o_price_coef"
                ]
                if int(minimum_stock_level) > 0:
                    display_columns.insert(6, "low_stock_days")
                display = comparison[display_columns].copy()
                display = display.rename(columns={
                    "product_id": tr("Код", "Product ID"),
                    "name": tr("Товар", "Product"),
                    "sold_previous_30": tr("Продажи раньше", "Previous sales"),
                    "sold_last_30": tr("Продажи сейчас", "Current sales"),
                    "drop_percent": tr("Падение, %", "Decline, %"),
                    "lost_sales": tr("Разница, шт.", "Difference, units"),
                    "current_stock": tr("Остаток", "Stock"),
                    "low_stock_days": tr("Дней с низким остатком", "Low-stock days"),
                    "cost": tr("Себестоимость, ₽", "Cost, ₽"),
                    "price": tr("Цена Product, ₽", "Product price, ₽"),
                    "o_price_coef": tr("Коэффициент", "Coefficient"),
                })
                st.dataframe(display, width="stretch", hide_index=True)''',
        '''                display_columns = [
                    "product_id", "name", "sold_previous_30", "sold_last_30", "drop_percent",
                    "lost_sales", "current_stock", "cost", "price", "o_price_coef"
                ]
                if int(minimum_stock_level) > 0:
                    display_columns.insert(6, "low_stock_days")
                display = comparison[display_columns].copy()
                our_wb_map = our_wb_ozon_index.get("by_product") or {}
                display["ozon_sku"] = display["product_id"].astype(str).map(
                    lambda iid: (our_wb_map.get(str(iid).strip()) or {}).get("primary_ozon_sku") or None
                )
                display["ozon_url"] = display["product_id"].astype(str).map(
                    lambda iid: (our_wb_map.get(str(iid).strip()) or {}).get("primary_ozon_url") or None
                )
                ordered_cols = list(display_columns)
                ordered_cols.insert(2, "ozon_sku")
                ordered_cols.insert(3, "ozon_url")
                display = display[ordered_cols]
                our_url_col_lbl = tr("Карточка Ozon", "Ozon URL")
                display = display.rename(columns={
                    "product_id": tr("Код", "Product ID"),
                    "name": tr("Товар", "Product"),
                    "ozon_sku": tr("ozon_sku (первый)", "ozon_sku (default)"),
                    "ozon_url": our_url_col_lbl,
                    "sold_previous_30": tr("Продажи раньше", "Previous sales"),
                    "sold_last_30": tr("Продажи сейчас", "Current sales"),
                    "drop_percent": tr("Падение, %", "Decline, %"),
                    "lost_sales": tr("Разница, шт.", "Difference, units"),
                    "current_stock": tr("Остаток", "Stock"),
                    "low_stock_days": tr("Дней с низким остатком", "Low-stock days"),
                    "cost": tr("Себестоимость, ₽", "Cost, ₽"),
                    "price": tr("Цена Product, ₽", "Product price, ₽"),
                    "o_price_coef": tr("Коэффициент", "Coefficient"),
                })
                st.dataframe(
                    display,
                    width="stretch",
                    hide_index=True,
                    column_config={
                        our_url_col_lbl: st.column_config.LinkColumn(
                            our_url_col_lbl,
                            display_text=r"https://www\\.ozon\\.ru/product/(\\d+)",
                        )
                    },
                )''',
        "Our Monitor declining table Ozon link columns",
    )

    app = replace_once(
        app,
        '''                        details[3].metric(tr("Коэффициент", "Coefficient"), "NULL" if pd.isna(meta.get("o_price_coef")) else str(meta.get("o_price_coef")))
                        details[4].metric(tr("Скорость продаж/неделя", "Sales rate / week"), "—" if pd.isna(meta.get("speed_of_sale_last_week")) else str(meta.get("speed_of_sale_last_week")))''',
        '''                        details[3].metric(tr("Коэффициент", "Coefficient"), "NULL" if pd.isna(meta.get("o_price_coef")) else str(meta.get("o_price_coef")))
                        details[4].metric(tr("Скорость продаж/неделя", "Sales rate / week"), "—" if pd.isna(meta.get("speed_of_sale_last_week")) else str(meta.get("speed_of_sale_last_week")))

                    with st.container(border=True):
                        st.markdown(f"**{tr('🔗 Карточка Ozon из WBLink и парсер Ozon', '🔗 Ozon Card Link (WBLink) & Parser Preview')}**")
                        render_internal_sku_ozon_panel(
                            selected_product,
                            our_wb_ozon_index,
                            meta_match.iloc[0].to_dict() if not meta_match.empty else None,
                            our_sale_price_map,
                            float(st.session_state.get("comp_price_drop_flag_pct", 5)),
                            tr,
                            key_prefix="our_detail",
                            default_fetch_parser=True,
                        )''',
        "Our Monitor detail chart Ozon card preview",
    )

    app = replace_once(
        app,
        '''            st.caption(tr(f"Уровень уверенности сигнала: {advice['confidence']}. Сравнение двух полных 14-дневных периодов; сегодняшний день исключён.", f"Signal confidence: {advice['confidence']}. Compares two complete 14-day periods; today is excluded."))''',
        '''            st.caption(tr(f"Уровень уверенности сигнала: {advice['confidence']}. Сравнение двух полных 14-дневных периодов; сегодняшний день исключён.", f"Signal confidence: {advice['confidence']}. Compares two complete 14-day periods; today is excluded."))

            with st.container(border=True):
                st.markdown(f"**{tr('🔗 Карточка Ozon (WBLink) и текущая цена витрины для рекомендации', '🔗 WBLink Ozon Card Link & Live Parser Preview for Pricing Check')}**")
                render_internal_sku_ozon_panel(
                    pricing_selected_product,
                    our_wb_ozon_index,
                    pricing_meta.to_dict() if not pricing_meta_rows.empty else None,
                    our_sale_price_map,
                    float(st.session_state.get("comp_price_drop_flag_pct", 5)),
                    tr,
                    key_prefix="our_pricing",
                    default_fetch_parser=True,
                )''',
        "Our Monitor pricing tab Ozon card preview",
    )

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



def patch_v1_5_10(app: str) -> str:
    app = patch_v1_5_7(app)
    app = replace_once(
        app,
        "import html\n",
        "import html\nimport os\nimport sqlite3\n",
        "Competitor Tracker SQLite imports",
    )
    app = replace_once(
        app,
        "@st.cache_data(ttl=300, show_spinner=False)\ndef load_table_columns(",
        COMPETITOR_TRACKER_SQLITE_HELPERS + "\n\n@st.cache_data(ttl=300, show_spinner=False)\ndef load_table_columns(",
        "Competitor Tracker local SQLite helpers",
    )
    start = app.index('    elif nav_page == "competitor_parser":')
    end = app.index("\n    st.stop()\n", start)
    app = app[:start] + COMPETITOR_TRACKER_PAGE + app[end:]
    # Preserve the canonical product slug supplied by the user for the HTML fallback.
    # The API request remains SKU-based; query strings/fragments are intentionally discarded.
    app = replace_once(
        app,
        '    ozon_url = build_ozon_product_url(sku)\n    if not ozon_url:\n        return {"ozon_sku": "", "live_status": "invalid", "error": "Invalid Ozon SKU"}',
        '''    raw_product_input = str(sku_or_url or "").strip()
    ozon_url = build_ozon_product_url(sku)
    try:
        parsed_input = urllib.parse.urlsplit(raw_product_input)
        input_host = (parsed_input.hostname or "").lower()
        if (
            parsed_input.scheme.lower() == "https"
            and input_host in {"ozon.ru", "www.ozon.ru"}
            and parsed_input.username is None
            and parsed_input.password is None
            and parsed_input.port in (None, 443)
            and parsed_input.path.startswith("/product/")
            and _extract_ozon_sku_from_text(parsed_input.path) == sku
        ):
            ozon_url = urllib.parse.urlunsplit(
                ("https", "www.ozon.ru", parsed_input.path, "", "")
            )
    except (TypeError, ValueError):
        pass
    if not ozon_url:
        return {"ozon_sku": "", "live_status": "invalid", "error": "Invalid Ozon SKU"}''',
        "preserve canonical URL in parser",
    )
    app = replace_once(
        app,
        '                        ct_result = fetch_ozon_public_card(ct_sku)',
        '                        ct_result = fetch_ozon_public_card(ct_url_input)',
        "pass original URL to tracker parser",
    )
    app = replace_once(
        app,
        '    url = build_ozon_product_url(sku)\n    title = str(product.get("title") or f"Ozon SKU {sku}")[:500]',
        '    url = str(product.get("ozon_url") or build_ozon_product_url(sku))\n    title = str(product.get("title") or f"Ozon SKU {sku}")[:500]',
        "retain canonical URL in local tracker",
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
    patched_app = patch_v1_5_10(app)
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
        "release_notes": "v1.5.10: Preserves the supplied canonical Ozon product slug for the HTML fallback, while keeping SKU-based API lookup and stripping query strings/fragments. Retains HTTP 307 diagnostics; does not bypass Ozon restrictions. Includes the v1.5.8 manual Competitor Tracker and isolated local SQLite price history. Does not bypass Ozon restrictions.",
        "release_notes_ru": "v1.5.10: Если пользователь передал полную каноническую ссылку Ozon с названием товара, парсер сохраняет этот путь для HTML-запроса вместо генерации короткой ссылки только с SKU. API-запрос по-прежнему использует SKU; параметры запроса и фрагменты удаляются. Сохраняется диагностика HTTP 307 из v1.5.9. Обход ограничений и антибот-защиты не выполняется.",
        "release_notes_en": "v1.5.10: Preserves the supplied canonical Ozon product slug for the HTML fallback, while keeping SKU-based API lookup and stripping query strings/fragments. Retains HTTP 307 diagnostics; does not bypass Ozon restrictions. Includes the v1.5.8 manual Competitor Tracker and isolated local SQLite price history. Does not bypass Ozon restrictions.",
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
