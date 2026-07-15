# Security policy

Do not open a public issue containing credentials, private network details, SSH keys, SMTP passwords, request data, or firewall configuration exports.

Report vulnerabilities privately through GitHub Security Advisories when the repository is hosted on GitHub.

## Supported versions

Only the latest tagged release is supported during the initial project stage.

## Security assumptions

- The portal is reachable only from explicitly allowed private networks.
- Administrator routes are additionally limited to staff subnets.
- The application connects directly to clients unless trusted-proxy support is deliberately enabled.
- The pfSense SSH key is restricted to the supplied forced-command helper.
- The helper refuses unknown actions, validates every hostname, and synchronizes complete desired state rather than executing arbitrary shell input.
- Production secrets are mounted through Docker secrets and are never committed.
