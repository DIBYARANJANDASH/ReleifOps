"""Failures a caller can act on. The API maps each to a status code."""

from typing import Any


class ServiceError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str, **details: Any) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class NotAuthenticated(ServiceError):
    status, code = 401, "not_authenticated"


class Forbidden(ServiceError):
    status, code = 403, "forbidden"


class NotFound(ServiceError):
    status, code = 404, "not_found"


class TooLarge(ServiceError):
    status, code = 413, "too_large"


class UnsupportedFile(ServiceError):
    status, code = 415, "unsupported_file"


class Conflict(ServiceError):
    status, code = 409, "conflict"


class TooManyRequests(ServiceError):
    status, code = 429, "too_many_requests"
