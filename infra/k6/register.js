import http from 'k6/http';
import { check, sleep } from 'k6';
import exec from 'k6/execution'; // Importante para generar IDs únicos

export let options = {
  stages: [
    { duration: '1m', target: 20 },
    { duration: '1m', target: 40 },
    {duration: '1m', target: 50},
    { duration: '1m', target: 0 }
  ],
  thresholds: {
    http_req_duration: ['p(95)<500'],
    http_req_failed: ['rate<0.01'],
  },
};

export default function () {
  // Ajusta la URL a tu endpoint real de registro
  const url = 'https://api.discordia-g16.me/api/v1/users';

  // Usamos el ID del Usuario Virtual (VU) y el número de iteración para garantizar correos únicos
  const vuId = exec.vu.idInTest;
  const iterId = exec.scenario.iterationInTest;
  const uniqueEmail = `testuser2_${vuId}_${iterId}@ejemplo.com`;
  const uniqueUsername = `user_${vuId}_${iterId}`;

  // El JSON que espera tu API
  const payload = JSON.stringify({
    name: uniqueUsername,
    email: uniqueEmail,
    password: 'PasswordSegura123!',
  });

  const params = {
    headers: {
      'Content-Type': 'application/json',
    },
  };

  // Se ejecuta el POST
  const res = http.post(url, payload, params);

  if (res.status !== 201) {
    console.log(`[HTTP ${res.status}] Falló el registro: ${res.body}`);
  }

  // Verificamos que la API responda con el código de éxito esperado
  // (201 Created o 200 OK, según cómo lo hayas configurado en tu backend)
  check(res, {
    'registro exitoso (status 201)': (r) => r.status === 201
  });

  sleep(1);
}