"""A reader's packet for checking supplied sentences. Never judge entailment or approve a claim."""
from __future__ import annotations

from collections import Counter, defaultdict
from html import escape as h
from itertools import islice
from pathlib import Path

from .research_source_review import _locator
from .synthesis import _save
from .synthesis_plan import _text
from .synthesis_sources import digest, read_json

_KEY = {"section", "text", "points", "notes"}
_SIDES = ("support", "challenge")
_SIGNALS = ("pending", "unmapped", "gaps", "uncited", "omitted", "opposed", "shared", "recheck")
_BOUNDARY = ("材料都是待核记录。方向对应各题的待检验判断。编号齐全不能证明句子成立。"
             "请逐条回查原文、条件和未引用的观察，尤其留意同源材料和反向结果。")
_TRACE_STYLE = """
.trace-toggle{margin:0 .5em 0 0;vertical-align:middle;accent-color:#226b60}
.trace-toggle+label{cursor:pointer;text-decoration:underline;text-underline-offset:.2em}
.trace-items{display:block;margin:.3em 0}
@media screen{.trace-toggle:not(:checked)+label+.trace-items{display:none}}
@media print{.trace-toggle,.trace-toggle+label{display:none}}
"""


def _refs(values, index, name: str) -> None:
    if (not isinstance(values, list) or len(values) > len(index)
            or any(not isinstance(key, str) or key not in index for key in values)
            or len(set(values)) != len(values)):
        raise ValueError(f"{name}请列出本轮有效且不重复的编号，尚未定位时填 []")


def _request(file: Path | bool, study_id: str, points: dict, notes: dict) -> dict:
    if file is True:
        lines = []
        for uid, point in points.items():
            value = point.get("assessment", {})
            lines.append({"section": point["section"], "text": value.get("text", ""),
                          "points": [uid], "notes": value.get("evidence", [])})
        return {"schema_version": 1, "study": study_id, "lines": lines}
    if not isinstance(file, Path):
        raise ValueError("逐句核对需要填写清单路径或请求模板")
    request = read_json(file)
    if (not isinstance(request, dict) or set(request) != {"schema_version", "study", "lines"}
            or type(request["schema_version"]) is not int or request["schema_version"] != 1):
        raise ValueError("逐句清单格式有误，请保留 --review-lines 生成的模板字段")
    if request["study"] != study_id:
        raise ValueError("逐句清单与本轮研究记录的版本不符。请核对输入，重建模板后重新检查句子和出处。")
    lines = request["lines"]
    if not isinstance(lines, list) or not 1 <= len(lines) <= 1000:
        raise ValueError("逐句清单每次核对 1 至 1000 条，请按章节拆分")
    n_points = n_notes = 0
    for i, line in enumerate(lines, 1):
        name = f"逐句清单第 {i} 条"
        if not isinstance(line, dict) or set(line) != _KEY:
            raise ValueError(f"{name}需保留 section、text、points 和 notes 四个字段")
        line["section"] = _text(line["section"], f"{name}所在部分")
        if line["text"] != "":
            _text(line["text"], f"{name}原句")
        _refs(line["points"], points, name + "问题")
        _refs(line["notes"], notes, name + "观察")
        n_points += len(line["points"])
        n_notes += len(line["notes"])
        if n_points > 10_000 or n_notes > 10_000:
            raise ValueError("逐句清单中的问题引用和观察引用各最多 10000 次，请按章节拆分")
        selected = set(line["points"])
        for key in line["notes"]:
            if notes[key][0] not in selected:
                raise ValueError(f"{name}的观察 {key} 不在本句所列问题下，请核对编号")
    return request


def _check(line: dict, notes: dict, stances: dict, sources: dict, stale: set[str]) -> dict:
    cited = defaultdict(set)
    seen = set()
    shared = False
    for key in line["notes"]:
        uid, note = notes[key]
        cited[uid].add(note["stance"])
        source = sources[note["source"]]
        labels = {("citation", source["citation"])}
        if "group" in source:
            labels.add(("group", source["group"]))
        if seen.intersection(labels):
            shared = True
        seen.update(labels)
    missing, gaps, uncited, opposed = {}, [], [], []
    for uid in line["points"]:
        available = stances[uid]
        if not available:
            gaps.append(uid)
            continue
        if all(side in available for side in _SIDES):
            opposed.append(uid)
        if not line["text"] and not line["notes"]:
            continue
        if uid not in cited:
            uncited.append(uid)
        absent = [side for side in _SIDES if side in available and side not in cited[uid]]
        if absent:
            missing[uid] = absent
    return {"pending": not line["text"], "unmapped": not line["points"], "gaps": gaps, "uncited": uncited,
            "omitted": missing, "opposed": opposed, "shared": shared,
            "recheck": [uid for uid in line["points"] if uid in stale]}


def _packet(data: dict, plan: dict, notes: dict, stale: set[str]) -> dict:
    # Every selected question includes all its notes, once, even for repeated or conflicting sentences.
    chosen = {uid for line in plan["lines"] for uid in line["points"]}
    fields = ("id", "section", "question", "perspective", "proposition", "follow_up", "observations")
    points = [{k: p[k] for k in fields if k in p} for p in data["points"] if p["id"] in chosen]
    used = {n["source"] for p in points for n in p["observations"]}
    sources = {m["id"]: m for m in data["materials"] if m["id"] in used}
    stances = {p["id"]: {n["stance"] for n in p["observations"]} for p in points}
    checks = [_check(line, notes, stances, sources, stale) for line in plan["lines"]]
    return {**plan, "notice": _BOUNDARY, "title": data["title"], "scope": data["scope"], "mode": data["mode"],
            "checks": checks, "points": points, "materials": list(sources.values())}


def _links(kind: str, keys) -> str:
    return "、".join(f'<a href="#{kind}-{key}">{key}</a>' for key in keys)


def _long_list(keys) -> bool:
    return len(keys) > 6 or sum(map(len, keys)) > 120


def _navigation(points: list[dict]) -> tuple[dict, dict, dict]:
    """Index only the packet. Never infer a citation or import a missing parent's notes."""
    visible = {p["id"] for p in points}
    children = defaultdict(list)
    lists = defaultdict(list)
    for p in points:
        link = p.get("follow_up")
        if not link or link["parent"] not in visible:
            continue
        parent = link["parent"]
        children[parent].append(p["id"])
        if _long_list(link["because"]):
            lists[parent, tuple(link["because"])].append(p["id"])
    # Share only identical ordered sequences. The group number is local to its parent.
    groups = defaultdict(list)
    group_for = {}
    for (parent, records), users in lists.items():
        if len(users) > 1:
            groups[parent].append(records)
            for uid in users:
                group_for[uid] = len(groups[parent])
    return children, groups, group_for


def _disclosure(slot: str, label: str, items: str) -> str:
    """Keep long lists on the page, including when printed with the screen control off."""
    return (f'<input class="trace-toggle" type="checkbox" id="show-{slot}" aria-controls="list-{slot}">'
            f'<label for="show-{slot}">{label}</label>'
            f'<span class="trace-items" id="list-{slot}">{items}</span>')


def _trace_list(slot: str, keys, kind: str | None) -> str:
    items = _links(kind, keys) if kind else "、".join(keys)
    if not _long_list(keys):
        return items
    return _disclosure(slot, f"显示全部 {len(keys)} 个编号", items)


def _basis(uid: str, link: dict, included: bool, group: int | None) -> str:
    parent = link["parent"]
    question = _links("point", [parent]) if included else parent
    records = link["because"]
    if group:
        triggers = f'<a href="#basis-{parent}-{group}">第 {group} 组触发记录（{len(records)} 条）</a>'
    elif records:
        triggers = "触发记录　" + _trace_list(f"from-{uid}", records, "note" if included else None)
    else:
        triggers = "材料缺口，未指定触发记录"
    missing = "" if included else "<br>上游问题未随本页提供。请向主持人核对上述编号。"
    return f'<p class="basis">追问自 {question}　·　{triggers}{missing}<br>{h(link["why"])}</p>'


def _warnings(check: dict, stances: dict, records: dict) -> str:
    flags = []
    if check["pending"]:
        flags.append("待补原句")
    if check["unmapped"]:
        flags.append("未关联问题")
    for key, label in (("gaps", "目前没有观察"), ("uncited", "有记录但本句未引用"),
                       ("recheck", "原判断或对照的依据已变，请重查")):
        if check[key]:
            flags.append(f'{_links("point", check[key])}　{label}')
    for uid, directions in check["omitted"].items():
        for side in directions:
            example = _links("note", [records[uid, side][0]])
            flags.append(f'{_links("point", [uid])}　未列{stances[side]}，例如 {example}')
    info = []
    opposed = [uid for uid in check["opposed"] if uid not in check["omitted"]]
    if opposed:
        info.append(f'{_links("point", opposed)}　同时有支持和反驳')
    if check["shared"]:
        info.append("本句有观察来自同一出处或同源组，请核对版本和独立性")
    return "".join(f'<p class="notice{css}">{"<br>".join(rows)}</p>'
                   for css, rows in ((" flag", flags), ("", info)) if rows)


def _alternatives(line: dict, stances: dict, records: dict, origin: dict) -> str:
    """Link a few uncited notes on an already cited side. Leave the omission checks untouched."""
    counts = Counter(origin[key] for key in line["notes"] if key in origin)
    selected = set(line["notes"])
    rows = []
    for uid in line["points"]:
        for side in _SIDES:
            used = counts[uid, side]
            if not used:
                continue
            ids = records[uid, side]
            if used == len(ids):
                continue
            # At most the cited IDs and three others are read, even for a frequently reused question.
            other = islice((key for key in ids if key not in selected), 3)
            label = "另见" if len(ids) - used <= 3 else "示例"
            rows.append(f'{_links("point", [uid])}　{stances[side]}共 {len(ids)} 条，已列 {used} 条。'
                        f'{label} {_links("note", other)}')
    if not rows:
        return ""
    return ('<p class="basis">同方向未列记录，请核对条件。<br>'
            + "<br>".join(rows) + "</p>")


def _cited_sources(packet: dict) -> dict:
    """Index locators once per cited material, strictly within this reader's packet."""
    cited = {key for line in packet["lines"] for key in line["notes"]}
    by_note = {n["id"]: n["source"] for p in packet["points"] for n in p["observations"] if n["id"] in cited}
    wanted = set(by_note.values())
    found = {}
    for item in packet["materials"]:
        if item["id"] in wanted and (locator := _locator(item["citation"])):
            found[item["id"]] = (locator, item["id"], item["citation"])
    return {key: found[uid] for key, uid in by_note.items() if uid in found}


def _source_hint(number: int, notes: list[str], index: dict) -> str:
    if not index or len(notes) < 2:
        return ""
    groups = defaultdict(dict)
    for key in notes:
        if key in index:
            locator, uid, citation = index[key]
            groups[locator][uid] = citation
    rows, keys = [], []
    for (kind, _), sources in groups.items():
        if len(set(sources.values())) < 2:
            continue
        keys.extend(sources)
        label = "同一 DOI" if kind == "DOI" else "相同链接"
        rows.append(f'{label}　{_links("source", sources)}')
    if not rows:
        return ""
    items = "<br>".join(rows)
    if _long_list(keys):
        items = _disclosure(f"cited-{number}", f"查看 {len(rows)} 组，{len(keys)} 个出处编号", items)
    return ('<p class="basis">本句出处写法不同。请核对文献和版本，确认是否共用样本。<br>'
            + items + '</p>')


def _page(packet: dict, stances: dict, style: str, review_sources: bool = False):
    yield ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           f'<title>逐句回查 · {h(packet["title"])}</title><style>{style}{_TRACE_STYLE}</style><body>'
           '<nav><a href="#lines">待查原句</a><a href="#points">问题和记录</a><a href="#sources">出处</a></nav>'
           f'<header><div class="meta">逐句回查　/　{len(packet["lines"])} 条　·　'
           f'{len(packet["points"])} 题　·　{len(packet["materials"])} 个来源编号</div>'
           f'<h1>{h(packet["title"])}</h1><p>{h(packet["scope"])}</p>'
           f'<p class="notice">{_BOUNDARY}</p>'
           f'<p class="meta">研究版本　{h(packet["study"][:12])}　·　{h(packet["mode"])}　·　未联网</p></header>'
           '<main><section id="lines"><h2>待查原句</h2><p class="meta">先读句子，再查本句引用和相关问题的全部记录。'
           '留意数字属于哪一行、哪个条件、哪个比较对象。不能核实时请返回缺口。</p>')
    records, origin = defaultdict(list), {}
    children, groups, group_for = _navigation(packet["points"])
    for point in packet["points"]:
        for note in point["observations"]:
            if note["stance"] in _SIDES:
                group = point["id"], note["stance"]
                records[group].append(note["id"])
                origin[note["id"]] = group
    uses, mentions, sources = defaultdict(list), defaultdict(list), defaultdict(list)
    citations = _cited_sources(packet) if review_sources else {}
    for i, (line, check) in enumerate(zip(packet["lines"], packet["checks"], strict=True), 1):
        for uid in line["points"]:
            uses[uid].append(i)
        for key in line["notes"]:
            mentions[key].append(i)
        yield (f'<div class="note" id="line-{i}"><h3>{i}　{h(line["section"])}</h3>'
               f'<p>{h(line["text"]) or "（暂空）"}</p>{_warnings(check, stances, records)}'
               f'{_alternatives(line, stances, records, origin)}'
               f'{_source_hint(i, line["notes"], citations)}'
               f'<p>对应问题　{_links("point", line["points"]) or "待补"}<br>'
               f'本句引用　{_links("note", line["notes"]) or "无"}</p></div>')
    yield ('</section><section id="points"><h2>问题和记录</h2>'
           '<p class="meta">各题保留本题全部观察。触发记录解释为什么继续追问。'
           '原句实际用了哪些记录，请看“本句引用”。链接只跳到本页已有的材料。</p>'
           f'<p>{_links("point", uses)}</p></section>')
    for p in packet["points"]:
        uid = p["id"]
        yield (f'<article id="point-{uid}"><div class="meta">{uid}　·　{h(p["section"])}　·　{h(p["perspective"])}</div>'
               f'<h2>{h(p["question"])}</h2><p>相关原句　{_links("line", uses[uid])}</p>')
        if link := p.get("follow_up"):
            yield _basis(uid, link, link["parent"] in uses, group_for.get(uid))
        if uid in children:
            yield f'<p>本页后续追问　{_trace_list(f"to-{uid}", children[uid], "point")}</p>'
        for i, keys in enumerate(groups.get(uid, ()), 1):
            yield (f'<p id="basis-{uid}-{i}">第 {i} 组触发记录　'
                   f'{_trace_list(f"shared-{uid}-{i}", keys, "note")}</p>')
        if "proposition" in p:
            yield f'<p class="notice">待检验的判断　{h(p["proposition"])}</p>'
        if not p["observations"]:
            yield '<p class="notice flag">本题暂无观察。请说明缺少什么资料。</p>'
        for n in p["observations"]:
            key = n["id"]
            sources[n["source"]].append(key)
            style_class = "tag neg" if n["stance"] == "challenge" else "tag"
            yield (f'<div class="note" id="note-{key}"><span class="{style_class}">{stances[n["stance"]]}</span> '
                   f'<small>{key}　·　{h(n.get("perspective", p["perspective"]))}　·　'
                   f'问题 {_links("point", [uid])}</small>'
                   f'<p>{h(n["finding"])}</p><p class="meta">条件　{h(n["conditions"])}<br>'
                   f'出处　{_links("source", [n["source"]])}　{h(n["location"])}</p>'
                   f'<p>引用此条的原句　{_links("line", mentions[key]) or "本批未引"}</p></div>')
        yield '<div class="links"><a href="#lines">返回原句</a></div></article>'
    yield '<section id="sources"><h2>出处</h2><p class="meta">材料按原记录列出，不同编号可能引用同一研究。</p>'
    for source in packet["materials"]:
        yield (f'<div class="note" id="source-{source["id"]}"><b>{source["id"]}</b>　{h(source["citation"])}'
               f'<p class="meta">同源组　{h(source.get("group", "未标注"))}</p>'
               f'<p>对应观察　{_links("note", sources[source["id"]])}</p></div>')
    yield '<div class="links"><a href="#lines">返回原句</a></div></section></main></body></html>'


def write_lines(folder: Path, data: dict, study_id: str, request: Path | bool, summary: dict,
                stances: dict, style: str, stale: set[str], *, review_sources: bool = False,
                line_form: bool = False) -> str:
    points = {p["id"]: p for p in data["points"]}
    notes = {n["id"]: (uid, n) for uid, p in points.items() for n in p["observations"]}
    plan = _request(request, study_id, points, notes)
    packet = _packet(data, plan, notes, stale)
    counts = {k: sum(bool(c[k]) for c in packet["checks"]) for k in _SIGNALS}
    counts.update(lines=len(plan["lines"]), points=len(packet["points"]), materials=len(packet["materials"]),
                  observations=sum(len(p["observations"]) for p in packet["points"]))
    sub = folder / "review"
    sub.mkdir()
    _save(sub / "lines.json", plan)
    _save(sub / "packet.json", packet)
    with (sub / "index.html").open("w", encoding="utf-8") as output:
        output.writelines(_page(packet, stances, style, review_sources))
    summary["review_lines"] = {**counts, "request": digest(plan)}
    editor = ""
    if line_form:
        from .research_line_form import write_form

        write_form(sub / "edit.html", packet, stances)
        summary["line_form"] = "review/edit.html"
        editor = '<a href="review/edit.html">离线填写逐句清单</a>'
    return ('<section id="review-lines"><h2>逐句回查</h2>'
            f'<p>共 {counts["lines"]} 条，{counts["pending"]} 条待补原句，{counts["unmapped"]} 条未关联问题。'
            f'{counts["gaps"]} 条涉及材料缺口，{counts["omitted"]} 条有整类方向未列。'
            f'{counts["recheck"]} 条涉及依据已变的判断或对照。</p>'
            '<p class="meta">给审阅者的材料含指定问题的全部观察。先核对范围和分享权限。'
            '整理者的逐题判断可作起点，标题、摘要和建议请换成实际原句后再查。</p>'
            '<div class="links"><a href="review/index.html">打开逐句回查页</a>'
            f'{editor}'
            '<a href="review/lines.json">可编辑清单</a><a href="review/packet.json">审阅材料 JSON</a>'
            '</div></section>')
