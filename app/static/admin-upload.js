/* ===========================================================================
   СУРЕТТІ ЖҮКТЕР АЛДЫНДА ДАЙЫНДАУ

   Не үшін керек:

   1. iPhone суреттерді HEIC форматында сақтайды. Браузерлердің көбі
      оны көрсете алмайды, сервер де қабылдамайтын. Мұнда ол телефонның
      өзінде JPEG-ке айналады — Safari HEIC-ті оқи алады.

   2. Жаңа телефонның суреті 10–20 МБ болуы мүмкін. Сайтқа ондай үлкен
      сурет керек емес: ұзын қабырғасы 2200 пиксель жетеді. Нәтижесінде
      жүктеу бірнеше есе тез әрі трафик үнемделеді.

   Айналдыру мүмкін болмаса (ескі браузер, бейтаныс формат), файл
   сол күйі жіберіледі — ештеңе бұзылмайды.
=========================================================================== */

(function () {
    "use strict";

    // Қажетті мүмкіндіктер жоқ болса — араласпаймыз
    if (typeof window.DataTransfer !== "function") return;
    if (typeof window.File !== "function") return;

    var MAX_SIDE = 2200;          // ұзын қабырғасы, пиксель
    var QUALITY = 0.86;           // JPEG сапасы
    var SKIP_BELOW = 500 * 1024;  // кішкентай суретке тиіспейміз

    function isHeic(file) {
        return /heic|heif/i.test(file.type || "")
            || /\.(heic|heif)$/i.test(file.name || "");
    }

    function needsWork(file) {
        if (!file) return false;

        // GIF — қозғалысы бұзылады
        if (/gif/i.test(file.type || "")) return false;

        if (isHeic(file)) return true;

        if (!/^image\//.test(file.type || "")) return false;

        return file.size > SKIP_BELOW;
    }

    function convert(file) {
        return new Promise(function (resolve) {

            if (!needsWork(file)) {
                resolve(file);
                return;
            }

            var url = URL.createObjectURL(file);
            var image = new Image();

            var done = false;

            function finish(result) {
                if (done) return;
                done = true;
                URL.revokeObjectURL(url);
                resolve(result);
            }

            // Браузер сурет форматын танымаса (мысалы Android-тағы HEIC) —
            // түпнұсқасын жібереміз, сервер жағында Cloudinary айналдырады
            image.onerror = function () { finish(file); };

            // Өте үлкен суретте ұзаққа кетпесін
            window.setTimeout(function () { finish(file); }, 20000);

            image.onload = function () {
                try {
                    var w = image.naturalWidth || image.width;
                    var h = image.naturalHeight || image.height;

                    if (!w || !h) { finish(file); return; }

                    var scale = Math.min(1, MAX_SIDE / Math.max(w, h));

                    var canvas = document.createElement("canvas");
                    canvas.width = Math.round(w * scale);
                    canvas.height = Math.round(h * scale);

                    var ctx = canvas.getContext("2d");
                    ctx.drawImage(image, 0, 0, canvas.width, canvas.height);

                    canvas.toBlob(function (blob) {
                        if (!blob || blob.size === 0) { finish(file); return; }

                        // HEIC емес әрі ұтыс жоқ болса — түпнұсқасы қалсын
                        if (!isHeic(file) && blob.size >= file.size) {
                            finish(file);
                            return;
                        }

                        var name = (file.name || "photo")
                            .replace(/\.[^.]+$/, "") + ".jpg";

                        try {
                            finish(new File([blob], name, {
                                type: "image/jpeg",
                                lastModified: Date.now()
                            }));
                        } catch (error) {
                            finish(file);
                        }
                    }, "image/jpeg", QUALITY);

                } catch (error) {
                    finish(file);
                }
            };

            image.src = url;
        });
    }

    /* ---------------- хабарлама ---------------- */

    function notice(input, text) {
        var box = input.parentNode
            ? input.parentNode.querySelector(".upload-note")
            : null;

        if (!text) {
            if (box && box.parentNode) box.parentNode.removeChild(box);
            return;
        }

        if (!box) {
            box = document.createElement("small");
            box.className = "upload-note";
            if (input.parentNode) input.parentNode.insertBefore(box, input.nextSibling);
        }

        box.textContent = text;
    }

    function lock(input, busy) {
        var form = input.form;
        if (!form) return;

        form.querySelectorAll("button[type='submit'], .admin-btn[type='submit']")
            .forEach(function (button) { button.disabled = busy; });
    }

    function size(bytes) {
        if (bytes < 1024 * 1024) {
            return Math.round(bytes / 1024) + " КБ";
        }
        return (bytes / (1024 * 1024)).toFixed(1).replace(/\.0$/, "") + " МБ";
    }

    /* ---------------- негізгі ---------------- */

    document.addEventListener("change", function (event) {

        var input = event.target;

        if (!input || input.tagName !== "INPUT") return;
        if ((input.type || "").toLowerCase() !== "file") return;

        // Видео өрісіне тиіспейміз
        if (/video/.test(input.getAttribute("accept") || "")) return;

        // Өзіміз қойған файлдар — қайта өңдемейміз
        if (input.getAttribute("data-ready") === "1") {
            input.removeAttribute("data-ready");
            return;
        }

        var files = Array.prototype.slice.call(input.files || []);
        if (!files.length) return;

        if (!files.some(needsWork)) return;

        var before = files.reduce(function (sum, f) { return sum + f.size; }, 0);

        notice(input, files.length > 1
            ? "Готовим " + files.length + " фото…"
            : "Готовим фото…");

        lock(input, true);

        Promise.all(files.map(convert)).then(function (ready) {

            try {
                var data = new DataTransfer();
                ready.forEach(function (f) { data.items.add(f); });

                input.setAttribute("data-ready", "1");
                input.files = data.files;
            } catch (error) {
                // Ауыстыру мүмкін болмаса — түпнұсқалары жіберіледі
                notice(input, "");
                lock(input, false);
                return;
            }

            var after = ready.reduce(function (sum, f) { return sum + f.size; }, 0);

            if (after < before * 0.9) {
                notice(input, "Готово: " + size(before) + " → " + size(after));
            } else {
                notice(input, "Готово");
            }

            lock(input, false);

        }).catch(function () {
            notice(input, "");
            lock(input, false);
        });
    });
})();