/* ==========================================================
   ҚАР — нағыз ұлпа пішінімен жауады.
   Ұлпалар бір рет сызылып алынады (sprite), сондықтан
   телефонда да жеңіл жұмыс істейді.
   ========================================================== */
(function () {
    "use strict";
    var canvas = document.querySelector(".ny-snow");
    var button = document.querySelector(".ny-toggle");
    if (!canvas || !canvas.getContext) return;

    var ctx = canvas.getContext("2d");
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var SIZE = 128, W = 0, H = 0, DPR = 1, flakes = [], frame = 0, last = 0;
    var paused = false;
    try { paused = window.localStorage.getItem("ny_snow") === "off"; } catch (e) {}

    /* ---- бір тармақты алты рет бұрып, ұлпа жасау ---- */
    function line(g, x1, y1, x2, y2) { g.beginPath(); g.moveTo(x1, y1); g.lineTo(x2, y2); g.stroke(); }

    function branch(g, x, y, len, angle) {
        line(g, x, y, x + Math.sin(angle) * len, y - Math.cos(angle) * len);
    }

    var designs = [
        /* жұлдызды дендрит */
        function (g, r) {
            line(g, 0, 0, 0, -r);
            [[0.32, 0.30], [0.55, 0.26], [0.77, 0.17]].forEach(function (b) {
                branch(g, 0, -r * b[0], r * b[1], 0.9);
                branch(g, 0, -r * b[0], r * b[1], -0.9);
            });
        },
        /* айыр ұшты */
        function (g, r) {
            line(g, 0, 0, 0, -r);
            branch(g, 0, -r * 0.68, r * 0.34, 0.8);
            branch(g, 0, -r * 0.68, r * 0.34, -0.8);
            line(g, 0, -r * 0.36, r * 0.31, -r * 0.54);
        },
        /* алтыбұрышты тақта */
        function (g, r) {
            line(g, 0, 0, 0, -r);
            line(g, 0, -r * 0.42, r * 0.364, -r * 0.21);
            line(g, 0, -r * 0.68, r * 0.2, -r * 0.82);
            line(g, 0, -r * 0.68, -r * 0.2, -r * 0.82);
        }
    ];

    function sprite(design) {
        var c = document.createElement("canvas");
        c.width = c.height = SIZE;
        var g = c.getContext("2d"), r = SIZE * 0.43;
        g.translate(SIZE / 2, SIZE / 2);
        g.strokeStyle = "#f4f9ff";
        g.lineWidth = SIZE * 0.052;
        g.lineCap = "round";
        g.shadowColor = "rgba(150, 200, 255, .9)";
        g.shadowBlur = SIZE * 0.045;
        for (var i = 0; i < 6; i++) { design(g, r); g.rotate(Math.PI / 3); }
        return c;
    }

    var sprites = designs.map(sprite);

    /* алыстағы майда қар — жұмсақ нүкте */
    var dot = (function () {
        var c = document.createElement("canvas");
        c.width = c.height = 32;
        var g = c.getContext("2d"), gr = g.createRadialGradient(16, 16, 0, 16, 16, 16);
        gr.addColorStop(0, "rgba(255,255,255,1)");
        gr.addColorStop(0.45, "rgba(235,245,255,.75)");
        gr.addColorStop(1, "rgba(220,238,255,0)");
        g.fillStyle = gr;
        g.fillRect(0, 0, 32, 32);
        return c;
    })();

    function rand(a, b) { return a + Math.random() * (b - a); }

    /* depth: 0 — алыс, 1 — орта, 2 — жақын */
    function make(depth, anywhere) {
        var size = depth === 0 ? rand(2.5, 5) : depth === 1 ? rand(12, 18) : rand(22, 34);
        return {
            depth: depth,
            img: depth === 0 ? dot : sprites[Math.floor(Math.random() * sprites.length)],
            size: size,
            x: rand(0, W),
            y: anywhere ? rand(-size, H) : -size,
            vy: depth === 0 ? rand(16, 28) : depth === 1 ? rand(30, 46) : rand(48, 70),
            sway: rand(8, 26) * (0.6 + depth * 0.4),
            phase: rand(0, 6.28),
            freq: rand(0.4, 1),
            angle: rand(0, 6.28),
            spin: rand(-0.5, 0.5),
            alpha: depth === 0 ? rand(0.35, 0.7) : depth === 1 ? rand(0.6, 0.9) : rand(0.75, 0.95)
        };
    }

    function resize() {
        var w = window.innerWidth, h = window.innerHeight;
        var widthChanged = w !== W;
        W = w; H = h;
        DPR = Math.min(2, window.devicePixelRatio || 1);
        canvas.width = Math.round(W * DPR);
        canvas.height = Math.round(H * DPR);
        /* телефонда мекенжай жолы жасырылғанда қар қайта шашылмасын */
        if (!widthChanged && flakes.length) return;
        var base = W < 700 ? 0.55 : Math.min(1.25, W / 1440);
        var plan = [Math.round(60 * base), Math.round(32 * base), Math.round(11 * base)];
        flakes = [];
        for (var d = 0; d < 3; d++) for (var i = 0; i < plan[d]; i++) flakes.push(make(d, true));
    }

    function draw(now) {
        var dt = Math.min(0.05, (now - last) / 1000 || 0.016);
        last = now;
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        for (var i = 0; i < flakes.length; i++) {
            var f = flakes[i];
            f.y += f.vy * dt;
            f.phase += f.freq * dt;
            f.angle += f.spin * dt;
            if (f.y - f.size > H) { f = flakes[i] = make(f.depth, false); }
            var x = f.x + Math.sin(f.phase) * f.sway;
            var cos = Math.cos(f.angle) * DPR, sin = Math.sin(f.angle) * DPR;
            ctx.setTransform(cos, sin, -sin, cos, x * DPR, f.y * DPR);
            ctx.globalAlpha = f.alpha;
            ctx.drawImage(f.img, -f.size / 2, -f.size / 2, f.size, f.size);
        }
        frame = window.requestAnimationFrame(draw);
    }

    function apply() {
        window.cancelAnimationFrame(frame);
        var on = !paused && !reduce;
        canvas.style.display = on ? "" : "none";
        if (on) { last = performance.now(); frame = window.requestAnimationFrame(draw); }
        if (button) {
            button.setAttribute("aria-pressed", paused ? "false" : "true");
            button.setAttribute("aria-label", button.getAttribute(paused ? "data-label-on" : "data-label-off"));
            if (reduce) button.style.display = "none";
        }
    }

    if (button) button.addEventListener("click", function () {
        paused = !paused;
        try { window.localStorage.setItem("ny_snow", paused ? "off" : "on"); } catch (e) {}
        apply();
    });

    document.addEventListener("visibilitychange", function () {
        if (document.hidden) window.cancelAnimationFrame(frame); else apply();
    });
    window.addEventListener("resize", resize);
    resize();
    apply();
})();
