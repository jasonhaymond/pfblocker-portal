#!/usr/local/bin/php -f
<?php
/**
 * pfBlocker Portal restricted helper v0.1.0
 *
 * Install as /usr/local/sbin/pfblocker-portal-helper.php and use it as the forced
 * command for the dedicated SSH key. The helper accepts only `probe` and
 * `apply-state`, reads JSON from standard input, validates every value, and invokes
 * pfSense configuration functions directly. It never evaluates shell supplied by the
 * portal.
 */

require_once('/etc/inc/config.inc');
require_once('/etc/inc/util.inc');

const PORTAL_STATE_DIR = '/var/db/pfblocker-portal';
const PORTAL_STATE_FILE = PORTAL_STATE_DIR . '/managed-state.json';
const PORTAL_LOCK_FILE = PORTAL_STATE_DIR . '/apply.lock';
const PFB_SCRIPT = '/usr/local/www/pfblockerng/pfblockerng.php';
const MAX_PAYLOAD_BYTES = 1048576;

function respond(bool $success, string $message, array $extra = [], int $exitCode = 0): never {
    $payload = array_merge([
        'success' => $success,
        'message' => $message,
        'compatibility_ok' => $success,
    ], $extra);
    fwrite(STDOUT, json_encode($payload, JSON_UNESCAPED_SLASHES) . PHP_EOL);
    exit($exitCode);
}

function valid_domain(string $value): bool {
    $value = strtolower(rtrim(trim($value), '.'));
    if ($value === '' || strlen($value) > 253 || filter_var($value, FILTER_VALIDATE_IP)) {
        return false;
    }
    $labels = explode('.', $value);
    if (count($labels) < 2) {
        return false;
    }
    foreach ($labels as $label) {
        if (!preg_match('/^(?!-)[a-z0-9-]{1,63}(?<!-)$/D', $label)) {
            return false;
        }
    }
    return true;
}

function normalized_domains(mixed $input): array {
    if (!is_array($input)) {
        throw new RuntimeException('Domain list must be an array.');
    }
    $result = [];
    foreach ($input as $item) {
        if (!is_string($item) || !valid_domain($item)) {
            throw new RuntimeException('Payload contains an invalid hostname.');
        }
        $result[strtolower(rtrim(trim($item), '.'))] = true;
    }
    $domains = array_keys($result);
    sort($domains, SORT_STRING);
    return $domains;
}

function read_json_stdin(): array {
    $raw = stream_get_contents(STDIN, MAX_PAYLOAD_BYTES + 1);
    if ($raw === false || strlen($raw) > MAX_PAYLOAD_BYTES) {
        throw new RuntimeException('Payload is missing or too large.');
    }
    $decoded = json_decode($raw, true, 32, JSON_THROW_ON_ERROR);
    if (!is_array($decoded)) {
        throw new RuntimeException('Payload must be a JSON object.');
    }
    return $decoded;
}

function read_previous_state(): array {
    if (!file_exists(PORTAL_STATE_FILE)) {
        return ['allow_domains' => [], 'managed_allow_domains' => [], 'block_domains' => [], 'checksum' => null];
    }
    $decoded = json_decode((string)file_get_contents(PORTAL_STATE_FILE), true);
    return is_array($decoded) ? $decoded : ['allow_domains' => [], 'managed_allow_domains' => [], 'block_domains' => []];
}

function write_state_atomic(array $state): void {
    if (!is_dir(PORTAL_STATE_DIR) && !mkdir(PORTAL_STATE_DIR, 0700, true) && !is_dir(PORTAL_STATE_DIR)) {
        throw new RuntimeException('Unable to create portal state directory.');
    }
    $temporary = PORTAL_STATE_FILE . '.tmp.' . getmypid();
    $json = json_encode($state, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);
    if (file_put_contents($temporary, $json . PHP_EOL, LOCK_EX) === false) {
        throw new RuntimeException('Unable to write temporary portal state.');
    }
    chmod($temporary, 0600);
    if (!rename($temporary, PORTAL_STATE_FILE)) {
        @unlink($temporary);
        throw new RuntimeException('Unable to replace portal state atomically.');
    }
}

function package_info(): array {
    $pfsenseVersion = trim((string)@file_get_contents('/etc/version'));
    $package = trim((string)shell_exec('/usr/sbin/pkg info -x "pfSense-pkg-pfBlockerNG" 2>/dev/null | /usr/bin/head -n 1'));
    $scriptSupportsReload = file_exists(PFB_SCRIPT) && strpos((string)file_get_contents(PFB_SCRIPT), 'updatednsbl') !== false;
    $settings = config_get_path('installedpackages/pfblockerngdnsblsettings/config/0', []);
    return [
        'pfsense_version' => $pfsenseVersion,
        'pfblockerng_package' => $package,
        'pfblockerng_script' => PFB_SCRIPT,
        'supports_updatednsbl' => $scriptSupportsReload,
        'dnsbl_settings_found' => is_array($settings) && !empty($settings),
        'helper_version' => '0.1.0',
    ];
}

function compatibility_probe(): array {
    $info = package_info();
    $ok = $info['pfblockerng_package'] !== ''
        && $info['supports_updatednsbl']
        && $info['dnsbl_settings_found'];
    $message = $ok
        ? 'pfSense and pfBlockerNG compatibility checks passed.'
        : 'Compatibility check failed. Confirm pfBlockerNG DNSBL is installed and configured.';
    return [$ok, $message, $info];
}

function parse_suppression_lines(string $text): array {
    $lines = preg_split('/\R/', $text) ?: [];
    $result = [];
    foreach ($lines as $line) {
        $trimmed = trim($line);
        if ($trimmed !== '') {
            $result[] = $trimmed;
        }
    }
    return $result;
}

function apply_allowlist(array $desiredAllow, array $previousManaged): array {
    $settings = config_get_path('installedpackages/pfblockerngdnsblsettings/config/0', []);
    if (!is_array($settings) || empty($settings)) {
        throw new RuntimeException('pfBlockerNG DNSBL settings were not found in config.xml.');
    }

    $currentText = '';
    if (!empty($settings['suppression'])) {
        $decoded = base64_decode((string)$settings['suppression'], true);
        $currentText = $decoded === false ? '' : $decoded;
    }
    $currentLines = parse_suppression_lines($currentText);
    $previousManagedLookup = array_fill_keys($previousManaged, true);

    // Remove only exact entries that the portal itself inserted previously. If the same
    // hostname already existed before the portal wanted it, it remains user-owned and is
    // never placed in managed_allow_domains. This avoids deleting an administrator's
    // pre-existing whitelist entry when the last portal grant expires.
    $preserved = [];
    $preservedLookup = [];
    foreach ($currentLines as $line) {
        $normalized = strtolower(rtrim(trim($line), '.'));
        if (!isset($previousManagedLookup[$normalized])) {
            $preserved[] = $line;
            $preservedLookup[$normalized] = true;
        }
    }

    $merged = $preserved;
    $managed = [];
    foreach ($desiredAllow as $domain) {
        if (!isset($preservedLookup[$domain])) {
            $merged[] = $domain;
            $managed[] = $domain;
        }
    }
    $merged = array_values(array_unique($merged));
    sort($managed, SORT_STRING);
    $settings['suppression'] = base64_encode(implode(PHP_EOL, $merged));
    config_set_path('installedpackages/pfblockerngdnsblsettings/config/0', $settings);
    write_config('[pfBlocker Portal] synchronize exact-domain allowlist');
    return $managed;
}

function configured_feed_present(string $feedUrl): bool {
    if ($feedUrl === '') {
        return false;
    }
    $configText = (string)@file_get_contents('/cf/conf/config.xml');
    return ($configText !== '' && strpos($configText, htmlspecialchars($feedUrl, ENT_XML1)) !== false)
        || ($configText !== '' && strpos($configText, $feedUrl) !== false);
}

function reload_dnsbl(): array {
    $command = '/usr/local/bin/php ' . escapeshellarg(PFB_SCRIPT) . ' updatednsbl 2>&1';
    $output = [];
    $code = 0;
    exec($command, $output, $code);
    return [$code, implode("\n", array_slice($output, -40))];
}

$action = trim((string)getenv('SSH_ORIGINAL_COMMAND'));
if ($action === '' && isset($argv[1])) {
    // Local root testing is allowed with an explicit positional action.
    $action = trim((string)$argv[1]);
}

try {
    if ($action === 'probe') {
        [$ok, $message, $info] = compatibility_probe();
        respond($ok, $message, $info, $ok ? 0 : 2);
    }
    if ($action !== 'apply-state') {
        respond(false, 'Unsupported helper action.', ['compatibility_ok' => false], 64);
    }

    $payload = read_json_stdin();
    if (($payload['schema_version'] ?? null) !== 1) {
        throw new RuntimeException('Unsupported desired-state schema version.');
    }
    [$compatible, $probeMessage, $probeInfo] = compatibility_probe();
    $override = (bool)($payload['metadata']['compatibility_override'] ?? false);
    $coreCapabilities = ($probeInfo['supports_updatednsbl'] ?? false)
        && ($probeInfo['dnsbl_settings_found'] ?? false);
    if (!$compatible && (!$override || !$coreCapabilities)) {
        respond(false, $probeMessage, $probeInfo, 2);
    }

    $desiredAllow = normalized_domains($payload['allow_domains'] ?? []);
    $desiredBlock = normalized_domains($payload['block_domains'] ?? []);
    $checksum = (string)($payload['checksum'] ?? '');
    if (!preg_match('/^[a-f0-9]{64}$/D', $checksum)) {
        throw new RuntimeException('Invalid desired-state checksum.');
    }
    $feedUrl = trim((string)($payload['blacklist_feed_url'] ?? ''));

    if (!is_dir(PORTAL_STATE_DIR)) {
        mkdir(PORTAL_STATE_DIR, 0700, true);
    }
    $lockHandle = fopen(PORTAL_LOCK_FILE, 'c');
    if ($lockHandle === false || !flock($lockHandle, LOCK_EX)) {
        throw new RuntimeException('Unable to acquire synchronization lock.');
    }

    $previous = read_previous_state();
    $previousManagedInput = $previous['managed_allow_domains'] ?? ($previous['allow_domains'] ?? []);
    $managedAllow = apply_allowlist($desiredAllow, normalized_domains($previousManagedInput));

    $warnings = [];
    $dnsblSettings = config_get_path('installedpackages/pfblockerngdnsblsettings/config/0', []);
    if (is_array($dnsblSettings) && (($dnsblSettings['pfb_tld'] ?? '') === 'on')) {
        $warnings[] = 'Wildcard Blocking (TLD) is enabled. An exact subdomain whitelist may not override a parent domain that was wildcard-blocked; use TLD Exclusion after administrator review if needed.';
    }
    if (!empty($desiredBlock) && !configured_feed_present($feedUrl)) {
        $warnings[] = 'Portal blacklist feed is not configured in a pfBlockerNG DNSBL group; block entries were stored but are not yet enforced.';
    }

    [$reloadCode, $reloadOutput] = reload_dnsbl();
    if ($reloadCode !== 0) {
        throw new RuntimeException('pfBlockerNG DNSBL reload failed: ' . $reloadOutput);
    }

    $state = [
        'schema_version' => 1,
        'allow_domains' => $desiredAllow,
        'managed_allow_domains' => $managedAllow,
        'block_domains' => $desiredBlock,
        'blacklist_feed_url' => $feedUrl,
        'checksum' => $checksum,
        'applied_at' => gmdate(DATE_ATOM),
    ];
    write_state_atomic($state);
    flock($lockHandle, LOCK_UN);
    fclose($lockHandle);

    $message = sprintf(
        'Applied %d allow entries and %d block entries; pfBlockerNG DNSBL reload completed.',
        count($desiredAllow),
        count($desiredBlock)
    );
    if (!empty($warnings)) {
        $message .= ' Warning: ' . implode(' ', $warnings);
    }
    respond(true, $message, [
        'compatibility_ok' => true,
        'applied_checksum' => $checksum,
        'warnings' => $warnings,
        'probe' => $probeInfo,
    ]);
} catch (Throwable $error) {
    respond(false, $error->getMessage(), ['compatibility_ok' => false], 1);
}
