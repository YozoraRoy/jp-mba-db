/**
 * auth.test.js — Issue #19 v2.1 Session JWT 雙密鑰輪換、session_version 撤銷、
 * Google id_token（WebCrypto + JWKS）驗證測試（node:test，無外部套件）。
 * 執行：node --test src/auth.test.js
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import { generateKeyPairSync, sign as nodeSign } from 'node:crypto';
import {
  b64urlEncode,
  isSessionRevoked,
  signSessionJwt,
  verifyGoogleIdToken,
  verifySessionJwt,
} from './core.js';

const NOW = Date.parse('2026-12-10T00:00:00Z');

// ---------------------------------------------------------------------------
// Session JWT：HS256 雙密鑰輪換 + 撤銷
// ---------------------------------------------------------------------------

test('JWT 雙密鑰輪換：新密鑰簽發可驗、舊密鑰（PREV）簽發仍可驗、陌生密鑰拒絕', async () => {
  const current = 'new-secret-' + 'a'.repeat(40);
  const prev = 'old-secret-' + 'b'.repeat(40);

  const fresh = await signSessionJwt({
    googleSub: 'google-123', sessionVersion: 3, secret: current, nowMs: NOW,
  });
  const old = await signSessionJwt({
    googleSub: 'google-123', sessionVersion: 3, secret: prev, nowMs: NOW,
  });

  // 新票用 [current, prev] 驗過。
  const p1 = await verifySessionJwt(fresh, [current, prev], NOW);
  assert.equal(p1.sub, 'google-123');
  assert.equal(p1.sv, 3);
  // 輪換期間舊票仍可用 PREV 驗過（無停機輪換）。
  const p2 = await verifySessionJwt(old, [current, prev], NOW);
  assert.equal(p2.sub, 'google-123');
  // 30 天後移除 PREV：舊票即失效。
  await assert.rejects(verifySessionJwt(old, [current], NOW), /invalid_signature/);
  // 陌生密鑰簽的票拒絕。
  const forged = await signSessionJwt({
    googleSub: 'google-123', sessionVersion: 3, secret: 'attacker-secret', nowMs: NOW,
  });
  await assert.rejects(verifySessionJwt(forged, [current, prev], NOW), /invalid_signature/);
});

test('JWT 過期、竄改、格式錯誤皆拒絕', async () => {
  const secret = 's3cret-' + 'c'.repeat(40);
  const token = await signSessionJwt({
    googleSub: 'google-123', sessionVersion: 1, secret, nowMs: NOW,
  });
  // 30 天有效期：31 天後過期。
  await assert.rejects(
    verifySessionJwt(token, [secret], NOW + 31 * 24 * 3600 * 1000),
    /expired/,
  );
  // 29 天後仍有效。
  assert.equal((await verifySessionJwt(token, [secret], NOW + 29 * 24 * 3600 * 1000)).sub, 'google-123');
  // 竄改 payload（sv 改大）→ 簽章不符。
  const parts = token.split('.');
  const tamperedPayload = b64urlEncode(JSON.stringify({
    sub: 'google-123', sv: 999, iat: Math.floor(NOW / 1000), exp: Math.floor(NOW / 1000) + 30 * 24 * 3600,
  }));
  await assert.rejects(
    verifySessionJwt(`${parts[0]}.${tamperedPayload}.${parts[2]}`, [secret], NOW),
    /invalid_signature/,
  );
  await assert.rejects(verifySessionJwt('not-a-jwt', [secret], NOW), /malformed/);
  await assert.rejects(verifySessionJwt('', [secret], NOW), /malformed/);
});

test('session_version 撤銷：jwt.sv !== db.session_version 即視為已撤銷', () => {
  assert.equal(isSessionRevoked({ sv: 1 }, { session_version: 1 }), false);
  // 登出後 session_version+1，舊票 sv=1 對上 db=2 → 撤銷。
  assert.equal(isSessionRevoked({ sv: 1 }, { session_version: 2 }), true);
  assert.equal(isSessionRevoked({ sv: 2 }, { session_version: 2 }), false);
  // 訂閱列不存在 → 撤銷。
  assert.equal(isSessionRevoked({ sv: 1 }, null), true);
});

// ---------------------------------------------------------------------------
// Google id_token：WebCrypto 驗證 JWKS RS256 簽章
// ---------------------------------------------------------------------------

function makeIdToken({ privateKey, kid, payload }) {
  const header = b64urlEncode(JSON.stringify({ alg: 'RS256', typ: 'JWT', kid }));
  const body = b64urlEncode(JSON.stringify(payload));
  const sig = nodeSign('sha256', Buffer.from(`${header}.${body}`), privateKey);
  const sigB64 = sig.toString('base64').replaceAll('+', '-').replaceAll('/', '_').replaceAll('=', '');
  return `${header}.${body}.${sigB64}`;
}

test('Google JWKS 輪換：快取找不到 kid 時強制重抓一次再試，命中則只抓一次', async () => {
  const { publicKey, privateKey } = generateKeyPairSync('rsa', { modulusLength: 2048 });
  const jwk = publicKey.export({ format: 'jwk' });
  jwk.kid = 'google-key-new';
  jwk.alg = 'RS256';
  jwk.use = 'sig';
  const base = {
    iss: 'https://accounts.google.com',
    aud: 'google-client-id-123',
    sub: 'google-sub-999',
    email: 'user@example.com',
    email_verified: true,
    name: 'Test User',
    iat: Math.floor(NOW / 1000),
    exp: Math.floor(NOW / 1000) + 3600,
  };
  const token = makeIdToken({ privateKey, kid: 'google-key-new', payload: base });

  // 第 1 次回舊 key（無新 kid）→ 觸發強制重抓；第 2 次回新 key → 驗證通過。
  let calls = 0;
  const rotatingFetchJwks = async (force) => {
    calls++;
    if (calls === 1) {
      assert.equal(force, undefined); // 第 1 次為一般呼叫，不帶 force
      return { keys: [{ ...jwk, kid: 'google-key-old' }] };
    }
    assert.equal(force, true); // 第 2 次為強制重抓
    return { keys: [jwk] };
  };
  const claims = await verifyGoogleIdToken(token, {
    audience: 'google-client-id-123', fetchJwks: rotatingFetchJwks, nowMs: NOW,
  });
  assert.equal(claims.sub, 'google-sub-999');
  assert.equal(calls, 2);

  // kid 本來就在第 1 次回應內：只抓一次，不重抓。
  let singleCalls = 0;
  const stableFetchJwks = async () => { singleCalls++; return { keys: [jwk] }; };
  await verifyGoogleIdToken(token, {
    audience: 'google-client-id-123', fetchJwks: stableFetchJwks, nowMs: NOW,
  });
  assert.equal(singleCalls, 1);

  // 重抓後仍找不到 kid：仍報 unknown_kid（共抓 2 次）。
  let missCalls = 0;
  const missFetchJwks = async () => { missCalls++; return { keys: [{ ...jwk, kid: 'google-key-old' }] }; };
  await assert.rejects(
    verifyGoogleIdToken(token, {
      audience: 'google-client-id-123', fetchJwks: missFetchJwks, nowMs: NOW,
    }),
    /unknown_kid/,
  );
  assert.equal(missCalls, 2);
});

test('Google id_token：JWKS 簽章驗證通過，且核對 iss / aud / exp / email_verified', async () => {
  const { publicKey, privateKey } = generateKeyPairSync('rsa', { modulusLength: 2048 });
  const jwk = publicKey.export({ format: 'jwk' });
  jwk.kid = 'google-key-1';
  jwk.alg = 'RS256';
  jwk.use = 'sig';
  const fetchJwks = async () => ({ keys: [jwk] });
  const base = {
    iss: 'https://accounts.google.com',
    aud: 'google-client-id-123',
    sub: 'google-sub-999',
    email: 'User@Example.com',
    email_verified: true,
    name: 'Test User',
    iat: Math.floor(NOW / 1000),
    exp: Math.floor(NOW / 1000) + 3600,
  };

  const claims = await verifyGoogleIdToken(makeIdToken({ privateKey, kid: 'google-key-1', payload: base }), {
    audience: 'google-client-id-123', fetchJwks, nowMs: NOW,
  });
  assert.equal(claims.sub, 'google-sub-999');
  assert.equal(claims.email, 'user@example.com'); // 一律小寫
  assert.equal(claims.emailVerified, true);

  // iss 用 accounts.google.com（無 https 前綴）亦接受。
  const claims2 = await verifyGoogleIdToken(
    makeIdToken({ privateKey, kid: 'google-key-1', payload: { ...base, iss: 'accounts.google.com' } }),
    { audience: 'google-client-id-123', fetchJwks, nowMs: NOW },
  );
  assert.equal(claims2.sub, 'google-sub-999');

  // 錯誤 aud 拒絕。
  await assert.rejects(
    verifyGoogleIdToken(makeIdToken({ privateKey, kid: 'google-key-1', payload: base }), {
      audience: 'other-client-id', fetchJwks, nowMs: NOW,
    }),
    /bad_audience/,
  );
  // email_verified=false 拒絕。
  await assert.rejects(
    verifyGoogleIdToken(makeIdToken({ privateKey, kid: 'google-key-1', payload: { ...base, email_verified: false } }), {
      audience: 'google-client-id-123', fetchJwks, nowMs: NOW,
    }),
    /email_not_verified/,
  );
  // 過期拒絕。
  await assert.rejects(
    verifyGoogleIdToken(makeIdToken({ privateKey, kid: 'google-key-1', payload: { ...base, exp: Math.floor(NOW / 1000) - 10 } }), {
      audience: 'google-client-id-123', fetchJwks, nowMs: NOW,
    }),
    /id_token_expired/,
  );
  // 未知 kid 拒絕。
  await assert.rejects(
    verifyGoogleIdToken(makeIdToken({ privateKey, kid: 'unknown-kid', payload: base }), {
      audience: 'google-client-id-123', fetchJwks, nowMs: NOW,
    }),
    /unknown_kid/,
  );
  // 另一把私鑰簽的（簽章不符）拒絕。
  const other = generateKeyPairSync('rsa', { modulusLength: 2048 });
  await assert.rejects(
    verifyGoogleIdToken(makeIdToken({ privateKey: other.privateKey, kid: 'google-key-1', payload: base }), {
      audience: 'google-client-id-123', fetchJwks, nowMs: NOW,
    }),
    /bad_id_token_signature/,
  );
});
