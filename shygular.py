# -*- coding: utf-8 -*-
"""
2027 ЖЫЛҒЫ ТОПТЫҚ ШЫҒУЛАРДЫ БАЗАҒА ЖАЗУ
=======================================

Жобаның түбінде (app бумасы жатқан жерде) іске қосыңыз:

    python shygular.py              — тек КӨРСЕТЕДІ, ештеңе жазбайды
    python shygular.py --zhaz       — базаға жазады

    python shygular.py --oryn       — бар шығулардың орын санын көрсетеді
    python shygular.py --oryn --zhaz  — орын санын жаңартады

Екі рет жүргізсеңіз де қорықпаңыз: бұрын жазылған шығу қайта
қосылмайды (күні мен туры бойынша тексеріледі).
"""

import sys

from datetime import date

from app import create_app, db
from app.models import Tour

try:
    from app.models import Departure
except ImportError:
    print("ҚАТЕ: models.py ішінде Departure моделі жоқ.")
    print("Алдымен models_qosymsha.py ішіндегі кодты қосыңыз.")
    sys.exit(1)

from app.routes import duration_days

# Шығысы файлға бағытталса, Windows-та қазақша әріптер бұзылмауы үшін
try:
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass



# ===========================================================================
#  КЕСТЕ
# ===========================================================================
#  Сұлтан жіберген тізім. Пішімі:
#     (ұзақтығы, басталу айы, басталу күні, аяқталу айы, аяқталу күні)

KESTE = [
    # --- НАУРЫЗ ---
    (3, 3, 18,  3, 20), (3, 3, 27,  3, 29),
    (5, 3, 13,  3, 17), (5, 3, 20,  3, 24),
    (7, 3,  6,  3, 12), (7, 3, 25,  3, 31),

    # --- СӘУІР ---
    (3, 4, 13,  4, 15), (3, 4, 23,  4, 25),
    (5, 4,  3,  4,  7), (5, 4, 17,  4, 21),
    (7, 4, 10,  4, 16), (7, 4, 29,  5,  5),

    # --- МАМЫР ---
    (3, 5,  1,  5,  3), (3, 5, 20,  5, 22),
    (5, 5,  6,  5, 10), (5, 5, 29,  6,  2),
    (7, 5, 13,  5, 19), (7, 5, 22,  5, 28),

    # --- МАУСЫМ ---
    (3, 6,  1,  6,  3), (3, 6, 17,  6, 19),
    (5, 6, 12,  6, 16), (5, 6, 26,  6, 30),
    (7, 6,  5,  6, 11), (7, 6, 19,  6, 25),

    # --- ШІЛДЕ ---
    (3, 7,  1,  7,  3), (3, 7, 24,  7, 26),
    (5, 7, 10,  7, 14), (5, 7, 26,  7, 30),
    (7, 7,  3,  7,  9), (7, 7, 17,  7, 23),

    # --- ТАМЫЗ ---
    (3, 8,  8,  8, 10), (3, 8, 14,  8, 16),
    (5, 8, 20,  8, 24), (5, 8, 26,  8, 30),
    (7, 8,  1,  8,  7), (7, 8, 12,  8, 18),

    # --- ҚЫРКҮЙЕК ---
    (3, 9,  1,  9,  3), (3, 9, 14,  9, 16),
    (5, 9,  4,  9,  8), (5, 9, 25,  9, 29),
    (7, 9, 11,  9, 17), (7, 9, 18,  9, 24),

    # --- ҚАЗАН ---
    (3, 10,  2, 10,  4), (3, 10, 29, 10, 31),
    (5, 10,  9, 10, 13), (5, 10, 16, 10, 20),
    (7, 10,  1, 10,  7), (7, 10, 23, 10, 29),

    # --- ҚАРАША ---
    (3, 11,  5, 11,  7), (3, 11, 26, 11, 28),
    (5, 11, 13, 11, 17), (5, 11, 20, 11, 24),
    (7, 11,  1, 11,  7), (7, 11,  8, 11, 14),
]

ZHYL = 2027

# Адам басына баға, ₸
BAGA = {
    3: 178000,
    5: 295000,
    7: 425000,
}

# Орын саны ШЕКТЕЛМЕГЕН: 0 = шексіз.
# Адам көбейсе көлік қосыла береді. Бір өтінімге ең көбі 3 орын —
# ол шектеу routes.py ішінде тұр.
ORYN = 0

# Шығу үшін ең аз адам. 1 болғандықтан «топ жиналуда» күйі жоқ.
ORYN_MIN = 1


# ===========================================================================
#  ТУРЛАРДЫ ТАБУ
# ===========================================================================

def turlardy_tap():
    """
    {ұзақтық: тур} сөздігін құрады.

    Турды ұзақтығы бойынша табамыз — атауы өзгерсе де жұмыс істейді.
    Бір ұзақтықта бірнеше тур болса, реті бірінші тұрғанын аламыз.
    """

    tabylgan = {}
    kop = {}

    for tour in Tour.query.order_by(Tour.sort_order, Tour.id).all():

        kun = duration_days(getattr(tour, "duration", "")) or 0

        if kun not in BAGA:
            continue

        if kun in tabylgan:
            kop.setdefault(kun, []).append(tour.title)
            continue

        tabylgan[kun] = tour

    for kun, atular in kop.items():
        print("  ! {} күндік тур бірнешеу: «{}» таңдалды, қалғаны: {}".format(
            kun, tabylgan[kun].title, ", ".join(atular)
        ))

    return tabylgan


# ===========================================================================
#  НЕГІЗГІ ЖҰМЫС
# ===========================================================================

def orynd_zhanart(zhazu):
    """
    Базада тұрған шығулардың орын санын жаңартады.

    Орын саны 12-ден 3-ке өзгергенде керек болды. Алынған орыннан
    аз қойып жібермейміз — әйтпесе асыра сатылған болып шығады.
    """

    rows = (
        Departure.query
        .filter(Departure.start_date >= date.today())
        .order_by(Departure.start_date)
        .all()
    )

    from app.routes import departure_taken

    ozgeredi = []
    tiyilmeydi = []

    for item in rows:

        if item.seats_total == ORYN and item.seats_min == ORYN_MIN:
            continue

        alyngan = departure_taken(item)

        # Шексіз (0) қойғанда ешнәрсе шектелмейді, тексерудің қажеті жоқ
        if ORYN > 0 and alyngan > ORYN:
            tiyilmeydi.append((item, alyngan))
            continue

        ozgeredi.append(item)

    print()
    print("=" * 64)
    print("ОРЫН САНЫН ЖАҢАРТУ")
    print("=" * 64)
    print()
    print("  Жаңа сан: {}, ең азы {}".format(
        "ШЕКСІЗ" if ORYN <= 0 else "{} орын".format(ORYN), ORYN_MIN
    ))
    print()
    print("  Жаңарады:     {} шығу".format(len(ozgeredi)))
    print("  Сәйкес келеді: {} шығу".format(len(rows) - len(ozgeredi) - len(tiyilmeydi)))

    if tiyilmeydi:
        print()
        print("  ! Мыналарға ТИІЛМЕЙДІ — алынған орын жаңа саннан көп:")
        for item, alyngan in tiyilmeydi:
            print("      {:%d.%m.%Y}  {} орын алынған".format(item.start_date, alyngan))

    print("=" * 64)

    if not zhazu:
        print()
        print("Бұл тек КӨРСЕТУ болды.")
        print("Шынымен жазу үшін:  python shygular.py --oryn --zhaz")
        return

    for item in ozgeredi:
        item.seats_total = ORYN
        item.seats_min = ORYN_MIN

    db.session.commit()

    print()
    print("{} шығудың орын саны жаңартылды.".format(len(ozgeredi)))


def zhurgiz(zhazu):

    turlar = turlardy_tap()

    print()
    print("=" * 64)
    print("ТУРЛАР")
    print("=" * 64)

    zhok = []

    for kun in sorted(BAGA):

        tour = turlar.get(kun)

        if tour is None:
            zhok.append(kun)
            print("  ✗ {} күндік — САЙТТА ЖОҚ".format(kun))
        else:
            print("  ✓ {} күндік — «{}» (код: {})".format(
                kun, tour.title, getattr(tour, "code", "") or "—"
            ))

    if zhok:
        print()
        print("  {} күндік тур(лар) сайтта жоқ.".format(
            ", ".join(str(k) for k in zhok)
        ))
        print("  Оларды алдымен админкадан қосыңыз, сосын осы скриптті")
        print("  қайта жүргізіңіз. Қалғаны қазір де жазыла береді.")

    # --- Бар шығуларды жинап алу: қайталап жазбау үшін

    bar = set()

    for item in Departure.query.all():
        bar.add((item.tour_id, item.start_date))

    print()
    print("=" * 64)
    print("ШЫҒУЛАР")
    print("=" * 64)

    qosylady = []
    otkizildi = 0
    turi_zhok = 0

    for kun, ai1, kun1, ai2, kun2 in KESTE:

        tour = turlar.get(kun)

        if tour is None:
            turi_zhok += 1
            continue

        bastau = date(ZHYL, ai1, kun1)
        ayaqtau = date(ZHYL, ai2, kun2)

        # Шынайы ұзақтығын тексереміз — кестеде қате болуы мүмкін
        shyn = (ayaqtau - bastau).days + 1

        if shyn != kun:
            print("  ! {} — {}: кестеде {} күн, шынында {} күн".format(
                bastau, ayaqtau, kun, shyn
            ))

        if (tour.id, bastau) in bar:
            otkizildi += 1
            continue

        qosylady.append({
            "tour_id": tour.id,
            "tour_code": (getattr(tour, "code", "") or "").strip(),
            "start_date": bastau,
            "end_date": ayaqtau,
            "days": kun,
            "price_per_person": BAGA[kun],
            "seats_total": ORYN,
            "seats_min": ORYN_MIN,
            "closed": False,
            "active": True,
            "note": "",
        })

    # --- Көрсету

    aylar = {
        3: "Наурыз", 4: "Сәуір", 5: "Мамыр", 6: "Маусым", 7: "Шілде",
        8: "Тамыз", 9: "Қыркүйек", 10: "Қазан", 11: "Қараша",
    }

    qazirgi_ai = None

    for row in sorted(qosylady, key=lambda r: r["start_date"]):

        ai = row["start_date"].month

        if ai != qazirgi_ai:
            qazirgi_ai = ai
            print()
            print("  {}".format(aylar.get(ai, ai)))

        print("    {:%d.%m} – {:%d.%m}   {} күн   {:>9,} ₸".format(
            row["start_date"], row["end_date"], row["days"],
            row["price_per_person"]
        ).replace(",", " "))

    # --- Қорытынды

    print()
    print("=" * 64)
    print("  Кестеде барлығы:      {} шығу".format(len(KESTE)))
    print("  Жазылады:             {}".format(len(qosylady)))
    print("  Бұрыннан бар:         {}".format(otkizildi))
    print("  Туры жоқ:             {}".format(turi_zhok))

    if qosylady:
        tabys = sum(r["price_per_person"] for r in qosylady)
        print("  Бір орыннан толса:    {:,} ₸".format(tabys).replace(",", " "))
        print("  Толық толса ({} орын): {:,} ₸".format(
            ORYN, tabys * ORYN).replace(",", " "))

    print("=" * 64)

    if not zhazu:
        print()
        print("Бұл тек КӨРСЕТУ болды — базаға ештеңе жазылған жоқ.")
        print("Шынымен жазу үшін:  python shygular.py --zhaz")
        return

    if not qosylady:
        print()
        print("Жазатын жаңа шығу жоқ.")
        return

    for row in qosylady:
        db.session.add(Departure(**row))

    db.session.commit()

    print()
    print("{} шығу базаға жазылды.".format(len(qosylady)))
    print("Енді сайттың брондау бетінде «Топпен» түймесі көрінеді.")


if __name__ == "__main__":

    zhazu = "--zhaz" in sys.argv

    app = create_app()

    with app.app_context():

        if "--oryn" in sys.argv:
            orynd_zhanart(zhazu)
        else:
            zhurgiz(zhazu)
