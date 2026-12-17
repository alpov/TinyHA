<?php
// Hlavni stranka (index.php, kazdych 2 s): stav vstupu a ping z RAM DB daemonu, nadrz a zdroj z VictoriaMetrics.
// Odpoved CSV: vstupy, prutok od pulnoci, objem nadrze, ping, I baterie, I vystup, U baterie, P vystup.

require_once(__DIR__ . '/../screen_data.php');
$config = vm_config();
$v = screen_values(array('tank_flow', 'tank_volume', 'i_batt', 'i_out', 'u_batt', 'pwr_out'));
$e = 'Chyba';

$db = new PDO('sqlite:' . $config['db_ram']) or die("cannot open database");

$stmt = $db->query(
    "SELECT val FROM state WHERE what = 101 and dt > datetime('now', '-30 second') LIMIT 1");
if (!($reed = $stmt->fetch(PDO::FETCH_NUM))) {
    $reed = array(0=>'XXXXXXXX-XXXXXXXX-XXXXXXXXXXXXXXXX');
}

$tank = array(screen_fmt($v['tank_flow'], '%dl', $e), screen_fmt($v['tank_volume'], '%dl', $e));

$stmt = $db->query(
    "SELECT val FROM state WHERE what = 102 and dt > datetime('now', '-1 minute') LIMIT 1");
if (!($online = $stmt->fetch(PDO::FETCH_NUM))) {
    $online = array(0=>'22222222222222222222');
}

$power = array(screen_fmt($v['i_batt'], '%.2fA', $e), screen_fmt($v['i_out'], '%.2fA', $e),
    screen_fmt($v['u_batt'], '%.1fV', $e), screen_fmt($v['pwr_out'], '%.1fW', $e));

echo $reed[0] . "," . implode(",", $tank) . "," . $online[0] . "," . implode(",", $power);

$db = null;

?>
