import json
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, RedirectResponse

from .appindex import createIndexResponse


BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = Path(os.getenv("SPA_CATALOG_CONFIG", str(BASE_DIR / "config.json")))
HTML_DIR = Path(os.getenv("SPA_CATALOG_HTML_DIR", str(BASE_DIR / "htmls")))

app = FastAPI()


@app.get("/")
async def root():
    return RedirectResponse("/index", status_code=302)


@app.get("/index")
@app.get("/index/")
async def index(request: Request):
    return await createIndexResponse(request, CONFIG_FILE, HTML_DIR)


@app.get("/generic")
async def generic_redirect():
    return RedirectResponse("/generic/")


@app.get("/generic/{full_path:path}")
async def generic(full_path: str):
    dist = (HTML_DIR / "dyn").resolve()
    candidate = (dist / full_path).resolve()
    if candidate.is_relative_to(dist) and candidate.is_file():
        return FileResponse(candidate)
    return FileResponse(dist / "index.html")


def register_spa(key: str, filename: str):
    async def redirect():
        return RedirectResponse(f"/{key}/")

    async def get_file(file_path: str):
        path = HTML_DIR / filename
        if path.is_file():
            return FileResponse(path)
        return RedirectResponse("/")

    app.add_api_route("/" + key, redirect, methods=["GET"])
    app.add_api_route("/" + key + "/{file_path:path}", get_file, methods=["GET"])


with CONFIG_FILE.open(encoding="utf-8") as config_file:
    for key, setup in json.load(config_file).items():
        register_spa(key, setup["file"])
