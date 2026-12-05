from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import select
from .db import SessionLocal, RestaurantModel, DishModel, OrderModel, OrderItemModel
from .events import OrderStatusChanged, publish

class NotFound(Exception): pass
class TransitionNotAllowed(Exception): pass
class OrderValidationError(Exception): pass

async def create_order(restaurant_id: int, customer_name: str, delivery_address: str, items: list[dict]):
    if not customer_name.strip() or not delivery_address.strip(): raise OrderValidationError("Имя клиента и адрес доставки обязательны")
    if not 1 <= len(items) <= 10: raise OrderValidationError("Заказ должен содержать от 1 до 10 позиций")
    dish_ids = [int(x["dish_id"]) for x in items]
    quantities = [int(x["quantity"]) for x in items]
    if len(set(dish_ids)) != len(dish_ids): raise OrderValidationError("Одно блюдо нельзя добавлять несколькими позициями")
    if any(q < 1 or q > 20 for q in quantities): raise OrderValidationError("Количество каждой позиции должно быть от 1 до 20")
    async with SessionLocal() as s:
        restaurant = await s.get(RestaurantModel, restaurant_id)
        if not restaurant: raise NotFound(f"Ресторан {restaurant_id} не найден")
        dishes = (await s.scalars(select(DishModel).where(DishModel.id.in_(dish_ids)))).all()
        by_id = {d.id: d for d in dishes}
        if len(by_id) != len(dish_ids): raise NotFound("Одно или несколько блюд не найдены")
        if any(by_id[i].restaurant_id != restaurant_id for i in dish_ids): raise OrderValidationError("Все блюда заказа должны принадлежать выбранному ресторану")
        total = sum((by_id[i].price * q for i, q in zip(dish_ids, quantities)), Decimal("0.00"))
        order = OrderModel(restaurant_id=restaurant_id, customer_name=customer_name, delivery_address=delivery_address, status="CREATED", total=total, created_at=datetime.now(timezone.utc))
        s.add(order); await s.flush()
        for dish_id, quantity in zip(dish_ids, quantities):
            s.add(OrderItemModel(order_id=order.id, dish_id=dish_id, quantity=quantity, price=by_id[dish_id].price))
        await s.commit(); await s.refresh(order)
        return order

async def _transition(order_id: int, allowed: set[str], new_status: str, event_name: str):
    async with SessionLocal() as s:
        order = await s.get(OrderModel, order_id)
        if not order: raise NotFound(f"Заказ {order_id} не найден")
        if order.status not in allowed: raise TransitionNotAllowed(f"Событие {event_name} недопустимо в состоянии {order.status}")
        order.status = new_status
        await s.commit(); await s.refresh(order)
    await publish(OrderStatusChanged(order_id, new_status))
    return order

async def accept(order_id: int): return await _transition(order_id, {"CREATED"}, "ACCEPTED", "accept")
async def mark_ready(order_id: int): return await _transition(order_id, {"ACCEPTED"}, "READY", "mark_ready")
async def mark_delivered(order_id: int): return await _transition(order_id, {"READY"}, "DELIVERED", "mark_delivered")
async def cancel(order_id: int, reason: str):
    if not 3 <= len(reason.strip()) <= 200: raise OrderValidationError("Причина отмены должна содержать от 3 до 200 символов")
    async with SessionLocal() as s:
        order = await s.get(OrderModel, order_id)
        if not order: raise NotFound(f"Заказ {order_id} не найден")
        if order.status not in {"CREATED", "ACCEPTED"}: raise TransitionNotAllowed(f"Событие cancel недопустимо в состоянии {order.status}")
        order.status = "CANCELLED"; order.cancel_reason = reason.strip()
        await s.commit(); await s.refresh(order)
    await publish(OrderStatusChanged(order_id, "CANCELLED"))
    return order
