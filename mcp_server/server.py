"""
Servidor MCP del proyecto (Dueño exclusivo: Rol MCP).
Se conecta a los endpoints JSON de Django (/cobros/api/mcp/...) y NUNCA toca
tokens de Payku directamente. Escritura siempre en 2 pasos (proponer -> confirmar).
"""

import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastmcp import FastMCP
from pydantic import Field

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
load_dotenv(_ROOT / ".env")

from config.branding import APP_NAME, APP_SLUG, MCP_SERVER_NAME  # noqa: E402


API_BASE = os.environ.get("MCP_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
MCP_TOKEN = os.environ.get("MCP_API_TOKEN", f"{APP_SLUG}-mcp-dev-token")
MAX_AMOUNT_CLP = int(os.environ.get("MCP_MAX_AMOUNT_CLP", "500000"))

mcp = FastMCP(name=MCP_SERVER_NAME, stateless_http=True)


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {MCP_TOKEN}", "Content-Type": "application/json"}


@mcp.tool(annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True})
async def listar_cobros(estado: str | None = Field(default=None, description="pendiente, parcial, pagada o propuesta")) -> dict:
    """Lista los cobros registrados en la aplicación (solo lectura)."""
    params = {"estado": estado} if estado else {}
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(f"{API_BASE}/cobros/api/mcp/cobros/", params=params, headers=_headers())
        r.raise_for_status()
        return r.json()


@mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True})
async def proponer_cobro(
    concepto: str = Field(min_length=2, max_length=160, description="Concepto del cobro"),
    monto_clp: int = Field(gt=0, description="Monto entero en CLP"),
    idempotency_key: str = Field(min_length=4, description="Clave única anti duplicados"),
) -> dict:
    """Paso 1: crea una solicitud en estado 'propuesta'. Requiere confirmación humana antes de habilitar pago."""
    if monto_clp > MAX_AMOUNT_CLP:
        raise ValueError(f"Bloqueado por límite de agente: ${monto_clp} supera máximo de ${MAX_AMOUNT_CLP} CLP.")
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(
            f"{API_BASE}/cobros/api/mcp/cobros/",
            json={"concepto": concepto, "monto_clp": monto_clp, "idempotency_key": idempotency_key},
            headers=_headers(),
        )
        r.raise_for_status()
        return r.json()


@mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False})
async def confirmar_cobro(
    solicitud_id: int = Field(gt=0, description="ID de la propuesta"),
    confirmado_por_humano: bool = Field(description="Debe ser True solo tras confirmación explícita del usuario"),
) -> dict:
    """Paso 2: pasa la propuesta a 'pendiente' y devuelve el link/QR público pagable vía Payku."""
    if not confirmado_por_humano:
        raise ValueError("Confirmación humana obligatoria.")
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(
            f"{API_BASE}/cobros/api/mcp/cobros/{solicitud_id}/confirmar/",
            headers=_headers(),
        )
        r.raise_for_status()
        return r.json()


if __name__ == "__main__":
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    if transport == "stdio":
        print(f"Iniciando {APP_NAME} MCP Server por stdio...", file=sys.stderr)
        mcp.run(transport="stdio")
    else:
        mcp.run(transport="streamable-http", host="0.0.0.0", port=int(os.environ.get("MCP_PORT", "8002")), path="/mcp")
