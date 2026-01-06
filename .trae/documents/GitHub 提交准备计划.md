# GitHub 提交计划

用户要求将项目重命名为 `binance-bot-time` 并提交到已创建的 GitHub 仓库。

## 1. 清理与准备
*   **清理临时文件**：删除 `dashboard_backup.py`, `test_serialization.py`, `test_local.py` 等调试脚本，保持仓库整洁。
*   **创建 `.gitignore`**：确保不上传敏感配置（如 API Key）、虚拟环境、缓存文件 (`__pycache__`) 和数据集 (`data/historical/*.csv` 通常不上传，除非很小)。

## 2. 初始化 Git 仓库
*   初始化 Git。
*   重命名项目目录（可选，但通常在本地不一定要改文件夹名，主要是远程仓库名变了）。既然用户说“改名为 binance-bot-time”，我们可以在 README 中更新项目名称。

## 3. 关联远程仓库
*   添加远程仓库地址。用户没给具体 URL，我需要先询问或假设用户会在终端输入。为了自动化，我可以生成命令让用户执行，或者尝试读取用户剪贴板（不支持）。
*   **行动**：我将执行 git 初始化和 commit，然后提示用户运行 push 命令。

## 4. 执行步骤
1.  **清理文件**：删除非必要文件。
2.  **创建 `.gitignore`**。
3.  **更新 README.md**：将项目名称改为 `binance-bot-time`。
4.  **Git Init & Commit**。
5.  **提示 Push**。

请批准执行清理和提交准备。
