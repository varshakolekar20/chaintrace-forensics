import argparse
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["PYTHONPATH"] = str(BACKEND_DIR) + os.pathsep + os.environ.get("PYTHONPATH", "")
os.chdir(BACKEND_DIR)

import uvicorn  # noqa: E402
from app.main import app  # noqa: E402

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run ChainTrace FastAPI backend")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()

    if args.reload:
        uvicorn.run("app.main:app", host=args.host, port=args.port, reload=True, app_dir=str(BACKEND_DIR))
    else:
        uvicorn.run(app, host=args.host, port=args.port)
