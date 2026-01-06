# VPS 数据回测与回传功能实现文档

本文档详细说明了本项目如何利用 VPS (Virtual Private Server) 进行大规模数据下载、回测计算，并将结果回传至本地的实现机制。

## 1. 架构概述

本项目采用 **"云端计算，本地分析"** 的架构，以解决本地网络环境不稳定和算力/存储限制的问题。

*   **VPS (云端)**: 负责重负载任务。利用其稳定的网络带宽连接 Binance API 下载海量 K 线数据，并执行耗时的全量币种趋势回测。
*   **Local (本地)**: 负责轻量级任务。仅负责代码开发、配置调整，以及接收 VPS 处理好的统计结果 (`.csv`) 进行可视化分析。

## 2. 核心模块与实现原理

整个流程主要由以下三个脚本协同完成：

### 2.1 业务逻辑入口: `main.py`
这是在 VPS 上运行的核心脚本，集成了“下载”和“回测”两个步骤，实现了无人值守的全自动处理。

*   **数据下载 (`DataLoader`)**: 
    *   检查 `data/` 目录下是否存在指定币种的 CSV 文件。
    *   如果不存在，调用 `ccxt` 接口分页下载最近 90 天的 15分钟 K 线数据。
    *   支持 `--full` 参数，可一次性扫描所有 USDT 永续合约交易对。
*   **回测分析 (`TrendAnalyzer`)**:
    *   读取下载的 CSV 数据。
    *   根据策略参数（如最大回撤、最小涨幅）识别历史上的“单边趋势”。
*   **结果统计 (`StatsAnalyzer`)**:
    *   将所有币种的趋势数据汇总。
    *   生成统计报告并保存为 **`results_trends.csv`**。

### 2.2 运维管理工具: `vps_tool.py`
这是运行在本地的控制脚本，通过 SSH/SCP/Rsync 协议远程管理 VPS。

*   **部署 (`deploy`)**: 使用 `scp` 将本地代码同步到 VPS。
*   **回传结果 (`pull`)**: 使用 `scp` 将 VPS 生成的 `results_trends.csv` 拉回本地。
*   **全量数据同步 (`pull-data`)**: 使用 `rsync` 将 VPS 上几十 GB 的 `data/` 目录镜像回本地（可选）。

### 2.3 数据下载引擎: `utils/data_loader.py`
封装了具体的 CCXT API 调用逻辑，处理分页下载、速率限制和异常重试，确保数据完整性。

## 3. 详细工作流 (Workflow)

### Step 1: 部署代码 (Local -> VPS)
开发者在本地完成代码修改后，通过 `vps_tool.py` 将代码推送到 VPS。

*   **实现代码**: `vps_tool.py` 中的 `deploy()` 函数。
*   **底层命令**: 
    ```bash
    scp -r live_grid_bot.py requirements.txt .env root@<VPS_IP>:/root/projects/binance-bot/
    ```

### Step 2: 执行全量回测 (On VPS)
在 VPS 上运行 `main.py`，开启全量模式。

*   **操作命令**:
    ```bash
    # 登录 VPS
    ssh root@<VPS_IP>
    
    # 运行全量回测 (建议使用 nohup 后台运行)
    nohup python3 main.py --full > run.log 2>&1 &
    ```
*   **执行过程**:
    1.  程序自动扫描 Binance 所有上架的 USDT 合约（约 200+ 个）。
    2.  依次下载每个币种 90 天的 15m K线数据，保存到 `data/` 目录。
    3.  立即对该币种进行趋势识别算法回测。
    4.  所有币种处理完毕后，生成 `results_trends.csv`。

### Step 3: 结果回传 (VPS -> Local)
回测完成后，将关键的分析结果拉回本地。

*   **实现代码**: `vps_tool.py` 中的 `pull()` 函数。
*   **底层命令**:
    ```bash
    scp root@<VPS_IP>:/root/projects/binance-bot/results_trends.csv ./
    ```
*   **数据流向**: 
    *   `results_trends.csv` (几 MB): **必须回传**，包含所有识别出的趋势统计信息。
    *   `data/` (几 GB): **可选回传**，仅在需要本地复现具体 K 线形态时通过 `pull-data` 命令拉取。

## 4. 关键代码参考

*   **结果回传实现 (`vps_tool.py`)**:
    ```python
    def pull_results():
        """拉取结果文件 (不包含 K 线数据)"""
        files_to_pull = ["results_trends.csv", "bot_status.json", "run.log"]
        for f in files_to_pull:
            # 使用 SCP 下载文件
            cmd = ["scp", ..., f"{VPS_USER}@{VPS_IP}:{REMOTE_DIR}/{f}", "."]
            subprocess.run(cmd)
    ```

*   **全量数据同步实现 (`vps_tool.py`)**:
    ```python
    def pull_data():
        """使用 rsync 高效同步海量数据"""
        cmd = [
            "rsync", "-avz", 
            f"{VPS_USER}@{VPS_IP}:{REMOTE_DIR}/data/", 
            "data/"
        ]
        subprocess.run(cmd)
    ```
