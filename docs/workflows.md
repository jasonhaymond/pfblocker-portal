# Request, notification, and approval workflows

## Staff: temporary access

1. The staff member opens the standalone portal or arrives from the DNSBL block page.
2. The portal requires requester name and website. Email and reason are optional.
3. The input is normalized to one exact hostname. Schemes, paths, query strings, fragments, embedded credentials, raw IP addresses, and malformed labels are rejected or removed.
4. The portal checks the source address is in a staff subnet.
5. The portal enforces the per-IP hourly limit and duplicate cooldown.
6. A request record and five-hour temporary grant are created.
7. Desired state is synchronized to pfSense.
8. The requester receives a private status URL. An email is also sent when supplied.
9. Administrators receive an immediate notification.
10. At expiration, the scheduler deactivates the grant and synchronizes the reduced desired state.

Button wording is deliberately consistent:

- **Temporary access for 5 hours**
- **Request permanent access**

## Staff: permanent request with immediate access

The permanent button performs the same validation and immediate five-hour exact-hostname grant, then leaves the request in `pending` status.

Administrator decisions:

- **Approve permanently**: creates a permanent exact-hostname allow grant.
- **Reject**: records a reason. A security rejection immediately revokes related temporary grants; an ordinary rejection lets the current temporary period expire.
- **Request information**: moves the request to `needs_information` and notifies the requester when email exists.
- **Extend temporary access**: creates or extends an expiring grant by the chosen number of hours.
- **Revoke**: disables grants and resynchronizes policy.

The app never automatically broadens an exact hostname to its parent or wildcard. If exact allowance cannot override TLD blocking, the administrator must review and make any broader pfBlockerNG change manually.

## Guest request

1. Guest opens the block-page link or guest request endpoint.
2. Requester name and website are required; email and reason remain optional.
3. Source must be in a guest subnet.
4. The request is stored pending.
5. No temporary grant is created.
6. The guest sees only a generic submission receipt.
7. Guest clients cannot open staff status pages or administrator routes.
8. Administrators receive the normal immediate notification and may approve the exact hostname globally.

Because guest email is optional and status access is deliberately disabled, a guest who supplies no email receives no later decision notice. This is intentional MVP behavior, not a mysterious email failure.

## Duplicate behavior

The default duplicate cooldown is ten minutes. Matching recent requests from the same source address and hostname are merged:

- duplicate count increases,
- missing email/reason fields may be filled,
- a temporary request can be promoted to permanent,
- grants remain separate logical records where their expirations differ,
- effective DNS policy contains each hostname only once.

## “Site still blocked” workflow

A staff status page includes a follow-up form. The requester enters the next blocked hostname shown by the browser, application, or diagnostics. A linked permanent request is created and receives the standard immediate temporary grant.

This is intentionally manual in the MVP. Automatically harvesting every hostname contacted by a browser would also collect analytics, advertisements, and unrelated background traffic, which is less “dependency detection” and more “approve the modern web in bulk.”

## Manual domain workflow

A full administrator may create an exact hostname entry without an existing request:

- manual allow, permanent or expiring,
- manual block, permanent or expiring,
- required operational notes are strongly recommended,
- wildcard, raw IP, and CIDR input is rejected by hostname validation.

The block side is implemented as a protected feed. The allow side is synchronized through the restricted helper.

## Notifications

Immediate administrator events include:

- new request,
- integration application failure,
- approval/rejection/information request,
- manual grant/revocation,
- notification test.

Requester email, when present, includes the decision and staff status URL. Guest messages omit status access.

A daily summary is sent once during the configured local hour and includes pending/needs-information requests. See [notifications.md](notifications.md).
