# -*- coding: utf-8 -*-
"""
БАЗАНЫҢ КӨШІРМЕСІН АЛУ

Neon-дағы бүкіл деректі компьютеріңдегі бір файлға сақтайды:
турлар, маршруттар, өтінімдер, пікірлер, баптаулар, чат.

ІСКЕ ҚОСУ (жоба түбірінде):

    python saqtau.py

Нәтижесі: backup_2026-11-04_2101.json — соны сақтап қой.

Кері қайтару керек болса:

    python saqtau.py --qaytaru backup_2026-11-04_2101.json

Файлда пароль жоқ, тек деректер. Бірақ клиенттердің аты мен
телефоны бар, сондықтан бөтен адамға берме.
"""

import json
import os
import sys
from datetime import date, datetime, time as dtime
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parent

if (ROOT / "__init__.py").is_file() and (ROOT.parent / "app").is_dir():
    ROOT = ROOT.parent

sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def jsonable(value):
    """Күн, уақыт, ондық сан — JSON түсінетін түрге."""

    # Түрін НАҚТЫ жазамыз. Болжаумен танысақ, "2026-11-04" деген
    # күн qaytarğanda datetime болып кетеді де, Booking.tour_date
    # сияқты өрістерге жарамай қалады.
    if isinstance(value, datetime):
        return {"__type__": "datetime", "value": value.isoformat()}

    if isinstance(value, date):
        return {"__type__": "date", "value": value.isoformat()}

    if isinstance(value, dtime):
        return {"__type__": "time", "value": value.isoformat()}

    if isinstance(value, Decimal):
        return {"__type__": "dec", "value": str(value)}

    if isinstance(value, bytes):
        return {"__type__": "b64", "value": value.hex()}

    return value


def restore_value(value):
    if not isinstance(value, dict) or "__type__" not in value:
        return value

    kind = value["__type__"]
    raw = value["value"]

    if kind == "dec":
        return Decimal(raw)

    if kind == "b64":
        return bytes.fromhex(raw)

    if kind == "datetime":
        return datetime.fromisoformat(raw)

    if kind == "date":
        return date.fromisoformat(raw)

    if kind == "time":
        return dtime.fromisoformat(raw)

    # Ескі көшірме файлдары "dt" деген ортақ белгі қолданған —
    # оларды да оқи алуымыз керек
    if kind == "dt":
        for parser in (datetime.fromisoformat, date.fromisoformat,
                       dtime.fromisoformat):
            try:
                return parser(raw)
            except (ValueError, TypeError):
                continue

    return raw


# ---------------------------------------------------------------------------
#  САҚТАУ
# ---------------------------------------------------------------------------

def save():
    from app import create_app, db
    from sqlalchemy import select

    app = create_app()

    with app.app_context():
        tables = list(db.metadata.sorted_tables)

        data = {}
        total = 0

        print()
        print("=" * 60)
        print("  БАЗАНЫҢ КӨШІРМЕСІН АЛУ")
        print("=" * 60)
        print()

        with db.engine.connect() as connection:
            for table in tables:
                try:
                    rows = [
                        {k: jsonable(v) for k, v in row.items()}
                        for row in connection.execute(select(table)).mappings()
                    ]
                except Exception as error:
                    print("  {:20s} оқылмады: {}".format(table.name, error))
                    continue

                data[table.name] = rows
                total += len(rows)

                print("  {:20s} {} жол".format(table.name, len(rows)))

    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    path = ROOT / "backup_{}.json".format(stamp)

    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )

    size = path.stat().st_size / 1024

    print()
    print("=" * 60)
    print("  САҚТАЛДЫ: {}".format(path.name))
    print("  {} жол · {:.0f} КБ".format(total, size))
    print("=" * 60)
    print()
    print("  Бұл файлды бөлек жерге көшіріп қой — флешка,")
    print("  бұлт, немесе жай ғана басқа папка.")
    print()

    return 0


# ---------------------------------------------------------------------------
#  ҚАЙТАРУ
# ---------------------------------------------------------------------------

def restore(filename):
    from app import create_app, db

    path = Path(filename)

    if not path.is_file():
        path = ROOT / filename

    if not path.is_file():
        print("Файл табылмады: {}".format(filename))
        return 1

    data = json.loads(path.read_text(encoding="utf-8"))

    app = create_app()

    with app.app_context():
        tables = list(db.metadata.sorted_tables)

        print()
        print("=" * 60)
        print("  ҚАЙТАРУ: {}".format(path.name))
        print("=" * 60)
        print()
        print("  НАЗАР АУДАР: қазіргі базадағы дерек ӨШІРІЛЕДІ")
        print("  де, орнына файлдағы дерек жазылады.")
        print()

        answer = input("  Жалғастырамыз ба? (иә деп жаз): ").strip().lower()

        if answer not in ("иә", "ия", "ia", "yes", "y"):
            print("\n  Бас тартылды.\n")
            return 0

        print()

        with db.engine.begin() as connection:

            for table in reversed(tables):
                connection.execute(table.delete())

            for table in tables:
                rows = data.get(table.name)

                if not rows:
                    continue

                allowed = {c.name for c in table.columns}

                clean = [
                    {k: restore_value(v) for k, v in row.items() if k in allowed}
                    for row in rows
                ]

                connection.execute(table.insert(), clean)

                print("  {:20s} {} жол".format(table.name, len(clean)))

        # Postgres есептегіштерін түзету
        uri = app.config.get("SQLALCHEMY_DATABASE_URI", "")

        if uri.startswith("postgresql"):
            from sqlalchemy import text

            with db.engine.begin() as connection:
                for table in tables:
                    if "id" not in table.columns:
                        continue
                    try:
                        connection.execute(text(
                            "SELECT setval(pg_get_serial_sequence(:t, 'id'),"
                            " COALESCE((SELECT MAX(id) FROM {}), 1), true)"
                            .format(table.name)
                        ), {"t": table.name})
                    except Exception:
                        pass

    print()
    print("  Қайтарылды.")
    print()

    return 0


def main():
    if "--qaytaru" in sys.argv:
        index = sys.argv.index("--qaytaru")

        if index + 1 >= len(sys.argv):
            print("Қай файлды қайтарамыз? Мысалы:")
            print("    python saqtau.py --qaytaru backup_2026-11-04_2101.json")
            return 1

        return restore(sys.argv[index + 1])

    return save()


if __name__ == "__main__":
    sys.exit(main())