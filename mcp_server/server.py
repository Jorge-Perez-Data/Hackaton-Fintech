"""
Servidor MCP de AlTiro (Rol B).
Regla de arquitectura: este MCP habla EXCLUSIVAMENTE con el backend FastAPI
(nunca recibe ni toca tokens de Payku) y exige 2 pasos (proponer -> confirmar)
con aprobación humana antes de habilitar cualquier cobro.
"""

import os
import sys
import httpx
from pydantic import Field
from fastmcp import FastMCP


API_BASE = os.environ.get("MCP_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
USER_JWT = os.environ.get("MCP_USER_JWT", "")
MAX_AMOUNT_CLP = int(os.environ.get("MCP_MAX_AMOUNT_CLP", "500000"))

mcp = FastMCP(name="altiro-mcp", stateless_http=True)


def _auth_headers() -> dict[str, str]:
    if not USER_JWT:
        raise ValueError("Configura MCP_USER_JWT en el entorno (obtenido desde POST /api/v1/auth/login).")
    return {"Authorization": f"Bearer {USER_JWT}"}


@mcp.tool(annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True})
async def listar_cobros(estado: str | None = Field(default=None, description="Filtrar por pendiente, parcial, pagada o propuesta")) -> dict:
    """Lista las solicitudes de cobro del usuario autenticado (solo lectura)."""
    params = {"estado": estado} if estado else {}
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(f"{API_BASE}/api/v1/cobros", params=params, headers=_auth_headers())
        r.raise_for_status()
        items = r.json()[:20]
    return {"total_mostrados": len(items), "cobros": items}


@mcp.tool(annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True})
async def estado_cobro(solicitud_id: int = Field(gt=0, description="ID numérico de la solicitud de cobro")) -> dict:
    """Consulta el estado detallado y los pagos conciliados de una solicitud."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(f"{API_BASE}/api/v1/cobros/{solicitud_id}", headers=_auth_headers())
        r.raise_for_status()
        return r.json()


@mcp.tool(annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True})
async def resumen_ventas() -> dict:
    """Obtiene métricas BI de cobros propios (sin leer cartolas bancarias)."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(f"{API_BASE}/api/v1/bi/resumen", headers=_auth_headers())
        r.raise_for_status()
        return r.json()


@mcp.tool(annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True})
async def clientes_frecuentes() -> dict:
    """Lista clientes frecuentes y cobros pendientes desde el ledger propio."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(f"{API_BASE}/api/v1/bi/clientes", headers=_auth_headers())
        r.raise_for_status()
        return {"clientes": r.json()[:20]}


@mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True})
async def proponer_cobro(
    concepto: str = Field(min_length=2, max_length=160, description="Descripción del cobro"),
    monto_clp: int = Field(gt=0, description="Monto entero en pesos chilenos (CLP)"),
    pagador_alias: str = Field(default="Cliente", description="Nombre o alias de quien paga"),
    idempotency_key: str = Field(min_length=4, description="Clave única para evitar duplicados"),
) -> dict:
    """Paso 1 (seguro): crea una solicitud en estado 'propuesta'. NO permite pagar hasta confirmación humana."""
    if monto_clp > MAX_AMOUNT_CLP:
        raise ValueError(f"Bloqueado por política: monto {monto_clp} CLP supera tope de agente ({MAX_AMOUNT_CLP} CLP).")
    payload = {
        "modo": "single",
        "concepto": concepto,
        "monto_total_clp": monto_clp,
        "partes": [{"pagador_alias": pagador_alias, "pagador_email": "pagador@altiro.cl"}],
        "estado_inicial": "propuesta",
        "idempotency_key": idempotency_key,
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(f"{API_BASE}/api/v1/cobros", json=payload, headers=_auth_headers())
        r.raise_for_status()
        sol = r.json()
    return {
        "requiere_confirmacion_humana": True,
        "solicitud_id": sol["id"],
        "codigo": sol["codigo"],
        "monto_total_clp": sol["monto_total_clp"],
        "mensaje": "Propuesta creada. Pide confirmación explícita al usuario antes de llamar a confirmar_cobro.",
    }


@mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False})
async def confirmar_cobro(
    solicitud_id: int = Field(gt=0, description="ID de la propuesta previamente creada"),
    confirmado_por_humano: bool = Field(description="Debe ser True solo tras aprobación explícita del usuario"),
) -> dict:
    """Paso 2: habilita la propuesta para recibir pagos vía Payku y devuelve el link/QR público."""
    if not confirmado_por_humano:
        raise ValueError("Operación bloqueada: confirmar_cobro exige confirmación explícita del usuario.")
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(f"{API_BASE}/api/v1/cobros/{solicitud_id}/confirmar", headers=_auth_headers())
        r.raise_for_status()
        return r.json()


if __name__ == "__main__":
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    if transport == "stdio":
        print("Iniciando AlTiro MCP Server por stdio...", file=sys.stderr)
        mcp.run(transport="stdio")
    else:
        mcp.run(transport="streamable-http", host="0.0.0.0", port=int(os.environ.get("MCP_PORT", "8002")), path="/mcp")
