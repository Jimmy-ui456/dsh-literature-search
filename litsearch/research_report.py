"""Navigation and cross-checks for attributed notes. No claim or credibility scores."""
from __future__ import annotations

from collections import Counter, defaultdict
from html import escape as h
from pathlib import Path

from .outputs import _write_csv
from .research_assessment import STATES
from .research_focus import write_focus
from .research_lines import write_lines
from .research_outline import REVIEW_STYLE, write_review
from .research_replies import write_replies
from .research_revision import COLUMNS, revision
from .synthesis_sources import Catalog, digest

STANCES = {"support": "支持", "challenge": "反驳", "context": "背景", "unclear": "未明"}
RELATIONS = {"different_conditions": "条件不同", "conflict": "同条件冲突", "unclear": "尚难判断"}
_HISTORY = {"new": "上轮相符，本轮不符", "updated": "上轮已不符，本轮又有变化",
            "carried": "上轮已不符，本轮未再变化", "unknown": "无法与上轮对应"}
_OPPOSITE = {"support": "challenge", "challenge": "support"}
_QUESTIONS = ["问题编号", "章节", "问题", "视角", "待检验判断", "父问题", "触发记录", "追问理由",
              "来源数", *STANCES.values(), "接下来核对"]
_NOTES = ["记录编号", "问题编号", "视角", "方向", "来源编号", "位置", "条件", "观察", "同来源反向", "同组反向"]
_MATERIALS = ["来源编号", "来源", "同源组", "观察数", "问题数"]
_COMPARISONS = ["问题编号", "支持记录", "反驳记录", "整理者注记", "理由", "记录状态"]
_JUDGMENTS = ["问题编号", "整理者判断", "跨来源推断", "判断原文", "限制", "列入观察数", "核对状态", "提示"]


def _next(counts: Counter) -> str:
    if counts["support"] and counts["challenge"]:
        return "方向相反，先核对可比条件和数据来源"
    if counts["support"]:
        return "尚无反向记录，查反例与适用边界"
    if counts["challenge"]:
        return "只见反驳，回查原判断的依据"
    if counts:
        return "缺少能直接检验判断的观察"
    return "尚无记录，先查材料"


def _question(point: dict, sources: dict) -> tuple[dict, list[dict]]:
    """Compare only directions attached to this particular proposition."""
    counts = Counter()
    by_source, by_group = defaultdict(set), defaultdict(set)
    for note in point["observations"]:
        source, side = note["source"], note["stance"]
        counts[side] += 1
        by_source[source].add(side)
        if group := sources[source].get("group"):
            by_group[group].add(side)

    rows = []
    for note in point["observations"]:
        source, side = note["source"], note["stance"]
        same = shared = ""
        if opposite := _OPPOSITE.get(side):
            same = "是" if opposite in by_source[source] else "否"
            group = sources[source].get("group")
            shared = "未标组"
            if group:
                shared = "是" if opposite in by_group[group] else "否"
        rows.append({
            "记录编号": note["id"], "问题编号": point["id"], "视角": note.get("perspective", point["perspective"]),
            "方向": STANCES[side], "来源编号": source, "位置": note["location"], "条件": note["conditions"],
            "观察": note["finding"], "同来源反向": same, "同组反向": shared,
        })
    link = point.get("follow_up", {})
    row = {
        "问题编号": point["id"], "章节": point["section"], "问题": point["question"], "视角": point["perspective"],
        "待检验判断": point.get("proposition", ""), "父问题": link.get("parent", ""),
        "触发记录": " ".join(link.get("because", [])), "追问理由": link.get("why", ""),
        "来源数": len(by_source), **{name: counts[key] for key, name in STANCES.items()}, "接下来核对": _next(counts),
    }
    return row, rows


_STYLE = """
*{box-sizing:border-box}
body{background:#f3f6f5;color:#163932;font:16px/1.7 system-ui,"Microsoft YaHei",sans-serif;
     margin:auto;max-width:1060px;padding:34px 5% 70px;overflow-wrap:anywhere}
h1,h2,h3,p{margin:0 0 .55em}h1{font-size:1.85em}h2{font-size:1.28em}h3{font-size:1.05em}
a{color:#035952;text-underline-offset:.23em}a:focus-visible{outline:3px solid #9c4e00;outline-offset:3px}
a:hover{color:#803b03}nav,.stats,.links{display:flex;flex-wrap:wrap;gap:6px 20px}
header,article,section{padding:22px 26px;margin:18px 0;border:1px solid #d6e2de;background:white;border-radius:14px}
header{border-top:5px solid #176557}nav,small,.meta{font-size:.9rem;color:#4a665f}
strong{font-variant-numeric:tabular-nums}.stats{margin:16px 0}.stats b{font-size:1.28em;color:#06534a}
ul{margin:6px 0;padding-left:20px}li+li{margin-top:5px}.notice{background:#edf5f2;padding:10px 14px;border-radius:6px}
.flag{background:#fff0d6;color:#7c3700}.basis{padding-left:12px;border-left:3px solid #92b4aa}
.note{border-top:1px solid #dbe6e2;padding:12px 0 2px;margin-top:8px}
.tag{font-size:.9em;background:#e9f1ef;padding:2px 8px;border-radius:5px;color:#184d40}
.tag.neg{background:#fff0da;color:#7e3e05}.mono{font-family:ui-monospace,Consolas,monospace}
.disputes{border-left:5px solid #b26213}.disputes h2{color:#7c3700}
.directions{display:grid;grid-template-columns:1fr 1fr;gap:6px 18px;margin:8px 0}
.directions p{margin:5px 0}.directions>div{background:#f3f6f5;padding:10px 14px;border-radius:6px;min-width:0}
:target{outline:3px solid #33796c;outline-offset:4px;scroll-margin-top:15px}
@media(max-width:580px){body{padding:14px 3% 35px}header,article,section{padding:14px}h1{font-size:1.48em}
.directions{grid-template-columns:1fr}}
@media print{body{background:white;padding:0}nav,.links{display:none}.note,li{break-inside:avoid}}
"""


def _links(kind: str, keys: list[str]) -> str:
    # Identifiers use the outline's restricted ASCII alphabet.
    return "、".join(f'<a class="mono" href="#{kind}-{key}">{key}</a>' for key in keys)


def _pair_rows(comparisons: dict):
    for uid, pairs in comparisons.items():
        for pair in pairs:
            yield {"问题编号": uid, "支持记录": pair["support"], "反驳记录": pair["challenge"],
                   "整理者注记": RELATIONS[pair["relation"]], "理由": pair["why"],
                   "记录状态": "依据已变，旧注记待重查" if pair["stale"] else "仅供核对"}


def _pair_notes(uid: str, pairs: list[dict]) -> str:
    if not pairs:
        return ""
    stale = sum(pair["stale"] for pair in pairs)
    notice = f"　·　{stale} 组依据已变，待重查" if stale else ""
    expanded = " open" if len(pairs) <= 3 else ""
    histories = {pair["history"] for pair in pairs if "history" in pair}
    out = [f'<details{expanded}><summary>整理者注记 · {len(pairs)} 组{notice}</summary>']
    out.append('<p class="meta">每条注记只解释指定的两条记录，不能代替原文复核。</p><ul>')
    linked = set()
    for pair in pairs:
        label = RELATIONS[pair["relation"]]
        target = ""
        state = pair.get("history")
        if state and state not in linked:
            linked.add(state)
            target = f' id="pair-review-{state}-{uid}"'
        out.append(f'<li{target}>支持 {_links("note", [pair["support"]])}　/　反驳 {_links("note", [pair["challenge"]])}')
        if pair["stale"]:
            history = ""
            if state and (len(histories) > 1 or target):
                scope = f"本题待重查的 {stale} 组对照均为" if len(histories) == 1 and stale > 1 else ""
                history = f"{scope}{_HISTORY[state]}。"
            out.append(f'<div class="notice flag">依据已变，待重查。{history}旧注记为“{label}”。</div>')
        else:
            out.append(f'　<strong>{label}</strong>')
        out.append(f'<p>{h(pair["why"])}</p></li>')
    out.append("</ul></details>")
    return "".join(out)


def _disputes(questions: list[dict], notes: dict, comparisons: dict) -> str:
    opposed = [q for q in questions if q["支持"] and q["反驳"]]
    if not opposed:
        return ""
    out = ['<section class="disputes" id="disputes"><h2>先核对相反记录</h2>'
           '<p class="meta">同一判断下出现了不同方向。请逐条比较条件、原文和样本，确认分歧是否成立。</p>']
    for q in opposed:
        uid = q["问题编号"]
        rows = notes[uid]
        out.append(f'<h3><a href="#point-{uid}">{h(q["问题"])}</a></h3>'
                   f'<p>待检验的判断　{h(q["待检验判断"])}</p><div class="directions">')
        for stance in ("support", "challenge"):
            side = STANCES[stance]
            matching = [r for r in rows if r["方向"] == side]
            out.append(f'<div><strong>{side}记录 · {len(matching)}</strong>')
            for row in matching[:3]:
                out.append(f'<p><a href="#note-{row["记录编号"]}">{row["来源编号"]}　{h(row["位置"])}</a>'
                           f'<br>{h(row["观察"])}<br><small>{h(row["条件"])}</small></p>')
            if len(matching) > 3:
                out.append(f'<a href="#point-{uid}">查看全部记录，含其余 {len(matching)-3} 条{side}记录</a>')
            out.append('</div>')
        out.append('</div>')
        if any(row["同来源反向"] == "是" for row in rows):
            out.append('<p class="notice flag">同一来源出现相反方向，请先回查原文。</p>')
        elif any(row["同组反向"] == "是" for row in rows):
            out.append('<p class="notice flag">相反记录涉及同源材料，先确认是否共用数据。</p>')
        out.append(_pair_notes(uid, comparisons.get(uid, [])))
    out.append("</section>")
    return "".join(out)


def _card(q: dict, rows: list[dict], children: list[str]) -> str:
    uid = q["问题编号"]
    out = [f'<article id="point-{uid}"><div class="meta">{uid}　/　{h(q["章节"])}　·　{h(q["视角"])}</div>',
           f'<h2>{h(q["问题"])}</h2>']
    if parent := q["父问题"]:
        basis = _links("note", q["触发记录"].split()) or "材料缺口"
        out.append(f'<p class="basis">追问自 {_links("point", [parent])}　·　{basis}<br>{h(q["追问理由"])}</p>')
    if target := q["待检验判断"]:
        out.append(f'<p>待检验的判断　{h(target)}</p>')
    warn = " flag" if q["支持"] and q["反驳"] else ""
    out.append(f'<p class="notice{warn}"><strong>{q["接下来核对"]}</strong><br>'
               f'{q["来源数"]} 个来源编号　·　{q["支持"]} 支持　·　{q["反驳"]} 反驳　·　'
               f'{q["背景"]} 背景　·　{q["未明"]} 未明</p>')
    for row in rows:
        note, source = row["记录编号"], row["来源编号"]
        style = " neg" if row["方向"] == STANCES["challenge"] else ""
        out.append(f'<div class="note" id="note-{note}"><span class="tag{style}">{row["方向"]}</span> '
                   f'<small>{note}　·　{h(row["视角"])}</small><p>{h(row["观察"])}</p>'
                   f'<p class="meta">条件　{h(row["条件"])}<br>出处　{_links("source", [source])}　{h(row["位置"])}</p>')
        if row["同来源反向"] == "是":
            out.append('<p class="notice flag">同一来源也有反向记录，回查位置、条件和摘录。</p>')
        elif row["同组反向"] == "是":
            out.append('<p class="notice flag">同源组内也有反向记录，先核对是否共用了样本或数据。</p>')
        out.append("</div>")
    if children:
        out.append(f'<p>继续追问　{_links("point", children)}</p>')
    out.append('<div class="links"><a href="#questions">返回问题列表</a></div></article>')
    return "".join(out)


def _basis_review(judgments: dict, comparisons: dict) -> str:
    # Show every question once per category, even when it has thousands of pairs.
    checks, pairs = defaultdict(Counter), defaultdict(Counter)
    for uid, item in judgments.items():
        if "history" in item:
            checks[item["history"]][uid] += 1
    for uid, entries in comparisons.items():
        for item in entries:
            if "history" in item:
                pairs[item["history"]][uid] += 1
    if not checks and not pairs:
        return ""
    out = ['<h3 id="basis-review">哪些依据需要重查</h3>'
           '<p class="meta">只列本轮笔记与保存依据不符的判断和对照。按题号和保存依据匹配，对照还要核对两条记录的编号。'
           '点题号查看判断或该类第一组对照。无法对应时，请回看旧版。</p>',
           '<ul class="directions">' if len(checks.keys() | pairs.keys()) > 1 else '<ul>']
    for key, label in _HISTORY.items():
        if key not in checks and key not in pairs:
            continue
        out.append(f'<li><strong>{label}</strong>')
        for unit, name, target, counts in (("条", "判断", "assessment-review", checks[key]),
                                           ("组", "对照", "pair-review-" + key, pairs[key])):
            if counts:
                title = f'{sum(counts.values())} {unit}{name}'
                links = "、".join(f'<a class="mono" href="#{target}-{uid}" aria-label="{uid} {name}，{label}">{uid}</a>'
                                  for uid in counts)
                if len(counts) > 6:
                    out.append(f'<details><summary>{title}，查看 {len(counts)} 道题</summary>{links}</details>')
                else:
                    out.append(f'<div>{title}　{links}</div>')
        out.append('</li>')
    return "".join(out) + "</ul>"


def _changes(rows: list[dict] | None, summary: dict, judgments: dict, comparisons: dict) -> str:
    if rows is None:
        return ""
    out = ['<section id="changes"><h2>与上一版相比</h2>'
           '<p class="meta">只比较写前研究记录，不比较另行传入的筛选批次。</p>']
    out.append(_basis_review(judgments, comparisons))
    if not rows:
        out.append('<p>写前研究记录未变。未解决的分歧和缺口仍须核对。</p>')
    else:
        out.append(f'<p>来源条目变动 {summary["changed_materials"]} 个。问题新增 {summary["added_points"]} 个，'
                   f'移除 {summary["removed_points"]} 个，变更 {summary["changed_points"]} 个，'
                   f'另有 {summary["affected_points"]} 个需回看。</p>'
                   '<p class="meta">按记录编号和追问依据追踪。请回查材料后再判断结论是否需要修改。</p><ul>')
        kinds = {"问题": "point", "观察": "note", "来源": "source"}
        ordered = sorted(rows, key=lambda r: r["类型"] in ("来源", "观察"))
        for row in ordered[:20]:
            kind, uid, state = row["类型"], row["编号"], row["状态"]
            ref = _links(kinds[kind], [uid]) if kind in kinds and state != "移除" else h(uid)
            out.append(f'<li>{kind} {ref}　·　{state}　·　{h(row["变化项"])}</li>')
        out.append('</ul>')
        if len(rows) > 20:
            out.append(f'<p class="meta">还有 {len(rows) - 20} 项见下表。</p>')
    out.append('<a href="changes.csv">完整变化表</a></section>')
    return "".join(out)


def _reading(points: list[dict], focus: dict | None, previews: dict) -> str:
    tagged = [p for p in points if p.get("focus")]
    if not tagged:
        return ""
    out = ['<section id="reading"><h2>本地阅读提示</h2>']
    if focus is None:
        out.append('<p>本轮未传入筛选结果目录，只记录提示词。可用 --run 选择已有批次。</p>')
    else:
        if focus["partial_runs"]:
            labels = "、".join(map(str, focus["partial_runs"]))
            out.append(f'<p class="notice flag">第 {labels} 批的检索输入不完整。</p>')
        out.append(f'<p>{focus["runs"]} 批共有 {focus["rows"]} 条阅读线索，含未保留和已排除的记录。'
                   f'其中 {focus["no_abstract"]} 条没有可查摘要。</p>'
                   f'<p class="notice">先看 {focus["check_union"]} 条提醒。'
                   f'编排风险涉及 {focus["holds"]} 条，独立关键词阅读分组需单独核对 {focus["reading_checks"]} 条。'
                   '同一行可以有两种提醒，版本提示本身不代表撤回。</p>'
                   f'<p>题名或可用摘要中有 {focus["matched"]} 条命中提示词，'
                   f'其中 {focus["multiple"]} 条涉及多个问题。'
                   f'未命中提示词的 {focus["rows"] - focus["matched"]} 条也保留在表中。</p>'
                   '<div class="links"><a href="focus.csv">全部阅读提示</a>'
                   '<a href="focus_sources.csv">来源组与批次</a></div>'
                   '<p class="meta">按本轮传入顺序和原总表序号回查。已审核通过的记录不在表中。'
                   '已排除和未保留的记录仍按原决定处理。</p>')
    out.append('<p class="meta">否定句也会命中。提示词只供定位，不能替代检索、筛选或原文核对。</p><ul>')
    for p in tagged:
        uid = p["id"]
        count = f'　·　{focus["by_point"][uid]} 条' if focus is not None else ""
        out.append(f'<li>{_links("point", [uid])}　{h(p["question"])}{count}'
                   f'<br><small>{h("、".join(p["focus"]))}</small>')
        if sample := previews.get(uid):
            out.append('<details><summary>查看原表位置和复核操作</summary>')
            for row in sample:
                title = row["题名"] or "题名未提供"
                short = title[:160] + ("…" if len(title) > 160 else "")
                label = "先核对风险 · " if row["先核对风险"] == "是" else ""
                note = " · " + h(row["跨批提醒"]) if row["跨批提醒"] else ""
                if row["原阅读分组提醒"]:
                    note += " · " + h(row["原阅读分组提醒"])
                out.append(f'<p class="basis">第 {row["来源组"]} 组 · 总表 {row["总表序号"]}　'
                           f'{label}{h(row["原复核清单操作"])}{note}<br>{h(short)}</p>')
            if remaining := focus["by_point"][uid] - len(sample):
                out.append(f'<a href="focus.csv">其余 {remaining} 条见完整表，按问题编号 {uid} 查找</a>')
            out.append("</details>")
        out.append("</li>")
    out.append("</ul></section>")
    return "".join(out)


def _judgments(folder: Path, judgments: dict, notes: dict, summary: dict) -> str:
    if not judgments:
        return ""
    summary["assessments"] = len(judgments)
    summary["recheck_assessments"] = sum(j["recheck"] for j in judgments.values())
    out = ['<section id="assessments"><h2>逐题核对判断</h2>'
           '<p class="meta">下列文字和证据状态由整理者填写，未作人工审批。'
           '列了两个方向仍要检查句子有没有正确表述两边的观察。</p>']
    rows = []
    for uid, j in judgments.items():
        value = j["value"]
        omitted = set(j["omitted"])
        for note in notes[uid]:
            key = note["记录编号"]
            note["本题判断"] = ("列为依据" if key in j["selected"] else
                              "漏列方向待核" if key in omitted else "未列入")
        state = STATES[value["status"]]
        check = "待重查" if j["recheck"] else "待原文核对"
        rows.append({"问题编号": uid, "整理者判断": state, "跨来源推断": "是" if value["inference"] else "否",
                     "判断原文": value["text"], "限制": value["limits"], "列入观察数": len(j["selected"]),
                     "核对状态": check, "提示": j["notice"]})
        mode = "　·　跨来源推断" if value["inference"] else ""
        target = f' id="assessment-review-{uid}"' if "history" in j else ""
        out.append(f'<div class="note"{target}><h3>{_links("point", [uid])}　·　{check}{mode}</h3>')
        if j["notice"]:
            out.append(f'<p class="notice flag">{h(j["notice"])}</p>')
        if "history" in j:
            out.append(f'<p class="basis">{_HISTORY[j["history"]]}</p>')
        out.append(f'<p>整理者标为“{state}”　{h(value["text"])}</p>'
                   f'<p class="meta">限制　{h(value["limits"])}</p>')
        for name, ids in (("漏列方向", j["omitted"]), ("列入的依据", value["evidence"])):
            if ids:
                tail = f'，另 {len(ids) - 8} 条见观察表' if len(ids) > 8 else ""
                out.append(f'<p>{name}　{_links("note", ids[:8])}{tail}</p>')
        out.append('</div>')
    _write_csv(folder / "assessments.csv", rows, _JUDGMENTS)
    out.append('<div class="links"><a href="assessments.csv">判断与限制</a>'
               '<a href="observations.csv">逐条核对依据</a></div></section>')
    return "".join(out)


def _citation_checks(folder: Path, materials: list[dict], summary: dict) -> str:
    """Match only the recorded citation text. Keep IDs, groups and decisions intact."""
    by_text = defaultdict(list)
    for row in materials:
        by_text[row["来源"]].append(row["来源编号"])
    matches = [sorted(ids) for ids in by_text.values() if len(ids) > 1]
    if not matches:
        return ""
    summary["repeated_citations"] = len(matches)
    # Use one stable lookup key per set. A pairwise expansion can be quadratic.
    keys = {uid: ids[0] for ids in matches for uid in ids}
    rows = ({"对照编号": keys[m["来源编号"]], **m} for m in materials if m["来源编号"] in keys)
    _write_csv(folder / "citation_checks.csv", rows, ["对照编号", *_MATERIALS])
    out = ['<section id="citations"><h2>核对出处相同的编号</h2>'
           f'<p>有 {len(matches)} 组不同编号填写了完全相同的出处。请核对原文和版本，再判断是否独立。'
           '原编号和同源组均保留。</p><ul>']
    for ids in matches[:8]:
        extra = f'，另 {len(ids) - 8} 个编号见表' if len(ids) > 8 else ""
        out.append(f'<li>{_links("source", ids[:8])}{extra}</li>')
    more = f'另 {len(matches) - 8} 组见表。' if len(matches) > 8 else ""
    out.append(f'</ul><p class="meta">{more}表内每组用排序最前的来源编号对照，'
               '不表示该来源更可靠。</p><a href="citation_checks.csv">全部相同出处对照表</a></section>')
    return "".join(out)


def _page_parts(data: dict, summary: dict, questions: list[dict], notes: dict, materials: list[dict],
                uses: dict[str, list[str]], sections: tuple[str, ...], briefs: dict | None = None) -> list[str]:
    title = h(data["title"])
    review_link = '<a href="#outline-review">为什么改纲</a>' if summary.get("outline_review") else ""
    if summary.get("review_lines"):
        review_link += '<a href="#review-lines">逐句回查</a>'
    if summary.get("reply_review"):
        review_link += '<a href="#reply-review">同题回查</a>'
    if summary.get("source_review"):
        review_link += '<a href="#locator-checks">核对出处</a>'
    out = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           f'<title>写前研究 · {title}</title><style>{_STYLE}{REVIEW_STYLE if review_link else ""}</style><body>',
           f'<nav>{review_link}<a href="#questions">问题与追问</a><a href="#materials">来源索引</a>'
           '<a href="#next">下一步</a></nav>',
           f'<header><div class="meta">写前研究　/　离线整理　·　设定 {data["depth"]} + {data["mode"]}</div>'
           f'<h1>{title}</h1><p>{h(data["scope"])}</p><div class="stats">']
    for key, name in (("perspectives", "个视角"), ("points", "个问题"), ("follow_ups", "个追问"),
                      ("opposed", "题有相反记录"), ("unanswered", "题暂无记录")):
        out.append(f'<span><b>{summary[key]}</b> {name}</span>')
    out.append('</div><p class="meta">这里按填写的方向和编号整理笔记，未核实原文或判断真伪。'
               '视角数和来源数都不能代表独立研究数。资料模式只作记录，本次未联网。</p></header>')
    out.extend(('<main>', *sections, '<section id="questions"><h2>问题与追问</h2>'))
    if briefs:
        out.append('<p class="notice">按题分工时只交对应任务单和获准的材料。先检查题目与追问理由是否泄露答案。'
                   '任务单尚未发送。用问题编号和任务版本收回记录。<a href="briefs.csv">分工表</a></p>')
    out.append('<ul>')
    children = defaultdict(list)
    for q in questions:
        uid = q["问题编号"]
        parent = q["父问题"]
        if parent:
            children[parent].append(uid)
        trail = f'　← {_links("point", [parent])}' if parent else ""
        task = f'　<a href="{briefs[uid]}">任务单 {uid}</a>' if briefs else ""
        if briefs and summary.get("brief_forms"):
            sheet = briefs[uid].removesuffix(".json") + ".html"
            task += f'　<a href="{sheet}">填写 {uid}</a>'
        out.append(f'<li><a href="#point-{uid}">{uid}　{h(q["问题"])}</a>{trail}{task}'
                   f'<br><small>{h(q["视角"])}　·　{q["接下来核对"]}</small></li>')
    out.append("</ul></section>")
    for q in questions:
        uid = q["问题编号"]
        out.append(_card(q, notes[uid], children[uid]))
    out.append('<section id="materials"><h2>来源索引</h2><p class="meta">同源组按笔记标注。'
               '没有标组的来源仍需核对是否独立。</p>')
    for material in materials:
        key = material["来源编号"]
        group = h(material["同源组"]) or "未标组"
        refs = _links("note", uses[key]) or "暂无记录"
        out.append(f'<div class="note" id="source-{key}"><h3>{key}　{h(material["来源"])}</h3>'
                   f'<p class="meta">同源组　{group}　·　{material["问题数"]} 个问题</p><p>{refs}</p></div>')
    out.append('<div class="links"><a href="#questions">返回问题列表</a></div></section>'
               '<section id="next"><h2>下一步</h2><p>先核对争议和缺口。在研究记录的副本里补充材料和追问，'
               '或将大纲交给综述编排。大纲保留选文要求，所有论点仍须单独审核并关联。</p>'
               '<div class="links"><a href="study.json">研究记录</a><a href="outline.json">编排大纲</a>'
               '<a href="questions.csv">问题表</a><a href="observations.csv">观察表</a>'
               '<a href="materials.csv">来源表</a>')
    if summary.get("comparisons"):
        out.append('<a href="comparisons.csv">相反记录对照表</a>')
    out.append('</div></section></main></body></html>')
    return out


def write_report(folder: Path, data: dict, comparisons: dict, *, previous: dict | None = None,
                 catalog: Catalog | None = None, judgments: dict | None = None, briefs: dict | None = None,
                 replies: tuple[Path, ...] = (), versions: dict[str, str] | None = None,
                 brief_forms: bool = False, outline_review: dict | None = None,
                 review_lines: Path | bool = False, study_id: str | None = None, review_replies: bool = False,
                 review_sources: bool = False, note_templates: bool = False, line_form: bool = False) -> dict:
    sources = {m["id"]: m for m in data["materials"]}
    questions, notes = [], {}
    uses, owners = defaultdict(list), defaultdict(set)
    views = set()
    for point in data["points"]:
        q, rows = _question(point, sources)
        questions.append(q)
        notes[point["id"]] = rows
        views.add(q["视角"])
        for row in rows:
            views.add(row["视角"])
            uses[row["来源编号"]].append(row["记录编号"])
            owners[row["来源编号"]].add(point["id"])
    materials = [{"来源编号": key, "来源": item["citation"], "同源组": item.get("group", ""),
                  "观察数": len(uses[key]), "问题数": len(owners[key])} for key, item in sources.items()]
    summary = {
        "points": len(questions), "perspectives": len(views), "materials": len(sources),
        "observations": sum(len(rows) for rows in notes.values()),
        "follow_ups": sum(bool(q["父问题"]) for q in questions),
        "opposed": sum(bool(q["支持"] and q["反驳"]) for q in questions),
        "unanswered": sum(not rows for rows in notes.values()), "network_requests": 0,
    }
    _write_csv(folder / "questions.csv", questions, _QUESTIONS)
    overview = _judgments(folder, judgments or {}, notes, summary)
    columns = [*_NOTES, "本题判断"] if judgments else _NOTES
    _write_csv(folder / "observations.csv", (r for rows in notes.values() for r in rows), columns)
    _write_csv(folder / "materials.csv", materials, _MATERIALS)
    if comparisons:
        summary["comparisons"] = sum(len(pairs) for pairs in comparisons.values())
        summary["recheck_comparisons"] = sum(pair["stale"] for pairs in comparisons.values() for pair in pairs)
        _write_csv(folder / "comparisons.csv", _pair_rows(comparisons), _COMPARISONS)
    changes = None
    if previous is not None:
        changes, counts = revision(previous, data)
        summary.update(counts)
        _write_csv(folder / "changes.csv", changes, COLUMNS)
    previews = {}
    if catalog is not None:
        summary["focus"], previews = write_focus(folder, data["points"], catalog)
    line_review = ""
    if review_lines is not False:
        stale = {uid for uid, item in (judgments or {}).items() if item["stale"]}
        stale.update(uid for uid, pairs in comparisons.items() if any(pair["stale"] for pair in pairs))
        line_review = write_lines(folder, data, study_id or digest(data), review_lines, summary, STANCES, _STYLE, stale,
                                  review_sources=review_sources, line_form=line_form)
    sections = (_changes(changes, summary, judgments or {}, comparisons), line_review,
                write_review(folder, outline_review, previous, data, STANCES, summary) if outline_review else "",
                write_replies(folder, data, replies, STANCES, summary, versions,
                              review_style=_STYLE if review_replies else None, study_id=study_id,
                              review_sources=review_sources, note_templates=note_templates),
                _citation_checks(folder, materials, summary),
                overview, _disputes(questions, notes, comparisons),
                _reading(data["points"], summary.get("focus"), previews))
    if briefs:
        summary["briefs"] = len(briefs)
        if brief_forms:
            summary["brief_forms"] = len(briefs)
    # Joining the whole page would retain both its Unicode and encoded copies at peak memory.
    with (folder / "index.html").open("w", encoding="utf-8") as output:
        output.writelines(_page_parts(data, summary, questions, notes, materials, uses, sections, briefs))
    return summary
