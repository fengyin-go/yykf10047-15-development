"""更签接口：多选标本更签回执、批量签发/续签、旧标签溯源和样本交接清单。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.schemas import ActionResult, PageResult
from app.services import service_for
from app.services.relabel import relabel_service

router = APIRouter(prefix="/api", tags=["标本更签"])


class RelabelCreatePayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


class RelabelIssuePayload(BaseModel):
    specimen_ids: list[Any] | None = None
    # 模拟中断：处理到该下标后抛出异常，用于验证未签发标本恢复和标签保留。
    interrupt_after: int | None = None


class ScanPayload(BaseModel):
    label_no: str


def _specimen_service():
    service = service_for("specimen")
    if service is None:
        raise HTTPException(status_code=404, detail="标本制作模块未注册")
    return service


def _sample_service():
    service = service_for("sample")
    if service is None:
        raise HTTPException(status_code=404, detail="样本登记模块未注册")
    return service


# 注意：固定路径必须注册在 /{module}/... 之前，避免被通用动态路由抢先匹配。
@router.get("/specimen/relabel-orders", response_model=PageResult[dict])
def list_relabel_orders(
    source_sample: str | None = Query(default=None),
    status: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
) -> PageResult[dict]:
    rows = relabel_service.list_orders(
        source_sample=source_sample, status=status, keyword=keyword)
    return PageResult(items=rows, total=len(rows), page=1, size=max(len(rows), 0) + 1)


@router.get("/specimen/relabel-orders/{order_id}", response_model=dict)
def get_relabel_order(order_id: int) -> dict[str, Any]:
    order = relabel_service.get_order(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail=f"更签单 {order_id} 不存在")
    return order


@router.post("/specimen/relabel-orders", response_model=ActionResult)
def create_relabel_order(payload: RelabelCreatePayload) -> ActionResult:
    order, message = _specimen_service().create_relabel_order(payload.values)
    return ActionResult(ok=order is not None, message=message, entry=order)


@router.post("/specimen/relabel-orders/{order_id}/issue", response_model=ActionResult)
def issue_relabel_order(order_id: int, payload: RelabelIssuePayload) -> ActionResult:
    if payload.interrupt_after is not None:
        return _issue_with_simulated_interrupt(order_id, payload)
    order, message = _specimen_service().issue_relabel(
        order_id, payload.specimen_ids)
    return ActionResult(ok=order is not None, message=message, entry=order)


def _issue_with_simulated_interrupt(
    order_id: int, payload: RelabelIssuePayload
) -> ActionResult:
    """测试钩子：逐份签发到指定下标后中断，验证恢复与标签号保留。"""
    from app.store import store

    service = _specimen_service()
    order = relabel_service.get_order(order_id)
    if order is None:
        return ActionResult(ok=False, message=f"更签单 {order_id} 不存在")
    targets = relabel_service._target_items(order, payload.specimen_ids)
    keep = max(int(payload.interrupt_after or 0), 0)
    for item in targets[:keep]:
        service.issue_relabel(order_id, [item["标本id"]])
    # 模拟下一次签发进行到一半时中断：把下一个仍未签发的标本记为签发中，
    # 再由恢复流程把它退回待签发。
    next_specimen_id = targets[keep]["标本id"] if keep < len(targets) else None
    with store.edit_many("relabel"):
        fresh = relabel_service.get_order(order_id)
        if next_specimen_id is not None:
            item = relabel_service._item(fresh, next_specimen_id) if fresh else None
            if item is not None and item.get("签发状态") not in (
                "已签发", "来源变更",
            ):
                item["签发状态"] = "签发中"
                item["签发说明"] = "签发中断，待恢复"
                relabel_service._refresh(fresh)
    restored = relabel_service._restore_in_progress(order_id)
    result_order = relabel_service.get_order(order_id)
    issued = list(result_order.get("已发标签号", [])) if result_order else []
    return ActionResult(
        ok=False,
        message=(
            f"批量签发中断，已恢复{restored}份未签发标本，"
            f"已发出的标签{('、'.join(issued) or '无')}保留"
        ),
        entry=result_order,
    )


@router.post("/specimen/relabel-orders/{order_id}/resume", response_model=ActionResult)
def resume_relabel_order(order_id: int) -> ActionResult:
    order, message = _specimen_service().resume_relabel(order_id)
    return ActionResult(ok=order is not None, message=message, entry=order)


@router.get("/specimen/relabel-orders/{order_id}/labels", response_model=PageResult[dict])
def list_relabel_labels(order_id: int) -> PageResult[dict]:
    order = relabel_service.get_order(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail=f"更签单 {order_id} 不存在")
    rows = [
        row for row in relabel_service.list_labels()
        if row.get("更签单id") == order_id
    ]
    return PageResult(items=rows, total=len(rows), page=1, size=max(len(rows), 0) + 1)


@router.get("/specimen/labels/{label_no}", response_model=dict)
def lookup_label(label_no: str) -> dict[str, Any]:
    result = relabel_service.lookup_label(label_no)
    if result is None:
        raise HTTPException(status_code=404, detail=f"标签 {label_no} 不存在")
    return result


@router.post("/specimen/labels/scan", response_model=dict)
def scan_label(payload: ScanPayload) -> dict[str, Any]:
    result = _sample_service().scan_label(payload.label_no)
    if result is None:
        raise HTTPException(status_code=404, detail=f"标签 {payload.label_no} 不存在")
    return result


@router.get("/specimen/handover", response_model=PageResult[dict])
def list_handover(
    source_sample: str | None = Query(default=None),
) -> PageResult[dict]:
    rows = relabel_service.list_handover(source_sample=source_sample)
    return PageResult(items=rows, total=len(rows), page=1, size=max(len(rows), 0) + 1)


@router.get("/sample/{sample_no}/specimen-register", response_model=dict)
def sample_specimen_register(sample_no: str) -> dict[str, Any]:
    return _sample_service().specimen_register(sample_no)
