<!DOCTYPE html>
<!-- Grafy z VictoriaMetrics (kroky 5 a 6, tinyha/docs/navrhy-server.md) -->
<html lang="cs">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>TinyHA grafy</title>
    <link rel="stylesheet" href="bootstrap/bootstrap.min.css">
    <style>
        body { padding: 8px; }
        .toolbar { margin-bottom: 8px; }
        /* Zpet je odkaz, skupiny inline-block: stejne svisle zarovnani a okraj, jinak je Zpet o par px niz */
        .toolbar > .btn, .toolbar .btn-group { display: inline-block; margin: 0 8px 6px 0; vertical-align: middle; }
        .dot { display: inline-block; width: 8px; height: 8px; border-radius: 4px; margin-right: 4px; vertical-align: 0; box-shadow: 0 0 0 1px #fff; }
        #status { color: #777; font-size: 12px; white-space: nowrap; }
        #status.error { color: #c00; }
        .panel-title-h { margin: 14px 0 2px 4px; font-size: 15px; font-weight: bold; }
        .chart { width: 100%; }
        #overview { margin: 4px 4px 0; font-size: 13px; }
        #overview .ov-upd { color: #555; margin-bottom: 4px; }
        #overview .late { color: #c00; }
        #overview .ov-body { display: flex; flex-wrap: wrap; align-items: flex-start; gap: 8px 64px; }
        #overview table { border-collapse: collapse; }
        #overview th, #overview td { padding: 1px 0 1px 14px; white-space: nowrap; text-align: left; }
        #overview th:first-child, #overview td:first-child { padding-left: 0; }
        #overview .ov-vals th { font-weight: bold; }
        #overview .ov-conn { color: #444; }
        #overview .ov-conn caption { padding: 0; color: #555; font-weight: bold; text-align: left; }
        #overview .ov-conn th { font-weight: normal; color: #777; text-align: left; cursor: help; }
        #overview .ov-conn th:first-child { cursor: default; }
        #overview .ov-conn td { font-variant-numeric: tabular-nums; }
        @media (max-width: 600px) {
            #overview { font-size: 12px; }
            #overview .ov-conn { max-width: 100%; display: block; overflow-x: auto; }
            #overview .ov-conn .c-lowbatt, #overview .ov-conn .c-cnt { display: none; }
            #overview th, #overview td { padding-left: 8px; }
        }
        #hint { display: none; position: fixed; left: 50%; top: 40%; transform: translateX(-50%); z-index: 100; pointer-events: none;
            background: rgba(0, 0, 0, 0.7); color: #fff; padding: 8px 14px; border-radius: 4px; }
        @media (max-width: 767px) {
            body { padding: 4px; }
            .toolbar { margin-bottom: 2px; }
            .toolbar > .btn, .toolbar .btn-group { margin: 0 4px 4px 0; }
            .toolbar .btn-sm { padding: 4px 7px; }
            .panel-title-h { margin: 6px 0 0 2px; font-size: 13px; }
        }
    </style>
</head>
<body>
    <div class="toolbar">
        <a href="index.php" class="btn btn-default btn-sm">Zpět</a>
        <div class="btn-group" id="dashboards"></div>
        <div class="btn-group" id="ranges">
            <button class="btn btn-default btn-sm" data-r="6h">6 h</button>
            <button class="btn btn-default btn-sm" data-r="24h">24 h</button>
            <button class="btn btn-default btn-sm" data-r="3d">3 d</button>
            <button class="btn btn-default btn-sm" data-r="7d">7 d</button>
            <button class="btn btn-default btn-sm" data-r="30d">30 d</button>
            <button class="btn btn-default btn-sm" data-r="90d">90 d</button>
            <button class="btn btn-default btn-sm" data-r="1y">1 rok</button>
            <button class="btn btn-default btn-sm" data-r="3y">3 roky</button>
            <button class="btn btn-default btn-sm" data-r="max" title="Celá historie">max</button>
        </div>
        <div class="btn-group" id="events" title="Události v grafech">
            <button class="btn btn-default btn-sm" id="ev-bell"><span class="dot" style="background: #e67e22"></span>zvonek</button>
            <button class="btn btn-default btn-sm" id="ev-email"><span class="dot" style="background: #e60000"></span>e-mail</button>
            <button class="btn btn-default btn-sm" id="ev-alarm"><span class="dot" style="background: #3498db"></span>alarm</button>
            <button class="btn btn-default btn-sm" id="ev-power"><span class="dot" style="background: #c0392b"></span>napájení</button>
            <button class="btn btn-default btn-sm" id="ev-restart"><span class="dot" style="background: #7f8c8d"></span>restart</button>
        </div>
        <span id="status"></span>
    </div>
    <div id="overview" style="display: none"></div>
    <div id="panels"></div>
    <div id="hint">Zoom grafu: Ctrl + kolečko</div>

    <script src="lib/echarts.min.js"></script>
    <script src="js/graphs-vm.js?v=<?= filemtime(__DIR__ . '/js/graphs-vm.js') ?>"></script>  <!-- verze proti cache v telefonu -->
</body>
</html>
