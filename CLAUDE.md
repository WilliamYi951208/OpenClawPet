# OpenClaw Pet — Agent Notes

## 项目概述
PyQt6 桌面宠物，通过 OpenClaw 网关 API 提供聊天和状态监控。

## 关键路径
- 入口：`openclaw_pet/main.py:main()`
- 宠物动画：`openclaw_pet/pet.html`（CSS sprite + JS 状态机）
- 聊天面板：`openclaw_pet/chat.html`（通过 local_server 代理网关）
- 配置：`~/.openclaw_pet/prefs.json`
- 网关配置：`~/.openclaw/openclaw.json`

## 架构要点
- 两个 QWebEngineView 共享同一个 QWebEngineProfile（节省内存）
- ChatPanel 延迟加载：首次打开时才初始化 WebEngine
- StatusPoller 运行在独立 QThread，自适应轮询间隔（稳定时翻倍至 30s）
- ActivityWatcher 监听 `~/.openclaw/agents/main/sessions/*.jsonl`
- 网关启动异步化（QTimer.singleShot 代替 time.sleep）

## Per-session 模型切换
Pet 聊天使用 `X-OpenClaw-Model-Override` header 覆盖默认模型，配置在 prefs.json 的 `pet_model` 字段。

## 运行测试
```bash
pytest
```
