"""Jogja Bersih - titik masuk FastAPI."""
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import BASE_DIR, settings
from .errors import AppError
from .routers import analytics, auth, management, public, reports

STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="Jogja Bersih",
    description="Pelaporan sampah liar berbasis lokasi dengan analisis spasial (GeoAI) Kota Yogyakarta",
    version="1.0.0",
)
settings.upload_dir.mkdir(parents=True, exist_ok=True)


@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError):
    return JSONResponse({"detail": exc.message}, status_code=exc.status)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    # origin tetap dikirim ke server tile OpenStreetMap sesuai kebijakan penggunaannya
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


for module in (auth, reports, analytics, management, public):
    app.include_router(module.router)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _page(name: str):
    def handler():
        return FileResponse(STATIC_DIR / name)

    return handler


for route, filename in (("/", "home.html"), ("/lapor", "lapor.html"), ("/admin", "admin.html"),
                        ("/review", "review.html"), ("/dashboard", "dashboard.html")):
    app.add_api_route(route, _page(filename), methods=["GET"], include_in_schema=False)
