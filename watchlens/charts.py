"""Tiny dependency-free SVG/HTML chart helpers. Colours come from CSS variables."""

from __future__ import annotations

from html import escape
from typing import List, Optional, Sequence, Tuple


def _fmt(v: float) -> str:
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.1f}"


def columns(labels: Sequence[str], values: Sequence[float], *, tips: Optional[Sequence[str]] = None,
            show_label: Optional[Sequence[bool]] = None, height: int = 190, width: int = 560,
            highlight_max: bool = True, label_anchor: str = "middle", aria: str = "") -> str:
    """Vertical bar chart as inline SVG. Hover a bar for its exact value."""
    n = len(values)
    if n == 0:
        return ""
    w = width
    slot = w / n
    top, bottom = 8, 22
    ph = height - top - bottom
    vmax = max(values) or 1
    imax = max(range(n), key=lambda i: values[i])
    parts = [f'<svg class="chart" viewBox="0 0 {w:.0f} {height}" role="img" aria-label="{escape(aria)}" '
             f'preserveAspectRatio="xMidYMid meet">']
    parts.append(f'<line x1="0" y1="{top + ph}" x2="{w}" y2="{top + ph}" class="axis"/>')
    gap = max(1, slot * 0.18)
    for i, v in enumerate(values):
        h = ph * v / vmax
        x = i * slot + gap / 2
        cls = "bar hi" if (highlight_max and i == imax and v > 0) else "bar"
        tip = tips[i] if tips else f"{labels[i]}: {_fmt(v)}"
        parts.append(f'<rect class="{cls}" x="{x:.1f}" y="{top + ph - h:.1f}" width="{slot - gap:.1f}" '
                     f'height="{max(h, 0):.1f}" rx="2"><title>{escape(tip)}</title></rect>')
        if show_label is None or show_label[i]:
            x_lbl = i * slot + (slot / 2 if label_anchor == "middle" else gap / 2)
            parts.append(f'<text class="lbl" x="{x_lbl:.1f}" y="{height - 6}" '
                         f'text-anchor="{label_anchor}">{escape(labels[i])}</text>')
    parts.append("</svg>")
    return "".join(parts)


def heatmap(matrix: List[List[int]], row_labels: Sequence[str], aria: str = "") -> str:
    """7x24 weekday-by-hour heatmap."""
    cw, ch, left, top = 26, 22, 34, 4
    cols = len(matrix[0])
    w = left + cw * cols
    h = top + ch * len(matrix) + 20
    vmax = max(max(r) for r in matrix) or 1
    parts = [f'<svg class="chart" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(aria)}">']
    for r, row in enumerate(matrix):
        y = top + r * ch
        parts.append(f'<text class="lbl" x="{left - 6}" y="{y + ch * 0.68:.1f}" text-anchor="end">'
                     f'{escape(row_labels[r])}</text>')
        for c, v in enumerate(row):
            op = 0.06 + 0.94 * (v / vmax) ** 0.7 if v else 0.04
            parts.append(f'<rect class="cell" x="{left + c * cw + 1}" y="{y + 1}" width="{cw - 2}" '
                         f'height="{ch - 2}" rx="3" fill-opacity="{op:.2f}">'
                         f'<title>{escape(row_labels[r])} {c:02d}:00 - {v:,} videos</title></rect>')
    for c in range(0, cols, 3):
        parts.append(f'<text class="lbl" x="{left + c * cw + cw / 2}" y="{h - 4}" '
                     f'text-anchor="middle">{c:02d}</text>')
    parts.append("</svg>")
    return "".join(parts)


def ranked(rows: List[Tuple[str, float, str]], *, unit: str = "", limit: Optional[int] = None) -> str:
    """Ranked list with inline bars. rows = (label_html, value, sub_text)."""
    if not rows:
        return '<p class="muted">Nothing to show.</p>'
    vmax = max(v for _, v, _ in rows) or 1
    out = ['<ol class="ranked">']
    for i, (label_html, v, sub) in enumerate(rows):
        hidden = ' class="more"' if limit and i >= limit else ""
        pct = 100 * v / vmax
        out.append(
            f'<li{hidden}><div class="rk-top"><span class="rk-label">{label_html}</span>'
            f'<span class="rk-val">{_fmt(v)}{escape(unit)}</span></div>'
            f'<div class="rk-bar"><span style="width:{pct:.1f}%"></span></div>'
            + (f'<div class="rk-sub">{escape(sub)}</div>' if sub else "") + "</li>")
    out.append("</ol>")
    if limit and len(rows) > limit:
        out.append(f'<button class="toggle" type="button" data-n="{len(rows) - limit}">'
                   f'Show {len(rows) - limit} more</button>')
    return "".join(out)
