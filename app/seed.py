import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from .db import init_db, SessionLocal, RestaurantModel, DishModel, OrderModel, OrderItemModel

async def seed():
    await init_db()
    async with SessionLocal() as s:
        # Повторный запуск seed не дублирует демонстрационные данные.
        if (await s.get(RestaurantModel, 1)) is not None:
            print("База уже содержит данные; заполнение пропущено.")
            return
        restaurants = [RestaurantModel(name=n, address=f"г. Новосибирск, ул. {street}, {i+1}") for i, (n, street) in enumerate([
            ("Итальянский дворик", "Ленина"), ("Суши Мастер", "Красный проспект"), ("Бургерная №1", "Гоголя"),
            ("Вкус Азии", "Советская"), ("Домашняя кухня", "Фрунзе")])]
        s.add_all(restaurants); await s.flush()
        dishes = []
        for r in restaurants:
            for j in range(10):
                dishes.append(DishModel(restaurant_id=r.id, name=f"{['Фирменное блюдо','Суп','Салат','Горячее','Десерт'][j%5]} {j+1}", price=Decimal(250 + j*35 + r.id*10)))
        s.add_all(dishes); await s.flush()
        # 100 заказов; распределение гарантирует наличие всех статусов.
        statuses = ["CREATED"]*20 + ["ACCEPTED"]*20 + ["READY"]*20 + ["DELIVERED"]*20 + ["CANCELLED"]*20
        for idx, status in enumerate(statuses):
            restaurant = restaurants[idx % 5]
            available = [d for d in dishes if d.restaurant_id == restaurant.id]
            chosen = available[idx % 10]
            quantity = idx % 4 + 1
            total = chosen.price * quantity
            order = OrderModel(restaurant_id=restaurant.id, customer_name=f"Клиент {idx+1}", delivery_address=f"г. Новосибирск, ул. Тестовая, {idx+1}", status=status,
                cancel_reason=("Клиент изменил планы" if status == "CANCELLED" else None), total=total,
                created_at=datetime.now(timezone.utc)-timedelta(minutes=idx*7))
            s.add(order); await s.flush()
            s.add(OrderItemModel(order_id=order.id, dish_id=chosen.id, quantity=quantity, price=chosen.price))
        await s.commit()
    print("Созданы 5 ресторанов, 50 блюд и 100 заказов.")

if __name__ == "__main__": asyncio.run(seed())
