/* Картаның скролл анимациясы. Стилі: map-scroll.css
   index.html картаны салып болған соң "mangystau:map" оқиғасын жібереді. */
(function () {
    "use strict";

    var track = document.getElementById("mapTrack");
    if (!track || !track.classList.contains("is-scroll")) return;

    function clamp(v) { return v < 0 ? 0 : v > 1 ? 1 : v; }
    function part(v, from, to) { return clamp((v - from) / (to - from)); }
    function ease(v) { return 1 - Math.pow(1 - v, 3); }

    function start(data) {
        var box = track.querySelector(".map-container");
        var inner = document.getElementById("mangystau-map");
        var label = track.querySelector(".map-name");

        /* батыстан шығысқа қарай */
        var pins = data.points.slice()
            .sort(function (a, b) { return a.lng - b.lng; })
            .map(function (p) { return { name: p.name, el: data.markers[p.key].getElement() }; });

        var shown = -1, current = null, running = false, visible = true;

        /* Телефонда бір саусақ бетті жүргізеді, картаны екі саусақ үлкейтеді */
        if (window.matchMedia("(pointer: coarse)").matches) data.map.dragging.disable();

        /* мақсат: -1..0 — карта экранға кіріп келеді, 0..1 — экранда тұр */
        function target() {
            var r = track.getBoundingClientRect(), vh = window.innerHeight;
            return r.top > 0 ? -clamp(r.top / vh) : clamp(-r.top / Math.max(1, r.height - vh));
        }

        function draw(v) {
            var enter = clamp(v + 1);              /* 0..1 кіру */
            var open = ease(part(v, 0, .32));      /* 0..1 ашылу */
            var tilt = (1 - open) * (34 - 14 * enter);
            var size = .66 + .1 * enter + .24 * open;

            box.style.transform = open === 1 ? "none"
                : "rotateX(" + tilt.toFixed(2) + "deg) scale(" + size.toFixed(4) + ")";
            inner.style.transform = open === 1 ? "none"
                : "scale(" + (1.45 - .45 * open).toFixed(4) + ")";

            var n = Math.round(part(v, .3, .88) * pins.length);

            if (n !== shown) {
                pins.forEach(function (p, i) {
                    p.el.classList.toggle("is-on", i < n);
                    p.el.classList.toggle("is-now", i === n - 1 && n < pins.length);
                });
                if (n > 0) label.textContent = pins[n - 1].name;
                shown = n;
            }

            var done = v >= .94;
            label.classList.toggle("is-on", n > 0 && !done);
            track.classList.toggle("is-done", done);
        }

        function frame() {
            var t = target();
            if (current === null) current = t;
            current += (t - current) * .14;        /* жұмсақ қуып жету */
            if (Math.abs(t - current) < .0006) current = t;
            draw(current);
            if (visible && current !== t) requestAnimationFrame(frame); else running = false;
        }

        function wake() {
            if (!running && visible) { running = true; requestAnimationFrame(frame); }
        }

        new IntersectionObserver(function (list) {
            visible = list[0].isIntersecting;
            current = null;                        /* алыстан секіріп келсе — бірден дұрыс күйде */
            draw(target());
            wake();
        }, { rootMargin: "20% 0px" }).observe(track);

        window.addEventListener("scroll", wake, { passive: true });
        window.addEventListener("resize", wake);
        draw(target());
    }

    if (window.MANGYSTAU_MAP) start(window.MANGYSTAU_MAP);
    else document.addEventListener("mangystau:map", function () { start(window.MANGYSTAU_MAP); });

    /* Карта кітапханасы жүктелмесе — бос биік орын қалмасын */
    window.addEventListener("load", function () {
        if (!window.MANGYSTAU_MAP) track.classList.remove("is-scroll");
    });
})();
