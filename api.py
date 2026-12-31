from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import json
import os

app = FastAPI(title="X VPN Admin API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

ADMINS_FILE = "admins.json"
USERS_FILE = "users.json"


# ========== АДМИНЫ ==========

def load_admins():
    if os.path.exists(ADMINS_FILE):
        try:
            with open(ADMINS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get('admins', [])
        except:
            pass
    return []


def save_admins(admins):
    with open(ADMINS_FILE, 'w', encoding='utf-8') as f:
        json.dump({"admins": admins}, f, ensure_ascii=False, indent=2)


@app.get("/admins")
def get_admins():
    return {"admins": load_admins()}


class AdminAdd(BaseModel):
    id: str
    name: str


@app.post("/admins")
def add_admin(admin: AdminAdd):
    admins = load_admins()
    if any(a['id'] == admin.id for a in admins):
        raise HTTPException(status_code=400, detail="Уже существует")
    admins.append({"id": admin.id, "name": admin.name, "role": "Админ"})
    save_admins(admins)
    return {"success": True, "admin": {"id": admin.id, "name": admin.name, "role": "Админ"}}


OWNER_ID = "9154946037"

@app.delete("/admins/{admin_id}")
def delete_admin(admin_id: str, by: str = None):
    if admin_id == OWNER_ID:
        raise HTTPException(status_code=403, detail="Владелец не может быть удалён!")
    if by and admin_id == by:
        raise HTTPException(status_code=403, detail="Вы не можете удалить сами себя!")
    
    admins = load_admins()
    admin = next((a for a in admins if a['id'] == admin_id), None)
    if not admin:
        raise HTTPException(status_code=404, detail="Не найден")
    admins = [a for a in admins if a['id'] != admin_id]
    save_admins(admins)
    return {"success": True, "removed": admin}


# ========== ПОЛЬЗОВАТЕЛИ БОТА ==========

def load_users() -> list:
    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get('users', [])
        except:
            pass
    return []


def save_users(users: list):
    with open(USERS_FILE, 'w', encoding='utf-8') as f:
        json.dump({"users": users}, f, ensure_ascii=False, indent=2)


class UserAdd(BaseModel):
    id: str
    name: str = ""  # ← Добавили поле name


@app.get("/users")
def get_users():
    return {"users": load_users()}


@app.post("/users")
def add_user(user: UserAdd):
    """Добавляет/обновляет пользователя. Если имя не пустое — обновляет."""
    users = load_users()
    
    # Ищем существующего пользователя
    existing = next((u for u in users if u['id'] == user.id), None)
    
    if existing:
        # Обновляем имя, если оно передано и не пустое
        if user.name:
            existing['name'] = user.name
            save_users(users)
        return {"success": True, "message": "Обновлён"}
    
    # Добавляем нового
    users.append({"id": user.id, "name": user.name or ""})
    save_users(users)
    return {"success": True, "user": {"id": user.id, "name": user.name}}


@app.get("/")
def root():
    return {"status": "ok", "service": "X VPN Admin API"}
