# Binance Bot Time

基于 Streamlit 和 Python 的币安量化交易机器人，专注于捕捉市场暴涨机会。

## 功能特性
- **回测引擎**: 快速验证策略参数，支持资金曲线回放。
- **实盘/模拟盘**: 集成 Flask 服务器，支持 Webhook 信号接收。
- **可视化**: 交互式 Dashboard，提供 K 线图、信号标记和交易日志。
- **自动部署**: 提供一键 VPS 部署脚本。

## 快速开始

### 1. 安装
```bash
pip install -r requirements.txt
```

### 2. 启动 Dashboard
```bash
export STREAMLIT_SERVER_HEADLESS=true && python3 -m streamlit run dashboard.py
```

### 3. 部署到 VPS
修改 `deploy.sh` 中的 IP 地址，然后运行：
```bash
./deploy.sh
```

## 目录结构
- `backtest_engine.py`: 回测核心逻辑
- `bot_manager.py`: 交易执行逻辑
- `dashboard.py`: 用户界面
- `server.py`: 实盘服务入口
- `USER_GUIDE.md`: 详细使用说明
