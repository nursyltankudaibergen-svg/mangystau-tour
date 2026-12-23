/* КАРТОЧКАДАН ОРЫН БЕТІНЕ ӨТУ
   Карточка үлкейіп, орын бетінің басындағы фотоға айналады; артқа қайтса —
   кері жиналады. Браузердің View Transitions мүмкіндігі (Chrome 126+,
   Safari 18.2+). Ескі браузер бұл оқиғаларды білмейді — бет жай ашылады.
   Стилі: place.css соңында. <head> ішінде defer-СІЗ тұруы керек. */
(function () {
    "use strict";

    var clicked = null;

    function keyOf(url) {
        var m = /\/place\/([\w-]+)/.exec(url || "");
        return m ? m[1] : "";
    }
    function remember(key) {
        try { if (key) sessionStorage.setItem("placeKey", key); } catch (e) {}
    }
    function remembered() {
        try { return sessionStorage.getItem("placeKey") || ""; } catch (e) { return ""; }
    }
    function cardOf(key) {
        return key && document.querySelector('.spot[href$="/place/' + key + '"]');
    }
    function onScreen(el) {
        var r = el.getBoundingClientRect();
        return r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth;
    }

    /* Атаулар тек ауысу кезінде қойылады, бітсе алынады */
    function name(transition, main) {
        var set = [[main, "place-photo"], [document.querySelector(".header"), "place-header"],
                   [document.getElementById("chat"), "place-chat"]]
            .filter(function (p) { return p[0]; });

        function clear() {
            set.forEach(function (p) { p[0].style.viewTransitionName = ""; });
            if (main) main.classList.remove("is-morph");
        }

        if (main) main.classList.add("is-morph");      /* карточканың жазуы қабаттаспасын */

        set.forEach(function (p) { p[0].style.viewTransitionName = p[1]; });
        transition.finished.then(clear, clear);
    }

    document.addEventListener("click", function (e) {
        var card = e.target.closest && e.target.closest(".spot");
        if (card) { clicked = card; remember(keyOf(card.href)); }
    });

    /* Үлкен фотоны алдын ала жүктейміз, ашылғанда бос тұрмасын */
    function warm(e) {
        var card = e.target.closest && e.target.closest(".spot[data-full]");
        if (!card) return;
        new Image().src = card.getAttribute("data-full");
        card.removeAttribute("data-full");
    }
    document.addEventListener("pointerover", warm, { passive: true });
    document.addEventListener("touchstart", warm, { passive: true });

    /* ескі бет кетіп барады */
    window.addEventListener("pageswap", function (e) {
        if (!e.viewTransition) return;
        var hero = document.querySelector(".place-hero");
        var main = hero ? (onScreen(hero) ? hero : null) : clicked;
        name(e.viewTransition, main);
        clicked = null;
    });

    /* жаңа бет шығып келеді */
    window.addEventListener("pagereveal", function (e) {
        var hero = document.querySelector(".place-hero");
        if (hero) remember(keyOf(location.pathname));
        if (!e.viewTransition) return;

        /* "Артқа" басылса, браузер бұрынғы орнына енді ғана жылжытады —
           сондықтан карточка экранда ма деп тексермейміз */
        var act = window.navigation && navigation.activation;
        var back = act && act.navigationType === "traverse";
        var card = hero ? null : cardOf(remembered());

        name(e.viewTransition, hero || (card && (back || onScreen(card)) ? card : null));
    });
})();
