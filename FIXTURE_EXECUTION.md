# Fixture migration

The deterministic executor and its ten unit tests moved to the Hub test directory in [Hub PR #20](https://github.com/Guilhermelcb/pw-contributor-hub/pull/20). Merge that PR before this cleanup. The Hub also runs ten in-process integration cases there without a Worker checkout. Older Hub versions can use Worker commit 81887c3.

The synthetic scheduled probe, offline diagnostics and status-line reducers remain here. The Hub still checks the probe contract with PW_WORKER_CHECKOUT. Do not install a local contributor service or connect real subscriptions.
