<?php

$config = json_decode(file_get_contents(__DIR__ . '/../config.json'), true);
$cam = intval($_GET['cam']);

if (!in_array($cam, range(1, 4))) die("Wrong camera ID");

@apache_setenv('no-gzip', 1);
@ini_set('zlib.output_compression', 0);
header("Cache-Control: no-cache");
header("Pragma: no-cache");

$ch = curl_init();
curl_setopt($ch, CURLOPT_URL, sprintf($config['php']['cam_url'], $cam));
curl_setopt($ch, CURLOPT_RETURNTRANSFER, 1);
curl_setopt($ch, CURLOPT_HTTPAUTH, CURLAUTH_DIGEST);
curl_setopt($ch, CURLOPT_USERPWD, $config['php']['cam_user'] . ':' . $config['php']['cam_password']);

if ($_GET['mjpeg'] != '1') {
    header("Content-Type: image/jpeg");
    $data = curl_exec($ch);
    echo $data;
} else {
    header("Content-Type: multipart/x-mixed-replace; boundary=cam-boundary");
    $ts = microtime(true);
    while (!connection_aborted()) {
        $data = curl_exec($ch);
        echo "--cam-boundary\r\n";
        echo "Content-Type: image/jpeg\r\n";
        echo "Content-Length: " . strlen($data) . "\r\n\r\n";
        echo $data;
        ob_flush();

        $ts = $ts + 0.5;
        @time_sleep_until($ts);
    }
}

curl_close($ch);

?>
