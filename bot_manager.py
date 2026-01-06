import argparse
import os
import sys
import json
import glob
import subprocess
import signal
import time
import hashlib

CONFIG_ROOT = "config"

def get_config_path(user, bot_id):
    return os.path.join(CONFIG_ROOT, user, f"{bot_id}.json")

def get_lock_file(config_path):
    abs_path = os.path.abspath(config_path)
    config_hash = hashlib.md5(abs_path.encode()).hexdigest()
    return f"/tmp/bot_{config_hash}.lock"

def is_process_running(pid):
    """Check if PID exists and is running."""
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True

def cmd_start(args):
    user = args.user
    bot_id = args.bot_id
    
    config_path = get_config_path(user, bot_id)
    if not os.path.exists(config_path):
        print(f"❌ Config not found: {config_path}")
        return

    # Check lock
    lock_file = get_lock_file(config_path)
    if os.path.exists(lock_file):
        try:
            with open(lock_file, 'r') as f:
                pid = int(f.read().strip())
            if is_process_running(pid):
                print(f"⚠️ Bot is already running (PID: {pid})")
                return
            else:
                print(f"⚠️ Stale lock file found. Cleaning up...")
                os.remove(lock_file)
        except Exception:
            pass # Ignore errors reading lock file

    print(f"🚀 Starting bot {bot_id} for user {user}...")
    log_file = f"logs/{user}_{bot_id}.log"
    os.makedirs("logs", exist_ok=True)
    
    cmd = f"nohup python3 live_grid_bot.py --config {config_path} > {log_file} 2>&1 &"
    subprocess.run(cmd, shell=True)
    print(f"✅ Bot started! Log: {log_file}")

def cmd_stop(args):
    user = args.user
    bot_id = args.bot_id
    config_path = get_config_path(user, bot_id)
    lock_file = get_lock_file(config_path)
    
    if not os.path.exists(lock_file):
        print(f"⚠️ Bot is not running (Lock file missing)")
        return
        
    try:
        with open(lock_file, 'r') as f:
            pid = int(f.read().strip())
        
        print(f"🛑 Stopping bot (PID: {pid})...")
        os.kill(pid, signal.SIGTERM)
        
        # Wait for process to exit
        for _ in range(10):
            if not is_process_running(pid):
                print("✅ Bot stopped successfully.")
                return
            time.sleep(0.5)
            
        print("⚠️ Bot did not stop gracefully. Forcing kill...")
        os.kill(pid, signal.SIGKILL)
        print("💀 Bot killed.")
        
    except Exception as e:
        print(f"❌ Error stopping bot: {e}")

def cmd_status(args):
    print(f"{'USER':<15} {'BOT_ID':<20} {'PID':<10} {'STATUS':<10}")
    print("-" * 60)
    
    users = [d for d in os.listdir(CONFIG_ROOT) if os.path.isdir(os.path.join(CONFIG_ROOT, d))]
    
    for user in users:
        user_dir = os.path.join(CONFIG_ROOT, user)
        bot_files = glob.glob(os.path.join(user_dir, "*.json"))
        
        for bot_file in bot_files:
            if bot_file.endswith("keys.json"): continue
            
            bot_id = os.path.splitext(os.path.basename(bot_file))[0]
            lock_file = get_lock_file(bot_file)
            
            status = "STOPPED"
            pid = "-"
            
            if os.path.exists(lock_file):
                try:
                    with open(lock_file, 'r') as f:
                        pid_val = int(f.read().strip())
                    if is_process_running(pid_val):
                        status = "RUNNING 🟢"
                        pid = str(pid_val)
                    else:
                        # Stale lock means process crashed or stopped but lock remains
                        # But in our design, OS releases lock, but file remains.
                        # We need to check if we can acquire lock.
                        try:
                            # Try to acquire non-blocking lock to see if it's free
                            with open(lock_file, 'r+') as lf:
                                try:
                                    import fcntl
                                    fcntl.lockf(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
                                    # If we got here, lock is free -> Process dead
                                    status = "STOPPED" 
                                    fcntl.lockf(lf, fcntl.LOCK_UN)
                                except IOError:
                                    # Lock held by someone else -> Running
                                    status = "RUNNING 🟢"
                                    pid = str(pid_val)
                        except:
                            status = "STOPPED"
                except:
                    status = "ERROR ❌"
            
            print(f"{user:<15} {bot_id:<20} {pid:<10} {status:<10}")

def main():
    parser = argparse.ArgumentParser(description="Multi-User Bot Manager")
    subparsers = parser.add_subparsers(dest='command', required=True)
    
    # Start
    p_start = subparsers.add_parser('start', help='Start a bot')
    p_start.add_argument('user', help='Username')
    p_start.add_argument('bot_id', help='Bot ID (filename without .json)')
    p_start.set_defaults(func=cmd_start)
    
    # Stop
    p_stop = subparsers.add_parser('stop', help='Stop a bot')
    p_stop.add_argument('user', help='Username')
    p_stop.add_argument('bot_id', help='Bot ID')
    p_stop.set_defaults(func=cmd_stop)
    
    # Status
    p_status = subparsers.add_parser('status', help='Show all bots status')
    p_status.set_defaults(func=cmd_status)
    
    args = parser.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()