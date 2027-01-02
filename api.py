import os
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import requests

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()

# Проверяем что переменные заданы
if not SUPABASE_URL or not SUPABASE_KEY:
    raise RuntimeError("SUPABASE_URL и SUPABASE_SERVICE_KEY должны быть заданы!")

# Убираем слэш в конце если есть
if SUPABASE_URL.endswith("/"):
    SUPABASE_URL = SUPABASE_URL[:-1]

OWNER_ID = "9154946037"

app = FastAPI(title="X VPN API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- Хелперы для работы с Supabase REST API ----------
def _headers():
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation"
    }

def _get(table: str, select: str = "*", eq: dict = None, order: str = None):
    url = f"{SUPABASE_URL}/rest/v1/{table}"
    params = {"select": select}
    if eq:
        for k, v in eq.items():
            params[k] = f"eq.{v}"
    if order:
        params["order"] = order
    r = requests.get(url, params=params, headers=_headers(), timeout=10)
    if r.status_code >= 400:
        raise HTTPException(r.status_code, f"Supabase error: {r.text}")
    return r.json()

def _insert(table: str, data: dict):
    url = f"{SUPABASE_URL}/rest/v1/{table}"
    r = requests.post(url, json=data, headers=_headers(), timeout=10)
    if r.status_code >= 400:
        raise HTTPException(r.status_code, f"Supabase error: {r.text}")
    return r.json()

def _update(table: str, data: dict, eq_col: str, eq_val):
    url = f"{SUPABASE_URL}/rest/v1/{table}"
    params = {eq_col: f"eq.{eq_val}"}
    r = requests.patch(url, json=data, params=params, headers=_headers(), timeout=10)
    if r.status_code >= 400:
        raise HTTPException(r.status_code, f"Supabase error: {r.text}")
    return r.json()

def _delete(table: str, eq_col: str, eq_val):
    url = f"{SUPABASE_URL}/rest/v1/{table}"
    params = {eq_col: f"eq.{eq_val}"}
    r = requests.delete(url, params=params, headers=_headers(), timeout=10)
    if r.status_code >= 400:
        raise HTTPException(r.status_code, f"Supabase error: {r.text}")
    return r.json()


# ---------- Модели ----------
class AdminIn(BaseModel):
    id: str
    name: str = ""

class PromocodeIn(BaseModel):
    code: str
    discount: int = 0
    type: str = "fixed"
    max_uses: int = 0
    description: str = ""

class PromocodeUpdate(BaseModel):
    discount: Optional[int] = None
    max_uses: Optional[int] = None
    description: Optional[str] = None
    active: Optional[bool] = None

class UserIn(BaseModel):
    id: str
    name: str = ""
    username: Optional[str] = None
    referrer_id: Optional[str] = None

class TopupIn(BaseModel):
    amount: int
    method: str = "СБП"

class ActivateIn(BaseModel):
    user_id: str


# ---------- Health ----------
@app.get("/health")
def health():
    return {"ok": True, "url_len": len(SUPABASE_URL), "url_repr": repr(SUPABASE_URL)}

@app.get("/debug")
def debug():
    """Временная диагностика — после починки удалим"""
    import traceback
    result = {
        "url": repr(SUPABASE_URL),
        "url_len": len(SUPABASE_URL),
        "key_start": SUPABASE_KEY[:15] if SUPABASE_KEY else None,
        "key_len": len(SUPABASE_KEY) if SUPABASE_KEY else 0,
    }
    # Пробуем реальный запрос к Supabase
    try:
        r = requests.get(
            f"{SUPABASE_URL}/rest/v1/admins?select=*",
            headers={
                "apikey": SUPABASE_KEY,
                "Authorization": f"Bearer {SUPABASE_KEY}",
                "Content-Type": "application/json"
            },
            timeout=10
        )
        result["status"] = r.status_code
        result["body"] = r.text[:300]
    except Exception as e:
        result["error"] = str(e)
        result["trace"] = traceback.format_exc()[-500:]
    return result


# ---------- Пользователи ----------
@app.get("/users")
def list_users():
    rows = _get("users", order="created_at.asc")
    return {"users": rows}

@app.post("/users")
def create_user(u: UserIn):
    existing = _get("users", eq={"id": u.id})
    if existing:
        return {"user": existing[0], "created": False}
    row = {"id": u.id, "name": u.name, "username": u.username, "balance": 0}
    if u.referrer_id:
        row["referrer_id"] = u.referrer_id
    data = _insert("users", row)
    return {"user": data[0], "created": True}

@app.get("/users/{user_id}")
def get_user(user_id: str):
    rows = _get("users", eq={"id": user_id})
    if not rows:
        raise HTTPException(404, "Пользователь не найден")
    return {"user": rows[0]}

@app.post("/users/{user_id}/topup")
def topup(user_id: str, t: TopupIn):
    if t.amount < 10:
        raise HTTPException(400, "Минимальная сумма 10 ₽")
    user = _get("users", eq={"id": user_id})
    if not user:
        raise HTTPException(404, "Пользователь не найден")
    new_balance = user[0]["balance"] + t.amount
    _update("users", {"balance": new_balance}, "id", user_id)
    _insert("payments", {"user_id": user_id, "amount": t.amount, "method": t.method})
    return {"balance": new_balance}


# ---------- Администраторы ----------
@app.get("/admins")
def list_admins():
    rows = _get("admins", order="created_at.asc")
    return {"admins": rows}

@app.post("/admins")
def add_admin(a: AdminIn):
    existing = _get("admins", eq={"id": a.id})
    if existing:
        raise HTTPException(409, "Администратор уже существует")
    data = _insert("admins", {"id": a.id, "name": a.name, "role": "Админ"})
    return {"admin": data[0]}

@app.delete("/admins/{admin_id}")
def delete_admin(admin_id: str, by: str = ""):
    if admin_id == OWNER_ID:
        raise HTTPException(403, "Владелец не может быть удалён")
    if by and admin_id == by:
        raise HTTPException(403, "Нельзя удалить самого себя")
    _delete("admins", "id", admin_id)
    return {"ok": True}


# ---------- Промокоды ----------
@app.get("/promocodes")
def list_promocodes():
    rows = _get("promocodes", order="created_at.asc")
    return {"promocodes": rows}

@app.post("/promocodes")
def create_promocode(p: PromocodeIn):
    code = p.code.strip().upper()
    if not code:
        raise HTTPException(400, "Укажите код")
    existing = _get("promocodes", eq={"code": code})
    if existing:
        raise HTTPException(409, "Промокод уже существует")
    data = _insert("promocodes", {
        "code": code, "discount": p.discount, "type": p.type,
        "max_uses": p.max_uses, "description": p.description
    })
    return {"promocode": data[0]}

@app.put("/promocodes/{code}")
def update_promocode(code: str, p: PromocodeUpdate):
    payload = p.model_dump(exclude_none=True)
    if not payload:
        raise HTTPException(400, "Нет данных для обновления")
    data = _update("promocodes", payload, "code", code.upper())
    if not data:
        raise HTTPException(404, "Промокод не найден")
    return {"promocode": data[0]}

@app.delete("/promocodes/{code}")
def delete_promocode(code: str):
    _delete("promocodes", "code", code.upper())
    return {"ok": True}

@app.post("/promocodes/{code}/activate")
def activate_promocode(code: str, a: ActivateIn):
    code = code.upper()
    promo_rows = _get("promocodes", eq={"code": code})
    if not promo_rows or not promo_rows[0].get("active", True):
        return {"status": "not-found"}
    promo = promo_rows[0]
    used = _get("promo_uses", eq={"code": code, "user_id": a.user_id})
    if used:
        return {"status": "used"}
    if promo.get("max_uses", 0) > 0 and promo.get("uses", 0) >= promo["max_uses"]:
        return {"status": "limit"}
    user = _get("users", eq={"id": a.user_id})
    if not user:
        return {"status": "not-found"}
    new_balance = user[0]["balance"] + promo["discount"]
    _insert("promo_uses", {"code": code, "user_id": a.user_id})
    _update("promocodes", {"uses": promo.get("uses", 0) + 1}, "code", code)
    _update("users", {"balance": new_balance}, "id", a.user_id)
    return {"status": "success", "bonus": promo["discount"], "balance": new_balance}
