import http from 'k6/http';
import { check, sleep } from 'k6';

export let options = {
  stages: [
    { duration: '1m', target: 20 },
    { duration: '1m', target: 40 },
    { duration: '1m', target: 50 },
    { duration: '1m', target: 0 }
  ],
  thresholds: {
    http_req_duration: ['p(95)<500'],
    http_req_failed: ['rate<0.01'],
  },
};

export default function () {
  const baseUrl = __ENV.BASE_URL || 'https://api.discordia-g16.me';
  const url = `${baseUrl}/api/v1/sessions`;
  const payload = JSON.stringify({
    email: 'dummy@gmail.com',
    password: 'Dummy1234!',
  });
  const params = {
    headers: {
      'Content-Type': 'application/json',
    },
  };

  const res = http.post(url, payload, params);

  if (res.status !== 200) {
    console.log(`[HTTP ${res.status}] Falló el login`);
  }

  const body = res.status === 200 ? res.json() : null;
  const data = body && body.data;
  const hasSession = data
    && typeof data.accessToken === 'string'
    && typeof data.refreshToken === 'string'
    && typeof data.expiresIn === 'number';
  const hasMfaChallenge = data
    && data.mfaRequired === true
    && typeof data.mfaToken === 'string';

  check(res, {
    'login exitoso (status 200)': (r) => r.status === 200,
    'respuesta contiene sesión o desafío MFA': () => hasSession || hasMfaChallenge,
  });

  sleep(1);
}
