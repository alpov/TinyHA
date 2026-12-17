<?php

// ePaper 7,5" (TinyHA_ePaper_v2): hodnoty a grafy z VictoriaMetrics (../screen_data.php), stav vstupu a zvonek
// ze SQLite, pocasi z OpenWeather
require_once(__DIR__ . '/../screen_data.php');
putenv('GDFONTPATH=' . realpath('./inc'));
$config = vm_config();
$im = imagecreatefrompng("inc/tinyha_empty75.png");
$background_color = imagecolorallocate($im, 255, 255, 255);
$black = imagecolorallocate($im, 0, 0, 0);
$font = "arial";
$bw_thresh = 150;
$api_weather = $config['php']['api_weather'];
$api_forecast = $config['php']['api_forecast'];
$dow = array("ne", "po", "út", "st", "čt", "pá", "so");
$dow_full = array("neděle", "pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota");

function imagebw($im)
{
    global $bw_thresh;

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
            $pix = $pix | (($gray < $bw_thresh) ? 0 : 1);
            if ($idx%8 == 7) {
                $pbm = $pbm . chr($pix);
                $pix = 0;
            }
            imagesetpixel($im, $x, $y, ($gray < $bw_thresh) ? 0x000000 : 0xFFFFFF);
        }
    }
    return "P4 640 384\n" . $pbm;
}

function imagebox($im, $x0, $y0, $xlim, $ylim)
{
    global $black;

    for ($w = 0; $w < 5; $w++) {
	imagerectangle($im, $x0+$w, $y0+$w, $xlim-$w, $ylim-$w, $black);
    }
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

// Graf za 3 dny: $values = screen_graphs() (jedna hodnota na pixel), $round = zaokrouhleni osy
function makegraph($im, $values, $round, $x0, $y0, $xlim, $ylim)
{
    global $black, $font;

    $sc = screen_scale($values, $ylim, $round);
    if ($sc === null) return;
    list($grval, $grmin, $grmax) = $sc;

    $xcnt = 12;
    $ycnt = floor($ylim/20);
    for ($y = 0; $y < $ycnt; $y++) {
        imagettfright($im, 7, $x0-5, $y0+4-$y*$ylim/($ycnt-1), $black, $font, round($grmin+($grmax-$grmin)*$y/($ycnt-1), 1));
	imageline($im, $x0-2, (int)($y0-$y*$ylim/($ycnt-1)), $x0, (int)($y0-$y*$ylim/($ycnt-1)), $black);
	for ($x = 1; $x <= $xcnt; $x++) {
	    imagesetpixel($im, (int)($x0+$x*($xlim/$xcnt)), (int)($y0-$y*($ylim/($ycnt-1))), $black);
	}
    }
    screen_line($im, $grval, $x0, $y0, $black);
}

function searchForDT($dt, $array) {
   foreach ($array as $key) {
       if ($key['dt'] === $dt) return $key;
   }
   return null;
}

function makeall($im, $db, $ds18b20, $sht30, $reed, $tank, $doorbell, $warnbox)
{
    global $black, $font, $api_weather, $api_forecast, $dow, $dow_full, $config;

    imagettfcenter($im, 14,  53,  41, $black, $font, $ds18b20['t5']);
    imagettfcenter($im, 14, 157,  41, $black, $font, $sht30['t']);
    imagettfcenter($im, 14, 241,  41, $black, $font, $sht30['hum']);
    imagettfcenter($im, 14, 322,  41, $black, $font, $sht30['co2']);
    imagettfcenter($im, 14, 427,  41, $black, $font, $ds18b20['t3']);
    imagettfcenter($im, 14, 530,  41, $black, $font, $ds18b20['t1']);
    if ($sht30['co2'] > 1200) imagebox($im, 277, 0, 366, 48); // co2
    
    imagettfcenter($im, 9,  440,  85, $black, $font, $reed[0] == 'C' ? "zavřeno" : "otevřeno");
    imagettfcenter($im, 9,  440, 124, $black, $font, ($reed[1] == 'C' && $reed[2] == 'C' && $reed[3] == 'C' && $reed[4] == 'C') ? "zavřeno" : "otevřeno");
    imagettfcenter($im, 9,  440, 167, $black, $font, ($reed[5] == 'C' && $reed[6] == 'C' && $reed[7] == 'C') ? "zavřeno" : "otevřeno");
    imagettfcenter($im, 9,  362, 167, $black, $font, $reed[$config['io']['inp_garage']+8] == 'C' ? "zavřeno" : "otevřeno");
    imagettfcenter($im, 10, 360,  93, $black, $font, $tank[0]);
    imagettfcenter($im, 10, 360, 115, $black, $font, $tank[1]);
    if ($warnbox[0]) imagebox($im, 400, 52, 478, 94); // vst.dvere
    if ($warnbox[1]) imagebox($im, 400, 89, 478, 131); // terasa
    if ($warnbox[2]) imagebox($im, 322, 133, 397, 176); // garaz
    if ($warnbox[3]) imagebox($im, 322, 52, 396, 129); // cerpadlo
    
    imagettfcenter($im, 10, 608,  20, $black, $font, $dow[date("w")] . date(" j.n."));
    imagettfcenter($im, 10, 608,  40, $black, $font, date("H:i"));

    if (!empty($doorbell)) {
        imagettfcenter($im, 10, 565,  174, $black, $font, "Zvonek @ ".$doorbell[0].(count($doorbell)>1?"+":""));
    }
    
    $graphs = screen_graphs(array('out', 'temp', 'co2'), 274);
    makegraph($im, $graphs['out'], 1, 29, 177, 274, 110);
    makegraph($im, $graphs['temp'], 1, 29, 270, 274, 63);
    makegraph($im, $graphs['co2'], 200, 29, 364, 274, 63);

    $ctx = stream_context_create(array('http'=>array('timeout'=>5)));
    $json = file_get_contents($api_weather, false, $ctx);
    $weather = json_decode($json, true);
    $json = file_get_contents($api_forecast, false, $ctx);
    $forecast = json_decode($json, true);
    
    $deg = (int)($weather['wind']['deg'] + 22.5) % 360;
    if (!array_key_exists('deg', $weather['wind'])) $wind = "";
    elseif ($deg <= 22.5) $wind = "S ";
    elseif ($deg <= 67.5) $wind = "SV ";
    elseif ($deg <= 112.5) $wind = "SV ";
    elseif ($deg <= 157.5) $wind = "V ";
    elseif ($deg <= 202.5) $wind = "JV ";
    elseif ($deg <= 247.5) $wind = "J ";
    elseif ($deg <= 292.5) $wind = "JZ ";
    elseif ($deg <= 337.5) $wind = "Z ";
    else $wind = "SZ ";
    
    if (array_key_exists('rain', $weather) && array_key_exists('snow', $weather)) $rain = strval($weather['rain']['1h'] + $weather['snow']['1h'])."mm";
    elseif (array_key_exists('rain', $weather)) $rain = $weather['rain']['1h']."mm";
    elseif (array_key_exists('snow', $weather)) $rain = $weather['snow']['1h']."mm";
    else $rain = "---";
    
    imagettftext($im, 10,0, 506, 199, $black, $font, round($weather['main']['temp'], 1).'°C');
    imagettftext($im, 10,0, 506, 218, $black, $font, $weather['main']['pressure'].'hpa');
    imagettftext($im, 10,0, 506, 237, $black, $font, $weather['main']['humidity'].'%');
    imagettftext($im, 10,0, 506, 256, $black, $font, $wind.round($weather['wind']['speed'], 0).'m/s');
    imagettftext($im, 10,0, 506, 275, $black, $font, $rain);
    imagettfcenter($im, 10, 608, 224, $black, $font, date("H:i", $weather['sys']['sunrise']));
    imagettfcenter($im, 10, 608, 276, $black, $font, date("H:i", $weather['sys']['sunset']));
    
    $icon = imagecreatefrompng("inc/".$weather['weather']['0']['icon'].".png");
    imagecopy($im, $icon, 353, 197, 0, 0, 60, 48);
    imagedestroy($icon);
    imagettfcenter($im, 11, 384, 260, $black, $font, $weather['weather']['0']['description'], 1);
    
    $dt = strtotime("tomorrow noon utc");
    for ($day = 0; $day < 4; $day++) {
        $fcday = searchForDT($dt + $day*86400, $forecast['list']);
        $fcnight = searchForDT($dt + $day*86400-6*3600, $forecast['list']);
    
        imagettfcenter($im, 9, 360+$day*80, 300, $black, $font, $dow_full[date("w", $fcday['dt'])]);
        $icon = imagecreatefrompng("inc/".$fcday['weather']['0']['icon'].".png");
        imagecopy($im, $icon, 330+$day*80, 302, 0, 0, 60, 48);
        imagedestroy($icon);
        imagettfcenter($im, 9, 360+$day*80, 360, $black, $font, $fcday['weather']['0']['description']);
        imagettfcenter($im, 10, 360+$day*80, 378, $black, $font, round($fcnight['main']['temp'], 0).' / '.round($fcday['main']['temp'], 0).'°C');
    }
}

$db = new PDO('sqlite:'.$config['db']) or die("cannot open database");
$db->exec('ATTACH DATABASE "' . $config['db_ram'] . '" AS ram');

$val = screen_values();
$sht30 = array(
    't'   => screen_fmt($val['temp'], '%.1f°C'),
    'co2' => screen_fmt($val['co2'], '%d'),
    'hum' => screen_fmt($val['hum'], '%d%%'));
$ds18b20 = array(
    't1' => screen_fmt($val['pantry'], '%.1f°C'),
    't3' => screen_fmt($val['garage'], '%.1f°C'),
    't5' => screen_fmt($val['out'], '%.1f°C'));

$stmt = $db->query(
    "SELECT val FROM ram.state WHERE what = 101 and dt > datetime('now', '-30 second') LIMIT 1");
if (!($reed = $stmt->fetch(PDO::FETCH_NUM))) {
    $reed = array(0=>'XXXXXXXX-XXXXXXXX-XXXXXXXXXXXXXXXX');
}
$warnbox = array(0, 0, 0, 0);
if ($reed[0][0] != 'C') $warnbox[0] = 1; // vst.dvere
if ($reed[0][3] != 'C') $warnbox[1] = 1; // terasa
if ($reed[0][$config['io']['inp_garage']+8] != 'C') $warnbox[2] = 1; // garaz
if ($reed[0][$config['io']['out_pump']+17] != '0') $warnbox[3] = 1; // cerpadlo

$tank = array(
    0 => screen_fmt($val['tank_flow'], '%dl'),
    1 => screen_fmt($val['tank_volume'], '%dl'));

$stmt = $db->query(
    "select strftime('%H:%M', dt, 'localtime') from log".
    " where what = 202 and dt > datetime('now', 'start of day')".
    " order by id desc limit 2");
$doorbell = $stmt->fetchAll(PDO::FETCH_COLUMN,0);

if (isset($_GET['png'])) {
    makeall($im, $db, $ds18b20, $sht30, $reed[0], $tank, $doorbell, $warnbox);
    header("Content-type: image/png");
    imagebw($im);
    imagepng($im);
} else {
    session_id("def75");
    session_start();

    $old_time = $_SESSION['time'] ?? 0;
    $new_time = time();
    $old_values = $_SESSION['values'] ?? array(0, 0, 0, 0);
    $new_values = array($ds18b20['t5'], $sht30['t'], $sht30['hum'], $sht30['co2']);
    $old_warnbox = $_SESSION['warnbox'] ?? null;
    $new_warnbox = $warnbox;
    foreach ($new_values as &$val) $val = floatval(trim($val, " °C%"));

    $refresh = ($new_time-$old_time > 10*60) ||
        (abs($old_values[0]-$new_values[0]) > 0.8) ||
        (abs($old_values[1]-$new_values[1]) > 0.4) ||
        (abs($old_values[2]-$new_values[2]) > 5) ||
        (abs($old_values[3]-$new_values[3]) > 50);
    $refresh = $refresh && ($new_time-$old_time > 1*60);
    $refresh = $refresh || ($old_warnbox !== $new_warnbox);

    if ($refresh || isset($_GET['reset'])) {
        $_SESSION['time'] = $new_time;
        $_SESSION['values'] = $new_values;
        $_SESSION['warnbox'] = $new_warnbox;
        makeall($im, $db, $ds18b20, $sht30, $reed[0], $tank, $doorbell, $warnbox);
        $pbm = imagebw($im);
        header("Content-type: image/x-portable-bitmap");
        echo $pbm;
    } else {
        header("HTTP/1.1 304 Not Modified");
        header("Connection: close");
    }
}

$db = null;
imagedestroy($im);

?>
