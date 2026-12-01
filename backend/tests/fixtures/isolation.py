# @Time     : 2026/12/01 17:36
# @Author   : lyt_s
# @Email    : lyt_sy@sina.com
# @Project  : backend
# @File     : isolation.py
# @Software : PyCharm

"""Workspace 隔离断言工具（DBD V26.1106.8 §7 隔离验收清单）。

所有隔离测试的断言都应经由这里，防止「单 WS 测试通过但跨 WS 失效」。
记录以 Mapping 形式传入（dict 或 ORM 转 dict），只认 workspace_id 字段。
"""

from collections.abc import Iterable, Mapping
from typing import Any
from uuid import UUID


def workspace_ids(records: Iterable[Mapping[str, Any]]) -> set[UUID | None]:
    """抽取记录集合里出现过的全部 workspace_id（含 None，用于暴露未打标数据）。"""
    return {record.get("workspace_id") for record in records}


def assert_workspace_scoped(
    records: Iterable[Mapping[str, Any]],
    expected: UUID | None,
    *,
    label: str = "结果集",
) -> None:
    """断言结果集里所有记录的 workspace_id 都等于 expected。

    expected=None 用于校验 Personal 数据（workspace_id 必须为 NULL）。
    只要混入一个别的 WS（或该为 None 却带了 id / 反之）就抛 AssertionError，
    并列出越界的 id，让跨 WS 泄漏无法被单 WS 测试悄悄放过。
    """
    seen = workspace_ids(records)
    foreign = seen - {expected}
    if foreign:
        rendered = ", ".join(str(value) for value in sorted(foreign, key=str))
        raise AssertionError(
            f"{label} 含越界 workspace_id: {rendered}；期望 workspace_id={expected}"
        )
