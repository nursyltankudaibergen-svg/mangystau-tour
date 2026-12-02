# -*- coding: utf-8 -*-
"""
ТЕКСЕРГІШ — ештеңені өзгертпейді, тек қарайды.

Қалай іске қосу (жобаның түбінде де, кез келген жерде де болады):

    python tekser.py

Не істейді:
  1. Компьютерден Mangystau Tour жобаларының БӘРІН табады
     (бірнеше көшірме болса — бәрін көрсетеді).
  2. Әрқайсысында жаңа код бар-жоғын тексереді.
  3. Қай көшірмеге орнатылғанын, қайсысы ескі қалғанын айтады.
"""

import os
import sys
import time

try:
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


# ---------------------------------------------------------------------------
#  НЕНІ ІЗДЕЙМІЗ
# ---------------------------------------------------------------------------
#  Әр файлда болуы керек белгі. Болмаса — сол файл ЕСКІ.

BELGILER = [
    (os.path.join("app", "templates", "index.html"),
     "card-mode", "басты беттегі P / G"),

    (os.path.join("app", "templates", "tour_detail.html"),
     "data-tour-pick", "тур бетіндегі P / G"),

    (os.path.join("app", "static", "group.css"),
     ".card-modes", "жаңа стильдер"),

    (os.path.join("app", "routes.py"),
     "tours_group_data", "сервер жағы"),

    (os.path.join("app", "templates", "booking.html"),
     "departurePicker", "брондау беті"),
]

# Бұл бумаларға кірмейміз — уақытты босқа алады
TYIYM = {
    "AppData", "Application Data", "node_modules", "__pycache__",
    ".git", ".venv", "venv", "env", "zapas", "site-packages",
    "Windows", "Program Files", "Program Files (x86)", "$Recycle.Bin",
    "OneDriveTemp", ".cache", "Temp", "tmp",
}


def zhobalar():
    """app/models.py бар бумаларды іздейді."""

    bastar = []

    # 1. Қазір тұрған жер және оның үсті
    zhol = os.path.abspath(os.getcwd())

    for _ in range(4):
        bastar.append(zhol)
        ustі = os.path.dirname(zhol)
        if ustі == zhol:
            break
        zhol = ustі

    # 2. Үй бумасы
    uy = os.path.expanduser("~")
    bastar.append(uy)

    for ata in ("Downloads", "Desktop", "Documents", "OneDrive"):
        bastar.append(os.path.join(uy, ata))

    # 3. Дискілердің түбі (тек Windows)
    if os.name == "nt":
        for harip in "CD":
            bastar.append(harip + ":\\")

    tabylgan = []
    korilgen = set()

    for bas in bastar:

        if not os.path.isdir(bas):
            continue

        teren_bas = bas.rstrip("\\/").count(os.sep)

        for buma, ishki, fayldar in os.walk(bas):

            # тым тереңге кетпейміз
            if buma.count(os.sep) - teren_bas > 5:
                ishki[:] = []
                continue

            ishki[:] = [b for b in ishki
                        if b not in TYIYM and not b.startswith(".")]

            if "models.py" in fayldar and os.path.basename(buma) == "app":

                zhoba = os.path.dirname(buma)
                naq = os.path.normcase(os.path.abspath(zhoba))

                if naq not in korilgen:
                    korilgen.add(naq)
                    tabylgan.append(os.path.abspath(zhoba))

    return tabylgan


def uaqyt(zhol):
    try:
        return time.strftime("%d.%m %H:%M", time.localtime(os.path.getmtime(zhol)))
    except OSError:
        return "—"


def tekser(zhoba):
    """Бір жобаны тексеріп, (жаңа_саны, барлығы) қайтарады."""

    zhana = 0
    barlygy = 0

    print()
    print("  " + "-" * 62)
    print("  {}".format(zhoba))

    belgi = []
    for ata in ("run.py", "app.py", "wsgi.py", "manage.py"):
        if os.path.isfile(os.path.join(zhoba, ata)):
            belgi.append(ata)

    print("  Іске қосу файлы: {}".format(", ".join(belgi) if belgi else "жоқ"))
    print("  " + "-" * 62)

    for atau, soz, tusinik in BELGILER:

        zhol = os.path.join(zhoba, atau)
        barlygy += 1

        if not os.path.isfile(zhol):
            print("    ?  {:<34} ФАЙЛ ЖОҚ".format(atau.replace("\\", "/")))
            continue

        try:
            with open(zhol, encoding="utf-8", errors="ignore") as f:
                kod = f.read()
        except Exception as qate:
            print("    ?  {:<34} оқылмады: {}".format(atau, qate))
            continue

        bar = soz.lower() in kod.lower()

        if bar:
            zhana += 1

        print("    {}  {:<34} {}   {}".format(
            "+" if bar else "-",
            atau.replace("\\", "/"),
            uaqyt(zhol),
            tusinik if bar else "ЕСКІ — жаңа код жоқ",
        ))

    return zhana, barlygy


def main():

    print()
    print("=" * 66)
    print("  MANGYSTAU TOUR — ТЕКСЕРУ")
    print("=" * 66)
    print()
    print("  Іздеп жатырмын... (жарты минутқа дейін созылуы мүмкін)")

    tizim = zhobalar()

    if not tizim:
        print()
        print("  Жоба табылмады.")
        print("  app/models.py қай бумада тұрғанын тауып, сол бумада")
        print("  осы файлды қайта іске қосыңыз.")
        return 1

    print()
    print("  Табылған жоба: {}".format(len(tizim)))

    qoryt = []

    for zhoba in tizim:
        zhana, barlygy = tekser(zhoba)
        qoryt.append((zhoba, zhana, barlygy))

    print()
    print("=" * 66)
    print("  ҚОРЫТЫНДЫ")
    print("=" * 66)
    print()

    for zhoba, zhana, barlygy in qoryt:
        if zhana == barlygy:
            kuy = "ЖАҢА КОД ОРНАТЫЛҒАН"
        elif zhana == 0:
            kuy = "ТҮГЕЛ ЕСКІ"
        else:
            kuy = "ЖАРТЫЛАЙ ({}/{})".format(zhana, barlygy)

        print("  {:<22} {}".format(kuy, zhoba))

    print()
    print("  Осы бәрін көшіріп жіберіңіз.")
    print()

    return 0


if __name__ == "__main__":
    sys.exit(main())