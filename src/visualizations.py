"""Plotly chart builders (all inputs are pre-aggregated DataFrames) + cross-filter helper."""
from __future__ import annotations

import json
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from components.theme import BAD, BLUE, GOOD, NAVY, PALETTE, SEQUENTIAL, TEAL
from .semantic_layer import DIMENSIONS, METRICS, metric, plotly_format

MAX_CATEGORIES_PLOTTED = 60


def label_of(key: str) -> str:
    if key in DIMENSIONS:
        return DIMENSIONS[key].label
    if key == "period":
        return "Period"
    if key == "n_units":
        return "Units"
    try:
        return metric(key).label
    except KeyError:
        return key


def _fmt_axis(fig: go.Figure, metric_key: str, axis: str = "y") -> None:
    try:
        m = metric(metric_key)
    except KeyError:
        return
    fmt = plotly_format(m.unit)
    upd = dict(tickformat=fmt if m.unit == "pct" else None, title_text=m.label)
    (fig.update_yaxes if axis == "y" else fig.update_xaxes)(**{k: v for k, v in upd.items() if v is not None})


def _hover(metric_key: str) -> str:
    try:
        return f":{plotly_format(metric(metric_key).unit)}"
    except KeyError:
        return ":,.0f"


def _labels(df: pd.DataFrame) -> dict[str, str]:
    return {c: label_of(c) for c in df.columns}


def _hover_fmt(df: pd.DataFrame, *cols: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for c in cols:
        if c and c in df.columns:
            try:
                out[c] = ":" + plotly_format(metric(c).unit)
            except KeyError:
                pass
    if "n_units" in df.columns:
        out["n_units"] = ":,"
    return out


def line_chart(df: pd.DataFrame, x: str, metrics: list[str], color: str | None = None, *, title: str = "",
               area: bool = False) -> go.Figure:
    if color:
        fig = (px.area if area else px.line)(df, x=x, y=metrics[0], color=color, title=title, labels=_labels(df),
                                              hover_data=_hover_fmt(df, metrics[0]),
                                              color_discrete_sequence=PALETTE, markers=not area)
        _fmt_axis(fig, metrics[0])
    elif len(metrics) == 1:
        fig = (px.area if area else px.line)(df, x=x, y=metrics[0], title=title, markers=not area,
                                              color_discrete_sequence=PALETTE)
        _fmt_axis(fig, metrics[0])
    else:
        long = df.melt(id_vars=[x], value_vars=metrics, var_name="metric", value_name="value")
        long["metric"] = long["metric"].map(label_of)
        fig = (px.area if area else px.line)(long, x=x, y="value", color="metric", title=title, markers=not area,
                                              color_discrete_sequence=PALETTE)
        units = {metric(m).unit for m in metrics}
        if units == {"pct"}:
            fig.update_yaxes(tickformat=".1%", title_text="Rate")
        else:
            fig.update_yaxes(title_text="Value")
    fig.update_xaxes(title_text=label_of(x))
    if len(metrics) == 1:
        fig.update_traces(hovertemplate=f"%{{x}}<br>{label_of(metrics[0])}: %{{y{_hover(metrics[0])}}}<extra></extra>"
                          if not color else None)
    return fig


def dual_axis_chart(df: pd.DataFrame, x: str, bar_metric: str, line_metric: str, *, title: str = "") -> go.Figure:
    fig = go.Figure()
    fig.add_bar(x=df[x], y=df[bar_metric], name=label_of(bar_metric), marker_color="#BCD3EE",
                hovertemplate=f"%{{x}}<br>{label_of(bar_metric)}: %{{y{_hover(bar_metric)}}}<extra></extra>")
    fig.add_scatter(x=df[x], y=df[line_metric], name=label_of(line_metric), yaxis="y2", mode="lines+markers",
                    line=dict(color=TEAL, width=2.5),
                    hovertemplate=f"%{{x}}<br>{label_of(line_metric)}: %{{y{_hover(line_metric)}}}<extra></extra>")
    m2 = metric(line_metric)
    fig.update_layout(title=title, yaxis=dict(title=label_of(bar_metric)),
                      yaxis2=dict(title=label_of(line_metric), overlaying="y", side="right", showgrid=False,
                                  tickformat=".1%" if m2.unit == "pct" else None))
    return fig


def bar_chart(df: pd.DataFrame, x: str, y: str, color: str | None = None, *, title: str = "",
              horizontal: bool = False, barmode: str = "group", reference: float | None = None,
              color_by_value: bool = False) -> go.Figure:
    df = df.head(MAX_CATEGORIES_PLOTTED)
    kwargs: dict[str, Any] = dict(title=title, barmode=barmode, color_discrete_sequence=PALETTE,
                                  hover_data=_hover_fmt(df, y), labels=_labels(df))
    if color_by_value and not color:
        kwargs.update(color=y, color_continuous_scale=SEQUENTIAL)
    elif color:
        kwargs["color"] = color
    if horizontal:
        fig = px.bar(df, y=x, x=y, orientation="h", **kwargs)
        fig.update_yaxes(type="category", title_text=label_of(x), autorange="reversed")
        _fmt_axis(fig, y, "x")
    else:
        fig = px.bar(df, x=x, y=y, **kwargs)
        fig.update_xaxes(type="category", title_text=label_of(x))
        _fmt_axis(fig, y, "y")
    if color_by_value:
        fig.update_coloraxes(showscale=False)
    if reference is not None:
        (fig.add_vline if horizontal else fig.add_hline)(
            reference, line_dash="dash", line_color=NAVY,
            annotation_text=f"Overall {format_ref(y, reference)}", annotation_position="top")
    return fig


def format_ref(metric_key: str, value: float) -> str:
    from .semantic_layer import format_value
    return format_value(value, metric(metric_key).unit)


def heatmap(df: pd.DataFrame, x: str, y: str, z: str, *, title: str = "", reverse: bool = False) -> go.Figure:
    pv = df.pivot_table(index=y, columns=x, values=z, aggfunc="first")
    m = metric(z)
    text = pv.map(lambda v: "" if pd.isna(v) else format_ref(z, v))
    scale = SEQUENTIAL[::-1] if reverse else SEQUENTIAL
    if m.higher_is_better is True:
        scale = [BAD, "#F7D2D2", "#F5F7FA", "#A8DCC0", GOOD]
    elif m.higher_is_better is False:
        scale = [GOOD, "#A8DCC0", "#F5F7FA", "#F7D2D2", BAD]
    fig = go.Figure(go.Heatmap(z=pv.values, x=[str(c) for c in pv.columns], y=[str(i) for i in pv.index],
                               text=text.values, texttemplate="%{text}", colorscale=scale,
                               hovertemplate=f"{label_of(x)}: %{{x}}<br>{label_of(y)}: %{{y}}<br>{m.label}: %{{text}}<extra></extra>",
                               colorbar=dict(tickformat=".0%" if m.unit == "pct" else None, title=None)))
    fig.update_layout(title=title, xaxis_title=label_of(x), yaxis_title=label_of(y))
    fig.update_xaxes(type="category")
    fig.update_yaxes(type="category")
    return fig


def histogram_from_counts(df: pd.DataFrame, value_label: str, *, title: str = "", color: str | None = None,
                          normalise: bool = False) -> go.Figure:
    d = df.copy()
    y = "n"
    if normalise and color:
        d["share"] = d["n"] / d.groupby(color)["n"].transform("sum")
        y = "share"
    elif normalise:
        d["share"] = d["n"] / d["n"].sum()
        y = "share"
    fig = px.bar(d, x="value", y=y, color=color, barmode="group" if color else "relative", title=title,
                 color_discrete_sequence=PALETTE)
    fig.update_layout(bargap=0.05)
    fig.update_xaxes(title_text=value_label, dtick=1 if d["value"].nunique() <= 40 else None)
    fig.update_yaxes(title_text="Share of units" if normalise else "Units", tickformat=".1%" if normalise else ",")
    return fig


def box_from_stats(df: pd.DataFrame, value_label: str, *, title: str = "") -> go.Figure:
    fig = go.Figure()
    for i, r in df.reset_index(drop=True).iterrows():
        fig.add_trace(go.Box(name=str(r["grp"]), q1=[r["q1"]], median=[r["median"]], q3=[r["q3"]],
                             lowerfence=[r["lower"]], upperfence=[r["upper"]], mean=[r["mean"]],
                             marker_color=PALETTE[i % len(PALETTE)], boxmean=True,
                             hovertemplate=None))
    fig.update_layout(title=title, showlegend=False, yaxis_title=value_label)
    fig.add_annotation(text="Whiskers = P5–P95 · dashed = mean", xref="paper", yref="paper", x=1, y=1.08,
                       showarrow=False, font=dict(size=10, color="#5B6B82"))
    return fig


def pareto(df: pd.DataFrame, *, title: str = "", value_label: str = "Contacts") -> go.Figure:
    fig = go.Figure()
    fig.add_bar(x=df["reason"], y=df["value"], name=value_label, marker_color=BLUE,
                hovertemplate="%{x}<br>" + value_label + ": %{y:,}<extra></extra>")
    fig.add_scatter(x=df["reason"], y=df["cumulative_share"], name="Cumulative %", yaxis="y2",
                    mode="lines+markers", line=dict(color=TEAL, width=2.5),
                    hovertemplate="%{x}<br>Cumulative: %{y:.1%}<extra></extra>")
    fig.add_hline(y=0.8, yref="y2", line_dash="dot", line_color=BAD, annotation_text="80%")
    fig.update_layout(title=title, yaxis=dict(title=value_label),
                      yaxis2=dict(overlaying="y", side="right", range=[0, 1.05], tickformat=".0%", showgrid=False))
    fig.update_xaxes(type="category")
    return fig


def scatter(df: pd.DataFrame, x: str, y: str, *, size: str | None = "n_units", label: str | None = None,
            color: str | None = None, title: str = "", trendline: bool = False) -> go.Figure:
    fig = px.scatter(df, x=x, y=y, size=size, color=color, hover_name=label, title=title,
                     color_discrete_sequence=PALETTE, size_max=40, labels=_labels(df),
                     hover_data=_hover_fmt(df, x, y))
    _fmt_axis(fig, x, "x")
    _fmt_axis(fig, y, "y")
    if trendline and len(df) >= 3:
        d = df[[x, y]].dropna().astype(float)
        if len(d) >= 3 and d[x].std() > 0:
            import numpy as np
            b, a = np.polyfit(d[x], d[y], 1)
            xs = np.linspace(d[x].min(), d[x].max(), 20)
            fig.add_scatter(x=xs, y=a + b * xs, mode="lines", name="Linear fit (unweighted)",
                            line=dict(color=NAVY, dash="dash"))
    return fig


def treemap(df: pd.DataFrame, path: list[str], size: str, color: str, *, title: str = "") -> go.Figure:
    m = metric(color)
    scale = SEQUENTIAL if m.higher_is_better is None else (
        [BAD, "#F5F7FA", GOOD] if m.higher_is_better else [GOOD, "#F5F7FA", BAD])
    fig = px.treemap(df, path=path, values=size, color=color, color_continuous_scale=scale, title=title,
                     hover_data={color: f"{plotly_format(m.unit)}"})
    fig.update_coloraxes(colorbar_tickformat=".1%" if m.unit == "pct" else None, colorbar_title=None)
    return fig


def choropleth(df: pd.DataFrame, metric_key: str, *, title: str = "") -> go.Figure:
    m = metric(metric_key)
    scale = SEQUENTIAL if m.higher_is_better is None else (
        [BAD, "#F7D2D2", "#A8DCC0", GOOD] if m.higher_is_better else [GOOD, "#A8DCC0", "#F7D2D2", BAD])
    fig = px.choropleth(df, locations="country_iso3", color=metric_key, hover_name="country_name",
                        hover_data={"country_iso3": False, metric_key: plotly_format(m.unit), "n_units": ":,"},
                        color_continuous_scale=scale, scope="europe", title=title)
    fig.update_geos(fitbounds="locations", visible=True, showcountries=True, countrycolor="#C9D3DF",
                    showland=True, landcolor="#F0F3F7", bgcolor="rgba(0,0,0,0)")
    fig.update_layout(height=520, margin=dict(l=0, r=0, t=40, b=0),
                      coloraxis_colorbar=dict(title=None, tickformat=".1%" if m.unit == "pct" else None))
    return fig


# ------------------------------------------------------------------------------- cross-filter
def _relabel_legend(fig: go.Figure) -> None:
    title = fig.layout.legend.title.text if fig.layout.legend and fig.layout.legend.title else None
    generic = ("metric", "variable", "group", "Group")
    if title and (title in DIMENSIONS or title in generic):
        fig.update_layout(legend_title_text=None if title in generic else label_of(title))
    ca = fig.layout.coloraxis
    if ca and ca.colorbar and ca.colorbar.title and ca.colorbar.title.text:
        t = ca.colorbar.title.text
        if t in DIMENSIONS or t in METRICS_KEYS:
            fig.update_coloraxes(colorbar_title_text=None)


METRICS_KEYS = set(METRICS)


def show(fig: go.Figure, key: str, *, filter_key: str | None = None, axis: str = "x", height: int | None = None) -> None:
    """Render a chart. If ``filter_key`` is given, clicking/selecting marks sets that global filter.

    The selection is applied only when it changes (signature tracked per chart), so clearing a
    filter elsewhere is not overridden by a stale chart selection.
    """
    _relabel_legend(fig)
    if height:
        fig.update_layout(height=height)
    config = {"displaylogo": False, "toImageButtonOptions": {"format": "png", "scale": 2},
              "modeBarButtonsToRemove": ["lasso2d"] if not filter_key else []}
    if not filter_key:
        st.plotly_chart(fig, key=key, config=config)
        return
    event = st.plotly_chart(fig, key=key, config=config, on_select="rerun", selection_mode=("points", "box"))
    try:
        points = event.selection.points  # type: ignore[union-attr]
    except AttributeError:
        points = []
    values: list[str] = []
    for p in points or []:
        v = p.get("location") or p.get("label") or p.get(axis) or p.get("y" if axis == "x" else "x")
        if v is not None:
            values.append(str(v))
    sig = json.dumps(sorted(set(values)))
    seen = st.session_state._selection_seen
    if values and seen.get(key) != sig:
        seen[key] = sig
        from .session_manager import get_filters, set_filters
        f = dict(get_filters())
        if filter_key == "country_iso3":
            from .data_cleaning import COUNTRY_ISO3
            inv = {v: k for k, v in COUNTRY_ISO3.items()}
            filter_key, values = "country", [inv.get(v, v) for v in values]
        f[filter_key] = sorted(set(values))
        set_filters(f)
        st.rerun()
    elif not values:
        seen.pop(key, None)
