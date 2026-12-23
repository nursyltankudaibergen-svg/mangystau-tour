import os
from pathlib import Path

from flask import Flask
from markupsafe import Markup, escape
from flask_sqlalchemy import SQLAlchemy


db = SQLAlchemy()


# ==============================
# .ENV ФАЙЛЫН ОҚУ
# ==============================
# python-dotenv қажет емес. Жүйеде (Render) бұрыннан орнатылған
# айнымалы басым — .env тек компьютерде толтырады.

def _load_env_file():
    root = Path(__file__).resolve().parent.parent

    for path in (root / ".env", Path.cwd() / ".env"):
        if not path.is_file():
            continue

        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()

            if not line or line.startswith("#") or "=" not in line:
                continue

            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")

            if key and key not in os.environ:
                os.environ[key] = value

        break


# ==============================
# ДЕРЕКҚОР МЕКЕНЖАЙЫ
# ==============================
# DATABASE_URL болса — Neon (Postgres), болмаса — жергілікті SQLite.

def _database_uri(instance_path):
    url = (os.getenv("DATABASE_URL") or "").strip()

    if not url:
        return "sqlite:///" + str(Path(instance_path) / "mangystau.sqlite3")

    # Кейбір сервистер "postgres://" береді — SQLAlchemy "postgresql://" күтеді
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]

    return _with_driver(url)


def _with_driver(url):
    """
    Postgres драйверін таңдайды: psycopg2 немесе жаңа psycopg (3-нұсқа).
    Python 3.14 сияқты жаңа нұсқаларда psycopg2 орнатылмауы мүмкін —
    сонда psycopg-ке өзі ауысады.
    """
    if not url.startswith("postgresql://"):
        return url

    try:
        import psycopg2  # noqa: F401
        return url
    except ImportError:
        pass

    try:
        import psycopg  # noqa: F401
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    except ImportError:
        return url


def create_app():
    _load_env_file()

    app = Flask(__name__, instance_relative_config=True)

    Path(app.instance_path).mkdir(
        parents=True,
        exist_ok=True
    )

    database_uri = _database_uri(app.instance_path)

    app.config.update(
        SECRET_KEY=os.getenv(
            "SECRET_KEY",
            "change-me"
        ),

        SQLALCHEMY_DATABASE_URI=database_uri,

        SQLALCHEMY_TRACK_MODIFICATIONS=False,

        ADMIN_USERNAME=os.getenv(
            "ADMIN_USERNAME",
            "admin"
        ),

        ADMIN_PASSWORD=os.getenv(
            "ADMIN_PASSWORD",
            "change-me"
        )
    )

    # Neon бос қосылымдарды бірнеше минуттан соң жабады.
    # pool_pre_ping — сұраныс алдында қосылымды тексереді,
    # сонда "server closed the connection" қатесі шықпайды.
    if database_uri.startswith("postgresql"):
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
            "pool_pre_ping": True,
            "pool_recycle": 280,
        }

    db.init_app(app)

    # ==============================
    # JINJA FILTER: nl2br
    # ==============================
    # Мәтін алдымен экрандалады — HTML енгізу мүмкін емес,
    # тек жол ауыстыру <br> болып шығады.

    @app.template_filter("nl2br")
    def nl2br(value):
        if value is None:
            return ""

        text = str(escape(value))

        for tag in ("&lt;br&gt;", "&lt;br/&gt;", "&lt;br /&gt;"):
            text = text.replace(tag, "<br>")

        return Markup(text.replace("\n", "<br>\n"))

    # ==============================
    # BLUEPRINTS
    # ==============================

    from .routes import site_bp, admin_bp, LanguageConverter

    # Тіл мекенжайлары үшін: /ru/, /en/, /kz/ ...
    # Түрлендіргіш РОУТТАР ТІРКЕЛГЕНГЕ ДЕЙІН қосылуы керек.
    app.url_map.converters["lang"] = LanguageConverter

    app.register_blueprint(site_bp)

    app.register_blueprint(
        admin_bp,
        url_prefix="/admin"
    )

    # ==============================
    # DATABASE
    # ==============================

    with app.app_context():
        db.create_all()

        # Жаңа КЕСТЕЛЕРДІ create_all() өзі жасайды, ал ескі кестеге
        # қосылған жаңа БАҒАНАНЫ жасамайды. Сондықтан қолмен тексереміз —
        # Render-ге жібергенде migrate.py-ды іске қосудың қажеті болмайды.
        _ensure_columns()

        from .seed import seed_database

        _seed_once(seed_database)

        # Код немесе дизайн жаңарды — сақталған беттер ескірді
        from . import page_cache

        page_cache.clear()

    return app


# ==============================
# ТҰҚЫМДАУ — ТЕК БІР РЕТ
# ==============================

def _seed_once(seed_database):
    """
    seed_database() дайын турларды, бағаларды және суреттерді базаға
    жазады. Бірақ ол САЙТ ӘР ІСКЕ ҚОСЫЛҒАНДА шақырылатын — сондықтан
    админкада ауыстырған суретің, бағаң, мәтінің келесі қосылғанда
    ескісіне қайтып отыратын.

    Енді тұқымдау тек база БОС болғанда ғана жүреді. Базада тур тұрса,
    оған мүлдем тиіспейміз — қолмен енгізген бәрі орнында қалады.

    Қайта тұқымдау керек болса (мысалы бәрін нөлден бастағың келсе),
    .env ішіне SEED_FORCE=1 деп жазып, бір рет қосасың да, өшіресің.
    """

    force = (os.environ.get("SEED_FORCE") or "").strip().lower()

    if force in ("1", "true", "yes", "on"):
        print("SEED_FORCE: тұқымдау мәжбүрлі түрде жүргізілді")
        seed_database()
        return

    try:
        from .models import Tour

        if Tour.query.count() > 0:
            # База толы — тиіспейміз
            return

    except Exception:
        # Кесте әлі жасалмаған болуы мүмкін — тұқымдау керек.
        # Postgres-те сәтсіз сұрау транзакцияны бұзады, тазалаймыз.
        try:
            db.session.rollback()
        except Exception:
            pass

    seed_database()


# ==============================
# ЖОҚ БАҒАНАЛАРДЫ ҚОСУ
# ==============================

def _ensure_columns():
    """
    Модельде бар, бірақ базада жоқ бағаналарды ALTER TABLE арқылы қосады.
    SQLite-та да, Postgres-те де жұмыс істейді. Деректер өшпейді.
    """

    try:
        from sqlalchemy import inspect as sa_inspect, text
    except Exception:
        return

    try:
        inspector = sa_inspect(db.engine)
        tables = set(inspector.get_table_names())
    except Exception as error:
        print("Бағаналарды тексеру мүмкін болмады:", error)
        return

    for table in db.metadata.tables.values():

        if table.name not in tables:
            continue

        try:
            have = {c["name"] for c in inspector.get_columns(table.name)}
        except Exception:
            continue

        for column in table.columns:

            if column.name in have:
                continue

            try:
                type_sql = column.type.compile(db.engine.dialect)
            except Exception:
                type_sql = "TEXT"

            sql = 'ALTER TABLE "{}" ADD COLUMN "{}" {}'.format(
                table.name,
                column.name,
                type_sql,
            )

            default = getattr(column, "default", None)

            if default is not None and getattr(default, "is_scalar", False):
                value = default.arg

                if isinstance(value, bool):
                    # Postgres логикалық бағанаға 0/1 қабылдамайды —
                    # TRUE/FALSE деп жазу керек. SQLite екеуін де түсінеді.
                    sql += " DEFAULT {}".format("TRUE" if value else "FALSE")
                elif isinstance(value, (int, float)):
                    sql += " DEFAULT {}".format(value)
                elif isinstance(value, str):
                    sql += " DEFAULT '{}'".format(value.replace("'", "''"))

            try:
                with db.engine.begin() as connection:
                    connection.execute(text(sql))

                print("Бағана қосылды: {}.{}".format(table.name, column.name))

            except Exception as error:
                # Postgres-те сәтсіз сұрау транзакцияны бұзады —
                # тазаламасақ, одан кейінгінің бәрі құлайды
                try:
                    db.session.rollback()
                except Exception:
                    pass

                print("Бағана қосылмады {}.{}: {}".format(
                    table.name, column.name, error
                ))