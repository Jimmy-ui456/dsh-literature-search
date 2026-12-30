"""Review expressly supplied worker replies. Nothing here edits a notebook or a claim."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from html import escape as h
from pathlib import Path

from .jsonio import _redirected, loads, read_bounded
from .outputs import _write_csv
from .research_briefs import assignments
from .research_source_review import write_source_review
from .synthesis_plan import POINT_ID, _text
from .synthesis_sources import MAX_SYNTHESIS_JSON_BYTES, digest

_FIELDS = {"schema_version", "point_id", "brief_id", "reader", "checked", "limits", "next_question", "notes"}
_NOTE = {"citation", "location", "conditions", "finding", "stance"}
_REPLY_COLUMNS = ["回传序号", "研究者", "问题编号", "核对状态", "任务版本", "内容摘要", "重复自", "提交记录数",
                  "核对范围", "局限", "下一步"]
_NOTE_COLUMNS = ["回传序号", "记录序号", "研究者", "问题编号", "方向", "出处", "位置", "条件", "观察", "出处提示"]
_STATES = {"current": "待核对", "stale": "版本不符", "unknown": "问题不存在", "duplicates": "重复提交"}
_MAX_REPLIES = 500
_DEVICE = re.compile(r"(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[1-9¹²³])", re.I)


def _selected_path(root: Path, name: object) -> Path:
    if not isinstance(name, str) or not name.lower().endswith(".json"):
        raise ValueError("请填写回传 JSON 的相对文件名")
    file = root
    parts = re.split(r"[/\\]", name)
    for number, part in enumerate(parts, 1):
        if (not part or part.endswith((" ", ".")) or re.search(r'[\x00-\x1f<>:"|?*]', part)
                or _DEVICE.fullmatch(part.partition(".")[0].rstrip())):
            raise ValueError("只能填写清单所在目录内的文件名和子目录名")
        file /= part
        if _redirected(file):
            raise ValueError("请直接选原文件，不使用链接或重定向目录")
        if number < len(parts) and not file.is_dir():
            raise ValueError("清单中的子目录不存在")
    if not file.is_file():
        raise ValueError("找不到常规文件，请核对名称和路径")
    return file


def read_reply_list(path: Path) -> tuple[Path, ...]:
    """Read one host-authored selection without expanding globs, sorting or opening replies."""
    path = path.absolute()
    if (path.drive.startswith("\\\\") or str(path).startswith("//")
            or any(_redirected(p) for p in (*reversed(path.parents), path)) or not path.is_file()):
        raise ValueError("请直接指定本地回传清单")
    names = loads(read_bounded(path, 1024 * 1024, "回传清单超过 1 MiB"))
    if not isinstance(names, list) or not 1 <= len(names) <= _MAX_REPLIES:
        raise ValueError(f"回传清单应为含 1 至 {_MAX_REPLIES} 个文件名的 JSON 数组")
    files = []
    for index, name in enumerate(names, 1):
        try:
            file = _selected_path(path.parent, name)
            if file == path:
                raise ValueError("不能把清单自身作为回传")
        except (OSError, ValueError) as exc:
            raise ValueError(f"回传清单第 {index} 项无法使用。{exc}") from exc
        files.append(file)
    return tuple(files)


def _check(value: object, stances: dict, remaining_notes: int) -> dict:
    if (not isinstance(value, dict) or set(value) != _FIELDS or type(value["schema_version"]) is not int
            or value["schema_version"] != 1):
        raise ValueError("需使用第 1 版回传记录，检查缺失或多余字段")
    uid, version = value["point_id"], value["brief_id"]
    if not isinstance(uid, str) or not re.fullmatch(POINT_ID, uid):
        raise ValueError("point_id 需使用任务中的问题编号")
    if not isinstance(version, str) or not re.fullmatch(r"[a-f0-9]{64}", version):
        raise ValueError("brief_id 需使用完整的任务版本")
    for key in ("reader", "checked", "limits", "next_question"):
        value[key] = _text(value[key], key)
    if not isinstance(value["notes"], list):
        raise ValueError("notes 应为数组，没有观察时填 []")
    if len(value["notes"]) > remaining_notes:
        raise ValueError("一次最多 10,000 条回传观察，请分批处理")
    for i, note in enumerate(value["notes"], 1):
        label = f"第 {i} 条记录"
        if not isinstance(note, dict) or set(note) != _NOTE or note["stance"] not in tuple(stances):
            raise ValueError(f"{label}字段有误，方向可选 " + "、".join(stances))
        for key in ("citation", "location", "conditions", "finding"):
            note[key] = _text(note[key], f"{label}的 {key}")
    return value


def _read(paths: tuple[Path, ...], data: dict, stances: dict, versions: dict[str, str] | None):
    """Give each file a slot, even if it is an old, missing-question or duplicate submission."""
    if len(paths) > _MAX_REPLIES:
        raise ValueError(f"一次最多核对 {_MAX_REPLIES} 份回传，请分批处理")
    if versions is None:
        versions = {j["point"]["id"]: j["brief_id"] for j in assignments(data)}
    propositions = {p["id"] for p in data["points"] if p.get("proposition")}
    remaining = MAX_SYNTHESIS_JSON_BYTES
    note_count = 0
    seen = {}
    for index, path in enumerate(paths, 1):
        try:
            raw = read_bounded(path, remaining, "全部回传文件合计超过读取上限，请分批处理")
            remaining -= len(raw)
            record = _check(loads(raw), stances, 10_000 - note_count)
            note_count += len(record["notes"])
            uid = record["point_id"]
            key = digest(record)
            if key in seen:
                state = "duplicates"
            elif uid not in versions:
                state = "unknown"
            elif record["brief_id"] != versions[uid]:
                state = "stale"
            else:
                state = "current"
                if uid not in propositions and any(n["stance"] in ("support", "challenge") for n in record["notes"]):
                    raise ValueError(f"{uid} 没有待检验判断，不能给记录标支持或反驳")
        except (OSError, ValueError) as exc:
            raise ValueError(f"第 {index} 份回传无法核对。{exc}") from exc
        yield index, key, state, seen.get(key, ""), record
        seen.setdefault(key, index)


def _preview(row: dict, examples: list[dict]) -> str:
    uid = row["问题编号"]
    total = row["提交记录数"]
    out = [f'<li>第 {row["回传序号"]} 份　<a href="#point-{uid}">{uid}</a>　{h(row["研究者"])}'
           f'　·　{total} 条观察<br>核对范围　{h(row["核对范围"])}'
           f'<br>局限　{h(row["局限"])}<br>下一步　{h(row["下一步"])}']
    if examples:
        out.append('<details><summary>查看待核对的观察和出处</summary>')
        for note in examples:
            out.append(f'<div class="note"><span class="tag">{note["方向"]}</span>　{h(note["观察"])}'
                       f'<br>条件　{h(note["条件"])}<br>出处　{h(note["出处"])}　{h(note["位置"])}</div>')
            if note["出处提示"]:
                out.append(f'<small>{h(note["出处提示"])}</small>')
        if total > len(examples):
            out.append(f'<p>另 {total - len(examples)} 条见回传观察表。</p>')
        out.append('</details>')
    out.append('</li>')
    return "".join(out)


def write_replies(folder: Path, data: dict, paths: tuple[Path, ...], stances: dict, summary: dict,
                  versions: dict[str, str] | None = None, *, review_style: str | None = None,
                  study_id: str | None = None, review_sources: bool = False, note_templates: bool = False) -> str:
    """Keep all submissions traceable by order. Only show the text of current, distinct submissions."""
    if not paths:
        return write_source_review(folder, data["materials"], [], summary) if review_sources else ""
    intake, notes = [], []
    sides = defaultdict(set)
    existing = {m["citation"] for m in data["materials"]}
    counts = {key: 0 for key in _STATES}
    empty = 0
    previews = []
    current = defaultdict(list)
    for index, key, state, duplicate, item in _read(paths, data, stances, versions):
        counts[state] += 1
        uid, reader = item["point_id"], item["reader"]
        row = {"回传序号": index, "内容摘要": key, "研究者": reader, "问题编号": uid, "核对状态": _STATES[state],
               "任务版本": item["brief_id"], "重复自": duplicate, "提交记录数": len(item["notes"])}
        intake.append(row)
        if state != "current":
            continue
        if review_style is not None:
            current[uid].append((index, key, item))
        row.update({"核对范围": item["checked"], "局限": item["limits"], "下一步": item["next_question"]})
        empty += not item["notes"]
        start = len(notes)
        for number, note in enumerate(item["notes"], 1):
            sides[uid].add(note["stance"])
            notes.append({"回传序号": index, "记录序号": number, "研究者": reader, "问题编号": uid,
                          "方向": stances[note["stance"]], "出处": note["citation"], "位置": note["location"],
                          "条件": note["conditions"], "观察": note["finding"]})
        if len(previews) < 8:
            previews.append((row, notes[start:start + 2]))
    citations = Counter(n["出处"] for n in notes)
    for note in notes:
        alerts = []
        if citations[note["出处"]] > 1:
            alerts.append("回传中有出处相同的记录")
        if note["出处"] in existing:
            alerts.append("与研究记录已有出处一致")
        note["出处提示"] = "。".join(alerts)
    opposed = [uid for uid, values in sides.items() if {"support", "challenge"} <= values]
    repeated = sum(n > 1 for n in citations.values())
    summary["replies"] = {"total": len(intake), **counts, "notes": len(notes), "empty": empty,
                          "opposed": len(opposed), "repeated_citations": repeated}
    _write_csv(folder / "replies.csv", intake, _REPLY_COLUMNS)
    _write_csv(folder / "reply_notes.csv", notes, _NOTE_COLUMNS)
    out = ['<section id="replies"><h2>先核对研究者回传</h2>'
           f'<p>收到 {len(intake)} 份，当前待核对 {counts["current"]} 份，含 {len(notes)} 条观察。'
           f'其中 {empty} 份没有观察。</p>'
           f'<p class="notice">版本不符 {counts["stale"]} 份　·　问题不存在 {counts["unknown"]} 份'
           f'　·　重复提交 {counts["duplicates"]} 份。以上均未列入回传观察表。</p>'
           '<p>回传内容未写入研究记录。先核对出处、版本和条件，再在研究副本上逐条选用。'
           '任务版本不能证明提交者身份，多份回传也不能当作独立验证。</p>']
    if opposed:
        links = "、".join(f'<a href="#point-{uid}">{uid}</a>' for uid in opposed)
        out.append(f'<p class="notice flag">本轮回传有相反方向，需核对以下问题。{links}</p>')
    if repeated:
        out.append(f'<p class="notice flag">本轮回传有 {repeated} 组完全相同的出处，请核对版本和共用数据。</p>')
    if previews:
        out.append('<ul>')
        out.extend(_preview(row, examples) for row, examples in previews)
        out.append('</ul>')
        if counts["current"] > len(previews):
            out.append('<p>其他当前回传见登记表。</p>')
    out.append('<p class="meta">序号按传入文件的先后排列。只预览当前版本去重后的前 8 份，每份最多 2 条观察。</p>'
               '<div class="links"><a href="replies.csv">回传登记表</a>'
               '<a href="reply_notes.csv">回传观察表</a></div></section>')
    pages = {} if review_sources else None
    if review_style is not None:
        from .research_reply_review import write_review
        out.append(write_review(folder, data, study_id or digest(data), current, stances, summary, review_style,
                                pages=pages, note_templates=note_templates))
    if review_sources:
        out.append(write_source_review(folder, data["materials"], notes, summary, pages))
    return "".join(out)
