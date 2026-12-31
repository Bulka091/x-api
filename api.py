from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx
import os

app = FastAPI(title="X VPN Admin API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ⚠️ ЗАМЕНИ НА СВОИ ДАННЫЕ С JSONBIN.IO
BIN_ID = "6b35dbd427a63f3294e4bded"
API_KEY = "$2a$10$0a3Y3cgPijEQJPiyIydIweRhHVC7uphfvSGOQNZ7XmvWHikXEvY5e"
BIN_URL = f"https://api.jsonbin.io/v3/b/{BIN_ID}"

HEADERS = {
    "X-Master-Key": API_KEY,
    "Content-Type": "application/json"
}

# Кэш данных в памяти (для скорости)
_data_cache = None


async def load_data() -> dict:
    """Загружает данные с JSONBin.io"""
    global _data_cache
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{BIN_URL}/latest", headers=HEADERS, timeout=10.0)
            response.raise_for_status()
            data = response.json().get('record', {})
            _data_cache = data
            return data
    except Exception as e:
        print(f"❌ Ошибка загрузки с JSONBin: {e}")
        # Возвращаем кэш или дефолт
        if _data_cache:
            return _data_cache
        return {
            "admins": [{"id": "9154946037", "name": "Владелец", "role": "Владелец"}],
            "users": []
        }


async def save_data(data: dict):
    """Сохраняет данные на JSONBin.io"""
    global _data_cache
    _data_cache = data
    try:
        async with httpx.AsyncClient() as client:
            response = await client.put(BIN_URL, json=data, headers=HEADERS, timeout=10.0)
            response.raise_for_status()
            return True
    except Exception as e:
        print(f"❌ Ошибка сохранения на JSONBin: {e}")
        return False


# ========== АДМИНЫ ==========

@app.get("/admins")
async def get_admins():
    data = await load_data()
    return {"admins": data.get("admins", [])}


class AdminAdd(BaseModel):
    id: str
    name: str


@app.post("/admins")
async def add_admin(admin: AdminAdd):
    data = await load_data()
    admins = data.get("admins", [])
    
    if any(a['id'] == admin.id for a in admins):
        raise HTTPException(status_code=400, detail="Уже существует")
    
    admins.append({"id": admin.id, "name": admin.name, "role": "Админ"})
    data["admins"] = admins
    
    await save_data(data)
    return {"success": True, "admin": {"id": admin.id, "name": admin.name, "role": "Админ"}}


OWNER_ID = "9154946037"

@app.delete("/admins/{admin_id}")
async def delete_admin(admin_id: str, by: str = None):
    if admin_id == OWNER_ID:
        raise HTTPException(status_code=403, detail="Владелец не может быть удалён!")
    if by and admin_id == by:
        raise HTTPException(status_code=403, detail="Вы не можете удалить сами себя!")
    
    data = await load_data()
    admins = data.get("admins", [])
    
    admin = next((a for a in admins if a['id'] == admin_id), None)
    if not admin:
        raise HTTPException(status_code=404, detail="Не найден")
    
    admins = [a for a in admins if a['id'] != admin_id]
    data["admins"] = admins
    
    await save_data(data)
    return {"success": True, "removed": admin}


# ========== ПОЛЬЗОВАТЕЛИ ==========

class UserAdd(BaseModel):
    id: str
    name: str = ""


@app.get("/users")
async def get_users():
    data = await load_data()
    return {"users": data.get("users", [])}


@app.post("/users")
async def add_user(user: UserAdd):
    data = await load_data()
    users = data.get("users", [])
    
    existing = next((u for u in users if u['id'] == user.id), None)
    
    if existing:
        if user.name:
            existing['name'] = user.name
            await save_data(data)
        return {"success": True, "message": "Обновлён"}
    
    users.append({"id": user.id, "name": user.name or ""})
    data["users"] = users
    
    await save_data(data)
    return {"success": True, "user": {"id": user.id, "name": user.name}}


@app.get("/")
def root():
    return {"status": "ok", "service": "X VPN Admin API (JSONBin)"}
