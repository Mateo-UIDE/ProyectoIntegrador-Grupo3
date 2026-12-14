"""Arranca el servicio en HTTPS y un puerto HTTP que solo redirige (308) a HTTPS."""
import asyncio

import uvicorn
from starlette.applications import Starlette
from starlette.responses import RedirectResponse

from app.config import settings
from app.main import app


async def _redirigir(request):
    destino = f"https://{settings.public_host}:{settings.https_port}{request.url.path}"
    if request.url.query:
        destino += "?" + request.url.query
    return RedirectResponse(destino, status_code=308)

redirect_app = Starlette()
redirect_app.add_route("/{path:path}", _redirigir, methods=["GET", "POST", "PUT", "PATCH", "DELETE"])


async def main() -> None:
    https = uvicorn.Server(uvicorn.Config(
        app, host=settings.host, port=settings.https_port,
        ssl_certfile=settings.tls_cert, ssl_keyfile=settings.tls_key, log_level="warning"))
    http = uvicorn.Server(uvicorn.Config(redirect_app, host=settings.host, port=settings.http_port, log_level="warning"))
    print(f"auth-service: https://{settings.host}:{settings.https_port}  (http :{settings.http_port} -> 308)")
    await asyncio.gather(https.serve(), http.serve())


if __name__ == "__main__":
    asyncio.run(main())
