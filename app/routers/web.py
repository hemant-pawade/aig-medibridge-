from pathlib import Path
from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter(include_in_schema=False)

_INDEX_PATH = Path(__file__).resolve().parent.parent / "static" / "index.html"


@router.get("/")
async def serve_index() -> FileResponse:
    return FileResponse(_INDEX_PATH, media_type="text/html")
