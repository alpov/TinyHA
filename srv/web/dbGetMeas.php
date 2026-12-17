<?php
// Hlavni stranka (index.php, kazdych 10 s): teploty, obyvak, elektromer z VictoriaMetrics (../screen_data.php).
// Odpoved CSV: spajz, spajz2, garaz, (t4), venku, obyvak t, CO2, vlhkost, (voda), kWh dnes, (prutok), W;
// pole v zavorkach index.php nezobrazuje (dnes se nemeri), zustavaji kvuli poradi.

require_once(__DIR__ . '/../screen_data.php');

$v = screen_values(array('pantry', 'pantry2', 'garage', 'out', 'temp', 'co2', 'hum', 'energy', 'power'));
$e = 'Chyba';
echo implode(",", array(
    screen_fmt($v['pantry'], '%.1f°C', $e), screen_fmt($v['pantry2'], '%.1f°C', $e), screen_fmt($v['garage'], '%.1f°C', $e),
    '-', screen_fmt($v['out'], '%.1f°C', $e),
    screen_fmt($v['temp'], '%.1f°C', $e), screen_fmt($v['co2'], '%d ppm', $e), screen_fmt($v['hum'], '%d%%', $e),
    '-', $v['energy'] === null ? $e : sprintf('%.3f kWh', $v['energy'] / 1000),
    '-', screen_fmt($v['power'], '%.0f W', $e)));

?>
