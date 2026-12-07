
"""Structured and sanitized errors for the AgentTrax API."""

from __future__ import annotations

from agenttrax.api.schemas import ApiErrorCode, ApiErrorResponse

ERROR_STATUS_CODES: dict[str, int] = {
    ApiErrorCode.INVALID_REQUEST: 422,
    ApiErrorCode.UNSUPPORTED_SCENARIO: 404,
    ApiErrorCode.RUN_NOT_FOUND: 404,
    ApiErrorCode.ACTION_NOT_FOUND: 404,
    ApiErrorCode.APPROVAL_CONFLICT: 409,
    ApiErrorCode.INTERNAL_ERROR: 500,
}


PUBLIC_ERROR_MESSAGES: dict[str, str] = {
    ApiErrorCode.INVALID_REQUEST: "The request is invalid.",
    ApiErrorCode.UNSUPPORTED_SCENARIO: "The requested scenario is not supported.",
    ApiErrorCode.RUN_NOT_FOUND: "The requested run was not found.",
    ApiErrorCode.ACTION_NOT_FOUND: "The requested action was not found.",
    ApiErrorCode.APPROVAL_CONFLICT: (
        "The approval request cannot be processed in its current state."
    ),
    ApiErrorCode.INTERNAL_ERROR: "An unexpected internal error occurred.",
}


class ApiError(Exception):
    """An API error containing only approved public information."""

    def __init__(self, code: str, request_id: str) -> None:
        if code not in ERROR_STATUS_CODES:
            raise ValueError("Unsupported API error code.")

        if not isinstance(request_id, str) or not request_id.strip():
            raise ValueError("A valid request identifier is required.")

        self.code = code
        self.status_code = ERROR_STATUS_CODES[code]
        self.message = PUBLIC_ERROR_MESSAGES[code]
        self.request_id = request_id

        super().__init__(self.message)

    def to_response(self) -> ApiErrorResponse:
        """Build the public error response without internal details."""

        return ApiErrorResponse(
            error={
                "code": self.code,
                "message": self.message,
                "request_id": self.request_id,
            }
        )
