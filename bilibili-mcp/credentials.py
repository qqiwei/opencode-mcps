"""Bilibili 登录态读取。

只从进程环境变量读取（推荐 BILI_*，兼容旧的 sessdata / bili_jct / buvid3）。
真实 cookie 不写入仓库、OpenCode 配置或 Dockerfile。
"""

from __future__ import annotations

import os

_ENV_NAMES = {
    "SESSDATA": ("BILI_SESSDATA", "sessdata"),
    "BILI_JCT": ("BILI_JCT", "bili_jct"),
    "BUVID3": ("BILI_BUVID3", "buvid3"),
}


def _get(name: str) -> str | None:
    for env_name in _ENV_NAMES[name]:
        value = os.getenv(env_name)
        if value:
            return value
    return None


SESSDATA = _get("SESSDATA")
BILI_JCT = _get("BILI_JCT")
BUVID3 = _get("BUVID3")


def warning_message() -> str | None:
    if SESSDATA and BILI_JCT:
        return None
    return (
        "未检测到 BILI_SESSDATA / BILI_JCT 环境变量，部分接口可能因未登录而失败。"
        "请先导出 BILI_SESSDATA、BILI_JCT、BILI_BUVID3 再启动 OpenCode。"
    )
