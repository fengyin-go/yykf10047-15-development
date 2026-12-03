"""标本制作领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.relabel import relabel_service


class SpecimenService(BaseModuleService):
    MODULE = "specimen"
    ENTITY = "标本制作"
    OPERATION_TERM = "标本确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["标本编号", "来源样本", "制作方法", "保存位置", "负责人", "附注"]
    REQUIRED_FIELDS = ["标本编号", "来源样本", "制作方法"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"标本确认": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    EXTRA_FIELDS = ["当前标签号", "新签标签", "旧标签号", "更签状态"]

    def _create_entry(self, values):
        """登记标本时保留标签字段；登记后失效的旧标签号也记入标签台账，供扫查。"""
        entry, missing = super()._create_entry(values)
        if entry is None:
            return entry, missing
        for field in self.EXTRA_FIELDS:
            if values.get(field):
                entry[field] = values.get(field)
        old_no = str(values.get("旧标签号") or "").strip()
        if old_no:
            entry.setdefault("当前标签号", old_no)
            relabel_service.register_initial_label(
                entry, old_no,
                issued_label=str(values.get("当前标签号") or "").strip(),
            )
        return entry, missing

    # ---- 多选批量更签：标本制作页发起，结果落到更签回执和样本交接清单 ----

    def relabel_orders(self, **filters: Any) -> list[dict[str, Any]]:
        return relabel_service.list_orders(**filters)

    def relabel_order(self, order_id: int) -> dict[str, Any] | None:
        return relabel_service.get_order(order_id)

    def create_relabel_order(
        self, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        return relabel_service.create_order(values)

    def issue_relabel(
        self, order_id: int, specimen_ids: list[Any] | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        return relabel_service.issue(order_id, specimen_ids)

    def resume_relabel(self, order_id: int) -> tuple[dict[str, Any] | None, str]:
        return relabel_service.resume(order_id)

    def lookup_label(self, label_no: str) -> dict[str, Any] | None:
        return relabel_service.lookup_label(label_no)

    def handover_entries(self, **filters: Any) -> list[dict[str, Any]]:
        return relabel_service.list_handover(**filters)

    def relabel_snapshot(self) -> dict[str, Any]:
        orders = relabel_service.list_orders()
        labels = relabel_service.list_labels()
        return {
            "module": "relabel",
            "entity": "更签单",
            "orders": len(orders),
            "issued": sum(int(order.get("签发数", 0)) for order in orders),
            "conflicts": sum(int(order.get("冲突数", 0)) for order in orders),
            "labels": len(labels),
            "handover": len(relabel_service.list_handover()),
        }
