# 部署指南 (Deployment Guide)

为了解决开发环境与生产环境数据同步繁琐的问题，建议采用以下流程：

## 核心原则
**不要同步 CSV 数据文件。**
数据量巨大且无版本控制价值。应该只同步**代码**，在服务器端运行下载，最后只取回**分析结果**。

## 推荐工作流

### 1. 开发环境 (Local Dev)
- **配置**: `config.json` 默认设为 `fetch_all_symbols: false`。
- **操作**: 仅下载少量币种（如 BNB/SOL）用于调试代码逻辑。
- **运行**: `python3 main.py` (默认开发模式)

### 2. 部署到服务器 (Server)
- **同步代码**: 将代码上传到服务器（Git 或 SCP）。
- **安装依赖**:
  ```bash
  pip3 install -r requirements.txt
  ```
- **执行全量任务**:
  使用 `--full` 参数强制开启全量下载模式，无需修改配置文件。建议使用 `nohup` 或 `screen` 后台运行，因为下载可能需要数小时。
  ```bash
  # 后台运行并将日志输出到 log.txt
  nohup python3 main.py --full > log.txt 2>&1 &
  
  # 或者查看实时进度
  tail -f log.txt
  ```

### 3. 取回结果 (Retrieve Results)
- 任务完成后，服务器会生成 `results_trends.csv`。
- **仅需下载此文件**回本地进行深入分析或图表展示。
  ```bash
  # 示例 (在本地终端运行)
  scp user@your-server-ip:/path/to/binance-bot/results_trends.csv ./
  ```

## 文件说明
- `main.py`: 主程序，支持 `--full` 参数。
- `config.json`: 配置文件，默认保护开发环境不被大数据淹没。
- `data/`: 数据目录，**不建议**加入版本控制或同步。
