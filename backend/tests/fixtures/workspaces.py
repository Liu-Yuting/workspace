# @Time     : 2026/12/01 17:36
# @Author   : lyt_s
# @Email    : lyt_sy@sina.com
# @Project  : backend
# @File     : workspaces.py
# @Software : PyCharm

"""Workspace A/B 双夹具的确定性身份数据（TAD V26.1106.7 §3.5）。

单用户阶段两个 Workspace 同属一个 owner（DBD V26.1106.8 P0-2）。
ID 使用固定 UUID 而非随机值，保证测试可复现、断言消息可比对。
所有隔离测试复用这三个常量，禁止在测试内另造 workspace_id。
"""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class SingleUser:
    """单用户阶段的唯一用户身份。"""

    user_id: UUID
    email: str
    display_name: str


@dataclass(frozen=True, slots=True)
class WorkspaceFixture:
    """一个 Workspace 测试夹具的身份。"""

    workspace_id: UUID
    name: str
    owner_user_id: UUID


SINGLE_USER = SingleUser(
    user_id=UUID("00000000-0000-0000-0000-000000000001"),
    email="owner@pdw.test",
    display_name="PDW Test Owner",
)

WORKSPACE_A = WorkspaceFixture(
    workspace_id=UUID("00000000-0000-0000-0000-00000000000a"),
    name="Workspace A",
    owner_user_id=SINGLE_USER.user_id,
)

WORKSPACE_B = WorkspaceFixture(
    workspace_id=UUID("00000000-0000-0000-0000-00000000000b"),
    name="Workspace B",
    owner_user_id=SINGLE_USER.user_id,
)

ALL_WORKSPACES = (WORKSPACE_A, WORKSPACE_B)
