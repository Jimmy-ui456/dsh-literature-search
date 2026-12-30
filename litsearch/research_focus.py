"""Optional local reading cues. Keep every original pending position, even with no hits."""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from .outputs import _write_csv
from .review_queue import _STEPS
from .synthesis_plan import _keyword_lookup
from .synthesis_sources import REVIEW_HOLDS, Catalog, Lead

_COLUMNS = ["来源组", "总表序号", "候选序号", "先核对风险", "原复核清单操作", "跨批提醒", "原阅读分组提醒", "提示问题",
            "有可查摘要", "题名"]
_SOURCES = ["来源组", "课题", "批次状态", "输入不完整", "总表 SHA256", "候选表 SHA256", "审阅文件 SHA256"]


def _priority(lead: Lead) -> int:
    if lead.caution or lead.step in REVIEW_HOLDS:
        return 0
    return 1 if lead.reading_check else 2


def _sources(catalog: Catalog):
    for run, info in enumerate(catalog.runs, 1):
        yield {"来源组": run, "课题": info["topic"], "批次状态": info["status"],
               "输入不完整": "是" if run in catalog.partial_runs else "否",
               "总表 SHA256": info["screened_sha256"], "候选表 SHA256": info["retained_sha256"],
               "审阅文件 SHA256": info["review_sha256"] or ""}


def write_focus(folder: Path, points: list[dict], catalog: Catalog) -> tuple[dict, dict]:
    """Match title and usable abstract separately. Neither text nor flags enter the study."""
    owners = defaultdict(list)
    counts = {}
    for point in points:
        if words := point.get("focus"):
            counts[point["id"]] = 0
            for word in words:
                owners[word].append(point["id"])
    order = {uid: index for index, uid in enumerate(counts)}
    lookup = _keyword_lookup(tuple(owners), len(catalog.leads))

    @lru_cache(maxsize=256)
    def hints(title: str, abstract: str) -> tuple[str, ...]:
        ids = {uid for hit in lookup(title, abstract) for uid in owners[hit]}
        return tuple(sorted(ids, key=order.get))

    summary = {"runs": len(catalog.runs), "partial_runs": sorted(catalog.partial_runs), "rows": len(catalog.leads),
               "holds": 0, "reading_checks": 0, "check_union": 0, "matched": 0,
               "multiple": 0, "no_abstract": 0, "by_point": counts}
    previews = defaultdict(list)

    def rows():
        # Keep source order within each priority. A missing term must not hide
        # a hold, an exclusion, a duplicate position or a row without an abstract.
        for priority in (0, 1, 2):
            for lead in catalog.leads:
                if _priority(lead) != priority:
                    continue
                matched = hints(lead.title, lead.abstract)
                summary["holds"] += priority == 0
                summary["reading_checks"] += bool(lead.reading_check)
                summary["check_union"] += priority < 2
                summary["matched"] += bool(matched)
                summary["multiple"] += len(matched) > 1
                available = bool(lead.abstract.strip())
                summary["no_abstract"] += not available
                row = {"来源组": lead.run, "总表序号": lead.number, "候选序号": lead.candidate or "",
                       "先核对风险": "是" if priority == 0 else "否", "原复核清单操作": _STEPS[lead.step][0],
                       "跨批提醒": lead.caution, "原阅读分组提醒": lead.reading_check, "提示问题": " ".join(matched),
                       "有可查摘要": "是" if available else "否", "题名": lead.title}
                for uid in matched:
                    counts[uid] += 1
                    if counts[uid] <= 3:
                        previews[uid].append(row)
                yield row

    _write_csv(folder / "focus_sources.csv", _sources(catalog), _SOURCES)
    _write_csv(folder / "focus.csv", rows(), _COLUMNS)
    return summary, dict(previews)
