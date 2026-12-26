# REST API Design and Review

Use this reference to design or review an HTTP contract that clients you do not control will call. It distills the Microsoft REST API Guidelines, which today are two documents: the Azure guidelines and the Microsoft Graph guidelines.

The sharpest lens is the second version. Most rules here exist so that a client written today still works after you add a field, a page, or an enum value. For each part of the contract, ask what happens to that client when it changes.

## When It Applies

Apply it to a new or changed HTTP endpoint, payload, header, status code, or error with outside callers. The language of the service does not matter.

Skip it for an in-process interface, a gRPC or message contract, and a private endpoint that ships in the same deployment as its only client. For the model behind the contract, use the `domain-design` skill first. For a .NET library surface, use `dotnet-api-design.md` beside this file.

## Precedence

1. Compatibility of a contract that is already public. Azure states this outright: do not break a released API to satisfy the guidelines or a linter.
2. The house style that the service or its organization already uses.
3. The shared principles below.
4. Azure or Graph specifics, only when you build for that platform or have no style yet.

## Pick One House Style

Azure and Graph disagree. Neither is "the Microsoft rule". Pick one column for the whole service and do not mix them.

| Topic | Azure | Microsoft Graph |
|---|---|---|
| Version | Required `api-version` query parameter with a date, `-preview` suffix for previews, no version in the path | `v1.0` and `beta` endpoints. Version single elements, for example with a `_v2` suffix |
| Update | PATCH with JSON Merge Patch, and PUT for a whole replace | PATCH. PUT is discouraged for updates |
| Create | PUT or PATCH to a client-chosen URL preferred, POST allowed if idempotent | POST to the collection, and also PATCH as an upsert |
| Query options | `filter`, `orderby`, `skip`, `top`, with no `$` prefix | OData names with `$` |
| Page size and total cap | `maxpagesize` limits one page. `top` limits the total across all pages | A `maxpagesize` preference requests a page size, which the server should honor when it is below its default. `$top` with `$skip` limits the results |
| Next page link | `nextLink` | `@odata.nextLink` |
| Total count | Discouraged, because it can be expensive | `$count` is recommended |
| Error code | A specific code in `error.code`. An Azure service also repeats it in the `x-ms-error-code` header | The status name in camel case in `error.code`, and the specific code in `innererror` |

Headers that start with `x-ms-`, the `azure-deprecating` header, and the review boards belong to Azure. Do not copy them into another product. A service that already returns problem details (RFC 9457) keeps that shape.

The old single `Guidelines.md` at the root of the source repository is deprecated. Do not cite it.

## Shared Principles

### Resources and URLs

- Name resources with nouns and collections with plurals. Use one casing for all JSON names.
- Use an action, a POST to a verb, only when no standard method fits.
- Return absolute URLs in one consistent form, whatever URL the client used.
- Treat an identifier as an opaque, case-sensitive string.

### Methods and retries

- Make every operation safe to retry, POST included. Azure requires this, and it is sound advice in either style. A client that times out cannot know if the first call worked. Accept a client-chosen ID, or an idempotency key.
- A create returns 201 with the resource and its URL.
- Remember what PUT means. A client that knows only version 1 and sends a PUT resets every field that version 2 added. Prefer PATCH for updates, with JSON Merge Patch in the Azure style.
- DELETE of a resource that is already gone returns 204, not 404 (Azure).
- Honor `If-Match` and return an `ETag` when two clients can update the same resource. Without it, the last writer wins without a warning.

### Input

- Reject what you do not understand with 400: an unknown JSON field, an unknown query parameter, a bad value (Azure). A field that you ignore today becomes a break when you give it a meaning.
- Do not reject an unknown header. Proxies and tracing add them.
- State the limits of each string: length, allowed characters, case sensitivity.

### Output

- Return the same schema from GET, PUT, and PATCH on one resource.
- Wrap a list in an object with an array field. A bare top-level array cannot gain a sibling field.
- Leave out a field that has no value instead of sending `null` (Azure). In a merge patch, `null` means delete.
- Never return a secret from GET.
- Send dates in JSON and query strings as RFC 3339. Headers use the HTTP date format. Put the unit in the name of a numeric duration, such as `timeoutInSeconds`. Graph prefers its Duration type over a number.
- Keep integers within the range that a JSON number carries exactly in every client language.

### Lists

- Page from the first release if the list can ever grow. Adding server paging later is a break, because old clients read page one and stop.
- Return an absolute link to the next page that carries every query parameter the service needs to serve it. Leave the link out on the last page.
- Say in the documentation that items can repeat or go missing when data changes between pages.
- Apply the same filter and order to every page. End the sort with a unique key, so items with equal values keep one order.

### Enums

- Make an enum extensible from the first release unless the set can never change. In Azure, use an extensible string enum. In Graph, end the enum with the `unknownFutureValue` member. Document that new values can appear.
- Never remove a value.

### Errors

- Give each failure that a client can act on a stable, documented code. The code is part of the contract. The message is for people and can change.
- Put data values in their own fields, so that nobody parses the message.
- Send the back-off time in the `Retry-After` header, where clients look for it.
- Return 403 when the caller lacks access. Return 404 instead when a 403 would reveal that the resource exists.
- Return 429 when the client exceeds its limit, and 503 when the service itself is overloaded.

### Long operations

- If the 99th percentile takes more than 1 second and the client must wait for the result, return a status monitor to poll (Azure). Start it with 202 for a delete or an action on a resource. For an action with no related resource, the client sends a PUT to an operation URL and the service returns 201.
- Validate as much as possible before you accept the work.
- Do not make PATCH a long operation (Azure).

## Is This Change a Break?

| Change | Break? |
|---|---|
| Add an optional response field, or an optional request field whose default keeps the old behavior | No, if clients were told to ignore unknown response fields |
| Add a value to an enum documented as extensible | No. In Graph, only when the value comes after the sentinel member and the service applies the `unknownFutureValue` rules: send it in place of the new value to each client that did not opt in with `Prefer: include-unknown-enum-members`, ignore it in a PATCH, reject it with 400 in a POST, a PUT, or an upsert, and reject the new value with 400 from a client that did not opt in |
| Add a value to a closed enum | Yes |
| Add a required field, parameter, or header | Yes |
| Make an optional field required | Yes |
| Make a required field optional | In a response, yes: clients rely on the field. In a request, old calls still work, but Azure counts it as a break too |
| Rename or remove a field, or change its type | Yes |
| Change an error code or a success status code | Yes |
| Add a top-level error code | Treat it as one. Azure says to do it only with a new version |
| Add server paging to an existing list | Yes |
| Tighten validation, a rate limit, or a required permission | Yes, with no schema difference to show it |
| Add much latency | Yes, by the Graph definition |
| Reorder properties, or change the format of new opaque IDs | No, if every ID already issued still works |

A break needs a new version, with the old version unchanged beside it for a published period. There are two exceptions. In Azure, a security or compliance fix can break the old version after approval, ample notice to clients, and a long deprecation period. Graph allows breaks on its beta endpoint. After a break in its GA version, Graph supports the old element for at least 36 months, or 24 months when it can show that nobody uses it. A schema diff tool finds the rows that touch the schema. It cannot find the others.

## Reviewing a Change

1. Read the contract first: the OpenAPI diff, or sample requests and responses if there is no OpenAPI file. Read the handler second.
2. Decide what is already public. That sets the severity.
3. Run three thought experiments: the client retries after a timeout, two clients update at once, and a version 1 client meets version 2 data.
4. Report each finding with the request, the response, and the client that suffers.

| Situation | Severity |
|---|---|
| A break of a public contract with no new version and no exception above | Blocks the merge |
| A secret in a GET response, a secret in any response that does not have to issue it, or a 403 that reveals a hidden resource | Blocks the merge |
| A new contract that cannot evolve: a bare array, a growable list without paging, a closed enum for a changeable set, an operation unsafe to retry | Fix before it ships |
| A public contract that violates a guideline | Note it. Do not change it. |
| A new endpoint that uses the other house style | Match the service |

## Quick Self-Review

- Did you pick one house style and name it?
- Can a client safely retry every call?
- Can every list, enum, and object that may change grow without a break?
- Are the error codes documented and stable?
- Did you check behavior changes that no schema diff shows?

If any answer is "no" or "not sure," fix it before the contract is public.

## Source

This is a distillation in this repository's own words, not a copy.

- [microsoft/api-guidelines](https://github.com/microsoft/api-guidelines) at commit 1c58ca7f1eb51768cb4e21facd6ce0154ee4db64 (2026-10-30), CC BY 4.0: `azure/Guidelines.md`, `azure/VersioningGuidelines.md`, `graph/GuidelinesGraph.md`, `graph/articles/collections.md`, and `graph/patterns/evolvable-enums.md`.
- Where only one of the two documents states a rule and the other could differ, the rule names its source.
