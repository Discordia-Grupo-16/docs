# Pruebas de Carga con k6

Este directorio contiene los scripts de pruebas de carga y rendimiento implementados con [Grafana k6](https://k6.io/).

## Scripts disponibles

### 1. `register.js`
Prueba de carga básica enfocada en el registro masivo de usuarios (`POST /api/v1/users`).

```bash
k6 run register.js
```

#### Registro de resultados

| Escenario probado | Cantidad de requests | Duración promedio por request (ms) | Duración mediana por request (ms) | p(95) de duración (ms) |
|---|---:|---:|---:|---:|
| Registro - Argon2 Default | 1505 | 3.43 s | 3.2 s | 7.91 s |
| Registro - Argon2 Relajado | 5052 | 300.23 ms | 237.48 ms | 603.54 ms |

---

### 2. `login.js`
Prueba de carga de inicio de sesión con el usuario de prueba (`POST /api/v1/sessions`). Valida una sesión emitida o un desafío MFA, según la configuración de la cuenta.

```bash
k6 run login.js
```

Para apuntar a otro API Gateway:

```bash
k6 run -e BASE_URL=http://localhost:8080 login.js
```

#### Registro de resultados


| Escenario probado | Cantidad de requests | Duración promedio por request (ms) | Duración mediana por request (ms) | p(95) de duración (ms) |
|---|---:|---:|---:|---:|
| Inicio de sesión - Argon2 Default | 1501 | 3.42 s | 3.33 s | 8.01 s |
| Inicio de sesión - Argon2 Relajado | 1505 | 3.41 s | 3.23 s | 7.81 ms |
| Inicio de sesión - Argon2 Relajado, Stage 0-10-0 | 425 | 496.03 ms | 446.62 ms | 771.15 ms |

---


### 3. `invite-chat.js`
Prueba de carga donde múltiples usuarios se registran, se unen a un servidor existente mediante un enlace de invitación (`/invite/:code`), abren WebSocket y envían mensajes en el canal del servidor:
1. **Registro de Usuario (`POST /api/v1/users`)**: Genera credenciales únicas y obtiene el `accessToken`.
2. **Unirse vía Invitación (`POST /api/v1/invites/{inviteCode}/accept`)**: Usa el código de invitación (por defecto `l9Hz88qqN6udDocq`) para ingresar al servidor.
3. **Consulta de Servidor y Canales (`GET /api/v1/servers/{serverId}`)**: Identifica el canal de texto (`TEXT`) al cual enviar mensajes.
4. **Ticket WebSocket (`POST /api/v1/ws-ticket`)**: Solicita la credencial temporal para el socket.
5. **Apertura WebSocket y Envío de Mensajes**: Abre la conexión hacia `/api/v1/ws?ticket=...` y envía periódicamente mensajes de prueba en el canal identificado, validando ACKs y broadcasts.

```bash
k6 run invite-chat.js
```

#### Registro de resultados


| Escenario | Conexiones totales | Mensajes enviados | ACK de mensajes | Tiempo promedio de conexión WebSocket (ms) | p(95) del tiempo de conexión WebSocket (ms) | Latencia promedio de ACK WebSocket (ms) | p(95) de latencia de ACK WebSocket (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Envío de mensajes en un servidor | 778 | 3890 | 3890 | 659.7 ms | 676.25 ms | 169.82 ms | 181 ms |

#### Parámetros configurables por Variables de Entorno:
| Variable | Descripción | Valor por defecto |
|---|---|---|
| `BASE_URL` | URL base del API Gateway | `https://api.discordia-g16.me` |
| `WS_BASE_URL` | URL base del WebSocket | Se deduce de `BASE_URL` (`ws://` o `wss://`) |
| `INVITE_CODE` | Código de invitación al servidor | `l9Hz88qqN6udDocq` |
| `INVITE_URL` | URL completa de la invitación (alternativa) | `https://discordia-g16.me/invite/l9Hz88qqN6udDocq` |
| `MESSAGES_PER_VU` | Cantidad de mensajes a enviar por cada VU | `5` |
| `MESSAGE_INTERVAL_MS` | Intervalo en ms entre mensajes enviados | `1000` |

#### Ejemplos de ejecución personalizada:

- **Contra el servidor de producción con la invitación configurada:**
```bash
k6 run invite-chat.js
```

- **Especificando otra invitación o URL de invitación:**
```bash
k6 run -e INVITE_CODE=otraInvitacion123 invite-chat.js
# o pasando la URL completa:
k6 run -e INVITE_URL=https://discordia-g16.me/invite/otraInvitacion123 invite-chat.js
```

- **Contra entorno local:**
```bash
k6 run -e BASE_URL=http://localhost:8080 -e INVITE_CODE=l9Hz88qqN6udDocq invite-chat.js
```

- **Smoke test rápido (1 VU, 1 iteración, 3 mensajes):**
```bash
k6 run --vus 1 --iterations 1 -e MESSAGES_PER_VU=3 invite-chat.js
```
