import os

import uvicorn

from . import create_app

if __name__ == "__main__":
    uvicorn.run(create_app(), host="127.0.0.1", port=int(os.getenv("CHAT_HELPER_PORT", "8002")),
                access_log=False, proxy_headers=False)
