# @Time     : 2026/11/30 19:46
# @Author   : lyt_s
# @Email    : lyt_sy@sina.com
# @Project  : backend
# @File     : check_all.py
# @Software : PyCharm

"""本地 / CI 共用的统一质量门禁入口（TAD V26.1106.7 §4）。

串起：ruff → mypy → import-linter → OpenAPI 契约 → pytest → 前端 lint / typecheck。
平台无关：所有 Python 工具用当前解释器（sys.executable）的 -m 入口或同环境
可执行文件调用；前端用 pnpm。本地直接 `python scripts/check_all.py` 即可。

C3 运行时契约快照 diff 为预留门禁：当 contracts/openapi.runtime.json 存在时
自动启用（向 check_openapi.py 传 --runtime），不存在则跳过。该快照由后端实现
/openapi.json 后生成并提交，契约变更时须同步更新（APID §11.3 / §11.4）。

可用环境变量：
    CHECK_ALL_VERBOSE=1  显示每条命令的完整输出（默认只显示摘要与失败详情）
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND = REPO_ROOT / "backend"
FRONTEND = REPO_ROOT / "forntend"
RUNTIME_SNAPSHOT = REPO_ROOT / "contracts" / "openapi.runtime.json"


def _venv_python() -> Path | None:
    """返回项目虚拟环境的解释器路径（Windows Scripts / Linux bin）。"""
    for rel in (".venv/Scripts/python.exe", ".venv/bin/python", ".venv/bin/python3"):
        candidate = BACKEND / rel
        if candidate.is_file():
            return candidate
    return None


def ensure_venv_interpreter() -> int | None:
    """若当前解释器不是项目 venv 的，用 venv 解释器重跑并返回其退出码。

    这样 pre-commit 用 `uv run python`（可能解析到 uv 管理的 CPython）从仓库根
    启动时，也能自动切回装有 ruff/mypy/PyYAML 的项目环境。
    返回 None 表示当前解释器已是 venv、无需重跑。
    """
    current = Path(sys.executable).resolve()
    venv_py = _venv_python()
    if not venv_py:
        return None
    if current == venv_py.resolve():
        return None
    proc = subprocess.run(
        [str(venv_py), str(Path(__file__).resolve()), *sys.argv[1:]],
        cwd=str(REPO_ROOT),
        check=False,
    )
    return proc.returncode


def run(
    label: str,
    cmd: list[str],
    cwd: Path,
    *,
    optional: bool = False,
    verbose: bool = False,
) -> tuple[bool, str]:
    """执行一条命令，返回 (是否通过, 输出摘要)。"""
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError:
        msg = f"命令不存在: {cmd[0]}"
        if optional:
            return True, f"[跳过] {label}: {msg}"
        return False, f"{label}: {msg}"
    output = (proc.stdout or "") + (proc.stderr or "")
    ok = proc.returncode == 0
    if ok:
        summary = f"[通过] {label}"
        if verbose and output.strip():
            summary += "\n" + "\n".join("    " + ln for ln in output.splitlines() if ln.strip())
        return True, summary
    if optional:
        return True, f"[跳过] {label}: 退出码 {proc.returncode}"
    lines = [ln for ln in output.splitlines() if ln.strip()]
    tail = "\n".join("    " + ln for ln in lines[-12:])
    return False, f"[失败] {label}（退出码 {proc.returncode}）\n{tail}"


def find_lint_imports() -> Path | None:
    """找与当前解释器同环境的 lint-imports 可执行文件。"""
    exe_dir = Path(sys.executable).parent
    for name in ("lint-imports", "lint-imports.exe", "import-linter", "import-linter.exe"):
        candidate = exe_dir / name
        if candidate.is_file():
            return candidate
    found = shutil.which("lint-imports")
    return Path(found) if found else None


def find_pnpm() -> str | None:
    """优先用环境变量 PNPM，其次 PATH，最后探测本机 fnm 静态路径。"""
    env = os.environ.get("PNPM")
    if env and Path(env).is_file():
        return env
    found = shutil.which("pnpm")
    if found:
        return found
    fallback = Path.home() / "AppData/Roaming/fnm/node-versions/v26.13.1/installation/pnpm.CMD"
    return str(fallback) if fallback.is_file() else None


def check_backend(verbose: bool) -> tuple[list[tuple[bool, str]], int]:
    """后端五道门禁：ruff / mypy / import-linter / OpenAPI / pytest。"""
    results: list[tuple[bool, str]] = []
    py = sys.executable
    results.append(run("ruff", [py, "-m", "ruff", "check", "."], BACKEND, verbose=verbose))

    results.append(run("mypy", [py, "-m", "mypy", "."], BACKEND, verbose=verbose))

    lint_exe = find_lint_imports()
    if lint_exe:
        results.append(
            run("import-linter", [str(lint_exe)], BACKEND, verbose=verbose)
        )
    else:
        results.append(
            (False, "[失败] import-linter: 找不到 lint-imports 可执行文件")
        )

    openapi_cmd = [py, str(BACKEND / "scripts/check_openapi.py")]
    if RUNTIME_SNAPSHOT.is_file():
        openapi_cmd += ["--runtime", str(RUNTIME_SNAPSHOT)]
        openapi_label = "OpenAPI 契约 (C1/C3/C5/C7)"
    else:
        openapi_label = "OpenAPI 契约 (C1/C5/C7, C3 跳过:无快照)"
    results.append(run(openapi_label, openapi_cmd, BACKEND, verbose=verbose))

    # pytest：testpaths 已在 pyproject.toml 配好，空测试集时 pytest 返回 5（非 0），
    # 属于"有测试才算过"的预期语义——P0-E13 起 tests/ 下有自检用例。
    results.append(
        run("pytest", [py, "-m", "pytest"], BACKEND, verbose=verbose)
    )
    return results, len(results)


def check_frontend(verbose: bool) -> tuple[list[tuple[bool, str]], int]:
    """前端 lint / typecheck；前端缺失或 pnpm 不可用时标记跳过。"""
    results: list[tuple[bool, str]] = []
    pnpm = find_pnpm()
    if not (FRONTEND / "package.json").is_file():
        return [(True, "[跳过] 前端: package.json 不存在")], 1
    if not pnpm:
        return [(True, "[跳过] 前端: 找不到 pnpm（可设 PNPM 环境变量）")], 1
    results.append(run("eslint", [pnpm, "lint"], FRONTEND, verbose=verbose))
    results.append(run("vue-tsc", [pnpm, "typecheck"], FRONTEND, verbose=verbose))
    return results, len(results)


def main() -> int:
    rerun_code = ensure_venv_interpreter()
    if rerun_code is not None:
        return rerun_code
    parser = argparse.ArgumentParser(description="统一质量门禁入口")
    parser.add_argument("--backend-only", action="store_true", help="只跑后端门禁")
    parser.add_argument("--frontend-only", action="store_true", help="只跑前端门禁")
    parser.add_argument(
        "--verbose", action="store_true", help="显示每条命令的完整输出"
    )
    args = parser.parse_args()

    verbose = args.verbose or os.environ.get("CHECK_ALL_VERBOSE") == "1"
    all_results: list[tuple[bool, str]] = []
    if not args.frontend_only:
        results, _ = check_backend(verbose)
        all_results.extend(results)
    if not args.backend_only:
        results, _ = check_frontend(verbose)
        all_results.extend(results)

    print("=" * 64)
    print("质量门禁（TAD V26.1106.7 §4）")
    print("=" * 64)
    for _ok, summary in all_results:
        print(summary)
    failed = [s for ok, s in all_results if not ok]
    print("-" * 64)
    if failed:
        print(f"FAILED: {len(failed)} / {len(all_results)} 项未通过")
        return 1
    print(f"PASS: {len(all_results)} 项全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
