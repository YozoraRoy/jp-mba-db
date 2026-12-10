/**
* core.js — Issue #19 v2.1 Worker 純邏輯層（無 I/O、無 D1、無外部套件）。
*
* 設計原則：
* - 只用 Cloudflare Workers 標準 Web API（WebCrypto、atob/btoa、TextEncoder、
* fetch、crypto.getRandomValues / crypto.randomUUID），Node 18+ 也可直接跑，
* 因此可用 `node:test` 本地驗證，不需 wrangler / D1 / Resend / Google。
* - 所有需要 I/O 的事（D1、Resend、Google token 交換、JWKS 抓取）都留在
* index.js，本檔只收「已取到的資料」做純運算，方便單元測試。
* - 刻意不用 Buffer：Workers 沒有 Buffer；base64url 皆以 atob/btoa 實作。
*/

export const SITE_ORIGIN_DEFAULT = 'https://mba.vestential.com';
export const API_ORIGIN_DEFAULT = 'https://mba-api.vestential.com';
export const MAIL_FROM_DEFAULT = 'Japan MBA DB <notify@mba.vestential.com>';
export const MAIL_REPLY_TO_DEFAULT = 'mba@vestential.com';
export const ALERT_TO_DEFAULT = 'mba@vestential.com';
export const SCHOOLS_JSON_URL_DEFAULT = 'https://mba.vestential.com/data/schools.json';

/** Resend 免費額度：100 封/天、3,000 封/月。見規格 §六。 */
export const RESEND_DAILY_LIMIT = 100;
export const RESEND_MONTHLY_LIMIT = 3000;
/** 告警觸發點：active 訂閱者 >= 80 人，或當日總寄信 >= 80 封。 */
export const ALERT_ACTIVE_SUBSCRIBERS = 80;
export const ALERT_DAILY_SENT = 80;
/** 超量降級保護：單日待發超過 95 封時，只寄最緊急的前 95 封。 */
export const DAILY_SEND_CAP = 95;
/** schools.json 筆數下限：低於此數視為抓取異常，中止並告警。 */
export const SCHOOLS_MIN_COUNT = 15;
/** 抓取重試：初次 + 3 次重試，間隔 0s / 5s / 15s（規格 §六）。 */
export const FETCH_RETRY_DELAYS_MS = [0, 5000, 15000];
/** 抓取逾時 10 秒（規格 §六）。 */
export const FETCH_TIMEOUT_MS = 10000;

// ---------------------------------------------------------------------------
// Issue #23 Phase 1：申請準備工作台（prep_progress）
// ---------------------------------------------------------------------------

/** 單一帳號 prep_progress 上限（Roy review #23 comment 7579887520 缺口 2）：防濫用。 */
export const PREP_PROGRESS_MAX_ITEMS = 500;
/** 材料狀態三態。 */
export const PREP_STATUSES = ['todo', 'doing', 'done'];
/** school_id / item_id 格式（缺口 2）：只做格式驗證，不向外部抓 prep.json 做存在性驗證。 */
const PREP_ID_RE = /^[a-z0-9][a-z0-9_-]{0,63}$/;

/**
 * 校驗 PUT /api/prep/progress 的 body；回傳 { ok, value, error }。
 * 不合法時 ok=false（呼叫端回 400），error 為 invalid_school_id /
 * invalid_item_id / invalid_status / invalid_body。
 * itemId 須為 canonical slug（application_form、statement_of_purpose 等，
 * 見 #23 review 缺口 1）；Worker 端只驗格式，slug 語意由 crawler 端抽取保證。
 */
export function validatePrepProgress(input) {
  if (!input || typeof input !== 'object' || Array.isArray(input)) {
    return { ok: false, error: 'invalid_body' };
  }
  if (typeof input.schoolId !== 'string' || !PREP_ID_RE.test(input.schoolId)) {
    return { ok: false, error: 'invalid_school_id' };
  }
  if (typeof input.itemId !== 'string' || !PREP_ID_RE.test(input.itemId)) {
    return { ok: false, error: 'invalid_item_id' };
  }
  if (!PREP_STATUSES.includes(input.status)) {
    return { ok: false, error: 'invalid_status' };
  }
  return { ok: true, value: { schoolId: input.schoolId, itemId: input.itemId, status: input.status } };
}

export const EVENT_TYPES = ['T30', 'T7', 'T1', 'NEW_SCHOOL', 'DEADLINE_CHANGED'];
/** Daily Digest 內排序：T1 → T7 → T30 → DEADLINE_CHANGED → NEW_SCHOOL（規格 §六）。 */
export const EVENT_PRIORITY = { T1: 0, T7: 1, T30: 2, DEADLINE_CHANGED: 3, NEW_SCHOOL: 4};
/** 超量降級時同樣以此緊急度排序（T1 最優先）。 */
export const EVENT_URGENCY = EVENT_PRIORITY;

const YMD_RE = /^(\d{4})-(\d{2})-(\d{2})$/;

// ---------------------------------------------------------------------------
// 小工具
// ---------------------------------------------------------------------------

export function escapeHtml(s) {
return String(s?? '')
.replaceAll('&', '&amp;')
.replaceAll('<', '&lt;')
.replaceAll('>', '&gt;')
.replaceAll('"', '&quot;')
.replaceAll("'", '&#39;');
}

export function randomHex(bytes = 32) {
const arr = new Uint8Array(bytes);
crypto.getRandomValues(arr);
return [...arr].map((b) => b.toString(16).padStart(2, '0')).join('');
}

export function randomToken(bytes = 32) {
return randomHex(bytes);
}

export function newUuid() {
return crypto.randomUUID();
}

export function b64urlEncode(input) {
const bytes = typeof input === 'string'
? new TextEncoder().encode(input)
: input;
let bin = '';
for (const b of bytes) bin += String.fromCharCode(b);
return btoa(bin).replaceAll('+', '-').replaceAll('/', '_').replaceAll('=', '');
}

export function b64urlDecodeToBytes(str) {
const b64 = str.replaceAll('-', '+').replaceAll('_', '/')
+ '='.repeat((4 - (str.length % 4)) % 4);
const bin = atob(b64);
const bytes = new Uint8Array(bin.length);
for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
return bytes;
}

export function b64urlDecodeToString(str) {
return new TextDecoder().decode(b64urlDecodeToBytes(str));
}

export function b64urlDecodeJson(str) {
return JSON.parse(b64urlDecodeToString(str));
}

// ---------------------------------------------------------------------------
// JST 日期（規格 §六：所有截止日天數計算鎖定 JST，UTC+9）
// ---------------------------------------------------------------------------

/** 回傳 `now` 當下的 JST 日期 `YYYY-MM-DD`。以 UTC+9 平移後取 UTC 日期，避免受 Worker 機器時區影響。 */
export function todayJst(now = new Date()) {
const shifted = new Date(now.getTime() + 9 * 3600 * 1000);
return shifted.toISOString().slice(0, 10);
}

/** 嚴格校驗 YYYY-MM-DD 且為真實日期；非法回 null。 */
export function parseYmd(s) {
if (typeof s!== 'string') return null;
const m = YMD_RE.exec(s);
if (!m) return null;
const y = Number(m[1]);
const mo = Number(m[2]);
const d = Number(m[3]);
if (mo < 1 || mo > 12 || d < 1 || d > 31) return null;
const dt = new Date(Date.UTC(y, mo - 1, d));
if (dt.getUTCFullYear()!== y || dt.getUTCMonth()!== mo - 1 || dt.getUTCDate()!== d) return null;
return { y, mo, d, utcMs: Date.UTC(y, mo - 1, d)};
}

/** diffDays(a, b) = a - b 的天數（a、b 皆為 YYYY-MM-DD）。非法日期回 null。 */
export function diffDays(a, b) {
const pa = parseYmd(a);
const pb = parseYmd(b);
if (!pa ||!pb) return null;
return Math.round((pa.utcMs - pb.utcMs) / 86400000);
}

// ---------------------------------------------------------------------------
// 篩選條件（規格 §四）
// ---------------------------------------------------------------------------

export function defaultFilters() {
return {
mode: 'filters',
schoolIds: [],
lang: 'all',
applicantTrack: 'all',
exam: 'all',
coe: 'all',
designated: 'all',
notifyEvents: {
deadlineT30: true,
deadlineT7: true,
deadlineT1: true,
newSchool: true,
deadlineChanged: true,
},
};
}

const FILTER_ENUMS = {
lang: ['all', '日語', '全英語'],
applicantTrack: ['all', 'working', 'general'],
exam: ['all', 'yes', 'no'],
coe: ['all', 'confirmed', 'check'],
designated: ['all', 'yes', 'no'],
};

/**
* 校驗 PUT /api/subscriptions/me 傳入的 filters；回傳 { ok, filters, error}。
* 不合法時 ok=false（呼叫端回 400），合法時回傳正規化後的 filters 深拷貝。
*/
export function validateFilters(input) {
if (!input || typeof input!== 'object' || Array.isArray(input)) {
return { ok: false, error: 'filters must be an object'};
}
const f = defaultFilters();
if (input.mode!== undefined) {
if (input.mode!== 'filters' && input.mode!== 'schools') {
return { ok: false, error: 'mode must be "filters" or "schools"'};
}
f.mode = input.mode;
}
if (input.schoolIds!== undefined) {
if (!Array.isArray(input.schoolIds)
|| input.schoolIds.some((x) => typeof x!== 'string')
|| input.schoolIds.length > 30) {
return { ok: false, error: 'schoolIds must be an array of at most 30 strings'};
}
f.schoolIds = [...new Set(input.schoolIds)];
}
for (const key of ['lang', 'applicantTrack', 'exam', 'coe', 'designated']) {
if (input[key]!== undefined) {
if (!FILTER_ENUMS[key].includes(input[key])) {
return { ok: false, error: `${key} has an unsupported value`};
}
f[key] = input[key];
}
}
if (input.notifyEvents!== undefined) {
if (!input.notifyEvents || typeof input.notifyEvents!== 'object') {
return { ok: false, error: 'notifyEvents must be an object'};
}
for (const key of ['deadlineT30', 'deadlineT7', 'deadlineT1', 'newSchool', 'deadlineChanged']) {
if (input.notifyEvents[key]!== undefined) {
if (typeof input.notifyEvents[key]!== 'boolean') {
return { ok: false, error: `notifyEvents.${key} must be a boolean`};
}
f.notifyEvents[key] = input.notifyEvents[key];
}
}
}
if (f.mode === 'schools' && f.schoolIds.length === 0) {
return { ok: false, error: 'schoolIds must not be empty when mode is "schools"'};
}
return { ok: true, filters: f};
}

/**
* 篩選比對（規格 §四），嚴格 Unknown ≠ No：
* - 只有學校欄位值「確切等於」篩選值才算命中；unknown / 缺失 / 'na' 絕不
* 被當成 yes 或 no（例如 examGeneral='na' 不匹配 exam='yes' 也不匹配 'no'）。
* - applicantTrack × exam 聯動（學校端 applicantTrack 僅 both / working_only，
* examGeneral 含 na）：
* - working：school.applicantTrack ∈ [working_only, both]，exam 非 all 時比 examWorking
* - general：school.applicantTrack === 'both'，exam 非 all 時比 examGeneral
* - all：exam 非 all 時比 school.exam（頂層粗粒度欄位）
*/
export function matchesFilters(school, filters) {
if (!school ||!filters) return false;
if (filters.mode === 'schools') {
return Array.isArray(filters.schoolIds) && filters.schoolIds.includes(school.id);
}
// mode === 'filters'：所有非 'all' 條件採 AND 交集。
if (filters.lang && filters.lang!== 'all' && school.lang!== filters.lang) return false;
if (filters.coe && filters.coe!== 'all' && school.coe!== filters.coe) return false;
if (filters.designated && filters.designated!== 'all' && school.designated!== filters.designated) return false;

const track = filters.applicantTrack || 'all';
const exam = filters.exam || 'all';
if (track === 'working') {
if (school.applicantTrack!== 'working_only' && school.applicantTrack!== 'both') return false;
if (exam!== 'all' && school.examWorking!== exam) return false;
} else if (track === 'general') {
if (school.applicantTrack!== 'both') return false;
if (exam!== 'all' && school.examGeneral!== exam) return false;
} else {
// track === 'all'
if (exam!== 'all' && school.exam!== exam) return false;
}
return true;
}

// ---------------------------------------------------------------------------
// 排程事件產生（規格 §六步驟 3）
// ---------------------------------------------------------------------------

/**
* 依訂閱者篩選與快照，產生本輪事件。
*
* @param {Object} args
* @param {Array} args.schools schools.json 的 schools 陣列（已驗證筆數）
* @param {string} args.lastUpdated schools.json 頂層 lastUpdated（NEW_SCHOOL 的 target_date 用）
* @param {Array} args.subscriptions status='active' 的訂閱列（已 parse filters_json）
* @param {Map} args.snapshots school_id → { deadline_dates: string[], status}
* @param {string} args.today JST 今日 YYYY-MM-DD
* @returns {{ perSubscription: Array<{subscription, events: Array}>, isFirstRun: boolean, newSnapshots: Array}}
* event = { schoolId, eventType, targetDate, daysLeft|null}
* newSnapshots = 寫回 school_snapshots 用的全量快照（呼叫端於全部處理完成後寫入）
*/
export function buildEvents({ schools, lastUpdated, subscriptions, snapshots, today}) {
const isFirstRun = snapshots.size === 0;
const perSubscription = [];
const newSnapshots = [];

for (const school of schools) {
const dates = Array.isArray(school.deadlineDates)
? [...new Set(school.deadlineDates.filter((d) => parseYmd(d)!== null))].sort()
: [];
newSnapshots.push({
school_id: school.id,
deadline_dates: dates,
status: school.status?? '',
last_seen_at: new Date().toISOString(),
});
}

for (const sub of subscriptions) {
const filters = sub.filters || defaultFilters();
const events = [];
for (const school of schools) {
// status closed 的學校不產生任何提醒（規格 §六步驟 3）。
if (school.status === 'closed') continue;
if (!matchesFilters(school, filters)) continue;

const dates = Array.isArray(school.deadlineDates)? school.deadlineDates: [];
// T-30 / T-7 / T-1：逐一遍歷 deadlineDates 每一個日期，各自獨立 target_date。
for (const d of dates) {
if (parseYmd(d) === null) continue;
const daysLeft = diffDays(d, today);
if (daysLeft === 30 && filters.notifyEvents?.deadlineT30!== false) {
events.push({ schoolId: school.id, eventType: 'T30', targetDate: d, daysLeft});
} else if (daysLeft === 7 && filters.notifyEvents?.deadlineT7!== false) {
events.push({ schoolId: school.id, eventType: 'T7', targetDate: d, daysLeft});
} else if (daysLeft === 1 && filters.notifyEvents?.deadlineT1!== false) {
events.push({ schoolId: school.id, eventType: 'T1', targetDate: d, daysLeft});
}
}

// 異動偵測：首次建立快照不群發（規格 §六步驟 3）。
if (!isFirstRun) {
const snap = snapshots.get(school.id);
if (!snap) {
if (filters.notifyEvents?.newSchool!== false) {
events.push({
schoolId: school.id,
eventType: 'NEW_SCHOOL',
targetDate: school.lastUpdated || lastUpdated || today,
daysLeft: null,
});
}
} else {
const prev = new Set(snap.deadline_dates || []);
for (const d of dates) {
if (parseYmd(d) === null) continue;
// 只對「先前快照沒有的未來日期」發 DEADLINE_CHANGED。
if (!prev.has(d) && diffDays(d, today) >= 0 && filters.notifyEvents?.deadlineChanged!== false) {
events.push({ schoolId: school.id, eventType: 'DEADLINE_CHANGED', targetDate: d, daysLeft: diffDays(d, today)});
}
}
}
}
}
perSubscription.push({ subscription: sub, events});
}

return { perSubscription, isFirstRun, newSnapshots};
}

/** 冪等去重鍵：subscription_id|school_id|event_type|target_date。 */
export function logKey(subscriptionId, schoolId, eventType, targetDate) {
return `${subscriptionId}|${schoolId}|${eventType}|${targetDate}`;
}

/**
* 只排除 notification_logs 中 status='sent' 的紀錄；failed 允許備援班重試（規格 §六步驟 4）。
* @param {Array} events 事件陣列；@param {Set} sentKeys 已寄出的 logKey 集合。
*/
export function dedupeEvents(events, sentKeys) {
return events.filter((e) =>!sentKeys.has(logKey(e.subscriptionId, e.schoolId, e.eventType, e.targetDate)));
}

/** Daily Digest 內排序：T1 → T7 → T30 → DEADLINE_CHANGED → NEW_SCHOOL，再按 targetDate、schoolId。 */
export function sortDigestEvents(events) {
return [...events].sort((a, b) => {
const p = (EVENT_PRIORITY[a.eventType]?? 99) - (EVENT_PRIORITY[b.eventType]?? 99);
if (p!== 0) return p;
if (a.targetDate!== b.targetDate) return a.targetDate < b.targetDate? -1: 1;
return a.schoolId < b.schoolId? -1: a.schoolId > b.schoolId? 1: 0;
});
}

/**
* 超量降級保護（規格 §六步驟 4）：待發 digest 超過 DAILY_SEND_CAP（95）時，
* 依「最緊急事件優先（T1 最優先），再按最早 targetDate」取前 cap 封寄出，
* 其餘列為 deferred（呼叫端記 failed 並發告警）。
* @param {Array<{subscription, events}>} digests 已排序過的每人 digest。
*/
export function applyDailyCap(digests, cap = DAILY_SEND_CAP) {
const nonEmpty = digests.filter((d) => d.events.length > 0);
if (nonEmpty.length <= cap) return { toSend: nonEmpty, deferred: []};
const urgencyOf = (d) => Math.min(...d.events.map((e) => EVENT_URGENCY[e.eventType]?? 99));
const earliestOf = (d) => d.events.map((e) => e.targetDate).sort()[0];
const ranked = [...nonEmpty].sort((a, b) => {
const u = urgencyOf(a) - urgencyOf(b);
if (u!== 0) return u;
const t = earliestOf(a) < earliestOf(b)? -1: earliestOf(a) > earliestOf(b)? 1: 0;
if (t!== 0) return t;
return a.subscription.id < b.subscription.id? -1: 1;
});
return { toSend: ranked.slice(0, cap), deferred: ranked.slice(cap)};
}

// ---------------------------------------------------------------------------
// Session JWT（HS256，規格 §五：雙密鑰輪換 + session_version 撤銷）
// ---------------------------------------------------------------------------

async function hmacSha256(secret, data) {
const key = await crypto.subtle.importKey(
'raw',
new TextEncoder().encode(secret),
{ name: 'HMAC', hash: 'SHA-256'},
false,
['sign', 'verify'],
);
return new Uint8Array(await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(data)));
}

/**
* 簽發 30 天 Session JWT。payload 含 sub（Google sub）、sv（session_version），
* 另附 email / displayName 供 PUT /me 在訂閱列遺失時可重建（規格只要求含 sub 與 sv，
* 此為相容擴充，不影響驗票邏輯）。
*/
export async function signSessionJwt({ googleSub, sessionVersion, email, displayName, secret, nowMs = Date.now()}) {
const header = b64urlEncode(JSON.stringify({ alg: 'HS256', typ: 'JWT'}));
const iat = Math.floor(nowMs / 1000);
const payload = b64urlEncode(JSON.stringify({
sub: googleSub,
sv: sessionVersion,
email: email?? null,
name: displayName?? null,
iat,
exp: iat + 30 * 24 * 3600,
}));
const sig = b64urlEncode(await hmacSha256(secret, `${header}.${payload}`));
return `${header}.${payload}.${sig}`;
}

/**
* 驗證 Session JWT，依序嘗試 secrets（[SESSION_SECRET, SESSION_SECRET_PREV]）：
* 輪換期間舊密鑰簽發的票仍可驗過，新票一律用 SESSION_SECRET 簽發。
* 成功回傳 payload；失敗 throw Error（message 為 'invalid_signature' /
* 'expired' / 'malformed' / 'missing_claims'，呼叫端一律回 401，不細分給客戶端）。
*/
export async function verifySessionJwt(token, secrets, nowMs = Date.now()) {
if (typeof token!== 'string') throw new Error('malformed');
const parts = token.split('.');
if (parts.length!== 3) throw new Error('malformed');
const [headerB64, payloadB64, sigB64] = parts;
let header;
let payload;
try {
header = b64urlDecodeJson(headerB64);
payload = b64urlDecodeJson(payloadB64);
} catch {
throw new Error('malformed');
}
if (header.alg!== 'HS256' || typeof payload.sub!== 'string' || typeof payload.sv!== 'number') {
throw new Error('missing_claims');
}
const nowSec = Math.floor(nowMs / 1000);
if (typeof payload.exp!== 'number' || payload.exp <= nowSec) throw new Error('expired');
const sigBytes = b64urlDecodeToBytes(sigB64);
const signingInput = `${headerB64}.${payloadB64}`;
for (const secret of secrets.filter(Boolean)) {
const expected = await hmacSha256(secret, signingInput);
if (expected.length === sigBytes.length && expected.every((b, i) => b === sigBytes[i])) {
return payload;
}
}
throw new Error('invalid_signature');
}

/** 每次驗票核對 jwt.sv === db.session_version；不等即視為已撤銷（登出／踢出）。 */
export function isSessionRevoked(jwtPayload, subscriptionRow) {
if (!subscriptionRow) return true;
return jwtPayload.sv!== subscriptionRow.session_version;
}

// ---------------------------------------------------------------------------
// Google id_token 驗證（規格 §五：Workers 無內建 JWT 驗證函式庫，須用 WebCrypto
// 驗證 Google JWKS 簽章）
// ---------------------------------------------------------------------------

/**
* 驗證 Google id_token（RS256，JWKS 簽章）：
* 1. 解 header 取 kid；2. 向 `fetchJwks()`（預設抓
* https://www.googleapis.com/oauth2/v3/certs）取 JWKS，找對應 kid 的 JWK；
* 3. 以 WebCrypto `crypto.subtle.importKey('jwk', …, { name: 'RSASSA-PKCS1-v1_5',
* hash: 'SHA-256'})` 匯入公鑰，驗證 `header.payload` 簽章；
* 4. 核對 iss（https://accounts.google.com 或 accounts.google.com）、
* aud === GOOGLE_CLIENT_ID、exp 未過期、email_verified === true。
* 成功回傳 { sub, email, emailVerified, name}；失敗 throw Error。
*/
export async function verifyGoogleIdToken(idToken, { audience, fetchJwks, nowMs = Date.now()}) {
if (typeof idToken!== 'string') throw new Error('malformed_id_token');
const parts = idToken.split('.');
if (parts.length!== 3) throw new Error('malformed_id_token');
const [headerB64, payloadB64, sigB64] = parts;
let header;
let payload;
try {
header = b64urlDecodeJson(headerB64);
payload = b64urlDecodeJson(payloadB64);
} catch {
throw new Error('malformed_id_token');
}
if (header.alg!== 'RS256' ||!header.kid) throw new Error('unsupported_id_token_alg');
let jwks = await fetchJwks();
let jwk = (jwks.keys || []).find((k) => k.kid === header.kid);
if (!jwk) {
  // 快取內的 JWKS 可能已過期（Google 輪換金鑰）：強制重抓一次再試；
  // 仍找不到才報錯。平時 kid 在快取內命中時不重抓。
  jwks = await fetchJwks(true);
  jwk = (jwks.keys || []).find((k) => k.kid === header.kid);
}
if (!jwk) throw new Error('unknown_kid');
const key = await crypto.subtle.importKey(
'jwk',
jwk,
{ name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256'},
false,
['verify'],
);
const ok = await crypto.subtle.verify(
'RSASSA-PKCS1-v1_5',
key,
b64urlDecodeToBytes(sigB64),
new TextEncoder().encode(`${headerB64}.${payloadB64}`),
);
if (!ok) throw new Error('bad_id_token_signature');
if (payload.iss!== 'https://accounts.google.com' && payload.iss!== 'accounts.google.com') {
throw new Error('bad_issuer');
}
if (payload.aud!== audience) throw new Error('bad_audience');
if (typeof payload.exp!== 'number' || payload.exp * 1000 <= nowMs) throw new Error('id_token_expired');
if (payload.email_verified!== true) throw new Error('email_not_verified');
if (typeof payload.sub!== 'string' || typeof payload.email!== 'string') {
throw new Error('missing_id_token_claims');
}
return {
sub: payload.sub,
email: payload.email.toLowerCase(),
emailVerified: true,
name: typeof payload.name === 'string'? payload.name: null,
};
}

// ---------------------------------------------------------------------------
// Email 組裝（規格 §七：雙語、每校卡片、List-Unsubscribe、免責聲明）
// ---------------------------------------------------------------------------

const I18N = {
'zh-Hant': {
digestSubject: (n) => `截止提醒：${n} 所學校有新動態`,
welcomeSubject: '訂閱啟用確認',
alertSubject: (s) => `${s}`,
t1: '明天截止',
t7: '7 天後截止',
t30: '30 天後截止',
deadlineChanged: '截止日異動',
newSchool: '新學校上架',
deadline: '截止日',
updated: '更新日',
examWorking: '社會人組',
examGeneral: '一般組',
examYes: '有筆試',
examNo: '免筆試',
examNa: '不適用',
official: '官方簡章',
guideline: '招生簡章 PDF',
disclaimer: '提醒：以上資訊以官方最新簡章為準，請務必於報名前再次確認。',
manage: '管理訂閱',
unsubscribe: '一鍵退訂',
greeting: '您好，',
digestIntro: '以下學校符合您的訂閱篩選，且有截止或異動提醒：',
welcomeBody: '您的 Japan MBA DB 截止提醒訂閱已啟用。符合篩選條件的學校在截止前 30 / 7 / 1 天、或有新學校／截止日異動時，我們會寄 Daily Digest 給您。',
footer: 'Japan MBA DB · 寄件者 Japan MBA DB <notify@mba.vestential.com>',
},
en: {
digestSubject: (n) => `[Japan MBA DB] Deadline reminder: updates from ${n} school(s)`,
welcomeSubject: '[Japan MBA DB] Subscription activated',
alertSubject: (s) => `[Japan MBA DB Alert] ${s}`,
t1: 'Deadline tomorrow',
t7: 'Deadline in 7 days',
t30: 'Deadline in 30 days',
deadlineChanged: 'Deadline changed',
newSchool: 'New school listed',
deadline: 'Deadline',
updated: 'Updated',
examWorking: 'Working track',
examGeneral: 'General track',
examYes: 'Written exam',
examNo: 'No written exam',
examNa: 'N/A',
official: 'Official admission page',
guideline: 'Guidelines PDF',
disclaimer: 'Please refer to the latest official guidelines before applying.',
manage: 'Manage subscription',
unsubscribe: 'Unsubscribe in one click',
greeting: 'Hello,',
digestIntro: 'The following schools match your subscription filters and have deadline or update reminders:',
welcomeBody: 'Your Japan MBA DB deadline reminder subscription is now active. We will send you a Daily Digest when a matching school hits T-30 / T-7 / T-1, or when a new school is listed or a deadline changes.',
footer: 'Japan MBA DB · From Japan MBA DB <notify@mba.vestential.com>',
},
};

export function eventLabel(eventType, locale) {
const t = I18N[locale] || I18N['zh-Hant'];
return { T1: t.t1, T7: t.t7, T30: t.t30, DEADLINE_CHANGED: t.deadlineChanged, NEW_SCHOOL: t.newSchool}[eventType] || eventType;
}

function examBadge(value, locale) {
const t = I18N[locale] || I18N['zh-Hant'];
if (value === 'yes') return t.examYes;
if (value === 'no') return t.examNo;
return t.examNa;
}

function schoolCardHtml(school, event, locale, t) {
const name = locale === 'en' && school.en?.name? school.en.name: school.name;
const examText = locale === 'en' && school.en?.examText? school.en.examText: school.examText;
const examSummary = examText? escapeHtml(String(examText).slice(0, 120)): '';
const badges = [];
if (school.examWorking!== undefined) badges.push(`${t.examWorking}：${examBadge(school.examWorking, locale)}`);
if (school.examGeneral!== undefined) badges.push(`${t.examGeneral}：${examBadge(school.examGeneral, locale)}`);
const pdfs = Array.isArray(school.guidelinePdfUrls)? school.guidelinePdfUrls.filter(isSafeHttpUrl).slice(0, 2): [];
const pdfLinks = pdfs.map((u) => `<a href="${escapeHtml(u)}">${t.guideline}</a>`).join(' · ');
const dateLabel = event.eventType === 'NEW_SCHOOL'? t.updated: t.deadline;
const officialLink = isSafeHttpUrl(school.sourceUrl)
? `<a href="${escapeHtml(school.sourceUrl)}">${t.official}</a>`
: escapeHtml(t.official);
return `<div style="border:1px solid #ddd;border-radius:8px;padding:12px;margin:12px 0;">
<p style="margin:0 0 6px;"><strong>[${escapeHtml(eventLabel(event.eventType, locale))}] ${escapeHtml(name)}</strong></p>
<p style="margin:0 0 6px;">${dateLabel}：${escapeHtml(event.targetDate)}</p>
${badges.length? `<p style="margin:0 0 6px;">${escapeHtml(badges.join(' · '))}</p>`: ''}
${examSummary? `<p style="margin:0 0 6px;">${examSummary}</p>`: ''}
<p style="margin:0;">${officialLink}${pdfLinks? ` · ${pdfLinks}`: ''}</p>
</div>`;
}

function schoolCardText(school, event, locale, t) {
const name = locale === 'en' && school.en?.name? school.en.name: school.name;
const badges = [];
if (school.examWorking!== undefined) badges.push(`${t.examWorking}: ${examBadge(school.examWorking, locale)}`);
if (school.examGeneral!== undefined) badges.push(`${t.examGeneral}: ${examBadge(school.examGeneral, locale)}`);
const pdfs = Array.isArray(school.guidelinePdfUrls)? school.guidelinePdfUrls.filter(isSafeHttpUrl).slice(0, 2): [];
const dateLabel = event.eventType === 'NEW_SCHOOL'? t.updated: t.deadline;
const lines = [
`[${eventLabel(event.eventType, locale)}] ${name}`,
`${dateLabel}: ${event.targetDate}`,
];
if (badges.length) lines.push(badges.join(' · '));
if (isSafeHttpUrl(school.sourceUrl)) lines.push(`${t.official}: ${school.sourceUrl}`);
for (const u of pdfs) lines.push(`${t.guideline}: ${u}`);
return lines.join('\n');
}

function emailFooter({ locale, siteOrigin, apiOrigin, unsubscribeToken}) {
const t = I18N[locale] || I18N['zh-Hant'];
// 管理頁語系跟訂閱者語系走：zh-Hant 導向 /zh-tw/manage/，en 維持 /manage/。
const manageUrl = `${siteOrigin}${locale === 'zh-Hant' ? '/zh-tw/manage/' : '/manage/'}`;
const unsubUrl = `${apiOrigin}/api/subscriptions/unsubscribe?token=${encodeURIComponent(unsubscribeToken)}`;
return { t, manageUrl, unsubUrl};
}

/**
* Daily Digest 信件。events 已按 sortDigestEvents 排好序；schoolsById 為 id → school。
* 回傳 { subject, html, text, headers}，headers 供 Resend `headers` 欄位
* （List-Unsubscribe + List-Unsubscribe-Post，RFC 8058 一鍵退訂）。
*/
export function buildDigestEmail({ subscription, events, schoolsById, siteOrigin = SITE_ORIGIN_DEFAULT, apiOrigin = API_ORIGIN_DEFAULT}) {
const locale = subscription.locale === 'en'? 'en': 'zh-Hant';
const { t, manageUrl, unsubUrl} = emailFooter({
locale, siteOrigin, apiOrigin, unsubscribeToken: subscription.unsubscribe_token,
});
const schoolIds = [...new Set(events.map((e) => e.schoolId))];
const subject = t.digestSubject(schoolIds.length);
const cardsHtml = events.map((e) => {
const school = schoolsById.get(e.schoolId);
return school? schoolCardHtml(school, e, locale, t): '';
}).join('\n');
const cardsText = events.map((e) => {
const school = schoolsById.get(e.schoolId);
return school? schoolCardText(school, e, locale, t): '';
}).filter(Boolean).join('\n\n');
const html = `<p>${t.greeting}</p><p>${t.digestIntro}</p>${cardsHtml}
<p>${t.disclaimer}</p>
<p><a href="${manageUrl}">${t.manage}</a> · <a href="${unsubUrl}">${t.unsubscribe}</a></p>
<p style="color:#888;font-size:12px;">${t.footer}</p>`;
const text = `${t.greeting}\n\n${t.digestIntro}\n\n${cardsText}\n\n${t.disclaimer}\n\n${t.manage}: ${manageUrl}\n${t.unsubscribe}: ${unsubUrl}\n\n${t.footer}`;
return {
subject,
html,
text,
headers: {
'List-Unsubscribe': `<${unsubUrl}>`,
'List-Unsubscribe-Post': 'List-Unsubscribe=One-Click',
},
};
}

/** 訂閱啟用確認信（PUT /me 首次轉為 active 時寄 1 封）。 */
export function buildWelcomeEmail({ subscription, siteOrigin = SITE_ORIGIN_DEFAULT, apiOrigin = API_ORIGIN_DEFAULT}) {
const locale = subscription.locale === 'en'? 'en': 'zh-Hant';
const { t, manageUrl, unsubUrl} = emailFooter({
locale, siteOrigin, apiOrigin, unsubscribeToken: subscription.unsubscribe_token,
});
const subject = t.welcomeSubject;
const html = `<p>${t.greeting}</p><p>${t.welcomeBody}</p><p>${t.disclaimer}</p>
<p><a href="${manageUrl}">${t.manage}</a> · <a href="${unsubUrl}">${t.unsubscribe}</a></p>
<p style="color:#888;font-size:12px;">${t.footer}</p>`;
const text = `${t.greeting}\n\n${t.welcomeBody}\n\n${t.disclaimer}\n\n${t.manage}: ${manageUrl}\n${t.unsubscribe}: ${unsubUrl}\n\n${t.footer}`;
return {
subject,
html,
text,
headers: {
'List-Unsubscribe': `<${unsubUrl}>`,
'List-Unsubscribe-Post': 'List-Unsubscribe=One-Click',
},
};
}

/** 系統告警信（寄至 mba@vestential.com）：抓取失敗／筆數不足／額度告警／超量降級。 */
export function buildAlertEmail({ title, body, locale = 'zh-Hant'}) {
const t = I18N[locale] || I18N['zh-Hant'];
return {
subject: t.alertSubject(title),
html: `<p>${escapeHtml(body)}</p><p style="color:#888;font-size:12px;">${t.footer}</p>`,
text: body,
headers: {},
};
}

/** 僅允許相對路徑 returnTo（防 open redirect）：必須以單一 / 開頭且不為 // 開頭。 */
export function isSafeReturnTo(returnTo) {
return typeof returnTo === 'string'
&& returnTo.startsWith('/')
&&!returnTo.startsWith('//')
&&!returnTo.includes('\\');
}

/**
 * URL 協議白名單：只有 http:// 或 https:// 的連結才可放進 <a href> 或信件文字。
 * 其餘協議（javascript:、data: 等）一律視為不安全、不輸出連結。
 */
export function isSafeHttpUrl(url) {
return typeof url === 'string' && /^https?:\/\//i.test(url.trim());
}

/** PKCE S256 code_challenge = BASE64URL(SHA-256(code_verifier))。 */
export async function pkceChallenge(verifier) {
const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
return b64urlEncode(new Uint8Array(digest));
}
