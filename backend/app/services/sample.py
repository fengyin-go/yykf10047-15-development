"""样本登记领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.relabel import (
    STATUS_ISSUED,
    STATUS_SOURCE_CHANGED,
    relabel_service,
)
from app.store import store


class SampleService(BaseModuleService):
    MODULE = "sample"
    ENTITY = "样本"
    OPERATION_TERM = "样本确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["样本编号", "样本类型", "采集日期", "保存条件", "负责人", "附注"]
    REQUIRED_FIELDS = ["样本编号", "样本类型", "采集日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"样本确认": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def specimen_register(self, sample_no: str) -> dict[str, Any]:
        """样本页的更签登记：只列出本次更签实际已发出新签的标本。

        原样本下没有被选中、或选中后因来源变更未签发的标本，不出现在「已有新签」
        列表里；它们仍保留在全部标本里，便于对照。签发结果按实际核收的标本同步到
        样本交接清单。
        """
        orders = [
            row for row in relabel_service.list_orders()
            if str(row.get("来源样本")) == sample_no
        ]
        issued: list[dict[str, Any]] = []
        pending: list[dict[str, Any]] = []
        conflicts: list[dict[str, Any]] = []
        moved_out: list[dict[str, Any]] = []
        seen_labels: set[str] = set()
        for order in orders:
            for item in order.get("items", []):
                specimen = store.find("specimen", int(item.get("标本id") or 0))
                current_source = (specimen or {}).get("来源样本")
                row = {
                    "标本id": item.get("标本id"),
                    "标本编号": item.get("标本编号"),
                    "旧标签号": item.get("旧标签号"),
                    "新标签号": item.get("新标签号"),
                    "签发状态": item.get("签发状态"),
                    "签发说明": item.get("签发说明"),
                    "更签单号": order.get("更签单号"),
                    "当前来源样本": current_source,
                }
                if item.get("签发状态") == STATUS_ISSUED:
                    if item.get("新标签号") in seen_labels:
                        continue
                    seen_labels.add(str(item.get("新标签号")))
                    if current_source and current_source != sample_no:
                        row["签发说明"] = (
                            f"{row['签发说明']}；标本当前已归属{current_source}"
                        )
                        moved_out.append(row)
                    else:
                        issued.append(row)
                elif item.get("签发状态") == STATUS_SOURCE_CHANGED:
                    conflicts.append(row)
                else:
                    pending.append(row)
        all_specimens = [
            row for row in store.rows("specimen")
            if str(row.get("来源样本")) == sample_no
        ]
        latest = orders[-1] if orders else None
        return {
            "样本编号": sample_no,
            "更签单": self._order_summary(latest),
            "更签单列表": [self._order_summary(order) for order in orders],
            "已有新签": issued,
            "未签发": pending,
            "来源变更": conflicts,
            "已移出": moved_out,
            "全部标本": [
                {
                    "标本id": row.get("id"),
                    "标本编号": row.get("标本编号"),
                    "当前标签号": row.get("当前标签号"),
                    "新签标签": row.get("新签标签"),
                }
                for row in all_specimens
            ],
            "样本交接清单": relabel_service.list_handover(source_sample=sample_no),
        }

    def scan_label(self, label_no: str) -> dict[str, Any] | None:
        """样本员扫描旧标签：返回原标本和此次更签的实际结论。"""
        return relabel_service.lookup_label(label_no)

    def handover_entries(self, **filters: Any) -> list[dict[str, Any]]:
        return relabel_service.list_handover(**filters)

    def _order_summary(self, order: dict[str, Any] | None) -> dict[str, Any] | None:
        if order is None:
            return None
        return {
            "id": order.get("id"),
            "更签单号": order.get("更签单号"),
            "来源样本": order.get("来源样本"),
            "状态": order.get("状态"),
            "签发数": order.get("签发数", 0),
            "冲突数": order.get("冲突数", 0),
            "已发标签号": list(order.get("已发标签号") or []),
        }
