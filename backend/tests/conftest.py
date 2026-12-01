# @Time     : 2026/12/01 17:36
# @Author   : lyt_s
# @Email    : lyt_sy@sina.com
# @Project  : backend
# @File     : conftest.py
# @Software : PyCharm

"""全局 pytest 夹具：Workspace A/B 双身份 + 隔离断言，供所有隔离测试复用。"""

from collections.abc import Callable
from typing import Any
from uuid import UUID

import pytest

from tests.fixtures import (
    SINGLE_USER,
    WORKSPACE_A,
    WORKSPACE_B,
    SingleUser,
    WorkspaceFixture,
    assert_workspace_scoped,
)

type ScopedAssert = Callable[[Any, UUID | None], None]


@pytest.fixture
def single_user() -> SingleUser:
    """单用户阶段的唯一 owner。"""
    return SINGLE_USER


@pytest.fixture
def workspace_a() -> WorkspaceFixture:
    """Workspace A 身份。"""
    return WORKSPACE_A


@pytest.fixture
def workspace_b() -> WorkspaceFixture:
    """Workspace B 身份。"""
    return WORKSPACE_B


@pytest.fixture
def assert_scoped() -> ScopedAssert:
    """隔离断言：给定记录集与目标 WS，混入他 WS 数据即失败。"""
    return assert_workspace_scoped
