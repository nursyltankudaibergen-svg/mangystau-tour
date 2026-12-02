# -*- coding: utf-8 -*-
"""
ҚАЙДАМЫН? — қосымша қай базаға қосылып тұрғанын көрсетеді.

Кейде сайт бос база ашып, үлгі турларды жазып қояды да, «суреттер
кетіп қалды» деген әсер қалдырады. Шын мәнінде деректер жоғалған
жоқ — жай ғана БАСҚА базаға қарап отырмыз.

Бұл скрипт соны бірден көрсетеді.

ІСКЕ ҚОСУ (жоба түбірінде):

    python qaida.py

Парольдер ЕШҚАШАН басылмайды — тек базаның түрі мен мекенжайы.
"""

import os
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent

# app/ ішінен іске қосылса, бір саты жоғары шығамыз
if (ROOT / "__init__.py").is_file() and (ROOT.parent / "app").is_dir():
    ROOT = ROOT.parent

sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def mask(url):
    """Мекенжайдан парольді алып тастайды."""
    if not url:
        return "(бос)"

    # postgresql://user:PAROL@host/db  →  postgresql://user:***@host/db
    return re.sub(r"://([^:/@]+):([^@]+)@", r"://\1:***@", url)


def main():
    print()
    print("=" * 68)
    print("  ҚАЙ БАЗАҒА ҚОСЫЛЫП ТҰРМЫЗ")
    print("=" * 68)
    print()

    # ---------------- .env бар ма ----------------

    env_file = ROOT / ".env"

    if env_file.is_file():
        print("  .env файлы      : бар ({})".format(env_file))

        has_db = False

        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("DATABASE_URL="):
                value = line.split("=", 1)[1].strip()
                has_db = bool(value)
                break

        print("  DATABASE_URL    : {}".format(
            "жазылған" if has_db else "ЖОҚ немесе бос"
        ))
    else:
        print("  .env файлы      : ЖОҚ")
        print("                    → Neon мекенжайы оқылмайды,")
        print("                      компьютердегі SQLite қолданылады")

    print()

    # ---------------- қосымшаны ашамыз ----------------

    try:
        from app import create_app, db
        from app.models import Tour, Booking, Review
    except Exception as error:
        print("  Қосымша ашылмады: {}".format(error))
        return 1

    app = create_app()

    uri = app.config.get("SQLALCHEMY_DATABASE_URI", "")

    if uri.startswith("sqlite"):
        kind = "SQLite — СЕНІҢ КОМПЬЮТЕРІҢДЕ"
    elif uri.startswith("postgresql"):
        kind = "Postgres — сырттағы сервер (Neon немесе өз серверің)"
    else:
        kind = "белгісіз"

    print("  Базаның түрі    : {}".format(kind))
    print("  Мекенжайы       : {}".format(mask(uri)))
    print()

    # ---------------- ішінде не бар ----------------

    with app.app_context():
        try:
            tours = Tour.query.order_by(Tour.sort_order).all()
            bookings = Booking.query.count()
            reviews = Review.query.count()
        except Exception as error:
            print("  Базаны оқу мүмкін болмады: {}".format(error))
            return 1

        print("  " + "-" * 64)
        print("  Турлар   : {}".format(len(tours)))
        print("  Өтінімдер: {}".format(bookings))
        print("  Пікірлер : {}".format(reviews))
        print("  " + "-" * 64)
        print()

        if not tours:
            print("  База БОС. Сайтты ашқанда үлгі турлар жазылады.")
            return 0

        print("  ТУРЛАРДЫҢ СУРЕТТЕРІ:")
        print()

        stock = 0

        for tour in tours:
            image = (tour.image or "").strip()

            if "unsplash" in image.lower():
                label = "СТОК (үлгі сурет)"
                stock += 1
            elif image.startswith(("http://", "https://")):
                label = "сыртқы сілтеме"
            elif image:
                label = "жүктелген файл"
            else:
                label = "БОС"

            short = image if len(image) <= 42 else image[:39] + "..."

            print("    {:22s} {:18s} {}".format(
                (tour.title or "?")[:22], label, short
            ))

        print()

        # ---------------- қорытынды ----------------

        print("  " + "=" * 64)

        if stock == len(tours):
            print("  БАРЛЫҚ СУРЕТ — ҮЛГІ СУРЕТ.")
            print()
            if uri.startswith("sqlite"):
                print("  Бұл база сенің компьютеріңде және ол бос болған,")
                print("  сондықтан сайт үлгі деректерді жазып қойған.")
                print()
                print("  Нағыз суреттерің Neon базасында тұрған шығар.")
                print("  Оларды көру үшін .env ішінде DATABASE_URL болуы керек.")
            else:
                print("  Бұл база бос болған да, үлгі деректер жазылған.")
                print("  Әкімші панелінен суреттерді ауыстыру керек.")
        elif stock:
            print("  {} турда әлі үлгі сурет тұр.".format(stock))
            print("  Қалғандары ауыстырылған.")
        else:
            print("  Үлгі сурет жоқ — бәрі ауыстырылған.")

        print("  " + "=" * 64)
        print()

    return 0


if __name__ == "__main__":
    sys.exit(main())