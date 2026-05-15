# OpenClaw Pet

Desktop pet companion for [OpenClaw](https://openclaw.ai) — a PyQt6 桌面宠物，监控 OpenClaw 网关状态并提供内嵌聊天面板。

## 运行

```bash
pip install -e .
openclaw-pet
```

或直接：

```bash
pythonw -m openclaw_pet.main
```

Windows 快捷方式：双击 `openclaw-pet.vbs`。

## 依赖

- Python >= 3.11
- PyQt6 >= 6.5.0
- PyQt6-WebEngine >= 6.5.0
- OpenClaw 网关运行中（自动检测并启动）

## 配置

偏好文件位于 `~/.openclaw_pet/prefs.json`：

| 键 | 默认值 | 说明 |
|----|--------|------|
| `size` | `"M"` | 宠物尺寸 S/M/L |
| `poll_interval_ms` | `5000` | 网关健康检查间隔 |
| `chat_history_limit` | `50` | 聊天历史条数上限 |
| `auto_sleep_seconds` | `120` | 空闲后自动入睡 |
| `pet_model` | `""` | Pet 专用模型（为空时用全局默认） |
| `chat_theme` | `""` | 聊天面板主题 |

## 架构

```
openclaw_pet/
├── main.py             # 入口，网关生命周期管理
├── pet_window.py       # 宠物主窗口，事件处理，系统托盘
├── chat_panel.py       # 浮动聊天面板（延迟加载 WebEngine）
├── local_server.py     # 本地 HTTP 服务器，代理网关 API
├── status_poller.py    # 后台线程轮询网关健康（自适应间隔）
├── activity_watcher.py # 文件系统监听，检测 OpenClaw 会话活动
├── config.py           # 配置读取
├── pet.html            # 宠物动画（CSS sprite + 粒子系统）
├── chat.html           # 聊天界面
└── assets/             # spritesheet.webp + SVG 图标
```

## 开发

```bash
pip install -e ".[dev]"
pytest
```

## License

MIT
