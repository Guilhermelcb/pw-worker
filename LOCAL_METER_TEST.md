# Local subscription meter diagnostic (owner account only)

This tests a documented Claude Code terminal statusline payload, not subscription pooling or cloud scheduling. It has no network code or hub credentials and does not attempt to estimate capacity. Run only on your own account in a clean checkout of this public synthetic repository. Do not connect private repositories, external contributors, or other applications.

Official documentation: https://code.claude.com/docs/en/statusline . The rate_limits object may appear after the first API response; each window is optional. Percentages can contain decimals. Reset timestamps are Unix seconds. These are account-level readings, not per-task consumption; timing, precision and concurrent usage remain limitations.

## Run

1. Review the committed hooks and statusline. Use a new checkout or ensure .pw-probe contains no prior measurements you might confuse with this experiment. Use your own Claude subscription, not an API key. Disable paid extra usage.
2. From the worker checkout on macOS/Linux, start an interactive terminal session with:

```sh
PW_PROBE_MODE=local-meter PW_PROBE_ROOT="$PWD" claude
```

The explicit root makes the statusline script path independent of hook-specific environment variables. Do not run a cloud or print-mode session. If asked to trust the checkout, review its settings first.
3. Select the model you intend to measure. Send one short ordinary message to initialize the statusline. A missing reading is not a zero reading. Wait for the response and inspect the statusline. Avoid concurrent Claude activity.
4. Only if both windows are available and you want a second observation, send one small self-chosen synthetic task in that same session, using no tools or external data, then stop. No repeated runs to force a visible change. Exit normally.
5. From the terminal (not a Claude prompt), inspect the aggregate file:

```sh
cat .pw-probe/statusline.jsonl
```

The file records only timestamps, coarse model family and the two documented usage windows when available. It omits provider session IDs, credentials, paths and transcript contents. Its size is capped at 256 KiB. The ordinary local transcript aggregate log remains separate in .pw-probe/events.jsonl. Do not upload either file automatically, commit or publish it. If desired, privately share only relevant sanitized readings. A missing field, changed reset boundary, unknown concurrency or unchanged reading cannot establish capacity. Statusline callbacks are render/update observations, not individual inference requests. Do not sum them.

No changes to Railway or the scheduled cloud environment are needed. No budget or worker automation is enabled.

The installed CLI rejected the Interrupt hook event. It is no longer registered; StopFailure and SessionEnd remain available but are not guaranteed on interruption. Missing terminal evidence is not proof of successful completion.
