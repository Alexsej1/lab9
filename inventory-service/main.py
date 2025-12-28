import os

import uvicorn
from api import app

HTTP_PORT = int(os.getenv("HTTP_PORT", "8000"))


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=HTTP_PORT)
