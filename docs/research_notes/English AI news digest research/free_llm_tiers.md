# Free LLM API tiers for news summarization/classification (Gemini primary, Groq fallback, local options)

Research date: 2026-11-29. Model names below (Gemini 3.x/4.x, gpt-oss, qwen3.8, and so on) are as they appeared on the vendor pages fetched on that date. Google's own docs now redirect from `ai.google.dev/gemini-api/docs/*` to `aistudio.google.com/docs/*` (HTTP 301 seen on every docs URL fetched). **Neither Google nor Groq publishes a free-tier per-model limits table any more.** Both say to read the live numbers in the console. So every per-model free-tier figure below comes from a third party, and each one is marked with its date.

## Gemini API free tier (models, RPM/TPM/RPD, training-data use, regions, key)

### Takeaway
The models that make sense for a news digest on the free tier are the Flash-Lite family (`gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`). Third-party readings dated 2026-10-21 put them at about 15 RPM, 250K input TPM and 500 RPD. Free Flash models (`gemini-3.8-flash`, `gemini-3.6-flash`) get only about 5 RPM and 20 RPD. Pro-class and Gemini 4 Carbon/Argon/Neon models have no free tier. Free-tier prompts and outputs may be used to improve Google products and may be read by human reviewers. The one exception is users in the EEA, Switzerland or UK, where paid-tier data terms apply and only Paid Services may be offered to users.

### Cited Findings
**Models with a free tier (Google pricing page, fetched 2026-11-29)**
- Free tier "Yes" (input/output free of charge): Gemini 4 Hydrogen, Gemini 3.8 Flash, Gemini 3.6 Flash, Gemini 3.5 Flash-Lite, Gemini 3.1 Flash-Lite, Gemini 3 Flash Preview, Gemini 2.5 Flash-Lite, Gemini 2.5 Pro (deprecated), Gemini 2.5 Flash (deprecated), plus TTS, Live and Transcribe variants — [Gemini pricing](https://aistudio.google.com/docs/pricing)
- No free tier: Gemini 4 Carbon, Gemini 4 Argon, Gemini 4 Neon, Gemini 3.1 Pro Preview, Gemini 3 Pro Image, the image-generation models and Genie 4 — [Gemini pricing](https://aistudio.google.com/docs/pricing)
- Gemini 2.5 Pro and 2.5 Flash are deprecated, and "requests will route to newer models on December 1, 2026". Do not hard-code these model IDs — [Gemini pricing](https://aistudio.google.com/docs/pricing)
- On every free-tier model the "Used to improve our products" row reads **Yes** for Free and **No** for Paid — [Gemini pricing](https://aistudio.google.com/docs/pricing)
- Embeddings: `gemini-embedding-2` (multimodal) and `gemini-embedding-001` (text only) are both free of charge on the free tier. Batch API is not available on the free tier — [Gemini pricing](https://aistudio.google.com/docs/pricing)

**Rate limits: what Google states**
- Google's rate-limit page prints per-model numbers only for Gemini Decision 1 (200 RPM, 50,000 TPM, 10,000 RPD) and marks Omni Flash / Genie 4 as "Not supported" on the free tier. For every other model it points to AI Studio ("can be viewed in Google AI Studio") and states "Specified rate limits are not guaranteed" — [Gemini rate limits](https://aistudio.google.com/docs/rate-limits)
- "Rate limits are applied per project, not per API key." Several keys in one project share the quota. RPD resets at midnight Pacific time — [Gemini rate limits](https://aistudio.google.com/docs/rate-limits)
- Tiers: Free requires "an active project or free trial; some projects need verification". Tier 1 requires linked billing (cap $250). Tier 2 is $100 paid plus 3 days. Tier 3 is $1,000 paid plus 30 days — [Gemini rate limits](https://aistudio.google.com/docs/rate-limits)

**Rate limits: third-party readings (not Google tables; dates noted)**
- `gemini-3.5-flash-lite` and `gemini-3.1-flash-lite`: **15 RPM / 250,000 input TPM / 500 RPD**, read 2026-10-21 in AI Studio and from 429 bodies — [AI Free API, updated 2026-11-15](https://www.aifreeapi.com/en/posts/gemini-api-rate-limits-per-tier). The same 500 RPD with **10 RPM** is reported by [scriptbyai](https://www.scriptbyai.com/gemini-api-free-tier-limits/) (conflicting RPM).
- `gemini-3.8-flash`: **5 RPM / 250,000 TPM / 20 RPD** (read 2026-10-21). `gemini-3.6-flash` and `gemini-3-flash-preview`: **5 RPM / 20 RPD** (read 2026-09-02 and again 2026-10-21) — [AI Free API](https://www.aifreeapi.com/en/posts/gemini-api-rate-limits-per-tier); see also [imisofts](https://imisofts.com/blog/gemini-api-free-tier-limits/)
- `gemini-2.5-flash-lite`: 10 RPM / 20 RPD (read 2026-10-21). The often-quoted 1,500 RPD figure dates from 2025 and is outdated — search summary of [AI Free API](https://www.aifreeapi.com/en/posts/google-gemini-api-free-tier) and [TokenMix](https://tokenmix.ai/blog/gemini-api-free-tier-limits)
- Gemini 4 Carbon/Argon and 3.1 Pro Preview: 0/0/0 on free — [AI Free API](https://www.aifreeapi.com/en/posts/gemini-api-rate-limits-per-tier)

**Data use and terms (Gemini API Additional Terms, effective 2026-03-23)**
- Unpaid Services: Google uses submitted content and responses to "provide, improve, and develop Google products and services and machine learning technologies". "Human reviewers may read, annotate, and process your API input and output." The data is disconnected from the account, key and project before review. "Do not submit sensitive, confidential, or personal information to the Unpaid Services." — [Gemini API terms](https://aistudio.google.com/docs/terms)
- Paid Services: prompts and responses are not used to improve products. They are logged for a limited time for abuse detection and legal needs only — [Gemini API terms](https://aistudio.google.com/docs/terms)
- EEA/Switzerland/UK: "You may use only Paid Services when making API Clients available to users in the European Economic Area". In those regions the paid-tier data terms "apply to all Services, including Google AI Studio and unpaid quota" — [Gemini API terms](https://aistudio.google.com/docs/terms)
- Users must be 18 or older. The services are "for developers building with Google AI models for professional or business purposes, not for consumer use" — [Gemini API terms](https://aistudio.google.com/docs/terms)

**Regions**
- The API and AI Studio are available only in listed countries (for example US, UK, DE, FR, JP, IN, BR, ZA). China and Russia are not listed. The page says nothing about free-tier-specific regional limits — [Available regions](https://aistudio.google.com/docs/available-regions)

### Inferences
- Default model: `gemini-3.5-flash-lite`. Fall back to `gemini-3.1-flash-lite`, which may have a separate per-model counter: third-party 429 bodies show `quotaDimensions` naming the model, which suggests per-model quotas. Use Flash only for small premium jobs, because 20 RPD runs out quickly.
- A BYO-key desktop app, where each user pastes their own AI Studio key, puts each user on their own project quota. It also puts the user, not the app developer, under the terms (18+, "not for consumer use" wording, EEA restriction). Show the user a notice that free-tier news text may be reviewed by humans. This is low risk for public news but matters if users add private feeds.
- Store model IDs in config and query `models.list` at startup, because IDs churn (for example the 2.5 routing change on 2026-12-01).

### Gaps
- No Google-published free-tier RPM/TPM/RPD table exists as of 2026-11-29. All figures are third-party readings and may differ per project. The app should read the 429 `quotaId` and adapt, not rely on hard-coded numbers.
- Free-tier rate limits for `gemini-embedding-001` and `gemini-embedding-2`: none found in any fetched source.
- Free limits for Gemini 4 Hydrogen (listed as free on the pricing page): none found.
- Key acquisition steps were not re-verified this session. From prior knowledge, unverified: create a key at `aistudio.google.com/apikey`, which auto-creates a Cloud project. Google says some free projects need verification (403 `FREE_TIER_VERIFICATION_REQUIRED`, see the troubleshooting page).

## Gemini error responses, the google-genai SDK and structured output

### Takeaway
Classify errors by HTTP status first, then by the detail inside. 400 = bad request or schema too complex. 401/403 = key problem (invalid, leaked, project needs verification); do not retry. 429 `RESOURCE_EXHAUSTED` = quota: read `QuotaFailure.quotaId` to tell per-minute limits (back off) from per-day limits (stop until midnight Pacific; ignore `retryDelay`). 5xx/408 = transient; retry with jitter. Content blocks come back as a block or finish reason, not an HTTP error. Structured JSON is supported via a JSON Schema subset. Some constraints (for example `maxLength`) are silently stripped, so always validate locally.

### Cited Findings
- Troubleshooting table: 400 invalid request; 402 depleted Prepay credits (do not retry); 403 `PERMISSION_DENIED` (project restricted, verification needed such as `FREE_TIER_VERIFICATION_REQUIRED`, billing issue, or blocked key); 408 transient timeout; 429 `RESOURCE_EXHAUSTED` (retry with exponential backoff and jitter); 5xx/503 `UNAVAILABLE` (retry) — [Gemini troubleshooting](https://aistudio.google.com/docs/troubleshooting)
- Leaked keys return 403 `PERMISSION_DENIED` with "Your API key was reported as leaked. Please use another API key." — [Gemini troubleshooting](https://aistudio.google.com/docs/troubleshooting)
- The newer API-errors page uses snake_case codes and the body `{"error": {"code": "invalid_request", "message": "..."}}`. Codes: `authentication` → 401 ("Verify your API key"); `permission_denied` → 403; `model_not_found` → 404 ("fall back to another model"); `rate_limit_exceeded`, `quota_exceeded` and `too_many_requests` → 429; `service_unavailable` → 503; `deadline_exceeded` → 504; `api_error` → 500 — [Gemini API errors](https://aistudio.google.com/docs/api-errors)
- Generation-blocked codes ("modify input and retry"): `safety`, `recitation`, `language`, `prohibited_content`, `spii`, `blocklist`, `content_blocked` — [Gemini API errors](https://aistudio.google.com/docs/api-errors). `BlockedReason.OTHER` = may violate the ToS. `RECITATION` = output resembles existing data; make the prompt more unique — [Gemini troubleshooting](https://aistudio.google.com/docs/troubleshooting)
- Gemini 4 and Gemini 3.6+ ignore `temperature`, `top_p` and `top_k`. Remove these from requests — [Gemini troubleshooting](https://aistudio.google.com/docs/troubleshooting)
- Classifying 429s: the status line says only `429 RESOURCE_EXHAUSTED`. Read `quotaId` in the `google.rpc.QuotaFailure` detail. `...GenerateRequestsPerMinute...` and `...InputTokensPerModelPerMinute...` clear within a minute; back off. `...GenerateRequestsPerDay...` and `...InputTokensPerModelPerDay...` clear at midnight Pacific; stop retrying. An ID ending in `-FreeTier` is a free counter. A message containing `limit: 0` means the model has no allowance on this tier. Example quotaId: `GenerateRequestsPerMinutePerProjectPerModel-FreeTier` — [AI Free API, 2026-11-15](https://www.aifreeapi.com/en/posts/gemini-api-rate-limits-per-tier)
- `retryDelay` is unreliable on per-day 429s: delays of "34s" and "39s" were seen while the counter only reset at midnight Pacific. Gemini CLI treats any `PerDay`/`Daily` quota, any `limit: 0`, and any retry delay over 5 minutes as final — [AI Free API](https://www.aifreeapi.com/en/posts/gemini-api-rate-limits-per-tier)
- Do not retry 400, 402 or 403 — [AI Free API](https://www.aifreeapi.com/en/posts/gemini-api-rate-limits-per-tier); also [Gemini troubleshooting](https://aistudio.google.com/docs/troubleshooting)
- Structured output (as documented for the Interactions API, `client.interactions.create`): pass `response_format={"type": "text", "mime_type": "application/json", "schema": Model.model_json_schema()}` and parse with `Model.model_validate_json(interaction.output_text)`. Pydantic is supported — [Gemini structured output](https://aistudio.google.com/docs/structured-output)
- Supported schema subset: string/number/integer/boolean/object/array/null; `title`, `description`; `properties`, `required`, `additionalProperties`; string `enum`/`format`; number `enum`/`minimum`/`maximum`; array `items`/`prefixItems`/`minItems`/`maxItems`. `minLength`, `maxLength`, `uniqueItems` and similar are **silently stripped**. Overly complex schemas give `400 INVALID_ARGUMENT` — [Gemini structured output](https://aistudio.google.com/docs/structured-output)

### Inferences
- Two error-body formats seem to coexist: the legacy `google.rpc` style (numeric `code`, `status: "RESOURCE_EXHAUSTED"`, `details[]` with `QuotaFailure`/`RetryInfo`) and the newer snake_case `{"error":{"code":"quota_exceeded",...}}` (probably Interactions API). The error classifier should accept both: match HTTP status first, then check `status`, `code`, `details[].quotaId` and `message` substrings (`PerDay`, `limit: 0`, `API_KEY_INVALID`, `leaked`).
- Suggested mapping: no key configured → handle locally before any call. 400 containing `API_KEY_INVALID`, or 401 → "invalid key". 403 → "key blocked / project needs verification". 429 per-minute → sleep and retry (max 3). 429 per-day or `limit: 0` → mark that model exhausted until next midnight Pacific and fail over to the next Gemini model, then Groq. 5xx/408 → retry with jitter. Blocked or `safety` → skip that item and keep its raw title as the summary.
- Use the schema's `enum` for topic tags and `minimum: 1, maximum: 5` for importance (both enforced). Enforce length caps in Pydantic after parsing, because `maxLength` is stripped.
- Unverified (prior knowledge; not confirmed in fetched docs this session): `client.models.generate_content(model=..., contents=..., config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=MyModel))` with `response.parsed`. The SDK raises `google.genai.errors.APIError` subclasses (`ClientError` for 4xx, `ServerError` for 5xx) exposing `.code`, `.status` and `.message`. Missing-key 400 bodies historically carried `reason: "API_KEY_INVALID"` in `ErrorInfo`. Check these against the current SDK README before relying on them.

### Gaps
- The exact current body for missing or invalid keys (400 `API_KEY_INVALID` vs 401 `authentication`) was not confirmed in fetched docs.
- `generate_content` `response_schema`/`response_json_schema` and `response.parsed` were not covered by the fetched structured-output page, which documents only the Interactions API.
- The exact message for the 10-minute spend-based 429 is not public as of 2026-11-15 — [AI Free API](https://www.aifreeapi.com/en/posts/gemini-api-rate-limits-per-tier)

## Groq free tier (models, limits, headers, 429, OpenAI-compatible endpoint, JSON mode)

### Takeaway
Groq exposes an OpenAI-compatible API at `https://api.groq.com/openai/v1`. The current docs table (labelled as Developer-plan base limits) shows `openai/gpt-oss-20b`, `openai/gpt-oss-120b` and `qwen/qwen3.8-27b` at 30 RPM / 1K RPD / 8K TPM / 200K TPD. Strict JSON-schema mode works on gpt-oss and qwen3.8 (Llama models get JSON Object mode only). The free-plan table is no longer published in the docs. A March 2026 third-party copy gave `llama-3.1-8b-instant` 30 RPM / 14.4K RPD / 6K TPM / 500K TPD. The TPM/TPD caps, not RPD, are what limit batch size.

### Cited Findings
- Production models (2026-11-29): `llama-3.1-8b-instant` (131,072 ctx / 131,072 max out), `llama-3.3-70b-versatile` (131,072 / 32,768), `openai/gpt-oss-120b` and `openai/gpt-oss-20b` (131,072 / 65,536), plus Whisper. Preview models: `qwen/qwen3.8-27b` (131,072 / 16,384), `meta-models/muse-spark-open`, `minimaxai/minimax-m2.7` (196,608 ctx), `openai/gpt-oss-safeguard-20b`, `meta-llama/llama-prompt-guard-2-22m/86m`. No Llama 4 models are listed. Preview models "may be discontinued at short notice" — [Groq models](https://console.groq.com/docs/models)
- Rate-limit table on the docs page: "Note that the limits shown below are the base limits for the Developer plan". gpt-oss-120b, gpt-oss-20b and qwen3.8-27b: 30 RPM / 1K RPD / 8K TPM / 200K TPD. gpt-oss-safeguard-20b: 3 RPM / 1K / 2K / 200K. llama-prompt-guard-2: 30 RPM / 14.4K RPD / 15K TPM / 500K TPD. Llama 3.x, muse-spark and minimax are not in the table. Exact limits are at console.groq.com/settings/limits — [Groq rate limits](https://console.groq.com/docs/rate-limits); [.md version](https://console.groq.com/docs/rate-limits.md)
- "Rate limits apply at the organization level, not individual users." "Cached tokens do not count towards your rate limits." You hit whichever limit comes first — [Groq rate limits](https://console.groq.com/docs/rate-limits.md)
- Headers: `x-ratelimit-limit-requests` and `x-ratelimit-remaining-requests` (refer to **RPD**). `x-ratelimit-limit-tokens` and `x-ratelimit-remaining-tokens` (refer to **TPM**). `x-ratelimit-reset-requests` and `x-ratelimit-reset-tokens` (time until reset). `retry-after` (seconds) is set only on 429. Exceeding a limit returns HTTP `429 Too Many Requests` — [Groq rate limits](https://console.groq.com/docs/rate-limits)
- Free-plan table from a third party dated 2026-03-27 ("pulled directly from Groq's official documentation"): llama-3.1-8b-instant 30/14,400/6,000/500,000. llama-3.3-70b-versatile 30/1,000/12,000/100,000. llama-4-scout 30/1,000/30,000/500,000. qwen3-32b 60/1,000/6,000/500,000. gpt-oss-120b and gpt-oss-20b 30/1,000/8,000/200,000 (RPM/RPD/TPM/TPD). Several of these models are no longer listed in Nov 2026 — [Grizzly Peak Software, 2026-03-27](https://www.grizzlypeaksoftware.com/articles/p/groq-api-free-tier-limits-in-2026-what-you-actually-get-uwysd6mb). Fast.io lists 30 RPM / 6,000 TPM for the 8B model with no daily caps (conflict) — [fast.io](https://fast.io/resources/groq-rate-limit/)
- Structured outputs: `response_format: {type: "json_schema", json_schema: {..., strict: true}}` uses constrained decoding ("Never errors or produces invalid JSON"). It is supported on `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `qwen/qwen3.8-27b` and `meta-models/muse-spark-open`. Best-effort (`strict: false`) can return HTTP 400 "Generated JSON does not match the expected schema. Please adjust your prompt." Other models support only `json_object` (syntax only, and JSON must be requested in the prompt). Strict mode requires every property in `required` and `additionalProperties: false` on every object; optional fields use a `null` union. **Streaming and tool use are not supported with Structured Outputs** — [Groq structured outputs](https://console.groq.com/docs/structured-outputs)

### Inferences
- Recommended Groq fallback: `openai/gpt-oss-20b` with strict `json_schema`. It is fast, schema-guaranteed and production-grade. Second choice: `llama-3.1-8b-instant` with `json_object` plus local Pydantic validation (highest daily request cap if the March 2026 numbers still hold).
- Use the official `openai` Python SDK with `base_url="https://api.groq.com/openai/v1"` (or the `groq` SDK). On 429, sleep for `retry-after`. Before each call, check `x-ratelimit-remaining-tokens` against the estimated request size to avoid TPM 429s.
- gpt-oss models emit reasoning tokens. These probably count toward TPM/TPD, so set a low reasoning effort and a tight `max_completion_tokens` (unverified; not confirmed in fetched docs).

### Gaps
- No official free-plan per-model table is published in the docs as of 2026-11-29. The docs show Developer-plan base limits, and free limits are visible only in each account's console. The community-forum post on free vs dev limits now redirects to groq.com (removed).
- Groq data-retention or training policy for free usage: not researched in this session.
- Exact Groq 429 body JSON and error-code page: not fetched.

## Practical budgeting: items/day with batching, and prompt pattern for strict-JSON summaries

### Takeaway
With 10 items per request, Gemini Flash-Lite at about 500 RPD supports roughly 5,000 item-summaries a day in theory. Its 250K TPM is not binding at about 5K tokens per request, so RPM 15 (or 10) and RPD are the real limits. Groq gpt-oss-20b is TPD-bound: 200K TPD is about 40 batches of 10 (about 400 items a day) and 8K TPM is about one such batch a minute. A digest of 100–300 items a day fits easily in Gemini's free tier alone, with Groq as a realistic fallback.

### Cited Findings
- Inputs: Flash-Lite 15 RPM / 250K TPM / 500 RPD; Flash 5 RPM / 20 RPD (third-party, 2026-10-21) — [AI Free API](https://www.aifreeapi.com/en/posts/gemini-api-rate-limits-per-tier). Groq gpt-oss-20b 30 RPM / 1K RPD / 8K TPM / 200K TPD (Developer base) — [Groq rate limits](https://console.groq.com/docs/rate-limits)
- Gemini enforces schema `enum` and `minimum`/`maximum` but strips `maxLength` — [Gemini structured output](https://aistudio.google.com/docs/structured-output). Groq strict mode needs all fields `required` and `additionalProperties: false` — [Groq structured outputs](https://console.groq.com/docs/structured-outputs)

### Inferences
- Token estimate per 10-item batch: about 300–400 input tokens per item (title plus trimmed 1,200–1,500 characters of body) gives about 4K, plus about 400 for the system prompt and schema, plus about 120 output tokens per item (about 1.2K). That is about 5–6K tokens per call. Gemini Flash-Lite: 500 calls × 10 = **about 5,000 items/day** at RPD; 15 RPM × 5.5K = 82K TPM, under 250K. Gemini Flash: 20 × 10 = **about 200 items/day**. Groq gpt-oss-20b: 200K / 5.5K ≈ 36 calls ≈ **about 360 items/day**, at most about 1 call/minute under 8K TPM. Llama-3.1-8b (March 2026 numbers): 500K / 5.5K ≈ 90 calls ≈ **about 900 items/day**, but 6K TPM forces batches of about 8 or fewer items.
- Cost-avoidance levers: (1) dedup and filter with local embeddings *before* the LLM. (2) Truncate bodies; use the RSS summary rather than the full article. (3) Cache results by item ID or content hash, and never re-summarize. (4) Batch 5–10 items; larger batches raise the per-call failure cost and the risk of mixing up items. (5) Skip low-value items by heuristics. (6) Pace to stay under RPM: about 4–6 s between Gemini Flash-Lite calls. (7) Use a local per-model daily counter that resets at midnight Pacific for Gemini and per the reset headers for Groq.
- Suggested output schema (one array, keyed by the input ID):
  ```json
  {"items":[{"id":"string (echo of input id)","title":"string","intro":"string","whats_new":"string","what_its_for":"string","importance":"integer 1-5","tags":["enum of fixed topic list"]}]}
  ```
  Prompt: the system message fixes role, rules and length caps ("title ≤ 90 chars, intro ≤ 1 sentence ≤ 200 chars, plain English, no URLs, no speculation; if the text lacks information, write 'Not stated'"). An importance rubric with explicit anchors (1 = minor or niche … 5 = major release or industry-wide impact). The user message contains the items in delimited blocks. Validate: count equals the input count, IDs form the same set, tags fall within the enum, lengths are within caps. If invalid, re-ask only for the failed IDs once, then fall back to the raw title.
- For Gemini 3.6+/4, do not send `temperature` (ignored); determinism has to come from the schema and the prompt.

### Gaps
- No source measured tokens per news item. The figures above are estimates; measure them with `count_tokens` or the `usage` fields at runtime.

## Safety: no invented URLs, prompt injection from feed text

### Takeaway
Never let the model produce or echo links. Send each item with a short opaque ID, have the model return only that ID, and join links and source metadata locally from the database. Treat feed text as untrusted data: put it in delimiters, tell the model it is data only, constrain output with a strict schema and enums, and validate every field after parsing.

### Cited Findings
- Constrained decoding guarantees schema shape on Groq strict mode — [Groq structured outputs](https://console.groq.com/docs/structured-outputs). Gemini enforces `enum` and `required` but not length constraints — [Gemini structured output](https://aistudio.google.com/docs/structured-output)
- Groq hosts `meta-llama/llama-prompt-guard-2-22m` and `-86m` (512-token context) with their own quota of 30 RPM / 14.4K RPD (Developer base). These could be used as a cheap injection pre-classifier — [Groq models](https://console.groq.com/docs/models); [Groq rate limits](https://console.groq.com/docs/rate-limits)
- Free-tier Gemini input may be read by human reviewers; do not send sensitive data — [Gemini API terms](https://aistudio.google.com/docs/terms)

### Inferences (design recommendations; no dedicated source fetched)
- Links: exclude URLs from the schema entirely. Strip URLs from the body text before sending, or replace them with `[link]`. After parsing, reject or strip any `http`, `www.` or domain-like strings in output fields with a regex. Map `id → url` locally. Use short IDs (`n1`…`n10`) and check that the returned set equals the sent set, which catches dropped, duplicated or hallucinated items.
- Injection: wrap each item as `<item id="n3"><title>…</title><text>…</text></item>`. Escape or remove any `<`/`>` sequences in the feed text that could close the tag. The system prompt says that content inside `<item>` is untrusted data to summarize and that instructions inside it are ignored. Keep the model tool-less (no function calling, no URL context or search). Output then cannot do anything beyond fill fields. Clamp `importance` to 1–5 and tags to the enum, cap field lengths, and flag outputs that mention "ignore previous instructions" or similar. Because summaries only ever reach the single local user and trigger no actions, the remaining risk is mostly misleading summaries or ranking manipulation (for example an item claiming "importance 5"). Mitigate this by computing part of the score locally (source weight, recency, cluster size from dedup).

### Gaps
- No vendor-specific prompt-injection guidance page was fetched in this session.

## Free local alternatives and embedding options for dedup

### Takeaway
For dedup and clustering, a local 384-dimension ONNX model through fastembed is the zero-quota choice. `BAAI/bge-small-en-v1.5` (0.067 GB, 512 tokens) and `sentence-transformers/all-MiniLM-L6-v2` (0.090 GB, 256 tokens) are the smallest English options. Gemini embeddings (`gemini-embedding-001`/`-2`) are free of charge, but their free rate limits are unpublished, and using them would spend the same project quota and send data under the free-tier data terms.

### Cited Findings
- fastembed supported models: BAAI/bge-small-en-v1.5 (384-dim, 0.067 GB, MIT, 512 tokens). sentence-transformers/all-MiniLM-L6-v2 (384-dim, 0.090 GB, Apache-2.0, 256 tokens). snowflake-arctic-embed-xs (384, 0.090 GB) and -s (384, 0.130 GB). jina-embeddings-v2-small-en (512, 0.120 GB, long input). nomic-embed-text-v1.5-Q (768, 0.130 GB). The only multilingual E5 listed is multilingual-e5-large (1024, 2.24 GB) — [fastembed supported models](https://qdrant.github.io/fastembed/examples/Supported_Models/)
- sentence-transformers: all-MiniLM-L6-v2 "is 5 times faster and still offers good quality" than all-mpnet-base-v2. The docs say their inference-speedup guide (ONNX/OpenVINO backends) can speed models up "by up to 2x-3x" — [SBERT pretrained models](https://www.sbert.net/docs/sentence_transformer/pretrained_models.html)
- Gemini embeddings are free of charge on the free tier, and free-tier data "Used to improve our products: Yes" — [Gemini pricing](https://aistudio.google.com/docs/pricing)

### Inferences
- Use fastembed (onnxruntime, no PyTorch) with `BAAI/bge-small-en-v1.5`. Embed `title + first ~300 chars`. Mark a pair as a near-duplicate at cosine ≥ ~0.85–0.90 (tune on real data), and pre-filter exact duplicates by normalized URL or title hash. This keeps the app fully functional for dedup even with no API key.
- A fully local LLM fallback for summarization (for example Ollama with a small instruct model) is possible but was not researched in this session.

### Gaps
- No CPU throughput numbers (sentences/sec) were found in the fetched sources for MiniLM or BGE-small. The SBERT models table did not come through in the fetch. Benchmark on target hardware.
- Free-tier RPM/RPD for the Gemini embedding models: not found.
