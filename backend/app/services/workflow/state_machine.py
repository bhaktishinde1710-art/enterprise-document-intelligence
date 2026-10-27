import logging
from typing import Dict, Set
from app.models.workflow import WorkflowState

logger = logging.getLogger("enterprise_document_intelligence.workflow.state_machine")


class InvalidStateTransitionError(Exception):
    """Raised when an illegal or unsupported workflow state transition is attempted."""
    def __init__(self, current_state: WorkflowState, target_state: WorkflowState, message: str = ""):
        self.current_state = current_state
        self.target_state = target_state
        self.message = message or (
            f"Invalid state transition: Cannot transition workflow case from '{current_state.value}' "
            f"to '{target_state.value}'."
        )
        super().__init__(self.message)


# Explicit, deterministic State Machine Transition Rules
ALLOWED_TRANSITIONS: Dict[WorkflowState, Set[WorkflowState]] = {
    WorkflowState.RECEIVED: {
        WorkflowState.EXTRACTED,
        WorkflowState.MISSING_INFO,
        WorkflowState.DUPLICATE_SUSPECTED,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.EXTRACTED: {
        WorkflowState.RECONCILED,
        WorkflowState.REVIEW_REQUIRED,
        WorkflowState.MISSING_INFO,
        WorkflowState.DUPLICATE_SUSPECTED,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.RECONCILED: {
        WorkflowState.READY_FOR_APPROVAL,
        WorkflowState.REVIEW_REQUIRED,
        WorkflowState.MISSING_INFO,
        WorkflowState.DUPLICATE_SUSPECTED,
        WorkflowState.FAILED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.REVIEW_REQUIRED: {
        WorkflowState.READY_FOR_APPROVAL,
        WorkflowState.REJECTED,
        WorkflowState.MISSING_INFO,
        WorkflowState.DUPLICATE_SUSPECTED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.MISSING_INFO: {
        WorkflowState.EXTRACTED,
        WorkflowState.RECONCILED,
        WorkflowState.REVIEW_REQUIRED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.DUPLICATE_SUSPECTED: {
        WorkflowState.EXTRACTED,
        WorkflowState.RECONCILED,
        WorkflowState.REVIEW_REQUIRED,
        WorkflowState.REJECTED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.READY_FOR_APPROVAL: {
        WorkflowState.APPROVED,
        WorkflowState.REJECTED,
        WorkflowState.REVIEW_REQUIRED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.APPROVED: {
        WorkflowState.SYNC_PENDING,
        WorkflowState.CANCELLED,
    },
    WorkflowState.SYNC_PENDING: {
        WorkflowState.CLOSED,
        WorkflowState.SYNC_FAILED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.SYNC_FAILED: {
        WorkflowState.SYNC_PENDING,
        WorkflowState.REVIEW_REQUIRED,
        WorkflowState.CANCELLED,
    },
    WorkflowState.REJECTED: {
        WorkflowState.CLOSED,
        WorkflowState.REVIEW_REQUIRED,  # Reopened on manager appeal / correction
    },
    WorkflowState.FAILED: {
        WorkflowState.EXTRACTED,
        WorkflowState.RECONCILED,
        WorkflowState.CANCELLED,
    },
    # Terminal states
    WorkflowState.CLOSED: set(),
    WorkflowState.CANCELLED: set(),
}


class WorkflowStateMachine:
    """
    Validates, documents, and enforces state machine transitions for Accounts Payable workflows.
    Prevents arbitrary or unverified state modifications from API clients or AI agents.
    """

    @classmethod
    def get_allowed_targets(cls, current_state: WorkflowState) -> Set[WorkflowState]:
        return ALLOWED_TRANSITIONS.get(current_state, set())

    @classmethod
    def is_transition_allowed(cls, current_state: WorkflowState, target_state: WorkflowState) -> bool:
        allowed = cls.get_allowed_targets(current_state)
        return target_state in allowed

    @classmethod
    def validate_transition(
        cls,
        current_state: WorkflowState,
        target_state: WorkflowState,
        allow_same_state: bool = False,
    ) -> None:
        """
        Validates transition. Raises InvalidStateTransitionError if illegal.
        """
        if current_state == target_state:
            if allow_same_state:
                return
            raise InvalidStateTransitionError(
                current_state,
                target_state,
                f"Workflow case is already in state '{current_state.value}'. No transition performed.",
            )

        if not cls.is_transition_allowed(current_state, target_state):
            allowed_names = [s.value for s in cls.get_allowed_targets(current_state)]
            allowed_str = ", ".join(allowed_names) if allowed_names else "None (Terminal State)"
            raise InvalidStateTransitionError(
                current_state,
                target_state,
                f"Illegal state transition from '{current_state.value}' to '{target_state.value}'. "
                f"Allowed transitions: [{allowed_str}].",
            )
