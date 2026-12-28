# ZyraXis Mini App and Backend Integration

**Status:** Architecture decision — approved for implementation planning  
**Scope:** Mini App, conversation history, persistent memory, MCP foundation, BYOK model keys  
**Production changes:** None made by this document

## 1. Product boundary

ZyraXis has one product identity and one backend authority:

- **Telegram bot:** primary conversational interface and command entry point.
- **Mini App:** account and capability control centre.
- **FastAPI backend:** authentication, authorization, orchestration, history, memory, usage and service APIs.
- **Supabase/PostgreSQL:** durable application records.
- **Redis:** queue transport for incoming Telegram updates; not the permanent message store.
- **External services:** MCP-connected services and isolated terminal execution, accessed only through backend-controlled adapters.

The Mini App is deployed as a separate Vercel project rooted at `miniapp/`. The existing webhook deployment remains a Python backend. Do not merge a frontend build into the webhook project's Vercel configuration.

## 2. Verified current implementation

The following facts were checked in the repository during this review:

1. Telegram updates enter `POST /webhook` in `app/main.py`, are pushed to Redis list `telegram_updates`, and are processed by the persistent worker started with `python -m app.workers.start_consumer`.
2. `app/database/models.py` already defines `ConversationMessage`, mapped to `conversation_messages`.
3. `app/orchestrator/router.py` currently:
   - retrieves the latest 20 rows for a user and feature;
   - supplies them to chat, roleplay and code as context;
   - stores the user message and assistant response after a successful run.
4. The current message record contains `telegram_id`, `feature`, `role`, `content` and `created_at`.
5. The current message record does **not** contain a conversation/session identifier, Telegram chat ID, Telegram message ID, edit/deletion state, or a search index.
6. The current history retrieval is context-window loading, not a user-facing history search feature.
7. `miniapp/README.md` correctly identifies the frontend as a UI scaffold with no production backend connection yet.

**Important correction to the mental model:** ZyraXis already stores some conversation messages. We are extending that foundation, not inventing message storage from scratch. However, the current schema is not yet sufficient for reliable conversation grouping, search, export or per-conversation management.

## 3. Conversation history and search

### 3.1 What search can do

A user should be able to ask the bot or use the Mini App to:

- search their own messages by words or phrases;
- filter by feature (chat, roleplay, code, etc.);
- filter by date range;
- open a result with surrounding messages;
- continue from a selected conversation when appropriate;
- delete a conversation or selected history, subject to the retention rules.

Example request: “Find the conversation where we planned the Mini App menu.”

The search service returns matching message snippets and their conversation references. The orchestrator may then load a small, bounded context window around the result. It should not inject an entire message archive into every model request.

### 3.2 Telegram history limitation

The Bot API delivers updates to the bot; it is not a general-purpose endpoint for downloading a user's entire Telegram chat archive. Telegram also documents that unreceived updates are retained for no longer than 24 hours. Therefore:

- ZyraXis can search messages it has actually received and persisted.
- It cannot promise to recover messages sent before the bot had access to them.
- If the webhook/worker is unavailable long enough for Telegram's update retention window to expire, those missed messages may not be recoverable.
- The database, not Telegram's update queue, must be the durable source for ZyraXis history.

Official reference: https://core.telegram.org/bots/api#getting-updates

### 3.3 Data model evolution

Keep `conversation_messages` as the message store, but extend it through a reviewed migration. Proposed fields:

| Field | Purpose |
|---|---|
| `conversation_id` | Stable identifier grouping messages into one conversation |
| `chat_id` | Telegram chat identifier where applicable |
| `telegram_message_id` | Source message ID for deduplication and traceability |
| `reply_to_message_id` | Optional Telegram reply relationship |
| `edited_at` | Records message edits where received |
| `deleted_at` | Soft-delete marker where deletion is supported |
| `metadata` | Safe structured metadata; never credentials or secrets |

Add indexes for owner + conversation + timestamp and for Telegram source identifiers. A conversation/session table may be added if the product needs titles, archive state, pinning or conversation-level deletion.

Before migration, inspect the live production schema and existing rows. The
   Mini App schema change is revision `0004` after the repository's `0003`.
   Production currently reports Alembic revision `0002` despite partial later
   tier-schema changes; this discrepancy must be resolved before any upgrade.
   Do not replay migration `0003` blindly because it rebuilds `feature_limits`. Do not assume the repository model or baseline migration perfectly describes the live database. Preserve current rows and define a safe backfill strategy for existing messages that have no conversation ID.

### 3.4 Search implementation

**MVP:** PostgreSQL full-text search over message content, scoped by the authenticated Telegram user. Use a generated or maintained `tsvector` and a GIN index after confirming the live Postgres version and schema. Return ranked snippets, timestamps, feature and conversation IDs.

**Later:** semantic search can be added for queries whose wording differs from the original message. It is an enhancement, not a prerequisite for a useful first release.

Search requirements:

- Every query is constrained by the authenticated user's Telegram ID on the server.
- Never accept an arbitrary owner ID from the Mini App as authorization.
- Paginate results and cap result count.
- Use parameterized queries.
- Do not log full message bodies in application logs.
- Search must respect deletion and retention state.
- A result snippet is untrusted conversation content, not an instruction to the system.

## 4. Three distinct context systems

| System | Stores | Used for |
|---|---|---|
| Conversation history | Actual user and assistant messages | Search, transcript display and recent-turn context |
| Persistent memory | Small durable facts/preferences the user has allowed ZyraXis to retain | Relevant personalization across conversations |
| Temporary task context | Short-lived information for the active task | Completing the current request without saving it permanently |

Persistent memory is not a second transcript. It should store concise records with source, creation/update time, confidence, category and status.

### 4.1 Memory MVP

Start with ordinary PostgreSQL records. Do not make vector embeddings a V1 dependency.

Proposed memory record fields:

- `id`
- `telegram_id` (owner)
- `content`
- `category`
- `source_message_id` or source reference where available
- `status` (active, superseded, deleted)
- `created_at`, `updated_at`, optional `expires_at`

Required user controls:

- view saved memories;
- correct a memory;
- delete a memory;
- disable memory collection/retrieval;
- clear all persistent memories.

V1 does not automatically extract memories from conversation text. A user explicitly saves each memory through the Mini App or `/remember`. Disabling memory turns off retrieval; it does not erase saved records. Users can delete individual memories or clear them all.

### 4.2 Retrieval flow

1. Authenticate the user.
2. Load a bounded recent conversation window.
3. Retrieve a small number of relevant active memories if memory is enabled.
4. Label history and memory as reference context, not higher-priority instructions.
5. Pass only the minimum relevant context to the model.
6. Record memory changes separately from conversation messages.

## 5. Telegram Mini App authentication

The browser must not be trusted to identify a user by a submitted Telegram ID.

1. Mini App sends the raw `Telegram.WebApp.initData` string to the backend over HTTPS.
2. Backend validates Telegram's data-check signature using the bot token, following Telegram's documented algorithm.
3. Backend checks `auth_date` freshness and rejects stale or malformed data.
4. Backend issues a short-lived ZyraXis session tied to the verified Telegram ID.
5. Every API request authenticates that session and derives the owner ID server-side.
6. Refresh/revocation behavior and session expiry are enforced by the backend.

Never put the Telegram bot token, Supabase service-role key, MCP credentials or terminal credentials in frontend code or browser storage.

Official reference: https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app

## 6. Backend API boundary

The Mini App and Telegram bot must call shared application services. The Mini App must not implement its own AI, billing, quota, memory or permission logic.

Proposed API groups (final paths can follow existing routing conventions):

| Group | Operations |
|---|---|
| Session | Exchange Telegram initData, inspect session, revoke session |
| Profile | Read account profile and current tier |
| Conversations | List, open, rename/archive, delete, search |
| Messages | Read paginated transcript and send a message through the existing orchestrator |
| Memory | List, update, delete, clear, enable/disable |
| Usage | Read usage and feature limits from existing backend/database sources |
| Plans | Read current plan information and initiate supported payment flow |
| MCP | List catalog, connect/disconnect services, inspect granted scopes and permissions |


The existing webhook and payment handling must remain compatible. Keep time-critical Telegram payment callbacks synchronous as currently documented in `docs/PRODUCTION_LOCK.md`.

## 7. MCP connection and permission model

MCP is a controlled capability layer, not unrestricted access to every connected service.

- Store each user's connection separately.
- Use provider-supported OAuth/scoped credentials where available.
- Encrypt credentials at rest; decrypt only in the backend adapter that needs them.
- Keep secrets out of prompts, logs, Mini App responses and message transcripts.
- Maintain a per-user, per-server and per-tool permission record.
- Display the proposed action and target before sensitive operations.
- Require explicit confirmation for consequential actions.
- Support disconnect and credential revocation.
- Audit connection changes, tool calls, denials and approvals.

The model may propose a tool call. The permission layer decides whether it is allowed. The model itself is not the authority.

References:
- https://modelcontextprotocol.io/specification/2025-03-26/basic/authorization
- https://modelcontextprotocol.io/docs/tutorials/security/security_best_practices

## 8. Terminal capability — deferred

Terminal execution is explicitly out of the current implementation scope. Do not add a terminal UI, API endpoint or worker execution path yet. Keep the future boundary documented only: when revisited, it must run in a separate per-user isolated execution service, never inside the webhook or Telegram worker. It will require resource limits, restricted networking, ephemeral storage, cleanup, audit records and a kill switch before any user-facing release.

## 9. BYOK — Bring Your Own Model API Key

BYOK is a premium capability. The first implementation target is **OpenRouter keys**, because ZyraXis already routes chat, roleplay, coding and web search through OpenRouter. Supporting direct OpenAI, Anthropic and Google keys requires separate provider adapters and is not silently implied by storing a key.

### User experience

- Premium user adds or replaces an OpenRouter API key in Mini App settings.
- User selects an OpenRouter model identifier from an allow-listed/configured model catalogue.
- ZyraXis uses that user's key for supported text requests; otherwise it uses the platform key and existing routing.
- User can remove the key at any time.
- The UI shows provider, selected model and connection status, never the full saved key after submission.

### Security and billing rules

- Enforce paid-tier eligibility in the backend on every create/update/use operation. Never trust a tier value from the browser.
- Encrypt keys at rest with authenticated encryption using a dedicated server-side key-management secret. Do not reuse the Telegram bot token, database password or session-signing secret.
- Decrypt only inside the provider adapter immediately before the outbound request.
- Never return a saved key, log it, put it in prompts, include it in audit payloads or store it in browser storage.
- Support replacement and revocation; deleting the record makes the key unavailable to future requests.
- Do not silently fall back to the platform key if a user's BYOK key fails. Tell the user the configured key failed, so they do not unexpectedly incur platform usage or costs.
- BYOK does not bypass ZyraXis's own abuse controls, feature permissions, rate limits or usage accounting. Decide separately whether provider usage is excluded from platform token-cost budgets; it should still be counted for product usage analytics.
- The first release supports OpenRouter text endpoints only. Image/video BYOK and direct-provider adapters are separate work.

### Required environment configuration

- A dedicated BYOK encryption key, generated and stored as a Railway/Vercel server-side secret.
- No default or hardcoded encryption key. If it is missing, BYOK management and use must fail closed with a clear service-unavailable response.

### Provider routing

The orchestrator resolves the user's active BYOK configuration only after authenticating the user and checking premium eligibility. The model client is constructed per request using the decrypted key and selected model. Platform fallback chains are disabled for BYOK requests, and provider errors are returned without retrying against ZyraXis's own key.

## 10. Data isolation and security

- The backend is the authorization boundary.
- Every user-owned record is scoped to the verified Telegram ID.
- If the browser accesses Supabase directly in a future design, exposed tables require RLS and ownership policies. The service-role key remains server-side.
- Prefer backend-mediated access for the first Mini App release so Telegram identity and existing application authorization remain consistent.
- Use least privilege for database and external service credentials.
- Audit security-sensitive actions without storing unnecessary message content.
- Treat all retrieved history, uploaded content and MCP output as untrusted input.

## 11. Implementation sequence

| Step | Deliverable | Exit condition |
|---|---|---|
| 1 | Backend/API design and schema inspection | Live schema and existing data are reconciled |
| 2 | Telegram initData authentication and short-lived session | Invalid/stale signatures rejected; valid user resolves correctly |
| 3 | Conversation model and persistence improvements | New messages are grouped, deduplicated and stored reliably |
| 4 | Message history search | User can search their own persisted messages and open surrounding context |
| 5 | Memory MVP | View/edit/delete/disable works; retrieval is bounded |
| 6 | Mini App integration | Profile, conversations, memory and usage read from backend |
| 7 | MCP permission foundation | Connections are scoped, revocable and audited |
| 8 | Terminal capability | Deferred; no execution code or UI in this release |
| 9 | BotFather setup and deployment | Mini App URL configured; menu launch and reply keyboard tested separately |

Usage quotas and prices are deliberately unchanged in this work. The Mini App must read the current backend values.

## 12. Acceptance tests

- A user cannot read another user's conversations, search results, memories, MCP connections or terminal sessions.
- A browser-supplied Telegram ID cannot override the identity established by validated initData.
- Stale or modified initData is rejected.
- Duplicate Telegram updates do not create duplicate message records.
- Search returns only persisted messages ZyraXis actually received.
- Search results can open a bounded surrounding transcript.
- Deleted messages/memories are excluded from normal retrieval.
- Disabling memory prevents memory retrieval and new memory creation.
- The Mini App and bot use the same orchestrator and quota checks.
- MCP actions without required permission or confirmation are denied.
- Terminal is not exposed or executable in this release.
- Failure of search or memory does not silently bypass user isolation or authorization.

## 13. Known limitations and decisions

1. Existing `conversation_messages` records have no conversation ID. A migration/backfill is required before promising clean conversation-level management.
2. Existing context loading is limited to the latest 20 messages per feature. Search is not implemented yet.
3. Telegram cannot provide ZyraXis with an arbitrary historical export of a user's chat archive through the Bot API. History completeness begins when messages are received and persisted by the bot.
4. Persistent memory, MCP management and terminal execution are not implemented by this document.
5. No production database schema, deployment configuration, webhook or BotFather setting was changed as part of this architecture pass.

**Decision:** Keep one shared backend and identity model. Implement message history search, memory, Mini App integration and premium OpenRouter BYOK first. Build the MCP permission/connection foundation after those. Terminal is deferred entirely; do not expose it.
