from datetime import datetime

from . import db


class SiteSetting(db.Model):
    id = db.Column(
        db.Integer,
        primary_key=True
    )

    key = db.Column(
        db.String(80),
        unique=True,
        nullable=False
    )

    value = db.Column(
        db.Text,
        nullable=False,
        default=""
    )


class Tour(db.Model):
    id = db.Column(
        db.Integer,
        primary_key=True
    )

    title = db.Column(
        db.String(160),
        nullable=False
    )

    duration = db.Column(
        db.String(80),
        default=""
    )

    # Price is stored as text
    # Example: 165 000 or $165 000
    price = db.Column(
        db.String(100),
        default=""
    )

    description = db.Column(
        db.Text,
        default=""
    )

    image = db.Column(
        db.String(500),
        default=""
    )

    badge = db.Column(
        db.String(40),
        default=""
    )

    sort_order = db.Column(
        db.Integer,
        default=0
    )

    active = db.Column(
        db.Boolean,
        default=True
    )

    # ЖАҢА: маршруттарды турға байлайтын тұрақты кілт.
    # Тур атауын өзгертсең де маршруттар жоғалмайды.
    # Мысалы: day1, day2, day3...
    code = db.Column(
        db.String(40),
        default=""
    )

    # ЖАҢА: пакет бағалары (₸). 0 болса — routes.py ішіндегі
    # PACKAGE_PRICES кестесі алынады. Админкадан өзгертіледі.
    price_basic = db.Column(
        db.Integer,
        default=0
    )

    price_plus = db.Column(
        db.Integer,
        default=0
    )

    price_deluxe = db.Column(
        db.Integer,
        default=0
    )

    # --- ТЕК ТОПТЫҚ ТУР ---
    # True болса, тур жеке брондауда көрінбейді — тек «Топпен»
    # режимінде. Ұзақ турларға ыңғайлы: жалғыз адамға тым қымбат.
    group_only = db.Column(db.Boolean, default=False)

    # --- ӘР ТІЛДЕГІ МӘТІН ---
    # Бұрын сипаттама бір ғана өрісте (description, ағылшынша)
    # тұратын. Сондықтан орысша бетте де ағылшынша сипаттама
    # шығатын — Google нәтижесінде де солай көрінетін.
    #
    # Енді әр тілдің өзінікі бар. description — ағылшыны,
    # орны өзгермейді (ескі база бұзылмасын).

    description_kz = db.Column(db.Text, default="")
    description_ru = db.Column(db.Text, default="")
    description_zh = db.Column(db.Text, default="")
    description_it = db.Column(db.Text, default="")
    description_fr = db.Column(db.Text, default="")
    description_pl = db.Column(db.Text, default="")
    description_ja = db.Column(db.Text, default="")

    # --- ТУРДЫҢ ТОЛЫҚ МӘТІНІ ---
    # Google үшін ең маңыздысы. Бәсекелестерде әр турға 800–1500
    # сөз мәтін бар (маршрут күн-күнге, не кіреді, жиі сұрақтар),
    # ал бізде бар болғаны бірнеше жол. Бұл өрістер сол мәтінге.

    body_en = db.Column(db.Text, default="")
    body_kz = db.Column(db.Text, default="")
    body_ru = db.Column(db.Text, default="")
    body_zh = db.Column(db.Text, default="")
    body_it = db.Column(db.Text, default="")
    body_fr = db.Column(db.Text, default="")
    body_pl = db.Column(db.Text, default="")
    body_ja = db.Column(db.Text, default="")


class TourRoute(db.Model):
    id = db.Column(
        db.Integer,
        primary_key=True
    )

    tour_id = db.Column(
        db.Integer,
        db.ForeignKey("tour.id"),
        nullable=False
    )

    day_number = db.Column(
        db.Integer,
        default=1
    )

    title = db.Column(
        db.String(300),
        nullable=False
    )

    description = db.Column(
        db.Text,
        default=""
    )

    # --- ӘР ТІЛДЕГІ МӘТІН ---
    # title мен description — ағылшыны, орны өзгермейді.
    # Бұлар бос болса, бет ағылшынын көрсетеді.

    title_kz = db.Column(db.String(300), default="")
    title_ru = db.Column(db.String(300), default="")
    title_zh = db.Column(db.String(300), default="")
    title_it = db.Column(db.String(300), default="")
    title_fr = db.Column(db.String(300), default="")
    title_pl = db.Column(db.String(300), default="")
    title_ja = db.Column(db.String(300), default="")

    description_kz = db.Column(db.Text, default="")
    description_ru = db.Column(db.Text, default="")
    description_zh = db.Column(db.Text, default="")
    description_it = db.Column(db.Text, default="")
    description_fr = db.Column(db.Text, default="")
    description_pl = db.Column(db.Text, default="")
    description_ja = db.Column(db.Text, default="")

    price = db.Column(
        db.String(100),
        default=""
    )

    duration = db.Column(
        db.String(100),
        default=""
    )

    vehicle = db.Column(
        db.String(100),
        default="4x4 Jeep"
    )

    group_size = db.Column(
        db.String(100),
        default="1-4 Guests"
    )

    sort_order = db.Column(
        db.Integer,
        default=0
    )

    active = db.Column(
        db.Boolean,
        default=True
    )

    # ЖАҢА ӨРІСТЕР
    # -----------------------------------------------------------------
    # image — маршруттың суреті. Админкадан жүктелген файлдың жолы,
    #         мысалы "routes/day2-01.jpg". Бос болса, код static/routes/
    #         ішінен келісілген атаумен өзі іздейді.
    image = db.Column(
        db.String(500),
        default=""
    )

    # note — қысқа ескерту. Мысалы: "Жаңбырда Тұзбайырға түспейміз"
    note = db.Column(
        db.String(300),
        default=""
    )

    # km — маршруттың шақырымы. 0 болса, сайтта көрсетілмейді.
    km = db.Column(
        db.Integer,
        default=0
    )

    tour = db.relationship(
        "Tour",
        backref=db.backref(
            "routes",
            lazy=True,
            cascade="all, delete-orphan"
        )
    )


class Booking(db.Model):
    id = db.Column(
        db.Integer,
        primary_key=True
    )

    name = db.Column(
        db.String(120),
        nullable=False
    )

    email = db.Column(
        db.String(160),
        default=""
    )

    phone = db.Column(
        db.String(50),
        nullable=False
    )

    tour = db.Column(
        db.String(160),
        default=""
    )

    guests = db.Column(
        db.Integer,
        default=1
    )

    tour_date = db.Column(
        db.Date,
        nullable=True
    )

    message = db.Column(
        db.Text,
        default=""
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    status = db.Column(
        db.String(30),
        default="Новая"
    )

    # ЖАҢА ӨРІСТЕР
    # -----------------------------------------------------------------
    # Бұрын бәрі message ішіне мәтін болып жазылатын. Енді бөлек
    # бағаналарда — сондықтан админкада кестемен сүзуге, сұрыптауға
    # және жалпы соманы санауға болады.

    # basic / plus / deluxe
    package = db.Column(
        db.String(30),
        default=""
    )

    # Бір күндік турда таңдалған бағыт
    route = db.Column(
        db.String(300),
        default=""
    )

    # Топ (көлік) саны
    groups = db.Column(
        db.Integer,
        default=1
    )

    # Қосымша қызметтер: "drone,shower,starlink"
    services = db.Column(
        db.String(300),
        default=""
    )

    # Жалпы сома, теңгемен
    total_price = db.Column(
        db.Integer,
        default=0
    )

    # Менеджердің өз жазбасы (клиентке көрінбейді)
    admin_note = db.Column(
        db.Text,
        default=""
    )

    # Клиент қанша төледі (теңге). Қалдық = total_price - paid
    paid = db.Column(
        db.Integer,
        default=0
    )

    # Өтінімнің нөмірі: MTX7M53H6HM.
    # Клиент осы нөмірмен брондауын тауып, керек болса бас тарта алады.
    code = db.Column(
        db.String(20),
        index=True,
        default=""
    )

    # Бас тарту туралы
    cancelled_at = db.Column(
        db.DateTime,
        nullable=True
    )

    # Қай тілде броньдады — хат сол тілде барады (email_notify.py)
    language = db.Column(
        db.String(5),
        default=""
    )

    # Қай статус туралы хат кетті: "confirmed" / "cancelled"
    mailed_status = db.Column(
        db.String(20),
        default=""
    )

    # Соңғы хаттың күйі: "оқиға|ok|уақыт" немесе "оқиға|error|себебі"
    mail_note = db.Column(
        db.String(240),
        default=""
    )

    # "client" — клиенттің өзі, "admin" — менеджер
    cancelled_by = db.Column(
        db.String(20),
        default=""
    )

    cancel_reason = db.Column(
        db.String(300),
        default=""
    )

    # Өтінімнің нөмірі: MT4K7QX9. Клиентке де, админге де осы көрінеді.
    code = db.Column(
        db.String(20),
        default="",
        index=True
    )

    # --- ТОПТЫҚ ТУР ---

    # "private" — жеке тур (әдепкі, бұрынғыдай)
    # "group"   — топтық шығу
    mode = db.Column(db.String(20), default="private", index=True)

    # Топтық болса — қай шығуға жазылды
    departure_id = db.Column(
        db.Integer, db.ForeignKey("departure.id"), nullable=True, index=True
    )

    # Неше орын алды (топтық турда). Жеке турда қолданылмайды.
    seats = db.Column(db.Integer, default=0)


class Review(db.Model):
    id = db.Column(
        db.Integer,
        primary_key=True
    )

    name = db.Column(
        db.String(120),
        nullable=False
    )

    rating = db.Column(
        db.Integer,
        default=5
    )

    text = db.Column(
        db.Text,
        default=""
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    active = db.Column(
        db.Boolean,
        default=True
    )

    # ЖАҢА ӨРІСТЕР
    # -----------------------------------------------------------------
    # Бұл екеуі routes.py ішінде БҰРЫННАН қолданылып жүрген, бірақ
    # модельде болмағандықтан пікір қосқанда қате шығатын.

    # Қонақтың елі: "Kazakhstan", "United Kingdom"
    country = db.Column(
        db.String(120),
        default=""
    )

    # Суреттің жолы немесе сілтемесі
    photo = db.Column(
        db.String(500),
        default=""
    )

    # Қай турға қатысты пікір (міндетті емес)
    tour = db.Column(
        db.String(160),
        default=""
    )


class GalleryImage(db.Model):
    """
    Басты беттегі галереяның суреті.

    Бұрын суреттер static/gallery/1, /2, /3 бумаларынан оқылатын.
    Render сервері бумаларды қайта қосылғанда өшіреді — сондықтан
    енді сурет Cloudinary-де, ал оның сілтемесі осы кестеде тұрады.
    """

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    # 1 — сол жақтағы үлкен блок, 2 — оң жақ үстіңгі, 3 — оң жақ астыңғы
    slot = db.Column(
        db.Integer,
        default=1,
        index=True
    )

    # Суреттің толық сілтемесі (https://res.cloudinary.com/...)
    url = db.Column(
        db.String(600),
        nullable=False
    )

    # Cloudinary-дегі ID — суретті жойғанда керек
    public_id = db.Column(
        db.String(300),
        default=""
    )

    sort_order = db.Column(
        db.Integer,
        default=0
    )

    # Суреттің астында көрінетін орын атауы: «Бозжыра», «Шерқала».
    # Бос болса — тек «Mangystau» деген жалпы тақырып шығады.
    caption = db.Column(
        db.String(160),
        default=""
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )


class Expense(db.Model):
    """
    Шығын жазбасы.

    Түсім Booking кестесінен шығады (total_price), ал шығынды
    қолмен енгізу керек: жанармай, жүргізуші, тамақ, жарнама т.б.
    Таза пайда = расталған түсім − шығын.
    """

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    # Шығын болған күн
    date = db.Column(
        db.Date,
        default=datetime.utcnow,
        index=True
    )

    # "Топливо", "Водитель", "Питание" ...
    category = db.Column(
        db.String(60),
        default="Прочее",
        index=True
    )

    # Қысқа атауы: "Заправка Актау — Жанаозен"
    title = db.Column(
        db.String(200),
        default=""
    )

    # Сомасы, теңгемен
    amount = db.Column(
        db.Integer,
        default=0
    )

    # Қай турға жататыны (міндетті емес)
    tour_id = db.Column(
        db.Integer,
        db.ForeignKey("tour.id"),
        nullable=True
    )

    tour = db.relationship(
        "Tour",
        backref="expenses"
    )

    # Қай өтінімге жататыны (міндетті емес)
    booking_id = db.Column(
        db.Integer,
        db.ForeignKey("booking.id"),
        nullable=True
    )

    booking = db.relationship(
        "Booking",
        backref="expenses"
    )

    note = db.Column(
        db.Text,
        default=""
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )


class ChatThread(db.Model):
    """
    Сайттағы чаттың бір әңгімесі.

    WhatsApp-ы жоқ клиент те жаза алуы керек. Әр келуші браузерінде
    сақталатын құпия код (token) арқылы танылады — тіркелудің қажеті жоқ.
    """

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    # Келушінің браузерінде сақталатын код
    token = db.Column(
        db.String(40),
        unique=True,
        index=True,
        nullable=False
    )

    name = db.Column(
        db.String(120),
        default=""
    )

    # Телефон немесе email — клиент өзі қаласа жазады
    contact = db.Column(
        db.String(160),
        default=""
    )

    # Жауап баратын пошта (email_notify.py)
    email = db.Column(
        db.String(160),
        default=""
    )

    # Поштаға жіберілген соңғы хабардың нөмірі — екі рет кетпесін
    emailed_id = db.Column(
        db.Integer,
        default=0
    )

    # Соңғы хаттың күйі: "ok|уақыт" немесе "error|себебі"
    email_note = db.Column(
        db.String(200),
        default=""
    )

    # Қай тілде жазып отыр
    language = db.Column(
        db.String(5),
        default="en"
    )

    # Қай беттен жазды
    page = db.Column(
        db.String(300),
        default=""
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    last_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        index=True
    )

    # Менеджер әлі оқымаған хабарлар саны
    unread = db.Column(
        db.Integer,
        default=0
    )

    # Клиент әлі көрмеген жауаптар саны
    unread_client = db.Column(
        db.Integer,
        default=0
    )

    closed = db.Column(
        db.Boolean,
        default=False
    )

    # ---- автоматты сұрақтар ----
    # Чат ашылғанда бот бірнеше сұрақ қояды: қандай тур, қашан,
    # неше адам, байланысы. Жауаптар осында жиналады.

    # Қай сұраққа жеттік
    step = db.Column(
        db.Integer,
        default=0
    )

    # Жауаптар JSON түрінде: {"tour": "...", "date": "...", ...}
    answers = db.Column(
        db.Text,
        default=""
    )

    # Сұрақтар бітті ме (немесе менеджер араласты ма)
    bot_done = db.Column(
        db.Boolean,
        default=False
    )

    messages = db.relationship(
        "ChatMessage",
        backref="thread",
        cascade="all, delete-orphan",
        order_by="ChatMessage.id"
    )


class ChatMessage(db.Model):
    """Чаттағы бір хабар."""

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    thread_id = db.Column(
        db.Integer,
        db.ForeignKey("chat_thread.id"),
        index=True,
        nullable=False
    )

    # "client" немесе "admin"
    sender = db.Column(
        db.String(10),
        default="client"
    )

    text = db.Column(
        db.Text,
        default=""
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        index=True
    )


class Departure(db.Model):
    """
    Топтық шығу — белгілі бір күні шығатын, орны шектеулі тур.

    Жеке турдан айырмасы:
      • баға АДАМ БАСЫНА (жеке турда — бір көлікке)
      • күні бекітілген, клиент таңдамайды
      • орын саны шектеулі, толғанда жабылады
    """

    id = db.Column(db.Integer, primary_key=True)

    # Қай турға тиесілі. Тур өшірілсе де байланыс үзілмеуі үшін
    # tour_code те сақталады.
    tour_id = db.Column(
        db.Integer, db.ForeignKey("tour.id"), nullable=True, index=True
    )
    tour_code = db.Column(db.String(40), default="", index=True)

    start_date = db.Column(db.Date, nullable=False, index=True)
    end_date = db.Column(db.Date, nullable=True)

    # Ұзақтығы күнмен
    days = db.Column(db.Integer, default=0)

    # ₸, БІР АДАМҒА
    price_per_person = db.Column(db.Integer, default=0)

    # Барлық орын (12 = 4 көлік × 3 адам)
    seats_total = db.Column(db.Integer, default=12)

    # Шығу үшін ең аз адам саны (3 = бір көлік)
    seats_min = db.Column(db.Integer, default=3)

    # Админка қолмен жауып қоя алады (ауа райы, көлік сынды)
    closed = db.Column(db.Boolean, default=False)
    active = db.Column(db.Boolean, default=True)

    # Админкаға арналған белгі. Клиентке көрсетілмейді.
    note = db.Column(db.String(300), default="")

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    tour = db.relationship(
        "Tour", backref=db.backref("departures", lazy="dynamic")
    )

    @property
    def nights(self):
        if not (self.start_date and self.end_date):
            return max(0, (self.days or 1) - 1)
        return (self.end_date - self.start_date).days

    def is_past(self, today=None):
        from datetime import date as _date
        today = today or _date.today()
        return bool(self.start_date and self.start_date < today)

    def __repr__(self):
        return "<Departure {} {} {}к>".format(
            self.tour_code, self.start_date, self.days
        )
