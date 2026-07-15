# pfBlocker Portal deployment guide

**Follow this document from top to bottom for a new deployment.** You do not need to jump between the other documentation pages. Links to reference material appear only where they are useful after the basic installation is working.

The safest deployment path is:

1. Start the portal over private HTTP in **mock mode**.
2. Create and test the administrator account.
3. Install the restricted helper on pfSense.
4. Test the forced SSH command directly.
5. Switch the portal to live SSH integration.
6. Configure the pfBlockerNG block page and optional blacklist feed.
7. Add HTTPS and complete final acceptance testing.

Do not enable live integration before the mock-mode tests and pfSense backup are complete. Firewalls are remarkably intolerant of improvisation.

---

## Before you begin

Write down these deployment values. The examples in this guide use the values shown in parentheses.

| Value | Your value | Example |
|---|---|---|
| Portal host IP |  | `192.168.1.50` |
| pfSense IP |  | `192.168.1.1` |
| Staff subnet |  | `192.168.1.0/24` |
| Guest subnet |  | `192.168.3.0/24` |
| Final portal hostname |  | `unblock.example.org` |
| GitHub owner/account |  | `your-github-name` |
| Administrator email |  | `admin@example.org` |

This guide refers to these as:

```text
<PORTAL_IP>
<PFSENSE_IP>
<STAFF_SUBNET>
<GUEST_SUBNET>
<PORTAL_HOSTNAME>
<GITHUB_OWNER>
```

Replace the placeholders with your real values. Do not type the angle brackets.

### Required software on the portal host

Use one of these supported host arrangements:

- **Windows 10/11:** Docker Desktop using Linux containers, Git, and Windows OpenSSH Client.
- **macOS:** Docker Desktop, Git, and the built-in OpenSSH tools.
- **Linux:** Docker Engine with Docker Compose v2, Git, OpenSSH client tools, and Python 3.
- **Raspberry Pi:** 64-bit Linux, Docker Engine with Compose v2, Git, OpenSSH, and Python 3. Use reliable storage rather than a heavily used microSD card.

Verify the required commands:

```bash
docker --version
docker compose version
git --version
ssh -V
```

On Linux/macOS also verify:

```bash
python3 --version
```

The portal host needs a static address or DHCP reservation. Its clock, pfSense, and the phone running your authenticator app must all use reliable time synchronization.

---

# Part 1: Prepare the repository

## Step 1: Extract the source ZIP

Extract `pfblocker-portal.zip` into a normal local folder. Do not place a production deployment inside OneDrive, Dropbox, iCloud Drive, or another service that may rewrite permissions or lock the SQLite database at exciting moments.

Open a terminal or PowerShell window in the extracted `pfblocker-portal` directory.

Verify that these files exist:

```text
README.md
DEPLOYMENT.md
compose.yml
.env.example
pfsense/
scripts/
```

## Step 2: Create the public GitHub repository

This step is recommended but does not have to be completed before local testing.

1. In GitHub, create a new **public** repository named `pfblocker-portal`.
2. Do **not** initialize it with a README, `.gitignore`, or license. Those files are already included.
3. In the extracted project directory, run:

```bash
git init
git add .
git status
git commit -m "Initial pfBlocker Portal import"
git branch -M main
git remote add origin git@github.com:<GITHUB_OWNER>/pfblocker-portal.git
git push -u origin main
```

Before committing, `git status` must **not** show any of these deployment files:

```text
.env
secrets/
data/
backups/
*.key
*.pem
*.crt
*.sqlite3
```

Those paths are already covered by `.gitignore`. Still check, because blindly trusting a secret-handling workflow is how public repositories acquire personality.

If you use an HTTPS Git remote instead of SSH:

```bash
git remote add origin https://github.com/<GITHUB_OWNER>/pfblocker-portal.git
```

## Step 3: Decide how the Docker image will be obtained

For the first deployment, build locally. This avoids waiting for a GitHub release image.

Add this line to `.env` later:

```dotenv
PORTAL_IMAGE=pfblocker-portal:local
```

After you create a tagged GitHub release, the included workflow can publish AMD64 and ARM64 images to:

```text
ghcr.io/<GITHUB_OWNER>/pfblocker-portal
```

That is optional for the initial installation.

---

# Part 2: Initialize the deployment

## Step 4: Run the initialization script

The script creates `.env`, local storage, secrets, a dedicated SSH key, and a pinned-host-key file.

### Linux or macOS

```bash
chmod +x scripts/init-deployment.sh
./scripts/init-deployment.sh <PFSENSE_IP>
```

Example:

```bash
./scripts/init-deployment.sh 192.168.1.1
```

### Windows PowerShell

Run PowerShell in the project directory:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\init-deployment.ps1 -PfSenseHost <PFSENSE_IP>
```

Example:

```powershell
.\scripts\init-deployment.ps1 -PfSenseHost 192.168.1.1
```

The following local files and directories should now exist:

```text
.env
data/
secrets/app_secret_key
secrets/blacklist_feed_token
secrets/pfsense_ssh_key
secrets/pfsense_ssh_key.pub
secrets/pfsense_known_hosts
secrets/smtp_password
secrets/webhook_secret
```

Do not commit or share these files.

### Linux/macOS permission check

```bash
chmod 700 data secrets
chmod 600 secrets/*
```

## Step 5: Edit `.env` for the first mock-mode launch

Open `.env` in a text editor. For the first launch, use the portal host IP and plain HTTP. Replace the example IPs with your actual addresses.

```dotenv
APP_PUBLIC_URL=http://<PORTAL_IP>:8080
PORTAL_BIND_IP=0.0.0.0
APP_TRUSTED_HOSTS=<PORTAL_IP>,localhost,127.0.0.1
APP_STAFF_SUBNETS=<STAFF_SUBNET>
APP_GUEST_SUBNETS=<GUEST_SUBNET>
APP_TEMPORARY_ACCESS_HOURS=5
APP_RATE_LIMIT_PER_IP_HOUR=20
APP_DUPLICATE_COOLDOWN_MINUTES=10

APP_INTEGRATION_MODE=mock
PFSENSE_HOSTS=<PFSENSE_IP>
PFSENSE_SSH_USER=admin

PORTAL_IMAGE=pfblocker-portal:local
```

With your current planned network, those lines would be:

```dotenv
APP_PUBLIC_URL=http://192.168.1.50:8080
PORTAL_BIND_IP=0.0.0.0
APP_TRUSTED_HOSTS=192.168.1.50,localhost,127.0.0.1
APP_STAFF_SUBNETS=192.168.1.0/24
APP_GUEST_SUBNETS=192.168.3.0/24
APP_INTEGRATION_MODE=mock
PFSENSE_HOSTS=192.168.1.1
PORTAL_IMAGE=pfblocker-portal:local
```

Leave these disabled during the first launch:

```dotenv
SMTP_ENABLED=false
WEBHOOK_ENABLED=false
```

Do not put the application secret, SSH private key, SMTP password, or webhook secret directly in `.env`. They are loaded from the files under `secrets/`.

## Step 6: Add temporary firewall access to the portal host

Before starting the container, make sure your network permits:

| Source | Destination | Port | Purpose |
|---|---|---:|---|
| Staff subnet | Portal host | TCP 8080 | Initial portal testing and administration |
| Guest subnet | Portal host | TCP 8080 | Guest request form testing |
| Portal host | pfSense | TCP 22 | Restricted SSH helper |

Do not expose TCP 8080 from the Internet.

The application itself restricts administrator and staff-status routes to the staff subnet, but firewall rules should also limit access. Multiple layers are tedious until the day one of them matters.

---

# Part 3: Start and test the portal in mock mode

## Step 7: Build and start the container

Run:

```bash
docker compose up -d --build
```

Check the container:

```bash
docker compose ps
docker compose logs --tail=100 portal
```

The `portal` service should show as running and eventually healthy.

### Check the health endpoint

Linux/macOS:

```bash
curl http://<PORTAL_IP>:8080/health/ready
```

Windows PowerShell:

```powershell
Invoke-WebRequest http://<PORTAL_IP>:8080/health/ready
```

A successful response confirms that the application and database started.

If the container does not start:

```bash
docker compose logs portal
```

Do not proceed until the container is healthy.

## Step 8: Create the first administrator

From a device on the **staff subnet**, open:

```text
http://<PORTAL_IP>:8080/setup
```

Example:

```text
http://192.168.1.50:8080/setup
```

Complete the form:

1. Enter an administrator username.
2. Enter a password of at least 12 characters.
3. Add the displayed TOTP secret to an authenticator app.
4. Enter the current authenticator code.
5. Create the account.

Save the TOTP secret in your password manager. After the administrator exists, the setup route disables itself.

Administrator login:

```text
http://<PORTAL_IP>:8080/admin/login
```

## Step 9: Confirm the default portal settings

Log in, then open:

```text
Admin > Settings
```

Confirm:

- Portal name is correct.
- Public URL is `http://<PORTAL_IP>:8080` for now.
- Staff subnet is correct.
- Guest subnet is correct.
- Temporary access is `5` hours.
- Rate limit is `20` requests per client per hour.
- Integration mode is **Mock**.
- pfSense host is correct.

Click **Save settings** if you change anything.

Important: `.env` seeds the database only during first startup. After that, normal operational settings should be changed in **Admin > Settings**. Some low-level settings, such as SSH key file paths and trusted hosts, still require `.env` and a container restart.

## Step 10: Test the staff workflow in mock mode

From a staff-network device, open:

```text
http://<PORTAL_IP>:8080/request
```

Before submitting a request, look at the **Client address** shown at the bottom of the staff form. It must be the real staff-device address in `<STAFF_SUBNET>`, not the portal host, a Docker gateway, or another NAT address. The subnet policy depends on this value. If the address is not preserved, stop and move the deployment to a Linux Docker host or place it behind a trusted proxy that preserves the actual client address.

Submit these tests:

1. **Temporary access for 5 hours** for a harmless hostname.
2. **Request permanent access** for a different harmless hostname.
3. Open the private status link shown after submission.
4. Log into the administrator dashboard and confirm both requests appear.
5. Approve, reject, extend, and revoke test entries as appropriate.

Mock mode records the workflow but does not change pfSense.

Before enabling live integration, remove or revoke all mock-mode test grants under:

```text
Admin > Domains
```

This ensures the first live synchronization starts with an empty portal-managed allow list.

## Step 11: Test the guest workflow

From a device on `192.168.3.0/24` or your configured guest subnet, open:

```text
http://<PORTAL_IP>:8080/request
```

Confirm that the guest can only:

- enter a required name,
- optionally enter email and reason,
- submit **Request access**.

Confirm that the guest cannot access:

```text
/admin
/setup
/status/anything
```

The guest should receive a simple submission confirmation but no status portal.

---

# Part 4: Prepare pfSense

## Step 12: Back up pfSense and confirm recovery access

In pfSense:

1. Open **Diagnostics > Backup & Restore**.
2. Download a full configuration backup.
3. Confirm you have console access or another administrative method if SSH or the package configuration is damaged.
4. Record the installed pfSense and pfBlockerNG package versions.

Do not skip the backup because “it is only one helper.” History has heard that sentence before.

## Step 13: Enable SSH on pfSense

In pfSense:

1. Open **System > Advanced**.
2. Open the **Admin Access** tab.
3. Enable **Secure Shell**.
4. Prefer key-based SSH authentication.
5. Save and apply changes.

Verify from the portal host using your normal administrative credentials:

```bash
ssh admin@<PFSENSE_IP>
```

If pfSense displays its console menu, SSH is working. Exit after the test.

## Step 14: Copy the helper files to pfSense

Run from the project directory on the portal host.

### Linux, macOS, or Windows PowerShell with OpenSSH

```bash
scp -r pfsense admin@<PFSENSE_IP>:/tmp/pfblocker-portal
```

Then connect:

```bash
ssh admin@<PFSENSE_IP>
```

At the pfSense console menu, choose:

```text
8) Shell
```

Then run:

```sh
cd /tmp/pfblocker-portal
chmod +x install-helper.sh
./install-helper.sh
```

The installer should create:

```text
/usr/local/sbin/pfblocker-portal-helper.php
/usr/local/www/pfblockerng/www/pfblocker-portal-blockpage.php
/usr/local/etc/pfblocker-portal.conf
/var/db/pfblocker-portal/
```

Test the helper locally from the pfSense shell:

```sh
echo '{}' | /usr/local/sbin/pfblocker-portal-helper.php probe
```

The response should be JSON and should report whether the installed pfBlockerNG build is compatible.

Exit the shell and SSH session:

```sh
exit
exit
```

## Step 15: Add the portal’s forced-command SSH key

On the portal host, display the public key.

Linux/macOS:

```bash
cat secrets/pfsense_ssh_key.pub
```

Windows PowerShell:

```powershell
Get-Content secrets\pfsense_ssh_key.pub
```

The output starts with `ssh-ed25519`.

Create one complete authorized-key line by placing this forced-command prefix before the public key:

```text
command="/usr/local/sbin/pfblocker-portal-helper.php",no-agent-forwarding,no-port-forwarding,no-pty,no-user-rc,no-X11-forwarding ssh-ed25519 AAAA... pfblocker-portal
```

In pfSense:

1. Open **System > User Manager**.
2. Edit the built-in `admin` user.
3. Find **Authorized SSH Keys**.
4. Append the complete forced-command line as its own line.
5. Do not remove your normal administrative key.
6. Save.

This key is privileged enough to update the DNSBL configuration, but it cannot open a shell, PTY, forwarding session, or agent session. Do not reuse it for normal administration.

## Step 16: Verify the pinned pfSense host key

The initialization script ran `ssh-keyscan` and stored the result in:

```text
secrets/pfsense_known_hosts
```

Display the captured fingerprint:

```bash
ssh-keygen -lf secrets/pfsense_known_hosts
```

From a trusted pfSense shell or console, display the firewall’s ED25519 host-key fingerprint:

```sh
ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

The fingerprints must match. If they do not match, stop and investigate. Do not solve host-key warnings by disabling verification.

If `secrets/pfsense_known_hosts` is empty, recreate it:

```bash
ssh-keyscan -H <PFSENSE_IP> > secrets/pfsense_known_hosts
```

Then compare the fingerprints again.

## Step 17: Test the forced helper from the portal host

### Linux/macOS

```bash
printf '{}' | ssh \
  -T \
  -i secrets/pfsense_ssh_key \
  -o BatchMode=yes \
  -o IdentitiesOnly=yes \
  -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile=secrets/pfsense_known_hosts \
  admin@<PFSENSE_IP> probe
```

### Windows PowerShell

```powershell
'{}' | ssh `
  -T `
  -i secrets/pfsense_ssh_key `
  -o BatchMode=yes `
  -o IdentitiesOnly=yes `
  -o StrictHostKeyChecking=yes `
  -o UserKnownHostsFile=secrets/pfsense_known_hosts `
  admin@<PFSENSE_IP> probe
```

Expected result:

- JSON is returned.
- `success` is `true`.
- `compatibility_ok` is `true`.
- The response identifies the pfSense and pfBlockerNG environment.

If the command opens a shell or console menu, the forced-command prefix was not installed correctly. Fix that before continuing.

---

# Part 5: Enable live integration

## Step 18: Ensure no test grants remain

In the portal, open:

```text
Admin > Domains
```

Revoke all temporary, permanent, or manual test entries created in mock mode.

The first live synchronization should contain zero portal-managed domains. Existing pfBlockerNG whitelist entries created outside this portal are preserved by the helper.

## Step 19: Switch the portal to Restricted SSH mode

In the portal:

1. Open **Admin > Settings**.
2. Under **pfSense integration**, change **Mode** to **Restricted SSH**.
3. Confirm the pfSense host list contains `<PFSENSE_IP>`.
4. Leave **compatibility override** disabled.
5. Click **Save settings**.
6. Immediately click **Probe pfSense compatibility**.

The probe button tests whichever integration mode is currently selected. It must therefore be set to **Restricted SSH** before running the real probe.

If the probe fails:

1. Change the integration mode back to **Mock**.
2. Save.
3. Review the returned error and `docker compose logs portal`.
4. Fix SSH, host-key, forced-command, or package compatibility problems.

Do not enable the compatibility override merely because the first probe hurt your feelings.

## Step 20: Perform the first empty synchronization

After a successful probe:

1. Open **Admin Dashboard**.
2. Click **Synchronize now**.
3. Confirm the integration status shows healthy.
4. In pfSense, inspect the pfBlockerNG custom whitelist and confirm no unexpected existing entries were removed.
5. Check pfSense configuration history for the portal synchronization entry.

If anything unexpected changed:

1. Switch the portal back to **Mock**.
2. Restore the pfSense configuration backup or configuration-history entry if needed.
3. Review `/var/db/pfblocker-portal/managed-state.json` on pfSense.

## Step 21: Run a controlled live allow test

Use a harmless exact hostname that you can temporarily block for testing. A safe method is:

1. In pfBlockerNG, temporarily add `www.example.com` to a custom DNSBL block list.
2. Run a DNSBL reload/update.
3. From a staff device, confirm it is blocked when resolving through pfSense.
4. In the portal, request **Temporary access for 5 hours** for `https://www.example.com`.
5. Confirm the portal reports successful integration.
6. Flush the client DNS cache or wait for the cached response to expire.
7. Confirm `www.example.com` resolves and loads.
8. In **Admin > Domains**, revoke the test grant.
9. Confirm the hostname becomes blocked again.
10. Remove the temporary test block from pfBlockerNG and reload DNSBL.

Useful client commands:

Windows:

```powershell
ipconfig /flushdns
nslookup www.example.com <PFSENSE_IP>
```

macOS:

```bash
sudo dscacheutil -flushcache
sudo killall -HUP mDNSResponder
nslookup www.example.com <PFSENSE_IP>
```

Linux using systemd-resolved:

```bash
sudo resolvectl flush-caches
nslookup www.example.com <PFSENSE_IP>
```

If the site is still blocked after the exact-hostname allow, check for:

- a different required hostname,
- a pfBlockerNG IP reputation block,
- wildcard/TLD blocking of the parent domain,
- a client or browser DNS cache,
- DNS-over-HTTPS bypassing pfSense,
- HTTPS/HSTS behavior.

---

# Part 6: Configure notifications

## Step 22: Configure SMTP

SMTP is optional, but it is the recommended first notification method.

You can configure it either before first boot in `.env` or afterward in **Admin > Settings**. For an existing deployment, use the portal settings page.

Enter:

- administrator recipient address,
- SMTP host and port,
- SMTP username,
- SMTP password,
- From address,
- Reply-to address,
- STARTTLS setting,
- daily-summary enabled/disabled,
- daily-summary hour.

Then click:

```text
Send test notification
```

If the test fails:

```bash
docker compose logs --tail=200 portal
```

For secret-file bootstrap instead of entering the password in the portal, place the SMTP password in:

```text
secrets/smtp_password
```

Then restart the container before the first database seed. After the setting exists in the database, edit it from the administrator portal.

## Step 23: Configure the optional generic webhook

In **Admin > Settings**:

1. Enable the generic webhook.
2. Enter the webhook URL.
3. Enter a signing secret.
4. Save.
5. Send a test notification.

The portal signs webhook payloads with HMAC-SHA256 when a signing secret is configured.

---

# Part 7: Configure the pfBlockerNG block page

## Step 24: Edit the block-page configuration on pfSense

Open a pfSense shell and edit:

```text
/usr/local/etc/pfblocker-portal.conf
```

Example:

```ini
PORTAL_URL="http://<PORTAL_IP>:8080"
STAFF_SUBNETS="<STAFF_SUBNET>"
GUEST_SUBNETS="<GUEST_SUBNET>"
TEMPORARY_HOURS=5
```

For your initial direct-HTTP deployment:

```ini
PORTAL_URL="http://192.168.1.50:8080"
STAFF_SUBNETS="192.168.1.0/24"
GUEST_SUBNETS="192.168.3.0/24"
TEMPORARY_HOURS=5
```

After HTTPS is configured, change `PORTAL_URL` to the final HTTPS URL.

## Step 25: Select the custom page in pfBlockerNG

In pfSense:

1. Open **Firewall > pfBlockerNG > DNSBL**.
2. Confirm DNSBL is using a web-server/VIP blocking mode where a custom page can be displayed.
3. Find the DNSBL webpage selection.
4. Select:

```text
pfblocker-portal-blockpage.php
```

5. Save.
6. Run **Force Reload - DNSBL** if the page or blocking-mode change requires it.

Expected buttons:

**Staff subnet**

- **Temporary access for 5 hours**
- **Request permanent access**

**Guest subnet**

- **Request access**

HTTPS, HSTS, null-blocked responses, embedded resources, and IP reputation blocks may not display the block page. Publish the normal portal URL as a bookmark as well.

## Step 26: Test both block-page experiences

From the staff network:

1. Open a known DNSBL-blocked hostname.
2. Confirm the staff buttons appear.
3. Confirm the blocked hostname is prefilled in the portal form.

From the guest network:

1. Open a known DNSBL-blocked hostname.
2. Confirm only **Request access** appears.
3. Confirm the guest cannot reach status or administrator pages.

---

# Part 8: Configure the optional administrator blacklist feed

The portal’s manual blacklist feature stores exact hostnames and serves them as a protected text feed. Complete this part only if administrators will use **Admin > Domains > Manual block**.

## Step 27: Obtain the feed token

The deployment token is stored in:

```text
secrets/blacklist_feed_token
```

Linux/macOS:

```bash
cat secrets/blacklist_feed_token
```

Windows PowerShell:

```powershell
Get-Content secrets\blacklist_feed_token
```

The feed URL is:

```text
http://<PORTAL_IP>:8080/feeds/blacklist.txt?token=<TOKEN>
```

After HTTPS is enabled, use:

```text
https://<PORTAL_HOSTNAME>/feeds/blacklist.txt?token=<TOKEN>
```

Treat the URL as a secret because possession of the token permits reading the block feed.

## Step 28: Add the feed to pfBlockerNG

In pfSense:

1. Open **Firewall > pfBlockerNG > DNSBL > DNSBL Groups**.
2. Create a dedicated group named `pfBlocker_Portal`.
3. Add the protected feed URL.
4. Configure it as an exact-domain feed without TLD aggregation or wildcard expansion.
5. Choose an update frequency suitable for your environment.
6. Save.
7. Force an update/reload.

Test:

1. In the portal, open **Admin > Domains**.
2. Add a temporary manual block for a harmless exact hostname.
3. Force the pfBlockerNG group to update.
4. Confirm the hostname is blocked.
5. Revoke the manual block.
6. Update pfBlockerNG again and confirm removal.

Manual block entries do not take effect until pfBlockerNG retrieves the feed.

---

# Part 9: Add HTTPS

## Step 29: Choose the HTTPS method

The recommended production arrangement is:

- a hostname under a public domain you control,
- internal DNS resolving that hostname to the private portal IP,
- a publicly trusted certificate obtained with DNS-01 validation,
- TLS terminated on the portal host or an existing reverse proxy.

Example:

```text
unblock.example.org -> 192.168.1.50
```

A public certificate avoids certificate warnings on guest devices while the firewall still prevents public Internet access to the portal.

### Create the internal DNS record in pfSense

When pfSense Unbound provides local DNS:

1. Open **Services > DNS Resolver**.
2. Open **Host Overrides**.
3. Add the host portion, domain, and portal IP.
4. Save and apply.

Example:

```text
Host: unblock
Domain: example.org
IP address: 192.168.1.50
```

From a client, verify:

```bash
nslookup <PORTAL_HOSTNAME> <PFSENSE_IP>
```

## Step 30: Use the included same-host Nginx TLS example

The included example expects that you already obtained a certificate using DNS-01.

Create the certificate directory:

```bash
mkdir -p examples/tls-proxy/certs
```

Place the files here:

```text
examples/tls-proxy/certs/fullchain.pem
examples/tls-proxy/certs/privkey.pem
```

Copy the Nginx configuration:

Linux/macOS:

```bash
cp examples/tls-proxy/nginx.conf.example examples/tls-proxy/nginx.conf
```

Windows PowerShell:

```powershell
Copy-Item examples\tls-proxy\nginx.conf.example examples\tls-proxy\nginx.conf
```

Edit `examples/tls-proxy/nginx.conf` and replace `unblock.example.org` with your hostname.

Update `.env`:

```dotenv
APP_PUBLIC_URL=https://<PORTAL_HOSTNAME>
PORTAL_BIND_IP=127.0.0.1
APP_TRUSTED_HOSTS=<PORTAL_HOSTNAME>,localhost,127.0.0.1
APP_TRUST_PROXY_HEADERS=true
APP_TRUSTED_PROXY_SUBNETS=172.30.91.2/32
```

Restart using both Compose files:

```bash
docker compose down
docker compose -f compose.yml -f examples/tls-proxy/compose.proxy.yml up -d --build
```

Confirm:

```text
https://<PORTAL_HOSTNAME>/health/ready
```

## Step 31: Update the database-backed public URL

Because the application settings were already seeded, changing `.env` is not enough.

After HTTPS starts:

1. Log in through `https://<PORTAL_HOSTNAME>/admin/login`.
2. Open **Admin > Settings**.
3. Change **Public URL** to `https://<PORTAL_HOSTNAME>`.
4. Save.
5. Send a test notification and verify links use HTTPS.

Also update on pfSense:

```text
/usr/local/etc/pfblocker-portal.conf
```

Set:

```ini
PORTAL_URL="https://<PORTAL_HOSTNAME>"
```

If the blacklist feed is configured, update its URL to HTTPS and force a feed update.

## Step 32: Replace temporary firewall rules

Recommended production rules:

| Source | Destination | Port | Action |
|---|---|---:|---|
| Staff subnet | Portal host | TCP 443 | Allow |
| Guest subnet | Portal host | TCP 443 | Allow |
| Other internal networks | Portal host | TCP 443 | Deny unless specifically needed |
| Portal host | pfSense | TCP 22 | Allow |
| pfSense | Portal host | TCP 443 | Allow when using blacklist feed |
| Internet | Portal host | Any | Deny |

Remove staff/guest access to TCP 8080 after HTTPS is confirmed.

---

# Part 10: Final acceptance checklist

Do not call the deployment complete until each item passes.

## Portal and account

- [ ] Portal loads over the final HTTPS hostname.
- [ ] Administrator login requires password and TOTP.
- [ ] `/setup` no longer permits creating another first administrator.
- [ ] Staff subnet can access the request form, status pages, and administrator login.
- [ ] Guest subnet can access only the guest request form.
- [ ] Other networks are rejected.

## Staff requests

- [ ] **Temporary access for 5 hours** creates an exact-hostname grant.
- [ ] **Request permanent access** creates a pending request and immediate five-hour grant.
- [ ] A second grant for the same hostname does not shorten an existing grant.
- [ ] Expired grants are removed automatically.
- [ ] **Site still blocked** allows the requester to submit another exact dependency hostname.

## Guest requests

- [ ] Guest can submit a request with required name.
- [ ] Email and reason remain optional.
- [ ] Guest receives no immediate access.
- [ ] Guest cannot view a status page.

## Administration

- [ ] Administrator receives immediate notifications when enabled.
- [ ] Daily summary arrives at the configured hour when pending requests exist.
- [ ] Approve, reject, request information, extend, revoke, manual allow, and manual block work.
- [ ] Security rejection removes temporary access immediately.
- [ ] Ordinary rejection lets the existing short grant expire normally.

## pfSense integration

- [ ] Compatibility probe passes with override disabled.
- [ ] Synchronization preserves pre-existing non-portal whitelist entries.
- [ ] Exact allow appears and disappears correctly.
- [ ] Integration errors are shown in the portal and logs.
- [ ] Forced SSH key cannot open a shell.
- [ ] pfSense configuration backup is stored safely.

## Block page and blacklist

- [ ] Staff block page shows the two staff actions.
- [ ] Guest block page shows only **Request access**.
- [ ] Direct portal bookmark is distributed because the block page cannot display for every block.
- [ ] Portal-managed blacklist feed works if enabled.

## Security

- [ ] `.env`, `data/`, `secrets/`, certificates, and database files are not committed to Git.
- [ ] Portal is not exposed to the public Internet.
- [ ] Direct external DNS is blocked as intended.
- [ ] DNS-over-HTTPS policy has been reviewed.
- [ ] Portal, pfSense, and authenticator device clocks are synchronized.
- [ ] A backup of the portal `data/` and `secrets/` directories exists.

---

# Routine operations

## View logs

```bash
docker compose logs -f portal
```

With the included TLS proxy:

```bash
docker compose -f compose.yml -f examples/tls-proxy/compose.proxy.yml logs -f
```

## Back up the portal

Linux/macOS:

```bash
chmod +x scripts/backup.sh
./scripts/backup.sh
```

Also back up these paths securely:

```text
data/
secrets/
.env
examples/tls-proxy/certs/   # when used
examples/tls-proxy/nginx.conf
```

## Update the portal

```bash
./scripts/backup.sh
./scripts/update.sh
```

When using local source builds after pulling new code:

```bash
git pull
docker compose up -d --build
```

When using a GHCR image:

```bash
docker compose pull
docker compose up -d
```

## Reinstall after a pfBlockerNG package upgrade

Package updates may replace the pfBlockerNG web directory. Re-copy the `pfsense/` directory and rerun:

```sh
./install-helper.sh
```

Then verify:

- the forced key still works,
- the custom block page is still selected,
- the compatibility probe passes,
- the blacklist feed remains configured.

---

# Recovery shortcuts

## Portal will not start

```bash
docker compose logs portal
```

Common causes:

- `.env` missing,
- required secret file missing,
- invalid trusted-host value,
- port 8080 or 443 already in use,
- damaged SQLite file,
- incorrect file permissions.

## Administrator lost password or TOTP

Use the recovery utility inside the running container. Replace `admin` with the account to create or reset:

```bash
docker compose exec portal python scripts/admin-recovery.py --username admin
```

The command prompts for a new password, displays a new TOTP secret, and requires a valid code before changing the account. Temporarily restrict network access to the portal while performing account recovery.

## Live synchronization is causing problems

1. Log in and switch integration mode to **Mock**, or stop the portal container.
2. Remove the forced portal key from the pfSense `admin` account if necessary.
3. Review pfSense configuration history and restore the previous entry if needed.
4. Inspect the pfBlockerNG Custom Domain Whitelist.
5. Run a normal DNSBL reload.
6. Inspect:

```text
/var/db/pfblocker-portal/managed-state.json
```

## More detailed reference

After completing this guide, the `docs/` directory contains reference material for architecture, settings, workflows, security, troubleshooting, upgrades, DNS-over-HTTPS, HA planning, and development. These pages are not separate installation paths.
