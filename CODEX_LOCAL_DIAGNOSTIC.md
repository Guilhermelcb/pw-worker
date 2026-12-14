# Local Codex diagnostic (owner only)

Use a trusted, up-to-date official Codex CLI already signed into your own ChatGPT account, with its ordinary first-party configuration. Do not use a custom gateway, third-party account, external OAuth tokens, private repository or unattended schedule. No login, turn creation, inference, quota resets, credit purchases or Hub calls are performed by this script. The CLI may communicate with its configured account service and manage its saved authentication internally.

```sh
codex --version
python probe/codex_diagnostic.py meter --confirm-own-account
```

The one-shot stdio client uses initialize, initialized, account/read (refreshToken false), and account/rateLimits/read. It checks account type, recognizes the codex bucket when explicitly available, and maps windows by duration (300 or 10080 minutes). It prints only capability flags and backend ordinary-use permission if present, never percentages, reset values, identity, balances or raw RPC. A missing window or permission is unknown, not zero or permission to run. No retries or fallback to private APIs. The executable must be locally trusted; the script runs it from a temporary directory and does not override managed configuration. Older versions or account policies may reject the read; stop rather than bypass them. This tests local account telemetry, not cloud scheduling or third-party authorization.

An already existing owner-generated single-turn synthetic JSON event capture can be checked offline:

```sh
python probe/codex_diagnostic.py exec-report /path/to/synthetic.jsonl --confirm-synthetic
```

No new model run is required. Cached input is a subset of input; do not add it again. Multiple terminal turns, failed turns, missing counters or malformed data suppress usage totals. A valid record is not final billing evidence. No calibration, inference cutoff, shared subscription integration or production worker.

Official references: https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md ; https://github.com/openai/codex/blob/main/codex-rs/app-server-protocol/schema/json/v2/GetAccountRateLimitsResponse.json ; https://developers.openai.com/blog/eval-skills ; https://developers.openai.com/siwc/token-sharing-open-source . Hosted third-party use needs separate authorization.
