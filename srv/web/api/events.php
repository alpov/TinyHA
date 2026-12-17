<?php
// API pro graphs-vm.php (krok 5, tinyha/docs/navrhy-server.md): udalosti ze SQLite (tabulky log a email) a z VM.
//   ?site=tinyha&start=S&end=E   cas v s (unix); vraci {events: [{t, type, on, text}], before: {power, alarm}}
//   site tinyha: bell (202), power (203, on = vypadek), alarm (204, on = zapnut), email (e-mail 103 z triggeru
//     email_alarm: zmena pri zapnutem alarmu, nejvys jeden za 30 min), restart (hat2 podle hat2_uptime_seconds)
//   site chalupa: restart (pokles citace GSM spojeni na 0; z 255 je preteceni 8bit citace, ne restart)
//   before = stav pred zacatkem rozsahu (alarm nebo vypadek trvajici z drivejska, graf ho kresli od zacatku)
// Sloupce dt v SQLite jsou v UTC (current_timestamp).

require_once(__DIR__ . '/../../vm.php');
ob_start('ob_gzhandler');
header('Content-Type: application/json');

const MAX_EVENTS = 5000;
const BOOT_POINTS = 2000;   // bodu dotazu na cas startu hat2 v rozsahu
const BOOT_JITTER = 600;    // s, posun casu startu mensi nez tento je drift hodin, ne restart
const GSM_WRAP = 255;       // do 2024 byl citac GSM 8bitovy

$site = $_GET['site'] ?? 'tinyha';
$start = (int)($_GET['start'] ?? 0);
$end = (int)($_GET['end'] ?? 0);
if ($start <= 0 || $end <= $start || ($site !== 'tinyha' && $site !== 'chalupa')) {
    http_response_code(400);
    echo json_encode(array('error' => "špatný rozsah"));
    exit;
}

$out = array();
$before = array('power' => false, 'alarm' => false);
if ($site === 'tinyha') {
    $db = new PDO('sqlite:' . vm_config()['db'], null, null, array(PDO::SQLITE_ATTR_OPEN_FLAGS => PDO::SQLITE_OPEN_READONLY));
    $s = gmdate('Y-m-d H:i:s', $start);
    $e = gmdate('Y-m-d H:i:s', $end);
    $stmt = $db->prepare("SELECT what, CAST(strftime('%s', dt) AS INTEGER) AS t, val FROM log " .
        "WHERE what IN (202, 203, 204) AND dt >= :s AND dt < :e ORDER BY dt LIMIT " . MAX_EVENTS);
    $stmt->execute(array(':s' => $s, ':e' => $e));
    while ($r = $stmt->fetch(PDO::FETCH_ASSOC)) {
        switch ($r['what']) {
            case 202: $type = 'bell'; $on = true; $text = 'Zvonek'; break;
            case 203:
                if ($r['val'] !== 'OFFLINE' && $r['val'] !== 'ONLINE') continue 2;
                $type = 'power'; $on = $r['val'] === 'OFFLINE'; $text = $on ? "Výpadek napájení" : "Napájení obnoveno"; break;
            default: $type = 'alarm'; $on = $r['val'] === '1'; $text = $on ? 'Alarm zapnut' : 'Alarm vypnut';
        }
        $out[] = array('t' => (int)$r['t'], 'type' => $type, 'on' => $on, 'text' => $text);
    }

    // odeslane e-maily z alarmu; zkusebni zpravy z roku 2022 nemaji "when armed"
    $stmt = $db->prepare("SELECT CAST(strftime('%s', dt) AS INTEGER) AS t FROM email " .
        "WHERE what = 103 AND body LIKE '%when armed%' AND dt >= :s AND dt < :e ORDER BY dt LIMIT " . MAX_EVENTS);
    $stmt->execute(array(':s' => $s, ':e' => $e));
    while ($r = $stmt->fetch(PDO::FETCH_ASSOC)) $out[] = array('t' => (int)$r['t'], 'type' => 'email', 'on' => true, 'text' => 'E-mail');

    $stmt = $db->prepare("SELECT val FROM log WHERE what = :w AND val IN (:a, :b) AND dt < :s ORDER BY dt DESC LIMIT 1");
    $stmt->execute(array(':w' => 203, ':a' => 'OFFLINE', ':b' => 'ONLINE', ':s' => $s));
    $before['power'] = $stmt->fetchColumn() === 'OFFLINE';
    $stmt->execute(array(':w' => 204, ':a' => '0', ':b' => '1', ':s' => $s));
    $before['alarm'] = $stmt->fetchColumn() === '1';

    // restart hat2: cas startu = cas vzorku - uptime je mezi restarty stalny, kazdy novy cas startu = restart
    $step = max(60, (int)ceil(($end - $start) / BOOT_POINTS / 60) * 60);
    $res = vm_query_range_multi(array('boot' => array(
        'timestamp(hat2_uptime_seconds{site="tinyha"}) - hat2_uptime_seconds{site="tinyha"}', $start, $end, $step)));
    $boot = null;
    foreach (vm_points($res['boot']) as $v) {
        if ($boot !== null && $v - $boot > BOOT_JITTER && $v >= $start) {
            $out[] = array('t' => (int)round($v), 'type' => 'restart', 'on' => true, 'text' => 'Restart hat2');
        }
        $boot = $v;
    }
} else {
    // restart chalupy: citac GSM spojeni spadne na 0 (vzorku je jen par za den, staci export)
    $url = vm_config()['vm_url'] . '/api/v1/export?' . http_build_query(array(
        'match[]' => 'chalupa_cnt_gsm{site="chalupa"}', 'start' => $start - 7 * 86400, 'end' => $end));
    $body = @file_get_contents($url);
    $gsm = array();  // export muze vratit serii ve vice radcich, proto vzorky spojit a seradit
    foreach ($body ? explode("\n", trim($body)) : array() as $line) {
        $d = json_decode($line, true);
        if ($d) foreach ($d['timestamps'] as $k => $ts) $gsm[intdiv($ts, 1000)] = $d['values'][$k];
    }
    ksort($gsm);
    $prev = null;
    foreach ($gsm as $t => $v) {
        if ($prev !== null && $v < $prev && $prev != GSM_WRAP && $t >= $start) {
            $out[] = array('t' => $t, 'type' => 'restart', 'on' => true, 'text' => 'Restart chalupy');
        }
        $prev = $v;
    }
}
usort($out, function ($a, $b) { return $a['t'] - $b['t']; });
echo json_encode(array('events' => $out, 'before' => $before));
?>
