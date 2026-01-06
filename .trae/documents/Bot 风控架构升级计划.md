# 多用户 Bot 系统重构与交付计划

## 1. 核心代码重构
*   **配置层**: 创建 `config/{user}/{bot}.json` 结构。
*   **执行层 (`live_grid_bot.py`)**:
    *   支持 `--config` 参数读取 JSON。
    *   集成 `fcntl` 实现 PID 文件锁（防双开）。
    *   集成 `Strategy` / `Risk` 参数读取逻辑。

## 2. 管理工具开发 (`bot_manager.py`)
实现三大核心命令：
*   **`start <user> <bot_id>`**: 
    *   检查配置是否存在。
    *   检查是否已运行（通过 PID 锁）。
    *   后台启动 Bot 进程。
*   **`stop <user> <bot_id>`**: 
    *   读取 PID 锁文件。
    *   发送 `SIGTERM` 信号安全停止 Bot。
*   **`status`**: 
    *   扫描所有配置的运行状态。
    *   展示 User / Bot / PID / Uptime / LogPath。

## 3. 验证与交付
*   **自测闭环**: 
    *   迁移当前环境配置。
    *   测试启动（Start）、重复启动（验证锁）、停止（Stop）。
    *   **发现错误直接在内部修正，不打扰用户**。
*   **最终交付**:
    *   在终端演示 `bot_manager.py` 的帮助信息和运行状态。
