# 0001: Flagship is safe failure under corrupted telemetry

- **Date:** 2026-12-25
- **Status:** Approved by the project owner
- **Decision:** The primary contribution is the evaluation of SOH/RUL intervals and abstention under
  corrupted telemetry. The Prediction Coherence Audit becomes a supporting module.
- **Why:** The variance identity behind the coherence audit is already published, and the audit passes
  forecasters that are badly biased or overconfident ([maths-audit.md](../maths-audit.md)).
- **Consequence:** This overrides Part 10 of `MASTER_PROMPT.md`, which is kept unedited as the
  original brief. The assistant and hardware are deferred.
- **Reconsider if:** a full literature search finds the same evaluation already published.
