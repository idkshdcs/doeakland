# Issuer security controls

This document describes the controls implemented by the Cloudflare Worker issuer.

## Request limits

| Route | Identity | Limit |
| --- | --- | ---: |
| `POST /api/keys/issue` and `POST /api/keys/reset` | Cloudflare client IP | 5 requests / 60 seconds |
| Issue/reset combined | Product + installation ID | 3 requests / 60 seconds |
| `POST /api/keys/verify` | Cloudflare client IP | 30 requests / 60 seconds |
| `GET /api/keys/public-key` | Cloudflare client IP | 30 requests / 60 seconds |

Requests over a configured limit receive HTTP `429` and `Retry-After: 60`. Rate-limit identity uses Cloudflare's `CF-Connecting-IP`; arbitrary `X-Forwarded-For` input is not trusted.

The Worker fails closed with HTTP `503` if a required rate-limit binding is missing or unavailable. This prevents a misconfigured deployment from silently running without limits.

## Request body limits

- JSON endpoints accept only `Content-Type: application/json`.
- Request bodies are streamed and capped at 16 KiB before JSON parsing.
- Oversized requests receive HTTP `413`; unsupported content types receive HTTP `415`.

## Important limitation: edge limits are approximate

Cloudflare Workers Rate Limiting bindings count independently in each Cloudflare location and synchronize in the background. A burst can exceed the configured threshold, and traffic reaching different locations can use separate counters. These limits are an abuse throttle, not a strict global quota or a replacement for DDoS/WAF controls.

If issuance must have a mathematically strict global quota, move the installation/account counter to a single Durable Object (or another strongly consistent store) before treating the quota as an entitlement or billing boundary. The current implementation does not claim that guarantee.

## Deployment

The three `[[ratelimits]]` bindings in `wrangler.toml` must be present in the deployed Worker. Use Wrangler 4.36.0 or newer. After deploying, verify the Worker configuration and exercise the routes until a test client receives HTTP `429`. Local unit tests use an in-memory limiter and do not prove Cloudflare edge behavior.
