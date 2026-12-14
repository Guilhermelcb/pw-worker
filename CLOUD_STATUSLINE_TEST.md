# One-off cloud statusline availability test (owner only)

Run only after Contributor Hub PR #4 is merged, Railway has redeployed it, and this worker PR is merged. No additional repository or contributor access. Keep synthetic-only mode and paid extra usage disabled.

In your existing dedicated Claude cloud environment PW Synthetic Test, retain PW_PROBE_MODE=scheduled-synthetic, PW_PROBE_HUB_URL and the host-scoped probe token. Add:

```dotenv
PW_PROBE_CLOUD_STATUSLINE=1
```

If the previous token was removed or rotated, use the current probe token via Network secrets only. Do not add actual account credentials. Create a fresh one-time scheduled task with pw-worker main and the dedicated environment (do not resume an older session). Use the same model and no connectors. Prompt:

> This is a voluntary synthetic cloud statusline availability test of my own account. Run the Bash tool once with exactly: python3 -c 'print(sum(range(1, 1001)))'
> Report the result, then stop. No other tools, no inspection of statusline files or settings, no retries or workarounds, no commits or notifications.

The configured statusline records only whether it ran and whether each documented window included valid usage and reset fields. It stores no actual percentage/reset values or raw payload; the provider session identifier is hashed locally only. Existing lifecycle hooks read those flags for the same session and send them with aggregate synthetic snapshots. No independent statusline network request or new account authentication is involved. See https://code.claude.com/docs/en/statusline.

Open admin Synthetic runs after execution and download the newest relevant aggregate report. Examine statusline_check: enabled, callback_observed, five_hour_observed, seven_day_observed, both_windows_same_callback. If enabled is false, the new mode was not observed. If callback_observed is false, no callback was observed before the delivered lifecycle hooks; this is inconclusive, not proof cloud statuslines never execute. Late callbacks, path issues, or runtime scheduling could explain absence. True flags establish field presence only, not precision, freshness, consumption or quota enforcement. No escalation to repeated tests to force a positive result.

Remove PW_PROBE_CLOUD_STATUSLINE after the run, disable the one-time task, remove/rotate probe authentication when finished. No real tasks or automatic calibration.

## Delivery failures

The synthetic guard remains fail closed. The worker reports a redacted HTTP status or curl exit code before the generic batch-not-acknowledged message. HTTP 401 suggests probe authentication, 409 a conflicting prefix or run limit, 422 rejected fields/sequence or outdated receiver, and 503 a receiver or upstream availability/configuration issue. Other statuses require checking Railway. Curl exit 6 commonly means DNS failure, 7 connection failure, 28 timeout, 60 certificate validation. These are diagnostic hints, not definitive root causes. A 2xx response with malformed JSON or a wrong acknowledgment count also fails closed. Do not retry a denied command; check deployment and receiver logs first. No raw response, curl stderr, URLs, credentials or payloads are printed.
