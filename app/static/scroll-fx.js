/* Скролл анимациялары. Стилі: scroll-fx.css */
(function () {
    "use strict";

    var still = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
    var jobs = [];

    function clamp(v) { return v < 0 ? 0 : v > 1 ? 1 : v; }

    /* ---------- 1. Басты видео ---------- */
    var hero = document.querySelector(".hero");

    if (hero && hero.querySelector(".hero-media") && !still) {
        hero.classList.add("is-fx");
        var last = -1;

        jobs.push(function () {
            var h = clamp(-hero.getBoundingClientRect().top / (hero.offsetHeight * .85));
            if (h === last) return;
            last = h;
            hero.style.setProperty("--h", h.toFixed(4));
            hero.classList.toggle("is-gone", h > .6);
        });
    }

    /* ---------- 2. Маршрут жолы ---------- */
    var list = document.querySelector(".routes-list.is-trail");

    if (list) {
        var days = [].slice.call(list.querySelectorAll("li:not(.trail-line)"));
        var line = list.querySelector(".trail-line");
        var dots = days.map(function (d) { return d.querySelector(".route-number"); });
        var from = 0, len = 1;

        /* жол бірінші нөмірдің ортасынан соңғысының ортасына дейін */
        var measure = function () {
            var top = list.getBoundingClientRect().top;
            var mid = dots.map(function (d) {
                return d.parentNode.getBoundingClientRect().top - top + d.offsetTop + d.offsetHeight / 2;
            });
            from = mid[0];
            len = Math.max(1, mid[mid.length - 1] - from);
            line.style.setProperty("--from", from + "px");
            line.style.setProperty("--len", len + "px");
            return mid;
        };
        var mids = measure();
        var remeasure = function () { mids = measure(); wake(); };

        window.addEventListener("load", remeasure);
        if (window.ResizeObserver) new ResizeObserver(remeasure).observe(list);

        if (!still) {
            list.classList.add("is-live");
            jobs.push(function () {
                /* жолдың ұшы экранның 62% биіктігімен жүреді */
                var tip = window.innerHeight * .62 - list.getBoundingClientRect().top;
                var now = -1;

                line.style.setProperty("--t", clamp((tip - from) / len).toFixed(4));
                days.forEach(function (d, i) {
                    var on = tip >= mids[i] - 2;
                    d.classList.toggle("is-on", on);
                    if (on) now = i;
                });
                days.forEach(function (d, i) { d.classList.toggle("is-now", i === now); });
            });
        }
    }

    /* ---------- бір кадрда бір рет қана есептейміз ---------- */
    var asked = false;

    function wake() {
        if (asked || !jobs.length) return;
        asked = true;
        requestAnimationFrame(function () {
            asked = false;
            jobs.forEach(function (job) { job(); });
        });
    }

    window.addEventListener("scroll", wake, { passive: true });
    window.addEventListener("resize", wake);
    wake();
})();
