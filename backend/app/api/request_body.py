from fastapi import HTTPException, Request


def request_error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, detail={"code": code, "message": message})


async def bounded_body(request: Request, limit: int, message: str) -> bytes:
    content_length = request.headers.get("content-length", "")
    if content_length.isdecimal() and (len(content_length) > 10 or int(content_length) > limit):
        raise request_error(413, "request_too_large", message)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            raise request_error(413, "request_too_large", message)
        body.extend(chunk)
    return bytes(body)


def media_type(request: Request) -> str:
    return request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
