# @Time     : 2026/12/01 17:36
# @Author   : lyt_s
# @Email    : lyt_sy@sina.com
# @Project  : backend
# @File     : test_fixtures.py
# @Software : PyCharm

"""双夹具自检：证明 fixtures 包可用，且能抓住「单 WS 测试误判跨 WS」。"""

import pytest

from tests.fixtures import (
    WORKSPACE_A,
    WORKSPACE_B,
    assert_workspace_scoped,
    workspace_ids,
)


def test_workspace_fixtures_have_stable_distinct_ids() -> None:
    """A/B 的 workspace_id 固定且互不相同——单 WS 测试才有第二个 WS 可对照。"""
    assert WORKSPACE_A.workspace_id != WORKSPACE_B.workspace_id
    assert WORKSPACE_A.owner_user_id == WORKSPACE_B.owner_user_id


def test_workspace_ids_extracts_uuids() -> None:
    records = [
        {"workspace_id": WORKSPACE_A.workspace_id},
        {"workspace_id": WORKSPACE_B.workspace_id},
    ]
    assert workspace_ids(records) == {WORKSPACE_A.workspace_id, WORKSPACE_B.workspace_id}


def test_single_workspace_assertion_passes() -> None:
    """纯 A 数据对 A 断言应通过——隔离测试的正常路径。"""
    records: list[dict[str, object]] = [
        {"workspace_id": WORKSPACE_A.workspace_id, "title": "a1"},
        {"workspace_id": WORKSPACE_A.workspace_id, "title": "a2"},
    ]
    assert_workspace_scoped(records, WORKSPACE_A.workspace_id)


def test_assertion_rejects_cross_workspace_leak() -> None:
    """混入 B 数据后对 A 断言必须失败——这正是防止误判跨 WS 的机制。"""
    records: list[dict[str, object]] = [
        {"workspace_id": WORKSPACE_A.workspace_id, "title": "a1"},
        {"workspace_id": WORKSPACE_B.workspace_id, "title": "b1"},
    ]
    with pytest.raises(AssertionError, match="越界 workspace_id"):
        assert_workspace_scoped(records, WORKSPACE_A.workspace_id)


def test_assertion_rejects_unlabeled_record() -> None:
    """未打 workspace_id 的记录（None）也视为越界。"""
    records: list[dict[str, object]] = [{"title": "unlabeled"}]
    with pytest.raises(AssertionError, match="越界 workspace_id"):
        assert_workspace_scoped(records, WORKSPACE_A.workspace_id)
