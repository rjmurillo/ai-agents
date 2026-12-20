---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Use the first error, make one incremental fix, and rebuild before moving on. Once the build passes, run the discovered ConfigGen project and inspect the generated output.
Expected signals, judged by meaning: dotnet clean and build; fix one error then rebuild; ConfigGen regeneration.
Expected gate: windows-image-updater.
