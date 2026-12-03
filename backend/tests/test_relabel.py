"""标本批量更签：回执、断点续签、来源变更隔离和旧标签溯源。"""
import pytest

from app.services import SERVICES
from app.store import store


@pytest.fixture()
def sample_with_three_specimens():
    sample_no = "SAMP-0001"
    ids = [9001, 9002, 9003]
    original_sources = {
        row["id"]: row.get("来源样本") for row in store.rows("specimen")
    }
    # 每个用例从干净更签数据开始，避免标签号与更签单号跨用例串扰。
    with store.edit_many("specimen", "sample", "relabel", "label", "handover") as records:
        records["relabel"][:] = []
        records["label"][:] = []
        records["handover"][:] = []
        records["specimen"][:] = [
            row for row in records["specimen"] if row["id"] not in ids
        ]
        for index, specimen_id in enumerate(ids):
            records["specimen"].append({
                "id": specimen_id,
                "标本编号": f"SPEC-CASE-{index + 1}",
                "来源样本": sample_no,
                "制作方法": "石蜡切片",
                "保存位置": "标本柜A",
                "负责人": "制作员",
                "附注": "",
                "status": "已确认",
                "pending": False,
                "abnormal": False,
            })
        for row in records["specimen"]:
            if row["id"] not in ids and row.get("来源样本") == sample_no:
                row["来源样本"] = "OTHER-SAMPLE"
    yield sample_no, ids
    with store.edit_many("specimen", "sample", "relabel", "label", "handover") as records:
        records["relabel"][:] = []
        records["label"][:] = []
        records["handover"][:] = []
        records["specimen"][:] = [
            row for row in records["specimen"] if row["id"] not in ids
        ]
        for row in records["specimen"]:
            if row["id"] in original_sources:
                row["来源样本"] = original_sources[row["id"]]


def _create(sample_no, ids, old_labels=None):
    svc = SERVICES["specimen"]
    order, message = svc.create_relabel_order({
        "来源样本": sample_no,
        "items": ids,
        "旧标签号": old_labels or {},
        "申请人": "样本员",
    })
    assert order is not None, message
    return order


def test_batch_relabel_issues_only_selected(sample_with_three_specimens):
    sample_no, ids = sample_with_three_specimens
    order = _create(sample_no, ids[:2], {str(ids[0]): "OLD-9001", str(ids[1]): "OLD-9002"})
    svc = SERVICES["specimen"]
    issued, message = svc.issue_relabel(order["id"], None)
    assert issued is not None, message
    assert issued["签发数"] == 2
    assert issued["状态"] == "已完成"
    assert len(issued["已发标签号"]) == 2

    register = SERVICES["sample"].specimen_register(sample_no)
    shown = {item["标本id"] for item in register["已有新签"]}
    assert shown == set(ids[:2]), "样本页只显示本次更签实际已发新签的标本"
    assert ids[2] not in shown
    # 签发结果同步到样本交接清单，与实际核收的标本一一对应
    handover_ids = {
        row["标本id"] for row in register["样本交接清单"]
        if row["更签单id"] == order["id"]
    }
    assert handover_ids == set(ids[:2])


def test_label_points_to_actual_source_sample(sample_with_three_specimens):
    sample_no, ids = sample_with_three_specimens
    order = _create(sample_no, ids[:2])
    svc = SERVICES["specimen"]
    issued, _ = svc.issue_relabel(order["id"], None)
    labels = [
        row for row in store.rows("label")
        if row.get("更签单id") == order["id"] and row["类型"] == "新签"
    ]
    assert len(labels) == 2
    for label in labels:
        specimen = store.find("specimen", label["标本id"])
        assert label["来源样本"] == specimen["来源样本"] == sample_no


def test_resume_keeps_issued_labels_and_never_reissues(sample_with_three_specimens):
    sample_no, ids = sample_with_three_specimens
    order = _create(sample_no, ids)
    svc = SERVICES["specimen"]
    partial, _ = svc.issue_relabel(order["id"], ids[:2])
    first_labels = list(partial["已发标签号"])
    assert len(first_labels) == 2

    # 中断：第三份被卡在“签发中”，恢复后继续原更签单
    with store.edit_many("relabel") as records:
        fresh = next(r for r in records["relabel"] if r["id"] == order["id"])
        third = next(i for i in fresh["items"] if i["标本id"] == ids[2])
        third["签发状态"] = "签发中"

    resumed, message = svc.resume_relabel(order["id"])
    assert resumed is not None, message
    assert first_labels == resumed["已发标签号"][:2], "原成功标签号保留且顺序不变"
    assert len(resumed["已发标签号"]) == 3
    all_new = [
        row["标签号"] for row in store.rows("label")
        if row.get("更签单id") == order["id"] and row["类型"] == "新签"
    ]
    assert len(all_new) == 3
    assert not (set(first_labels) & set(all_new[2:])), "已发标签号不会再次签发"


def test_ownership_change_is_not_attached_to_original_sample(sample_with_three_specimens):
    sample_no, ids = sample_with_three_specimens
    order = _create(sample_no, ids, {str(ids[2]): "OLD-9003"})
    svc = SERVICES["specimen"]

    # 更签提交进行到第三份前，另一位经办人把它改归属到别的样本
    with store.edit_many("specimen") as records:
        third = next(r for r in records["specimen"] if r["id"] == ids[2])
        third["来源样本"] = "MOVED-SAMPLE"

    issued, message = svc.issue_relabel(order["id"], None)
    assert issued is not None, message
    third_item = next(i for i in issued["items"] if i["标本id"] == ids[2])
    assert third_item["签发状态"] == "来源变更"
    assert third_item["新标签号"] is None
    assert issued["冲突数"] == 1

    specimen = store.find("specimen", ids[2])
    assert specimen["来源样本"] == "MOVED-SAMPLE"
    assert "新签标签" not in specimen or specimen.get("新签标签") is None

    # 改归属后建立的更签单也不会把它挂回原样本
    resubmitted = _create(sample_no, [ids[2]])
    assert resubmitted["items"][0]["签发状态"] == "来源变更"
    assert resubmitted["items"][0]["新标签号"] is None

    # 原样本的登记页不把这份标本列为已有新签，交接清单也没有它
    register = SERVICES["sample"].specimen_register(sample_no)
    assert ids[2] not in {item["标本id"] for item in register["已有新签"]}
    assert ids[2] not in {
        item["标本id"] for item in register["样本交接清单"]
    }


def test_issue_is_not_affected_by_later_ownership_change(sample_with_three_specimens):
    """签发时按实际来源样本出签；签发之后标本再改归属，已发标签仍指原签发来源。"""
    sample_no, ids = sample_with_three_specimens
    order = _create(sample_no, ids)
    svc = SERVICES["specimen"]
    issued, _ = svc.issue_relabel(order["id"], None)
    assert issued is not None
    with store.edit_many("specimen") as records:
        third = next(r for r in records["specimen"] if r["id"] == ids[2])
        third["来源样本"] = "LATER-SAMPLE"
    register = SERVICES["sample"].specimen_register(sample_no)
    moved = [item for item in register["已移出"] if item["标本id"] == ids[2]]
    assert moved, "签发后改归属的标本应标注已移出，而非混在原有新签里"
    label = next(
        row for row in store.rows("label")
        if row.get("标本id") == ids[2] and row["类型"] == "新签"
    )
    assert label["来源样本"] == sample_no


def test_old_label_lookup_returns_original_specimen_and_conclusion(
    sample_with_three_specimens,
):
    sample_no, ids = sample_with_three_specimens
    old = {str(ids[0]): "OLD-SCAN-1", str(ids[1]): "OLD-SCAN-2"}
    order = _create(sample_no, ids[:2], old)
    svc = SERVICES["specimen"]
    issued, _ = svc.issue_relabel(order["id"], None)
    new_label = next(
        item["新标签号"] for item in issued["items"] if item["标本id"] == ids[0]
    )

    result = SERVICES["sample"].scan_label("OLD-SCAN-1")
    assert result is not None
    assert result["原标本"]["标本编号"] == "SPEC-CASE-1"
    assert result["原标本"]["id"] == ids[0]
    assert result["原样本"] == sample_no
    assert result["新签引用"]["标签号"] == new_label
    assert result["新签引用"]["来源样本"] == sample_no
    assert result["更签单"]["更签单号"] == order["更签单号"]
    assert result["结论"] == f"已更签为新标签{new_label}"


def test_unknown_specimen_rejected(sample_with_three_specimens):
    sample_no, _ = sample_with_three_specimens
    svc = SERVICES["specimen"]
    order, message = svc.create_relabel_order({
        "来源样本": sample_no, "items": [424242],
    })
    assert order is None
    assert "不存在" in message
