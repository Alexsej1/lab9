import hashlib
import hmac
import json
import os

import httpx
import jwt
from db import (
    create_marketing,
    create_product,
    get_marketings,
    get_product_by_id,
    get_products,
)
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.security import HTTPBearer
from pydantic import BaseModel

app = FastAPI()
SECRET_KEY = os.getenv("SECRET_KEY", "secret")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "secret")
WEBHOOK_MARKETING = os.getenv(
    "WEBHOOK_MARKETING", "http://localhost:8000/webhook/marketing"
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


@app.get("/products")
async def products(user=Depends(verify_jwt_token)):
    return await get_products()


@app.get("/products/{id}")
async def product(id: int, user=Depends(verify_jwt_token)):
    return await get_product_by_id(id)


class CreateProduct(BaseModel):
    name: str
    price: float
    category: str


@app.post("/products")
async def create(req: CreateProduct, user=Depends(verify_jwt_token)):
    product = await create_product(req.name, req.price, req.category)
    webhook_payload = {"product_id": product.id}

    body = json.dumps(webhook_payload, separators=(",", ":"), sort_keys=True).encode()
    signature = hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()

    async with httpx.AsyncClient() as client:
        try:
            await client.post(
                f"{WEBHOOK_MARKETING}",
                content=body,
                headers={
                    "Content-Type": "application/json",
                    "X-Signature": f"sha256={signature}",
                },
                timeout=10.0,
            )
        except Exception as e:
            print(f"Failed to send webhook: {e}")


@app.get("/marketing")
async def marketing(user=Depends(verify_jwt_token)):
    return await get_marketings()


@app.post("/webhook/marketing")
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
        await create_marketing(payload_dict.product_id)
        return {"status": "success"}
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
