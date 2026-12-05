import sys
from pathlib import Path

if __package__ in (None, ""):
    project_root = Path(__file__).resolve().parent.parent
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

import uvicorn

from app.backend import create_app
from app.utils.config import settings

app = create_app()

print("Starting app on", settings.SERVER_HOST, settings.SERVER_PORT)

if __name__ == "__main__":
    uvicorn.run(
        "app.run:app",
        host=settings.SERVER_HOST,
        port=settings.SERVER_PORT,
    )