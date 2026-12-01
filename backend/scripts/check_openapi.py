# @Time     : 2026/11/30 19:44
# @Author   : lyt_s
# @Email    : lyt_sy@sina.com
# @Project  : backend
# @File     : check_openapi.py
# @Software : PyCharm

"""OpenAPI 契约静态检查（APID V26.1106.0 §4.2 / §11.3 C1/C5/C7）。

平台无关：只读 openapi.yaml，不依赖任何 CI 平台或本机路径。
用法：
    python scripts/check_openapi.py                      # 用仓库内契约基线
    python scripts/check_openapi.py --spec <path>        # 指定契约文件
    python scripts/check_openapi.py --runtime <path>     # 额外做 C3 运行时快照 diff

C2/C4/C6 依赖后端 ErrorCode 枚举、alembic 迁移与真实 DTO，M0 实现后接入。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml

HTTP_METHODS = frozenset(
    {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
)
SCOPE_ENUM = frozenset(
    {"platform", "personal", "workspace", "mixed", "aggregate", "bridge"}
)
WS_SCOPES = frozenset({"workspace", "mixed"})
NON_WS_SCOPES = frozenset({"platform", "personal", "aggregate"})
READONLY_FIELDS = frozenset({"workspace_id", "id", "created_at", "updated_at"})
AGGREGATE_WHITELIST = frozenset(
    {
        ("/me/weekly-summaries", "get"),
        ("/me/activity", "get"),
        ("/me/learning-plans", "get"),
        ("/me/learning-records", "get"),
        ("/journal/entries", "get"),  # 白名单原文含 ?all_workspaces=true，比对时剥掉 query
    }
)


def iter_operations(spec: dict[str, Any]) -> Any:
    """遍历 paths 中的 operation，跳过 /health/*，合并 path 级与 operation 级参数。

    OpenAPI 规范：path item 的 parameters 由该路径下所有 operation 继承。
    """
    for path, path_item in (spec.get("paths") or {}).items():
        if path.startswith("/health/") or path == "/openapi.json":
            continue
        if not isinstance(path_item, dict):
            continue
        path_params = path_item.get("parameters") or []
        for method, operation in path_item.items():
            if method.lower() not in HTTP_METHODS or not isinstance(operation, dict):
                continue
            all_params = list(path_params) + list(operation.get("parameters") or [])
            yield path, method.lower(), operation, all_params


def resolve_param(spec: dict[str, Any], param: dict[str, Any]) -> dict[str, Any]:
    """解析 $ref 形式的参数，返回实际参数对象。"""
    ref = param.get("$ref") or ""
    if not ref.startswith("#/components/parameters/"):
        return param
    name = ref.rsplit("/", 1)[-1]
    found = (spec.get("components", {}).get("parameters") or {}).get(name)
    return found if isinstance(found, dict) else param


def workspace_header_required(
    spec: dict[str, Any], all_params: list[dict[str, Any]]
) -> bool:
    """判断 X-Workspace-Id 是否以 required=true 声明（支持 $ref 与内联）。"""
    for raw in all_params:
        if not isinstance(raw, dict):
            continue
        param = resolve_param(spec, raw)
        if param.get("name") == "X-Workspace-Id" and param.get("in") == "header":
            if param.get("required") is True:
                return True
    return False


def schema_properties(spec: dict[str, Any], schema: dict[str, Any]) -> set[str]:
    """展开 $ref 与 allOf，收集 schema 的属性名。"""
    if not isinstance(schema, dict):
        return set()
    ref = schema.get("$ref") or ""
    if ref.startswith("#/components/schemas/"):
        name = ref.rsplit("/", 1)[-1]
        target = (spec.get("components", {}).get("schemas") or {}).get(name)
        if isinstance(target, dict):
            return schema_properties(spec, target)
    props = set(schema.get("properties") or {})
    for sub in schema.get("allOf") or []:
        if isinstance(sub, dict):
            props |= schema_properties(spec, sub)
    return props


def check_c1(spec: dict[str, Any], errors: list[str]) -> int:
    """§4.2 六条 Scope 断言，返回检查的 operation 数。"""
    checked = 0
    for path, method, op, all_params in iter_operations(spec):
        checked += 1
        where = f"{method.upper():6} {path}"
        scope = op.get("x-pdw-scope")

        # 断言 2：x-pdw-scope 存在且在枚举内
        if scope not in SCOPE_ENUM:
            errors.append(f"[C1-2] {where}: x-pdw-scope 缺失或非法（{scope!r}）")

        # 断言 3/4：X-Workspace-Id 的 required 与 scope 匹配
        required = workspace_header_required(spec, all_params)
        if scope in WS_SCOPES and not required:
            errors.append(
                f"[C1-3] {where}: scope={scope} 必须声明 "
                "X-Workspace-Id header 且 required=true"
            )
        if scope in NON_WS_SCOPES and required:
            errors.append(
                f"[C1-4] {where}: scope={scope} 不得声明 required=true 的 X-Workspace-Id"
            )

        # 断言 5：aggregate 仅 GET /me/*
        if scope == "aggregate" and not (path.startswith("/me/") and method == "get"):
            errors.append(f"[C1-5] {where}: aggregate 端点必须是 GET /me/*")

        # 断言 6：请求 DTO 不含只读字段
        body = op.get("requestBody") or {}
        for media in (body.get("content") or {}).values():
            if not isinstance(media, dict):
                continue
            schema = media.get("schema") or {}
            for ref in schema_properties(spec, schema) & READONLY_FIELDS:
                errors.append(f"[C1-6] {where}: 请求 DTO 含只读字段 {ref}")
    return checked


def check_c5(spec: dict[str, Any], errors: list[str]) -> set[tuple[str, str]]:
    """C5：aggregate 端点清单（paths + catalog）与 §4.3 白名单逐项相等。"""
    actual: set[tuple[str, str]] = set()
    for path, method, op, _params in iter_operations(spec):
        if op.get("x-pdw-scope") == "aggregate":
            actual.add((path.split("?", 1)[0], method))
    for entry in spec.get("x-pdw-signature-catalog") or []:
        if not isinstance(entry, dict) or entry.get("scope") != "aggregate":
            continue
        for method in entry.get("methods") or []:
            actual.add((entry["path"].split("?", 1)[0], str(method).lower()))

    expected = set(AGGREGATE_WHITELIST)
    for item in sorted(actual - expected):
        errors.append(f"[C5] 白名单外 aggregate 端点: {item}")
    for item in sorted(expected - actual):
        errors.append(f"[C5] 白名单端点缺失: {item}")
    return actual


def check_c7(spec: dict[str, Any], errors: list[str]) -> int:
    """C7：signature-catalog 每条含五字段、scope 合法、不与 paths 重复。"""
    required = {"id", "path", "methods", "scope", "milestone"}
    path_keys = {
        (
            path.lower(),
            tuple(sorted(str(m).lower() for m in item if str(m).lower() in HTTP_METHODS)),
        )
        for path, item in (spec.get("paths") or {}).items()
        if isinstance(item, dict)
    }
    seen: set[tuple[str, tuple[str, ...]]] = set()
    catalog = spec.get("x-pdw-signature-catalog") or []
    for entry in catalog:
        if not isinstance(entry, dict):
            errors.append("[C7] catalog 条目不是对象")
            continue
        eid = entry.get("id", "<无 id>")
        missing = required - set(entry)
        if missing:
            errors.append(f"[C7] {eid}: 缺字段 {sorted(missing)}")
        if entry.get("scope") not in SCOPE_ENUM:
            errors.append(f"[C7] {eid}: scope 非法（{entry.get('scope')!r}）")
        key = (
            str(entry.get("path", "")).lower(),
            tuple(sorted(str(m).lower() for m in entry.get("methods") or [])),
        )
        if key in path_keys:
            errors.append(f"[C7] {eid}: 与 paths 重复 {key}")
        if key in seen:
            errors.append(f"[C7] {eid}: catalog 内部重复 {key}")
        seen.add(key)
    return len(catalog)


def check_c3(spec: dict[str, Any], runtime: dict[str, Any], errors: list[str]) -> None:
    """C3：运行时 /openapi.json 与基线的 (path, method, scope) 快照 diff。"""

    def snapshot(doc: dict[str, Any]) -> set[tuple[str, str, str | None]]:
        result: set[tuple[str, str, str | None]] = set()
        for path, item in (doc.get("paths") or {}).items():
            if not isinstance(item, dict):
                continue
            for method, op in item.items():
                if str(method).lower() in HTTP_METHODS and isinstance(op, dict):
                    result.add((path, str(method).lower(), op.get("x-pdw-scope")))
        return result

    base, live = snapshot(spec), snapshot(runtime)
    for item in sorted(live - base):
        errors.append(f"[C3] 运行时多出: {item}")
    for item in sorted(base - live):
        errors.append(f"[C3] 运行时缺失: {item}")


def main() -> int:
    parser = argparse.ArgumentParser(description="OpenAPI 契约静态检查（C1/C5/C7，可选 C3）")
    parser.add_argument(
        "--spec",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "contracts" / "openapi.yaml",
        help="契约基线路径（默认仓库根 contracts/openapi.yaml）",
    )
    parser.add_argument("--runtime", type=Path, help="运行时 /openapi.json 快照，提供则启用 C3")
    args = parser.parse_args()

    if not args.spec.is_file():
        print(f"ERROR: 契约基线不存在: {args.spec}", file=sys.stderr)
        return 2
    spec = yaml.safe_load(args.spec.read_text(encoding="utf-8"))

    errors: list[str] = []
    checked = check_c1(spec, errors)
    aggregate = check_c5(spec, errors)
    catalog_size = check_c7(spec, errors)
    if args.runtime:
        if not args.runtime.is_file():
            print(f"ERROR: 运行时快照不存在: {args.runtime}", file=sys.stderr)
            return 2
        check_c3(spec, json.loads(args.runtime.read_text(encoding="utf-8")), errors)

    print(f"契约基线: {args.spec}")
    print(f"C1: 检查 {checked} 个 operation（已排除 /health/*）")
    print(f"C5: aggregate {len(aggregate)} 个 / 白名单 {len(AGGREGATE_WHITELIST)} 个")
    print(f"C7: catalog {catalog_size} 条")
    print("C3: " + ("已比对运行时快照" if args.runtime else "未提供 --runtime，跳过"))
    print("C2/C4/C6: 依赖 ErrorCode 枚举 / alembic / 真实 DTO，M0 实现后接入")

    if errors:
        print(f"\nFAILED: {len(errors)} 项")
        for err in errors:
            print(f"  - {err}")
        return 1
    passed = "C1 / C5 / C7" + (" / C3" if args.runtime else "")
    print(f"\nPASS: {passed} 全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
