# Documento base: Hackathon Payku, Track Fintech y Dinero (v2)

> **Estado:** borrador de trabajo del equipo. Reemplaza al v1 en alcance y posicionamiento. Fecha: 5 de diciembre de 2026.
>
> **Cómo leerlo:** cada punto tiene una etiqueta.
> - **[DECIDIDO]**: lo dijo el equipo.
> - **[PROPUESTO]**: recomendación hecha durante la conversación, sin aprobar.
> - **[POR CONFIRMAR]**: dato o decisión pendiente. Todos están reunidos en la sección 14.
>
> **Advertencia sobre las fuentes:** varios datos sobre Payku y sobre la normativa vienen de blogs y artículos de terceros, no de documentos oficiales. Cada vez que es así se indica. Nada de esto es asesoría legal ni tributaria.

---

## 0. Resumen de una página

**Qué somos.** [DECIDIDO] Una **pasarela y facilitador de pagos**: una web móvil que permite crear cobros y pagarlos con QR, sin gestionar cuentas bancarias ni leer cartolas. Payku mueve el dinero, nosotros creamos y seguimos los cobros.

**Para quién.** [DECIDIDO] Para **cualquiera**: personas naturales, vendedores, pymes, feriantes, puntos de venta formales e informales, y también cobros entre amigos. Usuario, vendedor y cliente son roles, no tipos de cuenta.

**Qué hace.**
1. [DECIDIDO] Genera un **QR dinámico** de cobro.
2. [DECIDIDO] Guarda un subconjunto de datos de los cobros para **análisis (BI)** y apunta a "entender tu propia plata".
3. [DECIDIDO] **OCR + LLM** para escanear boletas o facturas y **dividir el gasto** (la herramienta exacta está por definir).

**Con qué.** [DECIDIDO] Payku como integración principal de backend.

**Cómo nos diferenciamos de Payku.** [PROPUESTO] Payku es el motor de pagos. Nosotros somos la capa de experiencia e inteligencia: cobros con varios pagadores, escaneo de boletas, análisis de lo cobrado y recordatorios, sobre un dominio propio y un adaptador de proveedor intercambiable.

**Extras que se están evaluando.** [PROPUESTO] Un servidor **MCP** para que agentes operen la plataforma con barreras de seguridad, y **NFC** como canal (tag físico). Ambos van después del flujo principal.

**Tres cosas a resolver primero** (detalle en la sección 14):
1. Confirmar con Payku si **Marketplace** está disponible en el sandbox y qué exige a un receptor hoy.
2. Reformular el mensaje de "sin ser empresa" (ver sección 7).
3. Confirmar horas reales, tamaño del equipo y stack.

---

## 1. El hackathon y el track

### 1.1 Enunciado del track

> Pagarle a alguien empieza con "pásame tus datos" y cobrar termina en una planilla. Haz más fácil y seguro mover y entender la plata.

Las láminas indican que el track incluye instrucciones y documentación para integrar Payku durante el evento. En una captura se veía 15 de 36 equipos inscritos en el track (el estado puede haber cambiado).

### 1.2 Áreas sugeridas

Parecen ejemplos y no categorías obligatorias [POR CONFIRMAR con organizadores].

| Área | Descripción oficial |
|---|---|
| Pagos entre personas | Dividir gastos, cobros grupales o pagar con alias o número |
| Pymes e independientes | Cobranza, facturas, ventas por chat y fiado |
| Agentes que manejan plata | Pagan, cobran, negocian precios o se pagan entre ellos |
| Fraude y estafas | Suplantación, cuentas mula, WhatsApp y prompt injection |
| Entender tu propia plata | Gastos, deudas, ahorro y lectura de cartolas |
| Infraestructura financiera | Conciliación, finanzas abiertas y APIs de cobro y pago |

Nuestra propuesta toca cuatro: pagos entre personas, pymes e independientes, entender tu propia plata e infraestructura financiera. Con MCP, también agentes que manejan plata.

### 1.3 Rúbrica

| Criterio | Peso | Pregunta del jurado |
|---|---|---|
| **Impacto** | 35% | ¿Cuánto mejoraría la vida de las personas si este proyecto prospera? |
| **Creatividad** | 25% | ¿Es novedosa, significativamente mejor, o una copia de lo que ya existe? |
| **Funcionalidad** | 25% | ¿El flujo principal funciona de principio a fin, o se queda en promesas? |
| **Complejidad técnica** | 15% | ¿Es una capa superficial sobre algo existente o un sistema real? |

Lectura práctica: el impacto pesa más, así que el pitch parte de una persona real. La funcionalidad exige una demo que funcione. La complejidad pregunta explícitamente por "capa superficial", por eso importa tener dominio propio y no ser solo un envoltorio de Payku (sección 8).

---

## 2. Alcance

### 2.1 Plataforma

- [DECIDIDO] **Web responsive pensada primero para celular.** Se acota a web móvil por tiempo. La referencia es el modelo de apps como Discord o Teams, que por debajo usan tecnología del navegador.
- [PROPUESTO] Hacerla **instalable como PWA** (icono en la pantalla de inicio, HTTPS obligatorio). No se publica en tiendas de apps. Un envoltorio nativo solo si sobra tiempo, y probablemente no sobrará.
- [PROPUESTO] La cámara para escanear boletas se usa desde el navegador (selector de archivo con captura).
- [POR CONFIRMAR] Navegadores a soportar en la demo (Chrome en Android y Safari en iPhone como mínimo).

### 2.2 Qué somos y qué no

**Somos** [DECIDIDO]:
- Una pasarela y facilitador de pagos: creamos, seguimos y conciliamos cobros.
- El puente entre las personas y los medios de pago. El dinero lo mueve Payku.

**No somos** [DECIDIDO]:
- Una app bancaria ni de gestión de cuentas.
- Un lector de cartolas. No intervenimos en cartolas.
- Quien custodia saldos de terceros.

**"Banca en línea online"** [POR CONFIRMAR]: mi interpretación es que significa "el cliente paga desde su banco por internet". Eso no es una función propia: es un medio de pago por transferencia que Payku ya ofrece (Etpay, Fintoc, Floid). Si querían decir otra cosa, hay que corregirlo.

**"Puente entre las personas y el banco"** [DECIDIDO]: se entiende como lo anterior. Nosotros no iniciamos pagos ni tocamos cuentas por nuestra cuenta; delegamos en Payku.

### 2.3 Usuarios (agnóstico)

[DECIDIDO] La plataforma no se limita al comercio. Una persona puede cobrar hoy y pagar mañana con la misma cuenta.

- **Receptor** (quien cobra): único que debe registrarse con Payku.
- **Pagador**: no necesita cuenta. Abre el link o escanea el QR y paga con su medio.
- Personas de ejemplo para el pitch: vendedora de feria, peluquero a domicilio, diseñadora freelance, grupo de amigos que divide una cuenta.

### 2.4 Funcionalidades

**Imprescindible (flujo que se evalúa)**
1. El receptor se registra.
2. Crea un cobro (monto y concepto) y obtiene un **QR dinámico** con vencimiento.
3. El pagador escanea y paga (tarjeta de prueba en sandbox).
4. El cobro se actualiza a pagado y aparece en el panel.

**Segunda prioridad**
- **Cobro con varios pagadores** (dividir un gasto en partes).
- **Escaneo de boletas o facturas con OCR + LLM** y reparto por ítem.
- **Análisis (BI)** de lo cobrado: ventas por día y hora, ticket promedio, clientes frecuentes, qué se vende más, quién debe.
- Recordatorios de cobros pendientes.

**Opcionales (Fase 3 o pitch)**
- Servidor **MCP** (sección 10).
- **Tag NFC** como canal de entrega del cobro (sección 11).
- QR fijo del receptor.
- Cobros recurrentes (suscripciones de Payku).

**Fuera de alcance**
- Gestión de cuentas, cartolas y saldos.
- Aceptación de tarjetas presencial con el celular (Tap to Pay): requiere adquirente certificado.
- Facturación o boleta electrónica con el SII.
- Pagos en producción: todo en sandbox.
- App móvil nativa.

---

## 3. Concepto central del dominio

[PROPUESTO] Todo es una **solicitud de cobro con uno o más pagadores**:

| Caso | Pagadores | Cómo se modela |
|---|---|---|
| Vendedor y cliente | 1 | 1 solicitud, 1 parte, 1 QR |
| Entre amigos | N | 1 solicitud, N partes con montos iguales |
| Boleta escaneada | N | 1 solicitud, ítems asignados a cada parte |

Así el alcance amplio (personas, ferias, pymes, amigos) es **un solo motor**, no cuatro productos.

**Entidades mínimas**
- `usuario`: datos básicos, id de cliente en Payku, estado de verificación.
- `solicitud_cobro`: dueño, concepto, categoría, monto total, estado, vencimiento.
- `parte`: pagador (alias o email), monto, estado, id de transacción Payku, URL de pago.
- `item`: descripción, monto, parte asignada (si viene de boleta).
- `evento_pago`: origen (webhook o consulta), estado reportado, fecha. Permite auditar.

**Estados de una solicitud:** borrador → propuesta → pendiente → parcial → pagada, con vencida, cancelada y reembolsada como salidas.

**Reglas de diseño**
- **Guardamos registros de cobros, no saldos ni datos bancarios.** Es coherente con "no tocamos cuentas".
- En respuestas de consulta de Payku la documentación de ejemplo muestra datos del pagador (RUT, banco, número de cuenta). **No los persistimos.**
- Procesamiento de webhooks **idempotente** (que llegue dos veces no duplique nada).
- Un **adaptador de proveedor de pago** con `crear_cobro`, `consultar_estado` y `reembolsar`. Payku es la primera implementación (sección 8).

---

## 4. Datos para análisis (BI) y "entender tu propia plata"

[DECIDIDO] Se guarda un **subconjunto de datos de los cobros**, sin cartolas ni cuentas.

**Qué datos nacen del propio cobro:** concepto, categoría, ítems (si hay boleta), monto, hora y día, medio de pago (Payku informa el medio usado), estado, tiempo hasta el pago, pagador (alias o email).

**Qué se puede mostrar**
- Ventas por día y hora, y ticket promedio.
- Qué se vende más y quiénes son los clientes frecuentes.
- Quién debe y quién suele pagar tarde.
- Para personas: gastos compartidos y deudas entre amigos.

**Privacidad** [PROPUESTO]: el dato es nuestro (nace de la app), mínimo y sin identificadores bancarios. Para la demo, solo datos ficticios.

---

## 5. OCR + LLM para boletas

[DECIDIDO] Se escanean boletas o facturas para dividir el gasto. [POR DEFINIR] cómo se implementa.

**Recomendación** [PROPUESTO]: no usar OCR separado. Un modelo con visión (por ejemplo Claude) recibe la foto y devuelve ítems, precios y total en JSON en una sola llamada.

**Salvaguardas obligatorias**
- Validar que la suma de ítems coincida con el total.
- Mostrar el resultado para que el usuario lo corrija **antes de cobrar**.
- Tratar el texto de la boleta como dato no confiable (riesgo de prompt injection).
- Confirmar si hay créditos de API disponibles en el hackathon y revisar el modelo vigente en la documentación de Anthropic.

**Flujo:** foto → extracción → revisión → asignación de ítems a personas → un link o QR por parte.

---

## 6. Qué es Payku y cómo se usa

### 6.1 Qué hace

Plataforma de pagos chilena. Se describe como pasarela todo-en-uno para negocios en Chile y Perú: tarjetas, transferencias y billeteras, suscripciones, pagos masivos y API REST, con certificaciones PCI DSS y SOC 2 (descripción de Payku, no verificada de forma independiente). Una guía de julio de 2026 menciona botón de pago para redes sociales, plugins y herramientas para marketplaces, con tarifas desde 2,79% + IVA.

**Lo que ofrece la API pública (versión 2.1.01 de la documentación):**

| Función | Endpoint | Uso para nosotros |
|---|---|---|
| Crear cobro | `POST /api/transaction` | Devuelve `id` y `url` de pago (de ahí sale el QR) |
| Consultar cobro | `GET /api/transaction/{id}` | Confirmar el estado real |
| Listar cobros | `GET /api/transaction` | Conciliación y panel |
| Registrar receptor (Marketplace) | `POST /api/maclient` | Alta del receptor con RUT y cuenta bancaria |
| Definir reparto (Marketplace) | `POST /api/maaffiliation` | Porcentaje de plataforma y de receptor; devuelve token |
| Cobro con reparto | `POST /api/transaction` con `marketplace` | Valor: token de afiliación |
| Anular o reembolsar | `POST /api/nullification` | Requiere `Sign` |
| Mall | `POST /api/mall` | Varios comercios en un pago (requiere `Sign`) |
| Eventos | `POST /api/event` | Ventas con reparto a beneficiarios |
| Suscripciones | `POST /api/suclient` y planes | Cobros recurrentes (planes sin revisar) |
| Escrow | `POST /api/escrow` | Solo cuentas autorizadas por Payku |

**Lo que no vi en la API** (según lo que alcancé a leer): generación de QR, solicitudes con varios pagadores y detalle por ítem. Eso es lo que construimos nosotros. No pude verificar si el panel de Payku ofrece link de pago o QR; hay que revisarlo (sección 14).

### 6.2 Entornos y autenticación

| Tema | Detalle |
|---|---|
| Sandbox | `https://des.payku.cl/api` |
| Producción | `https://app.payku.cl/api` (no usar en el hackathon) |
| Autenticación | Header `Authorization: Bearer TOKEN-PÚBLICO` |
| Tokens | Cuenta Payku, sección *Integración* |
| Conexión | TLS 1.3 |
| Firma (`Sign`) | HMAC-SHA256 con el token privado; solo en suscripciones, anulaciones y Mall |
| Postman | Colección y entorno oficiales que calculan el `Sign` |

**Los errores pueden venir con HTTP 200.** Siempre se lee el campo `status` del JSON (`success` o `failed`) y el mensaje de error.

### 6.3 Crear un cobro

Campos de `POST /api/transaction`: `email`, `order`, `subject` y `amount` son obligatorios. Opcionales: `currency`, `payment`, `expired` (al menos 5 minutos en el futuro, hora de Santiago, exige `urlreturn`), `urlreturn`, `urlnotify` y `additional_parameters` (incluye `order_ext` para nuestro identificador).

**Medios de pago (`payment`):** 1 Webpay, 4 Etpay (transferencia), 6 Pago46, 9 Mach, 19 Fintoc (transferencia), 23 Tenpo, 26 Floid (transferencia), 31 Google Pay y Apple Pay, 99 todos, 100 a 102 Webpay en cuotas. Para 4, 19 y 26 se exigen datos adicionales, entre ellos `payer_rut`.

**Estados:** `register`, `pending`, `success`, `rejected`, `refunded partial`, `refunded`.

### 6.4 Webhook

- Payku hace POST a `urlnotify` con `transaction_id`, `payment_key`, `transaction_key`, `verification_key`, `order` y `status`.
- La documentación también describe un callback configurable desde la aplicación, con otro formato. [POR CONFIRMAR] cuál usaremos.
- [PROPUESTO] No confiar solo en el payload: re-consultar `GET /api/transaction/{id}` antes de marcar un cobro como pagado.
- Para recibirlos hace falta una URL pública. [PROPUESTO] Desplegar temprano en un hosting con HTTPS en vez de depender de un túnel.

### 6.5 Datos de prueba (sandbox)

| Caso | Dato |
|---|---|
| Visa aprobada | `4051 8856 0044 6623`, CVV 123, cualquier vencimiento |
| Amex aprobada | `3700 0000 0002 032`, CVV 1234 |
| Mastercard rechazada | `5186 0595 5959 0568`, CVV 123 |
| Redcompra aprobada | `4051 8842 3993 7763` |
| Redcompra rechazada | `5186 0085 4123 3829` |
| Formulario del banco | RUT `11.111.111-1`, clave `123` |

### 6.6 Códigos de error HTTP

400 solicitud inválida, 401 token o firma incorrectos, 403 sin permiso, 404 no encontrado, 422 no procesable, 429 demasiadas solicitudes, 5xx problema del servidor.

### 6.7 Seguridad

Tokens en `.env` y nunca en el repositorio. Todo con datos ficticios y en sandbox. No guardamos datos de tarjetas: el pago ocurre en la página de Payku.

---

## 7. Inscripción en Payku y la pregunta de "sin ser empresa"

### 7.1 Quién necesita registrarse

- **El pagador no necesita nada.**
- **Solo quien recibe plata** se registra.

### 7.2 Flujo de inscripción descrito

Según una guía de ayuda de hace más de dos años (hay que reconfirmarlo con Payku):
1. Registrar correo y contraseña; se confirma con un email de activación.
2. Elegir tipo de cuenta (persona o empresa) con el RUT; para persona natural, nombre, apellido y dirección.
3. Subir una selfie con la cédula y fotos de ambos lados del carnet.
4. Payku valida los datos; la cuenta puede vender mientras tanto.
5. Configurar la cuenta bancaria donde se depositan los fondos.

Para integrar solo se necesitan los tokens público y privado de la sección *Integración*.

### 7.3 Tres modelos de conexión

| Modelo | Cómo funciona | Pro | Contra |
|---|---|---|---|
| **A. Una sola cuenta Payku (la nuestra)** | Todos los pagos caen en nuestra cuenta y repartimos | Fácil | Nos convierte en custodios de plata de terceros; contradice "no tocamos cuentas" |
| **B. Marketplace** | Cada receptor se registra con `maclient` (RUT y cuenta) y Payku reparte con comisión | Payku mueve el dinero; alineado con nuestro posicionamiento | Hay que confirmar disponibilidad; la verificación recae en el receptor |
| **C. Cada receptor con su cuenta Payku** | Usamos su token para crear cobros a su nombre | La plata va directo al receptor | Mucha fricción de entrada |

[PROPUESTO] Modelo **B**, con **C** como plan alternativo. [POR CONFIRMAR] con Payku.

### 7.4 Advertencia sobre "no ser empresa"

El diferenciador "cobrar sin estar registrado como empresa" choca con un cambio normativo, según fuentes secundarias (blogs de estudios contables y de plataformas, no el SII directamente):

- Desde enero de 2026, los administradores de medios de pago electrónico y plataformas de intermediación deben exigir la acreditación del **inicio de actividades** antes de dejar operar (Ley 21.713).
- **Iniciar actividades no es crear una empresa:** se puede hacer como persona natural, por internet y gratis, en el SII.
- Existe un **Registro de actividades de subsistencia** que reemplaza el inicio de actividades. Según un estudio contable que cita la Resolución Ex. SII N°193: solo persona natural, una única actividad, ventas solo a consumidores finales, promedio mensual de ingresos hasta 5 UTM (unos $360.000 con la UTM de noviembre de 2026), y salida permanente del registro si se supera el tope. El plazo especial para quienes ya operaban venció el 30 de junio de 2026.
- Antes de 2026, reseñas de Payku decían que no hacía falta una empresa constituida. [POR CONFIRMAR] qué exige Payku hoy.
- Otras pasarelas chilenas piden negocio con inicio de actividades o RUT de empresa.

**Reformulación sugerida del mensaje** [PROPUESTO]: *"Cobra con tu RUT de persona natural, sin montar una empresa ni arrendar una máquina."* En lugar de "sin ser empresa". Validar con mentores antes de usarla.

[POR CONFIRMAR] quién es el "proveedor de medios de pago" obligado a pedir el inicio de actividades cuando intermediamos: Payku, nosotros o ambos.

---

## 8. Diferenciación frente a Payku

[PROPUESTO] Payku es el motor; el producto es todo lo que él no hace.

| Payku (motor) | Nosotros (producto) |
|---|---|
| Procesa el pago y ofrece medios | Entiende qué se cobra y a quién |
| Deposita y reparte con Marketplace | Orquesta cobros con varios pagadores |
| Devuelve una URL | Entrega QR, link o canal según el contexto |
| Lista transacciones | Convierte los cobros en análisis útil |
| Notifica con webhook | Mantiene estados, recordatorios y conciliación |

**Diferenciadores, de más a menos factibles**
1. Cobro con varios pagadores.
2. Escaneo de boletas con IA y reparto por ítem.
3. Cobrar en segundos desde el celular, sin formularios.
4. Análisis de lo cobrado.
5. **Independencia del proveedor de pago** (adaptador intercambiable).

**Arquitectura que lo demuestra** (responde a "capa superficial"):
- **Dominio propio** (sección 3) en nuestra base.
- **Adaptador de proveedor** con una interfaz estable; Payku es la primera implementación.

**Frase de pitch** [PROPUESTO]: *"Payku mueve el dinero. Nosotros hacemos que cobrar y dividir sea tan simple como mandar un mensaje, y que quien cobra entienda qué le entra."*

---

## 9. Discovery: qué existe y qué podemos aprender

[DECIDIDO] El pitch y el discovery se apoyan en soluciones existentes. Hallazgos hasta ahora (fuentes secundarias):

**En Chile**
- **Mercado Pago QR:** en Chile desde 2019. El comercio se inscribe, genera su QR gratis y lo imprime; el cliente necesita la app de Mercado Pago o Mercado Libre y escribe el monto. Servipag también incorporó el pago con QR junto a Mercado Pago.
- **Billeteras:** MACH (BCI), Chek (Ripley), Tenpo, Mercado Pago, Fpay y Khipu son las más mencionadas.
- **Pagos por contacto:** PagoRut de BancoEstado, Paga2 de Scotia y Banco de Chile, y pagos al teléfono en Mach y Tenpo (según un informe del Banco Central de 2024). [POR CONFIRMAR] que "RutPay" en las notas del equipo se refiere a PagoRut.
- **Revolut:** no se revisó qué hace en Chile.
- **Banco Central:** estudia un esquema de pagos al estilo Pix con QR, alias e interoperabilidad para pequeños comercios y ferias; el Informe de Sistemas de Pago 2026 lo menciona como prioridad. Solo cerca del 10% de las transferencias interbancarias son de personas a empresas.

**Modelos internacionales** [DECIDIDO que es válido traer un modelo que no exista aún en Chile]
- **Pix (Brasil):** lo usan tres de cada cuatro brasileños; se apoya en un riel público.
- **Alipay y WeChat Pay (China):** el QR es la unidad básica y una misma cuenta sirve para cobrar y pagar, incluso en puestos callejeros. Referencia para el modelo "agnóstico a quién lo usa".
- **Tap to Pay (SoftPOS):** en Chile ya existe con Klap (Tap on Phone), SumUp y Compraqui (Geopagos).

**Cómo usarlo en el pitch**
- La mayoría de las soluciones exigen app o cuenta propia; nosotros somos una capa simple sobre cualquier banco o billetera.
- El problema está validado por el Banco Central, pero el riel público aún no existe.
- **Riesgo:** si llega un "Pix chileno", podría absorber parte del problema. La ventaja debe estar en lo que hay encima del pago (cobros divididos, boletas, análisis).

**Marco regulatorio** (contexto, no asesoría): la Ley Fintec (21.521) crea el Sistema de Finanzas Abiertas, que según la CMF entra en vigencia en julio de 2027, e incluye la figura de **iniciador de pagos**. En el hackathon el movimiento de dinero lo hace Payku y debe decirse explícitamente en el pitch.

---

## 10. MCP: interfaz para agentes

[PROPUESTO] Un servidor **MCP** que permita que agentes (Claude Desktop, el chat de la web, un bot de WhatsApp) operen la plataforma. Encaja con el área "Agentes que manejan plata".

**Decisión de diseño:** el MCP habla con **nuestro backend**, no directo con Payku. Así el agente usa nuestras reglas y datos, y los tokens de Payku nunca llegan al modelo.

**Herramientas de lectura:** `listar_cobros`, `estado_cobro`, `cobros_pendientes`, `resumen_ventas`, `clientes_frecuentes`.

**Herramientas de escritura:** `proponer_cobro`, `proponer_cobro_dividido`, `confirmar_cobro`, `enviar_recordatorio`, `leer_boleta`.

**Barreras de seguridad**
- Dos pasos para mover plata: proponer y luego confirmar, con aprobación humana.
- Límites de monto y claves de idempotencia.
- Bitácora de auditoría.
- Acceso por usuario (cada agente ve solo lo del usuario que lo autorizó).
- El contenido de boletas y mensajes es dato, nunca instrucciones.

**Demo estrella:** subir una boleta con una instrucción maliciosa y mostrar que el sistema la bloquea.

**Detalles técnicos:** MCP es un estándar abierto con SDK para varios lenguajes (TypeScript, Python y otros). Para servidores remotos el transporte actual es Streamable HTTP con autenticación. Se prueba con el MCP Inspector. Un servidor local por stdio no debe escribir en stdout. [PROPUESTO] Para la demo, servidor local por stdio con Claude Desktop, para no depender de hosting.

**Prioridad:** va **después** del flujo principal. Si el backend ya tiene funciones limpias, el MCP es una capa delgada. [POR CONFIRMAR] qué cliente usaremos en la demo.

---

## 11. NFC

Hay que distinguir dos cosas.

**1. Aceptar tarjetas o billeteras con el celular (Tap to Pay).** Fuera de alcance: exige adquirente certificado, y en la API de Payku revisada no vi pago presencial. Queda como línea de futuro mediante un socio.

**2. NFC como canal para entregar el cobro.** [PROPUESTO, opcional]
- La API Web NFC del navegador solo trabaja con **tags NDEF**; no soporta comunicación celular a celular ni emulación de tarjeta.
- Se puede escribir en un tag físico (sticker) la URL de la página de cobro del receptor, y hacerlo de solo lectura (irreversible).
- Funciona solo como respuesta a un gesto del usuario, con permiso, NFC activo y HTTPS. Está pensada para Chrome en Android; hasta donde sé, Safari en iPhone no la soporta, así que escribir tags se haría desde Android. [POR CONFIRMAR] probando en ambos sistemas.
- El tag apunta a la página del receptor, que muestra el **cobro abierto** con nombre y monto antes de pagar.
- **Riesgo:** alguien pega su propio sticker encima. Mitigación: nombre verificado, tags de solo lectura y alerta si el cobro no coincide.

Se presenta como **un canal más** (QR, link, WhatsApp, sticker NFC) sobre el mismo motor. Con plan B de QR si el tag falla.

---

## 12. Plan de trabajo

**Supuestos** [POR CONFIRMAR]: 4 personas y unas 24 horas de trabajo efectivo. Si cambian, se escalan las horas y se mantiene el orden.

### 12.1 Roles

| Rol | Responsabilidad |
|---|---|
| A. Payku y backend | Integración con Payku, webhooks, base de datos, adaptador de proveedor |
| B. IA y agente | OCR + LLM, lógica de división, MCP |
| C. Interfaz | Web móvil: registro, QR, panel |
| D. Pitch y demo | Historia, discovery, slides, video de respaldo, pruebas |

D también apoya probando lo que terminan los demás y trabaja el pitch desde el inicio (el impacto pesa 35%).

### 12.2 Fases

**Fase 0: Aclarar y decidir (horas 0 a 2)**
- [ ] Preguntas a mentores de Payku (sección 14.2).
- [ ] Conseguir tokens de sandbox y guardarlos en `.env`.
- [ ] Elegir stack, crear el repositorio y desplegar algo mínimo con HTTPS.
- [ ] D define la persona protagonista y busca una estadística oficial.

**Fase 1: Lo más riesgoso primero (horas 2 a 7)**
- [ ] A: cobro de prueba creado, pagado con tarjeta de prueba y webhook recibido.
- [ ] A: probar Marketplace (`maclient`, `maaffiliation`, transacción con token).
- [ ] C: maqueta del flujo (registro, QR, panel) en móvil.
- [ ] B: prototipo de extracción de boletas con validación de suma.
- **Punto de control:** un pago real de sandbox de punta a punta. Si Marketplace no funciona, se pasa al plan B.

**Fase 2: Flujo principal completo (horas 7 a 16)**
- [ ] Registro del receptor conectado al backend.
- [ ] QR dinámico con vencimiento.
- [ ] Webhook verificado re-consultando a Payku.
- [ ] Panel de cobros.
- [ ] Cobro con varios pagadores y reparto de una boleta.
- **Punto de control:** alguien que no escribió el código hace el recorrido completo sin ayuda.

**Fase 3: Diferenciadores (horas 16 a 20)**
- [ ] Análisis básico (ventas por día y hora, ticket promedio).
- [ ] Recordatorios.
- [ ] MCP con herramientas de lectura y proponer/confirmar.
- [ ] Barreras y demo de prompt injection.
- [ ] NFC (opcional).

**Fase 4: Pulir y congelar (horas 20 a 24)**
- [ ] Congelar el código a la hora 20.
- [ ] Video de respaldo de la demo.
- [ ] Ensayar el pitch dos veces con cronómetro.
- [ ] Datos de prueba cargados y demo reseteable con un comando.

### 12.3 Cómo cada decisión suma en la rúbrica

| Criterio | Qué lo respalda |
|---|---|
| Impacto (35%) | Persona concreta, cobro simple para cualquiera, análisis para entender la plata |
| Creatividad (25%) | Cobro con varios pagadores y boletas con IA, agnóstico del rol, MCP |
| Funcionalidad (25%) | Flujo completo con pago real en sandbox y video de respaldo |
| Complejidad (15%) | Dominio propio, adaptador de proveedor, webhooks idempotentes, barreras de seguridad |

### 12.4 Definición de terminado
- Cualquier compañero hace el flujo completo sin ayuda.
- Los errores muestran mensajes claros.
- Hay video de respaldo.
- Los secretos no están en el repositorio.
- Todos saben contar el pitch.

---

## 13. Riesgos y planes B

| Riesgo | Plan B |
|---|---|
| Marketplace no está disponible en el sandbox | Cobro normal con un receptor ficticio; explicar en el pitch cómo se conectaría el reparto |
| Payku exige inicio de actividades al receptor | Presentar el mensaje reformulado (sección 7.4) y mostrarlo como paso de alta |
| El webhook no llega | Consultar el estado por polling cada pocos segundos |
| Falla internet o el sandbox en la demo | Video de respaldo y datos precargados |
| El OCR se equivoca | Validación de suma y revisión humana antes de cobrar |
| El agente interpreta mal un cobro | Siempre dos pasos: proponer y confirmar |
| Cobro duplicado por reintento | Procesamiento idempotente |
| Un "Pix chileno" absorbe el problema | Ventaja en lo que hay sobre el pago, no en el pago |
| El tag NFC falla en la demo | QR como respaldo |
| Falta de tiempo | Recortar desde "opcionales" hacia arriba, nunca el flujo principal |

---

## 14. Decisiones por confirmar

### 14.1 Producto y alcance
- [ ] Confirmar formalmente el alcance de **web móvil / PWA** y los navegadores de la demo.
- [ ] ¿"Banca en línea online" = pago por transferencia desde el banco? (sección 2.2)
- [ ] ¿Entra el **cobro con varios pagadores** y el **OCR de boletas** en la primera versión?
- [ ] ¿Qué canales se muestran: solo QR, o también link, WhatsApp y NFC?
- [ ] ¿Se incluye el **MCP**? ¿Con qué cliente se hace la demo?
- [ ] ¿Qué análisis (BI) entra en la demo?
- [ ] ¿Se muestra la comisión de plataforma y de cuánto?
- [ ] ¿Se adopta el mensaje reformulado de la sección 7.4?

### 14.2 Payku (preguntas para mentores)
- [ ] ¿Marketplace está habilitado en sandbox y producción para personas naturales? ¿Cuántos receptores de prueba?
- [ ] ¿Qué exige hoy Payku a un receptor respecto del inicio de actividades?
- [ ] ¿Quién es el "proveedor de medios de pago" obligado a exigirlo cuando intermediamos?
- [ ] ¿Cuáles son las tarifas vigentes y hay cargo fijo por transacción? (en cobros chicos pesa mucho)
- [ ] ¿En qué plazo se deposita al receptor? La documentación muestra una `deposit_date`, así que no es inmediato.
- [ ] ¿Qué formato de webhook debemos esperar en el sandbox?
- [ ] ¿Hay límite de solicitudes por minuto en el sandbox?
- [ ] ¿El panel de Payku ya ofrece link de pago o QR?
- [ ] ¿Podemos usar escrow en el hackathon?
- [ ] ¿Los organizadores entregan credenciales de sandbox propias?

### 14.3 Técnico
- [ ] Stack (lenguaje, framework, base de datos, hosting con HTTPS).
- [ ] ¿Hay créditos de API de IA en el hackathon? ¿Qué modelo usar para el OCR?
- [ ] ¿Se usa `payment: 99` (todos los medios) o se fuerzan algunos?
- [ ] Qué datos del receptor se piden en el registro.

### 14.4 Equipo y logística
- [ ] Cantidad de personas y horas reales.
- [ ] Asignación de roles A, B, C y D.
- [ ] Hora de congelamiento del código.
- [ ] Duración y formato del pitch, y qué evalúan (código, demo en vivo o ambos).
- [ ] ¿Las seis áreas del track son ejemplos o hay que elegir una?
- [ ] ¿Es obligatorio usar Payku o solo valorado?

### 14.5 Legal y confianza
- [ ] Qué implica recibir y repartir plata de terceros a través de Marketplace, y cómo presentarlo con honestidad en el pitch.
- [ ] Qué datos personales se guardan, por cuánto tiempo y cómo se protegen.

---

## 15. Pitch (3 a 5 minutos, propuesto)

1. **Problema (30 s):** una persona real y su dolor (pedir datos bancarios, anotar en planillas).
2. **Solución (20 s):** una frase.
3. **Demo en vivo (2 min):** registro, QR, pago, panel; si entra, boleta dividida.
4. **Lo técnico (30 s):** dominio propio, adaptador de proveedor, webhooks verificados, barreras para agentes.
5. **Contexto e impacto (30 s):** lo que ya existe, por qué esto es distinto y a quién ayuda.

**Errores a evitar:** abarcar demasiado, depender de una función sin confirmar su disponibilidad, dejar el pitch para el final, mostrar solo diapositivas, citar estadísticas sin fuente.

---

## 16. Instrucciones para Claude Code

### 16.1 Instalación

- **macOS, Linux o WSL:** `curl -fsSL https://claude.ai/install.sh | bash`
- **Homebrew:** `brew install --cask claude-code`
- **Windows:** ver https://code.claude.com/docs/en/setup
- **App de escritorio:** incluye Claude Code en la pestaña Code.
- Requiere una cuenta Pro, Max, Ultra, Team, Enterprise o Console (el plan gratuito no lo incluye). `claude doctor` revisa la instalación. Desde la carpeta del proyecto: `claude`.

### 16.2 Prompt inicial sugerido

```text
Contexto: hackathon, track Fintech y Dinero de Payku. Vamos a construir una
web móvil (PWA) que actúa como pasarela y facilitador de pagos: crea cobros
con QR dinámico, permite varios pagadores y escanea boletas para dividir
gastos. Lee contexto-hackathon-payku-v2.md completo antes de escribir código.

Reglas:
- Solo sandbox de Payku (https://des.payku.cl/api).
- Los tokens van en .env y nunca en el código ni en git.
- Revisa siempre el campo "status" del JSON de Payku, no solo el HTTP status.
- Al recibir un webhook, re-consulta GET /api/transaction/{id} antes de
  marcar un cobro como pagado. Procesamiento idempotente.
- No guardes datos bancarios del pagador que Payku devuelva en consultas.
- El código de negocio no llama a Payku directo: usa un adaptador de
  proveedor con crear_cobro, consultar_estado y reembolsar.
- Trabaja en pasos pequeños y prueba cada uno.
- Primero: un cobro de prueba creado, pagado con la Visa de prueba y el
  webhook recibido. Solo después seguimos.
- Lo marcado [POR CONFIRMAR] no está decidido: pregúntame antes de asumirlo.
```

---

## 17. Supuestos actuales (por validar)

- Equipo de 4 personas y unas 24 horas de trabajo.
- Marketplace de Payku disponible en el sandbox.
- El jurado valora una demo funcionando por sobre más ideas.
- Las seis áreas del track son ejemplos.
- La información tributaria de la sección 7.4 es correcta (viene de fuentes secundarias).
- Los puntajes de ideas son estimaciones del equipo y de Claude, no oficiales.

---

## 18. Glosario

- **Sandbox:** entorno de pruebas de Payku sin dinero real.
- **Webhook (`urlnotify`):** aviso que Payku envía a nuestro servidor cuando cambia el estado de un pago.
- **Marketplace:** módulo de Payku que reparte un pago entre beneficiarios según porcentajes.
- **Escrow:** retención de fondos hasta cumplir una condición; en Payku, solo para cuentas autorizadas.
- **QR dinámico:** código QR generado para un cobro específico, con monto y vencimiento.
- **QR fijo:** código QR permanente asociado a un receptor.
- **Idempotente:** que repetir una operación no cambia el resultado.
- **Prompt injection:** texto malicioso que intenta manipular las instrucciones de un agente de IA.
- **PWA:** web instalable en la pantalla de inicio, sin tienda de apps.
- **MCP:** protocolo abierto para conectar agentes de IA con herramientas y datos.
- **NDEF:** formato de mensajes de los tags NFC.
- **Tap to Pay / SoftPOS:** convertir un celular en terminal para aceptar tarjetas por NFC.
- **Inicio de actividades:** trámite ante el SII para realizar actividades económicas, incluso como persona natural.
- **Cuenta mula:** cuenta usada para recibir y mover dinero de una estafa.

---

## 19. Anexo: ideas mejor puntuadas de la lluvia de ideas

Puntajes de 1 a 10 por criterio y total sobre 100 con los pesos de la rúbrica, estimados por el equipo y Claude asumiendo un equipo pequeño y 1 o 2 días. El listado completo de unas 48 ideas está en el documento v1.

| Idea | Impacto | Creat. | Func. | Técn. | Total |
|---|---|---|---|---|---|
| Cobranza por chat | 9 | 6 | 9 | 6 | 78 |
| Fiado digital | 9 | 7 | 8 | 5 | 76,5 |
| Capa de confianza para links de pago | 8 | 8 | 6 | 9 | 76,5 |
| Seguro entre desconocidos (escrow) | 8 | 8 | 6 | 9 | 76,5 |
| Agente con presupuesto y reglas | 7 | 8 | 7 | 9 | 75,5 |
| Verificador de mensajes sospechosos | 9 | 5 | 9 | 5 | 74 |
| Protección para adultos mayores | 9 | 7 | 6 | 6 | 73 |
| Generador de cobros desde documentos | 8 | 6 | 8 | 6 | 72 |
| Conciliación automática | 8 | 5 | 8 | 7 | 71 |
| Cuenta del restaurante por foto | 7 | 6 | 8 | 6 | 68,5 |

La propuesta actual combina "Cobranza por chat", "Cuenta del restaurante por foto", "Conciliación automática" y "Agente con presupuesto y reglas" en un solo motor de cobros.

---

## 20. Fuentes

**Payku**
- Documentación oficial Chile (OpenAPI 2.1.01): https://docs.payku.com/ai/payku-docs-cl-en.md
- Sandbox: https://des.payku.cl/
- Colección Postman: https://docs.payku.com/postman/payku-cl-en.postman_collection.json
- Ficha de la app de Payku en Shopify (descripción del propio Payku): https://apps.shopify.com/webpay-1
- Guía de pasarelas de pago en Chile, julio de 2026: https://marketing4ecommerce.cl/pasarelas-de-pagos-online/
- Guía de registro (antigua, de un tercero): https://ayuda.newweb.cl/payku-registro-y-configuracion/
- Ayuda de Payku, verificación de cuentas de persona natural: https://ayuda.payku.cl/es/article/enlazar-cuenta-de-persona-natural-1tsxtm0/

**Normativa y contexto tributario (fuentes secundarias)**
- Resumen de la Ley 21.713 y el registro de subsistencia (estudio contable): https://f5contable.cl/blog/inicio-de-actividades-te-lo-van-a-pedir
- Inicio de actividades 2026: https://www.oficinavirtual.cl/blog/2026/5/27/inicio-de-actividades-en-el-sii-guia-para-empresas-recien-constituidas-en-chile
- Inicio de actividades como persona natural: https://blog.tuu.cl/inicio-de-actividades-sii-como-persona-natural-guia-para-evitar-errores
- Comparación de pasarelas y requisitos: https://www.unlimit.com/blog/payments/payment-gateway-chile.md

**Ecosistema de pagos en Chile**
- Presentación de la CMF sobre sistema de pagos y Finanzas Abiertas: https://www.cmfchile.cl/portal/prensa/625/articles-114679_doc_pdf.pdf
- Implementación de la Ley Fintec (CMF, octubre 2026): https://www.cmfchile.cl/portal/prensa/625/articles-113925_doc_pdf.pdf
- Plan del Banco Central para un sistema al estilo Pix: https://www.theclinic.cl/2026/08/06/los-planes-del-banco-central-para-impulsar-un-sistema-de-pago-al-estilo-pix-como-funciona-el-formato-con-qr-brasileno-que-inspira-al-proyecto/amp/
- Mercado Pago QR en Chile: https://www.df.cl/mercados/banca-fintech/competencia-a-transbank-mercado-pago-ofrece-al-comercio-codigo-qr
- Billeteras digitales en Chile: https://www.tiendanube.com/blog/billeteras-digitales-en-chile/
- Informe de Sistemas de Pago 2024, recuadro (PagoRut, Paga2): https://portalbiblioteca.bcentral.cl/documents/33528/6165245/Recuadro_III1_isip_2024.pdf/ddacce80-5f48-e1ec-7ef5-f30e39e065dd
- Tap on Phone de Klap en Chile: https://portalinnova.cl/?p=172689
- Tap to Pay de SumUp en Chile: https://www.sumup.com/es-cl/tap-to-pay/

**Tecnología**
- Web NFC en Chrome para Android: https://developer.chrome.com/docs/capabilities/nfc
- NDEFReader en MDN: https://developer.mozilla.org/docs/Web/API/NDEFReader
- MCP, inicio rápido: https://modelcontextprotocol.io/quickstart
- Servidores MCP remotos (Cloudflare): https://developers.cloudflare.com/agents/model-context-protocol/guides/remote-mcp-server/
- Claude Code, instalación: https://code.claude.com/docs/en/setup

**Origen de las láminas del hackathon:** capturas de pantalla compartidas por el equipo (rúbrica y áreas del track).