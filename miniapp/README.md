# ZyraXis Mini App

A separate mobile-first Telegram Mini App frontend. Deploy this directory as its own Vercel project with Root Directory set to miniapp. Do not change the existing root vercel.json; it belongs to the Python Telegram webhook.

## Current state

- Purple-on-dark ZyraXis visual identity.
- Telegram Web App SDK bootstrapping.
- Home screen, quick-access cards and bottom navigation.
- Home, chat, history search, memory management, BYOK settings and MCP placeholder screens.
- Telegram initData is exchanged for a short-lived backend bearer session.
- API bearer token is held in memory only; provider keys are never persisted in browser storage.
- Usage and plans remain backend-driven placeholders; MCP remains disabled until its permission adapter is implemented.

## Required integration

1. Set `window.ZYRAXIS_API_BASE` in `config.js` to the actual FastAPI origin.
2. Configure `MINIAPP_SESSION_SECRET` and `MINIAPP_ALLOWED_ORIGINS` on the backend host.
3. Apply and verify migration `0002_history_memory_byok` after reviewing the live production schema.
4. Configure `BYOK_ENCRYPTION_KEY` on the backend host before enabling BYOK.
5. Read quotas and prices from the existing backend services; do not hardcode them here.
6. Configure the Telegram bot menu button to launch this Mini App after its HTTPS URL is deployed. Keep the feature reply keyboard separate.

## Deploy

Create a separate Vercel project connected to this repository and set Root Directory to miniapp. Keep the existing webhook Vercel project on its current Python configuration.