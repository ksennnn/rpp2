import os
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import ForeignKey, Integer, String, Numeric, DateTime, select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/food_delivery")
engine = create_async_engine(DATABASE_URL, echo=True, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

class Base(DeclarativeBase): pass

class RestaurantModel(Base):
    __tablename__ = "restaurants"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    address: Mapped[str] = mapped_column(String(300), nullable=False)

class DishModel(Base):
    __tablename__ = "dishes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

class OrderModel(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"), nullable=False)
    customer_name: Mapped[str] = mapped_column(String(200), nullable=False)
    delivery_address: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="CREATED", index=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

class OrderItemModel(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    dish_id: Mapped[int] = mapped_column(ForeignKey("dishes.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

async def get_session():
    async with SessionLocal() as session:
        yield session

async def get_restaurant(id: int):
    async with SessionLocal() as s:
        return await s.get(RestaurantModel, id)
async def get_dish(id: int):
    async with SessionLocal() as s:
        return await s.get(DishModel, id)
async def get_order(id: int):
    async with SessionLocal() as s:
        return await s.get(OrderModel, id)
async def get_items(order_id: int):
    async with SessionLocal() as s:
        return list((await s.scalars(select(OrderItemModel).where(OrderItemModel.order_id == order_id))).all())
async def list_dishes(restaurant_id: int):
    async with SessionLocal() as s:
        return list((await s.scalars(select(DishModel).where(DishModel.restaurant_id == restaurant_id).order_by(DishModel.id))).all())
async def get_restaurants(ids: list[int]):
    if not ids:
        return {}
    async with SessionLocal() as s:
        rows = (await s.scalars(select(RestaurantModel).where(RestaurantModel.id.in_(ids)))).all()
        return {x.id: x for x in rows}
async def get_dishes(ids: list[int]):
    if not ids:
        return {}
    async with SessionLocal() as s:
        rows = (await s.scalars(select(DishModel).where(DishModel.id.in_(ids)))).all()
        return {x.id: x for x in rows}
async def get_items_by_orders(order_ids: list[int]):
    if not order_ids:
        return {}
    async with SessionLocal() as s:
        rows = (await s.scalars(select(OrderItemModel).where(OrderItemModel.order_id.in_(order_ids)).order_by(OrderItemModel.id))).all()
        result = {oid: [] for oid in order_ids}
        for row in rows: result[row.order_id].append(row)
        return result
async def list_orders(status: str | None = None):
    async with SessionLocal() as s:
        q = select(OrderModel)
        if status: q = q.where(OrderModel.status == status)
        return list((await s.scalars(q.order_by(OrderModel.created_at.desc()))).all())

async def insert_order(session: AsyncSession, order: OrderModel, items: list[OrderItemModel]):
    session.add(order)
    await session.flush()
    for item in items:
        item.order_id = order.id
        session.add(item)
    await session.commit()
    await session.refresh(order)
    return order

async def save_order(order: OrderModel):
    async with SessionLocal() as s:
        await s.merge(order)
        await s.commit()

async def list_restaurants():
    async with SessionLocal() as s:
        return list((await s.scalars(select(RestaurantModel).order_by(RestaurantModel.id))).all())
