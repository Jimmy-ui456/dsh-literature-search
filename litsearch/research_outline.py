"""Record an editor's reasons for changing an outline across two exact notebooks."""
from __future__ import annotations

from dataclasses import dataclass
from html import escape as h
from pathlib import Path

from .outputs import _write_csv
from .synthesis_plan import _text
from .synthesis_sources import read_json

_SIDES = {"old": "上轮", "new": "本轮"}
_TEXT = {"decision": "改纲决定", "reason": "理由", "limits": "限制与待查"}
_KEYS = {"old", "new", "old_notes", "new_notes", *_TEXT}
_DECISIONS = ["组", "上轮问题", "本轮问题", *_TEXT.values(), "填写情况", "选作依据数", "可查观察数", "提示"]
_EVIDENCE = ["组", "轮次", "问题编号", "章节", "问题", "待检验判断", "视角", "记录编号", "选作依据", "方向",
             "来源编号", "出处", "同源组", "位置", "条件", "观察", "本题提示"]

REVIEW_STYLE = """
#outline-review .directions>div{align-self:start;padding:14px 16px}
#outline-review .directions>div+div{background:#f1f7fa}
#outline-review .directions>div>strong{color:#476460;font-size:.88em}
#outline-review details{padding:5px 0;border-top:1px solid #cfdfdc}
#outline-review summary{cursor:pointer}
#outline-review summary:focus-visible{outline:3px solid #9c4e00;outline-offset:2px}
#outline-review details[open]{background:white;padding:8px 10px;border-radius:6px}
#outline-review details+p:not(.meta){margin-top:16px}
"""


def _ids(values, available, name: str) -> None:
    if (not isinstance(values, list) or len(values) > len(available)
            or any(not isinstance(v, str) or v not in available for v in values)
            or len(set(values)) != len(values)):
        raise ValueError(f"{name}应列出对应轮次和本组内不重复的编号。没有时填 []")


def prepare_review(request: Path | bool, previous: dict, current: dict,
                   previous_id: str, current_id: str) -> dict:
    points = {side: {p["id"]: p for p in data["points"]}
              for side, data in (("old", previous), ("new", current))}
    if request is True:
        # Match literal IDs only. Renames, splits and merges require human input.
        rows = [{**{side: [uid] if uid in group else [] for side, group in points.items()},
                 **dict.fromkeys(_TEXT, ""), "old_notes": [], "new_notes": []}
                for uid in dict.fromkeys([*points["new"], *points["old"]])]
        return {"schema_version": 1, "previous": previous_id, "current": current_id, "decisions": rows}
    if not isinstance(request, Path):
        raise ValueError("改纲说明需指定文件或请求空表")
    review = read_json(request)
    if (not isinstance(review, dict) or set(review) != {"schema_version", "previous", "current", "decisions"}
            or type(review["schema_version"]) is not int or review["schema_version"] != 1):
        raise ValueError("改纲说明格式有误，请使用 --outline-review 生成的模板")
    if review["previous"] != previous_id or review["current"] != current_id:
        raise ValueError("改纲说明与两轮研究记录的版本不符。请核对输入，用这两轮重新生成模板并逐项复查。")
    rows = review["decisions"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= sum(map(len, points.values())):
        raise ValueError("改纲说明需要分组列出两轮问题，每组至少包含一道题")
    used = {side: set() for side in _SIDES}
    for number, row in enumerate(rows, 1):
        name = f"改纲说明第 {number} 组"
        if not isinstance(row, dict) or set(row) != _KEYS or not (row["old"] or row["new"]):
            raise ValueError(f"{name}需保留模板字段并至少列出一个问题")
        for field, title in _TEXT.items():
            if row[field] != "":
                row[field] = _text(row[field], f"{name}的{title}")
        for side, label in _SIDES.items():
            group = row[side]
            _ids(group, points[side], f"{name}的{label}问题")
            if used[side].intersection(group):
                raise ValueError(f"{name}的{label}问题已在别组列出，请将拆分或合并的题目放在同一组")
            used[side].update(group)
            available = {n["id"] for uid in group for n in points[side][uid]["observations"]}
            _ids(row[side + "_notes"], available, f"{name}的{label}观察")
    for side, label in _SIDES.items():
        if missing := points[side].keys() - used[side]:
            raise ValueError(f"改纲说明遗漏{label}问题 {min(missing)}。暂未决定的题目也请留一组，说明可暂空。")
    return review


@dataclass
class _Question:
    base: dict
    notes: list
    sources: dict
    chosen: set
    missing: set
    flags: list[str]


def _question(number: int, label: str, point: dict, sources: dict, chosen: set, started: bool,
              stances: dict) -> _Question:
    """Keep each proposition and each round separate, including inside a merge."""
    notes = point["observations"]
    selected = {n["stance"] for n in notes if n["id"] in chosen}
    omitted = {n["stance"] for n in notes if n["stance"] in ("support", "challenge")} - selected if started else set()
    flags = [f'{label} {point["id"]} 未选{stances[key]}' for key in ("support", "challenge") if key in omitted]
    base = {"组": number, "轮次": label, "问题编号": point["id"], "章节": point["section"],
            "问题": point["question"], "待检验判断": point.get("proposition", ""), "视角": point["perspective"],
            "本题提示": "。".join(flags) if notes else "暂无观察"}
    return _Question(base, notes, sources, chosen, omitted, flags)


def _evidence(groups: list[list[_Question]], stances: dict):
    for group in groups:
        for item in group:
            base = item.base
            if not item.notes:
                yield base
            for note in item.notes:
                source = item.sources[note["source"]]
                yield {**base, "记录编号": note["id"], "选作依据": "是" if note["id"] in item.chosen else "否",
                       "方向": stances[note["stance"]], "来源编号": source["id"], "出处": source["citation"],
                       "同源组": source.get("group", ""), "位置": note["location"], "条件": note["conditions"],
                       "观察": note["finding"], "视角": note.get("perspective", base["视角"])}


def _examples(item: _Question, selected: list) -> list:
    # Include each missing direction, and keep even a late counterexample visible.
    omitted, picked = {}, {}
    for note in item.notes:
        if note["stance"] in item.missing:
            omitted.setdefault(note["stance"], note)
    for note in selected:
        picked.setdefault(note["stance"], note)
    preview = list(picked.values())
    if len(selected) > len(preview) and len(preview) < 4:
        shown = {n["id"] for n in preview}
        for note in selected:
            if note["id"] not in shown:
                preview.append(note)
                if len(preview) == 4:
                    break
    return [*omitted.values(), *preview]


def _reference(note: dict, current: bool) -> str:
    # The main page only contains this round's observations, even for a reused ID.
    key = note["id"]
    return f'<a href="#note-{key}">{key}</a>' if current else key


def _excerpt(item: _Question, note: dict) -> str:
    return (f'<p>{h(note["finding"])}</p><p class="meta">条件　{h(note["conditions"])}'
            f'<br>位置　{h(note["location"])}'
            f'<br>出处　{h(item.sources[note["source"]]["citation"])}</p>')


def _alternatives(item: _Question, selected: list, current: bool, stances: dict) -> str:
    """Keep partial choices separate from entirely missing directions and from other questions."""
    parts = []
    for side in ("support", "challenge"):
        used = sum(n["stance"] == side for n in selected)
        if not used:
            continue
        others = [n for n in item.notes if n["stance"] == side and n["id"] not in item.chosen]
        if not others:
            continue
        count = len(others)
        parts.append(f'<details class="basis"><summary>{stances[side]}共 {used + count} 条，选用 {used} 条。'
                     f'另有 {count} 条同方向记录</summary>')
        examples = others if count <= 2 else (others[0], others[-1])
        for note in examples:
            parts.append(f'<p><b>{_reference(note, current)}</b>　来源 {note["source"]}</p>')
            parts.append(_excerpt(item, note))
        if count > 2:
            base = item.base
            parts.append(f'<p class="meta">只预览未选记录的首尾两条。另 {count - 2} 条见'
                         f'<a href="outline_evidence.csv">完整依据表</a>第 {base["组"]} 组，'
                         f'{base["轮次"]} {base["问题编号"]}。</p>')
        parts.append('</details>')
    return "".join(parts)


def _preview(item: _Question, current: bool, stances: dict) -> tuple[str, str]:
    base, notes = item.base, item.notes
    uid = base["问题编号"]
    jump = ""
    link = f'<a href="#point-{uid}">{uid}</a>' if current else uid
    parts = [f'<p><b>{link}　{h(base["章节"])}</b><br>{h(base["问题"])}</p>']
    if base["待检验判断"]:
        parts.append(f'<p class="meta">待检验　{h(base["待检验判断"])}</p>')
    if base["本题提示"]:
        parts.append(f'<p class="notice flag">{h(base["本题提示"])}</p>')
    if notes:
        selected = [n for n in notes if n["id"] in item.chosen]
        parts.append(f'<p class="meta">选用 {len(selected)} / {len(notes)} 条观察</p>')
        for note in _examples(item, selected):
            ref = _reference(note, current)
            label = "未选" if note["id"] not in item.chosen else "已选"
            parts.append(f'<details><summary>{label}{stances[note["stance"]]}　{ref}　'
                         f'<small>来源 {note["source"]}</small></summary>'
                         f'{_excerpt(item, note)}</details>')
        if len(selected) > 4:
            parts.append('<p class="meta">另有选用记录，见完整依据表。</p>')
        if more := _alternatives(item, selected, current, stances):
            target = f'outline-more-{"new" if current else "old"}-{uid}'
            jump = f'<a href="#{target}">第 {base["组"]} 组 · {base["轮次"]} {uid}</a>'
            parts.append(f'<div id="{target}">{more}</div>')
    return "".join(parts), jump


def _partial_links(links: list[str]) -> str:
    if not links:
        return ""
    intro = f"有 {len(links)} 处只选了部分同方向记录，按轮次和问题核对条件。"
    refs = "　".join(links)
    if len(links) > 6:
        return f'<details class="basis"><summary>{intro}</summary><p>{refs}</p></details>'
    return f'<p class="basis">{intro}<br>{refs}</p>'


def write_review(folder: Path, review: dict, previous: dict, current: dict, stances: dict, summary: dict) -> str:
    indexes = {side: ({p["id"]: p for p in study["points"]}, {m["id"]: m for m in study["materials"]})
               for side, study in (("old", previous), ("new", current))}
    counts = {"groups": len(review["decisions"]), "filled": 0, "pending": 0, "omitted": 0,
              "without_notes": 0, "selected_notes": 0}
    groups, decisions, parts, flagged, partial = [], [], [], [], []
    for number, row in enumerate(review["decisions"], 1):
        missing = [title for field, title in _TEXT.items() if not row[field]]
        chosen = len(row["old_notes"]) + len(row["new_notes"])
        started = bool(chosen or len(missing) < len(_TEXT))
        counts["pending" if missing else "filled"] += 1
        counts["selected_notes"] += chosen
        counts["without_notes"] += not chosen
        group, columns, flags = [], [], []
        for side, label in _SIDES.items():
            points, sources = indexes[side]
            picked = set(row[side + "_notes"])
            column = []
            for uid in row[side]:
                item = _question(number, label, points[uid], sources, picked, started, stances)
                group.append(item)
                flags.extend(item.flags)
                preview, jump = _preview(item, side == "new", stances)
                column.append(preview)
                if jump:
                    partial.append(jump)
            columns.append(f'<div><strong>{label}</strong>{"".join(column) or "<p>本组无对应题目</p>"}</div>')
        groups.append(group)
        counts["omitted"] += bool(flags)
        if flags and len(flagged) < 8:
            flagged.append(f'<a href="#decision-{number}">回看第 {number} 组</a>')
        total = sum(len(item.notes) for item in group)
        hints = ["待补" + "、".join(missing)] if missing else []
        if not chosen:
            hints.append("两轮暂无观察" if not total else "尚未选择观察")
        advice = hints + flags[:8]
        if len(flags) > 8:
            advice.append("其余提示见完整依据表")
        decisions.append({"组": number, "上轮问题": " ".join(row["old"]), "本轮问题": " ".join(row["new"]),
                          **{title: row[key] for key, title in _TEXT.items()},
                          "填写情况": "待补" if missing else "已填写", "选作依据数": chosen,
                          "可查观察数": total, "提示": "。".join(advice)})
        parts.append(f'<div class="note" id="decision-{number}"><h3>{number}　{h(row["decision"]) or "待定"}</h3>')
        if hints:
            parts.append(f'<p class="notice flag">{h("。".join(hints))}</p>')
        if row["reason"]:
            parts.append(f'<p>{h(row["reason"])}</p>')
        if row["limits"]:
            parts.append(f'<p class="basis">限制与待查　{h(row["limits"])}</p>')
        parts.append('<div class="directions">' + "".join(columns) + '</div></div>')
    _write_csv(folder / "outline_decisions.csv", decisions, _DECISIONS)
    _write_csv(folder / "outline_evidence.csv", _evidence(groups, stances), _EVIDENCE)
    summary["outline_review"] = counts
    return ('<section id="outline-review"><h2>为什么改纲</h2>'
            f'<p class="meta">上轮　{h(previous["title"])}<br>{h(previous["scope"])}</p>'
            f'<p>共 {counts["groups"]} 组，{counts["pending"]} 组文字待补，{counts["without_notes"]} 组未选观察，'
            f'{counts["omitted"]} 组需回看未选方向。{"　".join(flagged)}</p>'
            f'{_partial_links(partial)}'
            '<p class="meta">模板先按相同编号配对。用说明副本整理每一组，补记决定、理由和限制。'
            '开始填写后，逐题提示整类未选的支持或反驳记录。展开可查条件和出处。'
            '两轮可能共用材料，仍需核对原文、其余记录和同源关系。</p>'
            '<div class="links"><a href="outline_review.json">改纲说明</a>'
            '<a href="outline_decisions.csv">决定表</a><a href="outline_evidence.csv">完整依据表（含未选记录）</a>'
            '</div>' + "".join(parts) + '</section>')
