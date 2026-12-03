"""标本更签领域服务：多选标本批量换签、断点续签和旧标签溯源。

一次更签申请对应一张「更签单」。更签单保存原样本、被选中的标本和每份标本的
签发状态；每签发一份标本生成一条新标签和一条样本交接清单记录，并把该标本原来
的标签标记为已换签。签发以标本“当前”的来源样本为准：如果签发提交与标本改归属
同时发生，来源已变更的标本不会被挂回原样本，而是记为来源变更。

批量签发按标本逐份提交：中断时已经发出的标签号留在更签单里，未签发的标本保持
待签发（或从签发中恢复），继续原单时不会重复签发同一个标签号。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable

from app.store import store

SPECIMEN = "specimen"
RELABEL = "relabel"
LABEL = "label"
HANDOVER = "handover"

STATUS_PENDING = "待签发"
STATUS_IN_PROGRESS = "签发中"
STATUS_ISSUED = "已签发"
STATUS_SOURCE_CHANGED = "来源变更"

ORDER_PENDING = "待签发"
ORDER_PARTIAL = "部分签发"
ORDER_DONE = "已完成"

OLD_LABEL = "旧签"
NEW_LABEL = "新签"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _next_id(rows: Iterable[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def _dedupe(values: list[Any]) -> list[Any]:
    seen: set[str] = set()
    result: list[Any] = []
    for value in values:
        key = str(value)
        if key not in seen:
            seen.add(key)
            result.append(value)
    return result


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class RelabelService:
    """多选标本更签的业务实现，跨标本、更签单、标签和交接清单原子提交。"""

    MODULE = RELABEL
    ENTITY = "更签单"

    # ---------------------------------------------------------------- 查询

    def list_orders(
        self,
        *,
        source_sample: str | None = None,
        status: str | None = None,
        keyword: str | None = None,
    ) -> list[dict[str, Any]]:
        rows = list(store.rows(RELABEL))
        if source_sample:
            rows = [r for r in rows if source_sample.casefold() in str(r.get("来源样本", "")).casefold()]
        if status:
            rows = [r for r in rows if r.get("状态") == status]
        if keyword:
            rows = [
                r for r in rows
                if keyword.casefold() in str(r.get("更签单号", "")).casefold()
                or keyword.casefold() in str(r.get("来源样本", "")).casefold()
            ]
        return rows

    def get_order(self, order_id: int) -> dict[str, Any] | None:
        return store.find(RELABEL, order_id)

    def find_order_by_no(self, order_no: str) -> dict[str, Any] | None:
        return next(
            (row for row in store.rows(RELABEL) if row.get("更签单号") == order_no),
            None,
        )

    def order_for_sample(self, sample_no: str) -> dict[str, Any] | None:
        """返回该样本最近一张更签单（样本页据此显示本次已有新签）。"""
        orders = [
            row for row in store.rows(RELABEL)
            if str(row.get("来源样本")) == sample_no
        ]
        return orders[-1] if orders else None

    def list_labels(self) -> list[dict[str, Any]]:
        return list(store.rows(LABEL))

    def list_handover(self, *, source_sample: str | None = None) -> list[dict[str, Any]]:
        rows = list(store.rows(HANDOVER))
        if source_sample:
            rows = [r for r in rows if r.get("来源样本") == source_sample]
        return rows

    def lookup_label(self, label_no: str) -> dict[str, Any] | None:
        """按标签号（尤其是旧标签号）返回原标本和本次更签的实际结论。"""
        label = next(
            (row for row in store.rows(LABEL) if row.get("标签号") == label_no),
            None,
        )
        if label is None:
            return None
        specimen = store.find(SPECIMEN, int(label.get("标本id") or 0))
        order = store.find(RELABEL, int(label.get("更签单id") or 0))
        new_label = None
        if order is not None:
            new_label = next(
                (
                    row for row in store.rows(LABEL)
                    if row.get("类型") == NEW_LABEL
                    and row.get("更签单id") == order.get("id")
                    and row.get("标本id") == label.get("标本id")
                ),
                None,
            )
        if new_label is None:
            # 登记时一并登记的失效旧签，或跨单追溯：按旧标签号找最近一次的新签。
            new_label = next(
                (
                    row for row in reversed(store.rows(LABEL))
                    if row.get("类型") == NEW_LABEL
                    and row.get("旧标签号") == label.get("标签号")
                    and row.get("标本id") == label.get("标本id")
                ),
                None,
            )
        item = None
        if order is not None:
            item = next(
                (i for i in order.get("items", []) if i.get("标本id") == label.get("标本id")),
                None,
            )
        # 旧标签只在签发时引用一次；标本在签发后再次改归属，扫旧签仍应看到
        # 那次更签的实际结论，而不是被后来的归属覆盖。仅当旧签尚未换签、且标本
        # 归属与更签单来源不一致时，才提示当前归属。
        current_source = specimen.get("来源样本") if specimen else None
        actual_conclusion = label.get("结论")
        if (
            new_label is None
            and current_source
            and order is not None
            and current_source != order.get("来源样本")
        ):
            actual_conclusion = (
                f"标本已归属{current_source}，未按原样本{order.get('来源样本')}签发"
            )
        return {
            "标签号": label.get("标签号"),
            "类型": label.get("类型"),
            "状态": label.get("状态"),
            "结论": actual_conclusion,
            "原标本": {
                "id": label.get("标本id"),
                "标本编号": label.get("标本编号"),
                "来源样本": label.get("来源样本"),
            },
            "原标本id": label.get("标本id"),
            "标本编号": label.get("标本编号"),
            "来源样本": label.get("来源样本"),
            "原样本": label.get("来源样本"),
            "旧标签号": label.get("旧标签号") or label.get("标签号"),
            "新标签号": label.get("新标签号") or (new_label or {}).get("标签号"),
            "新签引用": (
                {
                    "标签号": new_label.get("标签号"),
                    "来源样本": new_label.get("来源样本"),
                    "签发时间": new_label.get("签发时间"),
                }
                if new_label else None
            ),
            "当前来源样本": current_source,
            "签发状态": item.get("签发状态") if item else None,
            "更签单": (
                {
                    "id": order.get("id"),
                    "更签单号": order.get("更签单号"),
                    "来源样本": order.get("来源样本"),
                    "状态": order.get("状态"),
                    "结论": item.get("签发说明") if item else "",
                }
                if order else None
            ),
        }

    def register_initial_label(
        self,
        specimen: dict[str, Any],
        old_no: str,
        issued_label: str = "",
    ) -> dict[str, Any]:
        """登记标本时把它原来失效的标签号记入台账，样本员扫旧签时可回查原标本。"""
        with store.edit_many(LABEL):
            labels = store.rows(LABEL)
            old_no = self._unique_old_label(labels, old_no, int(specimen["id"]))
            row = self._upsert_old_label(
                labels, old_no, specimen, "", 0,
            )
            if issued_label:
                row["状态"] = "已换签"
                row["结论"] = f"已更签为新标签{issued_label}"
                row["新标签号"] = issued_label
                if not any(
                    r.get("标签号") == issued_label for r in labels
                ):
                    labels.append({
                        "id": _next_id(labels),
                        "标签号": issued_label,
                        "类型": NEW_LABEL,
                        "状态": "有效",
                        "结论": f"登记时已按来源样本{specimen.get('来源样本')}签发",
                        "标本id": specimen.get("id"),
                        "标本编号": specimen.get("标本编号"),
                        "来源样本": specimen.get("来源样本"),
                        "旧标签号": old_no,
                        "新标签号": issued_label,
                        "更签单id": 0,
                        "更签单号": "",
                        "签发时间": _now(),
                    })
            return row

    # ------------------------------------------------------------ 新建更签单

    def create_order(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        selections = self._selection_list(values)
        if not selections:
            return None, "请选择需要更签的标本"
        with store.edit_many(SPECIMEN, RELABEL, LABEL):
            specimens = store.rows(SPECIMEN)
            resolved: list[dict[str, Any]] = []
            unknown: list[str] = []
            for selection in selections:
                specimen = self._resolve_specimen(selection, specimens)
                if specimen is None:
                    unknown.append(str(selection))
                elif specimen["id"] not in [s["id"] for s in resolved]:
                    resolved.append(specimen)
            if unknown:
                return None, f"标本不存在：{'、'.join(unknown)}"
            if not resolved:
                return None, "未找到可选标本"
            source_sample = str(
                values.get("来源样本") or values.get("source_sample") or ""
            ).strip()
            if not source_sample:
                source_sample = str(resolved[0].get("来源样本") or "")
            if not source_sample:
                return None, "缺少来源样本，无法建立更签单"

            orders = store.rows(RELABEL)
            order_id = _next_id(orders)
            order_no = str(values.get("更签单号") or values.get("order_no") or "").strip()
            if not order_no:
                order_no = f"RLB-{order_id:04d}"
            while any(row.get("更签单号") == order_no for row in orders):
                order_id += 1
                order_no = f"RLB-{order_id:04d}"

            labels = store.rows(LABEL)
            old_numbers = self._old_label_map(values)
            items: list[dict[str, Any]] = []
            for index, specimen in enumerate(resolved):
                old_no = (
                    old_numbers.get(str(specimen["id"]))
                    or old_numbers.get(str(specimen.get("标本编号")))
                    or str(specimen.get("当前标签号") or specimen.get("新签标签") or "").strip()
                )
                if not old_no:
                    old_no = f"OLD-{order_no}-{index + 1:02d}"
                old_no = self._unique_old_label(labels, old_no, specimen["id"])
                self._upsert_old_label(labels, old_no, specimen, order_no, order_id)
                actual_source = str(specimen.get("来源样本") or "")
                if actual_source != source_sample:
                    # 标本已归属别的样本：仍记入本单，但直接标为来源变更，绝不挂回原样本。
                    conclusion = (
                        f"标本已归属{actual_source}，未按原样本{source_sample}签发"
                    )
                    item = {
                        "标本id": specimen["id"],
                        "标本编号": specimen.get("标本编号"),
                        "旧标签号": old_no,
                        "新标签号": None,
                        "签发状态": STATUS_SOURCE_CHANGED,
                        "签发说明": conclusion,
                        "签发时间": None,
                    }
                    self._label_row(labels, old_no).update({
                        "状态": "未换签",
                        "结论": conclusion,
                        "新标签号": None,
                    })
                else:
                    item = {
                        "标本id": specimen["id"],
                        "标本编号": specimen.get("标本编号"),
                        "旧标签号": old_no,
                        "新标签号": None,
                        "签发状态": STATUS_PENDING,
                        "签发说明": "等待更签",
                        "签发时间": None,
                    }
                items.append(item)
            order = {
                "id": order_id,
                "更签单号": order_no,
                "来源样本": source_sample,
                "申请人": values.get("申请人") or values.get("operator") or "",
                "附注": values.get("附注") or values.get("remark") or "",
                "items": items,
                "签发数": 0,
                "冲突数": 0,
                "已发标签号": [],
                "签发记录": [],
                "签发结果": None,
                "状态": ORDER_PENDING,
                "pending": True,
                "abnormal": False,
                "创建时间": _now(),
                "更新时间": _now(),
            }
            self._refresh(order)
            orders.append(order)
            if order["冲突数"]:
                return order, (
                    f"更签单{order_no}已建立，待签发{len(items) - order['冲突数']}份标本，"
                    f"{order['冲突数']}份因来源变更不签发"
                )
            return order, f"更签单{order_no}已建立，待签发{len(items)}份标本"

    # --------------------------------------------------------------- 批量签发

    def issue(
        self,
        order_id: int,
        specimen_ids: list[Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        order = self.get_order(order_id)
        if order is None:
            return None, f"更签单 {order_id} 不存在"
        targets = self._target_items(order, specimen_ids)
        if not targets:
            return order, "没有需要签发的标本"
        result: dict[str, Any] = {
            "更签单号": order.get("更签单号"),
            "签发": [],
            "跳过": [],
            "来源变更": [],
            "未签发": [],
        }
        issued_labels: list[str] = []
        conflicts: list[str] = []
        skipped: list[str] = []

        try:
            for item in targets:
                specimen_id = item["标本id"]
                # 第一步：把该标本标记为签发中（单独提交）。
                with store.edit_many(RELABEL):
                    fresh = store.find(RELABEL, order_id)
                    current = self._item(fresh, specimen_id)
                    if current is None:
                        continue
                    if current.get("签发状态") == STATUS_ISSUED:
                        skipped.append(current.get("标本编号"))
                        continue
                    if current.get("签发状态") == STATUS_SOURCE_CHANGED:
                        conflicts.append(current.get("标本编号"))
                        continue
                    current["签发状态"] = STATUS_IN_PROGRESS
                    current["签发说明"] = "签发中，中断后可恢复"
                    self._refresh(fresh)

                # 第二步：以标本当前来源样本为准签发并落库。
                with store.edit_many(SPECIMEN, RELABEL, LABEL, HANDOVER) as records:
                    fresh = self._find(records[RELABEL], order_id)
                    current = self._item(fresh, specimen_id)
                    if current is None:
                        continue
                    if current.get("签发状态") == STATUS_ISSUED:
                        skipped.append(current.get("标本编号"))
                        continue
                    specimen = self._find(records[SPECIMEN], specimen_id)
                    actual_source = str((specimen or {}).get("来源样本") or "")
                    if specimen is None or actual_source != fresh.get("来源样本"):
                        self._mark_source_changed(
                            fresh, current, records[LABEL],
                            actual_source or "（标本不存在）",
                        )
                        conflicts.append(current.get("标本编号"))
                        continue
                    new_no = self._issue_one(
                        fresh, current, specimen, records[LABEL], records[HANDOVER],
                    )
                    issued_labels.append(new_no)
                    result["签发"].append({
                        "标本id": specimen_id,
                        "标本编号": current.get("标本编号"),
                        "标签号": new_no,
                        "来源样本": actual_source,
                    })
        except Exception as error:  # 中断：恢复未签发标本，已发标签保留
            restored = self._restore_in_progress(order_id)
            order = self.get_order(order_id)
            if order is not None:
                order["签发结果"] = result
            return order, (
                f"批量签发中断（{error}），已恢复{restored}份未签发标本，"
                f"已发出的标签{('、'.join(issued_labels) or '无')}保留"
            )

        result["跳过"] = skipped
        result["来源变更"] = conflicts
        order = self.get_order(order_id)
        if order is not None:
            pending = [
                item["标本编号"] for item in order.get("items", [])
                if item.get("签发状态") in (STATUS_PENDING, STATUS_IN_PROGRESS)
            ]
            result["未签发"] = pending
            order["签发结果"] = result
        message = (
            f"更签单{order.get('更签单号') if order else ''}签发完成："
            f"新签{len(issued_labels)}份"
        )
        if issued_labels:
            message += f"（{'、'.join(issued_labels)}）"
        if conflicts:
            message += f"；{len(conflicts)}份来源已变更未签发"
        if skipped:
            message += f"；{len(skipped)}份此前已签发未重复签发"
        if order is not None:
            remaining = [
                item for item in order.get("items", [])
                if item.get("签发状态") in (STATUS_PENDING, STATUS_IN_PROGRESS)
            ]
            if remaining:
                message += f"；仍待签发{len(remaining)}份"
        return order, message

    def resume(self, order_id: int) -> tuple[dict[str, Any] | None, str]:
        """中断后恢复未签发标本，并继续原更签单，不重复使用已发出的标签号。"""
        order = self.get_order(order_id)
        if order is None:
            return None, f"更签单 {order_id} 不存在"
        restored = self._restore_in_progress(order_id)
        order, message = self.issue(order_id, None)
        if order is None:
            return None, message
        return order, f"已恢复{restored}份中断的未签发标本；{message}"

    # --------------------------------------------------------------- 辅助方法

    def _selection_list(self, values: dict[str, Any]) -> list[Any]:
        raw = (
            values.get("items")
            or values.get("标本ids")
            or values.get("specimen_ids")
            or values.get("标本id")
            or values.get("specimens")
            or values.get("标本编号")
            or []
        )
        if isinstance(raw, (str, int, dict)):
            raw = [raw]
        return _dedupe(list(raw))

    def _old_label_map(self, values: dict[str, Any]) -> dict[str, str]:
        mapping: dict[str, str] = {}
        old = values.get("旧标签号") or values.get("old_labels") or {}
        if isinstance(old, dict):
            for key, value in old.items():
                if value:
                    mapping[str(key)] = str(value)
        items = values.get("items")
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict):
                    old_no = item.get("旧标签号") or item.get("old_label")
                    if old_no:
                        identifier = item.get("标本id", item.get("id"))
                        mapping[str(identifier)] = str(old_no)
                        if item.get("标本编号"):
                            mapping[str(item["标本编号"])] = str(old_no)
        return mapping

    def _resolve_specimen(
        self, selection: Any, specimens: list[dict[str, Any]]
    ) -> dict[str, Any] | None:
        identifiers: list[Any] = []
        if isinstance(selection, dict):
            identifiers = [
                selection.get("标本id"), selection.get("id"),
                selection.get("标本编号"),
            ]
        else:
            identifiers = [selection]
        for identifier in identifiers:
            if identifier in (None, ""):
                continue
            numeric = _as_int(identifier)
            if numeric is not None:
                found = next((s for s in specimens if s.get("id") == numeric), None)
                if found:
                    return found
            found = next(
                (s for s in specimens if str(s.get("标本编号")) == str(identifier)),
                None,
            )
            if found:
                return found
        return None

    def _label_row(self, labels: list[dict[str, Any]], label_no: str) -> dict[str, Any]:
        return next(row for row in labels if row.get("标签号") == label_no)

    def _unique_old_label(
        self, labels: list[dict[str, Any]], candidate: str, specimen_id: int
    ) -> str:
        holder = next(
            (row for row in labels if row.get("标签号") == candidate), None
        )
        if holder is not None and holder.get("标本id") == specimen_id:
            return candidate
        suffix = 1
        base = candidate
        while any(row.get("标签号") == candidate for row in labels):
            suffix += 1
            candidate = f"{base}-{suffix}"
        return candidate

    def _upsert_old_label(
        self,
        labels: list[dict[str, Any]],
        label_no: str,
        specimen: dict[str, Any],
        order_no: str,
        order_id: int,
    ) -> dict[str, Any]:
        row = next((r for r in labels if r.get("标签号") == label_no), None)
        if row is not None and row.get("标本id") == specimen.get("id"):
            row.update({
                "类型": OLD_LABEL,
                "状态": "待换签",
                "结论": "待本次更签签发",
                "更签单id": order_id,
                "更签单号": order_no,
                "新标签号": None,
            })
            return row
        row = {
            "id": _next_id(labels),
            "标签号": label_no,
            "类型": OLD_LABEL,
            "状态": "待换签",
            "结论": "待本次更签签发",
            "标本id": specimen.get("id"),
            "标本编号": specimen.get("标本编号"),
            "来源样本": specimen.get("来源样本"),
            "旧标签号": label_no,
            "新标签号": None,
            "更签单id": order_id,
            "更签单号": order_no,
            "签发时间": None,
        }
        labels.append(row)
        return row

    def _target_items(
        self, order: dict[str, Any], specimen_ids: list[Any] | None
    ) -> list[dict[str, Any]]:
        items = list(order.get("items", []))
        if not specimen_ids:
            return [
                item for item in items
                if item.get("签发状态") in (STATUS_PENDING, STATUS_IN_PROGRESS)
            ]
        wanted: set[Any] = set()
        for value in specimen_ids:
            if isinstance(value, dict):
                wanted.add(value.get("标本id", value.get("id")))
                wanted.add(value.get("标本编号"))
            else:
                numeric = _as_int(value)
                wanted.add(numeric if numeric is not None else value)
        return [
            item for item in items
            if item.get("标本id") in wanted or item.get("标本编号") in wanted
        ]

    def _item(self, order: dict[str, Any] | None, specimen_id: int) -> dict[str, Any] | None:
        if order is None:
            return None
        return next(
            (item for item in order.get("items", []) if item.get("标本id") == specimen_id),
            None,
        )

    def _find(self, rows: list[dict[str, Any]], entry_id: int) -> dict[str, Any] | None:
        return next((row for row in rows if row.get("id") == entry_id), None)

    def _issue_one(
        self,
        order: dict[str, Any],
        item: dict[str, Any],
        specimen: dict[str, Any],
        labels: list[dict[str, Any]],
        handover: list[dict[str, Any]],
    ) -> str:
        new_no = self._allocate_label_no(labels)
        old_no = str(item.get("旧标签号") or "")
        now = _now()
        label = {
            "id": _next_id(labels),
            "标签号": new_no,
            "类型": NEW_LABEL,
            "状态": "有效",
            "结论": f"已按实际来源样本{specimen.get('来源样本')}签发",
            "标本id": specimen.get("id"),
            "标本编号": specimen.get("标本编号"),
            "来源样本": specimen.get("来源样本"),
            "旧标签号": old_no,
            "新标签号": new_no,
            "更签单id": order.get("id"),
            "更签单号": order.get("更签单号"),
            "签发时间": now,
        }
        labels.append(label)

        old_label = next(
            (row for row in labels if row.get("标签号") == old_no), None
        )
        if old_label is not None:
            old_label.update({
                "状态": "已换签",
                "结论": f"已更签为新标签{new_no}",
                "新标签号": new_no,
                "更签单id": order.get("id"),
                "更签单号": order.get("更签单号"),
            })

        item["新标签号"] = new_no
        item["签发状态"] = STATUS_ISSUED
        item["签发说明"] = f"已按实际来源样本{specimen.get('来源样本')}签发"
        item["签发时间"] = now
        specimen["当前标签号"] = new_no
        specimen["新签标签"] = new_no
        specimen["更签状态"] = STATUS_ISSUED

        handover_row = {
            "id": _next_id(handover),
            "交接单号": f"HND-{_next_id(handover):04d}",
            "来源样本": specimen.get("来源样本"),
            "标本id": specimen.get("id"),
            "标本编号": specimen.get("标本编号"),
            "标签号": new_no,
            "旧标签号": old_no,
            "更签单id": order.get("id"),
            "更签单号": order.get("更签单号"),
            "状态": "待核收",
            "核收时间": None,
            "附注": "",
        }
        handover.append(handover_row)

        order.setdefault("已发标签号", []).append(new_no)
        order.setdefault("签发记录", []).append({
            "标本id": specimen.get("id"),
            "标本编号": specimen.get("标本编号"),
            "旧标签号": old_no,
            "新标签号": new_no,
            "来源样本": specimen.get("来源样本"),
            "签发时间": now,
            "结论": STATUS_ISSUED,
        })
        order["更新时间"] = now
        self._refresh(order)
        return new_no

    def _mark_source_changed(
        self,
        order: dict[str, Any],
        item: dict[str, Any],
        labels: list[dict[str, Any]],
        actual_source: str,
    ) -> None:
        old_no = str(item.get("旧标签号") or "")
        conclusion = (
            f"标本已归属{actual_source}，未按原样本{order.get('来源样本')}签发"
        )
        item["签发状态"] = STATUS_SOURCE_CHANGED
        item["签发说明"] = conclusion
        item["签发时间"] = _now()
        old_label = next(
            (row for row in labels if row.get("标签号") == old_no), None
        )
        if old_label is not None:
            old_label.update({
                "状态": "未换签",
                "结论": conclusion,
                "新标签号": None,
            })
        order.setdefault("签发记录", []).append({
            "标本id": item.get("标本id"),
            "标本编号": item.get("标本编号"),
            "旧标签号": old_no,
            "新标签号": None,
            "来源样本": actual_source,
            "签发时间": item["签发时间"],
            "结论": conclusion,
        })
        order["更新时间"] = item["签发时间"]
        self._refresh(order)

    def _allocate_label_no(self, labels: list[dict[str, Any]]) -> str:
        used = {str(row.get("标签号")) for row in labels}
        number = _next_id(labels)
        candidate = f"LBL-{number:04d}"
        while candidate in used:
            number += 1
            candidate = f"LBL-{number:04d}"
        return candidate

    def _refresh(self, order: dict[str, Any]) -> None:
        items = order.get("items", [])
        issued = sum(1 for item in items if item.get("签发状态") == STATUS_ISSUED)
        changed = sum(1 for item in items if item.get("签发状态") == STATUS_SOURCE_CHANGED)
        pending = sum(
            1 for item in items
            if item.get("签发状态") in (STATUS_PENDING, STATUS_IN_PROGRESS)
        )
        order["签发数"] = issued
        order["冲突数"] = changed
        if pending:
            order["状态"] = ORDER_PARTIAL if issued else ORDER_PENDING
        else:
            order["状态"] = ORDER_DONE if items else ORDER_PENDING
        order["pending"] = bool(pending)
        order["abnormal"] = bool(changed)
        order["更新时间"] = _now()

    def _restore_in_progress(self, order_id: int) -> int:
        restored = 0
        with store.edit_many(RELABEL):
            order = store.find(RELABEL, order_id)
            if order is None:
                return 0
            for item in order.get("items", []):
                if item.get("签发状态") == STATUS_IN_PROGRESS:
                    item["签发状态"] = STATUS_PENDING
                    item["签发说明"] = "中断后已恢复，等待重新签发"
                    restored += 1
            self._refresh(order)
        return restored


relabel_service = RelabelService()
