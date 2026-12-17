<?php
// API pro graphs-vm.php (kroky 5 a 6, tinyha/docs/navrhy-server.md): data panelu z VictoriaMetrics.
//   ?dashboard=house                                         popis dashboardu (panely, serie) a seznam dashboardu
//   ?dashboard=house&panel=temp_out&start=S&end=E            data panelu, cas v s (unix)
//   ?dashboard=cottage&overview=1                            prehled poslednich hodnot (jen dashboard s overview)
// Dotazy sestavuje server podle dashboards.json, z prohlizece nejde poslat libovolny dotaz.
// Odpoved: {step, band, months, series: [{data}]}; data: [[t, v], ...], u avg s pasem [t, avg, min, max],
// u daily/increase/daymax [od, v, do] po mistnich dnech, na rozsahu nad MONTHS_FROM po mesicich (soucet dnu,
// months = true); [t, null] = mezera v datech (preruseni cary).

require_once(__DIR__ . '/../../vm.php');
ob_start('ob_gzhandler');  // mod_deflate na serveru JSON nekomprimuje
header('Content-Type: application/json');

const MAX_POINTS = 1000;   // bodu na serii
const MIN_STEP = 60;       // s, jemnejsi data nejsou
const BAND_STEP = 900;     // od tohoto kroku pas min/max
const GAP_MIN = 7200;      // s, mezera v datech delsi nez max(3 kroky, GAP_MIN) prerusi caru; serie muze mit
                           // vlastni "gap" (ridke vzorky, napr. jednou za davku chalupy)
const DAY_CHUNK = 300 * 86400;  // hodinove dotazy pro denni hodnoty po castech (limit bodu VM)
const MONTHS_FROM = 100 * 86400;  // od tohoto rozsahu denni hodnoty jako mesicni soucty
const OVERVIEW_AGE = '30d';     // posledni hodnota v prehledu nejvys tak stara

function fail($code, $msg) {
    http_response_code($code);
    echo json_encode(array('error' => $msg));
    exit;
}

function is_day_type($s) {
    return $s['type'] === 'daily' || $s['type'] === 'increase' || $s['type'] === 'daymax';
}

$dashboards = json_decode(file_get_contents(__DIR__ . '/../../dashboards.json'), true);
$dash = $dashboards[$_GET['dashboard'] ?? ''] ?? null;
if (!is_array($dash)) fail(404, "neznámý dashboard");

if (!empty($_GET['overview'])) {
    if (empty($dash['overview'])) fail(404, "dashboard nemá přehled");
    echo json_encode(overview($dash['overview']));
    exit;
}

if (!isset($_GET['panel'])) {
    $list = array();
    foreach ($dashboards as $id => $d) if (is_array($d)) $list[] = array('id' => $id, 'title' => $d['title']);
    $panels = array();
    foreach ($dash['panels'] as $p) {
        $series = array();
        foreach ($p['series'] as $s) {
            $series[] = array('label' => $s['label'], 'type' => $s['type'], 'axis' => $s['axis'] ?? 0, 'states' => $s['states'] ?? null,
                'hidden' => !empty($s['hidden']));
        }
        $panels[] = array('id' => $p['id'], 'title' => $p['title'], 'units' => $p['units'], 'height' => $p['height'] ?? null,
            'limits' => $p['limits'] ?? array(), 'series' => $series);
    }
    $tz = new DateTimeZone(vm_config()['sunset']['timezone']);
    $since = (new DateTime($dash['since'] ?? '2021-01-01', $tz))->getTimestamp();
    echo json_encode(array('title' => $dash['title'], 'range' => $dash['range'], 'min_range' => $dash['min_range'] ?? null,
        'since' => $since, 'events' => $dash['events'] ?? false, 'overview' => !empty($dash['overview']),
        'dashboards' => $list, 'panels' => $panels));
    exit;
}

$panel = null;
foreach ($dash['panels'] as $p) if ($p['id'] === $_GET['panel']) $panel = $p;
if ($panel === null) fail(404, "neznámý panel");
$start = (int)($_GET['start'] ?? 0);
$end = min((int)($_GET['end'] ?? 0), time());
if ($start <= 0 || $end <= $start || $end - $start > 20 * 366 * 86400) fail(400, "špatný rozsah");

$step = max(MIN_STEP, (int)ceil(($end - $start) / MAX_POINTS / 60) * 60);
$band = $step >= BAND_STEP;
$qstart = intdiv($start, $step) * $step;
$tz = new DateTimeZone(vm_config()['sunset']['timezone']);

// dotazy vsech serii panelu najednou
$queries = array();
foreach ($panel['series'] as $i => $s) {
    if (is_day_type($s)) {
        day_queries($queries, "$i", $s, $start, $end, $tz);
        continue;
    }
    $q = "avg_over_time({$s['q']}[{$step}s])";
    if (!empty($s['invert'])) $q = "1 - $q";  // stav 0/1 obracene (napr. otevreno misto zavreno)
    $queries["$i"] = array($s['type'] === 'avg' && $band ? "rollup({$s['q']}[{$step}s])" : $q, $qstart, $end, $step);
}
$res = vm_query_range_multi($queries);

$months = $end - $start > MONTHS_FROM;
$out = array();
foreach ($panel['series'] as $i => $s) {
    if (is_day_type($s)) {
        $days = day_series($s, "$i", $res, $start, $end, $tz);
        $o = array('data' => $months ? month_sums($days, $tz) : $days);
    } elseif ($s['type'] === 'avg' && $band) {
        $avg = vm_points($res["$i"], array('rollup' => 'avg'));
        $min = vm_points($res["$i"], array('rollup' => 'min'));
        $max = vm_points($res["$i"], array('rollup' => 'max'));
        $rows = array();
        foreach ($avg as $t => $v) $rows[$t] = array($t, round($v, 3), round($min[$t] ?? $v, 3), round($max[$t] ?? $v, 3));
        $o = array('data' => with_gaps($rows, $step, 4, $s['gap'] ?? GAP_MIN));
    } else {
        $o = array('data' => simple_rows($res["$i"], $step, $s['gap'] ?? GAP_MIN));
    }
    $out[] = $o;
}
echo json_encode(array('step' => $step, 'band' => $band, 'months' => $months, 'series' => $out));


function simple_rows($result, $step, $gap_min) {
    $rows = array();
    foreach (vm_points($result) as $t => $v) $rows[$t] = array($t, round($v, 3));
    return with_gaps($rows, $step, 2, $gap_min);
}

// Radky serazene podle casu, pri mezere v datech vlozi [t, null, ...]
function with_gaps($rows, $step, $width, $gap_min) {
    ksort($rows);
    $gap = max(3 * $step, $gap_min);
    $out = array();
    $prev = null;
    foreach ($rows as $t => $r) {
        if ($prev !== null && $t - $prev > $gap) $out[] = array_pad(array($prev + $step), $width, null);
        $out[] = $r;
        $prev = $t;
    }
    return $out;
}

// Mistni dny pokryvajici rozsah: [[zacatek, konec], ...], prvni pulnoc, posledni pulnoc (vse v s)
function local_days($start, $end, $tz) {
    $d = (new DateTime('@' . $start))->setTimezone($tz)->setTime(0, 0);
    $days = array();
    while ($d->getTimestamp() < $end) {
        $a = $d->getTimestamp();
        $d->modify('+1 day');
        $days[] = array($a, $d->getTimestamp());
    }
    return array($days, $days[0][0], end($days)[1]);
}

// Hodinove dotazy pro dny rozsahu: posledni hodnota citace (dnesek, restarty), median v okne +-3 h kolem
// kazde hodiny (hodnota v pulnoci odolna proti sumu importu z RRD) a u daily importovane denni hodnoty
function day_queries(&$queries, $key, $s, $start, $end, $tz) {
    list($days, $ds, $de) = local_days($start, $end, $tz);
    $de = min($de, intdiv(time(), 3600) * 3600);
    for ($a = $ds, $n = 0; $a <= $de; $a += DAY_CHUNK, $n++) {
        $b = min($a + DAY_CHUNK - 3600, $de);
        if ($s['type'] === 'daymax') {
            // maximum za hodinu (okno (t - 1 h, t]), den = maximum hodin s t v (zacatek, konec]
            $queries["$key.max.$n"] = array("max_over_time({$s['q']}[1h])", $a + 3600, min($b + 3600, intdiv(time(), 3600) * 3600 + 3600), 3600);
            continue;
        }
        $queries["$key.total.$n"] = array("last_over_time({$s['total']}[1h])", $a, $b, 3600);
        $queries["$key.med.$n"] = array("quantile_over_time(0.5, {$s['total']}[6h])", $a + 3 * 3600, $b + 3 * 3600, 3600);
        if ($s['type'] === 'daily') $queries["$key.daily.$n"] = array("last_over_time({$s['daily']}[1h])", $a, $b, 3600);
    }
}

// Denni hodnoty: u daily pred T0 z importu (hodnota v pulnoci zacatku dne), jinak prirustek citace za den
// = median kolem konce dne minus median kolem zacatku (dnesek: posledni hodnota minus median v pulnoci).
// Pokles pod polovinu = restart citace (hat2), pak soucet hodinovych prirustku; mensi pokles je sum
// prumerovanych hodnot z RRD importu a den je 0. Den bez hodnoty citace v pulnoci se vynecha
// (zacatek dat). Radek [zacatek dne, hodnota, konec dne].
function day_series($s, $key, $res, $start, $end, $tz) {
    if ($s['type'] === 'daymax') return day_max($key, $res, $start, $end, $tz);
    $total = array();
    $med = array();
    $daily = array();
    foreach ($res as $k => $r) {
        if (strpos($k, "$key.total.") === 0) $total += vm_points($r);
        if (strpos($k, "$key.daily.") === 0) $daily += vm_points($r);
        if (strpos($k, "$key.med.") === 0) foreach (vm_points($r) as $t => $v) $med[$t - 3 * 3600] = $v;
    }
    ksort($total);
    $lastT = $total ? array_key_last($total) : null;
    $scale = $s['scale'] ?? 1;
    $out = array();
    foreach (local_days($start, $end, $tz)[0] as $day) {
        list($a, $b) = $day;
        if (isset($daily[$a])) {
            $v = $daily[$a];
        } elseif (isset($med[$a])) {
            if (isset($med[$b]) && $b + 3 * 3600 <= time()) $endV = $med[$b];
            elseif ($lastT !== null && $lastT > $a && $lastT <= $b) $endV = $total[$lastT];
            else continue;
            $v = $endV - $med[$a];
            if ($v < 0) $v = $endV < 0.5 * $med[$a] ? increments($total, $a, $b) : 0;
        } else {
            continue;
        }
        $out[] = array($a, round($v * $scale, 3), $b);
    }
    return $out;
}

// Denni maximum hodnoty nulovane o pulnoci (prutok od pulnoci): maximum hodinovych maxim dne
function day_max($key, $res, $start, $end, $tz) {
    $max = array();
    foreach ($res as $k => $r) if (strpos($k, "$key.max.") === 0) $max += vm_points($r);
    $out = array();
    foreach (local_days($start, $end, $tz)[0] as $day) {
        list($a, $b) = $day;
        $v = null;
        for ($t = $a + 3600; $t <= $b; $t += 3600) if (isset($max[$t])) $v = max($v ?? $max[$t], $max[$t]);
        if ($v !== null) $out[] = array($a, round($v, 3), $b);
    }
    return $out;
}

// Denni radky [od, v, do] secteny po mistnich mesicich
function month_sums($days, $tz) {
    $out = array();
    foreach ($days as $r) {
        $m = (new DateTime('@' . $r[0]))->setTimezone($tz)->modify('first day of this month')->setTime(0, 0);
        $a = $m->getTimestamp();
        if (!isset($out[$a])) $out[$a] = array($a, 0, $m->modify('+1 month')->getTimestamp());
        $out[$a][1] = round($out[$a][1] + $r[1], 3);
    }
    return array_values($out);
}

// Prehled poslednich hodnot: {last, next, link, rows: [{label, items: [{v, unit, digits}]}], connections}; last = cas
// posledni davky (tlast_over_time), next = last + perioda odesilani, connections = posledni spojeni chalupy (stats)
function overview($ov) {
    $now = time();
    $queries = array('upload' => array("tlast_over_time({$ov['upload']['q']}[" . OVERVIEW_AGE . "])", $now, $now, 60));
    foreach ($ov['rows'] as $i => $row) {
        foreach ($row['items'] as $j => $it) $queries["$i.$j"] = array("last_over_time({$it['q']}[" . OVERVIEW_AGE . "])", $now, $now, 60);
    }
    $res = vm_query_range_multi($queries);
    $up = vm_points($res['upload']);
    $last = $up ? (int)round(reset($up)) : null;
    $rows = array();
    foreach ($ov['rows'] as $i => $row) {
        $items = array();
        foreach ($row['items'] as $j => $it) {
            $p = vm_points($res["$i.$j"]);
            $items[] = array('v' => $p ? reset($p) : null, 'unit' => $it['unit'], 'digits' => $it['digits']);
        }
        $rows[] = array('label' => $row['label'], 'items' => $items);
    }
    return array('last' => $last, 'next' => $last !== null ? $last + $ov['upload']['period'] : null,
        'link' => $ov['link'] ?? null, 'rows' => $rows,
        'connections' => empty($ov['connections']) ? array() : chalupa_connections((int)$ov['connections']));
}

// Posledni spojeni chalupy jako na /ch/: [{t, ip, cnt, lowbatt, itplus, signalq, gsm}] (cnt_pwron je vzdy 0, vynechan)
function chalupa_connections($n) {
    try {
        $db = new PDO('sqlite:' . vm_config()['chalupa']['db'], null, null, array(PDO::SQLITE_ATTR_OPEN_FLAGS => PDO::SQLITE_OPEN_READONLY));
        $stmt = $db->prepare("SELECT CAST(dt AS INTEGER) AS t, ip, cnt, cnt_lowbatt AS lowbatt, cnt_itplus AS itplus, signalq, " .
            "cnt_gsm AS gsm FROM stats ORDER BY dt DESC LIMIT :n");
        $stmt->bindValue(':n', $n, PDO::PARAM_INT);
        $stmt->execute();
        $out = array();
        while ($r = $stmt->fetch(PDO::FETCH_ASSOC)) $out[] = array_map(function ($v) { return is_numeric($v) ? (int)$v : $v; }, $r);
        return $out;
    } catch (PDOException $e) {
        error_log('series.php: stats chalupy: ' . $e->getMessage());
        return array();
    }
}

// Soucet hodinovych prirustku za den, pokles = restart citace (pocita se od nuly)
function increments($total, $a, $b) {
    $v = 0;
    $last = null;
    for ($t = $a; $t <= $b; $t += 3600) {
        if (!isset($total[$t])) continue;
        if ($last !== null) $v += $total[$t] >= $last ? $total[$t] - $last : $total[$t];
        $last = $total[$t];
    }
    return $v;
}
?>
