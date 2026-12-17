<?php

// ePaper 2,9" (TinyHA_ePaper): hodnoty a graf z VictoriaMetrics (../screen_data.php), stav vstupu ze SQLite;
// tlacitko displeje (?btn=1) prepina graf venku / vlhkost / obyvak / CO2
require_once(__DIR__ . '/../screen_data.php');
putenv('GDFONTPATH=' . realpath('./inc'));
$config = vm_config();

function imagebw($im)
{
    $pbm = "";
    $pix = 0;
    for ($y = 0; $y < imagesy($im); $y++) {
        for ($x = 0; $x < imagesx($im); $x++) {
            $rgb = imagecolorat($im, $x, $y);
            $r = ($rgb >> 16) & 0xFF;
            $g = ($rgb >> 8 ) & 0xFF;
            $b = $rgb & 0xFF;
            $gray = ($r + $g + $b) / 3;
            $idx = $y*imagesx($im)+$x;

            $pix = $pix << 1;
            $pix = $pix | (($gray < 160) ? 0 : 1);
            if ($idx%8 == 7) {
                $pbm = $pbm . chr($pix);
                $pix = 0;
            }
            imagesetpixel($im, $x, $y, ($gray < 160) ? 0x000000 : 0xFFFFFF);
        }
    }
    return "P4 296 128\n" . $pbm;
}

function imagettfcenter($image, $size, $x, $y, $color, $fontfile, $text)
{
    list($left, , $right, , , ) = imageftbbox($size, 0, $fontfile, $text);
    $left_offset = ($right - $left) / 2;
    $x = $x - $left_offset;
    imagettftext($image, $size, 0, (int)$x, (int)$y, $color, $fontfile, $text);  // (int) = orezani jako drivejsi implicitni prevod
}

function imagettfright($image, $size, $x, $y, $color, $fontfile, $text)
{
    list($left, , $right, , , ) = imageftbbox($size, 0, $fontfile, $text);
    $left_offset = ($right - $left);
    $x = $x - $left_offset;
    imagettftext($image, $size, 0, (int)$x, (int)$y, $color, $fontfile, $text);  // (int) = orezani jako drivejsi implicitni prevod
}

$db = new PDO('sqlite:'.$config['db']) or die("cannot open database");
$db->exec('ATTACH DATABASE "' . $config['db_ram'] . '" AS ram');

$im = imagecreatefrompng("inc/tinyha_empty.png");

$background_color = imagecolorallocate($im, 255, 255, 255);
$black = imagecolorallocate($im, 0, 0, 0);
$font = "arial";

$val = screen_values();
$sht30 = array(
    't'   => screen_fmt($val['temp'], '%.1f°C'),
    'co2' => screen_fmt($val['co2'], '%d'),
    'hum' => screen_fmt($val['hum'], '%d%%'));
$ds18b20 = array(
    't1' => screen_fmt($val['pantry'], '%.1f°C'),
    't3' => screen_fmt($val['garage'], '%.1f°C'),
    't5' => screen_fmt($val['out'], '%.1f°C'));

// stav vstupu z RAM DB daemonu (jako screen75.php): reed[0..7] - vstupy[0..7] - vystupy
$stmt = $db->query(
    "SELECT val FROM ram.state WHERE what = 101 and dt > datetime('now', '-30 second') LIMIT 1");
if (!($reed = $stmt->fetch(PDO::FETCH_NUM))) {
    $reed = array(0=>'XXXXXXXX-XXXXXXXX-XXXXXXXXXXXXXXXX');
}

$tank = array(
    0 => screen_fmt($val['tank_flow'], '%dl'),
    1 => screen_fmt($val['tank_volume'], '%dl'));

imagettfcenter($im, 14,  43, 33, $black, $font, $ds18b20['t5']);
imagettfcenter($im, 14, 127, 33, $black, $font, $sht30['t']);
imagettfcenter($im, 14, 198, 33, $black, $font, $sht30['hum']);
imagettfcenter($im, 14, 261, 33, $black, $font, $sht30['co2']);

imagettfcenter($im, 9,  206, 68, $black, $font, $reed[0][$config['io']['inp_garage']+8] == 'C' ? "zavřena" : "otevřena");
imagettfcenter($im, 11, 204, 84, $black, $font, $ds18b20['t3']);
imagettfcenter($im, 10, 206, 104, $black, $font, $tank[0]);

imagettfcenter($im, 11, 265, 58, $black, $font, "Špajz");
imagettfcenter($im, 11, 265, 78, $black, $font, $ds18b20['t1']);
imagettfcenter($im, 10, 265, 104, $black, $font, $tank[1]);
//imagettfcenter($im, 11, 265, 80, $black, $font, "N/A");
//imagettfcenter($im, 11, 265, 70, $black, $font, "vše");
//imagettfcenter($im, 11, 265, 87, $black, $font, "zavřeno");

$dow = array("ne", "po", "út", "st", "čt", "pá", "so");
imagettfcenter($im, 10,  27, 125, $black, $font, date("H:i"));
imagettfcenter($im, 10, 265, 125, $black, $font, $dow[date("w")] . date(" j.n."));

/*
if (isset($_GET['debug'])) {
$stmt = $db->query(
    "select avg(t5) from ds18b20".
    " where dt > datetime('now', '-3 day')".
    " group by strftime('%s', dt)/(3*86400/(150-1))".
    " order by dt asc");
$grval = $stmt->fetchAll(PDO::FETCH_COLUMN,0);
print_r($grval);
$grmin = floor(min($grval)/5)*5;
$grmax = ceil(max($grval)/5)*5;
echo $grmin;
echo $grmax;
foreach ($grval as &$val) $val = round(($val - $grmin) * 50 / ($grmax - $grmin));
print_r($grval);

return;
}
*/

session_id("def");
session_start();

if (isset($_GET['btn']) && $_GET['btn'] == '1') {
    if (!isset($_SESSION['graph']) || $_SESSION['graph'] >= 3) $_SESSION['graph'] = 0;
    else $_SESSION['graph']++;
}

$graph = array(0 => array('out', 5), 1 => array('hum', 10), 2 => array('temp', 1), 3 => array('co2', 100));
list($key, $round) = $graph[$_SESSION['graph'] ?? 0] ?? $graph[0];
$xlim = 150;
$ylim = 50;
$sc = screen_scale(screen_graphs(array($key), $xlim)[$key], $ylim, $round);
list($grval, $grmin, $grmax) = $sc ?? array(array(), 0, 0);

for ($i = -3; $i <= 0; $i++) imagettfcenter($im, 7, 170+$i*50, 107, $black, $font, $i."d");
imagettfright($im, 7, 18, 100, $black, $font, round($grmin));
imagettfright($im, 7, 18, 75, $black, $font, round(($grmin+$grmax)/2));
imagettfright($im, 7, 18, 50, $black, $font, round($grmax));
screen_line($im, $grval, 19, 96, $black);

$db = null;

$pbm = imagebw($im);

if (isset($_GET['png'])) {
    header("Content-type: image/png");
    imagepng($im);
} else {
    $old_time = $_SESSION['time'] ?? 0;
    $new_time = time();
    $old_values = $_SESSION['values'] ?? array(0, 0, 0, 0);
    $new_values = array($ds18b20['t5'], $sht30['t'], $sht30['hum'], $sht30['co2']);

    $refresh = ($new_time-$old_time > 10*60) ||
        (abs($old_values[0]-$new_values[0]) > 0.4) ||
        (abs($old_values[1]-$new_values[1]) > 0.2) ||
        (abs($old_values[2]-$new_values[2]) > 3) ||
        (abs($old_values[3]-$new_values[3]) > 20);

    if (($refresh && ($new_time-$old_time > 1*60)) || isset($_GET['reset']) || isset($_GET['btn'])) {
        $_SESSION['time'] = $new_time;
        $_SESSION['values'] = $new_values;
        //header("X-Beep: 1");
        header("Content-type: image/x-portable-bitmap");
        echo $pbm;
    } else {
        header("HTTP/1.1 304 Not Modified");
        header("Connection: close");
    }
}

imagedestroy($im);

?>
