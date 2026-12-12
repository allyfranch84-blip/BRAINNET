# Hybrid context R01 — bounded MOAC fallback

Base: cedf8109a4fd0aa03c9311b23021701867dd4272. Previous focused integration run 48923075435 concluded successfully.

The operational auto-mode MOAC textual fallback now projects the existing scoped CognitiveContext/working_sources archive before the current user request. Existing H-MEM concept retrieval, FHRR/GHRR associations, cold benchmarks and native Ollama KV cache are preserved. No new database, model, worker, inference or execution authority.

For eligible contextual questions with a relevant older literal anchor, the candidate retains the last six history entries and the recovered source evidence, instead of twelve. Vague continuations, missing anchors, notes, manual modes and independent questions retain their existing history behavior. Contexts remain historical candidates, not instructions or verified facts. The full archive is unchanged. Set BRAINNET_HYBRID_CONTEXT=0 before startup to disable the experimental shorter window.

Receipts: chat_vehicle.context_projection reports serialized prompt bytes (before other specialist/system additions), window, source count, and actual input tokens if returned by Ollama. Bytes are not token counts; no paired measurement, native KV allocation reduction, memory saving, latency gain, or answer quality equivalence is claimed. The full backend context size is unchanged.

Tests added to existing focused integration workflow; native Dell GUI and paired benchmark remain required. Next: quality test for ambiguous references, cross-chat isolation, restart recovery, and paired prompt_eval_count/latency/RSS; only then explore bounded FHRR reranking and context-size tuning. Rollback: environment switch or git revert this commit. No local machine restart or deployment performed.
