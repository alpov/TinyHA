<?php

$config = json_decode(file_get_contents(__DIR__ . '/../config.json'), true);
$auth = intval($_GET['auth']);

function ioMask($bit) { return 1 << ($bit - 1); }

if ($auth == "963") {
    $socket = stream_socket_client($config['php']['daemon_url']) or die ("ERROR");
    stream_socket_sendto($socket, sprintf("OSETBIT %04X\n", ioMask($config['io']['inp_garage'])));
    usleep(250000);
    stream_socket_sendto($socket, sprintf("OCLRBIT %04X\n", ioMask($config['io']['inp_garage'])));
    echo "OK";
}

?>
