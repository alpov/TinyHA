<?php

$config = json_decode(file_get_contents(__DIR__ . '/../config.json'), true);
$auth = intval($_GET['auth']);
$on = $_GET['on'];

function ioMask($bit) { return 1 << ($bit - 1); }

if ($auth == "383")
    $output = $config['io']['out_heater_l2']; // zebrik koupelna nahore
elseif ($auth == "384")
    $output = $config['io']['out_heater_l1']; // zebrik koupelna dole
elseif ($auth == "964")
    $output = $config['io']['out_pump']; // cerpadlo v garazi
elseif ($auth == "629")
    $output = $config['io']['out_water_shdn']; // blokovani TUV+alarm
else
    die("ERROR");

if ($on != "0" && $on != "1") die("ERROR");

$command = sprintf("%s %04X\n", $on ? "OSETBIT" : "OCLRBIT", ioMask($output));
$socket = stream_socket_client($config['php']['daemon_url']) or die ("ERROR");
stream_socket_sendto($socket, $command);

$db = new PDO('sqlite:' . $config['db']) or die("cannot open database");

if ($on == "1" && isset($_GET['minutes'])) {
    $timelen = $_GET['minutes'];
    $cmd_off = sprintf("OCLRBIT %04X", ioMask($output));

    $stmt = $db->prepare("delete from output where cmd=:cmd and dt<datetime('now', :timelen)");
    $stmt->bindValue(':timelen', $timelen.' minutes');
    $stmt->bindValue(':cmd', $cmd_off);
    $stmt->execute();

    $stmt = $db->prepare("insert into output (dt, cmd) values (datetime('now', :timelen), :cmd)");
    $stmt->bindValue(':timelen', $timelen.' minutes');
    $stmt->bindValue(':cmd', $cmd_off);
    $stmt->execute();
}

if ($auth == "629") {
    $stmt = $db->prepare("insert into log (what, val) values (204, :alarm)");
    $stmt->bindValue(':alarm', $on);
    $stmt->execute();
}

$db = null;

echo "OK";

?>
