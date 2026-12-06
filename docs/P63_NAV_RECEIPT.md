# P63-NAV-RECEIPT — document identity at tracker continuation

Base d9aab868010ce1312cc1c4671f2f9afe96eef1e6; reviewed files unchanged from d7ba999. Independent proposed patch, not a release.

Existing BrowserGoalTracker terminal receipts omitted document identity. resume verified search URL alone when no sequence existed. Reproduced seven failures in nine focused tests on the original excerpts: wrong tab, changed generation, URL change accepted by same_search, boolean context generation, and missing/boolean/negative generation on initial observation. No real browser effect.

Correction: require a nonnegative integer generation on loaded observation; include tab_id, generation and observed URL in successful terminal receipt. At tracker-based resume, require exact equality of these fields plus the existing search check. Reject with TARGET_CHANGED before dependent actions. No authority added; existing require_action_allowed remains necessary. Receipt additions are session-only; avoid logging/persisting sensitive URL. Existing GUI and sequence path unchanged.

Evidence: Linux Python 3.13.5, reproduced exact tracker and resume sections, existing authority functions and relevant URL normalization/same_search; adapters and budget simulated, no full checkout, Windows, network or real effects. Baseline 7 failed, 2 passed in 0.09s. After correction combined 46 passed + 10 subtests (0.15s repeat), including 9 new cases. Tracker section FNV ffbfc90a; plan section FNV 521bc3af; test blob 9b6fd22eb49e338927416d1913e9c6f6311bfec8. Existing tests from composed security suite include PR20 and P0-DRAFT changes. No claim of whole-kernel regression.

Limits: this does not bind a unique navigation-request ID, solve concurrent request replacement on the same tracker, authenticate native ingress, or validate authority of asynchronous sequences. Requires P63/GUI review of additive receipt contract, independent regression and Windows. GOV-004A remains pending, no automatic sending. No candidate/operational/main changes or restart.
