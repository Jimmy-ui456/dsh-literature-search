"""Record a reader's interpretation. Never infer its strength or sign off a citation."""
from __future__ import annotations

import re
from collections import Counter

from .synthesis_plan import _text
from .synthesis_sources import digest

STATES = {"sufficient": "证据充分", "tentative": "暂时支持", "disputed": "存在争议", "insufficient": "证据不足"}
_FIELDS = {"status", "text", "limits", "evidence", "inference", "basis"}
_SIDES = {"support": "支持", "challenge": "反驳"}


def question_contexts(data: dict) -> tuple[dict, dict]:
    """Separate upstream triggers from this question's observations, in any writing order."""
    materials = {m["id"]: digest(m) for m in data["materials"]}
    points = {p["id"]: p for p in data["points"]}
    notes = {uid: {n["id"]: digest([{"perspective": p["perspective"], **n}, materials[n["source"]]])
                   for n in p["observations"]} for uid, p in points.items()}
    complete = {uid: digest(records) for uid, records in notes.items()}
    contexts = {}
    scope = digest([data["title"], data["scope"]])
    # The notebook validator has already checked for cycles and dangling references.
    for uid in points:
        stack = []
        while uid and uid not in contexts:
            stack.append(uid)
            uid = points[uid].get("follow_up", {}).get("parent")
        for key in reversed(stack):
            p = points[key]
            trigger = None
            if link := p.get("follow_up"):
                parent = link["parent"]
                selected = link["because"]
                records = digest({i: notes[parent][i] for i in selected}) if selected else complete[parent]
                trigger = [contexts[parent], link["why"], bool(selected), records]
            contexts[key] = digest([scope, key, p["question"], p["perspective"], p.get("proposition"), trigger])
    return contexts, complete


def _validate(point: dict) -> dict:
    value = point["assessment"]
    name = point["id"] + " 的整理者判断"
    if not isinstance(value, dict) or set(value) - _FIELDS or value.get("status") not in tuple(STATES):
        raise ValueError(f"{name}格式有误。status 可选 " + "、".join(STATES))
    for field in ("text", "limits"):
        value[field] = _text(value.get(field), f"{name}的 {field}")
    notes = {n["id"]: n for n in point["observations"]}
    ids = value.get("evidence")
    if (not isinstance(ids, list) or any(not isinstance(i, str) or i not in notes for i in ids)
            or len(set(ids)) != len(ids) or (not ids and value["status"] != "insufficient")):
        raise ValueError(f"{name}需列出本题不重复的观察编号，仅证据不足时可填空数组")
    selected = {notes[i]["source"] for i in ids}
    if type(value.setdefault("inference", False)) is not bool or (value["inference"] and len(selected) < 2):
        raise ValueError(f"{name}的 inference 需为布尔值，跨来源推断必须列出至少两个来源编号")
    return value


def _identity(value: dict) -> tuple:
    return value["status"], value["text"], value["limits"], sorted(value["evidence"]), value["inference"]


def assess(data: dict, previous: dict | None = None, *, inputs: tuple[dict, dict] | None = None) -> dict:
    if not any("assessment" in p for p in data["points"]):
        return {}
    contexts, complete = inputs if inputs is not None else question_contexts(data)
    saved = {p["id"]: p["assessment"] for p in (previous or {}).get("points", []) if "assessment" in p}
    groups = {m["id"]: m.get("group") for m in data["materials"]}
    citations = {m["id"]: m["citation"] for m in data["materials"]}
    result = {}
    for p in data["points"]:
        uid = p["id"]
        if "assessment" not in p:
            continue
        value = _validate(p)
        current = digest([contexts[uid], complete[uid]])
        prior = saved.get(uid)
        default = prior["basis"] if prior and _identity(prior) == _identity(value) else current
        basis = value.setdefault("basis", default)
        if not isinstance(basis, str) or not re.fullmatch(r"[a-f0-9]{64}", basis):
            raise ValueError(f"{uid} 的整理者判断 basis 无效")
        selected = set(value["evidence"])
        cited = [n for n in p["observations"] if n["id"] in selected]
        sides = {n["stance"] for n in cited}
        omitted = [n for n in p["observations"] if n["stance"] in _SIDES and n["stance"] not in sides]
        warnings = ["依据已变"] if current != basis else []
        missing = {n["stance"] for n in omitted}
        warnings.extend(f"未列入{label}记录" for key, label in _SIDES.items() if key in missing)
        used = {n["source"] for n in cited}
        families = Counter(groups[source] for source in used if groups[source])
        if any(count > 1 for count in families.values()):
            warnings.append("引用含同源材料，请核对独立性")
        if len({citations[source] for source in used}) < len(used):
            warnings.append("引用的不同编号中有出处相同的材料，请回查版本和原文")
        result[uid] = {"value": value, "selected": selected, "omitted": [n["id"] for n in omitted],
                       "stale": current != basis, "current": current,
                       "recheck": current != basis or bool(omitted), "notice": "。".join(warnings)}
    return result
