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
BIN_ID = "ТВОЙ_BIN_ID"
API_KEY = "ТВОЙ_MASTER_KEY"
BIN_URL = f"https://api.jsonbin.io/v3/b/{BIN_ID}"

HEADERS = {
    "X-Master-Key": API_KEY,
    "Content-Type": "application/json"
}

_data_cache = None


async def load_data() -> dict:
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
        if _data_cache:
            return _data_cache
        return {
            "admins": [{"id": "9154946037", "name": "Владелец", "role": "Владелец"}],
            "users": [],
            "promocodes": []
        }


async def save_data(data: dict):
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


# ========== ПРОМОКОДЫ ==========

@app.get("/promocodes")
async def get_promocodes():
    data = await load_data()
    return {"promocodes": data.get("promocodes", [])}


class PromoCodeCreate(BaseModel):
    code: str
    discount: float
    type: str = "percent"  # "percent" или "fixed"
    max_uses: int = 0  # 0 = безлимит
    description: str = ""


@app.post("/promocodes")
async def create_promocode(promo: PromoCodeCreate):
    data = await load_data()
    promocodes = data.get("promocodes", [])
    
    # Проверяем уникальность кода
    code_upper = promo.code.upper()
    if any(p['code'].upper() == code_upper for p in promocodes):
        raise HTTPException(status_code=400, detail="Промокод уже существует")
    
    # Валидация
    if promo.type not in ["percent", "fixed"]:
        raise HTTPException(status_code=400, detail="Тип должен быть 'percent' или 'fixed'")
    
    if promo.type == "percent" and (promo.discount < 0 or promo.discount > 100):
        raise HTTPException(status_code=400, detail="Процент скидки должен быть от 0 до 100")
    
    if promo.type == "fixed" and promo.discount < 0:
        raise HTTPException(status_code=400, detail="Скидка не может быть отрицательной")
    
    new_promo = {
        "code": code_upper,
        "discount": promo.discount,
        "type": promo.type,
        "max_uses": promo.max_uses,
        "uses": 0,
        "active": True,
        "description": promo.description
    }
    
    promocodes.append(new_promo)
    data["promocodes"] = promocodes
    
    await save_data(data)
    return {"success": True, "promocode": new_promo}


class PromoCodeUpdate(BaseModel):
    discount: float = None
    type: str = None
    max_uses: int = None
    active: bool = None
    description: str = None


@app.put("/promocodes/{code}")
async def update_promocode(code: str, update: PromoCodeUpdate):
    data = await load_data()
    promocodes = data.get("promocodes", [])
    
    code_upper = code.upper()
    promo = next((p for p in promocodes if p['code'].upper() == code_upper), None)
    
    if not promo:
        raise HTTPException(status_code=404, detail="Промокод не найден")
    
    if update.discount is not None:
        promo['discount'] = update.discount
    if update.type is not None:
        if update.type not in ["percent", "fixed"]:
            raise HTTPException(status_code=400, detail="Тип должен быть 'percent' или 'fixed'")
        promo['type'] = update.type
    if update.max_uses is not None:
        promo['max_uses'] = update.max_uses
    if update.active is not None:
        promo['active'] = update.active
    if update.description is not None:
        promo['description'] = update.description
    
    data["promocodes"] = promocodes
    await save_data(data)
    
    return {"success": True, "promocode": promo}


@app.delete("/promocodes/{code}")
async def delete_promocode(code: str):
    data = await load_data()
    promocodes = data.get("promocodes", [])
    
    code_upper = code.upper()
    promo = next((p for p in promocodes if p['code'].upper() == code_upper), None)
    
    if not promo:
        raise HTTPException(status_code=404, detail="Промокод не найден")
    
    promocodes = [p for p in promocodes if p['code'].upper() != code_upper]
    data["promocodes"] = promocodes
    
    await save_data(data)
    return {"success": True, "removed": promo}


@app.get("/")
def root():
    return {"status": "ok", "service": "X VPN Admin API (JSONBin)"}
