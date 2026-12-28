# ZyraXis BYOK — Bring Your Own Model API Key

## Decision

BYOK is designed as a premium ZyraXis feature. The first supported provider is OpenRouter, which matches the current text-generation routing already used by ZyraXis. The implementation is **disabled by default** behind the server-side `BYOK_ENABLED=false` flag. Do not enable it until the provider's current terms, minimum-age requirements, payment rules and the product's user-eligibility process have been reviewed. Never bypass an age or identity requirement.

A user supplies their own OpenRouter API key and selects a model available to that key. ZyraXis then sends supported text requests through that user's OpenRouter account.

Direct OpenAI, Anthropic and Google API keys are not part of the first implementation. Their authentication, request formats, usage reporting and model identifiers differ and need dedicated adapters. Do not claim that an OpenRouter key is interchangeable with a direct provider key.

## V1 supported scope

- Premium-only key management.
- One active OpenRouter key per ZyraXis user.
- User-selected OpenRouter model identifier.
- Chat, roleplay, coding and web-search text requests.
- Replace and revoke key.
- Clear UI state showing whether a key is configured, without revealing the saved secret.
- Existing ZyraXis permissions, abuse controls and usage tracking remain active.

Not supported initially:
- Image generation BYOK.
- Video generation BYOK.
- Direct provider keys.
- Multiple simultaneous provider profiles.
- Automatic key discovery or importing keys from other apps.

## Request routing

1. Telegram or Mini App request resolves to a server-authenticated Telegram user.
2. Backend loads the user's current tier from the database.
3. If the user is not premium, BYOK configuration is unavailable and any stale BYOK record is ignored.
4. If premium and a valid active key exists, decrypt it in the backend and create a per-request OpenRouter client using the selected model.
5. Do not use ZyraXis's platform fallback chain for a BYOK request.
6. If the user's key is invalid, out of credits or rate-limited, return a clear BYOK error. Do not silently retry with the platform key.
7. If no BYOK key is configured, use the existing platform provider configuration.

## Secret handling

- Store only authenticated ciphertext in the database.
- Use a dedicated encryption key from a server-side environment secret.
- Use an authenticated encryption construction such as Fernet or AES-GCM through a maintained cryptography library.
- Keep encryption and session-signing secrets separate.
- Never return the original key from an API.
- Never log the key, ciphertext, authorization header or provider error body if it may echo credentials.
- Never send the key to the model or include it in conversation history.
- Do not store it in localStorage, sessionStorage, URL parameters or frontend source.
- Deleting/replacing the database record revokes ZyraXis's use of the old key. Users should also be told they can revoke it in their OpenRouter account.

## Premium eligibility

The backend checks the live user tier on every key management and routing operation. The frontend's display of a premium badge is cosmetic and is never an authorization signal.

If a user's tier expires or changes to free, their saved key remains encrypted but is inactive. If they later regain an eligible tier, the key can be reactivated unless they deleted it. This behavior must be shown clearly in settings.

## Costs and limits

BYOK means provider charges are billed by the provider to the user's provider account, not to ZyraXis. ZyraXis must still enforce its own feature permissions, rate limits, safety rules and request-size limits. Track BYOK requests separately for analytics and abuse prevention.

Do not promise unlimited use: the provider can impose its own quotas, account limits and model availability constraints.

## Setup UI

Settings should show:
- BYOK status: Not configured / Active / Temporarily inactive (plan) / Error.
- Provider: OpenRouter.
- Model identifier.
- Add or replace key form.
- Remove key action.
- A brief explanation that provider usage is billed by OpenRouter directly.

After saving, clear the key input immediately and never prefill it from stored data.

## Deployment requirements

A dedicated encryption secret must be configured on the backend before BYOK can be enabled. `BYOK_ENABLED` must remain `false` until eligibility and provider terms have been reviewed; setting it to `true` is an operator-controlled release gate, not a user-facing setting. The feature must fail closed when that secret is absent. Do not use the bot token, database URL, session secret or a checked-in value as the encryption key.

Generate a Fernet key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and store it only as a backend environment secret. The encryption secret must be backed up securely. Losing it makes existing encrypted keys unrecoverable; rotating it requires a planned re-encryption process.

## Acceptance tests

- Free users cannot add, update or use BYOK keys.
- A client cannot forge premium eligibility.
- A key is encrypted before database persistence.
- API responses never include the plaintext key or ciphertext.
- Logs and audit events never contain key material.
- Replacing a key makes the old key unusable.
- Deleting a key makes BYOK routing stop immediately.
- A BYOK provider failure never silently uses the platform key.
- A missing encryption secret disables BYOK rather than storing plaintext.
- Requests without BYOK continue using the existing platform configuration.
- Image/video generation do not claim BYOK support until separately implemented and tested.
