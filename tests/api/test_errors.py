
"""Tests for sanitized API error responses."""

import pytest

from agenttrax.api.errors import ApiError
from agenttrax.api.schemas import ApiErrorCode


@pytest.mark.parametrize(
    ("code", "expected_status"),
    [
        (ApiErrorCode.INVALID_REQUEST, 422),
        (ApiErrorCode.UNSUPPORTED_SCENARIO, 404),
        (ApiErrorCode.RUN_NOT_FOUND, 404),
        (ApiErrorCode.ACTION_NOT_FOUND, 404),
        (ApiErrorCode.APPROVAL_CONFLICT, 409),
        (ApiErrorCode.INTERNAL_ERROR, 500),
    ],
)
def test_api_error_status_mapping(
    code: str,
    expected_status: int,
) -> None:
    error = ApiError(code, request_id="request-demo-001")

    assert error.status_code == expected_status


def test_api_error_response_has_documented_shape() -> None:
    error = ApiError(
        ApiErrorCode.RUN_NOT_FOUND,
        request_id="request-demo-002",
    )

    response = error.to_response()

    assert response.error.code == ApiErrorCode.RUN_NOT_FOUND
    assert response.error.message == "The requested run was not found."
    assert response.error.request_id == "request-demo-002"


def test_api_error_does_not_expose_arbitrary_exception_message() -> None:
    error = ApiError(
        ApiErrorCode.INTERNAL_ERROR,
        request_id="request-demo-003",
    )

    response_text = error.to_response().model_dump_json()

    assert "unexpected internal error" in response_text
    assert "traceback" not in response_text.lower()
    assert "filesystem" not in response_text.lower()


def test_unknown_error_code_is_rejected() -> None:
    with pytest.raises(ValueError):
        ApiError("UNKNOWN_INTERNAL_CODE", "request-demo-004")


def test_blank_request_id_is_rejected() -> None:
    with pytest.raises(ValueError):
        ApiError(ApiErrorCode.INTERNAL_ERROR, "   ")
