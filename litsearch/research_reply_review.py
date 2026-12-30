"""Group only current replies with existing observations, without accepting any of them."""
from __future__ import annotations

import json
from collections import defaultdict
from html import escape as h
from pathlib import Path

from .synthesis import _save

_DETAIL = {"conditions": "条件", "finding": "观察", "stance": "方向"}
_BOTH = {"support", "challenge"}
_LIMIT = "请核对样本、口径和原文。方向沿用现有标注，回传未写入笔记。"
_STYLE = """
.directions{grid-template-columns:repeat(2,minmax(0,1fr));column-gap:8px}
.directions>div{padding:8px 12px}.directions p{margin:2px 0}
summary{cursor:pointer;color:#035952;text-decoration:underline;text-underline-offset:.23em}
summary:focus-visible{outline:3px solid #9c4e00;outline-offset:3px}
details[open] summary{margin-bottom:.5em}
.references [id]{scroll-margin-top:min(38vh,240px)}
@media(max-width:350px){.directions>div{padding:6px}.directions{font-size:.92em}}
"""

_TEMPLATE_STYLE = """
.note-template{margin:12px 0 6px;padding:0 12px;border-left:3px solid #88b3a8;background:#f4f8f7}
.note-template summary{padding:9px 0;font-weight:600}
.note-template label{display:block;padding-bottom:12px;color:#254f48;font-weight:600}
.note-template textarea{display:block;width:100%;margin-top:6px;padding:.75em;resize:vertical;
 field-sizing:content;min-height:7.5rem;max-height:min(60vh,32rem);
 border:1px solid #9ab8b0;border-radius:6px;background:white;color:#163932;
 font:1rem/1.5 ui-monospace,Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
.note-template textarea:focus{outline:3px solid #9c4e00;outline-offset:2px}
#copy-check{margin:.55em 0}
#copy-check summary{font-variant-numeric:tabular-nums;text-wrap:balance}
#copy-check a{display:inline-block;padding:.15em .3em}
@media print{.note-template,#copy-check .jump-list{display:none}}
"""


def _reading_key(note):
    return tuple(note[k] for k in _DETAIL)


def _compare(point, submissions, sources):
    """One compact group per literal citation and location, not a list of note pairs."""
    existing, returned = defaultdict(list), defaultdict(list)
    groups = defaultdict(dict)
    for note in point["observations"]:
        existing[note["stance"]].append(note["id"])
        citation = sources[note["source"]]["citation"]
        groups[citation, note["location"]][note["id"]] = note
    receipts = []
    for number, key, item in submissions:
        receipts.append({"index": number, "digest": key, "count": len(item["notes"])})
        for i, note in enumerate(item["notes"], 1):
            # A notebook ID starts with a letter. Return coordinates cannot collide.
            ref = f"{number}.{i}"
            returned[note["stance"]].append(ref)
            groups[note["citation"], note["location"]][ref] = note

    locations = {}
    for anchor, records in groups.items():
        if len(records) < 2 or not any("citation" in note for note in records.values()):
            continue
        wording = defaultdict(list)
        for ref, note in records.items():
            wording[_reading_key(note)].append(ref)
        repeats = [refs for refs in wording.values()
                   if len(refs) > 1 and any("citation" in records[key] for key in refs)]
        fields = [key for key in _DETAIL if len({n[key] for n in records.values()}) > 1]
        locations[anchor] = {"refs": list(records), "different": fields, "same_wording": repeats}
    cross = (_BOTH <= existing.keys() | returned.keys()
             and not _BOTH <= existing.keys() and not _BOTH <= returned.keys())
    question = {"id": point["id"], "submissions": receipts, "brief_id": submissions[0][2]["brief_id"],
                "existing": dict(existing), "returned": dict(returned), "combined_only": cross,
                "locations": list(locations.values())}
    return question, groups, locations


def _directions(title, sides, stances):
    parts = [f"<div><strong>{title}</strong>"]
    for key, label in stances.items():
        if refs := sides.get(key):
            parts.append(f'<p><a href="#ref-{refs[0]}">{label} {len(refs)} 条</a></p>')
    if not sides:
        parts.append('<p class="meta">没有观察</p>')
    return "".join(parts) + "</div>"


def _signal(question):
    if question["combined_only"]:
        return "合看才出现支持和反驳"
    if not question["returned"]:
        return "本轮只报告缺口"
    if _BOTH <= question["returned"].keys():
        return "本轮回传已有两个方向"
    if _BOTH <= question["existing"].keys():
        return "原笔记已有两个方向"
    if any(site["different"] for site in question["locations"]):
        return "同一位置有不同记录"
    if question["locations"]:
        return "请核对是否重复摘录"
    return "核对条件和遗漏"


def _counts(question):
    positions = question["locations"]
    return (sum(len(g["same_wording"]) for g in positions),
            sum(bool(g["different"]) for g in positions))


def _origin(note, sources):
    if "citation" in note:
        return "回传"
    label = f'原笔记　·　材料 {note["source"]}'
    if group := sources[note["source"]].get("group"):
        label += f'　·　同源组 {h(group)}'
    if perspective := note.get("perspective"):
        label += f'　·　视角 {h(perspective)}'
    return label


def _references(refs, records, sources):
    """Keep the source and the original reader of every same-wording observation."""
    by_origin = defaultdict(list)
    for ref in refs:
        note = records[ref]
        if "citation" in note:
            tag = f'<a id="ref-{ref}" href="#reader-{ref.partition(".")[0]}">{ref}</a>'
        else:
            tag = f'<span id="ref-{ref}">{ref}</span>'
        by_origin[_origin(note, sources)].append(tag)
    for label, tags in by_origin.items():
        yield f'<div class="references">{label}　{"、".join(tags[:6])}'
        if len(tags) > 6:
            yield f'<details><summary>另有 {len(tags)-6} 条编号</summary>{"、".join(tags[6:])}</details>'
        yield '</div>'


def _note_template(uid, ref, note, in_notebook, matching_ids):
    """Only return fields supplied by the reader. Identifiers are decisions for the host."""
    yield (f'<details class="note-template" id="copy-{ref}"><summary>回传 {ref} 的摘记模板</summary>'
           f'<p>先核对题目 <strong>{uid}</strong>、原文和版本。长文本可滚动。点入框内，'
           '按 Ctrl+A 全选，再复制到笔记副本。</p>')
    if in_notebook:
        yield '<p class="notice flag">原笔记已有五项相同的记录，请先核实是否需要再记一条。</p>'
    if matching_ids:
        examples = h("、".join(matching_ids[:3]))
        count = f" 等，共 {len(matching_ids)} 项" if len(matching_ids) > 3 else ""
        yield (f'<p class="meta">出处文字相同的材料编号　<strong>{examples}</strong>{count}。'
               '请在 materials.csv 核对版本和同源组。</p>')
    material = {"id": "", "citation": note["citation"]}
    observation = {"id": "", "source": "", **{k: note[k] for k in ("location", "conditions", "finding", "stance")}}
    for kind, label, value, rows in (
        ("材料", "仅新材料需加入 materials，填写材料编号 id", material, 5),
        ("观察", "加入本题 observations，补全观察编号 id 和材料编号 source", observation, 10),
    ):
        text = h(json.dumps(value, ensure_ascii=False, indent=2), quote=False)
        yield (f'<label>{label}<textarea aria-label="回传 {ref} 的{kind}" readonly rows="{rows}" '
               f'spellcheck="false" translate="no">{text}</textarea></label>')
    yield '</details>'


def _readings(records, site, sources, stances, *, template_for=None, matching_ids=()):
    repeated = {}
    if site:
        if site["different"]:
            names = "、".join(_DETAIL[key] for key in site["different"])
            yield f'<p class="notice flag">{names}有差别。先核对是否来自同一版本和同一行。</p>'
        repeated = {ref: refs for refs in site["same_wording"] for ref in refs}
    for ref, note in records.items():
        copies = repeated.get(ref)
        if copies and copies[0] != ref:
            continue
        side = note["stance"]
        flag = " neg" if side == "challenge" else ""
        tag = f'<span class="tag{flag}">{stances[side]}</span>'
        if copies:
            yield (f'<div class="note">{tag}　{len(copies)} 条的出处、位置、条件、观察和方向相同。'
                   '请查是否重复摘录。')
        else:
            if "citation" in note:
                label = f'<a href="#reader-{ref.partition(".")[0]}">回传 {ref}</a>'
            else:
                label = f'{_origin(note, sources)}　·　{ref}'
            yield f'<div class="note" id="ref-{ref}">{tag}　{label}'
        yield f'<p>{h(note["finding"])}</p><p class="meta">条件　{h(note["conditions"])}</p>'
        if copies:
            yield from _references(copies, records, sources)
        if template_for and (copies or "citation" in note):
            # Same-wording groups include at least one current reply. Do not
            # carry over the notebook's existing identifiers or perspective.
            origin = next(k for k in copies or [ref] if "citation" in records[k])
            yield from _note_template(template_for, origin, records[origin], "citation" not in note, matching_ids)
        yield '</div>'


def _locator_checks(groups):
    """Compare returns to the notebook, with one link per record per differing field."""
    originals = set()
    by_place, by_source = defaultdict(list), defaultdict(list)
    for (source, place), records in groups.items():
        for ref, note in records.items():
            if "citation" in note:
                continue
            detail = _reading_key(note)
            originals.add((source, place, detail))
            by_place[place, detail].append(ref)
            by_source[source, detail].append(ref)

    if not originals:
        return
    other_sources, other_places = defaultdict(list), defaultdict(list)
    for (source, place), records in groups.items():
        for ref, note in records.items():
            if "citation" not in note:
                continue
            detail = _reading_key(note)
            if (source, place, detail) in originals:
                continue
            if (place, detail) in by_place:
                other_sources[place, detail].append(ref)
            if (source, detail) in by_source:
                other_places[source, detail].append(ref)
    if not other_sources and not other_places:
        return

    def links(refs):
        return "、".join(f'<a href="#ref-{ref}">{ref}</a>' for ref in refs)

    total = len(other_sources) + len(other_places)
    yield (f'<details id="check-locations"><summary>核对出处和位置 · {total} 组</summary>'
           '<p>下面的回传在本题没有五项全同的原笔记。每组中，两侧的条件、观察和方向相同，'
           '出处和位置中有一项文字不同。点编号对读记录，再查原文。不同材料也可能有相同描述。一条回传可出现两次。</p><ol>')
    for field, prior, extra in (("出处", by_place, other_sources), ("位置", by_source, other_places)):
        for key, refs in extra.items():
            yield f'<li>只差{field}　原笔记 {links(prior[key])}　回传 {links(refs)}</li>'
    yield '</ol></details>'


def _copy_check(question):
    """Count returns, not groups or possible pairs with notebook entries."""
    existing = {ref for refs in question["existing"].values() for ref in refs}
    missing = {f"{s['index']}.{i}": 1 for s in question["submissions"] for i in range(1, s["count"] + 1)}
    total = len(missing)
    for site in question["locations"]:
        for refs in site["same_wording"]:
            if existing.isdisjoint(refs):
                # Returns alone share one template. Link its first occurrence in receipt order.
                missing[refs[0]] = len(refs)
                refs = refs[1:]
            for ref in refs:
                missing.pop(ref, None)
    count = sum(missing.values())
    return f"回传观察 {total} 条，本题笔记有同文 {total - count} 条，未见同文 {count} 条", missing


def _copy_links(label, missing):
    yield (f'<details id="copy-check"><summary>{label}</summary>'
           '<p>逐条比对出处、位置、条件、观察和方向。同一条笔记可对应多条回传。'
           '文字相同仍需核对材料编号、版本和取舍。</p>')
    if missing:
        yield ('<p>未见同文的记录可能已改写、放在别题或暂缓登记。</p>'
               '<div class="jump-list"><p>点编号回查未见同文的记录。五项相同的回传只列首条。</p>')
        refs = list(missing)
        limit = 100
        for start in range(0, len(refs), limit):
            batch = refs[start:start + limit]
            if len(refs) > limit:
                end = f" 至 {batch[-1]}" if len(batch) > 1 else ""
                yield f'<details><summary>回传 {batch[0]}{end}</summary>'
            yield '<p>'
            for ref in batch:
                count = f"（共 {missing[ref]} 条）" if missing[ref] > 1 else ""
                yield f'<a href="#ref-{ref}">{ref}</a>{count} '
            yield '</p>'
            if len(refs) > limit:
                yield '</details>'
        yield '</div>'
    yield '</details>'


def _page(style, title, point, submissions, sources, question, groups, locations, stances, *,
          template_sources=None, copy_check=None):
    topic = h(point["question"])
    material_link = ""
    if template_sources is not None and question["returned"]:
        style += _TEMPLATE_STYLE
        if template_sources:
            material_link = '<a href="../materials.csv">核对材料编号</a>'
    yield ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           f'<title>同题回查 · {topic}</title><style>{style}{_STYLE}</style><body>'
           f'<nav id="start"><a href="#notes">原笔记与回传</a><a href="#readers">核对范围和追问</a>{material_link}</nav>'
           f'<header><div class="meta">主持人核对　/　{h(title)}　·　{point["id"]}</div><h1>{topic}</h1>')
    if point.get("proposition"):
        yield f'<p><strong>待检验判断</strong>　{h(point["proposition"])}</p>'
    flag = " flag" if question["combined_only"] else ""
    yield f'<p class="notice{flag}"><strong>{_signal(question)}</strong>　{_LIMIT}</p><div class="directions">'
    yield _directions("原笔记", question["existing"], stances)
    yield _directions("本轮回传", question["returned"], stances)
    yield '</div>'
    if copy_check:
        yield from _copy_links(*copy_check)
    yield from _locator_checks(groups)
    yield ('<details class="meta"><summary>编号、核对方法和任务版本</summary>'
           '<p>点方向查看第一条例子。数字按记录计，含可能重复的摘录。请核对来源版本和独立性。'
           '若改过待检验判断，请先复查原方向是否仍合适。'
           '回传编号由文件序号和记录序号组成，例如 2.1 表示第二份回传的第一条。</p>'
           f'<p>提问视角　{h(point["perspective"])}</p>'
           f'<p class="mono">任务版本　{question["brief_id"]}</p></details></header>'
           '<main id="notes">')
    if not groups:
        yield '<section><h2>暂无观察</h2><p>先查看本次查过的范围和未解决的问题。</p></section>'
    # A different reading must not be buried under identical transcriptions.
    def priority(key):
        if key not in locations:
            return 2
        return 0 if locations[key]["different"] else 1

    for anchor in sorted(groups, key=priority):
        citation, position = anchor
        yield f'<article><h2>{h(position)}</h2><p class="meta">{h(citation)}</p>'
        yield from _readings(groups[anchor], locations.get(anchor), sources, stances,
                             template_for=point["id"] if template_sources is not None else None,
                             matching_ids=template_sources.get(citation, ()) if template_sources else ())
        yield '</article>'
    yield '<section id="readers"><h2>本轮的核对范围和追问</h2>'
    for number, _, item in submissions:
        size = len(item["notes"])
        link = f'<a href="#ref-{number}.1">回到首条观察</a>　共 {size} 条' if size else "只报告缺口"
        yield (f'<div class="note" id="reader-{number}"><h3>回传 {number}　{h(item["reader"])}</h3>'
               f'<p>{h(item["checked"])}</p><p>局限　{h(item["limits"])}</p>'
               f'<p>追问　{h(item["next_question"])}</p>{link}</div>')
    yield '</section></main><a href="#start">返回问题</a></body></html>'


def write_review(folder: Path, data: dict, study_id: str, current: dict, stances: dict,
                 summary: dict, style: str, *, pages: dict[str, str] | None = None,
                 note_templates: bool = False) -> str:
    """Write a compact reference index and one local comparison per answered question."""
    dest = folder / "reply_review"
    dest.mkdir()
    sources = {m["id"]: m for m in data["materials"]}
    template_sources = None
    if note_templates:
        template_sources = defaultdict(list)
        for item in data["materials"]:
            template_sources[item["citation"]].append(item["id"])
    checks, missing, rows = [], [], []
    totals = {"questions": len(current), "no_reply": len(data["points"]) - len(current),
              "empty_only": 0, "combined_only": 0, "same_wording": 0, "different_details": 0}
    for i, point in enumerate(data["points"], 1):
        uid = point["id"]
        if not (submissions := current.get(uid)):
            missing.append(uid)
            continue
        q, groups, locations = _compare(point, submissions, sources)
        q["page"] = f"reply_review/{i:03}.html"
        checks.append(q)
        same, changed = _counts(q)
        totals["empty_only"] += not q["returned"]
        totals["combined_only"] += q["combined_only"]
        totals["same_wording"] += same
        totals["different_details"] += changed
        copy_check = _copy_check(q) if note_templates and q["returned"] else None
        with (folder / q["page"]).open("x", encoding="utf-8") as stream:
            stream.writelines(_page(style, data["title"], point, submissions, sources, q, groups, locations, stances,
                                    template_sources=template_sources, copy_check=copy_check))
        if pages is not None:
            pages[uid] = q["page"]
        labels = [_signal(q)]
        if copy_check:
            labels.append(copy_check[0])
        if same:
            labels.append(f"{same} 组五项同文" + ("（含回传之间的重复）" if copy_check else ""))
        if changed:
            labels.append(f"{changed} 处同位置记录有别")
        row = (f'<li><a href="{q["page"]}">{uid}　{h(point["question"])}</a>'
               f'<br><span class="meta">{"　·　".join(labels)}</span></li>')
        rows.append(((not q["combined_only"], not changed, not q["returned"]), row))
    _save(dest / "checks.json", {"schema_version": 1, "study": study_id, "questions": checks, "no_reply": missing})
    summary["reply_review"] = totals
    out = ['<section id="reply-review"><h2>同题回查</h2>',
           f'<p>{len(checks)} 题有本轮有效回传，其中 {totals["empty_only"]} 题只报告缺口。'
           f'原笔记与本轮回传合看才出现支持和反驳的有 {totals["combined_only"]} 题。</p>',
           f'<p class="notice">{_LIMIT} 两种方向不一定构成矛盾。改过判断时需复查方向。</p>']
    if note_templates:
        count = totals["questions"] - totals["empty_only"]
        summary["note_template_pages"] = count
        if count:
            out.append(f'<p>{count} 道题有可复制的摘记。点题目，展开回传下的“摘记模板”。'
                       '五项相同的记录共用模板。请逐份核对原文，'
                       '在笔记副本中手填编号并检查同源关系。</p>')
    if rows:
        out.extend(('<ul>', *(row for _, row in sorted(rows, key=lambda pair: pair[0])), '</ul>'))
    if missing:
        links = "、".join(f'<a href="#point-{uid}">{uid}</a>' for uid in missing)
        out.append(f'<p>本轮无有效回传　{links}。请结合分工表核对是否已派发。</p>')
    out.append('<p class="meta">同题内只比对出处、位置、条件、观察和方向。五项同文不代表来源相同。'
               '同位置按出处和位置的文字相同分组。任务版本匹配不能证明身份。'
               '<a href="reply_review/checks.json">按编号回查</a></p></section>')
    return "".join(out)
