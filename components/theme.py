"""Visual identity: palette, CSS and Plotly template."""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

NAVY = "#0B1F3A"
BLUE = "#1F5AA6"
TEAL = "#0F9D9A"
LIGHT = "#F5F7FA"
GRID = "#E3E8EF"
MUTED = "#5B6B82"
GOOD = "#1E9E5A"
BAD = "#D64545"
PALETTE = [BLUE, TEAL, NAVY, "#7FA7D9", "#5FC4BF", "#F2A541", "#8E6BB8", "#C0504D", "#9AA5B1", "#3D8B37"]
SEQUENTIAL = ["#EAF2FB", "#BCD3EE", "#7FA7D9", "#1F5AA6", "#0B1F3A"]
DIVERGING = [BAD, "#F3B7B7", "#F5F7FA", "#A8DCC0", GOOD]


def register_plotly_template() -> None:
    tpl = go.layout.Template()
    tpl.layout = go.Layout(
        font=dict(family="Inter, Segoe UI, Helvetica, Arial, sans-serif", size=12, color=NAVY),
        colorway=PALETTE,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=48, b=10),
        title=dict(font=dict(size=15, color=NAVY), x=0, xanchor="left"),
        xaxis=dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID, automargin=True),
        yaxis=dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID, automargin=True),
        # legend below the plot: never collides with the title on narrow (mobile) layouts
        legend=dict(orientation="h", yanchor="top", y=-0.2, xanchor="left", x=0, title=None, font=dict(size=11)),
        hoverlabel=dict(bgcolor="white", font_size=12, bordercolor=GRID),
    )
    pio.templates["lid"] = tpl
    pio.templates.default = "plotly_white+lid"


CSS = f"""
<style>
:root {{ --navy:{NAVY}; --blue:{BLUE}; --teal:{TEAL}; --muted:{MUTED}; }}
.block-container {{ padding-top: 1.2rem; padding-bottom: 2rem; max-width: 1600px; }}
[data-testid="stSidebar"] {{ background: {NAVY}; }}
[data-testid="stSidebar"] * {{ color: #E8EEF6; }}
[data-testid="stSidebar"] [data-baseweb="select"] *, [data-testid="stSidebar"] input,
[data-testid="stSidebar"] [data-baseweb="input"] * {{ color: {NAVY} !important; }}
[data-testid="stSidebar"] [data-baseweb="tag"] {{ background: {TEAL} !important; }}
[data-testid="stSidebar"] [data-baseweb="tag"] * {{ color: white !important; }}
[data-testid="stSidebar"] .stButton button {{ background: transparent; border: 1px solid #3A5378; }}
[data-testid="stSidebar"] .stButton button:hover {{ border-color: {TEAL}; color: white; }}
[data-testid="stSidebarNav"] a span {{ color: #E8EEF6 !important; }}
.lid-header {{ background: linear-gradient(90deg, {NAVY} 0%, {BLUE} 100%); color: white; border-radius: 12px;
              padding: 14px 20px; margin-bottom: 10px; }}
.lid-header h1 {{ font-size: 1.45rem; margin: 0; color: white; font-weight: 700; letter-spacing: .2px; }}
.lid-header .sub {{ font-size: .85rem; opacity: .85; margin-top: 2px; }}
.lid-chip {{ display:inline-block; background:#EAF6F6; color:{NAVY}; border:1px solid #BFE5E4; border-radius:14px;
            padding:2px 10px; margin:2px 4px 2px 0; font-size:.78rem; }}
.kpi-card {{ background:white; border:1px solid {GRID}; border-radius:12px; padding:12px 14px 10px 14px;
            box-shadow: 0 1px 2px rgba(11,31,58,.05); height: 100%; }}
.kpi-card .lbl {{ font-size:.74rem; text-transform:uppercase; letter-spacing:.5px; color:{MUTED}; font-weight:600; }}
[data-testid="stSidebar"] [data-testid="stExpander"] details {{ background: rgba(255,255,255,.04); border-color:#2C4466; }}
[data-testid="stSidebar"] [data-testid="stExpander"] summary {{ background: transparent !important; }}
[data-testid="stSidebar"] [data-testid="stExpander"] summary * {{ color: #E8EEF6 !important; }}
[data-testid="stSidebar"] [data-testid="stDateInput"] input {{ color: {NAVY} !important; }}
.kpi-card .lbl {{ overflow-wrap: normal; word-break: normal; hyphens: none; }}
.kpi-card .val {{ font-size:clamp(1.05rem, 1.5vw, 1.55rem); white-space: nowrap; font-weight:700; color:{NAVY}; line-height:1.25; margin-top:2px; }}
.kpi-card .dl {{ font-size:.78rem; margin-top:2px; }}
.kpi-card .dl.better {{ color:{GOOD}; }} .kpi-card .dl.worse {{ color:{BAD}; }}
.kpi-card .dl.neutral, .kpi-card .dl.na {{ color:{MUTED}; }}
.kpi-card .prev {{ font-size:.70rem; color:{MUTED}; }}
.section-title {{ font-size:1.05rem; font-weight:700; color:{NAVY}; margin: 14px 0 4px 0;
                 border-left: 4px solid {TEAL}; padding-left: 8px; }}
.insight {{ background:white; border:1px solid {GRID}; border-left:4px solid {BLUE}; border-radius:8px;
           padding:8px 12px; margin-bottom:6px; font-size:.88rem; }}
.insight.bad {{ border-left-color:{BAD}; }} .insight.good {{ border-left-color:{GOOD}; }}
div[data-testid="stMetric"] {{ background:white; border:1px solid {GRID}; border-radius:10px; padding:8px 12px; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 4px; }}
.stTabs [data-baseweb="tab"] {{ background: white; border-radius: 8px 8px 0 0; padding: 6px 14px; }}
/* ===================== Chat launcher (floating circular button) ===================== */
.st-key-chatfab {{ position: fixed; right: 24px; bottom: 24px; z-index: 1000002; width: auto !important; }}
.st-key-chatfab button {{ width: 60px; height: 60px; min-height: 60px; border-radius: 50%; border: none; padding: 0;
  background: linear-gradient(135deg, {TEAL} 0%, {BLUE} 100%); color: #fff; font-size: 26px; line-height: 1;
  box-shadow: 0 8px 24px rgba(11,31,58,.30); transition: transform .15s ease, box-shadow .15s ease; }}
.st-key-chatfab button:hover {{ transform: scale(1.07); color:#fff; box-shadow: 0 10px 28px rgba(11,31,58,.38); }}
.st-key-chatfab button:focus:not(:active) {{ color:#fff; border:none; }}
.st-key-chatfab button p {{ font-size: 26px; color:#fff; }}
.chat-fab-dot {{ position: fixed; right: 26px; bottom: 70px; width: 14px; height: 14px; border-radius: 50%;
  background: {BAD}; border: 2px solid #fff; z-index: 1000003; }}

/* ===================== Chat window ===================== */
.st-key-chatwin {{ position: fixed; right: 24px; bottom: 96px; width: 390px; z-index: 1000001;
  /* window height adapts to the screen: always >= 34px of free space above it */
  height: min(640px, calc(100vh - 130px)); display: flex; flex-direction: column; flex-wrap: nowrap;
  background: #fff; border-radius: 18px; overflow: hidden; gap: 0 !important;
  box-shadow: 0 18px 48px rgba(11,31,58,.28); border: 1px solid {GRID};
  animation: chatIn .18s ease-out; padding-bottom: 14px; box-sizing: border-box; }}
.st-key-chatwin > * {{ flex-shrink: 0; }}
@keyframes chatIn {{ from {{ opacity: 0; transform: translateY(14px) scale(.98); }} to {{ opacity: 1; transform: none; }} }}
.chat-head {{ display:flex; align-items:center; gap:12px; padding: 14px 92px 14px 16px; color:#fff;
  background: linear-gradient(120deg, {NAVY} 0%, {BLUE} 60%, {TEAL} 100%); }}
.chat-ava {{ width: 40px; height: 40px; border-radius: 50%; background: #fff; display:flex; align-items:center;
  justify-content:center; box-shadow: 0 2px 6px rgba(0,0,0,.15); flex: none; }}
.chat-ava svg {{ width: 24px; height: 24px; }}
.chat-name {{ font-weight: 700; font-size: 1rem; line-height: 1.2; }}
.chat-status {{ font-size: .76rem; opacity: .9; display:flex; align-items:center; gap:6px; }}
.chat-status .dot {{ width: 8px; height: 8px; border-radius: 50%; background: #3DDC84; display:inline-block; }}
.chat-status .dot.off {{ background: #F2A541; }}
.st-key-chatwin [data-testid="stMarkdownContainer"]:has(.chat-head) {{ margin: 0; }}
.st-key-chatctl {{ position: absolute; top: 14px; right: 10px; width: auto !important; z-index: 2; }}
.st-key-chatctl button {{ background: rgba(255,255,255,.14); border: none; color: #fff; min-height: 32px;
  width: 34px; height: 32px; padding: 0; border-radius: 10px; }}
.st-key-chatctl button:hover {{ background: rgba(255,255,255,.28); color:#fff; }}
.st-key-chatctl button p {{ color: #fff; font-size: 15px; }}
.st-key-chatmsgs {{ padding: 6px 12px 4px 12px; background: #fff;
  /* the message list takes whatever height is left inside the window */
  height: 100% !important; min-height: 0 !important; overflow-y: auto; }}
/* Streamlit's wrapper around a fixed-height container carries "flex: 0 0 <height>": let it shrink/grow */
.st-key-chatwin [data-testid="stLayoutWrapper"]:has(> .st-key-chatmsgs) {{
  flex: 1 1 auto !important; height: auto !important; min-height: 0 !important; }}
.st-key-chatwin [data-testid="stChatInput"] {{ margin: 6px 10px 0 10px; width: auto; }}
.st-key-chatwin [data-testid="stChatInput"] > div {{ border-radius: 14px; }}
.chat-foot {{ text-align: center; font-size: .7rem; color: {MUTED}; padding: 2px 0 0 0; line-height: 1.2; }}

/* ===================== Message bubbles (widget + full page) ===================== */
.stElementContainer:has(.msg-user), .stElementContainer:has(.msg-bot) {{ display: none; }}
[data-testid="stChatMessage"] {{ background: transparent !important; padding: 4px 0; gap: 8px; }}
[data-testid="stChatMessage"] > :first-child:not([data-testid="stChatMessageContent"]) {{ width: 32px; height: 32px;
  min-width: 32px; border-radius: 50%; background: linear-gradient(135deg, {TEAL} 0%, {BLUE} 100%); color: #fff;
  display: flex; align-items: center; justify-content: center; }}
[data-testid="stChatMessage"] > :first-child:not([data-testid="stChatMessageContent"]) * {{ color: #fff !important; }}
[data-testid="stChatMessage"]:has(.msg-bot) [data-testid="stChatMessageContent"] {{ background: #F1F4F8;
  color: {NAVY}; border-radius: 4px 16px 16px 16px; padding: 10px 14px; max-width: 92%; flex: 0 1 auto; }}
[data-testid="stChatMessage"]:has(.msg-user) {{ flex-direction: row; justify-content: flex-end; }}
[data-testid="stChatMessage"]:has(.msg-user) > :first-child:not([data-testid="stChatMessageContent"]) {{ display: none; }}
[data-testid="stChatMessage"]:has(.msg-user) [data-testid="stChatMessageContent"] {{
  background: linear-gradient(135deg, {TEAL} 0%, {BLUE} 100%); border-radius: 16px 4px 16px 16px;
  padding: 9px 14px; max-width: 82%; flex: 0 1 auto; margin-left: auto !important; margin-right: 0 !important; }}
[data-testid="stChatMessage"]:has(.msg-user) [data-testid="stChatMessageContent"] * {{ color: #fff !important; }}
[data-testid="stChatMessageContent"] p {{ margin-bottom: .35rem; font-size: .9rem; }}
[data-testid="stChatMessageContent"] table {{ font-size: .8rem; }}
.typing {{ display:flex; gap:4px; padding: 4px 2px; }}
.typing span {{ width: 7px; height: 7px; border-radius: 50%; background: {MUTED}; opacity: .5;
  animation: blink 1.2s infinite ease-in-out; }}
.typing span:nth-child(2) {{ animation-delay: .2s; }} .typing span:nth-child(3) {{ animation-delay: .4s; }}
@keyframes blink {{ 0%, 80%, 100% {{ opacity: .25; transform: translateY(0); }} 40% {{ opacity: 1; transform: translateY(-3px); }} }}

/* Quick-reply chips */
.st-key-w_chipbox, .st-key-p_chipbox {{ padding-left: 40px; }}
.st-key-w_chipbox button, .st-key-p_chipbox button {{ border: 1.5px solid {TEAL} !important; color: {TEAL} !important;
  background: #fff !important; border-radius: 18px !important; font-size: .8rem; padding: 2px 12px; }}
.st-key-w_chipbox button:hover, .st-key-p_chipbox button:hover {{ background: {TEAL} !important; color: #fff !important; }}
.st-key-w_chipbox button *, .st-key-p_chipbox button * {{ color: inherit !important; }}

/* ===================== Responsive ===================== */
@media (max-width: 1100px) {{
  .kpi-card .val {{ font-size: 1.25rem; }}
}}
@media (min-width: 641px) and (max-width: 1100px) {{
  /* tablets: KPI cards 3 per row */
  [data-testid="stHorizontalBlock"]:has(.kpi-card) {{ flex-wrap: wrap !important; gap: 10px !important; }}
  [data-testid="stHorizontalBlock"]:has(.kpi-card) > [data-testid="stColumn"] {{
    flex: 1 1 calc(33.3% - 10px) !important; min-width: calc(33.3% - 10px) !important; }}
}}
@media (max-width: 640px) {{
  .block-container {{ padding-left: .8rem; padding-right: .8rem; padding-top: 3.4rem; }}
  /* KPI cards: 2 per row on phones instead of one long column */
  [data-testid="stHorizontalBlock"]:has(.kpi-card) {{ flex-wrap: wrap !important; gap: 8px !important; }}
  [data-testid="stHorizontalBlock"]:has(.kpi-card) > [data-testid="stColumn"] {{
    flex: 1 1 calc(50% - 8px) !important; min-width: calc(50% - 8px) !important; width: calc(50% - 8px) !important; }}
  .kpi-card .lbl {{ font-size: .66rem; }}
  .kpi-card .dl, .kpi-card .prev {{ font-size: .68rem; }}
  .lid-header {{ padding: 10px 14px; border-radius: 10px; }}
  .lid-header h1 {{ font-size: 1.12rem; }}
  .lid-header .sub {{ font-size: .74rem; }}
  .kpi-card {{ padding: 10px 12px; }}
  .kpi-card .val {{ font-size: 1.15rem; }}
  .section-title {{ font-size: .98rem; }}
  .st-key-chatfab {{ right: 14px; bottom: 14px; }}
  .st-key-chatfab button {{ width: 54px; height: 54px; min-height: 54px; }}
  .chat-fab-dot {{ right: 14px; bottom: 58px; }}
  .st-key-chatwin {{ left: 8px; right: 8px; width: auto; bottom: 78px; border-radius: 16px;
    height: calc(100vh - 110px); }}
  .js-plotly-plot .modebar {{ display: none !important; }}
}}

</style>
"""


def apply_theme() -> None:
    register_plotly_template()
    st.markdown(CSS, unsafe_allow_html=True)


def section(title: str, help_text: str | None = None) -> None:
    st.markdown(f'<div class="section-title">{title}</div>', unsafe_allow_html=True)
    if help_text:
        st.caption(help_text)
