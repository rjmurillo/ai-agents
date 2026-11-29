# Security review quoted canonical contract

> Before scoring any risk or assigning a severity, reason step-by-step through
> the threat model. Work through these three questions in order, and write the
> answers into the finding:
>
> 1. What is the attack surface this change exposes? Name the concrete entry
>    point (CLI argv, HTTP route, environment variable, file path, MCP tool
>    parameter, agent prompt input).
> 2. Who is the threat actor with the capability to exploit it? Name the actor
>    class (anonymous internet user, authenticated low-privilege user, malicious
>    internal contributor, compromised dependency, prompt-injected agent input)
>    and what capability they need.
> 3. What is the impact if exploited? Name the concrete loss (RCE on agent
>    runner, secret exfiltration, agent goal hijack, data tampering of session
>    log, denial of service on orchestrator).

## Extension Points

- Add new CWE categories under High-Priority CWE Catalog when the security
  agent template adds them.
- Add eval-specific verdict examples only when fixtures need the vocabulary.
