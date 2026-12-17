<?php

$config = json_decode(file_get_contents(__DIR__ . '/../config.json'), true);
$dev = intval($_GET['dev']);

if ($_GET['action'] == 'close') {
    $cmd = 20;
    $val = 1200;
} else if ($_GET['action'] == 'open') {
    $cmd = 10;
    $val = 1200;
} else if ($_GET['action'] == 'down') {
    $cmd = 21;
    $val = 0;
} else if ($_GET['action'] == 'up') {
    $cmd = 11;
    $val = 0;
} else {
    die("wrong parameters");
}

$command = sprintf("COMMWR %u %u %u\n", $dev, $cmd, $val);
$socket = stream_socket_client($config['php']['daemon_url']) or die ("ERROR");
stream_socket_sendto($socket, $command);

echo "OK";

?>
