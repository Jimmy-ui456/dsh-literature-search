"""Check a local prewriting notebook and hand questions, never evidence, to synthesis."""
from __future__ import annotations

import argparse
import json
import re
import sys
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from . import dblp_keyword, doaj_keyword
from .research_assessment import assess, question_contexts
from .research_briefs import write_briefs
from .research_outline import prepare_review
from .research_report import RELATIONS, STANCES, write_report
from .research_revision import compare_bases, previous_bases
from .synthesis import _save
from .synthesis_plan import POINT_ID, _entries, _terms, _text, normalize_outline, recovery_budgets
from .synthesis_sources import digest, load_catalog, read_json

_POINT_NOTES = {"perspective", "proposition", "observations", "follow_up", "comparisons", "focus", "assessment"}
_MODES = ("local-only", "hybrid", "web-first")
_DEPTHS = ("quick", "standard", "rigorous")
_MAX_RECORDS = 10_000


def _fields(value: object, allowed: set[str], where: str) -> None:
    if not isinstance(value, dict) or set(value) - allowed:
        raise ValueError(f"{where}格式有误或含未知字段")


def _identifier(value: object, where: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(POINT_ID, value):
        raise ValueError(f"{where}需以英文字母开头，限 40 位英文字母、数字、下划线或连字符")
    return value


def _unique(row: dict, seen: set[str], where: str) -> None:
    key = _identifier(row.get("id"), where + "编号")
    if key in seen:
        raise ValueError(f"{where}编号重复 {key}")
    seen.add(key)


def _records(value: object, where: str) -> list:
    if not isinstance(value, list) or len(value) > _MAX_RECORDS:
        raise ValueError(f"{where}应为列表，最多 {_MAX_RECORDS} 项")
    return value


def _materials(rows: list) -> set[str]:
    seen = set()
    for n, row in enumerate(rows, 1):
        label = f"第 {n} 项来源"
        _fields(row, {"id", "citation", "group"}, label)
        _unique(row, seen, label)
        row["citation"] = _text(row.get("citation"), label + "出处")
        if "group" in row:
            row["group"] = _text(row["group"], label + "同源组")
    return seen


def _observations(point: dict, sources: set[str], used: set[str]) -> set[str]:
    uid = point["id"]
    local = set()
    rows = _records(point.setdefault("observations", []), f"{uid} 的观察记录")
    if len(used) + len(rows) > _MAX_RECORDS:
        raise ValueError(f"观察记录总数不能超过 {_MAX_RECORDS} 项")
    for n, row in enumerate(rows, 1):
        label = f"{uid} 第 {n} 条观察"
        _fields(row, {"id", "source", "location", "conditions", "finding", "stance", "perspective"}, label)
        _unique(row, used, label)
        local.add(row["id"])
        if _identifier(row.get("source"), label + "来源编号") not in sources:
            raise ValueError(f"{label}的来源未在 materials 中登记")
        if row.get("stance") not in tuple(STANCES):
            raise ValueError(f"{label}的方向应为 " + "、".join(STANCES))
        if row["stance"] in ("support", "challenge") and "proposition" not in point:
            raise ValueError(f"{uid} 需在 proposition 中写明支持或反驳的具体判断")
        for field in ("location", "conditions", "finding"):
            row[field] = _text(row.get(field), f"{label}的 {field}")
        if "perspective" in row:
            row["perspective"] = _text(row["perspective"], label + "视角")
    return local


def _follow_ups(points: list, owners: dict[str, set[str]]) -> None:
    parents = {}
    for point in points:
        if "follow_up" not in point:
            continue
        link = point["follow_up"]
        uid = point["id"]
        _fields(link, {"parent", "because", "why"}, uid + " 的追问依据")
        parent = _identifier(link.get("parent"), uid + " 的父问题")
        if parent not in owners:
            raise ValueError(f"{uid} 的父问题 {parent} 不存在")
        link["why"] = _text(link.get("why"), uid + " 的追问理由或待查缺口")
        basis = link.get("because")
        if (not isinstance(basis, list) or len(basis) > 100
                or any(not isinstance(key, str) or key not in owners[parent] for key in basis)
                or len(set(basis)) != len(basis)):
            raise ValueError(f"{uid} 的 because 只能列出 {parent} 的观察编号，不能重复，最多 100 项。缺材料时填 []")
        parents[uid] = parent

    # Outline order is a writing choice. A follow-up may precede its parent.
    done = set()
    for uid in parents:
        path = set()
        while uid in parents and uid not in done:
            if uid in path:
                raise ValueError(f"{uid} 的父问题形成循环，请检查追问关系")
            path.add(uid)
            uid = parents[uid]
        done.update(path)


def _positions(slots: list[int]) -> str:
    """List one-based positions, folding runs of at least three adjacent entries."""
    parts = []
    for _, run in groupby(enumerate(slots), key=lambda pair: pair[1] - pair[0]):
        numbers = [str(n) for _, n in run]
        parts.append(f"{numbers[0]} 至 {numbers[-1]}" if len(numbers) > 2 else "、".join(numbers))
    return "、".join(parts)


def _term_errors(points: list[dict], rejected: dict[str, list[str]]) -> str:
    # Revisit the original slots only on error. The normalized outline has lost duplicates.
    details = []
    count = 0
    for point in points:
        by_source: dict[str, list[int]] = {}
        for slot, word in enumerate(point.get("terms", []), 1):
            sources = rejected.get(_terms([word])[0])
            if sources:
                by_source.setdefault("、".join(sources), []).append(slot)
                count += 1
        details.append("，".join(f"第 {_positions(slots)} 项不适用于 {sources}"
                                for sources, slots in by_source.items()))

    affected = sum(bool(detail) for detail in details)
    lines = [f"请核对 {affected} 个问题中的 {count} 个位置。按原始 points 和 terms 从 1 计数，重复项分别计入。"]
    for detail, run in groupby(range(len(points)), key=details.__getitem__):
        if not detail:
            continue
        indexes = list(run)
        first, last = indexes[0], indexes[-1]
        label = f'第 {first + 1} 题 {points[first]["id"]}'
        if first != last:
            label += f' 至第 {last + 1} 题 {points[last]["id"]}'
        lines.append(f"{label} 的 terms {detail}。")
    providers = {s for values in rejected.values() for s in values}
    if "dblp" in providers:
        lines.append("本地 dblp 规划只接受字母或数字组成的词，词间用单个空格。")
    if "doaj" in providers:
        lines.append("本地 doaj 规划请检查按 / 分开后是否有单独的 . 或 .. 段。")
    lines.append("请核对词形或检索源，未自动替换。")
    return "\n".join(lines)


def _check_terms(outline: dict, originals: list[dict]) -> None:
    """A normalized literal can still fail the selected provider's offline planner."""
    size = recovery_budgets(has_dois=False).page_size
    rejected: dict[str, list[str]] = {}
    for provider, url in (("dblp", dblp_keyword.url), ("doaj", doaj_keyword.url)):
        if provider not in outline["sources"]:
            continue
        seen = set()
        for point in outline["points"]:
            for term in point["terms"]:
                if term not in seen:
                    try:
                        url(term, size)
                    except ValueError:
                        rejected.setdefault(term, []).append(provider)
                    seen.add(term)
    if rejected:
        raise ValueError(_term_errors(originals, rejected))


def _comparisons(data: dict, previous: dict | None = None) -> dict[str, list[dict]]:
    """Bind each interpretation to its own inputs, never infer a scientific verdict."""
    sources = {s["id"]: s for s in data["materials"]}
    # A rerun from the original input may lack the saved checksums. Keep the
    # old one for an unchanged interpretation of the same two observations.
    saved = {(pair["support"], pair["challenge"], pair["relation"], pair["why"]): pair["basis"]
             for p in (previous or {}).get("points", []) for pair in p.get("comparisons", [])}
    total = 0
    result = {}
    for point in data["points"]:
        uid = point["id"]
        pairs = _records(point.get("comparisons", []), f"{uid} 的对照")
        if not pairs:
            continue
        total += len(pairs)
        if total > _MAX_RECORDS:
            raise ValueError(f"对照总数不能超过 {_MAX_RECORDS} 项")
        notes = {r["id"]: r for r in point["observations"]}
        subject = [data["title"], data["scope"], uid, point["question"], point.get("proposition")]
        seen = set()
        result[uid] = []
        for i, pair in enumerate(pairs, 1):
            label = f"{uid} 的第 {i} 组对照"
            _fields(pair, {"support", "challenge", "relation", "why", "basis"}, label)
            support = _identifier(pair.get("support"), label + "支持记录")
            challenge = _identifier(pair.get("challenge"), label + "反驳记录")
            if (notes.get(support, {}).get("stance") != "support"
                    or notes.get(challenge, {}).get("stance") != "challenge"):
                raise ValueError(f"{label}需引用同一问题下的一条支持和一条反驳记录，请核对方向")
            if (support, challenge) in seen:
                raise ValueError(f"{label}重复引用同一对记录，请合并解释")
            seen.add((support, challenge))
            if pair.get("relation") not in tuple(RELATIONS):
                raise ValueError(f"{label}的 relation 应为 " + "、".join(RELATIONS))
            pair["why"] = _text(pair.get("why"), label + "理由")
            # A stale explanation must remain stale when the notebook is reopened.
            # This checksum detects edits. It is not an approval or source verification.
            records = [{"perspective": point["perspective"], **notes[key]} for key in (support, challenge)]
            current = digest([subject, records, [sources[r["source"]] for r in records]])
            prior = saved.get((support, challenge, pair["relation"], pair["why"]), current)
            basis = pair.setdefault("basis", prior)
            if not isinstance(basis, str) or not re.fullmatch(r"[a-f0-9]{64}", basis):
                raise ValueError(f"{label}的 basis 无效，请对照保存的研究记录")
            result[uid].append({**pair, "stale": current != basis, "current": current})
    return result


def _normalize(data: dict) -> dict:
    """Normalize a freshly decoded notebook in place. Return its evidence-free outline."""
    _fields(data, {"schema_version", "title", "scope", "depth", "mode", "sources", "materials", "points"},
            "研究记录")
    if (data.setdefault("depth", "standard") not in _DEPTHS
            or data.setdefault("mode", "local-only") not in _MODES):
        raise ValueError("depth 可选 quick、standard 或 rigorous。mode 可选 local-only、hybrid 或 web-first")
    data["scope"] = _text(data.get("scope"), "研究范围")
    points = data.get("points")
    if (not isinstance(points, list) or not 1 <= len(points) <= 500
            or not all(isinstance(p, dict) for p in points)):
        raise ValueError("研究记录需包含 1 至 500 个问题")
    # Retain every constraint, including future unknown fields, for the existing
    # outline validator to accept or reject. Never silently drop a review binding.
    raw = {k: data[k] for k in ("schema_version", "title", "sources") if k in data}
    raw["points"] = [{k: v for k, v in p.items() if k not in _POINT_NOTES} for p in points]
    outline = normalize_outline(raw)
    data.update(title=outline["title"], sources=outline["sources"])
    sources = _materials(_records(data.setdefault("materials", []), "来源"))
    used, owners = set(), {}
    for point, spec in zip(points, outline["points"], strict=True):
        uid = spec["id"]
        if spec["claims"]:
            raise ValueError(f"{uid} 已有关联论点。请保留原大纲，仅在未关联的规划副本上整理问题")
        point.update(spec)
        point["perspective"] = _text(point.get("perspective"), uid + " 的研究视角")
        if "focus" in point:
            point["focus"] = _entries(point["focus"], uid + " 的本地阅读提示词", _terms,
                                      "请填写 1 至 120 字的普通短语，去掉查询符号。")
        if "proposition" in point:
            point["proposition"] = _text(point["proposition"], uid + " 的待检验判断")
        owners[uid] = _observations(point, sources, used)
    _follow_ups(points, owners)
    _check_terms(outline, raw["points"])
    return outline


def _previous(folder: Path) -> tuple[dict, dict]:
    """Read only the notebook and its handoff. Never inherit summary counts or approvals."""
    try:
        manifest = read_json(folder / "research_manifest.json")
        data = read_json(folder / "study.json")
        outline = read_json(folder / "outline.json")
        if (not isinstance(manifest, dict) or type(manifest.get("schema_version")) is not int
                or manifest["schema_version"] != 1 or manifest.get("study") != digest(data)
                or manifest.get("outline") != digest(outline)):
            raise ValueError("版本或内容摘要不符")
        rebuilt = _normalize(data)
        pairs = _comparisons(data)
        judgments = assess(data)
        if digest(rebuilt) != manifest["outline"] or digest(data) != manifest["study"]:
            raise ValueError("研究记录和大纲不一致或记录不完整")
        return data, previous_bases(judgments, pairs)
    except (OSError, ValueError) as exc:
        raise ValueError(f"上一版写前研究无法核对。{exc}") from exc


def prepare(out: Path, *, study: Path, previous: Path | None = None, runs: tuple[Path, ...] = (),
            briefs: bool = False, replies: tuple[Path, ...] = (), brief_forms: bool = False,
            outline_review: Path | bool = False, review_lines: Path | bool = False, review_replies: bool = False,
            review_sources: bool = False, note_templates: bool = False, line_form: bool = False) -> dict:
    review_replies = review_replies or note_templates
    if line_form and review_lines is False:
        review_lines = True
    if review_replies and not replies:
        raise ValueError("同题回查需要用 --reply 指定至少一份回传")
    if outline_review is not False and previous is None:
        raise ValueError("改纲说明需要用 --previous 指定上一轮写前研究结果目录")
    if previous is not None and out.resolve().is_relative_to(previous.resolve()):
        raise ValueError("请将新结果保存在上一版目录之外")
    if any(out.resolve().is_relative_to(folder.resolve()) for folder in runs):
        raise ValueError("新结果目录不能放在输入的筛选目录内")
    if out.exists() or out.is_symlink():
        raise ValueError("请使用尚不存在的新结果目录，保留之前的工作")
    prior, bases = _previous(previous) if previous is not None else (None, None)
    data = read_json(study)
    outline = _normalize(data)
    comparisons = _comparisons(data, prior)
    # Neither saved interpretations nor incoming replies affect the question the reader received.
    briefs = briefs or brief_forms
    inputs = question_contexts(data) if briefs or replies else None
    judgments = assess(data, prior, inputs=inputs)
    if bases is not None:
        compare_bases(bases, judgments, comparisons)
        del bases
    study_id = digest(data)
    parent_id = digest(prior) if prior is not None else None
    review = None
    if outline_review is not False:
        review = prepare_review(outline_review, prior, data, parent_id, study_id)
    if runs and not any(p.get("focus") for p in data["points"]):
        raise ValueError("使用 --run 时请为至少一个问题填写 focus，提示词只用于查阅本地记录")
    catalog = load_catalog(list(runs), reading_checks=True) if runs else None
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent, prefix=".research-") as directory:
        folder = Path(directory) / "work"
        folder.mkdir()
        _save(folder / "study.json", data)
        _save(folder / "outline.json", outline)
        if review is not None:
            _save(folder / "outline_review.json", review)
        versions = {} if replies else None
        files = None
        if inputs is not None:
            files = write_briefs(folder if briefs else None, data, contexts=inputs[0], versions=versions,
                                 forms=brief_forms)
            del inputs
        summary = write_report(folder, data, comparisons, previous=prior, catalog=catalog, judgments=judgments,
                               briefs=files, replies=replies, versions=versions, brief_forms=brief_forms,
                               outline_review=review, review_lines=review_lines, study_id=study_id,
                               review_replies=review_replies, review_sources=review_sources,
                               note_templates=note_templates, line_form=line_form)
        _save(folder / "research_manifest.json", {
            "schema_version": 1, "study": study_id, "outline": digest(outline), "summary": summary,
            **({"parent": parent_id} if prior is not None else {}),
            **({"outline_review": digest(review)} if review is not None else {}),
        })
        if out.exists() or out.is_symlink():
            raise ValueError("输出目录已存在，请另选新目录")
        folder.rename(out)
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="离线整理写前研究记录，核对来源编号与追问，生成待审大纲。")
    parser.add_argument("--input", type=Path, required=True, help="研究记录 JSON，含问题、视角和材料位置")
    parser.add_argument("--previous", type=Path, help="上一版写前研究结果目录，用于比较变化和追问依据")
    parser.add_argument("--outline-review", type=Path, nargs="?", const=True, default=False, metavar="FILE",
                        help="配合 --previous 生成改纲说明模板。提供填写后的文件时核对两轮问题和引用的观察")
    parser.add_argument("--review-lines", type=Path, nargs="?", const=True, default=False, metavar="FILE",
                        help="生成逐句清单，或用已填清单整理指定问题及其所有观察，供审阅人回查")
    parser.add_argument("--line-form", action="store_true",
                        help="生成逐句清单和离线填写页。与 --review-lines FILE 合用时只列清单指定的问题")
    parser.add_argument("--briefs", action="store_true", help="逐题另存独立调查任务单，不发送、不附已有回答")
    parser.add_argument("--brief-forms", action="store_true", help="生成任务单，每题另附可离线填写并下载回传的网页")
    incoming = parser.add_mutually_exclusive_group()
    incoming.add_argument("--reply", action="append", type=Path, default=[],
                          help="核对一份研究者回传 JSON，可重复传入。只登记，不修改研究记录")
    incoming.add_argument("--batch-replies", action="append", type=Path, metavar="LIST",
                          help="按一份本地清单的顺序核对回传。清单是相对文件名组成的 JSON 数组")
    parser.add_argument("--review-replies", action="store_true",
                        help="将同题的当前回传与笔记并排核对，检查分批到达的相反方向及同位置的记录")
    parser.add_argument("--note-templates", action="store_true",
                        help="生成同题回查页，并为当前回传提供可复制的摘记模板。编号留空，不改笔记")
    parser.add_argument("--review-sources", action="store_true",
                        help="找出出处写法不同但所列 DOI 或原文链接相同的材料与当前回传，供人工核对")
    parser.add_argument("--run", action="append", type=Path, default=[],
                        help="用 focus 标记本地筛选结果目录里的阅读线索。多批次可重复传入")
    parser.add_argument("--out-dir", type=Path, required=True, help="尚不存在的新目录")
    args = parser.parse_args(argv)
    try:
        replies = tuple(args.reply)
        if args.batch_replies:
            from .research_replies import read_reply_list
            if len(args.batch_replies) != 1:
                raise ValueError("一次只能使用一份回传清单，请先核对完整的收件顺序")
            replies = read_reply_list(args.batch_replies[0])
        summary = prepare(args.out_dir, study=args.input, previous=args.previous, runs=tuple(args.run),
                          briefs=args.briefs, replies=replies, brief_forms=args.brief_forms,
                          outline_review=args.outline_review, review_lines=args.review_lines,
                          review_replies=args.review_replies, review_sources=args.review_sources,
                          note_templates=args.note_templates, line_form=args.line_form)
    except (OSError, ValueError) as exc:
        print(f"写前研究整理未完成。{exc}", file=sys.stderr)
        return 1
    print(json.dumps({**summary, "report": str((args.out_dir / "index.html").resolve())}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
