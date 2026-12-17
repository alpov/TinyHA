<?php
// Aktualni hodnoty a male grafy z VictoriaMetrics pro ePaper (web/screen.php 2,9" a web/screen75.php 7,5", krok 7)
// a hlavni stranku (web/dbGetMeas.php, web/dbGetBus.php, krok 8), viz tinyha/docs/navrhy-server.md.
// Aktualni hodnoty se ctou pri kazdem dotazu (ePaper 10 s, hlavni stranka 2 a 10 s), grafy jen pri prekresleni.

require_once(__DIR__ . '/vm.php');

const SCREEN_MAX_AGE = '10m';   // starsi posledni hodnota = '-' na displeji
const SCREEN_RANGE = 3 * 86400; // s, rozsah grafu

function screen_queries() {
    return array(
        'out'         => 'temp_celsius{site="tinyha",loc="venku"}',
        'garage'      => 'temp_celsius{site="tinyha",loc="garaz"}',
        'pantry'      => 'temp_celsius{site="tinyha",loc="spajz"}',
        'pantry2'     => 'temp_celsius{site="tinyha",loc="spajz2"}',
        'temp'        => 'temp_celsius{site="tinyha",loc="obyvak"}',
        'hum'         => 'humidity_percent{site="tinyha",loc="obyvak"}',
        'co2'         => 'co2_ppm{site="tinyha",loc="obyvak"}',
        'tank_flow'   => 'tank_flow_litres{site="tinyha"}',
        'tank_volume' => 'tank_volume_litres{site="tinyha"}',
        'energy'      => 'energy_wh{site="tinyha"}',
        'power'       => 'power_watts{site="tinyha"}',
        'i_batt'      => 'psu_batt_current_amps{site="tinyha"}',
        'i_out'       => 'psu_out_current_amps{site="tinyha"}',
        'u_batt'      => 'psu_batt_voltage_volts{site="tinyha"}',
        'pwr_out'     => 'psu_out_power_watts{site="tinyha"}',
    );
}

// Posledni hodnoty {klic: hodnota nebo null}, klice viz screen_queries(); $keys = jen vybrane
function screen_values($keys = null) {
    $now = time();
    $queries = array();
    foreach (screen_queries() as $k => $q) {
        if ($keys === null || in_array($k, $keys)) $queries[$k] = array("last_over_time({$q}[" . SCREEN_MAX_AGE . "])", $now, $now, 60);
    }
    $res = vm_query_range_multi($queries, 5);
    $out = array();
    foreach ($queries as $k => $q) {
        $p = vm_points($res[$k]);
        $out[$k] = $p ? end($p) : null;
    }
    return $out;
}

// Grafy za SCREEN_RANGE: {klic: [$n hodnot, NAN kde data chybi]}, hodnota = prumer za krok rozsah / $n;
// cas zarovnany na nasobek kroku (VM jinak posune zacatek), posledni bod je nejvys krok stary
function screen_graphs($keys, $n) {
    $step = (int)ceil(SCREEN_RANGE / $n);
    $s0 = intdiv(time() - ($n - 1) * $step, $step) * $step;
    $all = screen_queries();
    $queries = array();
    foreach ($keys as $k) $queries[$k] = array("avg_over_time({$all[$k]}[{$step}s])", $s0, $s0 + ($n - 1) * $step, $step);
    $res = vm_query_range_multi($queries, 10);
    $out = array();
    foreach ($keys as $k) {
        $row = array_fill(0, $n, NAN);
        foreach (vm_points($res[$k]) as $t => $v) {
            $i = intdiv($t - $s0, $step);
            if ($i >= 0 && $i < $n) $row[$i] = $v;
        }
        $out[$k] = $row;
    }
    return $out;
}

// Hodnoty grafu prevedene na pixely 0..$ylim: [pixely (NAN zustava), min osy, max osy] nebo null bez dat;
// osa zaokrouhlena na nasobky $round
function screen_scale($values, $ylim, $round) {
    $num = array_filter($values, function ($v) { return !is_nan($v); });
    if (!$num) return null;
    $min = floor(min($num) / $round) * $round;
    $max = ceil(max($num) / $round) * $round;
    if ($max <= $min) $max = $min + $round;
    $px = array();
    foreach ($values as $v) $px[] = is_nan($v) ? NAN : (int)round(($v - $min) * $ylim / ($max - $min));
    return array($px, $min, $max);
}

// Cara grafu, mezery v datech se nekresli
function screen_line($im, $px, $x0, $y0, $color) {
    for ($x = 1; $x < count($px); $x++) {
        if (is_nan($px[$x - 1]) || is_nan($px[$x])) continue;
        imageline($im, $x0 + $x - 1, $y0 - $px[$x - 1], $x0 + $x, $y0 - $px[$x], $color);
    }
}

// Hodnota pro displej: sprintf nebo $missing kdyz chybi
function screen_fmt($v, $fmt, $missing = '-') {
    return $v === null ? $missing : sprintf($fmt, $v);
}
?>
