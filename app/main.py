from datetime import datetime
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from .database import get_db
from .models import Contract, ContractHistory, Status
from .schemas import ActionBody, ContractCreate, ContractOut, HistoryOut
from .states import execute_transition, get_state

app = FastAPI(title="Система согласования договоров", version="1.0.0")

def error(code, detail, status):
    raise HTTPException(status_code=status, detail={"error": code, "detail": detail})

@app.exception_handler(HTTPException)
async def http_error_handler(request, exc):
    from fastapi.responses import JSONResponse
    detail = exc.detail
    if isinstance(detail, dict) and "error" in detail:
        payload = detail
    else:
        payload = {"error": "http_error", "detail": str(detail)}
    return JSONResponse(status_code=exc.status_code, content=payload)

@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):
    from fastapi.responses import JSONResponse

    return JSONResponse(
        status_code=422,
        content={
            "error": "validation_error",
            "detail": "Некорректные входные данные",
        },
    )

@app.post("/api/v1/contracts", response_model=ContractOut, status_code=201)
def create_contract(data: ContractCreate, db: Session = Depends(get_db),
                    x_role: str = Header("initiator"), x_actor: str = Header("Учебный пользователь")):
    if x_role != "initiator":
        error("forbidden", "Создавать договор может только инициатор", 403)
    obj = Contract(**data.model_dump(), status=Status.DRAFT.value)
    db.add(obj)
    try:
        db.flush()
        db.add(ContractHistory(contract_id=obj.id, action="create", from_status=None,
            to_status=obj.status, actor_role=x_role, actor=x_actor, comment="Создание договора"))
        db.commit()
        db.refresh(obj)
        return obj
    except IntegrityError:
        db.rollback()
        error("duplicate_number", "Номер договора уже существует", 422)

@app.get("/api/v1/contracts")
def list_contracts(status: list[str] | None = Query(None), created_from: datetime | None = None,
                   created_to: datetime | None = None, counterparty_name: str | None = None,
                   limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                   db: Session = Depends(get_db)):
    q = select(Contract)
    if status:
        q = q.where(Contract.status.in_(status))

    if created_from:
        q = q.where(Contract.created_at >= created_from)

    if created_to:
        q = q.where(Contract.created_at <= created_to)

    if counterparty_name:
        q = q.where(
            Contract.counterparty_name.ilike(f"%{counterparty_name}%")
        )
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    items = db.scalars(q.order_by(Contract.created_at.desc()).limit(limit).offset(offset)).all()
    return {"items": [ContractOut.model_validate(x).model_dump(mode="json") for x in items], "total": total}

@app.get("/api/v1/contracts/{contract_id}", response_model=ContractOut)
def get_contract(contract_id: UUID, db: Session = Depends(get_db)):
    obj = db.get(Contract, contract_id)
    if not obj: 
        error("not_found", "Договор не найден", 404)
    return obj

@app.get("/api/v1/contracts/{contract_id}/actions")
def available_actions(contract_id: UUID, x_role: str = Header("initiator"), db: Session = Depends(get_db)):
    obj = db.get(Contract, contract_id)
    if not obj: 
        error("not_found", "Договор не найден", 404)
    return {"actions": get_state(obj.status).available(x_role)}

@app.post("/api/v1/contracts/{contract_id}/actions/{action}", response_model=ContractOut)
def perform_action(contract_id: UUID, action: str, body: ActionBody,
                   x_role: str = Header("initiator"), x_actor: str = Header("Учебный пользователь"),
                   db: Session = Depends(get_db)):
    obj = db.get(Contract, contract_id)
    if not obj: 
        error("not_found", "Договор не найден", 404)
    old, new = execute_transition(obj, action, x_role, body)
    db.add(ContractHistory(contract_id=obj.id, action=action, from_status=old, to_status=new,
                           actor_role=x_role, actor=x_actor, comment=body.comment))
    db.commit()
    db.refresh(obj)
    return obj

@app.get("/api/v1/contracts/{contract_id}/history", response_model=list[HistoryOut])
def contract_history(contract_id: UUID, db: Session = Depends(get_db)):
    if not db.get(Contract, contract_id): 
        error("not_found", "Договор не найден", 404)
    return db.scalars(select(ContractHistory).where(
        ContractHistory.contract_id == contract_id).order_by(ContractHistory.occurred_at)).all()

@app.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "db": "ok"}
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail={"error": "database_unavailable", "detail": "База данных недоступна"})
