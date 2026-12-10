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

async function fixture() {
  const pair = await crypto.subtle.generateKey({ name: "Ed25519" }, true, ["sign", "verify"]);
  const privateKey = new Uint8Array(await crypto.subtle.exportKey("pkcs8", pair.privateKey));
  const publicKey = new Uint8Array(await crypto.subtle.exportKey("raw", pair.publicKey));
  return {
    DB: new MemoryD1(),
    DOEAKLAND_ISSUER_PRIVATE_KEY: Buffer.from(privateKey).toString("base64"),
    DOEAKLAND_ISSUER_PUBLIC_KEY: Buffer.from(publicKey).toString("base64"),
    DOEAKLAND_ISSUER_ADMIN_TOKEN: "test-only-admin-secret",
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

test("serves health and public Ed25519 key", async () => {
  const env = await fixture();
  const health = await worker.fetch(request("/health"), env);
  assert.equal(health.status, 200);
  const publicKey = await worker.fetch(request("/api/keys/public-key"), env);
  assert.equal(publicKey.status, 200);
  assert.equal((await publicKey.json()).public_key, env.DOEAKLAND_ISSUER_PUBLIC_KEY);
});
