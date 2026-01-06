import json
import os
import hashlib
import streamlit as st

USERS_FILE = "config/users.json"
DEFAULT_USER_PASS = "fa9083"

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def load_users():
    if not os.path.exists(USERS_FILE):
        return {}
    try:
        with open(USERS_FILE, 'r') as f:
            return json.load(f)
    except:
        return {}

def save_users(users):
    os.makedirs(os.path.dirname(USERS_FILE), exist_ok=True)
    with open(USERS_FILE, 'w') as f:
        json.dump(users, f, indent=4)

def init_auth():
    """Initialize auth system. Returns True if admin setup is needed."""
    users = load_users()
    if "admin" not in users:
        return True # Admin needs to be set up
    return False

def create_admin(password):
    users = load_users()
    users["admin"] = {
        "password_hash": hash_password(password),
        "role": "admin",
        "first_login": False
    }
    save_users(users)

def verify_login(username, password):
    users = load_users()
    if username not in users:
        return False, "User not found"
    
    user = users[username]
    if user["password_hash"] == hash_password(password):
        return True, "Success"
    else:
        return False, "Invalid password"

def change_password(username, new_password):
    users = load_users()
    if username in users:
        users[username]["password_hash"] = hash_password(new_password)
        users[username]["first_login"] = False
        save_users(users)
        return True
    return False

def add_user(username, role="user"):
    users = load_users()
    if username in users:
        return False, "User already exists"
    
    users[username] = {
        "password_hash": hash_password(DEFAULT_USER_PASS),
        "role": role,
        "first_login": True # New users must change password
    }
    save_users(users)
    return True, f"User {username} added with default password: {DEFAULT_USER_PASS}"

def get_user_role(username):
    users = load_users()
    return users.get(username, {}).get("role", "user")

def is_first_login(username):
    users = load_users()
    return users.get(username, {}).get("first_login", False)
