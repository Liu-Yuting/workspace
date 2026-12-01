# @Time     : 2026/12/01 18:10
# @Author   : lyt_s
# @Email    : lyt_sy@sina.com
# @Project  : backend
# @File     : check_secrets.py
# @Software : PyCharm

"""Git 暂存区密钥扫描（P0-E15，TAD V26.1106.7 §1.4 凭据入库防护）。

宽版规则，只扫高危模式，宁可漏也不误报：
  - PEM 私钥头
  - OpenAI / AWS / GitHub / Slack 类 token
  - password / secret / token / api_key = 非占位符的长值

白名单：
  - 文件：.env.example（样例文件本身就是占位符）
  - 值：含 CHANGE_ME / your_ / xxx / placeholder 等占位片段

只读 git 暂存区（git diff --cached / git show :path），不碰工作区文件。
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# 文件级白名单：样例文件允许入库
FILE_ALLOWLIST = frozenset({".env.example"})

# 值级白名单：出现这些片段视为占位符而非真密钥
VALUE_ALLOWLIST = (
    "change_me",
    "changeme",
    "your_",
    "your-",
    "xxx",
    "placeholder",
    "example",
    "dummy",
    "sample",
    "<",
    ">",
    "${",
    "todo",
    "fixme",
)

# 规则名 -> 正则（宽版：只收明确的高危模式）
PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "PEM 私钥头",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----"),
    ),
    ("OpenAI 密钥", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")),
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub 令牌", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b")),
    ("Slack 令牌", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    (
        "凭据赋值",
        re.compile(
            r"\b(?:password|passwd|secret|token|api[_-]?key)\b\s*[:=]\s*"
            r"['\"]?([A-Za-z0-9+/=_-]{16,})['\"]?",
            re.IGNORECASE,
        ),
    ),
)


def staged_files() -> list[str]:
    """返回本次暂存的新增/修改文件（相对仓库根，路径含中文也可）。"""
    proc = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM", "-z"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", errors="replace").strip()
        print(f"ERROR: git diff 失败: {detail}", file=sys.stderr)
        return []
    raw = proc.stdout.decode("utf-8", errors="replace")
    return [item for item in raw.split("\0") if item]


def staged_content(path: str) -> str | None:
    """读取文件的暂存区版本；二进制文件返回 None。"""
    proc = subprocess.run(
        ["git", "show", f":{path}"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    raw = proc.stdout
    if b"\0" in raw:  # 二进制文件跳过
        return None
    return raw.decode("utf-8", errors="replace")


def is_placeholder(value: str) -> bool:
    """值是否明显是占位符。"""
    lowered = value.lower()
    return any(marker in lowered for marker in VALUE_ALLOWLIST)


def mask(value: str) -> str:
    """脱敏显示，避免把疑似密钥打到日志。"""
    if len(value) <= 8:
        return (value[0] + "***") if value else ""
    return f"{value[:4]}***{value[-2:]}"


def scan() -> list[str]:
    """扫描暂存区，返回命中的问题描述列表。"""
    findings: list[str] = []
    for path in staged_files():
        if path in FILE_ALLOWLIST or path.endswith("/.env.example"):
            continue
        content = staged_content(path)
        if content is None:
            continue
        for lineno, line in enumerate(content.splitlines(), start=1):
            for rule_name, pattern in PATTERNS:
                match = pattern.search(line)
                if not match:
                    continue
                # 凭据赋值类：检查捕获值是否为占位符
                if rule_name == "凭据赋值":
                    value = match.group(1)
                    if is_placeholder(value):
                        continue
                    shown = mask(value)
                else:
                    shown = mask(match.group(0))
                findings.append(f"{path}:{lineno}: [{rule_name}] {shown}")
                break  # 一行只报一条，避免刷屏
    return findings


def main() -> int:
    findings = scan()
    if findings:
        print("FAILED: 暂存区疑似含密钥/凭据（P0-E15 宽版扫描）")
        for item in findings:
            print(f"  - {item}")
        print("如为占位符，请改用 CHANGE_ME / your_xxx / xxx 形式，或放入 .env.example。")
        return 1
    print("PASS: 暂存区未发现疑似密钥（宽版扫描）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
