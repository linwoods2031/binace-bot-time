import argparse
import subprocess
import json
import time
import os
import sys
from datetime import datetime

# 配置信息
VPS_IP = "45.76.50.12"
VPS_USER = "root"
# SSH_KEY = "/Users/w2/.ssh/vultr_key"
SSH_KEY = os.path.expanduser("~/.ssh/id_rsa")
REMOTE_DIR = "/root/projects/binance-bot"

def run_ssh_command(cmd):
    """运行远程 SSH 命令"""
    ssh_cmd = [
        "ssh",
        "-i", SSH_KEY,
        "-o", "StrictHostKeyChecking=no",
        f"{VPS_USER}@{VPS_IP}",
        cmd
    ]
    try:
        result = subprocess.run(ssh_cmd, capture_output=True, text=True)
        return result.stdout, result.stderr, result.returncode
    except Exception as e:
        return None, str(e), -1

def check_status(name="main"):
    """检查运行状态"""
    print(f"Checking status for '{name}' on {VPS_IP}...")
    
    env_file = ".env" if name == "main" else f".env.{name}"
    log_file = "run.log" if name == "main" else f"run_{name}.log"
    
    # 检查进程 (精确匹配 env 文件)
    # 注意：在 grep 中转义点号，并确保匹配完整参数
    grep_pattern = f"live_grid_bot.py --env {env_file}"
    if name == "main":
         # 对于 main，排除 .env.sub1 等情况，确保后面有空格或者是行尾
         # 但由于 nohup 命令后面通常有重定向，所以匹配 " .env " 或者 " .env>" 等
         # 简单起见，我们假设 --env .env 后面会有空格
         grep_pattern = f"live_grid_bot.py --env {env_file} "
    
    cmd = f"ps aux | grep '{grep_pattern}' | grep -v grep"
    stdout, stderr, code = run_ssh_command(cmd)
    
    # 显示进程状态
    if code == 0 and stdout.strip():
        print("Process is RUNNING:")
        print(stdout)
    else:
        print("Process is NOT running (or completed/failed).")

    # 获取日志尾部
    print(f"\nRecent Logs ({log_file}):")
    log_out, _, _ = run_ssh_command(f"tail -n 20 {REMOTE_DIR}/{log_file}")
    print(log_out)

def pull_results():
    """拉取结果文件 (不包含 K 线数据)"""
    print("Pulling results files...")
    files_to_pull = ["results_trends.csv", "bot_status.json", "run.log"]
    
    for f in files_to_pull:
        cmd = [
            "scp",
            "-i", SSH_KEY,
            "-o", "StrictHostKeyChecking=no",
            f"{VPS_USER}@{VPS_IP}:{REMOTE_DIR}/{f}",
            "."
        ]
        print(f"Downloading {f}...")
        subprocess.run(cmd)
    
    print("Done. Check local directory.")

def pull_data():
    """拉取所有数据 (包含 data 目录)"""
    print("Pulling ALL data (including K-lines)... This may take a while.")
    cmd = [
        "rsync",
        "-avz",
        "-e", f"ssh -i {SSH_KEY} -o StrictHostKeyChecking=no",
        f"{VPS_USER}@{VPS_IP}:{REMOTE_DIR}/data/",
        "data/"
    ]
    subprocess.run(cmd)
    print("Data sync complete.")

def deploy():
    """部署代码到 VPS"""
    print(f"🚀 Deploying to {VPS_IP}...")
    
    # 1. Ensure remote directory exists
    print("-> Creating remote directory...")
    run_ssh_command(f"mkdir -p {REMOTE_DIR}")
    
    # 2. Upload files (including all .env files)
    files = ["live_grid_bot.py", "main.py", "requirements.txt", "config.json"]
    # Find all .env files locally
    env_files = [f for f in os.listdir('.') if f.startswith('.env')]
    files.extend(env_files)
    
    # Upload directories (utils, modules) for full backtest support
    directories = ["utils", "modules"]
    for d in directories:
        if os.path.exists(d):
            print(f"-> Uploading directory {d}...")
            cmd = [
                "scp",
                "-r",
                "-i", SSH_KEY,
                "-o", "StrictHostKeyChecking=no",
                d,
                f"{VPS_USER}@{VPS_IP}:{REMOTE_DIR}/"
            ]
            subprocess.run(cmd)
    
    for f in files:
        if not os.path.exists(f):
            print(f"⚠️ Warning: Local file {f} not found. Skipping.")
            continue
            
        print(f"-> Uploading {f}...")
        cmd = [
            "scp",
            "-i", SSH_KEY,
            "-o", "StrictHostKeyChecking=no",
            f,
            f"{VPS_USER}@{VPS_IP}:{REMOTE_DIR}/{f}"
        ]
        ret = subprocess.run(cmd)
        if ret.returncode != 0:
            print(f"❌ Failed to upload {f}")
            return

    print("✅ Deployment files uploaded.")

def start_bot(name="main"):
    """在 VPS 上启动 Bot"""
    print(f"🔌 Starting Bot '{name}' on {VPS_IP}...")
    
    env_file = ".env" if name == "main" else f".env.{name}"
    log_file = "run.log" if name == "main" else f"run_{name}.log"
    
    # 1. Install dependencies (only needed once, but safe to run)
    print("-> Checking dependencies...")
    # Add --break-system-packages to bypass PEP 668 on modern Linux
    run_ssh_command(f"cd {REMOTE_DIR} && pip3 install -r requirements.txt --break-system-packages")
        
    # 2. Kill existing specific instance
    print(f"-> Stopping existing instance '{name}'...")
    
    # 使用 --name 标签进行精确查杀
    pkill_pattern = f"python3 live_grid_bot.py .* --name {name}"
    run_ssh_command(f"pkill -f '{pkill_pattern}'")
    
    # 兼容旧版本：如果找不到带 name 的进程，尝试通过 env 查杀 (仅针对 main)
    if name == "main":
         # 匹配以 .env 结尾的进程 (防止匹配 .env.sub1)
         run_ssh_command("pkill -f 'python3 live_grid_bot.py --env .env$'")
    
    time.sleep(2)
    
    # 3. Start new bot (nohup)
    print(f"-> Starting new instance '{name}' using {env_file}...")
    
    # 添加 --name 参数以便于管理
    start_cmd = f"cd {REMOTE_DIR} && nohup python3 live_grid_bot.py --env {env_file} --name {name} > {log_file} 2>&1 < /dev/null & echo 'Bot Launched'"
    run_ssh_command(start_cmd)
    
    print("✅ Start command issued. Checking status in 5 seconds...")
    time.sleep(5)
    
    # 4. Verify
    check_status(name)

def main():
    parser = argparse.ArgumentParser(description="VPS Manager for Binance Bot")
    parser.add_argument('action', choices=['check', 'pull', 'pull-data', 'deploy', 'start'], help='Action to perform')
    parser.add_argument('--name', type=str, default='main', help='Instance name (default: main). Use "sub1" for .env.sub1')
    
    args = parser.parse_args()
    
    if args.action == 'check':
        check_status(args.name)
    elif args.action == 'pull':
        pull_results()
    elif args.action == 'pull-data':
        pull_data()
    elif args.action == 'deploy':
        deploy()
    elif args.action == 'start':
        start_bot(args.name)

if __name__ == "__main__":
    main()
