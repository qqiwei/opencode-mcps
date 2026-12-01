# opencode-mcps

OpenCode MCP 服务器集合。每个子目录都是一个独立的 MCP 服务器实现。

## MCP 服务器

| MCP | 说明 |
| --- | --- |
| [`bilibili-mcp`](./bilibili-mcp) | B 站视频搜索、视频信息、AI 字幕获取、音频下载、Whisper 转写，以及必剪 ASR 媒体字幕 |

## 目录约定

```
opencode-mcps/
├── <mcp-name>/
│   ├── server.py           # MCP 入口（stdio / SSE）
│   ├── requirements.txt
│   ├── README.md
│   └── ...
└── ...
```

每个 MCP 目录自带 `.gitignore`，`__pycache__/`、`.venv/` 等本地产物不会进入版本控制。

## 本机安装

本仓库可以放在任意目录。为了不在 `~/.config/opencode`
下保留第二份源码，用 symlink 把服务器目录暴露给 OpenCode（与 `opencode-plugins` 的做法一致）：

```sh
ln -sfn "$HOME/src/opencode-mcps/bilibili-mcp" \
  "$HOME/.config/opencode/bilibili-mcp"
```

```jsonc
// ~/.config/opencode/opencode.jsonc
{
  "mcp": {
    "bilibili": {
      "type": "local",
      "command": [
        "~/.config/opencode/bilibili-mcp/.venv/bin/python3",
        "~/.config/opencode/bilibili-mcp/server.py"
      ],
      "enabled": true
    }
  }
}
```

首次使用时创建虚拟环境（`.venv/` 已被 `.gitignore` 排除）：

```sh
cd ~/src/opencode-mcps/bilibili-mcp
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

## 凭据

B 站登录态（`BILI_SESSDATA`、`BILI_JCT`、`BILI_BUVID3`）只通过环境变量注入，
不进入仓库、`opencode.jsonc` 或 Dockerfile。服务器只读取进程环境变量，不解析任何
shell 配置文件。

```zsh
# ~/.zshrc
export BILI_SESSDATA='...'
export BILI_JCT='...'
export BILI_BUVID3='...'
```

```jsonc
// ~/.config/opencode/opencode.jsonc
"environment": {
  "BILI_SESSDATA": "{env:BILI_SESSDATA}",
  "BILI_JCT": "{env:BILI_JCT}",
  "BILI_BUVID3": "{env:BILI_BUVID3}"
}
```
