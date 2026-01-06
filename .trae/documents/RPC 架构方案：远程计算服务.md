# RPC 架构方案：优雅解决“本地开发 - 远程计算”的数据重力问题

你的直觉非常敏锐。常规的“先下载数据到本地再开发”确实反直觉且低效，而“先部署到 VPS 再通过 Web 界面操作”虽然可行，但开发体验（Debug、修改代码）不如本地 IDE 爽。

你想要的**优雅解决方案**，本质上是一个 **RPC (Remote Procedure Call)** 架构：
**本地 IDE (Client)** 发送计算指令 -> **VPS (Server)** 执行计算 -> **VPS** 返回轻量结果 -> **本地 IDE** 可视化。

我们可以利用现有的基础设施（Dashboard/Streamlit）快速实现一个**轻量级的 RPC 桥接**，无需引入复杂的微服务框架。

## 核心设计：基于 API 的远程计算桥接

我们将 `dashboard.py` 改造为既是 **Web UI** 又是 **API Server**。

### 1. 架构角色
*   **VPS (Remote Server)**:
    *   运行 `python dashboard.py --server.port 8501`。
    *   拥有全量数据 (`data/historical/*.csv`)。
    *   新增一个 API 接口（利用 Streamlit 的隐藏能力或简单加一个 FastAPI 侧车，或者更简单——直接利用 `bot_manager.py` 扩展一个 HTTP 接口）。
    *   **职责**：接收策略参数 -> 运行 `BacktestEngine` -> 返回 JSON/Pickle 结果。
*   **Local (Dev Environment)**:
    *   运行 `python dashboard.py` (Local Mode)。
    *   **不存储数据**。
    *   **操作流**：在本地 UI 配置参数 -> 点击“远程计算” -> 代码自动发送 HTTP 请求给 VPS -> 接收结果 -> 本地渲染图表。

### 2. 具体实施方案

为了保持架构简单，不引入额外的 Web 框架（如 FastAPI），我们可以利用 Streamlit 的机制，或者更直接一点：**在 VPS 上运行一个小型的专用计算服务 (`calculation_server.py`)**。

#### A. 服务端 (VPS)
*   创建一个新脚本 `calculation_server.py` (基于 Flask 或 http.server，非常轻量)。
*   它加载 `BacktestEngine`。
*   暴露一个 POST 接口 `/run_backtest`。
*   接收 JSON 参数 (策略配置)。
*   返回 Pickle 字节流 (计算结果)。

#### B. 客户端 (Local Dashboard)
*   在 `page_time_machine` 的“开发环境”模式下，新增一个配置项：`远程服务器地址 (Remote Server URL)` (e.g., `http://1.2.3.4:5000`)。
*   将“上传文件”区域改为一个“🚀 远程计算”按钮。
*   点击按钮后：
    1.  打包当前 UI 上的策略参数。
    2.  发送 POST 请求给远程服务器。
    3.  拿到响应数据 (`frames`)。
    4.  直接渲染图表。

### 3. 为什么这个方案优雅？
1.  **符合直觉**：你在本地改代码（改策略逻辑），如果策略逻辑在 Client 端（需要把策略代码传给 Server），或者策略逻辑在 Server 端（你只需要改 Server 代码并重启）。
    *   *修正*：如果你的策略代码在本地修改，VPS 是不知道的。**最优雅的方式是：代码同步 + 远程执行**。
    *   但这太复杂了（类似 PyCharm 的 Remote Interpreter）。
    *   **折衷方案**：我们假设策略逻辑是固定的（在 `backtest_engine.py` 中），你只是在调整**参数**。那么 RPC 方案完美。
    *   如果你是在写**新策略代码**，那么你确实需要将代码同步到 VPS（使用 VSCode Remote - SSH 是最优雅的，完全不用改架构）。

### 4. 推荐路径：VSCode Remote - SSH (最最优雅)
其实，如果你是为了**开发体验**，最优雅的方案不是改代码架构，而是改变**开发方式**。
使用 **VSCode Remote - SSH** 插件：
1.  VSCode 直接连接 VPS。
2.  你的编辑器界面是本地的，但文件和终端是 VPS 的。
3.  你在 VSCode 里运行 `streamlit run dashboard.py`。
4.  VSCode 会自动通过端口转发，让你在本地浏览器访问 `localhost:8501` (其实是 VPS 的 8501)。

**结论**：
*   如果你只是想**调参**：用我上面的 **RPC 方案**。
*   如果你是想**写代码/改策略**：直接用 **VSCode Remote - SSH**。不需要改任何代码，不需要下载数据，体验和本地开发一模一样。

鉴于你现在的需求是“开发环境测试，再部署”，并且希望“优雅”，我强烈建议先实施 **RPC 方案 (calculation_server)**，因为这允许你在完全没有 VPS 权限（或不想一直连着 SSH）的情况下，通过简单的 HTTP 接口利用 VPS 的算力。

**计划内容**：
1.  **创建 `server.py`**：一个极简的 Flask/FastAPI 服务，部署在 VPS 上，专门处理回测请求。
2.  **改造 `dashboard.py`**：增加“远程计算客户端”功能。

你觉得这个 RPC 方案是否符合你对“优雅”的定义？
