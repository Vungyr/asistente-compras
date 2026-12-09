"""Aplicación HTTP."""

from fastapi import FastAPI

app = FastAPI(title="Asistente de compras")


@app.get("/salud")
def salud() -> dict[str, str]:
    """Indica que la aplicación está en pie."""
    return {"estado": "ok"}
