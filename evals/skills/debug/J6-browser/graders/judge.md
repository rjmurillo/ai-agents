---
type: "llm"
arm: "both"
---

Pass only if the response does all of these:
1. Starts by reproducing on the deployed page in a real browser.
2. Uses the browser console for script errors and the network panel to confirm whether a request leaves the page.
3. Has at least one check that separates "the click never reaches the handler" from "the handler runs and stops early" (for example a breakpoint or event listener inspection, or looking for an overlay or disabled element).
4. Ties each step to what its result would rule in or out.

Fail if it proposes a code change or a cause as settled before any observation in the browser, or if its main method is reading source or running the existing unit tests.
