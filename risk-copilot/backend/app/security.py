"""API access checks and response hardening."""

from __future__ import annotations

import hmac

from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from .config import Settings

_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}


def require_api_access(request: Request) -> None:
    settings: Settings = request.app.state.services.settings
    if settings.api_token:
        authorization = request.headers.get("authorization", "")
        scheme, separator, credential = authorization.partition(" ")
        if (
            not separator
            or scheme.lower() != "bearer"
            or not hmac.compare_digest(credential, settings.api_token)
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "authentication_required", "message": "需要有效的服务令牌。"},
                headers={"WWW-Authenticate": "Bearer"},
            )
        return

    forwarded_headers = ("forwarded", "x-forwarded-for", "x-real-ip")
    if any(request.headers.get(name) for name in forwarded_headers):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "proxy_requires_token",
                "message": "经代理访问必须配置服务令牌。",
            },
        )
    client_host = request.client.host if request.client else ""
    if client_host not in _LOOPBACK_HOSTS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "loopback_only",
                "message": "未配置服务令牌时，仅允许本机回环地址访问。",
            },
        )


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        return response
