import asyncio
from dataclasses import dataclass
from collections import defaultdict

@dataclass
class OrderStatusChanged:
    order_id: int
    status: str

_subscribers: dict[int, set[asyncio.Queue]] = defaultdict(set)

def subscribe(order_id: int) -> asyncio.Queue:
    queue = asyncio.Queue()
    _subscribers[order_id].add(queue)
    return queue

def unsubscribe(order_id: int, queue: asyncio.Queue):
    queues = _subscribers.get(order_id)
    if queues:
        queues.discard(queue)
        if not queues: _subscribers.pop(order_id, None)

async def publish(event: OrderStatusChanged):
    for queue in tuple(_subscribers.get(event.order_id, set())):
        await queue.put(event)
