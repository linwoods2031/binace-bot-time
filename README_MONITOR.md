# 监控指南 (Monitoring Guide)

为了解决开发环境与生产环境数据同步繁琐的问题，建议采用“心跳监控”模式。

## 1. 为什么不需要同步数据？
在本地开发环境与远程生产环境之间，我们关注的是**逻辑一致性**，而不是数据一致性。
- **逻辑一致性**：算法（如“5%回撤中断趋势”）是数学规则，它在任何数据上表现都一样。只要单元测试（`tests/`）通过，逻辑就是可靠的。
- **数据一致性**：不需要。本地用少量数据（如 BNB/SOL）跑通代码流程即可。生产环境用全量数据跑出最终结果。

## 2. 如何监控 VPS 进度？
程序运行时会自动更新 `bot_status.json` 文件。你可以在本地终端使用一条命令实时查看进度。

### 方法 A: 极简命令行监控 (推荐)
在你的本地终端（不是 VPS 终端）运行：
```bash
# 替换 user@your-vps-ip 为你的服务器地址
watch -n 5 "ssh user@your-vps-ip 'cat binance-bot/bot_status.json'"
```
这会每 5 秒刷新一次，显示如下信息：
```json
{
  "status": "running",
  "last_update": "2025-01-01 12:30:45",
  "progress": {
    "current": 15,
    "total": 150,
    "percent": 10.0
  },
  "current_task": "Processing DOGE/USDT",
  "stats": {
    "trends_found": 120
  },
  "performance": {
    "elapsed_time": "300.5s",
    "eta": "45.0m"
  }
}
```

### 方法 B: 使用 Python 脚本 (更美观)
如果你想要一个进度条，可以在本地保存以下脚本为 `monitor_remote.py`，然后运行它。

```python
import subprocess
import json
import time
import sys

# 配置你的服务器信息
REMOTE_HOST = "user@your-vps-ip"  # <--- 修改这里
REMOTE_PATH = "binance-bot/bot_status.json"

def get_status():
    try:
        result = subprocess.run(
            ["ssh", REMOTE_HOST, f"cat {REMOTE_PATH}"], 
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            return json.loads(result.stdout)
    except Exception:
        pass
    return None

print(f"Connecting to {REMOTE_HOST}...")
while True:
    status = get_status()
    if status:
        # 清屏
        print("\033[H\033[J", end="")
        p = status['progress']
        bar_len = 30
        filled = int(bar_len * p['percent'] / 100)
        bar = '█' * filled + '-' * (bar_len - filled)
        
        print(f"=== Binance Bot Remote Monitor ===")
        print(f"Status: {status['status'].upper()}")
        print(f"Update: {status['last_update']}")
        print(f"Task:   {status['current_task']}")
        print(f"Trends: {status['stats']['trends_found']}")
        print(f"\nProgress: [{bar}] {p['percent']}% ({p['current']}/{p['total']})")
        print(f"Elapsed:  {status['performance']['elapsed_time']}")
        print(f"ETA:      {status['performance']['eta']}")
        
        if status['status'] == 'completed':
            print("\nDone! Please download results_trends.csv")
            break
    else:
        print("Waiting for connection...")
        
    time.sleep(5)
```
