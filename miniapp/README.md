# ZyraXis Mini App

A separate mobile-first Telegram Mini App frontend. Deploy this directory as its own Vercel project with Root Directory set to miniapp. Do not change the existing root vercel.json; it belongs to the Python Telegram webhook.

## Current state

- Purple-on-dark ZyraXis visual identity.
- Telegram Web App SDK bootstrapping.
- Home screen, quick-access cards and bottom navigation.
- Placeholder views for chat, usage, plans, features and profile.
- No quota values, subscription prices, user IDs or secrets are hardcoded.
- This is a UI scaffold, not a connected production app. Chat and account actions are placeholders.

## Required integration

1. Add a backend endpoint that validates Telegram initData using the bot token on the server. Never trust a Telegram ID supplied by browser JavaScript.
2. Issue a short-lived Mini App session after validation.
3. Add authenticated endpoints for profile, conversations, usage, plans and chat messages.
4. Read quotas from the existing feature_limits table. The frontend must display backend values rather than defining its own.
5. Reuse the existing orchestrator and billing services.
6. Configure the Telegram bot menu button to launch this Mini App. Keep the feature reply keyboard separate.

## Deploy

Create a separate Vercel project connected to this repository and set Root Directory to miniapp. Keep the existing webhook Vercel project on its current Python configuration.