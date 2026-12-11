from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler


class ServiceError(APIException):
    def __init__(self, code: str, message: str, status: int = 502):
        self.status_code = status
        super().__init__(message, code)


def error_body(code: str, message: str, details=None):
    body = {"error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return body


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None
    detail = response.data.get("detail") if isinstance(response.data, dict) else None
    if detail is not None:
        body = error_body(getattr(detail, "code", "request_error"), str(detail))
    else:
        body = error_body("invalid_input", "Check the highlighted trip fields.", response.data)
    return Response(body, status=response.status_code, headers=response.headers)
