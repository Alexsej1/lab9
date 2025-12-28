import os

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import Mapped, declarative_base, mapped_column

DB_NAME = os.getenv("DB_NAME", "users")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASS = os.getenv("DB_PASS", "password")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_URL = f"postgresql+asyncpg://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"


engine = create_async_engine(DB_URL)
db_session = async_sessionmaker(engine, expire_on_commit=False)


Base = declarative_base()


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


class Inventory(Base):
    __tablename__ = "inventory"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int]
    product_id: Mapped[int]
    quantity: Mapped[int]
    threshold: Mapped[int]


async def create_inventory(
    user_id: int, product_id: int, quantity: int, threshold: int
) -> Inventory:
    async with db_session() as session:
        inventory = Inventory(
            user_id=user_id,
            product_id=product_id,
            quantity=quantity,
            threshold=threshold,
        )
        session.add(inventory)
        await session.commit()
        return inventory


async def get_inventory(user_id: int) -> Inventory | None:
    async with db_session() as session:
        inventory = await session.get(
            select(Inventory).where(Inventory.user_id == user_id)
        )
        return inventory


async def update_inventory_quantity(id: int, quantity: int) -> Inventory | None:
    async with db_session() as session:
        inventory = await session.get(Inventory, id)
        if not inventory:
            return None
        inventory.quantity = quantity
        await session.commit()
        await session.refresh(inventory)
        return inventory
