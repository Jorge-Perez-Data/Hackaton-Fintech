# Contexto del proyecto: Hackathon Payku, Track Fintech y Dinero

> **Estado:** borrador para el equipo, armado a partir de nuestra conversación de lluvia de ideas y puntajes.
> **Fecha:** 5 de diciembre de 2026.
> **Cómo leerlo:** lo que dice **(propuesto)** es una recomendación que aún no fue aprobada. Todo lo pendiente está en la sección 12, "Decisiones por confirmar".

---

## 1. Resumen en 30 segundos

- **Track:** Fintech y Dinero, patrocinado por **Payku**.
- **Problema general del track:** pagarle a alguien empieza con "pásame tus datos" y cobrar termina en una planilla. Hay que hacer más fácil y seguro mover y entender la plata.
- **Enfoque que queremos abordar:** el **comercio independiente y el cobro entre personas**, con foco en una solución de **QR dinámico para cobrar sin estar registrado como empresa**.
- **Cómo se evalúa:** Impacto 35%, Creatividad 25%, Funcionalidad 25%, Complejidad técnica 15%.
- **Regla de oro (propuesto):** un solo recorrido funcionando de punta a punta, con pago real en sandbox, vale más que cinco ideas a medias.

---

## 2. El hackathon y el track

### 2.1 Enunciado del track

> Pagarle a alguien empieza con "pásame tus datos" y cobrar termina en una planilla. Haz más fácil y seguro mover y entender la plata.

El material del hackathon indica que incluye instrucciones y documentación para integrar Payku durante el evento.

### 2.2 Áreas sugeridas por el track

Parecen ser ejemplos o puntos de partida y no categorías obligatorias (por confirmar con los organizadores, ver sección 12).

| Área | Descripción oficial |
|---|---|
| Pagos entre personas | Dividir gastos, cobros grupales o pagar con alias o número |
| Pymes e independientes | Cobranza, facturas, ventas por chat y fiado |
| Agentes que manejan plata | Pagan, cobran, negocian precios o se pagan entre ellos |
| Fraude y estafas | Suplantación, cuentas mula, WhatsApp y prompt injection |
| Entender tu propia plata | Gastos, deudas, ahorro y lectura de cartolas |
| Infraestructura financiera | Conciliación, finanzas abiertas y APIs de cobro y pago |

En la lámina original "Infraestructura financiera" aparece resaltada en otro color que las demás. No sabemos si significa algo (por ejemplo, que es donde Payku encaja más directo). Está en las preguntas para mentores.

### 2.3 Rúbrica de evaluación

| Criterio | Peso | Pregunta que se hace el jurado |
|---|---|---|
| **Impacto** | 35% | ¿Cuánto mejoraría la vida de las personas si este proyecto prospera? |
| **Creatividad** | 25% | ¿La solución es novedosa, significativamente mejor o una copia de herramientas que ya existen? |
| **Funcionalidad** | 25% | ¿El flujo principal funciona de principio a fin, o se queda solo en promesas en una presentación? |
| **Complejidad técnica** | 15% | ¿Es solo una capa superficial sobre algo existente o representa la implementación de un sistema real? |

**Lectura práctica de la rúbrica**
- El impacto es lo que más pesa, así que el pitch debe partir de una persona real y su problema, no de la tecnología.
- La funcionalidad es donde más equipos pierden puntos: la demo tiene que funcionar de verdad.
- La complejidad pesa menos, pero tiene que notarse que hay un sistema detrás (webhooks, reparto, límites, base de datos).

---

## 3. Enfoque elegido (propuesto)

### 3.1 El problema

Quien vende de forma independiente (feriante, peluquera, emprendedor de Instagram, técnico a domicilio) suele cobrar pasando sus datos bancarios por chat. Formalizarse como empresa para tener un punto de venta o una pasarela de pago es una barrera de costo, tiempo y trámites. El resultado es cobrar de forma incómoda, poco segura y sin registro de lo vendido.

### 3.2 La solución: cobra con un QR sin ser empresa

Una plataforma donde un independiente se registra en minutos y puede cobrar con QR:

1. **QR fijo del vendedor:** para pegar en el puesto o ponerlo en el perfil. Lleva a una página con su nombre, y el cliente ingresa el monto.
2. **QR dinámico por cobro:** el vendedor ingresa monto y concepto, y se genera un QR de un solo uso, con vencimiento.

El cliente escanea y paga con el medio que prefiera (Mach, Webpay, transferencia, Tenpo, Google o Apple Pay), sin recibir datos bancarios de nadie. El vendedor recibe su plata y queda un historial de cobros.

### 3.3 Personas de ejemplo (para el pitch)

- Una vendedora de feria que cobra $8.000 por producto.
- Un peluquero que atiende a domicilio.
- Una diseñadora freelance que cobra por WhatsApp.
- Un grupo de amigos que quiere dividir una cuenta (cobro entre personas).

### 3.4 Diferenciadores posibles

- **Comprobante de ingresos del vendedor:** el historial de cobros se convierte en un reporte que sirve para pedir un crédito o un arriendo.
- **Agente en chat o WhatsApp:** el vendedor escribe "cóbrame $8.000 por el corte" y recibe el QR al instante (Claude interpreta el mensaje).
- **Protección contra fraude:** límites de monto para vendedores nuevos, verificación básica y alertas de patrones raros.
- **Cobro entre personas:** el mismo QR sirve para dividir una cuenta o pedirle plata a un amigo.
- **Libreta de ventas del día:** total cobrado, cantidad de clientes y cierre de caja.

---

## 4. Alcance

### Imprescindible (flujo que se evalúa)
1. El vendedor se registra sin ser empresa.
2. Genera un QR de cobro con monto y concepto.
3. El cliente escanea y paga con la tarjeta de prueba del sandbox.
4. El panel muestra el pago confirmado.

### Si da el tiempo
- QR fijo del vendedor.
- Agente en chat o WhatsApp.
- Reparto automático con comisión de plataforma.
- Reporte de ingresos del vendedor.

### Solo si sobra tiempo
- Límites antifraude más completos.
- Cobro entre personas y división de cuentas.
- Cierre de caja.

### Fuera de alcance (propuesto)
- Facturación o boleta electrónica con el SII (integración lenta y fuera del foco).
- Pagos reales en producción: todo el trabajo es en sandbox.
- Aplicación móvil nativa: basta una web que funcione bien en el celular.

---

## 5. Demo objetivo (3 minutos)

1. Una vendedora se registra en menos de un minuto, sin papeles de empresa.
2. Genera un QR por $8.000.
3. Un compañero lo escanea y paga con la tarjeta de prueba.
4. El panel muestra el pago en vivo, con el reparto entre plataforma y vendedora (si Marketplace está disponible).
5. Se muestra el reporte de ingresos del mes.

**Siempre preparar:** video de respaldo, datos de prueba precargados y la demo reseteable con un solo comando.

---

## 6. Integración con Payku (referencia técnica)

Fuente: documentación oficial de Payku Chile, versión 2.1.01 (https://docs.payku.com/ai/payku-docs-cl-en.md). Algunas secciones, como los planes de suscripción, no las alcancé a leer completas.

### 6.1 Entornos y autenticación

| Tema | Detalle |
|---|---|
| Sandbox | `https://des.payku.cl/api` |
| Producción | `https://app.payku.cl/api` (no usar en el hackathon) |
| Autenticación | Header `Authorization: Bearer TOKEN-PÚBLICO` |
| Dónde sacar los tokens | Cuenta Payku, sección *Integración* |
| Conexión | TLS 1.3 |
| Firma (`Sign`) | HMAC-SHA256 con el token privado. Solo se exige en suscripciones, anulaciones y Mall |
| Postman | Hay una colección y un entorno en docs.payku.com que calculan el `Sign` automáticamente |

**Importante:** muchos errores vuelven con HTTP 200. Siempre hay que leer el campo `status` del JSON (`success` o `failed`) y el mensaje de error.

### 6.2 Endpoints relevantes para nuestro caso

| Uso | Método y ruta | Notas |
|---|---|---|
| Crear cobro | `POST /api/transaction` | Devuelve `id` y `url` de pago (con eso se arma el QR) |
| Consultar un cobro | `GET /api/transaction/{id}` | Para confirmar el estado real |
| Listar cobros | `GET /api/transaction` | Filtros: `date_init`, `date_end`, `success`, `pending`, `rejected`, paginación `page` y `per_page` |
| Registrar vendedor (Marketplace) | `POST /api/maclient` | Requiere nombre, email, teléfono y datos bancarios con RUT |
| Definir reparto (Marketplace) | `POST /api/maaffiliation` | Devuelve un token de afiliación |
| Cobro con reparto | `POST /api/transaction` con `marketplace` | El valor es el token de afiliación |
| Anular o reembolsar | `POST /api/nullification` | Requiere `Sign` |
| Escrow | `POST /api/escrow` | Solo para cuentas autorizadas por Payku |
| Suscripciones | `POST /api/suclient` y planes | Requiere `Sign` (planes sin revisar) |

### 6.3 Campos de `POST /api/transaction`

| Campo | Obligatorio | Descripción |
|---|---|---|
| `email` | Sí | Email del cliente (máx. 100 caracteres) |
| `order` | Sí | ID del pedido (máx. 40 caracteres) |
| `subject` | Sí | Descripción (máx. 2000 caracteres) |
| `amount` | Sí | Monto entero |
| `currency` | No | Ejemplo `CLP` |
| `payment` | No | Medio de pago; si se envía, el cliente va directo a ese medio |
| `expired` | No | Vencimiento, formato `AAAA-MM-DD hh:mm:ss`, al menos 5 minutos en el futuro (hora de Santiago). Exige `urlreturn` |
| `urlreturn` | No | Adónde redirige a la persona tras pagar |
| `urlnotify` | No | URL del webhook |
| `additional_parameters` | No | Incluye `order_ext` (identificador propio, por ejemplo el ID del cobro en nuestra base) |

**Medios de pago (`payment`):** 1 Webpay, 4 Etpay (transferencia), 6 Pago46, 9 Mach, 19 Fintoc (transferencia), 23 Tenpo, 26 Floid (transferencia), 31 Google Pay y Apple Pay, 99 todos, 100 a 102 Webpay en cuotas. Para 4, 19 y 26 se exigen datos adicionales, entre ellos `payer_rut`.

**Estados posibles:** `register`, `pending`, `success`, `rejected`, `refunded partial`, `refunded`.

### 6.4 Webhook

- Payku hace POST a `urlnotify` con campos como `transaction_id`, `payment_key`, `transaction_key`, `verification_key`, `order` y `status`.
- La documentación menciona además un callback configurable desde la aplicación de Payku, con otro formato (`id`, `id_transaction`, `ordencompra`, `fecha`, `monto`, `status`). Hay que confirmar cuál usaremos.
- **Regla de seguridad (propuesto):** no confiar solo en el payload. Al recibir el aviso, volver a consultar `GET /api/transaction/{id}` y recién ahí marcar el cobro como pagado.
- Para recibir webhooks en local se necesita una URL pública (ngrok o cloudflared).

### 6.5 Flujo Marketplace (para "cobrar sin ser empresa")

1. `POST /api/maclient`: se registra al vendedor con sus datos bancarios.
2. `POST /api/maaffiliation`: se define el porcentaje de la plataforma (`percentage`) y el del vendedor (en `affiliation`). Devuelve un token.
3. `POST /api/transaction` con el campo `marketplace` igual a ese token.
4. El cliente paga en la `url` que devuelve Payku.
5. Llega el webhook y se confirma con `GET /api/transaction/{id}`.

Pendiente confirmar: si Marketplace está habilitado en el sandbox del hackathon, y si `expired` aplica a transacciones Marketplace (en la documentación aparece en la transacción normal, no en la de Marketplace).

### 6.6 Datos de prueba (sandbox)

| Caso | Dato |
|---|---|
| Visa aprobada | `4051 8856 0044 6623`, CVV 123, cualquier vencimiento |
| Amex aprobada | `3700 0000 0002 032`, CVV 1234 |
| Mastercard rechazada | `5186 0595 5959 0568`, CVV 123 |
| Redcompra aprobada | `4051 8842 3993 7763` |
| Redcompra rechazada | `5186 0085 4123 3829` |
| Formulario del banco | RUT `11.111.111-1`, clave `123` |

### 6.7 Códigos de error HTTP

400 solicitud inválida, 401 token o firma incorrectos, 403 sin permiso, 404 no encontrado, 422 no se puede procesar, 429 demasiadas solicitudes, 5xx problema del servidor.

### 6.8 Seguridad y buenas prácticas

- Tokens en un archivo `.env`, nunca en el repositorio. Añadir `.env` al `.gitignore`.
- Todo el trabajo con datos ficticios y en sandbox.
- No guardar datos de tarjetas: el pago ocurre en la página de Payku.
- Validar monto y vendedor del lado del servidor antes de crear un cobro.

---

## 7. Arquitectura sugerida (propuesto, stack por confirmar)

**Componentes**
- **Frontend web (móvil primero):** registro, generación de QR, panel de cobros, página pública de pago del vendedor.
- **Backend:** endpoints propios, integración con Payku, recepción y verificación de webhooks, tareas de expiración.
- **Base de datos:** vendedores, cobros, eventos de pago.
- **Capa de agente (opcional):** Claude interpreta mensajes de cobro y aplica reglas antes de llamar al backend.

**Modelo de datos mínimo**
- `vendedor`: id, nombre, email, teléfono, id de cliente en Payku (`maclient`), token de afiliación, estado, límite de monto.
- `cobro`: id (se usa como `order_ext`), vendedor, monto, concepto, estado, id de transacción Payku, url de pago, vencimiento, fechas.
- `evento_pago`: cobro, origen (webhook o consulta), estado reportado, fecha.

**Flujo técnico del cobro**
1. El vendedor pide un cobro por la interfaz o el agente.
2. El backend valida reglas (límite, formato) y guarda el cobro como pendiente.
3. Llama a `POST /api/transaction` y guarda `id` y `url`.
4. Devuelve el QR de esa `url`.
5. Llega el webhook, se re-consulta el estado en Payku y se actualiza el cobro.
6. El panel se actualiza.

---

## 8. Cómo cada decisión suma en la rúbrica

| Criterio | Qué lo respalda | Cuándo se trabaja |
|---|---|---|
| **Impacto (35%)** | Persona concreta, barrera real de formalización, historial como comprobante de ingresos | Fase 0, Fase 3 y pitch |
| **Creatividad (25%)** | QR para cobrar sin ser empresa, agente en chat, reporte de ingresos | Fases 1 y 3 |
| **Funcionalidad (25%)** | Flujo completo con pago real en sandbox y video de respaldo | Fases 1, 2 y 4 |
| **Complejidad (15%)** | Marketplace, webhooks verificados, límites antifraude, onboarding | Fases 1 a 3 |

Puntaje estimado de la idea elegida con nuestra escala: Impacto 9, Creatividad 7, Funcionalidad 8, Técnica 7, lo que da unos **79,5 sobre 100**. Son estimaciones nuestras, no del jurado.

---

## 9. Minuta: banco de ideas evaluadas

Cada idea se calificó de 1 a 10 en los cuatro criterios, y el total (sobre 100) usa los pesos de la rúbrica. Son estimaciones nuestras, asumiendo un equipo pequeño y 1 o 2 días de trabajo. En Funcionalidad se puntúa qué tan factible es dejar un flujo completo funcionando en la demo, y en Complejidad qué tan real es el sistema detrás.

### Pagos entre personas
| Idea | Impacto | Creat. | Func. | Técn. | Total |
|---|---|---|---|---|---|
| Link o QR sin datos bancarios | 8 | 3 | 10 | 3 | 65 |
| Cobro grupal para eventos | 7 | 4 | 9 | 4 | 63 |
| Cuenta del restaurante por foto | 7 | 6 | 8 | 6 | 68,5 |
| Gastos compartidos de departamento | 7 | 4 | 8 | 4 | 60,5 |
| Mesada o pagos para hijos | 5 | 6 | 7 | 5 | 57,5 |
| Colecta para emergencias | 7 | 4 | 8 | 4 | 60,5 |
| Recordatorio amable de deudas | 5 | 5 | 9 | 3 | 57 |

### Pymes e independientes
| Idea | Impacto | Creat. | Func. | Técn. | Total |
|---|---|---|---|---|---|
| Cobranza por chat | 9 | 6 | 9 | 6 | 78 |
| Fiado digital | 9 | 7 | 8 | 5 | 76,5 |
| Cobro con boleta o factura automática | 8 | 5 | 5 | 7 | 63,5 |
| Cotizador que se convierte en cobro | 7 | 5 | 8 | 5 | 64,5 |
| Ventas por Instagram o WhatsApp con bot | 8 | 5 | 7 | 6 | 67 |
| Cobros recurrentes | 7 | 4 | 7 | 6 | 61 |
| Reparto de ingresos entre socios | 6 | 6 | 6 | 7 | 61,5 |
| Predicción de flujo de caja | 7 | 6 | 6 | 6 | 63,5 |
| Detector de clientes morosos | 6 | 6 | 7 | 6 | 62,5 |

### Agentes que manejan plata
| Idea | Impacto | Creat. | Func. | Técn. | Total |
|---|---|---|---|---|---|
| Agente con presupuesto y reglas | 7 | 8 | 7 | 9 | 75,5 |
| Agente negociador de cuentas | 7 | 8 | 4 | 8 | 66,5 |
| Agente de suscripciones olvidadas | 7 | 6 | 6 | 6 | 63,5 |
| Agente comprador con tope | 5 | 6 | 5 | 7 | 55,5 |
| Dos agentes que se pagan entre sí | 5 | 9 | 6 | 9 | 68,5 |
| Simulador de ataques a agentes | 6 | 8 | 7 | 8 | 70,5 |

### Fraude y estafas
| Idea | Impacto | Creat. | Func. | Técn. | Total |
|---|---|---|---|---|---|
| Verificador de mensajes sospechosos | 9 | 5 | 9 | 5 | 74 |
| Alerta antes de transferir | 9 | 6 | 5 | 7 | 69,5 |
| Palabra clave familiar | 7 | 7 | 8 | 4 | 68 |
| Detector de links de pago falsos | 8 | 5 | 7 | 6 | 67 |
| Juego de educación antiestafas | 6 | 6 | 9 | 3 | 63 |
| Protección para adultos mayores | 9 | 7 | 6 | 6 | 73 |

### Entender tu propia plata
| Idea | Impacto | Creat. | Func. | Técn. | Total |
|---|---|---|---|---|---|
| Lector de cartolas | 8 | 4 | 8 | 5 | 65,5 |
| "¿Me alcanza?" | 7 | 6 | 8 | 5 | 67 |
| Mapa de deudas | 7 | 5 | 8 | 4 | 63 |
| Ahorro por redondeo | 6 | 3 | 6 | 5 | 51 |
| Comparador con tu yo anterior | 5 | 4 | 8 | 3 | 52 |
| Educación financiera personalizada | 6 | 5 | 8 | 4 | 59,5 |
| Detector de comisiones ocultas | 8 | 7 | 7 | 5 | 70,5 |

### Infraestructura financiera
| Idea | Impacto | Creat. | Func. | Técn. | Total |
|---|---|---|---|---|---|
| Conciliación automática | 8 | 5 | 8 | 7 | 71 |
| Panel de cobros en tiempo real | 6 | 3 | 9 | 4 | 57 |
| SDK o plantilla para integrar pagos | 5 | 5 | 8 | 7 | 60,5 |
| Capa de confianza para links de pago | 8 | 8 | 6 | 9 | 76,5 |
| Generador de cobros desde documentos | 8 | 6 | 8 | 6 | 72 |
| Asistente para contadores | 6 | 5 | 6 | 6 | 57,5 |

### Ideas audaces
| Idea | Impacto | Creat. | Func. | Técn. | Total |
|---|---|---|---|---|---|
| Plata por voz | 6 | 7 | 6 | 6 | 62,5 |
| Modo abuelo | 8 | 6 | 8 | 4 | 69 |
| Pagos para ferias con QR | 8 | 5 | 8 | 4 | 66,5 |
| Propinas digitales | 6 | 5 | 9 | 3 | 60,5 |
| Seguro entre desconocidos (escrow) | 8 | 8 | 6 | 9 | 76,5 |

### Ideas adicionales surgidas después
- Cobro a partir de una captura de chat donde alguien "te debe" plata.
- Boleta de honorarios asistida para independientes.
- Cobro por voz para negocios de barrio.
- Propinas con QR para garzones y repartidores, con reparto en equipo.
- Verificador de datos de transferencia contra un directorio confiable.
- Pago de arriendos con recordatorio y comprobante para arrendadores pequeños.

### Top 10 de la minuta
1. Cobranza por chat: 78
2. Fiado digital: 76,5
3. Capa de confianza para links de pago: 76,5
4. Seguro entre desconocidos: 76,5
5. Agente con presupuesto y reglas: 75,5
6. Verificador de mensajes sospechosos: 74
7. Protección para adultos mayores: 73
8. Generador de cobros desde documentos: 72
9. Conciliación automática: 71
10. Simulador de ataques a agentes y Detector de comisiones ocultas: 70,5

**Decisión de enfoque:** el equipo prefirió centrarse en el comercio independiente y el cobro entre personas con QR dinámico, que combina las ideas "Pagos para ferias con QR", "Cobranza por chat", "Link o QR sin datos bancarios" y la reducción de la barrera de formalización.

**Advertencias de la evaluación**
- El seguro entre desconocidos (escrow) depende de que Payku lo habilite; en la documentación el escrow es para cuentas autorizadas.
- Facturación automática depende del SII, por eso se puntuó bajo en funcionalidad.
- Las ideas de fraude tienen mucho impacto, pero Payku ayuda poco en ellas, lo que podría restar puntos de integración con el sponsor.

---

## 10. Plan de trabajo (propuesto)

**Supuestos:** 4 personas y unas 24 horas de trabajo efectivo. Si cambian, se escalan las horas y se mantiene el orden.

### Roles
| Rol | Responsabilidad |
|---|---|
| A. Payku y backend | Integración con Payku, webhooks, base de datos |
| B. Agente y lógica | Claude interpretando cobros, reglas y límites |
| C. Interfaz | Registro, generación de QR, panel |
| D. Pitch y demo | Historia, slides, video de respaldo, pruebas |

D también apoya probando lo que los demás terminan.

### Fases

**Fase 0: Aclarar y decidir (horas 0 a 2)**
- [ ] Confirmar con mentores si Marketplace funciona en el sandbox.
- [ ] Conseguir tokens de sandbox y guardarlos en `.env`.
- [ ] Elegir stack y crear el repositorio.
- [ ] Escribir el contexto para Claude Code (este documento sirve de base).
- [ ] D define la persona protagonista y busca una estadística oficial para el pitch.

**Fase 1: Lo más riesgoso primero (horas 2 a 7)**
- [ ] A: cobro de prueba creado, pagado con tarjeta de prueba y webhook recibido (con ngrok o cloudflared).
- [ ] A: probar el flujo Marketplace (`maclient`, `maaffiliation`, transacción con token).
- [ ] C: maqueta de registro, generación de QR y panel.
- [ ] B: prototipo que convierte "cóbrame $8.000 por el corte" en datos estructurados.
- **Punto de control:** debe existir un pago de sandbox de punta a punta. Si Marketplace no funciona, se pasa al plan B.

**Fase 2: Flujo principal completo (horas 7 a 16)**
- [ ] Registro del vendedor conectado al backend.
- [ ] QR dinámico con vencimiento.
- [ ] Webhook verificado re-consultando `GET /api/transaction/{id}`.
- [ ] Panel con cobros pendientes y pagados.
- [ ] B conecta el agente al flujo.
- [ ] D avanza guion y slides.
- **Punto de control:** una persona que no escribió el código hace el recorrido completo sin ayuda.

**Fase 3: Diferenciadores (horas 16 a 20)**
- [ ] Reporte de ingresos del vendedor.
- [ ] Límites de monto para vendedores nuevos y mensajes de error claros.
- [ ] QR fijo del vendedor, si hay tiempo.

**Fase 4: Pulir y congelar (horas 20 a 24)**
- [ ] Congelar el código a la hora 20; después solo se corrigen errores.
- [ ] Grabar el video de respaldo de la demo.
- [ ] Ensayar el pitch dos veces con cronómetro.
- [ ] Datos de prueba cargados y demo reseteable con un comando.

### Definición de terminado
- Cualquier compañero hace el flujo completo sin ayuda.
- Los errores muestran mensajes claros.
- Hay video de respaldo.
- Los secretos no están en el repositorio.
- Todos saben contar el pitch.

---

## 11. Riesgos y planes B

| Riesgo | Plan B |
|---|---|
| Marketplace no está disponible en el sandbox | Usar `POST /api/transaction` normal con un vendedor ficticio y explicar en el pitch cómo se conectaría el reparto |
| El webhook no llega | Consultar el estado con `GET /api/transaction/{id}` cada pocos segundos (polling) |
| Falla internet o el sandbox durante la demo | Video de respaldo y datos precargados |
| El agente interpreta mal un cobro | Mostrar siempre una confirmación antes de generar el cobro |
| Falta de tiempo | Recortar de "Solo si sobra tiempo" hacia arriba, nunca del flujo principal |
| Un cobro duplicado por reintento del webhook | Guardar el estado y hacer el procesamiento idempotente (mismo resultado si llega dos veces) |

---

## 12. Decisiones por confirmar

Marcar con quién decide y la fecha cuando se cierre cada punto.

### 12.1 Producto y alcance
- [ ] **Idea final:** confirmar que vamos con el QR para cobrar sin ser empresa como eje, y si el agente en chat entra o es opcional.
- [ ] **QR fijo, dinámico o ambos** en la primera versión.
- [ ] **Cobro entre personas:** ¿entra en el alcance o solo se menciona como extensión?
- [ ] **Reparto con comisión de plataforma:** ¿mostramos un porcentaje? ¿cuál?
- [ ] **Reporte de ingresos:** ¿entra en la demo?
- [ ] **Canal del agente:** chat dentro de la web, WhatsApp real o simulado.

### 12.2 Técnico
- [ ] **Stack:** lenguaje, framework, base de datos y dónde se despliega.
- [ ] **Credenciales de Payku:** ¿nos las entregan los organizadores o las creamos nosotros?
- [ ] **Marketplace:** ¿está habilitado en sandbox? ¿cuántos beneficiarios de prueba permite?
- [ ] **`expired` en Marketplace:** ¿aplica a transacciones de ese tipo?
- [ ] **Webhook:** ¿usamos `urlnotify` por transacción o el callback configurable? ¿cuál es su formato real?
- [ ] **Medios de pago:** ¿dejamos `payment: 99` (todos) o forzamos algunos (por ejemplo Mach y Webpay)?
- [ ] **Exposición local:** ngrok o cloudflared, y quién lo mantiene durante la demo.
- [ ] **Verificación de identidad del vendedor:** ¿qué datos pedimos en el registro?

### 12.3 Equipo y logística
- [ ] **Cantidad de personas y horas reales disponibles.**
- [ ] **Asignación de roles A, B, C y D.**
- [ ] **Hora de congelamiento del código.**
- [ ] **Duración y formato del pitch** que exigen los organizadores.
- [ ] **Si el equipo ya está inscrito y en qué estado** (en una captura se veía 15 de 36 equipos inscritos en el track, con 21 cupos restantes, pero puede haber cambiado).

### 12.4 Legal y de confianza
- [ ] **Recibir plata a nombre de terceros:** hablar con los mentores sobre las implicancias regulatorias y cómo presentarlo con honestidad en el pitch. Este documento no es asesoría legal.
- [ ] **Datos personales:** qué se guarda, por cuánto tiempo y cómo se protege (aunque sean datos ficticios en el hackathon).

---

## 13. Preguntas para organizadores y mentores de Payku

1. ¿Las seis áreas del track son ejemplos o hay que elegir una?
2. ¿La resaltada "Infraestructura financiera" tiene algún significado especial?
3. ¿Marketplace funciona en el sandbox? ¿Hay límites de beneficiarios o de monto?
4. ¿Podemos usar escrow durante el hackathon?
5. ¿Qué formato de webhook debemos esperar en el sandbox?
6. ¿Hay un límite de solicitudes por minuto en el sandbox (código 429)?
7. ¿Cuánto dura el pitch y qué debe incluir la entrega final?
8. ¿Se evalúa el código, la demo en vivo o ambos?
9. ¿Es obligatorio usar Payku o solo valorado?

---

## 14. Estructura del pitch (3 a 5 minutos, propuesto)

1. **Problema (30 s):** una persona real y su dolor.
2. **Solución (20 s):** una frase.
3. **Demo en vivo (2 min):** registro, QR, pago y panel.
4. **Lo técnico (30 s):** Marketplace, webhooks verificados, límites.
5. **Impacto y siguiente paso (30 s):** a quién ayuda y cómo crece.

**Errores comunes a evitar**
- Querer abarcar demasiado y no terminar nada.
- Depender de una función que requiere autorización sin haberla confirmado.
- Dejar el pitch para el final.
- Mostrar solo diapositivas, sin producto funcionando.
- Citar estadísticas sin una fuente.

---

## 15. Instrucciones para Claude Code

### 15.1 Instalación

- **macOS, Linux o WSL (recomendado):** `curl -fsSL https://claude.ai/install.sh | bash`
- **Homebrew:** `brew install --cask claude-code`
- **Windows:** ejecutar el comando de instalación desde PowerShell o CMD según https://code.claude.com/docs/en/setup
- **App de escritorio:** incluye Claude Code en la pestaña Code, sin instalar el CLI aparte.
- Se necesita una cuenta Pro, Max, Ultra, Team, Enterprise o Console (el plan gratuito no incluye Claude Code).
- `claude doctor` revisa la instalación. Guía de problemas: https://code.claude.com/docs/en/troubleshoot-install

Después, desde la carpeta del proyecto: `claude`.

### 15.2 Prompt inicial sugerido

```text
Contexto: estamos en un hackathon, track Fintech y Dinero de Payku.
Vamos a construir una plataforma para que independientes cobren con QR sin
ser empresa. Lee el archivo contexto-hackathon-payku.md completo antes de
escribir código.

Reglas:
- Trabaja siempre contra el sandbox de Payku (https://des.payku.cl/api).
- Los tokens van en .env y nunca se escriben en el código ni se suben a git.
- Siempre revisa el campo "status" del JSON de Payku, no solo el HTTP status.
- Al recibir un webhook, vuelve a consultar GET /api/transaction/{id} antes
  de marcar un cobro como pagado.
- Trabaja en pasos pequeños y prueba cada uno antes de seguir.
- Primero: crear un cobro de prueba, pagarlo con la Visa de prueba y recibir
  el webhook. Solo después seguimos con el resto.
- Lo que dice "por confirmar" en la sección 12 no está decidido: pregúntame
  antes de asumirlo.
```

---

## 16. Supuestos actuales (por validar)

- Equipo de 4 personas y unas 24 horas de trabajo.
- Marketplace de Payku disponible en el sandbox.
- El jurado valora una demo funcionando por sobre una presentación con más ideas.
- Las seis áreas del track son ejemplos y no una lista cerrada.
- Los puntajes de la sección 9 son estimaciones propias, no oficiales.

---

## 17. Glosario

- **Sandbox:** entorno de pruebas de Payku donde no se mueve dinero real.
- **Webhook (`urlnotify`):** aviso que Payku envía a nuestro servidor cuando cambia el estado de un pago.
- **Marketplace:** módulo de Payku para repartir un pago entre varios beneficiarios según porcentajes.
- **Escrow:** retención de fondos hasta que se cumple una condición; en Payku es solo para cuentas autorizadas.
- **QR dinámico:** código QR generado para un cobro específico, con monto y vencimiento.
- **QR fijo:** código QR permanente asociado a un vendedor.
- **Idempotente:** que repetir una operación no cambia el resultado (clave para no duplicar cobros por reintentos de webhook).
- **Prompt injection:** ataque donde un texto malicioso intenta manipular las instrucciones de un agente de IA.
- **Cuenta mula:** cuenta usada para recibir y mover dinero de una estafa.

---

## 18. Fuentes

- Documentación oficial de Payku Chile (OpenAPI v2.1.01): https://docs.payku.com/ai/payku-docs-cl-en.md
- Sandbox de Payku: https://des.payku.cl/
- Colección de Postman de Payku: https://docs.payku.com/postman/payku-cl-en.postman_collection.json
- Instalación de Claude Code: https://code.claude.com/docs/en/setup
- Láminas del hackathon (rúbrica y áreas del track), compartidas por el equipo como capturas de pantalla.
