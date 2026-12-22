/* ==========================================================
   ЖАҢАЖЫЛДЫҚ ТЕМА — скрипт

   1) Хедердің орны: жолақ көрінгенде хедерді төмен түсіреді,
      айналдырғанда хедер жоғары көтеріледі.
   2) Жолақты жабу (сессия бойы есте қалады).
   3) Жауып тұрған қар (canvas) және оны тоқтататын батырма.
   ========================================================== */

(function () {
    "use strict";

    var root = document.documentElement;
    if (!root.classList.contains("ny")) return;

    var bar = document.querySelector(".ny-bar");
    var canvas = document.querySelector(".ny-snow");
    var toggles = document.querySelectorAll(".ny-toggle, .ny-pause");
    var modeBtn = document.querySelector(".ny-mode");

    function load(key) {
        try { return window.localStorage.getItem(key); } catch (e) { return null; }
    }

    function save(key, value) {
        try { window.localStorage.setItem(key, value); } catch (e) { /* жеке режим */ }
    }

    /* ---------------------------------------------------------
       1) + 2) ЖОЛАҚ
       --------------------------------------------------------- */

    function barHeight() {
        if (!bar || root.classList.contains("ny-bar-off")) return 0;
        return bar.offsetHeight;
    }

    var offsetFrame = 0;

    function updateOffset() {
        offsetFrame = 0;

        var visible = Math.max(0, barHeight() - (window.pageYOffset || 0));
        root.style.setProperty("--ny-offset", visible + "px");
    }

    function scheduleOffset() {
        if (offsetFrame) return;
        offsetFrame = window.requestAnimationFrame(updateOffset);
    }

    window.addEventListener("scroll", scheduleOffset, { passive: true });
    window.addEventListener("resize", scheduleOffset);

    var close = document.querySelector(".ny-bar-close");

    if (close) {
        close.addEventListener("click", function () {
            root.classList.add("ny-bar-off");

            try { window.sessionStorage.setItem("ny_bar_closed", "1"); } catch (e) { /* ignore */ }

            updateOffset();
        });
    }

    updateOffset();

    /* ---------------------------------------------------------
       2b) КҮН / ТҮН
       --------------------------------------------------------- */

    function renderMode() {
        if (!modeBtn) return;
        var night = root.classList.contains("ny-night");

        modeBtn.setAttribute("aria-pressed", night ? "true" : "false");
        modeBtn.setAttribute("aria-label", modeBtn.getAttribute(
            night ? "data-label-day" : "data-label-night"
        ));
    }

    if (modeBtn) {
        modeBtn.addEventListener("click", function () {
            var night = root.classList.toggle("ny-night");
            save("ny_theme", night ? "night" : "day");
            renderMode();
        });
        renderMode();
    }

    /* ---------------------------------------------------------
       3) ҚАР
       --------------------------------------------------------- */

    var paused = load("ny_snow") === "off";

    function renderPause() {
        root.classList.toggle("ny-paused", paused);

        for (var i = 0; i < toggles.length; i++) {
            toggles[i].setAttribute("aria-pressed", paused ? "false" : "true");
            toggles[i].setAttribute("aria-label", toggles[i].getAttribute(
                paused ? "data-label-on" : "data-label-off"
            ));
        }
    }

    /* Қар да, суреттегі қозғалыс та — бір батырмамен */
    function onToggle() {
        paused = !paused;
        save("ny_snow", paused ? "off" : "on");
        renderPause();
        if (typeof applySnow === "function") applySnow();
    }

    for (var t = 0; t < toggles.length; t++) toggles[t].addEventListener("click", onToggle);
    renderPause();

    var applySnow = null;

    if (!canvas || !canvas.getContext) return;

    var reduced = window.matchMedia
        && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (reduced) return;

    var ctx = canvas.getContext("2d");
    var flakes = [];
    var width = 0;
    var height = 0;
    var ratio = 1;
    var running = false;
    var frame = 0;
    var last = 0;
    var enabled = !paused;
    var pageHidden = document.hidden;

    function makeFlake(randomY) {
        var size = Math.random();

        return {
            x: Math.random() * width,
            y: randomY ? Math.random() * height : -10,

            /* Бірнеше өлшем: көбі ұсақ, кейбірі ірі — тереңдік сезімі */
            r: size < 0.72 ? 0.9 + Math.random() * 1.3
               : size < 0.94 ? 2.2 + Math.random() * 1.2
               : 3.6 + Math.random() * 1.6,

            speed: 0,
            drift: Math.random() * Math.PI * 2,
            sway: 0.25 + Math.random() * 0.7,
            alpha: 0.45 + Math.random() * 0.5
        };
    }

    function prepare(flake) {
        /* Ірі түйіршік жақынырақ — тезірек және анығырақ түседі */
        flake.speed = 14 + flake.r * 11 + Math.random() * 10;
        return flake;
    }

    function resize() {
        ratio = Math.min(window.devicePixelRatio || 1, 1.5);
        width = window.innerWidth;
        height = window.innerHeight;

        canvas.width = Math.round(width * ratio);
        canvas.height = Math.round(height * ratio);
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);

        /* Телефонда жеңілірек */
        var count = Math.round(Math.min(110, Math.max(34, (width * height) / 15000)));
        if (width < 700) count = Math.round(count * 0.6);

        while (flakes.length < count) flakes.push(prepare(makeFlake(true)));
        if (flakes.length > count) flakes.length = count;
    }

    function draw(now) {
        frame = 0;
        if (!running) return;

        var dt = Math.min(0.05, (now - last) / 1000 || 0.016);
        last = now;

        ctx.clearRect(0, 0, width, height);

        var light = root.classList.contains("ny-scene") && !root.classList.contains("ny-night");

        for (var i = 0; i < flakes.length; i++) {
            var f = flakes[i];

            f.drift += dt * f.sway;
            f.y += f.speed * dt;
            f.x += Math.sin(f.drift) * 18 * dt + 4 * dt;

            if (f.y - f.r > height || f.x > width + 12) {
                flakes[i] = prepare(makeFlake(false));
                flakes[i].x = Math.random() * width;
                continue;
            }

            if (f.x < -12) f.x = width + 8;

            ctx.globalAlpha = f.alpha;
            ctx.fillStyle = "#fff";
            ctx.beginPath();
            ctx.arc(f.x, f.y, f.r, 0, 6.2832);
            ctx.fill();

            /* Күндізгі ашық суретте ақ түйіршік жоғалмасын: нәзік көк жиек */
            if (light && f.r > 1.6) {
                ctx.strokeStyle = "rgba(90,130,200,.55)";
                ctx.lineWidth = 0.8;
                ctx.stroke();
            }
        }

        ctx.globalAlpha = 1;
        frame = window.requestAnimationFrame(draw);
    }

    function start() {
        if (running || !enabled || pageHidden) return;

        running = true;
        last = performance.now();
        frame = window.requestAnimationFrame(draw);
    }

    function stop() {
        running = false;

        if (frame) {
            window.cancelAnimationFrame(frame);
            frame = 0;
        }
    }

    function render() {
        if (!enabled) ctx.clearRect(0, 0, width, height);
    }

    applySnow = function () {
        enabled = !paused;
        if (enabled) start(); else stop();
        render();
    };

    document.addEventListener("visibilitychange", function () {
        pageHidden = document.hidden;

        if (pageHidden) stop(); else start();
    });

    var resizeTimer = 0;

    window.addEventListener("resize", function () {
        window.clearTimeout(resizeTimer);
        resizeTimer = window.setTimeout(resize, 150);
    });

    resize();
    render();
    start();

})();
