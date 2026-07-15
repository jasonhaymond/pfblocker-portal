# DNS-over-HTTPS and DNS bypass checklist

The portal assumes clients use pfSense/Unbound. Blocking external UDP/TCP 53 is necessary but does not stop DNS-over-HTTPS, DNS-over-TLS, VPN tunnels, browser secure-DNS modes, or applications with embedded resolvers.

## Baseline

- Allow client DNS only to approved internal resolver addresses.
- Block outbound UDP/TCP 53 from client VLANs to other destinations.
- Block outbound TCP 853 unless an approved DoT design exists.
- Ensure DHCP and static documentation point to pfSense.
- Review IPv6 DNS paths before enabling IPv6.

## DoH review

- Inventory managed browsers and operating systems.
- Use browser/enterprise policy to disable or pin secure DNS where appropriate.
- Review pfBlockerNG feeds/categories for known public resolver hostnames and addresses.
- Consider firewall aliases for known DoH providers, understanding addresses can change and shared hosting can create collateral damage.
- Inspect DNS and firewall logs for clients contacting known resolver endpoints.
- Test Chrome, Edge, Firefox, Android Private DNS, iOS encrypted DNS profiles, and security software separately.
- Document approved exceptions such as endpoint security products that require their own resolver.

## Validation

From each VLAN:

1. ordinary DNS to pfSense works,
2. direct DNS to a public resolver fails,
3. DoT fails unless approved,
4. browser secure DNS cannot silently bypass policy,
5. portal allow/block behavior is visible through the client’s actual resolver path.

DoH control remains a pfSense/network-management responsibility. The portal documents and observes policy; it does not attempt to become endpoint management software as a side hobby.
