from typing import AsyncGenerator
from enum import Enum
from datetime import datetime
from decimal import Decimal
import strawberry
from strawberry.types import Info
from strawberry.dataloader import DataLoader
from graphql import GraphQLError
from . import db, services
from .events import subscribe, unsubscribe

@strawberry.enum
class OrderStatus(Enum):
    CREATED = "CREATED"
    ACCEPTED = "ACCEPTED"
    READY = "READY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"

@strawberry.type
class Restaurant:
    id: strawberry.ID
    name: str
    address: str
    @strawberry.field
    async def dishes(self, info: Info) -> list["Dish"]:
        return [to_dish(x) for x in await db.list_dishes(int(self.id))]

@strawberry.type
class Dish:
    id: strawberry.ID
    name: str
    price: Decimal
    restaurant_id: strawberry.Private[int]
    @strawberry.field
    async def restaurant(self, info: Info) -> Restaurant | None:
        obj = await info.context["restaurant_loader"].load(self.restaurant_id)
        return to_restaurant(obj) if obj else None

@strawberry.type
class OrderItem:
    dish_id: strawberry.Private[int]
    quantity: int
    price: Decimal
    @strawberry.field
    async def dish(self, info: Info) -> Dish | None:
        obj = await info.context["dish_loader"].load(self.dish_id)
        return to_dish(obj) if obj else None
    @strawberry.field
    def amount(self) -> Decimal:
        return self.price * self.quantity

@strawberry.type
class Order:
    id: strawberry.ID
    status: OrderStatus
    total: Decimal
    created_at: datetime
    customer_name: str
    delivery_address: str
    cancel_reason: str | None
    restaurant_id: strawberry.Private[int]
    @strawberry.field
    async def restaurant(self, info: Info) -> Restaurant | None:
        obj = await info.context["restaurant_loader"].load(self.restaurant_id)
        return to_restaurant(obj) if obj else None
    @strawberry.field
    async def items(self, info: Info) -> list[OrderItem]:
        rows = await info.context["items_loader"].load(int(self.id))
        return [OrderItem(dish_id=x.dish_id, quantity=x.quantity, price=x.price) for x in rows]

@strawberry.input
class CreateOrderItemInput:
    dish_id: strawberry.ID
    quantity: int

@strawberry.input
class CreateOrderInput:
    restaurant_id: strawberry.ID
    customer_name: str
    delivery_address: str
    items: list[CreateOrderItemInput]



def to_restaurant(x):
    return Restaurant(id=strawberry.ID(str(x.id)), name=x.name, address=x.address)
def to_dish(x):
    return Dish(id=strawberry.ID(str(x.id)), name=x.name, price=x.price, restaurant_id=x.restaurant_id)
def to_order(x):
    return Order(id=strawberry.ID(str(x.id)), status=OrderStatus(x.status), total=x.total, created_at=x.created_at, customer_name=x.customer_name, delivery_address=x.delivery_address, cancel_reason=x.cancel_reason, restaurant_id=x.restaurant_id)

def gql_error(exc):
    if isinstance(exc, services.NotFound): code = "NOT_FOUND"
    elif isinstance(exc, services.TransitionNotAllowed): code = "TRANSITION_NOT_ALLOWED"
    elif isinstance(exc, services.OrderValidationError): code = "VALIDATION_ERROR"
    else: return GraphQLError("Internal error", extensions={"code": "INTERNAL_ERROR"})
    return GraphQLError(str(exc), extensions={"code": code})

@strawberry.type
class Query:
    @strawberry.field
    async def order(self, id: strawberry.ID) -> Order | None:
        x = await db.get_order(int(id)); return to_order(x) if x else None
    @strawberry.field
    async def orders(self, status: OrderStatus | None = None) -> list[Order]:
        rows = await db.list_orders(status.value if status else None)
        return [to_order(x) for x in rows]
    @strawberry.field
    async def restaurants(self) -> list[Restaurant]:
        return [to_restaurant(x) for x in await db.list_restaurants()]

@strawberry.type
class Mutation:
    @strawberry.mutation
    async def create_order(self, input: CreateOrderInput) -> Order | None:
        try:
            x = await services.create_order(int(input.restaurant_id), input.customer_name, input.delivery_address, [{"dish_id": int(i.dish_id), "quantity": i.quantity} for i in input.items])
            return to_order(x)
        except Exception as e: raise gql_error(e)
    @strawberry.mutation
    async def accept_order(self, id: strawberry.ID) -> Order | None:
        try:
            return to_order(await services.accept(int(id)))
        except Exception as e: raise gql_error(e)
    @strawberry.mutation
    async def mark_order_ready(self, id: strawberry.ID) -> Order | None:
        try: return to_order(await services.mark_ready(int(id)))
        except Exception as e: raise gql_error(e)
    @strawberry.mutation
    async def mark_order_delivered(self, id: strawberry.ID) -> Order | None:
        try: return to_order(await services.mark_delivered(int(id)))
        except Exception as e: raise gql_error(e)
    @strawberry.mutation
    async def cancel_order(self, id: strawberry.ID, reason: str) -> Order | None:
        try: return to_order(await services.cancel(int(id), reason))
        except Exception as e: raise gql_error(e)

@strawberry.type
class Subscription:
    @strawberry.subscription
    async def order_status_changed(self, order_id: strawberry.ID, info: Info) -> AsyncGenerator[Order, None]:
        oid = int(order_id)
        queue = subscribe(oid)
        try:
            current = await db.get_order(oid)
            if current is None:
                raise GraphQLError(f"Заказ {oid} не найден", extensions={"code": "NOT_FOUND"})
            yield to_order(current)
            if current.status in {"DELIVERED", "CANCELLED"}: return
            while True:
                event = await queue.get()
                latest = await db.get_order(oid)
                if latest is None: return
                latest.status = event.status
                yield to_order(latest)
                if event.status in {"DELIVERED", "CANCELLED"}: return
        finally:
            unsubscribe(oid, queue)

schema = strawberry.Schema(query=Query, mutation=Mutation, subscription=Subscription)

async def context_getter():
    return {
        "restaurant_loader": DataLoader(load_fn=lambda keys: _load_restaurants(keys)),
        "dish_loader": DataLoader(load_fn=lambda keys: _load_dishes(keys)),
        "items_loader": DataLoader(load_fn=lambda keys: _load_items(keys)),
    }
async def _load_restaurants(keys):
    result = await db.get_restaurants(list(keys)); return [result.get(k) for k in keys]
async def _load_dishes(keys):
    result = await db.get_dishes(list(keys)); return [result.get(k) for k in keys]
async def _load_items(keys):
    result = await db.get_items_by_orders(list(keys)); return [result.get(k, []) for k in keys]
