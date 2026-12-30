"""Compare two normalized notebooks without interpreting the scientific content."""
from __future__ import annotations

from collections import Counter, defaultdict, deque

COLUMNS = ["类型", "编号", "状态", "变化项", "原问题", "现问题"]
_STUDY = {"title": "标题", "scope": "范围", "depth": "深度", "mode": "资料模式", "sources": "检索平台"}
_SUBJECT = ("question", "proposition", "perspective")
_NOTE = {"owner": "归属问题", "source": "来源编号", "location": "位置", "conditions": "条件",
         "finding": "观察", "stance": "方向", "perspective": "视角"}
_POINT = {"question": "问题", "perspective": "视角", "proposition": "待检验判断", "section": "章节",
          "role": "文献用途", "pdf": "全文要求", "quantitative": "定量要求", "min_papers": "篇数",
          "terms": "检索词", "dois": "必读 DOI", "focus": "阅读提示词"}


def _checks(judgments: dict, comparisons: dict):
    """Match by stable subject, ordered sides and saved basis, never by row number."""
    for uid, item in judgments.items():
        yield (uid,), item["value"]["basis"], item
    for uid, pairs in comparisons.items():
        for item in pairs:
            yield (uid, item["support"], item["challenge"]), item["basis"], item


def previous_bases(judgments: dict, comparisons: dict) -> dict:
    return {key: (saved, item["current"]) for key, saved, item in _checks(judgments, comparisons)}


def compare_bases(before: dict, judgments: dict, comparisons: dict) -> None:
    """Annotate transient report rows. A previously stale item can change again."""
    for key, saved, item in _checks(judgments, comparisons):
        if not item["stale"]:
            continue
        old_saved, old_current = before.get(key, (None, None))
        if old_saved != saved:
            item["history"] = "unknown"
        elif old_current == saved:
            item["history"] = "new"
        elif old_current == item["current"]:
            item["history"] = "carried"
        else:
            item["history"] = "updated"


def _changed(before: dict, after: dict, fields: dict) -> list[str]:
    return [label for key, label in fields.items() if before.get(key) != after.get(key)]


def _row(kind: str, uid: str, old: dict, new: dict, labels: list[str], *, indirect=False) -> dict:
    state = "新增" if not old else "移除" if not new else "受影响" if indirect else "变更"
    return {"类型": kind, "编号": uid, "状态": state, "变化项": "、".join(labels),
            "原问题": old.get("owner", ""), "现问题": new.get("owner", "")}


def _notes(study: dict) -> dict:
    return {note["id"]: {"owner": q["id"], "perspective": q["perspective"], **note}
            for q in study["points"] for note in q["observations"]}


def _link(point: dict) -> dict:
    if not (link := point.get("follow_up")):
        return {}
    return {**link, "because": sorted(link["because"])}


def _pairs(point: dict) -> dict:
    return {(r["support"], r["challenge"]): r for r in point.get("comparisons", [])}


def _assessment(point: dict) -> dict:
    if "assessment" not in point:
        return {}
    value = point["assessment"]
    return {**value, "evidence": sorted(value["evidence"])}


def _downstream(points: dict, changed: set[str], notes: dict) -> dict:
    """Trace explicit triggers first. A gap has no narrower list of observations."""
    children = defaultdict(list)
    affected = {}
    for uid, point in points.items():
        if link := point.get("follow_up"):
            parent = link["parent"]
            children[parent].append(uid)
            edits = notes.get(parent, set())
            if parent in changed or (edits and (not link["because"] or edits.intersection(link["because"]))):
                affected[uid] = parent
    # Once a question's own basis is in doubt, revisit every question built on it.
    todo = deque(affected)
    while todo:
        parent = todo.popleft()
        for uid in children[parent]:
            if uid not in affected:
                affected[uid] = parent
                todo.append(uid)
    return affected


def revision(previous: dict, current: dict) -> tuple[list[dict], dict]:
    rows = []
    settings = _changed(previous, current, _STUDY)
    scope_changed = any(previous[field] != current[field] for field in ("title", "scope"))
    if settings:
        rows.append(_row("研究", "study", previous, current, settings))
    sources = {m["id"]: m for m in previous["materials"]}
    materials = {m["id"]: m for m in current["materials"]}
    changed_sources = set()
    for uid in materials | sources:
        old, new = sources.get(uid, {}), materials.get(uid, {})
        if old != new:
            changed_sources.add(uid)
            labels = _changed(old, new, {"citation": "出处", "group": "同源组"})
            rows.append(_row("来源", uid, old, new, labels))

    edits = defaultdict(set)
    before, after = _notes(previous), _notes(current)
    for uid in after | before:
        old, new = before.get(uid, {}), after.get(uid, {})
        labels = _changed(old, new, _NOTE)
        if new.get("source") in changed_sources and old.get("source") == new["source"]:
            labels.append("来源信息")
        if labels:
            rows.append(_row("观察", uid, old, new, labels, indirect=old == new))
            for item in (old, new):
                if item:
                    edits[item["owner"]].add(uid)

    was = {p["id"]: p for p in previous["points"]}
    now = {p["id"]: p for p in current["points"]}
    old_order = [uid for uid in was if uid in now]
    new_order = [uid for uid in now if uid in was]
    moved = {a for a, b in zip(old_order, new_order, strict=True) if a != b}
    direct, semantics = {}, set()
    for uid in now | was:
        old, new = was.get(uid, {}), now.get(uid, {})
        if not old or not new:
            direct[uid] = ["问题"]
            continue
        labels = _changed(old, new, _POINT)
        link_changed = _link(old) != _link(new)
        if link_changed:
            labels.append("追问依据")
        if link_changed or any(old.get(field) != new.get(field) for field in _SUBJECT):
            semantics.add(uid)
        if uid in moved:
            labels.append("顺序")
        if _pairs(old) != _pairs(new):
            labels.append("对照注记")
        if _assessment(old) != _assessment(new):
            labels.append("整理者判断")
        if uid in edits:
            labels.append("观察或其来源")
        if labels:
            direct[uid] = labels

    affected = _downstream(now, semantics, edits)
    for uid in now | was:
        labels = direct.get(uid, [])
        if uid in now and uid in was:
            if scope_changed:
                labels.append("研究标题或范围")
            if uid in affected:
                labels.append(f"回看上游问题 {affected[uid]}")
        if labels:
            rows.append(_row("问题", uid, was.get(uid, {}), now.get(uid, {}), labels, indirect=uid not in direct))

    counts = Counter(row["状态"] for row in rows if row["类型"] == "问题")
    return rows, {"changed_materials": len(changed_sources), "added_points": counts["新增"],
                  "removed_points": counts["移除"], "changed_points": counts["变更"], "affected_points": counts["受影响"]}
