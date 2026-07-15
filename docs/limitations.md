# Known limitations and design boundaries

1. **Temporary allows are global for the resolver.** The request source controls who may create a grant, not which clients can consume the resulting exact-hostname allowance.
2. **DNSBL only.** The MVP does not create pfBlockerNG IP-alias exceptions. A resolved destination can still be blocked by firewall policy.
3. **Exact hostname dependencies are manual.** Modern sites can need multiple API/CDN/login hostnames.
4. **TLD/wildcard blocks may win.** An exact subdomain allow may not override a wildcard-blocked parent.
5. **Block pages are opportunistic.** HTTPS, HSTS, null responses, applications, and embedded resources can prevent display.
6. **Blacklist enforcement is feed-driven.** Portal rows are not active until pfBlockerNG is configured to download the protected feed.
7. **Single application replica.** SQLite and the in-process scheduler are designed for one active portal container.
8. **HA application is best-effort.** Multiple pfSense targets are updated independently, not transactionally.
9. **No account recovery UI.** TOTP/password recovery requires controlled database or administrative recovery procedures.
10. **No guest status page.** Guests without email have no later feedback channel.
11. **No CAPTCHA.** Private-network rate limiting is the initial abuse control.
12. **No automatic domain reputation service.** Approval remains a human decision.
13. **No automatic TLS issuance.** Certificate strategy is deployment-specific and documented with examples.
14. **Package internals can change.** The helper targets the config/reload behavior found in pfSense CE 2.7.2-era pfBlockerNG packages and refuses writes when the compatibility probe fails.
