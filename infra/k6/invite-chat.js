import http from 'k6/http';
import ws from 'k6/ws';
import { check, sleep } from 'k6';
import exec from 'k6/execution';
import { Counter, Rate, Trend } from 'k6/metrics';

// ============================================================================
// Métricas personalizadas
// ============================================================================
export const wsMsgSendCounter = new Counter('ws_msgs_sent_custom');
export const wsMsgAckCounter = new Counter('ws_msgs_ack_custom');
export const wsMsgCreatedCounter = new Counter('ws_msgs_created_custom');
export const wsMsgErrorCounter = new Counter('ws_msgs_error_custom');
export const wsMsgAckTrend = new Trend('ws_msg_ack_latency');
export const flowSuccessRate = new Rate('successful_flow_rate');

// ============================================================================
// Configuración y variables de entorno
// ============================================================================
const BASE_URL = (__ENV.BASE_URL || 'https://api.discordia-g16.me').replace(/\/+$/, '');
const WS_BASE_URL = (__ENV.WS_BASE_URL || BASE_URL.replace(/^http:/, 'ws:').replace(/^https:/, 'wss:')).replace(/\/+$/, '');
const WS_ENDPOINT = `${WS_BASE_URL}/api/v1/ws`;

// Extraer código de invitación desde INVITE_CODE o INVITE_URL
function getInviteCode() {
  if (__ENV.INVITE_CODE) {
    return __ENV.INVITE_CODE.trim();
  }
  const inviteUrl = __ENV.INVITE_URL || 'https://discordia-g16.me/invite/edEHSH8NUUQ7seiK';
  const match = inviteUrl.match(/invite\/([a-zA-Z0-9_-]+)/);
  return match ? match[1] : 'edEHSH8NUUQ7seiK';
}

const INVITE_CODE = getInviteCode();
const MESSAGES_PER_VU = parseInt(__ENV.MESSAGES_PER_VU || '5', 10);
const MESSAGE_INTERVAL_MS = parseInt(__ENV.MESSAGE_INTERVAL_MS || '1000', 10);

// ============================================================================
// Opciones de carga del test de k6
// ============================================================================
export let options = {
  stages: [
    { duration: '30s', target: 20 },
    { duration: '1m', target: 40 },
    { duration: '2m', target: 50 },
    { duration: '30s', target: 0 },
  ],
  thresholds: {
    http_req_failed: ['rate<0.02'],
    ws_connecting: ['p(95)<1000'],
    checks: ['rate>0.95'],
    successful_flow_rate: ['rate>0.90'],
    ws_msg_ack_latency: ['p(95)<500'],
  },
};

// ============================================================================
// Flujo principal de cada Virtual User (VU)
// ============================================================================
export default function () {
  const vuId = exec.vu.idInTest;
  const iterId = exec.scenario.iterationInTest;
  const timestamp = Date.now();
  const uniqueSuffix = `${timestamp}_${vuId}_${iterId}`;

  const uniqueEmail = `test_invite1_${uniqueSuffix}@ejemplo.com`;
  const uniqueUsername = `usr_inv_${vuId}_${iterId}_${timestamp % 100000}`;

  // --------------------------------------------------------------------------
  // Paso 1: Registro del nuevo usuario (POST /api/v1/users)
  // --------------------------------------------------------------------------
  const registerPayload = JSON.stringify({
    name: uniqueUsername,
    email: uniqueEmail,
    password: 'PasswordSegura123!',
  });

  const registerParams = {
    headers: {
      'Content-Type': 'application/json',
    },
  };

  const registerRes = http.post(`${BASE_URL}/api/v1/users`, registerPayload, registerParams);

  const regOk = check(registerRes, {
    'registro exitoso (status 201)': (r) => r.status === 201,
  });

  if (!regOk) {
    console.error(`[VU ${vuId}] Falló el registro: HTTP ${registerRes.status} - ${registerRes.body}`);
    flowSuccessRate.add(false);
    sleep(1);
    return;
  }

  const registerData = registerRes.json('data');
  const accessToken = registerData ? registerData.accessToken : null;

  if (!accessToken) {
    console.error(`[VU ${vuId}] No se recibió accessToken tras el registro.`);
    flowSuccessRate.add(false);
    return;
  }

  const authHeaders = {
    Authorization: `Bearer ${accessToken}`,
  };

  // --------------------------------------------------------------------------
  // Paso 2: Unirse al servidor mediante el enlace/código de invitación
  //         (POST /api/v1/invites/{inviteCode}/accept)
  // --------------------------------------------------------------------------
  const joinRes = http.post(
    `${BASE_URL}/api/v1/invites/${encodeURIComponent(INVITE_CODE)}/accept`,
    null,
    { headers: authHeaders }
  );

  const joinOk = check(joinRes, {
    'unirse vía invitación exitoso (status 200 o 201)': (r) => r.status === 200 || r.status === 201,
  });

  if (!joinOk) {
    console.error(`[VU ${vuId}] Falló unirse al servidor con invitación "${INVITE_CODE}": HTTP ${joinRes.status} - ${joinRes.body}`);
    flowSuccessRate.add(false);
    sleep(1);
    return;
  }

  const memberData = joinRes.json('data');
  const serverId = memberData ? (memberData.server_id || memberData.serverId) : null;

  if (!serverId) {
    console.error(`[VU ${vuId}] No se obtuvo serverId en la respuesta de unirse al servidor.`);
    flowSuccessRate.add(false);
    return;
  }

  // --------------------------------------------------------------------------
  // Paso 3: Obtener los canales del servidor para identificar el canal de texto
  //         (GET /api/v1/servers/{serverId})
  // --------------------------------------------------------------------------
  const serverRes = http.get(`${BASE_URL}/api/v1/servers/${serverId}`, {
    headers: authHeaders,
  });

  const serverOk = check(serverRes, {
    'obtener servidor exitoso (status 200)': (r) => r.status === 200,
  });

  if (!serverOk) {
    console.error(`[VU ${vuId}] Falló obtener datos del servidor ${serverId}: HTTP ${serverRes.status} - ${serverRes.body}`);
    flowSuccessRate.add(false);
    sleep(1);
    return;
  }

  const serverData = serverRes.json('data');
  const channels = (serverData && serverData.channels) ? serverData.channels : [];

  // Buscar un canal de texto disponible en el servidor
  const textChannel = channels.find((c) => (c.type || '').toUpperCase() === 'TEXT') || channels[0];

  if (!textChannel || !textChannel.id) {
    console.error(`[VU ${vuId}] No se encontró ningún canal de texto en el servidor ${serverId}.`);
    flowSuccessRate.add(false);
    return;
  }

  const channelId = textChannel.id;

  // --------------------------------------------------------------------------
  // Paso 4: Obtener ticket de un solo uso para WebSocket (POST /api/v1/ws-ticket)
  // --------------------------------------------------------------------------
  const ticketRes = http.post(`${BASE_URL}/api/v1/ws-ticket`, null, {
    headers: authHeaders,
  });

  const ticketOk = check(ticketRes, {
    'ws-ticket exitoso (status 200)': (r) => r.status === 200,
  });

  if (!ticketOk) {
    console.error(`[VU ${vuId}] Falló solicitud de ws-ticket: HTTP ${ticketRes.status} - ${ticketRes.body}`);
    flowSuccessRate.add(false);
    sleep(1);
    return;
  }

  const ticket = ticketRes.json('data.ticket');
  if (!ticket) {
    console.error(`[VU ${vuId}] No se recibió ticket en data.ticket.`);
    flowSuccessRate.add(false);
    return;
  }

  // --------------------------------------------------------------------------
  // Paso 5: Abrir conexión WebSocket (GET /api/v1/ws?ticket=...) y enviar mensajes
  // --------------------------------------------------------------------------
  const wsUrlWithTicket = `${WS_ENDPOINT}?ticket=${encodeURIComponent(ticket)}`;

  let sentCount = 0;
  let flowSucceeded = false;
  const sentTimestamps = new Map();

  const wsRes = ws.connect(wsUrlWithTicket, {}, function (socket) {
    socket.on('open', function () {
      check(socket, {
        'websocket conectado': () => true,
      });

      // Breve pausa para asegurar sincronización de sesión y suscripciones
      socket.setTimeout(function () {
        const intervalId = socket.setInterval(function () {
          if (sentCount >= MESSAGES_PER_VU) {
            // Se alcanzó el número deseado de mensajes; esperar a que lleguen acks pendientes
            socket.setTimeout(function () {
              flowSucceeded = true;
              socket.close(1000, 'Fin normal de la sesión');
            }, 1500);
            return;
          }

          sentCount++;
          const clientMessageId = crypto.randomUUID();
          const messageContent = `Mensaje vía invitación #${sentCount} de VU ${vuId} iter ${iterId}`;

          const frame = JSON.stringify({
            type: 'message.send',
            channelId: channelId,
            content: messageContent,
            clientMessageId: clientMessageId,
          });

          sentTimestamps.set(clientMessageId, Date.now());
          socket.send(frame);
          wsMsgSendCounter.add(1);
        }, MESSAGE_INTERVAL_MS);
      }, 500);
    });

    // ------------------------------------------------------------------------
    // Manejo de frames entrantes del servidor
    // ------------------------------------------------------------------------
    socket.on('message', function (data) {
      let frame;
      try {
        frame = JSON.parse(data);
      } catch (err) {
        return;
      }

      if (frame.type === 'message.ack') {
        wsMsgAckCounter.add(1);
        const sendTime = sentTimestamps.get(frame.clientMessageId);
        if (sendTime) {
          wsMsgAckTrend.add(Date.now() - sendTime);
        }
        check(frame, {
          'message.ack recibido con messageId': (f) => f.type === 'message.ack' && !!f.messageId,
        });
      } else if (frame.type === 'message.created') {
        wsMsgCreatedCounter.add(1);
        check(frame, {
          'message.created recibido para el canal': (f) => f.type === 'message.created' && f.channelId === channelId,
        });
      } else if (frame.type === 'error') {
        wsMsgErrorCounter.add(1);
        console.error(`[VU ${vuId}] ErrorFrame recibido en WS: ${JSON.stringify(frame.error)}`);
      }
    });

    socket.on('close', function (code, reason) {
      check(code, {
        'websocket cerrado limpiamente (1000)': (c) => c === 1000,
      });
    });

    socket.on('error', function (err) {
      console.error(`[VU ${vuId}] Error en WebSocket: ${JSON.stringify(err)}`);
    });
  });

  check(wsRes, {
    'websocket handshake status 101': (r) => r && r.status === 101,
  });

  flowSuccessRate.add(flowSucceeded);
  sleep(1);
}
