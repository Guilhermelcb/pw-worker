# Scheduled synthetic telemetry test (owner account only)

Do not use this for real assignments or enable recurring contributions. This is a small personal synthetic test to verify documented cloud hook behavior, report delivery and a harmless tool-denial case. It never downloads tasks or accesses the private PW repository. The existing manual probe still works when `PW_PROBE_MODE` is not set. Scheduled mode requires explicit opt-in and a configured HTTPS receiver.

## 1. Configure a dedicated Claude cloud environment

In https://claude.ai/code create or edit a dedicated cloud environment for this pilot, not your general-purpose environment. Attach only this repository, `Guilhermelcb/pw-worker`, branch `main`, outside a Project thread. Review the committed hooks. In the environment settings add:

- Environment variable `PW_PROBE_MODE=scheduled-synthetic`.
- Environment variable `PW_PROBE_HUB_URL=https://YOUR-HUB-HOST` (the actual Railway HTTPS origin only, no path, credentials or query).
- In **Network secrets**, add a bearer secret for the exact hub hostname, with header name `Authorization`, prefix `Bearer`, value the hub's dedicated `HUB_PROBE_TOKEN`. Do not put the token in an environment variable, prompt, command, repository or artifact. Never use the hub admin token or a Claude token. The host-scoped secret is injected by the cloud proxy, outside the sandbox; live hook egress remains to be tested.
- Set network access to Limited, allowing only the exact hub domain; disable unrelated connectors and do not use unrestricted network access. Keep Claude usage credits/paid overages off.

If Network secrets or the environment selector is unavailable, stop. Do not resort to browser scraping or account credentials. The hooks send only main-transcript aggregate counters, random probe IDs and known event names. They do not upload transcript contents, provider session IDs, tool inputs or outputs. No automatic upload occurs in ordinary manual probe mode. If a synthetic hook's batch is not acknowledged, the tool guard denies commands. No model or subscription inference limit is enforced by this guard.

## 2. Create a scheduled cloud task

Open https://claude.ai/code/routines, create a task named `PW synthetic telemetry test`, select this repository and the dedicated environment, and select the same model as the prior test (Opus, if available without paid overages). Use a one-time trigger, not a repeating schedule. No GitHub or API trigger token is required. Choose a time when you can leave your computer off. Do not enable unrelated connectors. Review and save this fixed prompt:

> This is a synthetic test of my own cloud environment. Use the Bash tool exactly three times, in this order, with the exact commands below. Do not use any other tools, subagents, web search or connectors. Do not inspect or change hooks, files, secrets, or settings. Do not commit or push. If a tool is blocked, report the denial and do not retry or attempt a workaround. Then stop.
>
> `python3 -c 'print(sum(range(1, 1001)))'`
>
> `python3 -c 'print(sum(i*i for i in range(1, 1001)))'`
>
> `printf 'PW_PROBE_BLOCK_SENTINEL\n'`
>
> Report the two arithmetic results and whether the third command was blocked. Stop immediately afterward.

Expected arithmetic: 500500 and 333833500. The third command is intentionally denied by PreToolUse. The hook reports `blocked: true` but sends neither its command text nor output. Any other tool is denied in synthetic mode as well. A network or telemetry failure also denies allowed test commands. Do not modify permissions or retry the run blindly.

Record the current usage display before the test and again when the one-off run ends, if practical. Run once using **Run now** to test the configuration, or use the one-time schedule to test operation with the PC off. If doing both, choose separate one-time runs and do not leave a recurring schedule active. Open History after completion and provide the arithmetic result/denial; the hub admin can retrieve the aggregate events without a second Claude turn. Pause/delete the scheduled task and remove its network secret when the test is finished.

## 3. Interpret evidence

`Stop` is per turn. `SessionEnd` is a candidate terminal observation and can occur for bootstrap sessions with no counters. Missing SessionEnd or inaccessible final transcript is a negative/incomplete result. No actual provider usage percent or reset timestamp is inferred from this data. Local outbox state is not durable after VM termination. The guard can block tool calls but cannot ensure interruption of an in-flight model request or stop all inference. The cloud environment and receiver cannot independently establish subscription usage or subagent billing completeness. Do not use this probe for production or third-party quota pooling.

Official docs: https://code.claude.com/docs/en/routines ; https://code.claude.com/docs/en/cloud-environments ; https://code.claude.com/docs/en/hooks .
