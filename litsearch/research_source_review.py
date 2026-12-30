"""Find citation variants for a human reader without changing source or evidence identity."""
from __future__ import annotations

import re
from collections import defaultdict
from html import escape as h
from itertools import chain, islice
from pathlib import Path
from urllib.parse import urlsplit

from .core import norm_doi
from .outputs import _write_csv

# One trailing name or link. Never guess where a second locator or prose ends.
_START = re.compile(r"(?:^|[\s:;,：；，。、])((?ai:https?://)|10\.[0-9]{4,9}/)")


def _locator(citation: str) -> tuple[str, str] | None:
    found = _START.finditer(citation)
    match = next(found, None)
    if not match or next(found, None):
        return None
    token = citation[match.start(1):]
    if any(c.isspace() for c in token) or "\\" in token or token.count("://") > 1:
        return None
    if doi := norm_doi(token):
        return "DOI", doi
    if not token.lower().startswith(("http://", "https://")):
        return None
    try:
        url = urlsplit(token)
        host = url.hostname
        if not host or host in {"doi.org", "dx.doi.org"} or url.username is not None:
            return None
        if not url.path.strip("/") or any(c in token for c in '<>"'):
            return None
    except ValueError:
        return None
    return "链接", token


_ORIGIN = ["来源编号", "同源组", "回传序号", "记录序号", "问题编号", "出处"]


def _matches(materials, notes):
    groups, manual = defaultdict(list), []
    sources = ({"来源编号": item["id"], "同源组": item.get("group", ""), "出处": item["citation"]}
               for item in materials)
    for row in chain(sources, notes):
        if key := _locator(row["出处"]):
            groups[key].append(row)
        else:
            manual.append(row)
    matched = [(key, rows) for key, rows in groups.items()
               if len(rows) > 1 and any(r["出处"] != rows[0]["出处"] for r in rows)]
    return matched, manual


def _rows(matches):
    # Keep each receipt coordinate. A single shared link may cover thousands of notes.
    for number, ((kind, value), rows) in enumerate(matches, 1):
        for row in rows:
            yield {"组号": number, "类型": kind, "共同线索": value, **row}


def _label(row, pages):
    if "来源编号" in row:
        uid = row["来源编号"]
        return f'<a href="#source-{uid}">来源 {uid}</a>'
    ref = f'{row["回传序号"]}.{row["记录序号"]}'
    uid = row["问题编号"]
    text = f'回传 {ref}（{uid}）'
    if pages and uid in pages:
        return f'<a href="{pages[uid]}#ref-{ref}">{text}</a>'
    return text


def write_source_review(folder: Path, materials: list[dict], notes: list[dict], summary: dict,
                        pages: dict[str, str] | None = None) -> str:
    """Compare material IDs and only the current, nonduplicate reply rows already selected by intake."""
    matches, manual = _matches(materials, notes)
    total = len(materials) + len(notes)
    located = total - len(manual)
    dois = sum(key[0] == "DOI" for key, _ in matches)
    links = len(matches) - dois
    summary["source_review"] = {"checked": total, "located": located, "doi_groups": dois, "url_groups": links}
    out = ['<section id="locator-checks"><h2>哪些出处共用 DOI 或链接？</h2>'
           f'<p>共查 {len(materials)} 个材料编号和 {len(notes)} 条当前回传观察。'
           f'其中 {located} 项能读到末尾的 DOI 或链接，另 {len(manual)} 项需手动核对。'
           f'不同写法中，{dois} 组共用 DOI，{links} 组列出完全相同的原文链接。</p>'
           '<p class="notice">这里只比文字。请回查原文、版本和共享样本。不同线索也可能指向同一篇文献。'
           '组数不能代表独立研究数，原编号、同源组和判断均保留。</p>']
    if matches:
        _write_csv(folder / "source_checks.csv", _rows(matches), ["组号", "类型", "共同线索", *_ORIGIN])
        out.append('<ol>')
        for (kind, value), rows in matches[:8]:
            variants = {}
            for row in rows:
                variants.setdefault(row["出处"], row)
            refs = "、".join(_label(row, pages) for row in islice(variants.values(), 6))
            out.append(f'<li>{kind}　{h(value)}<br>{len(rows)} 项，{len(variants)} 种写法。{refs}</li>')
        out.extend(('</ol><p class="meta">预览前 8 组，每组列出前 6 种写法各一例。</p>',
                    '<a href="source_checks.csv">按组核对全部不同写法</a>'))
    if manual:
        _write_csv(folder / "source_manual.csv", manual, _ORIGIN)
        refs = "、".join(_label(row, pages) for row in manual[:8])
        more = f'，另有 {len(manual) - 8} 项见表' if len(manual) > 8 else ""
        out.append(f'<div class="note"><strong>未读到单个可比较的标识</strong><p>{refs}{more}</p>'
                   '<a href="source_manual.csv">逐项查看需要手查的出处</a></div>')
    if notes:
        out.append('<p class="meta">回传 2.1 指第 2 份回传的第 1 条观察，按收件顺序查回传观察表。</p>')
    return "".join(out) + "</section>"
