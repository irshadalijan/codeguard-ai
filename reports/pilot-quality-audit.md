# Pilot v0.1 quality audit

Audited all 120 records against their siblings, 40 findings, and the supplied evidence lines. This is a static engineering review. The original data and its pending review statuses are preserved.

| Check | Observation |
| --- | --- |
| Code realism | Every record uses declarations, types, or constant descriptions. None contains the function body that would perform the claimed check or effect. Six families include a second file. |
| Source of the label | All 40 families change natural-language context across siblings. In 35 families the snippets are exactly the same in all three rows. The five exceptions are invoice tenancy, report ordering, upload bytes, receipt projection, and startup secret fallback. Their snippets still omit the implementation that enforces the control. |
| Evidence | All 40 finding spans resolve to a supplied line. The anchors locate a relevant interface, seam, or policy hint. They generally cannot prove that the control is present or absent. |
| Taxonomy and severity | The CWE descriptions usually fit the scenario as narrated. The code leaves the root cause, reachable behavior, and impact unconfirmed. Treat every severity as a draft and omit a CWE when the evidence only supports a broader category. Broad CWE-20, CWE-200, and CWE-400 instances need particular mapping review. |
| Remediation | Most fixes describe relevant control classes. Without concrete call sites, they cannot reliably identify where to change the application or verify that a fix covers the path. |
| Shortcut risk | The supplied prose often explicitly says a control is missing, present, or unknown. The trigram “are not supplied” appears in five abstention records and no other statuses. Different domains and frameworks coexist with this common construction pattern. |

MITRE's detailed entries help distinguish an observed defect from an impact category. A generic mapping is especially weak when the implementation is unavailable. [CWE-20](https://cwe.mitre.org/data/definitions/20.html) · [CWE-200](https://cwe.mitre.org/data/definitions/200.html) · [CWE-400](https://cwe.mitre.org/data/definitions/400.html)

## Family findings

Each row covers the finding, protected, and insufficient-context siblings. The review describes why the relevant code alone cannot decide among them.

| Family | Evidence and label check |
| --- | --- |
| issuer-boundary | Optional issuer field shows a contract. The trusted issuer and actual verifier behavior come from prose. |
| audience-routing | Resolver declaration cannot establish which audience is enforced. |
| expiry-enforcement | Cache expiry type does not show session acceptance or expiry enforcement. |
| key-provenance | Union of key origins does not show which origins a verifier trusts. |
| machine-login | Adapter mode says nothing about proof of identity. Privileged impact needs an observed granting path. |
| session-rotation | Store method signature cannot show reuse or rotation of the previous identifier. |
| logout-revocation | Declaration leaves store revocation unresolved. |
| invoice-tenancy | The changed selector declarations suggest scope. Verify the actual query predicate and owner identity. |
| archive-role | A permission enum and binding type do not prove how the router applies it. |
| ledger-field-update | DTO and projection types do not show which fields survive the permission check. |
| export-download | The authorization method is declared. Its call site and owner comparison are missing. |
| shared-cache | Key signature does not show actual namespace or whether authorization precedes lookup. |
| staff-delegation | Type admits a scope hint. Lookup, lifetime, actor binding, and permission enforcement are absent. |
| report-sharing | Metadata describes an update seam. The owner policy and visibility assignment are outside the snippet. |
| search-query | Query-plan fields suggest binding. No mapping from caller data to the actual statement is shown. |
| report-ordering | Protected sibling narrows the declared selector. Runtime conversion into an identifier remains unseen. |
| document-filter | Filter shape and compiler type do not show selector construction. |
| process-dispatch | Worker configuration declaration cannot establish a command/data boundary. |
| structured-audit | Sink type shows the untrusted field. Serialization and record boundaries are absent. |
| preview-render | View mode type does not select escaping or rendering behavior. |
| directory-search | Lookup configuration lacks the LDAP builder and its choice of encoding. |
| page-window | Schema function declaration says nothing about bounds or allocation. |
| upload-bytes | Type difference between siblings does not prove size enforcement before buffering. CWE-400 also needs the resource boundary. |
| relative-export | Base-directory metadata cannot demonstrate normalized containment at the I/O boundary. |
| date-range | Range-parser type cannot prove ascending dates or duration limits. |
| webhook-destination | Delivery policy is named, while actual destination selection and egress rules are omitted. |
| discount-range | Bounds field is symbolic. The source of the discount and applied validation are unseen. |
| archive-entry-budget | Optional limit type does not reveal configured expanded bytes or entry count. |
| exception-details | Public error type does not show the actual serialization. |
| receipt-projection | Protected declaration narrows a view. Neither serializer body is provided. |
| request-logging | Redactor interface leaves active configuration and output fields unknown. |
| public-profile-cache | Proxy-policy metadata cannot establish response cache headers or cache partitioning. |
| analytics-minimization | Output contract names projected fields. It does not show which payload reaches analytics. |
| monitoring-endpoint | Declaration does not establish the externally visible route or response shape. |
| signing-key-source | Key-origin choice is symbolic. No embedded or duplicated key is shown. |
| tls-peer-policy | Boolean field declarations do not resolve effective production verification. |
| startup-secret-fallback | Protected type narrows allowed values. Startup behavior and effective deployed fallback are absent. |
| public-dev-console | Feature-flag metadata cannot show production registration or external exposure. |
| secrets-in-build | Projection interface does not show which settings are bundled or how credentials are separated. |
| cookie-deploy-policy | Optional Secure property is a type, while transport and effective flags are external. |

## Disposition

Retain v0.1 for development and shortcut diagnostics. Use v0.2 to review concrete implementation and narrow evidence, and reserve the final evidence claim for an independent package. The v0.1 audit never changes the source or approves a label. [v0.2 comparison](pilot-v0.2-report.md)
