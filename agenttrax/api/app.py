"""FastAPI application factory for the local AgentTrax API."""

from __future__ import annotations

from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from agenttrax.api.errors import ApiError
from agenttrax.api.routes import router
from agenttrax.api.schemas import ApiErrorCode
from agenttrax.api.sessions import RunSessionManager


def create_app(
    session_manager: RunSessionManager | None = None,
) -> FastAPI:
    """Create an API application without starting a server or a run."""

    app = FastAPI(
        title="AgentTrax API",
        description=(
            "Local HTTP interface for the AgentTrax simulator showcase."
        ),
        version="1.0.0",
    )

    app.state.session_manager = session_manager or RunSessionManager()

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):
        request_id = uuid4().hex
        request.state.request_id = request_id

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    @app.exception_handler(ApiError)
    async def handle_api_error(
        request: Request,
        exc: ApiError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=exc.to_response().model_dump(mode="json"),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        # Do not expose submitted values or internal validation details.
        error = ApiError(
            ApiErrorCode.INVALID_REQUEST,
            request.state.request_id,
        )
        return JSONResponse(
            status_code=error.status_code,
            content=error.to_response().model_dump(mode="json"),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        # Keep tracebacks and internal exception details out of API responses.
        error = ApiError(
            ApiErrorCode.INTERNAL_ERROR,
            request.state.request_id,
        )
        return JSONResponse(
            status_code=error.status_code,
            content=error.to_response().model_dump(mode="json"),
        )

    app.include_router(router)
    return app


app = create_app()
