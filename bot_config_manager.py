import os
import json
import glob

CONFIG_ROOT = "config"
MAX_BOTS_PER_USER = 3

def get_user_dir(user):
    d = os.path.join(CONFIG_ROOT, user)
    os.makedirs(d, exist_ok=True)
    return d

def load_keys(user):
    path = os.path.join(get_user_dir(user), "keys.json")
    
    # In-memory keys
    keys = {}
    
    # 1. Inject default paper trading account
    keys["paper_trading"] = {
        "api_key": "PAPER_TRADING_KEY",
        "secret_key": "PAPER_TRADING_SECRET",
        "is_paper": True
    }
    
    if os.path.exists(path):
        try:
            with open(path, 'r') as f:
                data = json.load(f)
                
            # Migration: Handle legacy flat format
            if "api_key" in data and isinstance(data["api_key"], str):
                migrated_data = {
                    "default": {
                        "api_key": data["api_key"],
                        "secret_key": data.get("secret_key", "")
                    }
                }
                # Save migrated data back
                with open(path, 'w') as f:
                    json.dump(migrated_data, f, indent=4)
                keys.update(migrated_data)
            else:
                keys.update(data)
        except:
            pass
            
    return keys

def save_key(user, alias, api_key, secret):
    keys = load_keys(user)
    keys[alias] = {
        "api_key": api_key,
        "secret_key": secret
    }
    with open(os.path.join(get_user_dir(user), "keys.json"), 'w') as f:
        json.dump(keys, f, indent=4)

def delete_key(user, alias):
    keys = load_keys(user)
    if alias in keys:
        del keys[alias]
        with open(os.path.join(get_user_dir(user), "keys.json"), 'w') as f:
            json.dump(keys, f, indent=4)
        return True
    return False

def get_user_bots(user):
    user_dir = get_user_dir(user)
    files = glob.glob(os.path.join(user_dir, "*.json"))
    bots = []
    for f in files:
        if f.endswith("keys.json"): continue
        bot_id = os.path.splitext(os.path.basename(f))[0]
        try:
            with open(f, 'r') as bf:
                conf = json.load(bf)
            bots.append({
                "id": bot_id,
                "config": conf,
                "file_path": f
            })
        except:
            pass
    return bots

def create_bot_config(user, bot_id, key_alias, strategy_name, strategy_params, risk_params):
    # Check limit
    current_bots = get_user_bots(user)
    if len(current_bots) >= MAX_BOTS_PER_USER:
        return False, f"Max limit of {MAX_BOTS_PER_USER} bots reached."
    
    # Check if ID exists
    path = os.path.join(get_user_dir(user), f"{bot_id}.json")
    if os.path.exists(path):
        return False, f"Bot ID '{bot_id}' already exists."
    
    # Validate Key
    keys = load_keys(user)
    if key_alias not in keys:
        return False, "Invalid API Key alias."
    
    # Check if Key is used by another bot (Optional, user said 1 key = 1 bot)
    for bot in current_bots:
        if bot['config'].get('api_key_alias') == key_alias:
            return False, f"API Key '{key_alias}' is already used by bot '{bot['id']}'"

    # Force settings for paper trading
    is_dry_run = False
    if key_alias == "paper_trading":
        is_dry_run = True

    config = {
        "owner": user,
        "api_key_alias": key_alias,
        "strategy": {
            "name": strategy_name,
            "params": strategy_params
        },
        "risk_control": risk_params,
        "settings": {
            "dry_run": is_dry_run,
            "is_sandbox": False
        }
    }
    
    try:
        with open(path, 'w') as f:
            json.dump(config, f, indent=4)
        return True, "Bot created successfully"
    except Exception as e:
        return False, str(e)

def delete_bot(user, bot_id):
    path = os.path.join(get_user_dir(user), f"{bot_id}.json")
    if os.path.exists(path):
        os.remove(path)
        return True
    return False
