"""AI assistant chat UI: a floating messenger-style widget on every page + a full-page view.

* A circular launcher button (bottom-right) opens/closes the chat window.
* The window has a gradient header with the bot avatar and status, message bubbles
  (bot left / user right), quick-reply chips, a "typing…" indicator and an input box.
* After each assistant turn the dashboard state changed by tools (filters, page, Advanced
  Analytics configuration) is written to ``st.session_state`` and the app reruns, so the real
  widgets, KPI cards and charts reflect what the assistant did. The window stays open.
* Without an API key (or when the free quota is exhausted) questions about using the website
  are still answered from the built-in guide (``src/app_guide.py``).
"""
from __future__ import annotations

import html
import json
from typing import Any

import pandas as pd
import streamlit as st

from src import cache
from src import visualizations as V
from src.app_guide import offline_answer
from src.chatbot import Assistant, AssistantError, RateLimiter, answer_cache_key, get_api_key
from src.semantic_layer import metric
from src.session_manager import get_filters, request_navigation, set_explorer, set_filters

BOT_NAME = "LogiBot"
BOT_AVATAR = ":material/smart_toy:"
USER_AVATAR = ":material/person:"
BOT_ICON_SVG = ('<svg viewBox="0 0 24 24" fill="none" stroke="#1F5AA6" stroke-width="2" stroke-linecap="round" '
                'stroke-linejoin="round"><rect x="4" y="8" width="16" height="11" rx="3"/><path d="M12 4v4"/>'
                '<circle cx="12" cy="3" r="1"/><circle cx="9" cy="13.5" r="1.3" fill="#0F9D9A" stroke="none"/>'
                '<circle cx="15" cy="13.5" r="1.3" fill="#0F9D9A" stroke="none"/><path d="M2 12v3M22 12v3"/></svg>')

#: Quick-reply chips per page (questions about the data and about the website).
SUGGESTIONS: dict[str, list[str]] = {
    "default": ["What can you do?", "Which carrier has the worst DEA?", "How do I use the filters?",
                "What does DEA mean?"],
    "executive": ["Summarise performance", "What is the MoM change in shipments?", "Main problems to prioritise?"],
    "delivery": ["Why is on-time delivery lower than DEA?", "Average C2D by carrier", "Top DEA miss reasons"],
    "network": ["Compare internal vs outsourced", "Is IAK bad or just its countries?", "Worst origin nodes"],
    "customer": ["Main contact reasons", "Which country has the highest KPU?", "Do delays drive contacts?"],
    "geography": ["Top 10 postal codes by DNR", "Worst country by DEA", "How do I filter by country?"],
    "explorer": ["Set up CPU by network and volume type", "How do I use this page?", "Can I run SQL?"],
    "quality": ["Why 955,828 and not 971,618 rows?", "How was the data cleaned?", "Which KPIs are unavailable?"],
    "follow_up": ["Show it as a chart", "Compare with the previous month", "Reset all filters"],
}


# ------------------------------------------------------------------------------ artefacts
def _render_artifact(a: dict[str, Any], key: str) -> None:
    kind = a.get("kind")
    if kind in ("table", "sql_table"):
        df = pd.DataFrame(a.get("data") or [])
        if a.get("title"):
            st.caption(a["title"])
        st.dataframe(df, hide_index=True, width="stretch", height=min(35 * (len(df) + 1) + 3, 280))
        if kind == "sql_table":
            with st.expander("Validated SQL"):
                st.code(a["sql"], language="sql")
        st.download_button("⬇ CSV", df.to_csv(index=False).encode(), file_name="assistant_result.csv",
                           key=f"dl_{key}", mime="text/csv")
        return
    if kind != "chart":
        return
    try:
        fig = build_chart(a)
        V._relabel_legend(fig)
        fig.update_layout(height=300, margin=dict(l=4, r=4, t=40, b=4))
        st.plotly_chart(fig, key=f"chart_{key}", config={"displaylogo": False})
    except Exception as err:  # never break the chat on a chart error
        st.warning(f"Chart could not be rendered: {err}")


def build_chart(a: dict[str, Any]):
    """Rebuild an assistant chart from its spec through the cached query engine."""
    f = a["filters"]
    metrics = a["metrics"]
    ct = a["chart_type"]
    dim, dim2, gran = a.get("dimension"), a.get("secondary_dimension"), a.get("granularity")
    title = a.get("title") or ""
    if ct == "pareto":
        df = cache.reason_pareto(a.get("pareto_kind", "contact"), f)
        return V.pareto(df, title=title or "Pareto")
    if ct in ("histogram", "box"):
        col = metric(metrics[0]).measure_column
        if ct == "box" and dim:
            return V.box_from_stats(cache.box_stats(col, f, dim), metric(metrics[0]).label, title=title)
        return V.histogram_from_counts(cache.histogram(col, f, (-15, 40)), metric(metrics[0]).label, title=title)
    dims = tuple(d for d in (dim, dim2) if d)
    df = cache.grouped(tuple(metrics), f, dims, gran, a.get("min_sample") or 0,
                       metrics[0] if (a.get("top_n") and not gran) else None, False, a.get("top_n"))
    if gran:
        df["period"] = pd.to_datetime(df["period"])
    if ct in ("line", "area"):
        return V.line_chart(df, "period" if gran else dim, metrics, color=dim if gran else None, title=title,
                            area=ct == "area")
    if ct == "heatmap":
        x = "period" if gran else dim2
        if gran:
            df["period"] = df["period"].dt.strftime("%Y-%m-%d")
        return V.heatmap(df, x, dim, metrics[0], title=title)
    if ct == "scatter" and len(metrics) >= 2:
        return V.scatter(df, metrics[0], metrics[1], label=dim, title=title, trendline=True)
    if ct == "treemap" and dim:
        path = [d for d in (dim, dim2) if d]
        return V.treemap(df.dropna(subset=path), path, "n_units", metrics[0], title=title)
    if gran and not dim:
        return V.line_chart(df, "period", metrics, title=title)
    x = dim or "period"
    mode = "stack" if ct == "stacked_bar" else "group"
    if len(metrics) > 1 and not dim2:
        import plotly.express as px
        long = df.melt(id_vars=[x], value_vars=metrics, var_name="metric", value_name="value")
        long["metric"] = long["metric"].map(V.label_of)
        fig = px.bar(long, x=x, y="value", color="metric", barmode="group", title=title)
        fig.update_xaxes(type="category")
        return fig
    return V.bar_chart(df, x, metrics[0], color=dim2 if dim2 else (dim if gran else None), title=title, barmode=mode)


# ------------------------------------------------------------------------------ state changes
def _apply_context(reply) -> bool:
    """Write tool-driven state changes into the shared session state. Returns True if a rerun is needed."""
    ctx = reply.ctx
    rerun = False
    if ctx.filters_changed:
        set_filters(ctx.filters)
        rerun = True
    if ctx.explorer_changed and ctx.explorer:
        set_explorer(ctx.explorer)
        rerun = True
    if ctx.navigate_to:
        request_navigation(ctx.navigate_to)
        rerun = True
    return rerun


def _queue_question(text: str | None) -> None:
    text = (text or "").strip()
    if text:
        st.session_state._pending_question = text


def _on_chat_submit(input_key: str) -> None:
    val = st.session_state.get(input_key)
    _queue_question(getattr(val, "text", val) if val is not None else None)


def _on_chip(chip_key: str) -> None:
    _queue_question(st.session_state.get(chip_key))
    st.session_state[chip_key] = None


def _answer(question: str, page: str) -> bool:
    """Compute the assistant answer for the last user question. Returns True if the dashboard changed."""
    ss = st.session_state
    history = [{"role": m["role"], "content": m["content"], "tools": m.get("tools_summary", "")}
               for m in ss.chat[:-1]]
    key = answer_cache_key(question, get_filters(), history)
    ss.setdefault("_answer_cache", {})
    cached = ss._answer_cache.get(key)
    if cached:
        ss.chat.append({**cached, "cached": True})
        return False
    if not get_api_key():
        txt = offline_answer(question)
        ss.chat.append({"role": "assistant", "offline": True, "content": (
            txt + "\n\n_Offline help — the AI is not configured, so I can explain the website but not compute new "
                  "figures. Use the pages or Advanced Analytics for data._") if txt else (
            "The AI is not configured, so I can only answer questions about using the website (try *How do I use "
            "the filters?*). For data, use the dashboard pages or Advanced Analytics.")})
        return False
    try:
        RateLimiter(ss.ai_calls).check()
        reply = Assistant().ask(question, history=history, filters=get_filters(),
                                explorer=ss.get("explorer"), page=page)
    except AssistantError as err:
        fallback = offline_answer(question)
        content = f"⚠️ {err}"
        if fallback:
            content += f"\n\nMeanwhile, from the website guide:\n\n{fallback}"
        ss.chat.append({"role": "assistant", "content": content, "error": True})
        return False
    except Exception as err:  # unexpected – never expose internals/secrets
        ss.chat.append({"role": "assistant", "content": "⚠️ Unexpected assistant error. The dashboard is unaffected.",
                        "error": True, "debug": type(err).__name__})
        return False
    msg = {"role": "assistant", "content": reply.text, "artifacts": reply.ctx.artifacts,
           "tools": reply.tool_calls, "tools_summary": ", ".join(c["tool"] for c in reply.tool_calls),
           "model": reply.model, "elapsed": round(reply.elapsed_s, 1)}
    ss.chat.append(msg)
    changed = reply.ctx.filters_changed or reply.ctx.navigate_to or reply.ctx.explorer_changed
    if not changed:
        ss._answer_cache[key] = dict(msg)
    return _apply_context(reply)


# ------------------------------------------------------------------------------ rendering
def _bubble(role: str, content: str, *, typing: bool = False) -> None:
    """One message. A hidden marker lets CSS style user vs bot bubbles."""
    marker = "msg-user" if role == "user" else "msg-bot"
    with st.chat_message(role, avatar=USER_AVATAR if role == "user" else BOT_AVATAR):
        st.markdown(f'<span class="{marker}"></span>', unsafe_allow_html=True)
        if typing:
            st.markdown('<div class="typing"><span></span><span></span><span></span></div>', unsafe_allow_html=True)
        else:
            st.markdown(content)


def _conversation(page: str, prefix: str, has_key: bool) -> None:
    ss = st.session_state
    welcome = (f"Hi! 👋 I'm **{BOT_NAME}**, your logistics analyst. Ask me about the data or about how to use "
               "this website — I can also filter the dashboard, open pages and draw charts for you. "
               "English or Spanish.")
    if not has_key:
        welcome += "\n\n_AI is not configured: I can explain the website, but not compute new figures._"
    _bubble("assistant", welcome)
    for i, m in enumerate(ss.chat):
        _bubble(m["role"], m["content"])
        if m["role"] == "assistant":
            for j, a in enumerate(m.get("artifacts") or []):
                _render_artifact(a, f"{prefix}_{i}_{j}")
            if m.get("tools"):
                with st.expander(f"How this was computed · {len(m['tools'])} steps"
                                 f"{' · cached' if m.get('cached') else ''}"):
                    for c in m["tools"]:
                        st.markdown(f"- `{c['tool']}` {'✅' if c['ok'] else '⚠️'}")
                        st.code(json.dumps(c["args"], default=str)[:500], language="json")
                    st.caption(f"Model: {m.get('model')} · {m.get('elapsed')} s")
    if ss.get("_awaiting_answer"):
        _bubble("assistant", "", typing=True)
        return
    chips = SUGGESTIONS["follow_up"] if ss.chat else (SUGGESTIONS.get(page, []) + SUGGESTIONS["default"])[:5]
    chip_key = f"{prefix}_chips_{len(ss.chat)}"
    with st.container(key=f"{prefix}_chipbox"):
        st.pills("Suggestions", list(dict.fromkeys(chips)), key=chip_key, label_visibility="collapsed",
                 on_change=_on_chip, args=(chip_key,))


def _process(page: str, fragment: bool = False) -> None:
    """Two-step flow: show the user bubble + typing indicator first, then compute the answer."""
    ss = st.session_state
    scope = "fragment" if fragment else "app"
    pending = ss.pop("_pending_question", None)
    if pending:
        ss.chat.append({"role": "user", "content": pending[:1500]})
        ss._awaiting_answer = True
        st.rerun(scope=scope)  # show the user bubble + typing indicator immediately
    if ss.get("_awaiting_answer"):
        question = next((m["content"] for m in reversed(ss.chat) if m["role"] == "user"), "")
        try:
            changed = _answer(question, page)
        finally:
            ss._awaiting_answer = False
        # Full rerun only when the assistant changed filters / page / explorer; otherwise just the chat.
        st.rerun(scope="app" if changed else scope)


def _toggle_widget() -> None:
    st.session_state.chat_widget_open = not st.session_state.get("chat_widget_open", False)


def _clear_chat() -> None:
    st.session_state.chat = []
    st.session_state.pop("_answer_cache", None)


def render_chat_widget(page: str) -> None:
    """Floating launcher + messenger window (call once per run, at the end of app.py)."""
    _chat_widget_fragment(page)


@st.fragment
def _chat_widget_fragment(page: str) -> None:
    """Runs as a Streamlit fragment: opening/closing the chat, chips and new messages rerun ONLY this
    widget (instant), not the whole dashboard page with its queries and charts."""
    ss = st.session_state
    ss.setdefault("chat_widget_open", False)
    is_open = ss.chat_widget_open
    with st.container(key="chatfab"):
        st.button("✕" if is_open else "💬", key="chat_fab_btn", on_click=_toggle_widget,
                  help="Close the assistant" if is_open else f"Chat with {BOT_NAME}")
    if not is_open:
        if ss.chat and ss.chat[-1]["role"] == "assistant":
            st.markdown('<div class="chat-fab-dot"></div>', unsafe_allow_html=True)
        return
    has_key = bool(get_api_key())
    status = "Online now" if has_key else "Help mode (AI not configured)"
    with st.container(key="chatwin"):
        st.markdown(
            f'<div class="chat-head"><div class="chat-ava">{BOT_ICON_SVG}</div><div><div class="chat-name">{BOT_NAME}'
            f'</div><div class="chat-status"><span class="dot{"" if has_key else " off"}"></span>{html.escape(status)}'
            '</div></div></div>', unsafe_allow_html=True)
        with st.container(key="chatctl", horizontal=True, gap="small"):
            st.button("⟲", key="chat_clear_btn", on_click=_clear_chat, help="New conversation")
            st.button("✕", key="chat_close_btn", on_click=_toggle_widget, help="Close")
        with st.container(key="chatmsgs", height=420, border=False, autoscroll=True):
            _conversation(page, "w", has_key)
        st.chat_input(f"Reply to {BOT_NAME}…", key="chat_input_widget", on_submit=_on_chat_submit,
                      args=("chat_input_widget",), max_chars=1500)
        st.markdown('<div class="chat-foot">Answers use the dashboard data · ⚡ Google Gemini</div>',
                    unsafe_allow_html=True)
    _process(page, fragment=True)


def render_chat_page(page: str = "assistant") -> None:
    """Full-page conversation (AI Assistant page) sharing the same history and state."""
    has_key = bool(get_api_key())
    with st.container(key="chatpage"):
        with st.container(key="chatpagemsgs", height=560, border=True, autoscroll=True):
            _conversation(page, "p", has_key)
        c1, c2 = st.columns([6, 1], vertical_alignment="center")
        with c1:
            st.chat_input(f"Ask {BOT_NAME} about the data or the website…", key="chat_input_page",
                          on_submit=_on_chat_submit, args=("chat_input_page",), max_chars=1500)
        c2.button("New chat", key="chat_clear_page", on_click=_clear_chat, width="stretch")
    st.caption("Answers are computed from the dashboard data via tools; expand 'How this was computed' to check.")
    _process(page)
