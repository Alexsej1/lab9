import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta

import bcrypt
import httpx
import jwt
from db import create_user, get_user_by_email, get_user_by_id
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.security import HTTPBearer
from pydantic import BaseModel

app = FastAPI()

SECRET_KEY = os.getenv("SECRET_KEY", "secret")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "secret")
WEBHOOK_SECURITY = os.getenv(
    "WEBHOOK_SECURITY", "http://localhost:8000/webhook/security"
)

security = HTTPBearer()


def verify_jwt_token(credentials=Depends(security)):
    try:
        token = credentials.credentials
        print(f"Received token: {token}")
        payload = jwt.decode(token, SECRET_KEY, algorithms="HS256")
        print(f"Decoded payload: {payload}")
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.InvalidTokenError as e:
        raise HTTPException(status_code=401, detail=f"Invalid token: {str(e)}")
    except Exception as e:
        raise HTTPException(
            status_code=401, detail=f"Token verification failed: {str(e)}"
        )


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    hashed_password = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed_password.decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_access_token(data: dict):
    data["exp"] = datetime.utcnow() + timedelta(minutes=15)
    return jwt.encode(data, SECRET_KEY, algorithm="HS256")


class UserModel(BaseModel):
    email: str
    password: str


@app.post("/login")
async def login(req: UserModel):
    user = await get_user_by_email(req.email)
    if not user or not verify_password(req.password, user.password):
        webhook_payload = {
            "email": req.email,
            "timestamp": datetime.utcnow().isoformat(),
        }

        body = json.dumps(
            webhook_payload, separators=(",", ":"), sort_keys=True
        ).encode()
        signature = hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()

        async with httpx.AsyncClient() as client:
            try:
                await client.post(
                    f"{WEBHOOK_SECURITY}",
                    content=body,
                    headers={
                        "Content-Type": "application/json",
                        "X-Signature": f"sha256={signature}",
                    },
                    timeout=10.0,
                )
            except Exception as e:
                print(f"Failed to send webhook: {e}")
        return {"message": "Invalid credentials"}

    access_token = create_access_token(data={"sub": str(user.id), "email": user.email})

    return {"access_token": access_token, "token_type": "bearer"}


@app.post("/register")
async def register(req: UserModel):
    user = await get_user_by_email(req.email)
    if user:
        return {"message": "User already exists"}
    hashed_password = hash_password(req.password)
    user = await create_user(req.email, hashed_password)
    return {"message": "User registered successfully"}


@app.post("/me")
async def me(user=Depends(verify_jwt_token)):
    return await get_user_by_id(user.id)


@app.post("/webhook/security")
async def handle_webhook(
    request: Request,
    x_signature: str = Header(..., alias="X-Signature"),
):
    body = await request.body()

    if not x_signature.startswith("sha256="):
        raise HTTPException(status_code=400, detail="Invalid signature format")

    expected_signature = x_signature[len("sha256=") :]
    computed_signature = hmac.new(
        WEBHOOK_SECRET.encode(), body, hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(computed_signature, expected_signature):
        raise HTTPException(status_code=403, detail="Invalid signature")

    try:
        payload_dict = json.loads(body)
        print(f"ERROR ENTERING {payload_dict}")
        return {"status": "success"}
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
