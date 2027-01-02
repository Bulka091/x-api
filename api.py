import os
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from supabase import create_client, Client

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_SERVICE_KEY"]
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

OWNER_ID = "9154946037"

app = FastAPI(title="X VPN API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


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


# ---------- Пользователи ----------
@app.get("/users")
def list_users():
    rows = supabase.table("users").select("*").order("created_at").execute().data
    return {"users": rows}

@app.post("/users")
def create_user(u: UserIn):
    existing = supabase.table("users").select("*").eq("id", u.id).execute().data
    if existing:
        return {"user": existing[0], "created": False}
    row = {"id": u.id, "name": u.name, "username": u.username, "balance": 0}
    if u.referrer_id:
        row["referrer_id"] = u.referrer_id
    data = supabase.table("users").insert(row).execute().data
    return {"user": data[0], "created": True}

@app.get("/users/{user_id}")
def get_user(user_id: str):
    rows = supabase.table("users").select("*").eq("id", user_id).execute().data
    if not rows:
        raise HTTPException(404, "Пользователь не найден")
    return {"user": rows[0]}

@app.post("/users/{user_id}/topup")
def topup(user_id: str, t: TopupIn):
    if t.amount < 10:
        raise HTTPException(400, "Минимальная сумма 10 ₽")
    user = supabase.table("users").select("*").eq("id", user_id).execute().data
    if not user:
        raise HTTPException(404, "Пользователь не найден")
    new_balance = user[0]["balance"] + t.amount
    supabase.table("users").update({"balance": new_balance}).eq("id", user_id).execute()
    supabase.table("payments").insert({"user_id": user_id, "amount": t.amount, "method": t.method}).execute()
    return {"balance": new_balance}


# ---------- Администраторы ----------
@app.get("/admins")
def list_admins():
    rows = supabase.table("admins").select("*").order("created_at").execute().data
    return {"admins": rows}

@app.post("/admins")
def add_admin(a: AdminIn):
    existing = supabase.table("admins").select("id").eq("id", a.id).execute().data
    if existing:
        raise HTTPException(409, "Администратор уже существует")
    data = supabase.table("admins").insert({"id": a.id, "name": a.name, "role": "Админ"}).execute().data
    return {"admin": data[0]}

@app.delete("/admins/{admin_id}")
def delete_admin(admin_id: str, by: str = ""):
    if admin_id == OWNER_ID:
        raise HTTPException(403, "Владелец не может быть удалён")
    if by and admin_id == by:
        raise HTTPException(403, "Нельзя удалить самого себя")
    res = supabase.table("admins").delete().eq("id", admin_id).execute()
    if not res.data:
        raise HTTPException(404, "Администратор не найден")
    return {"ok": True}


# ---------- Промокоды ----------
@app.get("/promocodes")
def list_promocodes():
    rows = supabase.table("promocodes").select("*").order("created_at").execute().data
    return {"promocodes": rows}

@app.post("/promocodes")
def create_promocode(p: PromocodeIn):
    code = p.code.strip().upper()
    if not code:
        raise HTTPException(400, "Укажите код")
    existing = supabase.table("promocodes").select("code").eq("code", code).execute().data
    if existing:
        raise HTTPException(409, "Промокод уже существует")
    data = supabase.table("promocodes").insert({
        "code": code, "discount": p.discount, "type": p.type,
        "max_uses": p.max_uses, "description": p.description
    }).execute().data
    return {"promocode": data[0]}

@app.put("/promocodes/{code}")
def update_promocode(code: str, p: PromocodeUpdate):
    payload = p.model_dump(exclude_none=True)
    if not payload:
        raise HTTPException(400, "Нет данных для обновления")
    data = supabase.table("promocodes").update(payload).eq("code", code.upper()).execute().data
    if not data:
        raise HTTPException(404, "Промокод не найден")
    return {"promocode": data[0]}

@app.delete("/promocodes/{code}")
def delete_promocode(code: str):
    res = supabase.table("promocodes").delete().eq("code", code.upper()).execute()
    if not res.data:
        raise HTTPException(404, "Промокод не найден")
    return {"ok": True}

@app.post("/promocodes/{code}/activate")
def activate_promocode(code: str, a: ActivateIn):
    code = code.upper()
    promo = supabase.table("promocodes").select("*").eq("code", code).execute().data
    if not promo or not promo[0]["active"]:
        return {"status": "not-found"}
    promo = promo[0]
    used = supabase.table("promo_uses").select("id").eq("code", code).eq("user_id", a.user_id).execute().data
    if used:
        return {"status": "used"}
    if promo["max_uses"] > 0 and promo["uses"] >= promo["max_uses"]:
        return {"status": "limit"}
    user = supabase.table("users").select("*").eq("id", a.user_id).execute().data
    if not user:
        return {"status": "not-found"}
    new_balance = user[0]["balance"] + promo["discount"]
    supabase.table("promo_uses").insert({"code": code, "user_id": a.user_id}).execute()
    supabase.table("promocodes").update({"uses": promo["uses"] + 1}).eq("code", code).execute()
    supabase.table("users").update({"balance": new_balance}).eq("id", a.user_id).execute()
    return {"status": "success", "bonus": promo["discount"], "balance": new_balance}


@app.get("/health")
def health():
    return {"ok": True}
