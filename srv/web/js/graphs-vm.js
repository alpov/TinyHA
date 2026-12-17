// Grafy z VictoriaMetrics pres api/series.php a api/events.php (kroky 5 a 6, tinyha/docs/navrhy-server.md).
// Popis panelu je v dashboards.json, tady jen vykresleni v ECharts. Cas v API v s, v ECharts v ms.
// URL: ?d=house&r=7d | &from=S&to=E, pri zoomu navic &zs=S&ze=E (lze poslat odkaz).
(function () {
    'use strict';

    // max = od zacatku dat dashboardu (meta.since)
    var RANGES = { '6h': 6 * 3600, '24h': 86400, '3d': 3 * 86400, '7d': 7 * 86400, '30d': 30 * 86400, '90d': 90 * 86400,
        '1y': 365 * 86400, '3y': 3 * 365 * 86400, 'max': null };
    var COLORS = ['#5470c6', '#91cc75', '#fac858', '#ee6666', '#73c0de', '#3ba272', '#fc8452', '#9a60b4', '#ea7ccc'];
    var EVENT_COLORS = { bell: '#e67e22', power: '#c0392b', alarm: '#3498db', email: '#e60000', restart: '#7f8c8d' };
    var EVENT_SITES = { bell: ['tinyha'], email: ['tinyha'], alarm: ['tinyha'], power: ['tinyha'], restart: ['tinyha', 'chalupa'] };
    // alarm a vypadek napajeni jako podbarvena obdobi, zvonek a e-mail z alarmu jako znacky u horniho okraje
    var PERIOD_COLORS = { alarm: 'rgba(52, 152, 219, 0.13)', power: 'rgba(192, 57, 43, 0.3)' };
    var PERIOD_TEXT = { alarm: 'Alarm zapnut', power: 'Výpadek napájení' };
    var PERIOD_MIN_PX = 3;     // nejmensi sirka pasu v px (vypadky trvaji sekundy)
    var eventShown = { bell: true, email: true, alarm: true, power: true, restart: true };  // tlacitka v liste
    var OVERVIEW_LATE = 3600;  // s po ocekavane davce, kdy je prehled chalupy oznacen jako zpozdeny
    var STATE_GAP = 1.5;       // vzdalenost pasu stavovych serii na ose y
    var ZOOM_DELAY = 400;      // ms po posledni zmene zoomu, nez se stahnou jemnejsi data
    var DETAIL_RATIO = 0.6;    // jemnejsi data, kdyz je okno mensi nez tato cast rozsahu
    // telefon: nizsi grafy, mensi okraje a pismo; dotyk: tazeni jednim prstem posouva stranku, zoom dvema prsty
    var COMPACT = window.matchMedia('(max-width: 767px)').matches;
    var TOUCH = window.matchMedia('(pointer: coarse)').matches;
    var FONT = COMPACT ? 10 : 12;

    var params = new URLSearchParams(location.search);
    var dashId = params.get('d') || 'house';
    var meta = null;
    var range = null;          // {r, start, end} v s
    var zoom = null;           // {start, end} v s, null = cely rozsah
    var panels = [];           // {meta, chart, base, detail: {start, end, series} | null, selected: {label: bool}}
    var events = [];
    var eventsBefore = {};     // {alarm, power}: stav pred zacatkem rozsahu

    function syncEventButtons() {
        Object.keys(eventShown).forEach(function (type) {
            $('ev-' + type).className = 'btn btn-sm ' + (eventShown[type] ? 'btn-primary' : 'btn-default');
        });
    }
    var zoomTimer = null;
    var loadSeq = 0;

    function $(id) { return document.getElementById(id); }

    function status(text, error) {
        var el = $('status');
        el.textContent = text;
        el.className = error ? 'error' : '';
    }

    // napoveda pri koleckovani nad grafem bez Ctrl (kolecko posouva stranku)
    var hintTimer = null;
    function wheelHint() {
        var el = $('hint');
        el.style.display = 'block';
        clearTimeout(hintTimer);
        hintTimer = setTimeout(function () { el.style.display = 'none'; }, 1500);
    }

    function api(url) {
        return fetch(url, { credentials: 'same-origin' }).then(function (r) {
            if (!r.ok) throw new Error(url.split('?')[0] + ': HTTP ' + r.status);
            return r.json();
        });
    }

    function pad(n) { return (n < 10 ? '0' : '') + n; }

    function fmtTime(ms, withYear) {
        var d = new Date(ms);
        return d.getDate() + '.' + (d.getMonth() + 1) + '.' + (withYear ? d.getFullYear() + ' ' : ' ') +
            pad(d.getHours()) + ':' + pad(d.getMinutes());
    }

    // cas v s jako 19.11.2026 07:21:00 (prehled chalupy)
    function fmtFull(t) {
        var d = new Date(t * 1000);
        return fmtTime(t * 1000, true) + ':' + pad(d.getSeconds());
    }

    // ---- svisla mrizka ----
    // Cary na hranicich mistniho casu (hodiny, pulnoci, pondeli, mesice, ctvrtleti, pololeti, roky):
    // nejjemnejsi krok s nejvyse GRID_MAX carami v okne, od 2 dnu nejvys po dnech (pres pulnoc).
    var GRID_MAX = 10;
    var GRID_STEPS = [['h', 1], ['h', 2], ['h', 3], ['h', 6], ['h', 12], ['d', 1], ['w', 1],
        ['m', 1], ['m', 3], ['m', 6], ['y', 1], ['y', 2], ['y', 5]];

    function gridFloor(d, unit, n) {
        if (unit === 'h') { d.setMinutes(0, 0, 0); d.setHours(Math.floor(d.getHours() / n) * n); return; }
        d.setHours(0, 0, 0, 0);
        if (unit === 'w') d.setDate(d.getDate() - (d.getDay() + 6) % 7);
        if (unit === 'm') { d.setDate(1); d.setMonth(Math.floor(d.getMonth() / n) * n); }
        if (unit === 'y') { d.setMonth(0, 1); d.setFullYear(Math.floor(d.getFullYear() / n) * n); }
    }

    function gridNext(d, unit, n) {
        if (unit === 'h') d.setHours(d.getHours() + n);
        else if (unit === 'd') d.setDate(d.getDate() + n);
        else if (unit === 'w') d.setDate(d.getDate() + 7 * n);
        else if (unit === 'm') d.setMonth(d.getMonth() + n);
        else d.setFullYear(d.getFullYear() + n);
    }

    function gridTicks(a, b) {  // ms
        for (var i = 0; i < GRID_STEPS.length; i++) {
            var unit = GRID_STEPS[i][0], n = GRID_STEPS[i][1];
            if (unit === 'h' && b - a >= 2 * 86400000) continue;
            var d = new Date(a), ticks = [];
            gridFloor(d, unit, n);
            for (; d.getTime() <= b && ticks.length <= GRID_MAX; gridNext(d, unit, n)) if (d.getTime() >= a) ticks.push(d.getTime());
            if (ticks.length <= GRID_MAX) return { ticks: ticks, unit: unit };
        }
        return { ticks: [], unit: 'y' };
    }

    function gridLabel(ms, unit) {
        var d = new Date(ms);
        if (unit === 'h' && (d.getHours() || d.getMinutes())) return d.getHours() + ':' + pad(d.getMinutes());
        if (unit === 'h' || unit === 'd' || unit === 'w') return d.getDate() + '.' + (d.getMonth() + 1) + '.';
        if (unit === 'm') return (d.getMonth() + 1) + '/' + d.getFullYear();
        return '' + d.getFullYear();
    }

    function xGrid() {
        var win = zoom || range;
        var g = gridTicks(win.start * 1000, win.end * 1000);
        return { axisTick: { customValues: g.ticks },
            axisLabel: { fontSize: FONT, hideOverlap: true, customValues: g.ticks, formatter: function (v) { return gridLabel(v, g.unit); } },
            splitLine: { show: true, lineStyle: { color: '#c4c9d4' } } };  // svetlejsi na telefonu (1 px pri vysokem DPR) neni videt
    }

    function fmtStep(s) {
        return s < 3600 ? (s / 60) + ' min' : s < 86400 ? (Math.round(s / 360) / 10) + ' h' : (Math.round(s / 8640) / 10) + ' d';
    }

    function num(v) {
        if (v === null || v === undefined) return '-';
        return Math.abs(v) >= 100 ? v.toFixed(0) : Math.abs(v) >= 10 ? v.toFixed(1) : v.toFixed(2);
    }

    // denni hodnoty (spotreba, prirustek citace): radky [od, v, do]
    function isDay(s) { return s.type === 'daily' || s.type === 'increase' || s.type === 'daymax'; }

    // ---- rozsah a URL ----

    function readRange() {
        var now = Math.floor(Date.now() / 1000);
        if (params.get('from') && params.get('to')) {
            range = { r: null, start: +params.get('from'), end: +params.get('to') };
        } else {
            var r = RANGES.hasOwnProperty(params.get('r')) ? params.get('r') : meta.range;
            if (tooShort(r)) r = meta.min_range;
            range = { r: r, start: rangeStart(r, now), end: now };
        }
        zoom = params.get('zs') && params.get('ze') ? { start: +params.get('zs'), end: +params.get('ze') } : null;
    }

    function rangeStart(r, now) {
        return r === 'max' ? meta.since : now - RANGES[r];
    }

    // rozsah kratsi nez min_range dashboardu (Chalupa posila data ridce)
    function tooShort(r) {
        return !!meta.min_range && r !== 'max' && RANGES[r] < RANGES[meta.min_range];
    }

    function setActive(selector, attr, value) {
        var buttons = document.querySelectorAll(selector);
        for (var i = 0; i < buttons.length; i++) {
            buttons[i].className = 'btn btn-sm ' + (buttons[i].getAttribute(attr) === value ? 'btn-primary' : 'btn-default');
            if (attr === 'data-r') buttons[i].disabled = tooShort(buttons[i].getAttribute(attr));
        }
    }

    function writeUrl() {
        var p = new URLSearchParams();
        p.set('d', dashId);
        if (range.r) p.set('r', range.r);
        else { p.set('from', range.start); p.set('to', range.end); }
        if (zoom) { p.set('zs', zoom.start); p.set('ze', zoom.end); }
        history.replaceState(null, '', '?' + p.toString());
        setActive('#ranges button', 'data-r', range.r);
        setActive('#dashboards button', 'data-d', dashId);
    }

    function setRange(r, start, end) {
        var now = Math.floor(Date.now() / 1000);
        range = r ? { r: r, start: rangeStart(r, now), end: now } : { r: null, start: start, end: end };
        zoom = null;
        load();
    }

    // ---- data ----

    function fetchPanel(p, start, end) {
        return api('api/series.php?dashboard=' + encodeURIComponent(dashId) + '&panel=' + encodeURIComponent(p.meta.id) +
            '&start=' + start + '&end=' + end);
    }

    function load() {
        var seq = ++loadSeq;
        var t0 = performance.now();
        writeUrl();
        status('načítám…');
        var jobs = panels.map(function (p) {
            return fetchPanel(p, range.start, range.end).then(function (res) {
                if (seq !== loadSeq) return;
                p.base = res;
                p.detail = null;
            });
        });
        events = [];
        eventsBefore = {};
        if (meta.overview) loadOverview();
        if (meta.events) {
            jobs.push(api('api/events.php?site=' + meta.events + '&start=' + range.start + '&end=' + range.end).then(function (res) {
                if (seq !== loadSeq) return;
                events = res.events;
                eventsBefore = res.before;
            }));
        }
        Promise.all(jobs).then(function () {
            if (seq !== loadSeq) return;
            panels.forEach(function (p) { render(p, true); });
            status('krok ' + fmtStep(panels[0].base.step) + monthsNote() + ', ' + Math.round(performance.now() - t0) + ' ms');
            if (zoom) loadDetail();
        }).catch(function (e) { status(e.message, true); });
    }

    function monthsNote() {
        return panels.some(function (p) { return p.base.months && p.meta.series.some(isDay); }) ? ', denní hodnoty po měsících' : '';
    }

    // ---- prehled poslednich hodnot (Chalupa) ----

    function fmtDur(s) {
        s = Math.abs(s);
        var h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
        return h >= 48 ? Math.round(h / 24) + ' d' : h ? h + ' h ' + m + ' min' : m + ' min';
    }

    // sloupce tabulky poslednich spojeni: [klic, nadpis, vysvetlivka]
    var CONN_COLS = [['ip', 'IP', 'adresa v síti operátora'], ['cnt', 'záznamů', 'počet záznamů v dávce'],
        ['itplus', 'IT+', 'počet čidel IT+'], ['lowbatt', 'slabá bat.', 'čidla se slabou baterií'],
        ['signalq', 'signál', 'síla signálu GSM (CSQ)'], ['gsm', 'spojení č.', 'čítač spojení GSM']];

    function loadOverview() {
        var el = $('overview');
        api('api/series.php?dashboard=' + encodeURIComponent(dashId) + '&overview=1').then(function (o) {
            var now = Date.now() / 1000;
            var upd = '';
            if (o.last) {
                upd = 'Data z ' + fmtFull(o.last);
                if (now > o.next + OVERVIEW_LATE) {
                    upd += ' · <span class="late">další dávka měla přijít ' + fmtFull(o.next) +
                        ', zpoždění ' + fmtDur(now - o.next) + '</span>';
                } else {
                    upd += ' · další ' + fmtFull(o.next) + (o.next > now ? ' (za ' + fmtDur(o.next - now) + ')' : '');
                }
            }
            if (o.link) upd += (upd ? ' · ' : '') + '<a href="' + o.link.href + '">' + o.link.text + '</a>';
            var vals = o.rows.map(function (r) {
                return '<tr><th>' + r.label + '</th>' + r.items.map(function (it) {
                    return '<td>' + (it.v === null ? '–' : it.v.toFixed(it.digits) + ' ' + it.unit) + '</td>';
                }).join('') + '</tr>';
            });
            var html = '<div class="ov-upd">' + upd + '</div><div class="ov-body"><table class="ov-vals">' + vals.join('') + '</table>';
            if (o.connections.length) {
                html += '<table class="ov-conn"><caption>Poslední spojení</caption><tr><th>čas</th>' + CONN_COLS.map(function (c) {
                    return '<th class="c-' + c[0] + '" title="' + c[2] + '">' + c[1] + '</th>';
                }).join('') + '</tr>' + o.connections.map(function (r) {
                    return '<tr><td>' + fmtFull(r.t) + '</td>' + CONN_COLS.map(function (c) {
                        return '<td class="c-' + c[0] + '">' + r[c[0]] + '</td>';
                    }).join('') + '</tr>';
                }).join('') + '</table>';
            }
            el.innerHTML = html + '</div>';
            el.style.display = '';
        }).catch(function (e) { el.textContent = e.message; });
    }

    // jemnejsi data pro zazoomovane okno (+ okraj, aby posun nebyl hned hruby)
    function loadDetail() {
        var seq = loadSeq;
        if (!zoom || (zoom.end - zoom.start) > DETAIL_RATIO * (range.end - range.start)) {
            panels.forEach(function (p) { p.detail = null; render(p, false); });  // i kvuli udalostem (zobrazeni podle okna)
            status('krok ' + fmtStep(panels[0].base.step) + monthsNote());
            return;
        }
        var margin = Math.round((zoom.end - zoom.start) * 0.2);
        var start = Math.max(range.start, zoom.start - margin), end = Math.min(range.end, zoom.end + margin);
        var t0 = performance.now();
        status('načítám detail…');
        Promise.all(panels.map(function (p) {
            return fetchPanel(p, start, end).then(function (res) { return { p: p, res: res }; });
        })).then(function (list) {
            if (seq !== loadSeq) return;
            list.forEach(function (x) {
                x.p.detail = { start: start, end: end, step: x.res.step, series: x.res.series };
                render(x.p, false);
            });
            status('krok ' + fmtStep(list[0].res.step) + ' (detail), ' + Math.round(performance.now() - t0) + ' ms');
        }).catch(function (e) { status(e.message, true); });
    }

    // radky serie j: zakladni rozsah, v okne detailu nahrazene jemnejsimi daty (u dennich hodnot napr. mesice
    // nahrazene dny, radky [od, v, do] zasahujici do okna detailu se vynechaji)
    function rows(p, j) {
        var base = p.base.series[j].data;
        if (!p.detail) return base;
        var a = p.detail.start, b = p.detail.end, day = isDay(p.meta.series[j]);
        var detail = p.detail.series[j].data;
        if (!day) {
            return base.filter(function (r) { return r[0] < a; }).concat(detail, base.filter(function (r) { return r[0] > b; }));
        }
        if (!detail.length) return base;
        a = detail[0][0];
        b = detail[detail.length - 1][2];
        return base.filter(function (r) { return r[2] <= a; }).concat(detail, base.filter(function (r) { return r[0] >= b; }));
    }

    // radek [od, v, do] delsi nez par dni je mesicni soucet
    function isMonthRow(r) { return r[2] - r[0] > 3 * 86400; }

    // ---- vykresleni ----

    // denni radky [od, v, do] jako schody pres cely den (sloupce na casove ose by posunuly osu)
    function dayPoints(data) {
        var pts = [];
        data.forEach(function (r, k) {
            pts.push([r[0] * 1000, r[1]], [r[2] * 1000, r[1]]);
            if (k + 1 < data.length && data[k + 1][0] !== r[2]) pts.push([r[2] * 1000 + 1, null]);
        });
        return pts;
    }

    // obdobi [od, do] z udalosti zapnuto/vypnuto; opakovany stejny stav se ignoruje, neukoncene trva do konce rozsahu
    function periods(type) {
        var out = [], from = eventsBefore[type] ? range.start : null;
        events.forEach(function (e) {
            if (e.type !== type) return;
            if (e.on && from === null) from = e.t;
            else if (!e.on && from !== null) { out.push([from, e.t]); from = null; }
        });
        if (from !== null) out.push([from, range.end]);
        return out;
    }

    // horni okraj osy y prvni serie (pro znacky zvonku)
    function yTop(p) {
        if (p.meta.series[0].type === 'state') return (p.meta.series.length - 1) * STATE_GAP + 1.2;
        return yRanges(p)[p.meta.series[0].axis || 0].max;
    }

    function buildSeries(p) {
        var out = [];
        var stateIdx = 0;
        var dayCount = p.meta.series.filter(isDay).length;
        p.meta.series.forEach(function (s, j) {
            var color = COLORS[j % COLORS.length];
            var data = rows(p, j);
            if (isDay(s)) {
                // plocha jen u jedine denni serie v panelu, u vice by se prekryvaly
                out.push({ id: 'm' + j, name: s.label, type: 'line', yAxisIndex: s.axis, color: color, showSymbol: false,
                    silent: true, z: 0, lineStyle: { width: dayCount > 1 ? 1.5 : 1, opacity: dayCount > 1 ? 1 : 0.6 },
                    areaStyle: dayCount > 1 ? null : { opacity: 0.2 }, data: dayPoints(data) });
            } else if (s.type === 'state') {
                var off = stateIdx++ * STATE_GAP;
                out.push({ id: 'm' + j, name: s.label, type: 'line', step: 'end', showSymbol: false, color: color,
                    lineStyle: { width: 1.5 }, areaStyle: { origin: off, opacity: 0.25 },
                    data: data.map(function (r) { return [r[0] * 1000, r[1] === null ? null : off + r[1], r[1]]; }) });
            } else {
                // pas min/max: spodni hranice + rozdil naskladany nad ni, se stejnym jmenem jako cara (legenda skryje vse)
                out.push({ id: 'lo' + j, name: s.label, type: 'line', stack: 'band' + j, showSymbol: false, silent: true,
                    yAxisIndex: s.axis, lineStyle: { opacity: 0 }, color: color, z: 1,
                    data: data.map(function (r) { return [r[0] * 1000, r.length > 2 ? r[2] : null]; }) });
                out.push({ id: 'hi' + j, name: s.label, type: 'line', stack: 'band' + j, showSymbol: false, silent: true,
                    yAxisIndex: s.axis, lineStyle: { opacity: 0 }, areaStyle: { opacity: 0.18 }, color: color, z: 1,
                    data: data.map(function (r) { return [r[0] * 1000, r.length > 2 && r[2] !== null ? r[3] - r[2] : null]; }) });
                out.push({ id: 'm' + j, name: s.label, type: 'line', showSymbol: false, color: color, z: 3,
                    yAxisIndex: s.axis, lineStyle: { width: 1.5 },
                    data: data.map(function (r) { return [r[0] * 1000, r[1], r.length > 2 ? r[2] : null, r.length > 2 ? r[3] : null]; }) });
            }
        });
        // na prvni serii: limity jako vodorovne cary, alarm a vypadky jako pasy, zvonek jako znacky nahore
        var first = out.filter(function (x) { return x.id === 'm0'; })[0];
        var limits = (p.meta.limits || []).map(function (v) {
            return { yAxis: v, name: v + ' ' + p.meta.units[0], lineStyle: { color: '#d9534f', type: 'dashed', width: 1.5 },
                label: { show: true, position: 'insideEndTop', formatter: '{b}', color: '#d9534f', fontSize: FONT } };
        });
        if (limits.length) first.markLine = { silent: true, symbol: ['none', 'none'], animation: false, data: limits };
        if (!meta.events) return out;
        // markArea a markPoint vzdy (i prazdne): render(p, false) slucuje volby, vynechane by zustaly z minula
        var win = zoom || range, m = gridLR();
        var minW = (win.end - win.start) * PERIOD_MIN_PX / Math.max(1, p.chart.getWidth() - m.left - m.right);
        var areas = [];
        ['alarm', 'power'].forEach(function (type) {
            if (!eventShown[type]) return;
            periods(type).forEach(function (pr) {
                areas.push([{ xAxis: pr[0] * 1000, itemStyle: { color: PERIOD_COLORS[type] },
                    name: PERIOD_TEXT[type] + ' ' + fmtTime(pr[0] * 1000, false) + ' – ' + fmtTime(pr[1] * 1000, false) },
                    { xAxis: Math.max(pr[1], pr[0] + minW) * 1000 }]);
            });
        });
        first.markArea = { silent: false, animation: false, label: { show: false },
            emphasis: { label: { show: true, position: 'insideTop', formatter: '{b}', fontSize: FONT } }, data: areas };
        // znacky: zvonek maly oranzovy, restart maly sedy, e-mail vetsi cerveny (kresli se navrch)
        var top = yTop(p), size = COMPACT ? 7 : 9;
        var points = top === undefined ? [] : events.filter(function (e) {
            return (e.type === 'bell' || e.type === 'email' || e.type === 'restart') && eventShown[e.type];
        }).sort(function (a, b) { return (a.type === 'email') - (b.type === 'email'); }).map(function (e) {
            var big = e.type === 'email';
            return { coord: [e.t * 1000, top], name: e.text + ' ' + fmtTime(e.t * 1000, false),
                symbolSize: big ? size + 5 : size, symbolOffset: [0, big ? 9 : 6], itemStyle: { color: EVENT_COLORS[e.type] } };
        });
        first.markPoint = { animation: false, symbol: 'triangle', symbolRotate: 180, label: { show: false },
            emphasis: { label: { show: true, position: 'bottom', formatter: '{b}', fontSize: FONT, color: '#333' } }, data: points };
        return out;
    }

    function tooltip(p) {
        return function (items) {
            if (!items.length) return '';
            var lines = ['<b>' + fmtTime(items[0].axisValue, true) + '</b>'];
            var x = items[0].axisValue / 1000;
            var gray = function (t) { return ' <span style="color:#999">' + t + '</span>'; };
            // denni hodnoty podle dne pod kurzorem (body schodu jsou jen na hranicich dnu)
            p.meta.series.forEach(function (s, j) {
                if (!isDay(s) || p.selected[s.label] === false) return;
                var unit = ' ' + (p.meta.units[s.axis] || '');
                var day = rows(p, j).filter(function (r) { return r[0] <= x && x < r[2]; })[0];
                if (!day) return;
                var marker = '<span style="display:inline-block;margin-right:4px;border-radius:10px;width:10px;height:10px;background-color:' +
                    COLORS[j % COLORS.length] + '"></span>';
                lines.push(marker + s.label + ': ' + num(day[1]) + unit + (isMonthRow(day) ? gray('za měsíc') : ''));
            });
            items.forEach(function (it) {
                if (it.seriesId.charAt(0) !== 'm') return;
                var j = it.seriesId.substr(1);
                var s = p.meta.series[+j];
                if (isDay(s)) return;
                var unit = p.meta.units[s.axis] || '';
                var text;
                if (s.type === 'state') {
                    var v = it.value[2];
                    if (v === null || v === undefined) return;
                    var st = s.states || ['0', '1'];
                    text = v === 0 || v === 1 ? st[v] : Math.round(v * 100) + ' % ' + st[1];
                } else {
                    text = num(it.value[1]) + ' ' + unit;
                    if (it.value[2] !== null && it.value[2] !== undefined && it.value[2] !== it.value[3]) {
                        text += gray('(' + num(it.value[2]) + ' .. ' + num(it.value[3]) + ')');
                    }
                }
                lines.push(it.marker + s.label + ': ' + text);
            });
            return lines.join('<br>');
        };
    }

    // rozsah os y podle viditelnych dat v okne (pri filterMode 'none' by zustal podle celeho rozsahu),
    // zarovnany na hezky krok 1/2/5 x 10^n, aby popisky byly kulate
    function niceStep(x) {
        var p = Math.pow(10, Math.floor(Math.log(x) / Math.LN10)), f = x / p;
        return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p;
    }

    function fix(v) { return parseFloat(v.toPrecision(10)); }

    function yRanges(p) {
        var win = zoom || range, a = win.start, b = win.end;
        return p.meta.units.map(function (u, axis) {
            var lo = Infinity, hi = -Infinity;
            p.meta.series.forEach(function (s, j) {
                if ((s.axis || 0) !== axis || p.selected[s.label] === false) return;
                var day = isDay(s);
                rows(p, j).forEach(function (r) {
                    var end = day ? r[2] : r[0];
                    if (end < a || r[0] > b || r[1] === null) return;
                    lo = Math.min(lo, !day && r.length > 3 && r[2] !== null ? r[2] : r[1]);
                    hi = Math.max(hi, !day && r.length > 3 && r[3] !== null ? r[3] : r[1]);
                });
            });
            if (lo > hi) return {};
            if (axis === 0) (p.meta.limits || []).forEach(function (v) { lo = Math.min(lo, v); hi = Math.max(hi, v); });  // limit vzdy videt
            if (p.meta.series.some(function (s) { return isDay(s) && (s.axis || 0) === axis; })) lo = Math.min(0, lo);  // denni hodnoty od nuly
            var step = niceStep((hi - lo) / 5 || 1);
            return { min: fix(Math.floor(lo / step) * step), max: fix(Math.ceil(hi / step) * step), interval: step };
        });
    }

    // stejny levy a pravy okraj vsech grafu dashboardu, aby sedelo meritko osy x (prava osa jen u nekterych)
    function gridLR() {
        var twoAxes = meta.panels.some(function (pm) { return pm.units.length > 1; });
        return COMPACT ? { left: 50, right: twoAxes ? 50 : 8 } : { left: 64, right: twoAxes ? 70 : 16 };
    }

    function render(p, full) {
        var isState = p.meta.series[0].type === 'state';
        if (!full) {
            p.chart.setOption(isState ? { series: buildSeries(p), xAxis: xGrid() } : { series: buildSeries(p), yAxis: yRanges(p), xAxis: xGrid() });
            return;
        }
        var last = p === panels[panels.length - 1];
        var units = p.meta.units;
        var ranges = yRanges(p);
        var yAxis = units.map(function (u, i) {
            return { type: 'value', min: ranges[i].min, max: ranges[i].max, interval: ranges[i].interval,
                position: i ? 'right' : 'left', splitLine: { show: i === 0 },
                axisLabel: { fontSize: FONT, formatter: function (v) { return fix(v) + (u && !COMPACT ? ' ' + u : ''); } } };
        });
        if (isState) {
            var labels = p.meta.series.map(function (s) { return s.label; });
            // popisky uvnitr grafu uprostred pasu (off + 0.5), levy okraj pak stejny jako u ostatnich grafu;
            // znacky osy po STATE_GAP od min
            yAxis = [{ type: 'value', min: 0.5 - STATE_GAP, max: (labels.length - 1) * STATE_GAP + 1.2, interval: STATE_GAP,
                axisTick: { show: false },
                axisLabel: { inside: true, fontSize: FONT, color: '#333', backgroundColor: 'rgba(255,255,255,0.7)', padding: [0, 3],
                    formatter: function (v) {
                    var k = (v - 0.5) / STATE_GAP;
                    return Math.abs(k - Math.round(k)) < 0.01 ? labels[Math.round(k)] || '' : '';
                } } }];
        }
        var zoomOpt = { filterMode: 'none', xAxisIndex: 0, startValue: (zoom || range).start * 1000, endValue: (zoom || range).end * 1000 };
        // kolecko bez Ctrl k ECharts nedojde (viz buildDashboard); na dotyku jen zoom dvema prsty
        var dataZoom = [Object.assign({ type: 'inside', moveOnMouseWheel: false,
            moveOnMouseMove: !TOUCH, preventDefaultMouseMove: !TOUCH }, zoomOpt)];
        if (last) dataZoom.push(Object.assign({ type: 'slider', height: COMPACT ? 20 : 24, bottom: 8,
            textStyle: { fontSize: FONT }, labelFormatter: function (v) { return fmtTime(v, false); } }, zoomOpt));
        // outerBoundsMode none: ECharts 6 jinak zuzi graf podle presahujicich popisku
        p.chart.setOption({
            animation: false,
            color: COLORS,
            grid: Object.assign(gridLR(), COMPACT
                ? { top: isState ? 6 : 24, bottom: last ? 52 : 20, outerBoundsMode: 'none' }
                : { top: isState ? 10 : 30, bottom: last ? 60 : 24, outerBoundsMode: 'none' }),
            legend: { show: !isState, top: 0, type: 'scroll', selected: p.selected,
                textStyle: { fontSize: FONT }, itemWidth: COMPACT ? 16 : 25, itemHeight: COMPACT ? 10 : 14, itemGap: COMPACT ? 6 : 10 },
            tooltip: { trigger: 'axis', confine: true, formatter: tooltip(p) },
            axisPointer: { link: [{ xAxisIndex: 'all' }] },
            xAxis: Object.assign({ type: 'time', min: range.start * 1000, max: range.end * 1000 }, xGrid()),
            yAxis: yAxis,
            dataZoom: dataZoom,
            series: buildSeries(p)
        }, true);
    }

    function onZoom() {
        var o = panels[0].chart.getOption().dataZoom[0];
        var s = Math.round(o.startValue / 1000), e = Math.round(o.endValue / 1000);
        zoom = (e - s) >= 0.99 * (range.end - range.start) ? null : { start: s, end: e };
        writeUrl();
        clearTimeout(zoomTimer);
        zoomTimer = setTimeout(loadDetail, ZOOM_DELAY);
    }

    // ---- dashboardy ----

    function buildDashboard(m) {
        meta = m;
        document.title = 'TinyHA grafy - ' + m.title;
        $('events').style.display = m.events ? '' : 'none';
        Object.keys(EVENT_SITES).forEach(function (type) {
            $('ev-' + type).style.display = EVENT_SITES[type].indexOf(m.events) >= 0 ? '' : 'none';
        });
        $('overview').style.display = 'none';
        panels.forEach(function (p) { p.chart.dispose(); });
        panels = [];
        var root = $('panels');
        root.innerHTML = '';
        m.panels.forEach(function (pm) {
            var h = document.createElement('div');
            h.className = 'panel-title-h';
            // na telefonu jednotky v nadpisu misto u popisku osy (uzky okraj)
            var units = pm.units.filter(function (u) { return u; });
            h.textContent = pm.title + (COMPACT && units.length && pm.series[0].type !== 'state' ? ' (' + units.join(', ') + ')' : '');
            var div = document.createElement('div');
            div.className = 'chart';
            var state = pm.series[0].type === 'state';
            var height = state ? pm.series.length * (COMPACT ? 20 : 26) + (COMPACT ? 60 : 80) : (pm.height || 220);
            if (COMPACT && !state) height = Math.round(height * (height > 300 ? 0.5 : 0.75));
            div.style.height = height + 'px';
            root.appendChild(h);
            root.appendChild(div);
            // holym koleckem se posouva stranka, zoom s Ctrl. ECharts 6 spotrebuje kazde kolecko nad grafem
            // (zoomOnMouseWheel: 'ctrl' to nezmeni), proto se udalost bez Ctrl zastavi uz pri zachytavani
            div.addEventListener('wheel', function (e) {
                if (!e.ctrlKey) { e.stopPropagation(); wheelHint(); }
            }, { capture: true, passive: true });
            var chart = echarts.init(div);
            chart.group = 'g';
            var selected = {};
            pm.series.forEach(function (s) { if (s.hidden) selected[s.label] = false; });
            var p = { meta: pm, chart: chart, base: null, detail: null, selected: selected };
            chart.on('datazoom', onZoom);  // connect posle udalost vsem grafum, onZoom je odlozeny
            chart.on('legendselectchanged', function (e) {
                p.selected = e.selected;
                if (p.base) render(p, false);  // osa y jen podle zobrazenych serii
            });
            panels.push(p);
        });
        echarts.connect('g');
        // prvni grafy vznikly pred objevenim svisleho posuvniku stranky, sirka podle konecneho rozvrzeni
        panels.forEach(function (p) { p.chart.resize(); });

        var bar = $('dashboards');
        bar.innerHTML = '';
        m.dashboards.forEach(function (d) {
            var b = document.createElement('button');
            b.className = 'btn btn-sm btn-default';
            b.setAttribute('data-d', d.id);
            b.textContent = d.title;
            b.addEventListener('click', function () { switchDashboard(d.id); });
            bar.appendChild(b);
        });
    }

    function switchDashboard(id) {
        if (id === dashId) return;
        api('api/series.php?dashboard=' + encodeURIComponent(id)).then(function (m) {
            dashId = id;
            buildDashboard(m);
            if (range.r && tooShort(range.r)) {
                setRange(meta.min_range);
                return;
            }
            if (range.r === 'max') range.start = m.since;  // max podle zacatku dat noveho dashboardu
            load();  // rozsah i zoom zustavaji
        }).catch(function (e) { status(e.message, true); });
    }

    // ---- start ----

    function init() {
        api('api/series.php?dashboard=' + encodeURIComponent(dashId)).then(function (m) {
            buildDashboard(m);
            readRange();
            load();
        }).catch(function (e) { status(e.message, true); });

        var buttons = document.querySelectorAll('#ranges button');
        for (var i = 0; i < buttons.length; i++) {
            buttons[i].addEventListener('click', function () { setRange(this.getAttribute('data-r')); });
        }
        Object.keys(eventShown).forEach(function (type) {
            $('ev-' + type).addEventListener('click', function () {
                eventShown[type] = !eventShown[type];
                syncEventButtons();
                panels.forEach(function (p) { if (p.base) render(p, false); });
            });
        });
        syncEventButtons();
        window.addEventListener('resize', function () { panels.forEach(function (p) { p.chart.resize(); }); });
    }

    init();
})();
