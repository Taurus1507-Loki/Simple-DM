# Meta / Instagram integration

**Product:** Instagram API with Instagram Login (`graph.instagram.com`). Facebook Login is not used (ADR-001).
**Verified against Meta docs on 2026-12-06.** Facts marked † were not stated in the pages read and must be confirmed in the App Dashboard.

| Item | Value used in code |
|---|---|
| API version | `v27.0` (`META_API_VERSION`; "latest version is v27.0" per the reference pages) |
| Authorize | `https://www.instagram.com/oauth/authorize?client_id&redirect_uri&response_type=code&scope&state` |
| Scopes | `instagram_business_basic, instagram_business_manage_comments, instagram_business_manage_messages` (old `business_*` scopes were deprecated 27 Jan 2025) |
| Code exchange | `POST https://api.instagram.com/oauth/access_token` → `{data:[{access_token, user_id, permissions}]}`. Code valid 1h, single use. Strip a trailing `#_` |
| Long-lived token | `GET https://graph.instagram.com/access_token?grant_type=ig_exchange_token` → `expires_in` ≈ 60 days |
| Refresh | `GET https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token` (token ≥ 24h old and unexpired). Our job refreshes at 10 days before expiry |
| Private reply | `POST /{ig_user_id}/messages {"recipient":{"comment_id"}, "message":{"text"}}` → `{recipient_id, message_id}` |
| Public reply | `POST /{comment_id}/replies {"message"}` → `{id}` |
| Subscribe | `POST /{ig_user_id}/subscribed_apps?subscribed_fields=comments` |
| Webhook verify | `hub.mode=subscribe`, `hub.verify_token`, echo `hub.challenge` |
| Webhook signature | `X-Hub-Signature-256: sha256=<hex>` (HMAC-SHA256 of raw body with app secret; "HMAC" is implied by the docs, not stated) |
| Payload | `entry[].id` = IG account, `changes[].field="comments"`, `value: {id, text, from:{id, username}, media:{id, media_product_type}}`; `parent_id` † may be absent under Instagram Login |

## Messaging restrictions enforced in code
- One private reply per comment (Meta). We also default to one DM per commenter per post (`recipient_claims`).
- Private reply must be within **7 days** of the comment → `reply_window_expired` skip. Live comments only during the broadcast (not supported yet).
- No follow-up messages unless the user replies (24-hour window): we never send follow-ups.
- Rate limit: the "750 private replies/hour" figure in the blueprint was **not found** in the docs read †. We default to a conservative **300/hour per account** (`META_MAX_SENDS_PER_ACCOUNT_PER_HOUR`) and honour 429 / `Retry-After` / error codes 4, 17, 32, 613.
- API acceptance ≠ delivery or read; the UI says "sent", not "delivered".

## Access levels
- **Development mode:** only accounts with a role on the app (testers) can connect. This is where V0.2 testing happens. Do not add paying customers as testers to bypass review.
- **Production:** App Review for all three permissions, **Advanced Access** (the webhooks page says Advanced Access is required for `comments`, which contradicts a Standard Access note on the login page, so plan for Advanced), business verification, app in Live mode, and the media owner's account must be public.
- `caption` / `media_product_type` are documented as Facebook Login–only on the media reference †. The UI tolerates missing captions.
- `media_url` may be omitted for copyright-restricted Reels (changelog, 30 Jul 2026), so we fall back to `thumbnail_url`/`permalink`.

## Setup steps (your manual actions)
1. Convert your Instagram account to Professional (Creator/Business).
2. developers.facebook.com → Create app → add **Instagram** product → "API setup with Instagram login".
3. Add your Instagram account as an Instagram tester and accept the invite in the Instagram app.
4. Set the OAuth redirect URI: `https://<your-domain>/api/v1/accounts/oauth/callback` (for local dev use an HTTPS tunnel to the Next.js app, e.g. `cloudflared tunnel --url http://localhost:3000`, and set `PUBLIC_APP_URL` to the tunnel URL).
5. Webhooks: callback `https://<api-domain>/webhooks/meta`, verify token = `META_VERIFY_TOKEN`; subscribe to the `comments` field.
6. Put `META_APP_ID`, `META_APP_SECRET`, `META_VERIFY_TOKEN` into `backend/.env`, set `META_MODE=live`, restart.
7. Data deletion URL: `https://<api-domain>/webhooks/meta/data-deletion`; Deauthorize: `/webhooks/meta/deauthorize`; Privacy policy: `https://<app-domain>/privacy`.
8. Run the V0.2 test: from a second account, comment `LINK` on your test Reel → expect the DM in message requests, then the public reply. Record a screencast for App Review.

## What the mock does (and does not) prove
`FakeMetaClient` exercises our OAuth handling, storage, signature check, matching, state machine, retries and UI. It proves **nothing** about Meta's real behaviour, permissions, payload variations or rate limits.
