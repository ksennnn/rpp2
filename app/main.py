from contextlib import asynccontextmanager
from fastapi import FastAPI
from strawberry.fastapi import GraphQLRouter
from .db import init_db
from .schema import schema, context_getter

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield

app = FastAPI(title="Food Delivery GraphQL API", lifespan=lifespan)
graphql_app = GraphQLRouter(schema, context_getter=context_getter, graphiql=True)
app.include_router(graphql_app, prefix="/graphql")

@app.get("/")
async def root():
    return {"message": "Food Delivery GraphQL API", "graphql": "/graphql"}
