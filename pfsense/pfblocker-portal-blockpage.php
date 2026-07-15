<?php
/** pfBlocker Portal DNSBL block page v0.1.0 */
$configFile = '/usr/local/etc/pfblocker-portal.conf';
$portalUrl = 'https://unblock.example.org';
$staffCidrs = ['192.168.1.0/24'];
$guestCidrs = ['192.168.3.0/24'];
$temporaryHours = 5;
if (file_exists($configFile)) {
    $local = parse_ini_file($configFile, false, INI_SCANNER_TYPED);
    if (is_array($local)) {
        $portalUrl = rtrim((string)($local['PORTAL_URL'] ?? $portalUrl), '/');
        $staffCidrs = array_filter(array_map('trim', explode(',', (string)($local['STAFF_SUBNETS'] ?? implode(',', $staffCidrs)))));
        $guestCidrs = array_filter(array_map('trim', explode(',', (string)($local['GUEST_SUBNETS'] ?? implode(',', $guestCidrs)))));
        $temporaryHours = (int)($local['TEMPORARY_HOURS'] ?? $temporaryHours);
    }
}
function ipv4_in_cidr(string $ip, string $cidr): bool {
    if (!filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_IPV4) || strpos($cidr, '/') === false) return false;
    [$network, $prefix] = explode('/', $cidr, 2);
    $ipLong = ip2long($ip); $networkLong = ip2long($network); $prefixInt = (int)$prefix;
    if ($ipLong === false || $networkLong === false || $prefixInt < 0 || $prefixInt > 32) return false;
    $mask = $prefixInt === 0 ? 0 : (-1 << (32 - $prefixInt));
    return ($ipLong & $mask) === ($networkLong & $mask);
}
function in_any(string $ip, array $cidrs): bool { foreach ($cidrs as $cidr) if (ipv4_in_cidr($ip, $cidr)) return true; return false; }
$clientIp = $_SERVER['REMOTE_ADDR'] ?? '';
$rawHostname = strtolower(rtrim((string)($_SERVER['HTTP_HOST'] ?? ($_GET['host'] ?? '')), '.'));
$hostname = preg_replace('/:\d+$/D', '', $rawHostname) ?? $rawHostname;
$validHost = preg_match('/^(?=.{1,253}$)(?!-)(?:[a-z0-9-]{1,63}\.)+[a-z0-9-]{2,63}$/D', $hostname) === 1;
$query = $validHost ? '?hostname=' . rawurlencode($hostname) : '';
$intentSeparator = $query === '' ? '?' : '&';
$isStaff = in_any($clientIp, $staffCidrs);
$isGuest = in_any($clientIp, $guestCidrs);
header('Content-Type: text/html; charset=UTF-8');
header("Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'");
?>
<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Website blocked</title><style>
body{font-family:system-ui,-apple-system,sans-serif;background:#f4f6f8;color:#17212b;margin:0;display:grid;min-height:100vh;place-items:center}.card{width:min(680px,calc(100% - 2rem));background:white;border:1px solid #d8e0e7;border-radius:16px;padding:2rem;box-shadow:0 16px 40px #15304718}h1{margin:.2rem 0 1rem;font-size:2.2rem}.eyebrow{text-transform:uppercase;letter-spacing:.12em;font-weight:800;font-size:.75rem;color:#174f78}.host{font-family:ui-monospace,monospace;background:#eef2f5;padding:.65rem;border-radius:8px;overflow-wrap:anywhere}.actions{display:grid;gap:.75rem;margin-top:1.4rem}.button{display:block;text-decoration:none;border-radius:9px;padding:.85rem 1rem;font-weight:800}.primary{background:#174f78;color:white}.secondary{background:#eef2f5;color:#17212b;border:1px solid #d8e0e7}.muted{color:#667380;font-size:.9rem}</style></head><body><main class="card"><p class="eyebrow">Church network filtering</p><h1>This website was blocked</h1><?php if ($validHost): ?><p class="host"><?=htmlspecialchars($hostname, ENT_QUOTES, 'UTF-8')?></p><?php endif; ?>
<?php if ($isStaff): ?><p>Staff may request exact-hostname access. Permanent requests include temporary access while review is pending.</p><div class="actions"><a class="button secondary" href="<?=htmlspecialchars($portalUrl . '/request' . $query . $intentSeparator . 'intent=temporary', ENT_QUOTES, 'UTF-8')?>">Temporary access for <?=$temporaryHours?> hours</a><a class="button primary" href="<?=htmlspecialchars($portalUrl . '/request' . $query . $intentSeparator . 'intent=permanent', ENT_QUOTES, 'UTF-8')?>">Request permanent access</a></div>
<?php elseif ($isGuest): ?><p>Guest access requires administrator review.</p><div class="actions"><a class="button primary" href="<?=htmlspecialchars($portalUrl . '/request' . $query, ENT_QUOTES, 'UTF-8')?>">Request access</a></div>
<?php else: ?><p>This network is not permitted to submit access requests.</p><?php endif; ?><p class="muted">Some HTTPS and embedded-resource blocks cannot display this page. Use the normal portal address when needed.</p></main></body></html>
