from dataclasses import dataclass
from typing import ClassVar

from fastapi import HTTPException

from .models import Status


@dataclass(frozen=True)
class Transition:
    roles: tuple[str, ...]
    target: str | None
    condition: str = "always"


class BaseState:
    status = ""
    actions: ClassVar[dict[str, Transition]] = {}

    def available(self, role: str):
        return [
            name
            for name, transition in self.actions.items()
            if role in transition.roles
        ]


class DraftState(BaseState):
    status = Status.DRAFT.value
    actions: ClassVar[dict[str, Transition]] = {
        "submit": Transition(("initiator",), Status.SUBMITTED.value),
        "cancel": Transition(("initiator",), Status.CANCELLED.value),
    }


class SubmittedState(BaseState):
    status = Status.SUBMITTED.value
    actions: ClassVar[dict[str, Transition]] = {
        "start_review": Transition(("system",), Status.PARALLEL_REVIEW.value),
        "cancel": Transition(("initiator",), Status.CANCELLED.value),
    }


class ParallelReviewState(BaseState):
    status = Status.PARALLEL_REVIEW.value
    actions: ClassVar[dict[str, Transition]] = {
        "legal_approve": Transition(("lawyer",), Status.PARALLEL_REVIEW.value),
        "finance_approve": Transition(("finance",), Status.PARALLEL_REVIEW.value),
        "request_revision": Transition(
            ("lawyer", "finance"), Status.REVISION.value
        ),
        "reject": Transition(("lawyer", "finance"), Status.REJECTED.value),
        "cancel": Transition(("initiator",), Status.CANCELLED.value),
    }


class LegalReviewState(BaseState):
    status = Status.LEGAL_REVIEW.value
    actions: ClassVar[dict[str, Transition]] = {
        "legal_approve": Transition(("lawyer",), Status.FINANCE_REVIEW.value),
        "request_revision": Transition(("lawyer",), Status.REVISION.value),
        "reject": Transition(("lawyer",), Status.REJECTED.value),
        "cancel": Transition(("initiator",), Status.CANCELLED.value),
    }


class FinanceReviewState(BaseState):
    status = Status.FINANCE_REVIEW.value
    actions: ClassVar[dict[str, Transition]] = {
        "finance_approve": Transition(
            ("finance",), Status.COUNTERPARTY_REVIEW.value
        ),
        "request_revision": Transition(("finance",), Status.REVISION.value),
        "reject": Transition(("finance",), Status.REJECTED.value),
        "cancel": Transition(("initiator",), Status.CANCELLED.value),
    }


class CounterpartyReviewState(BaseState):
    status = Status.COUNTERPARTY_REVIEW.value
    actions: ClassVar[dict[str, Transition]] = {
        "counterparty_accept": Transition(
            ("counterparty",), Status.APPROVED.value
        ),
        "counterparty_reject": Transition(
            ("counterparty",), Status.REJECTED.value
        ),
        "request_revision": Transition(
            ("counterparty",), Status.REVISION.value
        ),
        "expire": Transition(("system",), Status.EXPIRED.value),
        "cancel": Transition(("initiator",), Status.CANCELLED.value),
    }


class RevisionState(BaseState):
    status = Status.REVISION.value
    actions: ClassVar[dict[str, Transition]] = {
        "resubmit": Transition(("initiator",), Status.LEGAL_REVIEW.value),
        "cancel": Transition(("initiator",), Status.CANCELLED.value),
    }


class TerminalState(BaseState):
    actions: ClassVar[dict[str, Transition]] = {}


class ApprovedState(TerminalState):
    status = Status.APPROVED.value


class RejectedState(TerminalState):
    status = Status.REJECTED.value


class ExpiredState(TerminalState):
    status = Status.EXPIRED.value


class CancelledState(TerminalState):
    status = Status.CANCELLED.value


STATE_CLASSES = {
    cls.status: cls
    for cls in [
        DraftState,
        SubmittedState,
        ParallelReviewState,
        LegalReviewState,
        FinanceReviewState,
        CounterpartyReviewState,
        RevisionState,
        ApprovedState,
        RejectedState,
        ExpiredState,
        CancelledState,
    ]
}


def get_state(status: str):
    cls = STATE_CLASSES.get(status)
    if not cls:
        raise HTTPException(
            422,
            detail={
                "error": "invalid_status",
                "detail": "Неизвестный статус",
            },
        )
    return cls()


def execute_transition(contract, action: str, role: str, body):
    state = get_state(contract.status)
    transition = state.actions.get(action)

    if transition is None:
        raise HTTPException(
            409,
            detail={
                "error": "action_not_allowed",
                "detail": "Действие недопустимо в текущем состоянии",
            },
        )

    if role not in transition.roles:
        raise HTTPException(
            403,
            detail={
                "error": "forbidden",
                "detail": "Роль не имеет права на действие",
            },
        )

    if (
        action == "legal_approve"
        and contract.amount > 1_000_000
        and not (body.legal_comment or body.comment)
    ):
        # Для крупных договоров юридическое согласование обязательно сопровождается отдельным комментарием.
        raise HTTPException(
            422,
            detail={
                "error": "condition_failed",
                "detail": (
                    "Для договора свыше 1 000 000 RUB "
                    "укажите юридическое заключение"
                ),
            },
        )

    if (
        action == "finance_approve"
        and contract.amount > 5_000_000
        and not (body.finance_comment or body.comment)
    ):
        raise HTTPException(
            422,
            detail={
                "error": "condition_failed",
                "detail": (
                    "Для договора свыше 5 000 000 RUB "
                    "укажите финансовое обоснование"
                ),
            },
        )

    if action == "request_revision" and not body.comment:
        raise HTTPException(
            422,
            detail={
                "error": "condition_failed",
                "detail": "Укажите причину возврата на доработку",
            },
        )

    if action == "legal_approve":
        contract.legal_ok = True
        contract.legal_comment = body.legal_comment or body.comment
    elif action == "finance_approve":
        contract.finance_ok = True
        contract.finance_comment = body.finance_comment or body.comment
    elif action == "counterparty_accept":
        contract.counterparty_ok = True
    elif action == "counterparty_reject":
        contract.counterparty_ok = False
    elif action == "request_revision":
        contract.revision_comment = body.comment
    elif action == "resubmit":
        contract.legal_ok = None
        contract.finance_ok = None
        contract.counterparty_ok = None

    old = contract.status

    if (
        old == Status.PARALLEL_REVIEW.value
        and action in {"legal_approve", "finance_approve"}
    ):
        # Параллельные ветви завершаются независимо; статус меняется только после обеих.
        contract.status = (
            Status.COUNTERPARTY_REVIEW.value
            if contract.legal_ok is True and contract.finance_ok is True
            else Status.PARALLEL_REVIEW.value
        )
    else:
        contract.status = transition.target

    return old, contract.status
