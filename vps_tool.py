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
SSH_KEY = "/Users/w2/.ssh/vultr_key"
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

def check_status():
    """检查运行状态"""
    print(f"Checking status on {VPS_IP}...")
    
    # 获取 bot_status.json 和 进程信息
    cmd = f"cat {REMOTE_DIR}/bot_status.json && echo '---PROCESS---' && ps aux | grep main.py | grep -v grep"
    stdout, stderr, code = run_ssh_command(cmd)
    
    if code != 0:
        print(f"Error checking status: {stderr}")
        return

    parts = stdout.split('---PROCESS---')
    json_str = parts[0].strip()
    process_info = parts[1].strip() if len(parts) > 1 else ""

    # 解析 JSON 状态
    try:
        if json_str:
            status = json.loads(json_str)
            print("\n" + "="*50)
            print(f"STATUS: {status.get('status', 'Unknown').upper()}")
            print(f"Update: {status.get('last_update', 'N/A')}")
            
            prog = status.get('progress', {})
            p_curr = prog.get('current', 0)
            p_total = prog.get('total', 0)
            p_pct = prog.get('percent', 0)
            print(f"Progress: [{('#'*int(p_pct//5)).ljust(20)}] {p_pct}% ({p_curr}/{p_total})")
            
            stats = status.get('stats', {})
            print(f"Trends Found: {stats.get('trends_found', 0)}")
            
            perf = status.get('performance', {})
            print(f"Elapsed: {perf.get('elapsed_time', 'N/A')} | ETA: {perf.get('eta', 'N/A')}")
            print("="*50 + "\n")
        else:
            print("No status file found.")
    except json.JSONDecodeError:
        print("Invalid status file format.")
        print("Raw output:", json_str)

    # 显示进程状态
    if process_info:
        print("Process is RUNNING:")
        print(process_info)
    else:
        print("Process is NOT running (or completed/failed).")

    # 获取日志尾部
    print("\nRecent Logs:")
    log_out, _, _ = run_ssh_command(f"tail -n 5 {REMOTE_DIR}/run.log")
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

def main():
    parser = argparse.ArgumentParser(description="VPS Manager for Binance Bot")
    parser.add_argument('action', choices=['check', 'pull', 'pull-data'], help='Action to perform')
    
    args = parser.parse_args()
    
    if args.action == 'check':
        check_status()
    elif args.action == 'pull':
        pull_results()
    elif args.action == 'pull-data':
        pull_data()

if __name__ == "__main__":
    main()
