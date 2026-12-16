"""Ivory & Coral Creative Corporate SaaS styling utilities for Streamlit."""

from __future__ import annotations

import streamlit as st

IVORY_CORAL_CSS = """<style>
:root {
--bg-canvas: #FAF7F2;
--bg-surface: #FFFFFF;
--border-warm: #EFEAE2;
--border-input: #E5DFD6;
--coral-primary: #F97360;
--coral-hover: #E85D4A;
--coral-tint: #FFF0EC;
--coral-text: #D94836;
--text-primary: #1C1917;
--text-secondary: #44403C;
--text-muted: #6B7280;
--placeholder: #9CA3AF;
--shadow-warm: 0 4px 20px rgba(28, 25, 23, 0.04);
}
/* Hide Streamlit Deploy button, toolbar actions, main menu, status widget, and footer */
[data-testid="stToolbarActions"],
[data-testid="stDeployButton"],
[data-testid="stAppDeployButton"],
.stAppDeployButton,
[data-testid="stMainMenu"],
[data-testid="stDecoration"],
[data-testid="stStatusWidget"],
#MainMenu,
footer {
display: none !important;
visibility: hidden !important;
height: 0 !important;
}
/* Keep header clean and unobtrusive while preserving sidebar toggle if needed */
header[data-testid="stHeader"] {
background: transparent !important;
border-bottom: none !important;
}
/* Main canvas & global typography */
html, body, .stApp,
[data-testid="stAppViewContainer"],
[data-testid="stMain"] {
background-color: var(--bg-canvas) !important;
color: var(--text-primary) !important;
font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}
[data-testid="stMainBlockContainer"] {
padding-top: 2rem !important;
padding-bottom: 3rem !important;
max-width: 1180px !important;
}
h1, h2, h3, h4, h5, h6 {
color: var(--text-primary) !important;
letter-spacing: -0.02em;
font-weight: 700 !important;
}
p, li, span, label {
color: var(--text-secondary);
}
/* White SaaS Sidebar */
section[data-testid="stSidebar"] {
background-color: var(--bg-surface) !important;
border-right: 1px solid var(--border-warm) !important;
box-shadow: 2px 0 18px rgba(28, 25, 23, 0.03);
}
section[data-testid="stSidebar"] > div:first-child {
padding-top: 1.5rem !important;
padding-bottom: 1.5rem !important;
}
/* Sidebar navigation pill buttons */
section[data-testid="stSidebar"] .stButton > button {
width: 100%;
justify-content: flex-start !important;
text-align: left !important;
border-radius: 10px !important;
padding: 0.58rem 0.9rem !important;
font-size: 0.92rem !important;
font-weight: 500 !important;
transition: all 0.16s ease !important;
box-shadow: none !important;
}
section[data-testid="stSidebar"] .stButton > button[kind="secondary"] {
background-color: transparent !important;
color: var(--text-secondary) !important;
border: 1px solid transparent !important;
}
section[data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {
background-color: var(--bg-canvas) !important;
color: var(--text-primary) !important;
border-color: var(--border-warm) !important;
}
section[data-testid="stSidebar"] .stButton > button[kind="primary"] {
background-color: var(--coral-tint) !important;
color: var(--coral-text) !important;
border: 1px solid rgba(249, 115, 96, 0.28) !important;
font-weight: 600 !important;
}
section[data-testid="stSidebar"] .stButton > button[kind="primary"]:hover {
background-color: #FFE4DC !important;
color: var(--coral-hover) !important;
}
/* Main area primary & secondary buttons */
[data-testid="stMain"] .stButton > button[kind="primary"],
[data-testid="stMain"] .stFormSubmitButton > button {
background-color: var(--coral-primary) !important;
color: #FFFFFF !important;
border: 1px solid var(--coral-primary) !important;
border-radius: 10px !important;
font-weight: 600 !important;
padding: 0.58rem 1.15rem !important;
box-shadow: 0 2px 10px rgba(249, 115, 96, 0.22) !important;
transition: all 0.16s ease !important;
}
[data-testid="stMain"] .stButton > button[kind="primary"]:hover,
[data-testid="stMain"] .stFormSubmitButton > button:hover {
background-color: var(--coral-hover) !important;
border-color: var(--coral-hover) !important;
color: #FFFFFF !important;
}
[data-testid="stMain"] .stButton > button[kind="secondary"] {
background-color: var(--bg-surface) !important;
color: var(--text-primary) !important;
border: 1px solid var(--border-input) !important;
border-radius: 10px !important;
font-weight: 500 !important;
}
[data-testid="stMain"] .stButton > button[kind="secondary"]:hover {
border-color: var(--coral-primary) !important;
color: var(--coral-text) !important;
background-color: var(--coral-tint) !important;
}
/* Crisp high-contrast inputs */
.stTextInput label,
.stTextArea label,
.stNumberInput label,
.stSelectbox label,
.stMultiSelect label,
.stDateInput label {
color: var(--text-primary) !important;
font-weight: 500 !important;
font-size: 0.88rem !important;
}
.stTextInput input,
.stTextArea textarea,
.stNumberInput input,
.stDateInput input {
background-color: var(--bg-surface) !important;
color: var(--text-primary) !important;
caret-color: var(--coral-primary) !important;
border: 1px solid var(--border-input) !important;
border-radius: 10px !important;
}
.stTextInput input::placeholder,
.stTextArea textarea::placeholder,
.stNumberInput input::placeholder {
color: var(--placeholder) !important;
opacity: 1 !important;
}
div[data-baseweb="base-input"] {
background-color: var(--bg-surface) !important;
border: 1px solid var(--border-input) !important;
border-radius: 10px !important;
}
div[data-baseweb="base-input"]:focus-within {
border-color: var(--coral-primary) !important;
box-shadow: 0 0 0 3px rgba(249, 115, 96, 0.16) !important;
}
div[data-baseweb="base-input"] input {
border: none !important;
box-shadow: none !important;
background-color: transparent !important;
color: var(--text-primary) !important;
}
.stTextInput input:focus,
.stTextArea textarea:focus,
.stNumberInput input:focus {
border-color: var(--coral-primary) !important;
box-shadow: 0 0 0 3px rgba(249, 115, 96, 0.16) !important;
outline: none !important;
}
div[data-baseweb="select"] > div {
background-color: var(--bg-surface) !important;
color: var(--text-primary) !important;
border: 1px solid var(--border-input) !important;
border-radius: 10px !important;
}
/* Password eye icon visibility */
button[aria-label="Show password text"],
button[aria-label="Hide password text"] {
color: var(--text-muted) !important;
}
/* Tabs styling */
.stTabs [data-baseweb="tab-list"] {
gap: 0.5rem;
border-bottom: 1px solid var(--border-warm);
padding-bottom: 0.25rem;
margin-bottom: 1rem;
}
.stTabs [data-baseweb="tab"] {
border-radius: 8px !important;
padding: 0.45rem 0.95rem !important;
color: var(--text-muted) !important;
font-weight: 500 !important;
background-color: transparent !important;
}
.stTabs [aria-selected="true"] {
background-color: var(--coral-tint) !important;
color: var(--coral-text) !important;
font-weight: 600 !important;
}
.stTabs [data-baseweb="tab-highlight"] {
background-color: var(--coral-primary) !important;
}
/* Elevated white SaaS containers & forms */
[data-testid="stVerticalBlockBorderWrapper"] {
background-color: var(--bg-surface) !important;
border: 1px solid var(--border-warm) !important;
border-radius: 16px !important;
box-shadow: var(--shadow-warm) !important;
padding: 0.5rem !important;
}
[data-testid="stForm"] {
border: none !important;
padding: 0 !important;
background: transparent !important;
}
/* Expander styling */
[data-testid="stExpander"] {
background-color: var(--bg-canvas) !important;
border: 1px solid var(--border-warm) !important;
border-radius: 12px !important;
}
/* Prevent empty box / phantom spacing artifacts */
.element-container:empty,
[data-testid="stMarkdownContainer"] > p:empty {
display: none !important;
margin: 0 !important;
padding: 0 !important;
}
/* Brand & Component Classes */
.brand-wrap {
display: flex;
align-items: center;
gap: 0.65rem;
padding: 0.25rem 0.35rem 1rem 0.35rem;
margin-bottom: 0.75rem;
border-bottom: 1px solid var(--border-warm);
}
.brand-dot {
width: 12px;
height: 12px;
border-radius: 999px;
background: linear-gradient(135deg, #F97360, #E85D4A);
box-shadow: 0 0 0 4px #FFF0EC;
flex-shrink: 0;
}
.brand-name {
font-size: 1rem;
font-weight: 700;
color: #1C1917;
letter-spacing: -0.01em;
line-height: 1.2;
}
.brand-sub {
font-size: 0.74rem;
color: #6B7280;
font-weight: 500;
}
.auth-brand-header {
text-align: center;
margin-bottom: 1.35rem;
}
.auth-brand-pill {
display: inline-flex;
align-items: center;
gap: 0.5rem;
background: #FFFFFF;
border: 1px solid #EFEAE2;
border-radius: 999px;
padding: 0.38rem 0.95rem;
box-shadow: 0 4px 14px rgba(28, 25, 23, 0.04);
margin-bottom: 0.85rem;
}
.auth-brand-title {
font-size: 1.65rem;
font-weight: 700;
color: #1C1917;
margin: 0 0 0.3rem 0;
letter-spacing: -0.02em;
}
.auth-brand-subtitle {
font-size: 0.94rem;
color: #6B7280;
margin: 0;
}
.coral-warning-banner {
background-color: #FFF0EC;
border: 1px solid rgba(249, 115, 96, 0.42);
border-left: 4px solid #F97360;
border-radius: 12px;
padding: 0.85rem 1.05rem;
margin-bottom: 1rem;
color: #1C1917;
font-size: 0.9rem;
line-height: 1.45;
}
.coral-warning-title {
font-weight: 700;
color: #C2410C;
margin-bottom: 0.15rem;
font-size: 0.9rem;
}
.page-header {
margin-bottom: 1.5rem;
}
.page-kicker {
display: inline-block;
font-size: 0.76rem;
font-weight: 600;
text-transform: uppercase;
letter-spacing: 0.06em;
color: #D94836;
background-color: #FFF0EC;
padding: 0.25rem 0.65rem;
border-radius: 999px;
margin-bottom: 0.55rem;
}
.page-title {
font-size: 1.85rem;
font-weight: 700;
color: #1C1917;
margin: 0 0 0.3rem 0;
line-height: 1.2;
}
.page-subtitle {
font-size: 0.96rem;
color: #6B7280;
margin: 0;
}
.kpi-card {
background-color: #FFFFFF;
border: 1px solid #EFEAE2;
border-radius: 16px;
padding: 1.35rem 1.45rem;
box-shadow: 0 4px 20px rgba(28, 25, 23, 0.04);
height: 100%;
}
.kpi-top {
display: flex;
align-items: center;
justify-content: space-between;
margin-bottom: 0.7rem;
}
.kpi-label {
font-size: 0.82rem;
font-weight: 600;
color: #6B7280;
text-transform: uppercase;
letter-spacing: 0.04em;
}
.kpi-badge {
font-size: 0.74rem;
font-weight: 600;
color: #D94836;
background-color: #FFF0EC;
padding: 0.18rem 0.55rem;
border-radius: 999px;
}
.kpi-value {
font-size: 2.05rem;
font-weight: 700;
color: #1C1917;
line-height: 1.1;
margin-bottom: 0.35rem;
}
.kpi-caption {
font-size: 0.84rem;
color: #6B7280;
}
.saas-panel {
background-color: #FFFFFF;
border: 1px solid #EFEAE2;
border-radius: 16px;
padding: 1.5rem 1.65rem;
box-shadow: 0 4px 20px rgba(28, 25, 23, 0.04);
margin-top: 1.25rem;
}
.empty-state-card {
background-color: #FFFFFF;
border: 1px solid #EFEAE2;
border-radius: 16px;
padding: 3rem 2rem;
text-align: center;
box-shadow: 0 4px 20px rgba(28, 25, 23, 0.04);
margin-top: 0.75rem;
}
.empty-state-icon {
display: inline-flex;
align-items: center;
justify-content: center;
width: 52px;
height: 52px;
border-radius: 14px;
background-color: #FFF0EC;
color: #F97360;
font-size: 1.35rem;
font-weight: 700;
margin-bottom: 1rem;
}
.empty-state-title {
font-size: 1.22rem;
font-weight: 700;
color: #1C1917;
margin-bottom: 0.4rem;
}
.empty-state-desc {
font-size: 0.94rem;
color: #6B7280;
max-width: 480px;
margin: 0 auto 1rem auto;
line-height: 1.55;
}
.empty-state-pill {
display: inline-block;
font-size: 0.78rem;
font-weight: 600;
color: #D94836;
background-color: #FFF0EC;
border: 1px solid rgba(249, 115, 96, 0.25);
border-radius: 999px;
padding: 0.28rem 0.8rem;
}
.profile-chip {
background-color: #FAF7F2;
border: 1px solid #EFEAE2;
border-radius: 12px;
padding: 0.85rem 0.95rem;
margin-top: 1rem;
margin-bottom: 0.65rem;
}
.profile-name {
font-size: 0.92rem;
font-weight: 700;
color: #1C1917;
margin-bottom: 0.22rem;
word-break: break-word;
}
.role-badge {
display: inline-block;
font-size: 0.72rem;
font-weight: 600;
text-transform: uppercase;
letter-spacing: 0.05em;
color: #D94836;
background-color: #FFF0EC;
border-radius: 999px;
padding: 0.14rem 0.55rem;
}
/* Auth multi-view card helpers */
.auth-card-heading {
font-size: 1.2rem;
font-weight: 700;
color: #1C1917;
margin-bottom: 0.85rem;
letter-spacing: -0.015em;
}
.auth-divider {
border-top: 1px solid #EFEAE2;
margin: 1rem 0 0.75rem 0;
}
.auth-footer-prompt {
font-size: 0.84rem;
color: #6B7280;
margin-bottom: 0.35rem;
}
/* Sidebar Menu Pill (Collapsed & Expanded States) */
[data-testid="collapsedControl"] button,
[data-testid="stSidebarCollapsedControl"] button,
[data-testid="stExpandSidebarButton"] {
display: inline-flex !important;
align-items: center !important;
gap: 0.35rem !important;
background-color: #FFFFFF !important;
color: #1C1917 !important;
border: 1px solid #EFEAE2 !important;
border-radius: 999px !important;
padding: 0.32rem 0.85rem !important;
box-shadow: 0 2px 10px rgba(28, 25, 23, 0.06) !important;
width: auto !important;
height: auto !important;
transition: all 0.16s ease !important;
}
[data-testid="collapsedControl"] button:hover,
[data-testid="stSidebarCollapsedControl"] button:hover,
[data-testid="stExpandSidebarButton"]:hover {
background-color: #FFF0EC !important;
border-color: #F97360 !important;
color: #D94836 !important;
}
[data-testid="collapsedControl"] button::after,
[data-testid="stSidebarCollapsedControl"] button::after,
[data-testid="stExpandSidebarButton"]::after {
content: "Menu";
font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
font-size: 0.84rem;
font-weight: 600;
color: #1C1917;
letter-spacing: 0.01em;
}
[data-testid="collapsedControl"] button:hover::after,
[data-testid="stSidebarCollapsedControl"] button:hover::after,
[data-testid="stExpandSidebarButton"]:hover::after {
color: #D94836;
}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] {
opacity: 1 !important;
visibility: visible !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button {
display: inline-flex !important;
align-items: center !important;
gap: 0.28rem !important;
background-color: #FAF7F2 !important;
border: 1px solid #EFEAE2 !important;
border-radius: 999px !important;
padding: 0.22rem 0.7rem !important;
width: auto !important;
height: auto !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button:hover {
background-color: #FFF0EC !important;
border-color: #F97360 !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button::after {
content: "Hide";
font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
font-size: 0.78rem;
font-weight: 600;
color: #6B7280;
}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button:hover::after {
color: #D94836;
}
</style>"""

HIDE_SIDEBAR_CSS = """<style>
section[data-testid="stSidebar"],
[data-testid="stSidebarCollapsedControl"],
[data-testid="stSidebarCollapseButton"],
[data-testid="stExpandSidebarButton"],
[data-testid="collapsedControl"] {
display: none !important;
}
</style>"""


def apply_custom_styling(hide_sidebar: bool = False) -> None:
    """Inject the Ivory & Coral SaaS stylesheet into the active Streamlit page."""
    st.markdown(IVORY_CORAL_CSS, unsafe_allow_html=True)
    if hide_sidebar:
        st.markdown(HIDE_SIDEBAR_CSS, unsafe_allow_html=True)
