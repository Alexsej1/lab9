import hashlib
import hmac
import json
import os
from contextlib import asynccontextmanager
from typing import Optional

import grpc
import httpx
import jwt
import product_pb2
import product_pb2_grpc
import user_pb2
import user_pb2_grpc
from db import create_inventory, get_inventory, init_db, update_inventory_quantity
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from faststream.rabbit import RabbitBroker
from pydantic import BaseModel

RABBIT_URL = os.getenv("RABBIT_URL", "amqp://guest:guest@localhost:5672/")
SECRET_KEY = os.getenv("SECRET_KEY", "secret")
USER_GRPC_URL = os.getenv("USER_GRPC_URL", "localhost:50050")
PRODUCT_GRPC_URL = os.getenv("PRODUCT_GRPC_URL", "localhost:50051")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "secret")
WEBHOOK_NOTIFICATION = os.getenv(
    "WEBHOOK_NOTIFICATION", "http://localhost:8000/webhook/notification"
)
security = HTTPBearer()

broker = RabbitBroker(url=RABBIT_URL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await broker.start()
    print("Initializing events database...")
    await init_db()
    print("Events database initialized")
    yield
    print("Events service shutdown")
    await broker.stop()


def verify_jwt_token(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
):
    try:
        if not credentials:
            raise HTTPException(
                status_code=401, detail="Missing authorization credentials"
            )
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


app = FastAPI(lifespan=lifespan)


@app.get("/inventory")
async def inventory(user=Depends(verify_jwt_token)):
    user_id = int(user["sub"])
    return await get_inventory(user_id)


class CreateInventory(BaseModel):
    product_id: int
    quantity: int
    threshold: int


@app.post("/inventory")
async def create(req: CreateInventory, user=Depends(verify_jwt_token)):
    # JWT 'sub' is a string, convert to int for database and gRPC calls
    user_id = int(user["sub"])
    async with grpc.aio.insecure_channel(USER_GRPC_URL) as channel:
        user_stub = user_pb2_grpc.UserServiceStub(channel)
        response = user_stub.GetUserById(user_pb2.GetUserByIdRequest(id=user_id))
        print(response)

    async with grpc.aio.insecure_channel(PRODUCT_GRPC_URL) as channel:
        product_stub = product_pb2_grpc.ProductServiceStub(channel)
        product = product_stub.GetProductById(
            product_pb2.GetProductByIdRequest(id=req.product_id)
        )
        print(product)

    inventory = await create_inventory(
        user_id=user_id,
        product_id=req.product_id,
        quantity=req.quantity,
        threshold=req.threshold,
    )

    return inventory


class UpdateInventory(BaseModel):
    quantity: int


@app.patch("/inventory/{id}")
async def update_inventory(
    id: int, req: UpdateInventory, user=Depends(verify_jwt_token)
):
    email = user["email"]

    inventory = await update_inventory_quantity(id=id, quantity=req.quantity)
    if not inventory:
        raise HTTPException(status_code=404, detail="Inventory not found")

    if req.quantity <= inventory.threshold:
        webhook_payload = {
            "inventory_id": inventory.id,
            "message": "Inventory low stock",
            "email": email,
        }

        await broker.publish(
            webhook_payload,
            queue="inventory_low_stock",
        )

        body = json.dumps(
            webhook_payload, separators=(",", ":"), sort_keys=True
        ).encode()
        signature = hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()

        async with httpx.AsyncClient() as client:
            try:
                await client.post(
                    f"{WEBHOOK_NOTIFICATION}",
                    content=body,
                    headers={
                        "Content-Type": "application/json",
                        "X-Signature": f"sha256={signature}",
                    },
                    timeout=10.0,
                )
            except Exception as e:
                print(f"Failed to send webhook: {e}")

    return inventory


@broker.subscriber("inventory_low_stock")
async def inventory_low_stock(message: dict) -> None:
    print(f"⚠️ LOW STOCK ALERT: {message}")


@app.post("/webhook/notifications")
async def handle_notifications_webhook(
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
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    print(f"⚠️ LOW STOCK ALERT IN WEBHOOK: {payload_dict}")
    return {"status": "success"}
