import os
from datetime import datetime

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


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    price: Mapped[float]
    category: Mapped[str]


class Marketing(Base):
    __tablename__ = "marketing"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int]
    timestamp: Mapped[datetime] = mapped_column(default=datetime.now)


async def get_product_by_id(id: int) -> Product | None:
    async with db_session() as session:
        product = await session.get(Product, id)
        return product


async def create_product(name: str, price: float, category: str) -> Product:
    async with db_session() as session:
        product = Product(name=name, price=price, category=category)
        session.add(product)
        await session.commit()
        return product


async def get_products() -> list[Product]:
    async with db_session() as session:
        products = await session.execute(Product.select())
        return products.scalars().all()


async def create_marketing(product_id: int):
    async with db_session() as session:
        marketing = Marketing(product_id=product_id)
        session.add(marketing)
        await session.commit()
        return marketing


async def get_marketings():
    async with db_session() as session:
        marketings = await session.execute(Marketing.select())
        return marketings.scalars().all()
