<?php
// VictoriaMetrics z PHP: zapis (meas.php, chalupa up.php a import, krok 3) a dotazy pro grafy (web/api, krok 5).
// Viz tinyha/docs/navrhy-server.md. Pri chybe jen error_log, volajici na VM nezavisi (RRD a SQLite bezi dal).

function vm_config() {
    static $config = null;
    if ($config === null) $config = json_decode(file_get_contents(__DIR__ . '/config.json'), true);
    return $config;
}

// Veliciny z registru se zdrojem $src
function vm_metrics($src) {
    return array_values(array_filter(vm_config()['metrics'], function ($m) use ($src) { return $m['src'] === $src; }));
}

// Labely z registru + site (pokud ho registr neurcuje)
function vm_labels($m) {
    $labels = $m['labels'] ?? array();
    if (!isset($labels['site'])) $labels['site'] = 'tinyha';
    ksort($labels);
    return $labels;
}

// Radek Prometheus text formatu, cas v ms
function vm_line($m, $value, $ts_ms) {
    $parts = array();
    foreach (vm_labels($m) as $k => $v) {
        $parts[] = $k . '="' . str_replace(array('\\', '"'), array('\\\\', '\\"'), $v) . '"';
    }
    return sprintf('%s{%s} %.12g %d', $m['name'], implode(',', $parts), $value, $ts_ms);
}

function vm_write($lines, $timeout = 1) {
    if (empty($lines)) return true;
    $ch = curl_init(vm_config()['vm_url'] . '/api/v1/import/prometheus');
    curl_setopt_array($ch, array(
        CURLOPT_POST => true,
        CURLOPT_POSTFIELDS => implode("\n", $lines) . "\n",
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CONNECTTIMEOUT => $timeout,
        CURLOPT_TIMEOUT => $timeout,
    ));
    curl_exec($ch);
    $code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $err = curl_error($ch);
    curl_close($ch);
    if ($code < 200 || $code >= 300) {
        error_log("VictoriaMetrics: zapis selhal (HTTP $code $err), " . count($lines) . " radku zahozeno");
        return false;
    }
    return true;
}

// Paralelni dotazy query_range. $queries = {klic: [dotaz, start, end, step]} (cas v s).
// Vraci {klic: result z odpovedi VM (pole serii)} nebo {klic: null} pri chybe.
function vm_query_range_multi($queries, $timeout = 20) {
    $mh = curl_multi_init();
    $handles = array();
    foreach ($queries as $key => $q) {
        list($query, $start, $end, $step) = $q;
        $url = vm_config()['vm_url'] . '/api/v1/query_range?' . http_build_query(array(
            'query' => $query, 'start' => $start, 'end' => $end, 'step' => $step . 's'));
        $ch = curl_init($url);
        curl_setopt_array($ch, array(CURLOPT_RETURNTRANSFER => true, CURLOPT_CONNECTTIMEOUT => 2, CURLOPT_TIMEOUT => $timeout));
        curl_multi_add_handle($mh, $ch);
        $handles[$key] = $ch;
    }
    do {
        $status = curl_multi_exec($mh, $running);
        if ($running) curl_multi_select($mh);
    } while ($running && $status == CURLM_OK);
    $out = array();
    foreach ($handles as $key => $ch) {
        $body = curl_multi_getcontent($ch);
        $code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $json = json_decode($body, true);
        if ($code != 200 || ($json['status'] ?? '') !== 'success') {
            error_log("VictoriaMetrics: dotaz selhal (HTTP $code): " . $queries[$key][0] . ' ' . substr($body, 0, 200));
            $out[$key] = null;
        } else {
            $out[$key] = $json['data']['result'];
        }
        curl_multi_remove_handle($mh, $ch);
        curl_close($ch);
    }
    curl_multi_close($mh);
    return $out;
}

// Prvni serie z vysledku jako {ts: hodnota}
function vm_points($result, $match = null) {
    $out = array();
    foreach ($result ?? array() as $s) {
        if ($match !== null && array_intersect_assoc($match, $s['metric']) != $match) continue;
        foreach ($s['values'] as $v) {
            if (is_numeric($v[1])) $out[(int)$v[0]] = (float)$v[1];
        }
        break;
    }
    return $out;
}
?>
