---
title: "Proposal: PWA support for the production frontend"
---

**Status:** Proposal — not implemented. Written up for future reference, not queued as active work.

## Why

The prompt for this was noticing another app deliver itself as an installable PWA instead of being "constantly served from the website." The groundwork is already half in place: `frontend/public/site.webmanifest` and a full icon set (`favicon.ico`, `favicon.svg`, `apple-touch-icon.png`, `web-app-manifest-192x192.png`, `web-app-manifest-512x512.png`) already exist and are already linked from `index.html`. What's missing is a service worker — the piece that actually makes it installable/offline-capable rather than just having the right metadata.

## Proposed scope

**Installable app shell only.** Precache static assets (JS/CSS/icons/HTML) via [`vite-plugin-pwa`](https://vite-pwa-org.netlify.app/) so the app loads fast and the shell is available without a network round-trip. Explicitly **not** in scope: caching API responses so chapters/characters/lore work offline.

Reasoning: this is a server-backed CRUD app (FastAPI + SQLite) with no offline-sync story anywhere in the frontend today — no IndexedDB, no local data cache, nothing to reconcile. Caching story content client-side would just be a staleness trap (stale chapter text served instead of your latest edit) for no real benefit on an app that's always used on a live connection.

Config shape, if built:

- `registerType: "autoUpdate"` — silent updates, no reload-prompt UI. Right call for a single-user tool.
- `injectRegister: "auto"` — the plugin injects the SW registration into the built `index.html`; no manual bootstrap code in `src/js/main.ts`.
- `manifest: false` — a real manifest already exists and is already linked; don't generate a second, competing one.
- No `runtimeCaching` rules for `/api/v1/*` or `/uploads/*` — Workbox only intercepts what you tell it to, so omitting these keeps all data requests exactly as they are today (live network, no caching).

## The access-pattern problem

This is the part that actually determines whether this is worth doing.

Service workers require a "secure context" — HTTPS, or the literal hostname `localhost`/`127.0.0.1` (browsers carve out an explicit exception for that one hostname). This app is designed to stay on a home network, never a public deployment, so at first glance HTTPS looks unnecessary. But it's opened two different ways:

- **From the host machine itself**, via `localhost:8080` — gets the secure-context exception for free, service worker registers with zero TLS work.
- **From other devices on the LAN** (phone/tablet hitting the host's IP, e.g. `192.168.x.x:8080`) — this is **not** `localhost` to the browser, gets no exception. A service worker here will silently fail to register: no error, no install prompt, it just quietly isn't a PWA on those devices.

So "HTTPS in production" isn't really the question (there's no public deployment) — it's "HTTPS for a LAN-only home server," a smaller, different problem than the public-domain/certbot setup already documented in `docs/deployment/production.md`.

### LAN-HTTPS options considered

Two leading candidates, both genuinely on the table:

- **cfssl (self-hosted internal CA).** Cloudflare's own PKI toolkit (`cfssl`/`cfssljson`), run entirely locally: `cfssl gencert -initca` creates a root CA once, then `cfssl gencert -ca ... -profile=server` issues a server cert for the LAN hostname/IP(s) with the right SANs. Nothing ever leaves the LAN — no third-party account, no public domain, no external service dependency. Lower-level than mkcert (no automatic OS/browser trust-store integration), so the root CA still needs installing on every device that connects (host, phone, tablet) as a manual step, and renewal is self-managed rather than automatic. Fits naturally as a small piece of repo/infra tooling — a Compose service or script that (re)generates the CA and server cert — rather than a one-off manual command, with full control over validity periods and SAN lists.
- **Cloudflare Tunnel (`cloudflared`) + Cloudflare Access.** An outbound-only tunnel from the host to Cloudflare's edge, mapped to a hostname on a domain in the Cloudflare account (`cloudflared tunnel route dns <tunnel> codex.yourdomain.com`); Cloudflare terminates with a real, publicly-trusted cert automatically — **no per-device CA install at all**, which is the main advantage over cfssl/mkcert (works instantly on a new phone/tablet with zero setup on that device). The "public" concern is the real tradeoff — traffic round-trips through Cloudflare's edge rather than staying strictly LAN-local, so the hostname is reachable from the open internet in principle. Cloudflare Access (free tier) closes that: an email-OTP or SSO login gate in front of the tunnel means nothing loads without authenticating first, so it's not actually public despite being internet-routable. Also gets you access away from home for free, which none of the internal-CA options do. Requires owning a domain in Cloudflare and a running `cloudflared` daemon as an always-on dependency.

Other options considered, less favored:

- **mkcert** — the friendlier, higher-level cousin of the cfssl approach: generates a local root CA and auto-installs it into the OS/browser trust store on the machine it's run on. No public domain needed, less scriptable than cfssl, still a manual per-device trust step for phone/tablet. Doesn't solve away-from-home access.
- **Tailscale** — put all the devices on a private tailnet; can issue real Let's Encrypt certs per-device via `tailscale cert` and gives stable hostnames instead of raw LAN IPs. Solves the same "no per-device CA install" and "works away from home" problems as Cloudflare Tunnel, but requires installing the Tailscale client on every device rather than just gating a URL — more moving parts for a comparable outcome.
- **Self-signed cert per device** — simplest to set up, worst experience: manual security-warning click-through, and browsers are inconsistent about treating a manually-trusted self-signed cert as a secure context for service-worker purposes.

## Value assessment

On the host machine itself (true `localhost`), the value of doing this is mostly cosmetic — a standalone window with its own icon instead of a browser tab — since there's no real network latency for precaching to save. The meaningful win (actually offline-capable, faster on a spottier connection) is specifically on the LAN devices — and those are exactly the devices blocked on the HTTPS question above. That tension is the real "is this worth it" call, and it isn't resolved yet.

## Implementation sketch (if picked up)

- `frontend/package.json` — add `vite-plugin-pwa` as a devDependency.
- `frontend/vite.config.cjs` — register the plugin (see config shape above). Already ESM despite the `.cjs` extension, so this is a plain plugin-array addition.
- `frontend/public/site.webmanifest` — add `"start_url": "/"` and `"scope": "/"` (currently absent), and an `"any"` purpose alongside the existing `"maskable"` on both icon entries (maskable-only icons render oddly in install surfaces that don't crop for the safe zone, like the Windows taskbar/macOS dock).
- `frontend/index.html` — add `<meta name="theme-color" content="#1A1B26" />` next to the existing icon/manifest links, mirroring the manifest's `theme_color`/`background_color`.
- `frontend/docker/nginx.conf.template` — add cache-control headers: `public, max-age=31536000, immutable` for hashed assets under `/assets/` (safe forever, filename changes on content change), `no-cache` for `index.html` and the generated `sw.js` (forces a revalidation check every load so auto-update can detect new deployments).

## Open questions / follow-ups

- Pick a LAN-HTTPS approach — cfssl (fully internal, manual per-device trust) vs. Cloudflare Tunnel + Access (no per-device setup, works away from home, but routes through Cloudflare's edge and needs a domain + an always-on `cloudflared` process) — or decide the cosmetic-only benefit on `localhost` doesn't justify either, and shelve this entirely.
- If cfssl is chosen: decide where cert generation/renewal lives (a Compose service, a Makefile target, a standalone script) and how the root CA gets distributed to phone/tablet.
- If Cloudflare Tunnel is chosen: decide the Access policy (which emails/identity provider are allowed through) before exposing the tunnel hostname.
