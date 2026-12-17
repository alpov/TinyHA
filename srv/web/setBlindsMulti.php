<?php

$config = json_decode(file_get_contents(__DIR__ . '/../config.json'), true);
$id = intval($_GET['id']);

if ($id == 1) {
    $command =
        "COMMWR 2 21 0\n" .
        "COMMWR 3 21 0\n" .
        "COMMWR 4 21 0\n" .
        "COMMWR 5 21 0\n" .
        "COMMWR 6 21 0\n" .
        "COMMWR 7 21 0\n" .
        "COMMWR 8 21 0\n" .
        "COMMWR 9 21 0\n" .
        "COMMWR 10 21 0\n";
} else if ($id == 2) {
    $command =
        "COMMWR 2 21 0\n" .
        "COMMWR 8 21 0\n" .
        "COMMWR 9 21 0\n";
} else if ($id == 3) {
    $command =
        "COMMWR 3 21 0\n" .
        "COMMWR 4 21 0\n";
} else if ($id == 4) {
    $command =
        "COMMWR 3 10 700\n" .
        "COMMWR 4 10 700\n";
} else if ($id == 5) {
    $command =
        "COMMWR 2 10 700\n" .
        "COMMWR 3 11 0\n" .
        "COMMWR 4 11 0\n" .
        "COMMWR 5 11 0\n" .
        "COMMWR 6 11 0\n" .
        "COMMWR 7 11 0\n";
} else {
    die("wrong parameters");
}

$socket = stream_socket_client($config['php']['daemon_url']) or die ("ERROR");
stream_socket_sendto($socket, $command);

echo "OK";

?>
