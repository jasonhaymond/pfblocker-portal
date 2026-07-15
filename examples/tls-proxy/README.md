# Optional same-host TLS proxy example

This example uses Nginx with certificate and key files already obtained through a publicly trusted DNS-01 process. It does not automate certificate issuance because DNS provider APIs differ.

1. Create `certs/fullchain.pem` and `certs/privkey.pem`.
2. Copy `nginx.conf.example` to `nginx.conf` and replace the hostname.
3. Add to `.env`:

```dotenv
APP_PUBLIC_URL=https://unblock.example.org
PORTAL_BIND_IP=127.0.0.1
APP_TRUSTED_HOSTS=unblock.example.org,localhost,127.0.0.1
APP_TRUST_PROXY_HEADERS=true
APP_TRUSTED_PROXY_SUBNETS=172.30.91.2/32
```

4. Start with both Compose files:

```bash
docker compose -f compose.yml -f examples/tls-proxy/compose.proxy.yml up -d
```

The fixed proxy address lets the application trust client-IP headers from one exact source. Binding the base application port to `127.0.0.1` prevents direct network access to HTTP port 8080 while still allowing host-side diagnostics. Change the example subnet if it conflicts with existing Docker networks.
