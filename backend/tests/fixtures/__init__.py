# @Time     : 2026/12/01 17:36
# @Author   : lyt_s
# @Email    : lyt_sy@sina.com
# @Project  : backend
# @File     : __init__.py
# @Software : PyCharm

"""隔离测试夹具的公共出口：所有测试从这里导入 Workspace A/B 与断言工具。"""

from tests.fixtures.isolation import assert_workspace_scoped, workspace_ids
from tests.fixtures.workspaces import (
    ALL_WORKSPACES,
    SINGLE_USER,
    WORKSPACE_A,
    WORKSPACE_B,
    SingleUser,
    WorkspaceFixture,
)

__all__ = [
    "ALL_WORKSPACES",
    "SINGLE_USER",
    "WORKSPACE_A",
    "WORKSPACE_B",
    "SingleUser",
    "WorkspaceFixture",
    "assert_workspace_scoped",
    "workspace_ids",
]
