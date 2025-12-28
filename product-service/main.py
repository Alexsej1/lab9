import asyncio
import os

import uvicorn
from api import app
from db import init_db
from gprc_api import serve_grpc

HTTP_PORT = int(os.getenv("HTTP_PORT", "8001"))
GRPC_PORT = int(os.getenv("GRPC_PORT", "50051"))


async def main():
    await init_db()

    grpc_task = asyncio.create_task(serve_grpc(GRPC_PORT))

    config = uvicorn.Config(app, host="0.0.0.0", port=HTTP_PORT, loop="asyncio")
    server = uvicorn.Server(config)
    fastapi_task = asyncio.create_task(server.serve())

    await asyncio.gather(grpc_task, fastapi_task)


if __name__ == "__main__":
    asyncio.run(main())
