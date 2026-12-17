<?php
// Mereni SCD30 v obyvaku (temp, hum, co2 v URL) do VictoriaMetrics; chyba zapisu displej nezdrzi

if (isset($_GET['temp']) && isset($_GET['hum']) && isset($_GET['co2'])) {
    require_once(__DIR__ . '/../vm.php');
    $lines = array();
    $ts_ms = (int)(microtime(true) * 1000);
    foreach (vm_metrics('meas') as $m) {
        $v = $_GET[$m['param']] ?? null;
        if (is_numeric($v)) $lines[] = vm_line($m, (float)$v, $ts_ms);
    }
    vm_write($lines, 1);
} else {
    echo "NO DATA";
}

?>
