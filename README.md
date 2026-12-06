# AlTiro — Cobros con QR y Pagos P2P/Pyme (Django 100% + Payku)

> Proyecto base 100% **Django** para **Hack Infra Futuro 2026 — Track Fintech / Plata (Payku)**.
> Payku mueve el dinero; AlTiro orquesta el alta del receptor, cobros con QR dinámico (`/p/<token>`), boletas con IA, conciliación por webhook y MCP.

---

## Estructura del Proyecto (4 apps Django + MCP)

```text
altiro-payku/
├── manage.py
├── config/          # branding.py (nombre único), context_processors.py, settings.py, urls.py, wsgi.py
├── templates/       # base.html móvil PWA
├── static/          # css/app.css, sw.js (manifest.json se sirve dinámico desde /manifest.json)
├── cuentas/         # Login (correo/RUT/teléfono + Google/Apple), registro (django.contrib.auth), alta receptor (RUT, banco, cuenta, alias, teléfono)
├── cobros/          # Modelos compartidos (Receptor, SolicitudCobro, Parte, ItemBoleta, EventoPago), PaykuAdapter, crear cobro, QR + cuenta regresiva + sondeo 3s, lista/detalle, BI
├── publico/         # Vista pública pagador (/p/<token>), QR fijo (/u/<alias>), retorno Payku, webhook (/webhooks/payku/)
├── boletas/         # [Rol OCR] Escaneo de boletas con IA + validación suma + propina 10% + anti prompt injection
├── mcp_server/      # [Rol MCP] FastMCP conectado a /cobros/api/mcp/...
└── docs/            # Guía oficial de Payku + documentos v1 y v2 del equipo
```

---

## Arranque local en 1 minuto

```powershell
# 1. Crear .env desde plantilla
Copy-Item .env.example .env

# 2. Activar entorno e instalar dependencias (Python 3.11+)
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 3. Migrar DB y cargar datos demo
python manage.py migrate
python manage.py seed_demo

# 4. Correr servidor
python manage.py runserver 8000
```

Abre `http://127.0.0.1:8000/cuentas/login/`
- **Usuario demo:** `camila@altiro.cl` · `18.456.789-K` · `+56 9 8765 4321`
- **Clave:** `altiro2026` (o botones **Continuar con Google / Apple**)
- **Django Admin:** `http://127.0.0.1:8000/admin/`

### Cambiar el nombre del proyecto en un solo lugar
Toda la identidad de la app está centralizada en [`config/branding.py`](config/branding.py) (y sobreescribible vía `APP_NAME` en `.env`). Al cambiar `APP_NAME` ahí, se actualizan automáticamente todos los templates HTML, el monograma del header/login, `/manifest.json`, Django Admin, el prefijo de los códigos de cobro, los correos demo y el servidor MCP.

### Correr tests automatizados
```powershell
python manage.py test -v 2
```

### Conectar a Supabase (DB compartida del equipo)
1. En tu `.env` local (nunca subir a Git) pega `SUPABASE_URL`, `SUPABASE_SECRET_KEY` y —para que Django ORM cree y use las tablas directo en el PostgreSQL de Supabase— pega la URI de **Connect → Session Pooler** en `DATABASE_URL` (con `?sslmode=require`).
2. Verifica la conexión y aplica migraciones:
   ```powershell
   python manage.py check_supabase
   python manage.py migrate
   python manage.py seed_demo
   ```

### Probar Payku Sandbox real
Pega tu `PAYKU_PUBLIC_TOKEN` en `.env` (manteniendo `PAYKU_BASE_URL=https://des.payku.cl/api`) y expón tu servidor con `cloudflared tunnel --url http://localhost:8000` actualizando `PUBLIC_BASE_URL` en `.env`. Mientras `PAYKU_PUBLIC_TOKEN` esté vacío, corre automáticamente el simulador local para que el equipo de Frontend no se bloquee.
