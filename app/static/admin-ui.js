/* ===========================================================================
   АДМИН ПАНЕЛЬ: ТҮЙМЕЛЕРДІҢ ЖҰМСАҚ БАСЫЛУЫ

   Басқан жерден толқын тарайды да, түйме сәл кішірейіп қалпына келеді.
   Барлық бетке ортақ — base.html арқылы қосылады.

   Анимацияны өшірген адамға (жүйе баптауында) толқын шықпайды.
=========================================================================== */

(function () {
    "use strict";

    if (window.matchMedia
        && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    /* Басуға болатын нәрселердің бәрі */
    var SELECTOR = [
        ".admin-btn",
        ".admin-btn-ghost",
        ".admin-btn-danger",
        ".admin-link",
        ".chip",
        ".bank-cur",
        ".admin-nav-item",
        ".booking-toggle",
        ".route-tools button",
        ".chat-thread",
        ".chat-hide",
        ".toggle-pill",
        ".admin-logout",
        ".admin-site-link",
        ".file-input"
    ].join(", ");

    var LIFE = 620;        // толқынның ғұмыры, мс

    document.addEventListener("pointerdown", function (event) {

        // Тек сол жақ батырма / саусақ
        if (event.button && event.button !== 0) return;

        var target = event.target.closest && event.target.closest(SELECTOR);
        if (!target) return;

        if (target.disabled) return;

        var box = target.getBoundingClientRect();
        if (!box.width || !box.height) return;

        var size = Math.max(box.width, box.height) * 1.7;

        var wave = document.createElement("span");
        wave.className = "press-wave";

        wave.style.width = size + "px";
        wave.style.height = size + "px";
        wave.style.left = (event.clientX - box.left - size / 2) + "px";
        wave.style.top = (event.clientY - box.top - size / 2) + "px";

        // Толқын түйменің ішінде тұруы керек
        var position = window.getComputedStyle(target).position;
        if (position === "static") target.style.position = "relative";

        target.appendChild(wave);

        window.setTimeout(function () {
            if (wave.parentNode) wave.parentNode.removeChild(wave);
        }, LIFE);
    });
})();