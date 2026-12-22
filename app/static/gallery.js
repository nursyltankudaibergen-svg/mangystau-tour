/* ==========================================================
   ГАЛЕРЕЯ

   Компьютер: сахнада суреттер ауысып тұрады (6,5 сек), астында
              суретшелер. Автоалмасуды прогресс-жолақтың анимациясы
              басқарады — таймер жоқ, сондықтан «тоқтату» қарапайым.
   Телефон:   суреттер көлденең сырғитын лентада, автоалмасу жоқ.
   Екеуінде:  басқанда толық экранға (лайтбокс) ашылады.
   ========================================================== */

(function () {
    "use strict";

    var root = document.getElementById("gx");
    if (!root) return;

    var stage = root.querySelector(".gx-stage");
    var track = root.querySelector(".gx-track");
    var slides = [].slice.call(root.querySelectorAll(".gx-slide"));
    var thumbs = [].slice.call(root.querySelectorAll(".gx-thumb"));
    var nowLabel = root.querySelector("[data-gx-now]");
    var bar = root.querySelector(".gx-bar i");
    var playButton = root.querySelector("[data-gx-play]");
    var total = slides.length;

    if (!total) return;

    var phone = window.matchMedia("(max-width: 760px)");
    var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    var index = 0;
    var inView = false;
    var hovering = false;
    var focusInside = false;
    var userPaused = false;
    var lightboxOpen = false;
    var pageHidden = document.hidden;
    var swallowClick = false;

    function pad(n) { return n < 10 ? "0" + n : String(n); }

    function wrap(i) { return (i % total + total) % total; }

    /* ---------------------------------------------------------
       Көріністі жаңарту
       --------------------------------------------------------- */

    function mark(i) {
        index = wrap(i);

        for (var s = 0; s < total; s++) {
            var active = s === index;

            slides[s].classList.toggle("is-active", active);

            /* Компьютерде көрінбейтін кадрға Tab жетпеуі керек.
               Телефонда барлығы көрінеді. */
            var button = slides[s].querySelector(".gx-open");
            if (button) button.tabIndex = (phone.matches || active) ? 0 : -1;
        }

        for (var t = 0; t < thumbs.length; t++) {
            var on = t === index;
            thumbs[t].classList.toggle("is-active", on);
            if (on) thumbs[t].setAttribute("aria-current", "true");
            else thumbs[t].removeAttribute("aria-current");
        }

        if (nowLabel) nowLabel.textContent = pad(index + 1);

        centerThumb();
        restartTimer();
    }

    function centerThumb() {
        var thumb = thumbs[index];
        if (!thumb || phone.matches) return;

        var strip = thumb.parentNode;
        var left = thumb.offsetLeft - (strip.clientWidth - thumb.offsetWidth) / 2;

        if (strip.scrollTo) {
            strip.scrollTo({ left: left, behavior: reduced ? "auto" : "smooth" });
        } else {
            strip.scrollLeft = left;
        }
    }

    /* Сурет таңдау. Телефонда лентаны сырғытады,
       компьютерде кадрды ауыстырады. */
    function select(i) {
        i = wrap(i);

        if (phone.matches) {
            var slide = slides[i];
            var left = slide.offsetLeft - (track.clientWidth - slide.offsetWidth) / 2;

            if (track.scrollTo) {
                track.scrollTo({ left: left, behavior: reduced ? "auto" : "smooth" });
            } else {
                track.scrollLeft = left;
            }
        }

        mark(i);
    }

    /* ---------------------------------------------------------
       Автоалмасу — прогресс-жолақтың анимациясы
       --------------------------------------------------------- */

    function autoplayAllowed() {
        return !phone.matches && !reduced && total > 1;
    }

    function restartTimer() {
        stage.classList.remove("is-playing");

        if (!autoplayAllowed()) return;

        /* Анимацияны басынан бастау үшін міндетті reflow */
        void stage.offsetWidth;

        stage.classList.add("is-playing");
    }

    function syncPause() {
        var paused = userPaused || !inView || hovering || focusInside
            || lightboxOpen || pageHidden;

        stage.classList.toggle("is-paused", paused);
    }

    if (bar) {
        bar.addEventListener("animationend", function () {
            if (autoplayAllowed()) select(index + 1);
        });
    }

    if ("IntersectionObserver" in window) {
        new IntersectionObserver(function (entries) {
            inView = entries[0].isIntersecting;
            syncPause();
        }, { threshold: 0.35 }).observe(stage);
    } else {
        inView = true;
    }

    document.addEventListener("visibilitychange", function () {
        pageHidden = document.hidden;
        syncPause();
    });

    /* Тінтуір үстінде тұрғанда тоқтайды (тек тінтуірі бар құрылғыда) */
    if (window.matchMedia("(hover: hover)").matches) {
        stage.addEventListener("mouseenter", function () { hovering = true; syncPause(); });
        stage.addEventListener("mouseleave", function () { hovering = false; syncPause(); });
    }

    stage.addEventListener("focusin", function () { focusInside = true; syncPause(); });
    stage.addEventListener("focusout", function () { focusInside = false; syncPause(); });

    if (playButton) {
        playButton.addEventListener("click", function () {
            userPaused = !userPaused;

            playButton.classList.toggle("is-paused", userPaused);
            playButton.setAttribute("aria-label", playButton.getAttribute(
                userPaused ? "data-label-play" : "data-label-pause"
            ));

            syncPause();
        });
    }

    /* ---------------------------------------------------------
       Телефон: лента қай суретте тұрғанын санауышқа жазу
       --------------------------------------------------------- */

    var scrollFrame = 0;

    track.addEventListener("scroll", function () {
        if (!phone.matches || scrollFrame) return;

        scrollFrame = window.requestAnimationFrame(function () {
            scrollFrame = 0;

            var center = track.scrollLeft + track.clientWidth / 2;
            var best = 0;
            var distance = Infinity;

            for (var i = 0; i < total; i++) {
                var middle = slides[i].offsetLeft + slides[i].offsetWidth / 2;
                var gap = Math.abs(middle - center);

                if (gap < distance) { distance = gap; best = i; }
            }

            if (best !== index) mark(best);
        });
    }, { passive: true });

    /* Экран бұрылғанда немесе өлшемі өзгергенде режим ауысады */
    function onModeChange() {
        if (phone.matches) {
            stage.classList.remove("is-playing");
            select(index);
        } else {
            track.scrollLeft = 0;
            mark(index);
        }
    }

    if (phone.addEventListener) phone.addEventListener("change", onModeChange);
    else if (phone.addListener) phone.addListener(onModeChange);

    /* ---------------------------------------------------------
       Компьютердегі сырғыту (сенсорлы ноутбук, планшет)
       --------------------------------------------------------- */

    var startX = 0, startY = 0, tracking = false;

    stage.addEventListener("pointerdown", function (event) {
        if (phone.matches || event.pointerType === "mouse") return;

        tracking = true;
        startX = event.clientX;
        startY = event.clientY;
    });

    stage.addEventListener("pointerup", function (event) {
        if (!tracking) return;
        tracking = false;

        var dx = event.clientX - startX;
        var dy = event.clientY - startY;

        if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5) {
            swallowClick = true;
            window.setTimeout(function () { swallowClick = false; }, 350);
            select(index + (dx < 0 ? 1 : -1));
        }
    });

    stage.addEventListener("pointercancel", function () { tracking = false; });

    /* ---------------------------------------------------------
       ЛАЙТБОКС
       --------------------------------------------------------- */

    var lightbox = document.getElementById("lightbox");
    var lbImage = document.getElementById("lightboxImage");
    var lbCaption = document.getElementById("lightboxCaption");
    var lbCount = document.getElementById("lightboxCount");
    var lbIndex = 0;
    var lastFocus = null;
    var closeTimer = 0;

    var items = slides.map(function (slide) {
        var button = slide.querySelector(".gx-open");

        return {
            src: button.getAttribute("data-full"),
            caption: button.getAttribute("data-caption") || "",
            alt: button.getAttribute("data-alt") || ""
        };
    });

    function preload(i) {
        var item = items[wrap(i)];
        if (!item) return;

        var probe = new Image();
        probe.src = item.src;
    }

    function lbShow(i) {
        lbIndex = wrap(i);

        var item = items[lbIndex];

        lbImage.src = item.src;
        lbImage.alt = item.alt || item.caption;

        lbCaption.textContent = item.caption;
        lbCount.textContent = total > 1 ? (lbIndex + 1) + " / " + total : "";

        if (total > 1) {
            preload(lbIndex + 1);
            preload(lbIndex - 1);
        }
    }

    function lbOpen(i) {
        if (!lightbox) return;

        window.clearTimeout(closeTimer);

        lastFocus = document.activeElement;
        lbShow(i);

        lightbox.hidden = false;
        window.requestAnimationFrame(function () {
            lightbox.classList.add("is-open");
        });

        document.body.style.overflow = "hidden";
        lightboxOpen = true;
        syncPause();

        var close = lightbox.querySelector("[data-lightbox-close]");
        if (close) close.focus();
    }

    function lbClose() {
        if (!lightbox || lightbox.hidden) return;

        lightbox.classList.remove("is-open");
        document.body.style.overflow = "";

        closeTimer = window.setTimeout(function () {
            lightbox.hidden = true;
        }, 250);

        lightboxOpen = false;
        syncPause();

        /* Сахна лайтбоксте тоқтаған суретке келеді */
        select(lbIndex);

        if (lastFocus && lastFocus.focus) lastFocus.focus();
    }

    function lbStep(direction) {
        lbShow(lbIndex + direction);
    }

    /* Бір ғана тыңдаушы — барлық басуды осы жерден ұстаймыз */
    root.addEventListener("click", function (event) {
        var open = event.target.closest("[data-gx-open]");

        if (open) {
            if (swallowClick) return;
            lbOpen(parseInt(open.getAttribute("data-gx-open"), 10) || 0);
            return;
        }

        var go = event.target.closest("[data-gx-go]");

        if (go) {
            select(parseInt(go.getAttribute("data-gx-go"), 10) || 0);
            return;
        }

        var step = event.target.closest("[data-gx-step]");

        if (step) {
            select(index + parseInt(step.getAttribute("data-gx-step"), 10));
            return;
        }

        if (event.target.closest("[data-gx-all]")) {
            lbOpen(index);
        }
    });

    if (lightbox) {

        lightbox.addEventListener("click", function (event) {
            var nav = event.target.closest("[data-lightbox-step]");

            if (nav) {
                lbStep(parseInt(nav.getAttribute("data-lightbox-step"), 10));
                return;
            }

            if (event.target.closest("[data-lightbox-close]") || event.target === lightbox) {
                lbClose();
            }
        });

        /* Сырғыту: солға — келесі, оңға — алдыңғы */
        var tx = 0, ty = 0;

        lightbox.addEventListener("touchstart", function (event) {
            if (event.touches.length !== 1) return;

            tx = event.touches[0].clientX;
            ty = event.touches[0].clientY;
        }, { passive: true });

        lightbox.addEventListener("touchend", function (event) {
            if (!event.changedTouches.length) return;

            var dx = event.changedTouches[0].clientX - tx;
            var dy = event.changedTouches[0].clientY - ty;

            if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5) {
                lbStep(dx < 0 ? 1 : -1);
            }
        }, { passive: true });

        document.addEventListener("keydown", function (event) {
            if (lightbox.hidden || !lightboxOpen) return;

            if (event.key === "Escape") { lbClose(); return; }
            if (event.key === "ArrowLeft") { lbStep(-1); return; }
            if (event.key === "ArrowRight") { lbStep(1); return; }

            /* Tab лайтбоксттың ішінде айналып тұрады */
            if (event.key === "Tab") {
                var focusable = [].slice.call(
                    lightbox.querySelectorAll("button:not([hidden])")
                );

                if (!focusable.length) return;

                var first = focusable[0];
                var last = focusable[focusable.length - 1];

                if (event.shiftKey && document.activeElement === first) {
                    event.preventDefault();
                    last.focus();
                } else if (!event.shiftKey && document.activeElement === last) {
                    event.preventDefault();
                    first.focus();
                }
            }
        });
    }

    /* ---------------------------------------------------------
       Іске қосу
       --------------------------------------------------------- */

    mark(0);
    syncPause();

})();
