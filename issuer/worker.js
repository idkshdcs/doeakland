const encoder = new TextEncoder();
const decoder = new TextDecoder();

const PRODUCTS = {
  doeakland: "https://github.com/idkshdcs/doeakland",
  ziplang: "https://github.com/idkshdcs/ziplang",
};
const TOKEN_DAYS = 30;
const MAX_REQUEST_BYTES = 16 * 1024;
const RATE_LIMIT_RETRY_AFTER = "60";

function json(data, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
      ...extraHeaders,
    },
  });
}
function bytesToBase64(bytes) {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}
function base64ToBytes(value) {
  const binary = atob(value);
  return Uint8Array.from(binary, (char) => char.charCodeAt(0));
}
function base64UrlEncode(bytes) {
  return bytesToBase64(bytes).replace(/=/g, "").replaceAll("+", "-").replaceAll("/", "_");
}
function base64UrlDecode(value) {
  const normalized = value.replace(/-/g, "+").replace(/_/g, "/");
  return base64ToBytes(normalized + "=".repeat((4 - normalized.length % 4) % 4));
}
function safeEqual(left, right) {
  const a = encoder.encode(left);
  const b = encoder.encode(right);
  if (a.length !== b.length) return false;
  let difference = 0;
  for (let index = 0; index < a.length; index += 1) difference |= a[index] ^ b[index];
  return difference === 0;
}
async function sha256Hex(value) {
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", encoder.encode(value)));
  return [...digest].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}
async function signingKey(env) {
  if (!env.DOEAKLAND_ISSUER_PRIVATE_KEY) throw new Error("Issuer signing key is not configured");
  return crypto.subtle.importKey(
    "pkcs8",
    base64ToBytes(env.DOEAKLAND_ISSUER_PRIVATE_KEY),
    { name: "Ed25519" },
    false,
    ["sign"],
  );
}
async function verificationKey(env) {
  if (!env.DOEAKLAND_ISSUER_PUBLIC_KEY) throw new Error("Issuer public key is not configured");
  const raw = base64ToBytes(env.DOEAKLAND_ISSUER_PUBLIC_KEY);
  if (raw.length !== 32) throw new Error("Issuer public key must be a 32-byte Ed25519 public key");
  return crypto.subtle.importKey("raw", raw, { name: "Ed25519" }, false, ["verify"]);
}
function clientIp(request) {
  // Cloudflare sets this at its edge. Do not trust arbitrary X-Forwarded-For headers.
  return (request.headers.get("CF-Connecting-IP") || "").trim();
}
async function enforceRateLimit(request, env, bindingName, scope, identity = clientIp(request)) {
  if (!identity) return json({ detail: "Unable to determine rate-limit identity" }, 400);
  const limiter = env[bindingName];
  // Fail closed: a deployment missing its limiter must not silently expose an unlimited issuer.
  if (!limiter || typeof limiter.limit !== "function") {
    return json({ detail: "Issuer rate limiter is not configured" }, 503);
  }
  try {
    const result = await limiter.limit({ key: scope + ":" + identity });
    if (!result?.success) {
      return json(
        { detail: "Rate limit exceeded; retry later" },
        429,
        { "retry-after": RATE_LIMIT_RETRY_AFTER },
      );
    }
  } catch {
    // Fail closed when the edge limiter is unavailable.
    return json({ detail: "Issuer rate limiter is temporarily unavailable" }, 503);
  }
  return null;
}
function canonicalRepository(value, product) {
  try {
    const parsed = new URL(value);
    const path = parsed.pathname.endsWith("/") ? parsed.pathname.slice(0, -1) : parsed.pathname;
    const canonical = parsed.origin + path;
    return parsed.protocol === "https:" && !parsed.search && !parsed.hash &&
      !parsed.username && !parsed.password && canonical.toLowerCase() === PRODUCTS[product].toLowerCase();
  } catch {
    return false;
  }
}
async function parseJson(request) {
  const contentType = (request.headers.get("content-type") || "").split(";", 1)[0].trim().toLowerCase();
  if (contentType !== "application/json") {
    return { ok: false, status: 415, detail: "Content-Type must be application/json" };
  }

  const declaredLength = request.headers.get("content-length");
  if (declaredLength !== null) {
    if (!/^\d+$/.test(declaredLength)) {
      return { ok: false, status: 400, detail: "Invalid Content-Length" };
    }
    if (Number(declaredLength) > MAX_REQUEST_BYTES) {
      return { ok: false, status: 413, detail: "Request body exceeds the 16 KiB limit" };
    }
  }
  if (!request.body) return { ok: false, status: 400, detail: "Request body is required" };

  const reader = request.body.getReader();
  const chunks = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > MAX_REQUEST_BYTES) {
        await reader.cancel();
        return { ok: false, status: 413, detail: "Request body exceeds the 16 KiB limit" };
      }
      chunks.push(value);
    }
  } catch {
    return { ok: false, status: 400, detail: "Unable to read request body" };
  } finally {
    reader.releaseLock();
  }

  const bytes = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  try {
    return { ok: true, value: JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes)) };
  } catch {
    return { ok: false, status: 400, detail: "Request body must contain valid UTF-8 JSON" };
  }
}
async function issue(body, request, env) {
  const suppliedAdmin = request.headers.get("X-Issuer-Admin") || "";
  const expectedAdmin = env.DOEAKLAND_ISSUER_ADMIN_TOKEN || "";
  if (!expectedAdmin) return json({ detail: "Issuer admin credential is not configured" }, 503);
  if (!safeEqual(suppliedAdmin, expectedAdmin)) return json({ detail: "Admin authorization required" }, 401);

  if (!body || !Object.hasOwn(PRODUCTS, body.product) ||
      typeof body.repository_url !== "string" ||
      typeof body.installation_id !== "string" ||
      body.installation_id.length < 8 || body.installation_id.length > 256) {
    return json({ detail: "Invalid issue request" }, 400);
  }
  const product = body.product;
  if (!canonicalRepository(body.repository_url, product)) {
    return json({ detail: `Repository URL does not match product scope (${PRODUCTS[product]})` }, 400);
  }
  const ip = clientIp(request);
  if (!ip) return json({ detail: "Unable to determine client public IP" }, 400);

  const installationLimit = await enforceRateLimit(
    request, env, "ISSUE_INSTALLATION_LIMITER", "issue-install:" + product, body.installation_id,
  );
  if (installationLimit) return installationLimit;

  const now = Math.floor(Date.now() / 1000);
  const expires = now + TOKEN_DAYS * 86400;
  const jti = crypto.randomUUID();
  const claims = {
    v: 1, jti, product, repo_url: PRODUCTS[product],
    installation_id: body.installation_id, ip, iat: now, exp: expires,
  };
  const payload = encoder.encode(JSON.stringify(claims));
  const privateKey = await signingKey(env);
  const signature = new Uint8Array(await crypto.subtle.sign({ name: "Ed25519" }, privateKey, payload));
  const pairMatches = await crypto.subtle.verify({ name: "Ed25519" }, await verificationKey(env), signature, payload);
  if (!pairMatches) return json({ detail: "Issuer signing and verification keys do not match" }, 503);
  const token = base64UrlEncode(payload) + "." + base64UrlEncode(signature);
  const tokenHash = await sha256Hex(token);

  await env.DB.batch([
    env.DB.prepare("UPDATE licenses SET revoked = 1 WHERE product = ? AND installation_id = ? AND revoked = 0")
      .bind(product, body.installation_id),
    env.DB.prepare("INSERT INTO licenses (jti, product, installation_id, token_hash, issued_at, expires_at, revoked) VALUES (?, ?, ?, ?, ?, ?, 0)")
      .bind(jti, product, body.installation_id, tokenHash, now, expires),
  ]);

  return json({
    token, product, expires_at: expires, bound_ip: ip,
    repository_url: PRODUCTS[product], public_key: env.DOEAKLAND_ISSUER_PUBLIC_KEY,
  });
}
async function verify(body, request, env) {
  if (!body || typeof body.token !== "string" || body.token.length > 8192 ||
      !Object.hasOwn(PRODUCTS, body.product) || typeof body.installation_id !== "string") {
    return json({ detail: "Invalid verification request" }, 400);
  }
  const parts = body.token.split(".");
  if (parts.length !== 2) return json({ detail: "Invalid signed key" }, 401);

  let payloadBytes;
  let claims;
  try {
    payloadBytes = base64UrlDecode(parts[0]);
    const signature = base64UrlDecode(parts[1]);
    claims = JSON.parse(decoder.decode(payloadBytes));
    const validSignature = await crypto.subtle.verify(
      { name: "Ed25519" }, await verificationKey(env), signature, payloadBytes,
    );
    if (!validSignature || !claims || typeof claims !== "object" || Array.isArray(claims)) {
      return json({ detail: "Invalid signed key" }, 401);
    }
  } catch {
    return json({ detail: "Invalid signed key" }, 401);
  }

  const now = Math.floor(Date.now() / 1000);
  if (claims.product !== body.product) return json({ detail: "Key is scoped to a different product" }, 403);
  if (claims.installation_id !== body.installation_id) return json({ detail: "Key is bound to another installation" }, 403);
  if (claims.ip !== clientIp(request)) return json({ detail: "Public IP changed; explicit recovery is required" }, 403);
  if (!Number.isSafeInteger(claims.exp) || claims.exp <= now) return json({ detail: "Key expired" }, 403);
  if (claims.repo_url !== PRODUCTS[body.product] || typeof claims.jti !== "string") {
    return json({ detail: "Invalid product claims" }, 403);
  }

  const digest = await sha256Hex(body.token);
  const row = await env.DB.prepare(
    "SELECT token_hash, revoked, expires_at FROM licenses WHERE jti = ? LIMIT 1",
  ).bind(claims.jti).first();
  if (!row || row.revoked !== 0 || !safeEqual(row.token_hash, digest) || row.expires_at <= now) {
    return json({ detail: "Key is unknown, revoked, or expired" }, 403);
  }
  return json({ valid: true, product: claims.product, expires_at: claims.exp, server_time: now, ip: claims.ip });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/health") {
      return json({ service: "product-key-issuer", status: "ok", products: Object.keys(PRODUCTS) });
    }
    if (request.method === "GET" && url.pathname === "/api/keys/public-key") {
      const limited = await enforceRateLimit(request, env, "VERIFY_RATE_LIMITER", "public-key-ip");
      if (limited) return limited;
      if (!env.DOEAKLAND_ISSUER_PUBLIC_KEY) return json({ detail: "Issuer public key is not configured" }, 503);
      return json({ algorithm: "Ed25519", public_key: env.DOEAKLAND_ISSUER_PUBLIC_KEY });
    }
    if (request.method === "POST" &&
        (url.pathname === "/api/keys/issue" || url.pathname === "/api/keys/reset")) {
      const limited = await enforceRateLimit(request, env, "ISSUE_RATE_LIMITER", "issue-ip");
      if (limited) return limited;
      const parsed = await parseJson(request);
      if (!parsed.ok) return json({ detail: parsed.detail }, parsed.status);
      return issue(parsed.value, request, env);
    }
    if (request.method === "POST" && url.pathname === "/api/keys/verify") {
      const limited = await enforceRateLimit(request, env, "VERIFY_RATE_LIMITER", "verify-ip");
      if (limited) return limited;
      const parsed = await parseJson(request);
      if (!parsed.ok) return json({ detail: parsed.detail }, parsed.status);
      return verify(parsed.value, request, env);
    }
    return json({ detail: "Not found" }, 404);
  },
};
