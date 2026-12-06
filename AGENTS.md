# AlTiro — Reglas del Proyecto (Django 100% + Payku + MCP)

> Lee `docs/guia-payku-oficial.md` y `docs/contexto-hackathon-payku-v2.md` antes de hacer cambios estructurales.
> Documentación oficial Payku para LLMs: `https://docs.payku.com/ai/payku-docs-es.md`

## Arquitectura 100% Django (cero colisiones entre roles)
- **`cobros/`:** modelos compartidos (`Receptor`, `SolicitudCobro`, `Parte`, `ItemBoleta`, `EventoPago`), adaptador `cobros/providers/payku.py` (`PaymentProvider`), lista/detalle/crear cobro, QR + cuenta regresiva + sondeo cada 3 s y BI (`Mi plata`).
- **`cuentas/`:** Login (`django.contrib.auth` por correo/RUT/teléfono + Google/Apple SSO), Registro y Alta del Receptor (RUT, banco, tipo/nro cuenta, alias, teléfono).
- **`publico/`:** Vista pública del pagador sin cuenta (`/p/<token_publico>/`), QR fijo (`/u/<alias>/`), retorno (`/pago/retorno/`) y webhook Payku (`/webhooks/payku/`).
- **`boletas/` [Dueño exclusivo: Rol OCR]:** Escaneo de boletas con IA (`boletas/parser.py`, `boletas/views.py`) con validación matemática + propina 10% + defensa *prompt injection*.
- **`mcp_server/` [Dueño exclusivo: Rol MCP]:** Servidor FastMCP conectado a `/cobros/api/mcp/...`, nunca toca tokens de Payku directamente.

## Reglas financieras obligatorias
1. **Solo Payku Sandbox (`https://des.payku.cl/api`).** Tokens únicamente en `.env`, nunca en git.
2. **Validar JSON `status`:** Payku puede devolver HTTP 200 con `{"status": "failed"}`.
3. **Webhooks idempotentes:** re-consultar `GET /api/transaction/{id}` antes de marcar `pagada`.
4. **Cero datos bancarios del pagador:** descartar RUT/banco/cuenta del pagador devueltos por Payku. No leemos cartolas.
5. **Montos en enteros CLP (`BigIntegerField`):** nunca usar `float` para dinero.
