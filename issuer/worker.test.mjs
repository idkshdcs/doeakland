import test from "node:test";
import assert from "node:assert/strict";
import { webcrypto } from "node:crypto";

globalThis.crypto ??= webcrypto;

import worker from "./worker.js";

class MemoryD1 {
  constructor() { this.rows = new Map(); }
  prepare(sql) {
    return {
      bind: (...values) => ({
        first: async () => {
          if (sql.includes("SELECT token_hash")) {
            const row = this.rows.get(values[0]);
            return row ? { token_hash: row.token_hash, revoked: row.revoked, expires_at: row.expires_at } : null;
          }
          return null;
        },
        run: async () => {
          if (sql.startsWith("UPDATE licenses")) {
            for (const row of this.rows.values()) {
              if (row.product === values[0] && row.installation_id === values[1] && row.revoked === 0) row.revoked = 1;
            }
          } else if (sql.startsWith("INSERT INTO licenses")) {
            this.rows.set(values[0], {
              jti: values[0], product: values[1], installation_id: values[2],
              token_hash: values[3], issued_at: values[4], expires_at: values[5], revoked: 0,
            });
          }
          return { success: true };
        },
      }),
    };
  }
  async batch(statements) {
    const results = [];
    for (const statement of statements) results.push(await statement.run());
    return results;
  }
}

function memoryRateLimiter(limit) {
  const counts = new Map();
  return {
    async limit({ key }) {
      const count = (counts.get(key) || 0) + 1;
      counts.set(key, count);
      return { success: count <= limit };
    },
  };
}

async function fixture() {
  const pair = await crypto.subtle.generateKey({ name: "Ed25519" }, true, ["sign", "verify"]);
  const privateKey = new Uint8Array(await crypto.subtle.exportKey("pkcs8", pair.privateKey));
  const publicKey = new Uint8Array(await crypto.subtle.exportKey("raw", pair.publicKey));
  return {
    DB: new MemoryD1(),
    DOEAKLAND_ISSUER_PRIVATE_KEY: Buffer.from(privateKey).toString("base64"),
    DOEAKLAND_ISSUER_PUBLIC_KEY: Buffer.from(publicKey).toString("base64"),
    DOEAKLAND_ISSUER_ADMIN_TOKEN: "test-only-admin-secret",
    ISSUE_RATE_LIMITER: memoryRateLimiter(5),
    ISSUE_INSTALLATION_LIMITER: memoryRateLimiter(3),
    VERIFY_RATE_LIMITER: memoryRateLimiter(30),
  };
}
function request(path, method = "GET", body, ip = "203.0.113.10", admin) {
  const headers = { "CF-Connecting-IP": ip };
  if (body !== undefined) headers["content-type"] = "application/json";
  if (admin) headers["X-Issuer-Admin"] = admin;
  return new Request("https://issuer.test" + path, {
    method, headers, ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
}

test("issue, verify, reset revocation, and IP binding", async () => {
  const env = await fixture();
  const issueBody = {
    product: "doeakland",
    repository_url: "https://github.com/idkshdcs/doeakland",
    installation_id: "test-installation-0001",
  };
  const issued = await worker.fetch(request("/api/keys/issue", "POST", issueBody, undefined, "test-only-admin-secret"), env);
  assert.equal(issued.status, 200);
  const first = await issued.json();

  const verifyBody = { token: first.token, product: "doeakland", installation_id: issueBody.installation_id };
  const valid = await worker.fetch(request("/api/keys/verify", "POST", verifyBody), env);
  assert.equal(valid.status, 200);
  assert.equal((await valid.json()).valid, true);

  const wrongIp = await worker.fetch(request("/api/keys/verify", "POST", verifyBody, "203.0.113.11"), env);
  assert.equal(wrongIp.status, 403);

  const reset = await worker.fetch(request("/api/keys/reset", "POST", issueBody, undefined, "test-only-admin-secret"), env);
  assert.equal(reset.status, 200);
  const second = await reset.json();

  const revoked = await worker.fetch(request("/api/keys/verify", "POST", verifyBody), env);
  assert.equal(revoked.status, 403);
  const validAgain = await worker.fetch(request("/api/keys/verify", "POST", {
    token: second.token, product: "doeakland", installation_id: issueBody.installation_id,
  }), env);
  assert.equal(validAgain.status, 200);
});

test("rejects wrong product scope and missing admin secret", async () => {
  const env = await fixture();
  const body = {
    product: "ziplang",
    repository_url: "https://github.com/idkshdcs/ziplang",
    installation_id: "test-installation-0002",
  };
  const noAdmin = await worker.fetch(request("/api/keys/issue", "POST", body), env);
  assert.equal(noAdmin.status, 401);
  const issued = await worker.fetch(request("/api/keys/issue", "POST", body, undefined, "test-only-admin-secret"), env);
  const token = (await issued.json()).token;
  const wrongProduct = await worker.fetch(request("/api/keys/verify", "POST", {
    token, product: "doeakland", installation_id: body.installation_id,
  }), env);
  assert.equal(wrongProduct.status, 403);
});

test("serves health and rate-limits public Ed25519 key retrieval per IP", async () => {
  const env = await fixture();
  env.VERIFY_RATE_LIMITER = memoryRateLimiter(1);
  const health = await worker.fetch(request("/health"), env);
  assert.equal(health.status, 200);

  const publicKey = await worker.fetch(request("/api/keys/public-key"), env);
  assert.equal(publicKey.status, 200);
  assert.equal((await publicKey.json()).public_key, env.DOEAKLAND_ISSUER_PUBLIC_KEY);

  const blocked = await worker.fetch(request("/api/keys/public-key"), env);
  assert.equal(blocked.status, 429);
  assert.equal(blocked.headers.get("retry-after"), "60");

  const otherIp = await worker.fetch(request("/api/keys/public-key", "GET", undefined, "203.0.113.11"), env);
  assert.equal(otherIp.status, 200);
});

test("rate-limits issue attempts per IP before authentication", async () => {
  const env = await fixture();
  env.ISSUE_RATE_LIMITER = memoryRateLimiter(1);
  const body = {
    product: "ziplang",
    repository_url: "https://github.com/idkshdcs/ziplang",
    installation_id: "test-installation-0003",
  };

  const first = await worker.fetch(request("/api/keys/issue", "POST", body), env);
  assert.equal(first.status, 401);

  const blocked = await worker.fetch(request("/api/keys/issue", "POST", body), env);
  assert.equal(blocked.status, 429);
  assert.equal(blocked.headers.get("retry-after"), "60");

  const otherIp = await worker.fetch(request("/api/keys/issue", "POST", body, "203.0.113.12"), env);
  assert.equal(otherIp.status, 401);
});

test("rate-limits issuance per product and installation across different IPs", async () => {
  const env = await fixture();
  env.ISSUE_INSTALLATION_LIMITER = memoryRateLimiter(1);
  const body = {
    product: "ziplang",
    repository_url: "https://github.com/idkshdcs/ziplang",
    installation_id: "test-installation-0004",
  };

  const first = await worker.fetch(request("/api/keys/issue", "POST", body, "203.0.113.20", "test-only-admin-secret"), env);
  assert.equal(first.status, 200);

  const blocked = await worker.fetch(request("/api/keys/reset", "POST", body, "203.0.113.21", "test-only-admin-secret"), env);
  assert.equal(blocked.status, 429);
});

test("rejects oversized and non-JSON request bodies before parsing", async () => {
  const env = await fixture();
  const oversized = new Request("https://issuer.test/api/keys/verify", {
    method: "POST",
    headers: { "CF-Connecting-IP": "203.0.113.30", "content-type": "application/json" },
    body: JSON.stringify({ token: "x".repeat(17 * 1024), product: "ziplang", installation_id: "test-installation" }),
  });
  const tooLarge = await worker.fetch(oversized, env);
  assert.equal(tooLarge.status, 413);

  const wrongType = new Request("https://issuer.test/api/keys/verify", {
    method: "POST",
    headers: { "CF-Connecting-IP": "203.0.113.30", "content-type": "text/plain" },
    body: "{}",
  });
  const unsupported = await worker.fetch(wrongType, env);
  assert.equal(unsupported.status, 415);
});

test("fails closed when a rate-limit binding is missing", async () => {
  const env = await fixture();
  delete env.VERIFY_RATE_LIMITER;
  const response = await worker.fetch(request("/api/keys/public-key"), env);
  assert.equal(response.status, 503);
});
