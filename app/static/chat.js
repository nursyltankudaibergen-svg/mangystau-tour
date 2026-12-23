/* ===========================================================================
   САЙТТАҒЫ ЧАТ

   Қалай жұмыс істейді:
     1. Клиент жазады → /chat/start → әңгіме ашылады, браузерге код сақталады
     2. Терезе ашық тұрғанда әр 4 секунд сайын жаңа жауап сұралады
     3. Терезе жабық болса — тексеру сирек (60 сек), трафик үнемделеді

   Localstorage қолжетімсіз болса да (жасырын режим) чат жұмыс істейді:
   әңгіме сол бет ашық тұрғанда ғана есте сақталады.
=========================================================================== */

(function () {
    "use strict";

    var root = document.getElementById("chat");
    if (!root) return;

    var fab = document.getElementById("chatFab");
    var panel = document.getElementById("chatWindow");
    var body = document.getElementById("chatBody");
    var form = document.getElementById("chatForm");
    var input = document.getElementById("chatInput");
    var options = document.getElementById("chatOptions");
    var sendButton = document.getElementById("chatSend");
    var badge = document.getElementById("chatBadge");
    var note = document.getElementById("chatNote");

    var TEXTS = window.CHAT_TEXTS || {};
    var URLS = window.CHAT_URLS || {};

    var KEY_TOKEN = "mt-chat-token";

    var token = read(KEY_TOKEN);
    var lastId = 0;
    var open = false;
    var timer = null;
    var busy = false;

    /* ---------------- жады ---------------- */

    function read(key) {
        try { return window.localStorage.getItem(key) || ""; }
        catch (error) { return ""; }
    }

    function write(key, value) {
        try { window.localStorage.setItem(key, value); }
        catch (error) {}
    }

    /* ---------------- хабарлар ---------------- */

    /* Сервер уақытты UTC-пен береді — оны келушінің белдеуіне аударамыз */
    function clock(message) {
        if (!message.iso) return message.time || "";

        var when = new Date(message.iso);

        if (isNaN(when.getTime())) return message.time || "";

        return ("0" + when.getHours()).slice(-2) + ":"
             + ("0" + when.getMinutes()).slice(-2);
    }

    function bubble(message) {
        var wrap = document.createElement("div");
        var side = (message.sender === "admin" || message.sender === "bot")
            ? message.sender
            : "client";

        wrap.className = "chat-msg is-" + side;

        var text = document.createElement("p");
        text.textContent = message.text;

        var time = document.createElement("span");
        time.className = "chat-time";
        time.textContent = message.iso ? clock(message) : (message.time || "");

        wrap.appendChild(text);
        wrap.appendChild(time);

        if (message.id) wrap.setAttribute("data-id", message.id);

        return wrap;
    }

    /* Өз хабарын клиент бірден көреді, ал сервер көшірмесі кейін келеді.
       Екі рет көрінбес үшін сол күтіп тұрған көпіршікке id береміз. */
    function adopt(message) {
        if (message.sender !== "client") return false;

        var pending = body.querySelector('[data-pending="1"]');
        if (!pending) return false;

        var text = pending.querySelector("p");
        if (!text || text.textContent !== message.text) return false;

        pending.setAttribute("data-id", message.id);
        pending.removeAttribute("data-pending");

        return true;
    }

    function add(messages) {
        if (!messages || !messages.length) return;

        messages.forEach(function (message) {

            if (message.id) {
                if (message.id <= lastId) return;

                // Бұл хабар экранда бар ма?
                if (body.querySelector('[data-id="' + message.id + '"]')) {
                    lastId = message.id;
                    return;
                }

                lastId = message.id;

                if (adopt(message)) return;
            }

            body.appendChild(bubble(message));
        });

        scroll();
    }

    function scroll() {
        window.requestAnimationFrame(function () {
            body.scrollTop = body.scrollHeight;
        });
    }

    function say(text) {
        if (!note) return;

        if (!text) {
            note.hidden = true;
            note.textContent = "";
            return;
        }

        note.textContent = text;
        note.hidden = false;

        window.setTimeout(function () {
            note.hidden = true;
        }, 4000);
    }

    /* ---------------- дайын жауаптар ---------------- */

    function showOptions(list) {
        if (!options) return;

        options.innerHTML = "";

        if (!list || !list.length) {
            options.hidden = true;
            return;
        }

        list.forEach(function (label) {
            var button = document.createElement("button");
            button.type = "button";
            button.className = "chat-option";
            button.textContent = label;

            button.addEventListener("click", function () {
                options.hidden = true;
                input.value = label;
                submit();
            });

            options.appendChild(button);
        });

        options.hidden = false;
        scroll();
    }

    /* ---------------- бот жазып жатыр ---------------- */

    function typing(on) {
        var node = document.getElementById("chatTyping");

        if (!on) {
            if (node && node.parentNode) node.parentNode.removeChild(node);
            return;
        }

        if (node) return;

        node = document.createElement("div");
        node.id = "chatTyping";
        node.className = "chat-msg is-bot chat-typing";

        for (var i = 0; i < 3; i++) {
            node.appendChild(document.createElement("span"));
        }

        body.appendChild(node);
        scroll();
    }

    function setBadge(count) {
        if (!badge) return;

        if (count > 0) {
            badge.textContent = count > 9 ? "9+" : String(count);
            badge.hidden = false;
        } else {
            badge.hidden = true;
        }
    }

    /* ---------------- сервермен байланыс ---------------- */

    function poll() {
        if (!token) return;

        var url = URLS.poll
            + "?token=" + encodeURIComponent(token)
            + "&after=" + lastId
            + (open ? "&open=1" : "");

        fetch(url, { headers: { "X-Requested-With": "fetch" } })
            .then(function (response) { return response.json(); })
            .then(function (data) {
                if (!data || !data.ok) return;

                add(data.messages);
                showOptions(data.options);

                if (!open) setBadge(data.unread || 0);
                else setBadge(0);
            })
            .catch(function () {});
    }

    function schedule() {
        if (timer) window.clearInterval(timer);

        // Терезе ашық — жиі, жабық — сирек. Render трафигін үнемдейміз.
        timer = window.setInterval(poll, open ? 4000 : 60000);
    }

    function history() {
        if (!token) return;

        fetch(URLS.history + "?token=" + encodeURIComponent(token))
            .then(function (response) { return response.json(); })
            .then(function (data) {
                if (!data || !data.ok || !data.messages.length) return;

                add(data.messages);
                showOptions(data.options);

                if (!open) setBadge(data.unread || 0);
            })
            .catch(function () {});
    }

    /* ---------------- ашу-жабу ---------------- */

    function toggle(next) {
        open = next;

        root.setAttribute("data-state", open ? "open" : "closed");
        fab.setAttribute("aria-expanded", open ? "true" : "false");

        if (open) {
            root.removeAttribute("data-fresh");
            write("mt-chat-seen", "1");

            panel.hidden = false;
            window.requestAnimationFrame(function () {
                root.classList.add("is-open");
            });

            setBadge(0);
            scroll();
            poll();

            if (window.innerWidth > 560) {
                window.setTimeout(function () { input.focus(); }, 260);
            }
        } else {
            root.classList.remove("is-open");
            window.setTimeout(function () { panel.hidden = true; }, 240);
        }

        schedule();
    }

    fab.addEventListener("click", function () { toggle(!open); });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && open) toggle(false);
    });

    /* ---------------- жіберу ---------------- */

    function grow() {
        input.style.height = "auto";
        input.style.height = Math.min(input.scrollHeight, 120) + "px";
    }

    input.addEventListener("input", grow);

    input.addEventListener("keydown", function (event) {
        // Enter — жіберу, Shift+Enter — жаңа жол
        if (event.key === "Enter" && !event.shiftKey && window.innerWidth > 560) {
            event.preventDefault();
            submit();
        }
    });

    function submit() {

        if (busy) return;

        var text = (input.value || "").trim();
        if (!text) return;

        if (options) options.hidden = true;

        var data = new FormData(form);
        data.set("text", text);
        data.set("page", window.location.pathname);

        if (token) data.set("token", token);

        busy = true;
        sendButton.disabled = true;
        root.classList.add("is-sending");

        // Клиент өз хабарын бірден көреді — сервер жауабын күтпейді
        var now = new Date();

        var pending = bubble({
            sender: "client",
            text: text,
            time: ("0" + now.getHours()).slice(-2) + ":" + ("0" + now.getMinutes()).slice(-2)
        });

        pending.setAttribute("data-pending", "1");
        body.appendChild(pending);

        input.value = "";
        grow();
        scroll();

        fetch(URLS.start, { method: "POST", body: data })
            .then(function (response) {
                return response.json().then(function (payload) {
                    return { status: response.status, data: payload };
                });
            })
            .then(function (result) {
                var payload = result.data || {};

                if (!payload.ok) {
                    say(result.status === 429 ? TEXTS.slow : TEXTS.error);
                    return;
                }

                if (payload.token && payload.token !== token) {
                    token = payload.token;
                    write(KEY_TOKEN, token);
                }

                // Сервердегі нағыз id — қайталанып көрінбес үшін
                if (payload.messages && payload.messages.length) {

                    // Бірінші хабар — клиенттің өзінікі, қалғаны боттың
                    var mine = payload.messages[0];

                    if (pending.parentNode && !pending.getAttribute("data-id")) {
                        pending.setAttribute("data-id", mine.id);
                        pending.removeAttribute("data-pending");
                    }

                    if (mine.id > lastId) lastId = mine.id;

                    var rest = payload.messages.slice(1);

                    if (rest.length) {
                        // Бот бірден жауап бермейді — алдымен "жазып жатыр"
                        typing(true);

                        var pause = Math.min(
                            450 + (rest[0].text || "").length * 16,
                            1500
                        );

                        window.setTimeout(function () {
                            typing(false);
                            add(rest);
                            showOptions(payload.options);
                        }, pause);

                        return;
                    }
                }

                showOptions(payload.options);

                schedule();
            })
            .catch(function () { say(TEXTS.error); })
            .then(function () {
                busy = false;
                sendButton.disabled = false;
                root.classList.remove("is-sending");
            });
    }

    form.addEventListener("submit", function (event) {
        event.preventDefault();
        submit();
    });

    /* ---------------- бастау ---------------- */

    // Чатты әлі ашпаған келушіге жұмсақ белгі береміз
    if (!token && read("mt-chat-seen") !== "1") {
        root.setAttribute("data-fresh", "1");
    }

    /* Поштадағы "Чатты ашу" сілтемесі: .../ru/#chat=КОД
       Код # белгісінен кейін тұр — серверге де, логқа да түспейді */
    function fromMail() {
        var found = /^#chat=([\w-]{16,40})$/.exec(window.location.hash);
        if (!found) return false;

        if (found[1] !== token) {
            token = found[1];
            write(KEY_TOKEN, token);
            lastId = 0;
            body.querySelectorAll("[data-id]").forEach(function (node) {
                node.parentNode.removeChild(node);
            });
        }

        window.history.replaceState(null, "", window.location.pathname + window.location.search);
        return true;
    }

    var mailed = fromMail();

    if (token) {
        history();
        schedule();
    }

    if (mailed) toggle(true);

    window.addEventListener("hashchange", function () {
        if (fromMail()) toggle(true);
    });
})();