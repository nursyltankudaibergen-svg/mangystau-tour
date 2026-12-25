import os
import re

from math import ceil
from datetime import datetime, date, timedelta
from functools import wraps
from urllib.parse import urlparse

from flask import (
    send_from_directory,
    abort,
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    current_app,
    jsonify,
    Response,
)

from flask import g, has_request_context

from werkzeug.routing import BaseConverter

from markupsafe import Markup, escape

from . import db
from . import page_cache
from .page_cache import once
from .models import SiteSetting, Tour, TourRoute, Booking, Review
from .places_data import PLACES, PLACES_BY_KEY, UI as PLACE_UI

try:
    from .models import GalleryImage
except ImportError:          # ескі models.py — галерея бумалардан оқылады
    GalleryImage = None

try:
    from .models import Expense
except ImportError:          # ескі models.py — қаржы бөлімі өшіріледі
    Expense = None

try:
    from .models import ChatThread, ChatMessage
except ImportError:          # ескі models.py — чат өшіріледі
    ChatThread = None
    ChatMessage = None

try:
    from .models import Departure
except ImportError:          # ескі models.py — топтық турлар көрінбейді
    Departure = None

# Telegram хабарламасы. Файл жоқ болса да сайт жұмыс істей береді.
try:
    from . import telegram_notify
    from . import email_notify
except ImportError:
    telegram_notify = None
    email_notify = None


# =========================================================
# LOGIN REQUIRED
# =========================================================

def login_required(f):

    @wraps(f)
    def decorated_function(*args, **kwargs):

        if not session.get("admin_logged_in"):
            return redirect(
                url_for("admin.login")
            )

        return f(*args, **kwargs)

    return decorated_function


# =========================================================
# BLUEPRINTS
# =========================================================

site_bp = Blueprint("site", __name__)
admin_bp = Blueprint("admin", __name__)


# =========================================================
# SITE SETTINGS
# =========================================================

def settings():
    return dict(once("settings", lambda: {
        x.key: x.value
        for x in SiteSetting.query.all()
    }))


# =========================================================
# LANGUAGES
# =========================================================
# html — <html lang="..."> үшін ДҰРЫС код.
# Қазақ тілінің коды "kk", "kz" емес (kz — ел коды).

LANGUAGES = [
    {"code": "kz", "html": "kk",      "label": "KZ",    "name": "Қазақша"},
    {"code": "ru", "html": "ru",      "label": "RU",    "name": "Русский"},
    {"code": "en", "html": "en",      "label": "EN",    "name": "English"},
    {"code": "it", "html": "it",      "label": "IT",    "name": "Italiano"},
    {"code": "fr", "html": "fr",      "label": "FR",    "name": "Français"},
    {"code": "pl", "html": "pl",      "label": "PL",    "name": "Polski"},
    {"code": "ja", "html": "ja",      "label": "日本語", "name": "日本語"},
    {"code": "zh", "html": "zh-Hans", "label": "中文",   "name": "中文"},
]

LANGUAGE_CODES = [x["code"] for x in LANGUAGES]

# Сайт алғаш ашылғанда қай тіл тұрады
DEFAULT_LANGUAGE = "en"

# ШЫН АУДАРЫЛҒАН тілдер. IT / FR / PL / JA сөздікте жоқ — олар
# ағылшынға құлайды, яғни мазмұны ағылшынмен бірдей. Google-ге
# мұндай бетті беруге болмайды (қайталанба деп саналады), сондықтан
# тек осы тізімдегі тілдер индекстеледі және sitemap-қа кіреді.
INDEXED_LANGUAGES = ["kz", "ru", "en", "it", "fr", "pl",
                     "ja", "zh"]


def html_lang(code):
    for x in LANGUAGES:
        if x["code"] == code:
            return x["html"]
    return "en"


class LanguageConverter(BaseConverter):
    """
    Мекенжайдағы тіл бөлігі: /ru/, /en/tour/3 ...

    Тек тізімдегі кодтарды қабылдайды. Сондықтан /booking,
    /sitemap.xml сияқты жолдар тіл деп оқылып кетпейді.
    """

    def __init__(self, url_map, *args, **kwargs):
        super().__init__(url_map, *args, **kwargs)
        self.regex = "|".join(LANGUAGE_CODES)

    def to_python(self, value):
        return value

    def to_url(self, value):
        return value


# =========================================================
# HELPERS
# =========================================================

def safe_next(target):
    """
    Ашық редиректтен қорғау.
    ?next=https://evil.com сияқты сыртқы сілтемені қабылдамайды.
    """
    if not target or not target.startswith("/") or target.startswith("//"):
        return "/"

    parsed = urlparse(target)

    if parsed.scheme or parsed.netloc:
        return "/"

    return target


def price_number(value):
    """
    Tour.price — мәтін өріс (админкада "190 000 ₸" деп жазылуы мүмкін).
    Одан таза санды шығарамыз: "190 000 ₸" -> 190000
    """
    digits = re.sub(r"[^\d]", "", str(value or ""))
    return int(digits) if digits else 0


def duration_days(duration):
    """
    "3 күн", "2/1 ночь", "10 days" -> 3, 2, 10
    Ескі кодта duration|first == '1' деп бірінші СИМВОЛҒА қаралатын,
    сондықтан "10 days" бір күндік тур болып саналатын.
    """
    match = re.search(r"\d+", str(duration or ""))
    return int(match.group()) if match else 0


def money(value):
    """190000 -> '190 000'"""
    try:
        return "{:,.0f}".format(float(value or 0)).replace(",", " ")
    except (TypeError, ValueError):
        return "—"


def nl2br(value):
    """
    Жол ауыстыруды <br> тегіне айналдырады.

    Маңызды: escape() қайтаратын Markup объектісінің .replace() әдісі
    қосылатын мәтінді ҚАЙТА экрандайды — сондықтан "<br>" дегеніміз
    "&lt;br&gt;" болып шығып кететін. Сол себепті алдымен қарапайым
    жолға айналдырамыз, ауыстырамыз, сосын ғана Markup жасаймыз.
    """
    from markupsafe import Markup, escape

    text = str(escape(value or ""))

    for tag in ("&lt;br&gt;", "&lt;br/&gt;", "&lt;br /&gt;"):
        text = text.replace(tag, "<br>")

    text = text.replace("\\n", "\n").replace("\n", "<br>")

    return Markup(text)


def localize(value, language, fallback="en"):
    """
    Мәтін жай жол да, {"en": ..., "kz": ...} сөздігі де бола алады.
    """
    if isinstance(value, dict):
        return value.get(language) or value.get(fallback) or ""
    return value or ""


def _real_static_name(name):
    """
    static/ ішінен файлды ҮЛКЕН-КІШІ ӘРІПКЕ ҚАРАМАЙ табады да,
    оның нақты атауын қайтарады. Табылмаса — None.

    Не үшін: Windows-та IMG_3077.MP4 пен img_3077.mp4 — бір файл,
    ал Linux серверде (Render, PythonAnywhere) — екі бөлек файл.
    Компьютерде жұмыс істеген сайт серверде видеосыз қалатын.
    """
    try:
        folder = current_app.static_folder
    except RuntimeError:
        return name

    if not folder or not name:
        return None

    exact = os.path.join(folder, name.replace("/", os.sep))
    if os.path.exists(exact):
        return name

    # әр бөлікті жеке іздейміз: "Gallery/1/IMG.JPG" → "gallery/1/img.jpg"
    current = folder
    found_parts = []

    for part in name.replace("\\", "/").split("/"):
        if not part:
            continue
        try:
            entries = os.listdir(current)
        except OSError:
            return None

        match = next((e for e in entries if e.lower() == part.lower()), None)
        if match is None:
            return None

        found_parts.append(match)
        current = os.path.join(current, match)

    return "/".join(found_parts)


def _local_file_exists(name):
    """static/ ішінде мұндай файл бар ма? (үлкен-кіші әріпке қарамайды)"""
    try:
        current_app.static_folder
    except RuntimeError:
        return True          # контекст жоқ — тексере алмаймыз, сеніп өтеміз

    return _real_static_name(name) is not None


def asset(filename):
    """
    static файлына нұсқа нөмірін қосады: site.css?v=1789465022

    Не үшін: браузер (әсіресе iPhone Safari) CSS-ті кэштеп қояды да,
    файлды өзгертсең де ескісін көрсете береді. Нөмір файлдың
    өзгерту уақытынан алынады — файл өзгерсе, сілтеме де өзгереді,
    браузер жаңасын жүктейді.
    """
    try:
        path = os.path.join(current_app.static_folder, filename)
        stamp = int(os.path.getmtime(path))
    except (OSError, RuntimeError, TypeError):
        return url_for("static", filename=filename)

    return url_for("static", filename=filename, v=stamp)


def media_url(value, default=""):
    """
    Админкадағы жол әртүрлі жазылуы мүмкін:

        IMG_3077.MP4                -> /static/IMG_3077.MP4
        /static/IMG_3077.MP4        -> сол күйі
        https://cdn.site.com/a.mp4  -> сол күйі

    Бұзылған мән келсе (мысалы "https:98751290-5a8f..." сияқты
    жартыкеш сілтеме) немесе файл static/ ішінде жоқ болса,
    әдепкі файлға қайтады. Сондықтан 404 шықпайды.
    """
    value = (value or "").strip()

    def broken(text):
        if not text:
            return True
        # "https:xxxx" — қос сызықсыз жартыкеш сілтеме
        if text.startswith(("http:", "https:")) and not text.startswith(("http://", "https://")):
            return True
        return False

    if broken(value):
        value = ""

    if value:
        # Толық сыртқы сілтеме немесе абсолют жол — сол күйі
        if value.startswith(("http://", "https://", "//")):
            return value

        if value.startswith("/"):
            return value

        real = _real_static_name(value)
        if real:
            return url_for("static", filename=real)

        # Файл жоқ: әдепкіге түсеміз
        value = ""

    if default:
        real = _real_static_name(default)
        if real:
            return url_for("static", filename=real)

    return ""


def static_url(value):
    """Сурет жолын дұрыс URL-ге айналдырады."""
    if not value:
        return ""

    if value.startswith(("http://", "https://", "/")):
        return value

    return url_for("static", filename=value)


# =========================================================
# PACKAGES: BASIC / PLUS / DELUXE
# =========================================================
# Айырмасы: баға + фото / дрон / жеке гид.
#
# multiplier — тур бағасына көбейткіш. Пайызбен істелген себебі:
# 1 күндік турдағы фото қызметі мен 6 күндіктегі бірдей болмайды.

PACKAGES = [
    {
        "code": "basic",
        "name": "BASIC",
        "multiplier": 1.00,
        "popular": False,
        "tagline": {
            "kz": "Маршруттың өзі — сапалы деңгейде.",
            "ru": "Сам маршрут, без лишнего.",
            "en": "The route itself, done properly.",
            "zh": "纯粹的路线体验。",
        },
        "features": [
            {"ru": "Трансфер из отеля (только в Актау)",
             "en": "Hotel pick-up (Aktau only)",
             "kz": "Қонақүйден трансфер (тек Ақтауда)",
             "zh": "酒店接送（仅限阿克套）"},
            {"ru": "Внедорожник 4×4 с кондиционером",
             "en": "4×4 vehicle with air conditioning",
             "kz": "Кондиционері бар 4×4 көлік",
             "zh": "配备空调的四驱越野车"},
            {"ru": "Комфортное снаряжение для кемпинга",
             "en": "Comfortable camping equipment",
             "kz": "Жайлы кемпинг жабдығы",
             "zh": "舒适的露营装备"},
            {"ru": "3-разовое питание",
             "en": "Three meals a day",
             "kz": "Күніне үш мезгіл тамақ",
             "zh": "一日三餐"},
            {"ru": "Вода (1 л на человека в день)",
             "en": "Water (1 l per person per day)",
             "kz": "Су (адамға күніне 1 л)",
             "zh": "饮用水（每人每天 1 升）"},
            {"ru": "Туристическая страховка",
             "en": "Travel insurance",
             "kz": "Туристік сақтандыру",
             "zh": "旅游保险"},
        ],
    },
    {
        "code": "plus",
        "name": "PLUS",
        "multiplier": 1.25,
        # "Ең сұранысқа ие" белгісі. Кейін керек болса True қой.
        "popular": False,
        "tagline": {
            "kz": "Basic-тегінің бәрі, үстіне сапарыңыздың нағыз суреттері.",
            "ru": "Всё из Basic плюс настоящие фото вашей поездки.",
            "en": "Everything in Basic, plus real photos of your trip.",
            "zh": "包含 Basic 全部内容，另加专业旅拍。",
        },
        "features": [
            {"ru": "Трансфер из аэропорта",
             "en": "Airport transfer",
             "kz": "Әуежайдан трансфер",
             "zh": "机场接送"},
            {"ru": "Встреча в отеле",
             "en": "Meeting at your hotel",
             "kz": "Қонақүйде қарсы алу",
             "zh": "酒店迎接"},
            {"ru": "Внедорожник 4×4 с кондиционером",
             "en": "4×4 vehicle with air conditioning",
             "kz": "Кондиционері бар 4×4 көлік",
             "zh": "配备空调的四驱越野车"},
            {"ru": "Комфортное туристическое снаряжение",
             "en": "Comfortable travel equipment",
             "kz": "Жайлы туристік жабдық",
             "zh": "舒适的旅行装备"},
            {"ru": "3-разовое питание",
             "en": "Three meals a day",
             "kz": "Күніне үш мезгіл тамақ",
             "zh": "一日三餐"},
            {"ru": "Вода (1 л на человека в день)",
             "en": "Water (1 l per person per day)",
             "kz": "Су (адамға күніне 1 л)",
             "zh": "饮用水（每人每天 1 升）"},
            {"ru": "Туристическая страховка",
             "en": "Travel insurance",
             "kz": "Туристік сақтандыру",
             "zh": "旅游保险"},
            {"ru": "Туалет для кемпинга",
             "en": "Camping toilet",
             "kz": "Кемпинг дәретханасы",
             "zh": "露营厕所"},
            {"ru": "Дрон для видео",
             "en": "Drone filming",
             "kz": "Видеоға арналған дрон",
             "zh": "无人机拍摄"},
        ],
    },
    {
        "code": "deluxe",
        "name": "DELUXE",
        "multiplier": 1.60,
        "popular": False,
        "tagline": {
            "kz": "Бөлек жеке гид және толық түсірілім тобы.",
            "ru": "Отдельный гид и полноценная съёмочная группа.",
            "en": "A separate guide and a full film crew for your trip.",
            "zh": "专属向导与完整摄制团队。",
        },
        "features": [
            {"ru": "Трансфер из аэропорта",
             "en": "Airport transfer",
             "kz": "Әуежайдан трансфер",
             "zh": "机场接送"},
            {"ru": "Трансфер из отеля",
             "en": "Hotel transfer",
             "kz": "Қонақүйден трансфер",
             "zh": "酒店接送"},
            {"ru": "Внедорожник 4×4 с кондиционером",
             "en": "4×4 vehicle with air conditioning",
             "kz": "Кондиционері бар 4×4 көлік",
             "zh": "配备空调的四驱越野车"},
            {"ru": "Улучшенное снаряжение для кемпинга",
             "en": "Upgraded camping equipment",
             "kz": "Жақсартылған кемпинг жабдығы",
             "zh": "升级版露营装备"},
            {"ru": "3 блюда от шеф-повара в день",
             "en": "Three chef-prepared meals a day",
             "kz": "Күніне аспаз дайындаған 3 тағам",
             "zh": "每天三道主厨料理"},
            {"ru": "Вода (1 л на человека в день)",
             "en": "Water (1 l per person per day)",
             "kz": "Су (адамға күніне 1 л)",
             "zh": "饮用水（每人每天 1 升）"},
            {"ru": "Туристическая страховка",
             "en": "Travel insurance",
             "kz": "Туристік сақтандыру",
             "zh": "旅游保险"},
            {"ru": "Местный англоговорящий гид",
             "en": "Local English-speaking guide",
             "kz": "Ағылшын тілді жергілікті гид",
             "zh": "当地英语向导"},
            {"ru": "Туалет для кемпинга",
             "en": "Camping toilet",
             "kz": "Кемпинг дәретханасы",
             "zh": "露营厕所"},
            {"ru": "Душ для кемпинга",
             "en": "Camping shower",
             "kz": "Кемпинг душы",
             "zh": "露营淋浴"},
            {"ru": "Дрон для видео",
             "en": "Drone filming",
             "kz": "Видеоға арналған дрон",
             "zh": "无人机拍摄"},
            {"ru": "Генератор (зарядка устройств)",
             "en": "Generator for charging devices",
             "kz": "Генератор (құрылғы зарядтау)",
             "zh": "发电机（设备充电）"},
            {"ru": "Wi-Fi",
             "en": "Wi-Fi",
             "kz": "Wi-Fi",
             "zh": "无线网络"},
        ],
    },
]

PACKAGE_CODES = [x["code"] for x in PACKAGES]

DEFAULT_PACKAGE = "basic"


def get_package(code):
    for package in PACKAGES:
        if package["code"] == code:
            return package
    return PACKAGES[0]


# Әр турдың нақты бағасы (₸). Кілт — тур ұзақтығы (күн саны).
#
# Бұл кесте пайызбен есептеуден БАСЫМ. Мұнда жоқ тур болса ғана
# multiplier қолданылады.
#
# Бағаны өзгерту үшін тек осы сандарды түзетесің — басқа еш жерге
# тиюдің қажеті жоқ, сайт та, брондау беті де осыдан алады.

PACKAGE_PRICES = {

    2: {"basic":  295000, "plus":  375000, "deluxe":  500000},   # TWO DAY ULTIMATE
    3: {"basic":  435000, "plus":  555000, "deluxe":  760000},   # THREE DAY EXPEDITION
    4: {"basic":  585000, "plus":  745000, "deluxe": 1030000},   # FOUR DAY MANGYSTAU
    5: {"basic":  795000, "plus":  995000, "deluxe": 1360000},   # FIVE DAY VACATION
    6: {"basic": 1083000, "plus": 1323000, "deluxe": 1768000},   # SIX DAY GRAND TOUR

    # 1 күндік турда пакет жоқ — бағыт таңдалады, бағасы Tour.price
}


def package_price(base_price, package_code, days=None):
    """
    Пакеттің бағасы.

    1) PACKAGE_PRICES кестесінде бар болса — сол нақты сан
    2) Болмаса — базалық бағаны multiplier-ге көбейтеміз

    days: сан (2) немесе мәтін ("2 days", "2/1 ночь") — екеуі де жарайды.

    booking.html ішіндегі JS ДӘЛ ОСЫ логиканы қайталайды, сондықтан
    экрандағы баға мен базаға түсетін баға әрқашан сай келеді.
    """
    if isinstance(days, str):
        days = duration_days(days)

    try:
        days = int(days or 0)
    except (TypeError, ValueError):
        days = 0

    table = PACKAGE_PRICES.get(days)

    if table and package_code in table:
        return table[package_code]

    base = price_number(base_price) if not isinstance(base_price, (int, float)) else float(base_price)

    if not base or base <= 0:
        return 0

    total = base * get_package(package_code)["multiplier"]

    return int(round(total / 1000.0) * 1000)


def tour_package_price(tour, package_code):
    """
    Турдың пакет бағасы — ЕҢ АЛДЫМЕН админкада қойылғаны.

    1) Tour.price_basic / price_plus / price_deluxe — толтырылса, сол
    2) Болмаса — PACKAGE_PRICES кестесі (тур ұзақтығы бойынша)
    3) Ол да болмаса — Tour.price × пакет көбейткіші
    """
    if tour is None:
        return 0

    field = "price_{}".format(package_code)
    value = getattr(tour, field, 0) or 0

    try:
        value = int(value)
    except (TypeError, ValueError):
        value = 0

    if value > 0:
        return value

    return package_price(
        getattr(tour, "price", 0),
        package_code,
        getattr(tour, "duration", ""),
    )


# =========================================================
# TOUR ROUTES (дерекқордан)
# =========================================================
# Маршруттар TourRoute моделінде жатыр және админкадан өңделеді.
# Модельдегі өріс аттарын нақты білмегендіктен, ықтимал
# нұсқаларын кезекпен тексереміз — қайсысы бар болса, соны алады.

# =========================================================
# МАРШРУТ СУРЕТТЕРІ
# =========================================================
# Суретті қолмен тіркеудің қажеті жоқ: файлды дұрыс атаумен
# static/routes/ ішіне тастасаң, код өзі тауып алады.
#
#     static/routes/day1-01.jpg   ← 1 күндік турдың 1-бағыты
#     static/routes/day1-02.jpg   ← 1 күндік турдың 2-бағыты
#     static/routes/day2-01.jpg   ← 2 күндік турдың 1-күні
#     static/routes/day6-05.jpg   ← 6 күндік турдың 5-күні
#
# .jpg, .jpeg, .png, .webp — бәрі жарайды.
# Файл жоқ болса, карточка суретсіз көрінеді, қате шықпайды.

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")


def find_route_image(days, index):
    """static/routes/ ішінен келісілген атаумен сурет іздейді."""
    try:
        folder = os.path.join(current_app.static_folder, "routes")
    except RuntimeError:
        return ""

    if not os.path.isdir(folder):
        return ""

    names = (
        "day{}-{:02d}".format(days, index),
        "day{}-{}".format(days, index),
    )

    for name in names:
        for ext in IMAGE_EXTENSIONS:
            if os.path.exists(os.path.join(folder, name + ext)):
                return url_for("static", filename="routes/" + name + ext)

    return ""


def _pick(obj, names, default=""):
    for name in names:
        value = getattr(obj, name, None)
        if value:
            return value
    return default


def _int(value):
    digits = re.sub(r"[^\d]", "", str(value or ""))
    return int(digits) if digits else 0


# =========================================================
# ФОРС-МАЖОР ЖӘНЕ КИІМ ТӘРТІБІ
# =========================================================
# Жаңбырда баруға болмайтын орындар және жабық киім талап
# ететін орындар. Маршрут атауынан автоматты табылады.

RAIN_RESTRICTED = [
    "tuzbair", "tuzbayr", "тұзбайыр", "тузбаир", "тузбайыр",
    "bokty", "боқты", "бокты",
    "nizhny bozzhyra", "lower bozzhyra", "төменгі бозжыра", "нижняя бозжыра",
]

DRESS_CODE_PLACES = [
    "shakpak", "шақпақ", "шакпак",
    "karaman", "қараман", "караман",
    "沙克帕克",
]


def _has_word(text, words):
    text = str(text or "").lower()
    return any(word in text for word in words)


def route_flags(*texts):
    """Маршрут атауы мен сипаттамасынан ескертулерді табады."""
    joined = " ".join(str(t or "") for t in texts)
    return {
        "rain": _has_word(joined, RAIN_RESTRICTED),
        "dress_code": _has_word(joined, DRESS_CODE_PLACES),
    }


# =========================================================
# МАРШРУТТАР — ДАЙЫН ДЕРЕК
# =========================================================
# Дерекқорда (TourRoute) маршрут жоқ болса, осы қолданылады.
# Сондықтан әр турдың өз маршруты болады — база бос болса да.
#
# km — маршруттың шақырымы. НАҚТЫ САНДЫ ӨЗІҢ ЖАЗУЫҢ КЕРЕК:
# жалған қашықтық жазып қоймас үшін бәрін 0 қалдырдым,
# 0 болса — сайтта шақырым мүлдем көрсетілмейді.

ROUTE_FALLBACK = {

    # =====================================================
    # 1 КҮН — 5 бағыттың бірін таңдайды
    # =====================================================
    "day1": [
        {
            "title": {"ru": "Ыбыкты-Сай — Тузбаир",
                      "kz": "Ыбықты-Сай — Тұзбайыр",
                      "en": "Ybykty-Sai — Tuzbair",
                      "zh": "伊贝克提赛 — 图兹拜尔"},
            "km": 0,
            "desc": {"ru": "Каньон Ыбыкты-Сай и белые солончаки Тузбаира.",
                     "kz": "Ыбықты-Сай шатқалы және Тұзбайырдың ақ сорлары.",
                     "en": "The Ybykty-Sai canyon and the white salt flats of Tuzbair.",
                     "zh": "伊贝克提赛峡谷与图兹拜尔的白色盐滩。"},
        },
        {
            "title": {"ru": "Торыш — Тузбаир",
                      "kz": "Торыш — Тұзбайыр",
                      "en": "Torysh — Tuzbair",
                      "zh": "托雷什 — 图兹拜尔"},
            "km": 0,
            "note": {"ru": "При дождливой погоде вниз в Тузбаир не спускаемся.",
                     "kz": "Жаңбырлы ауа райында Тұзбайырға төмен түспейміз.",
                     "en": "In rainy weather we do not descend into Tuzbair.",
                     "zh": "雨天不下到图兹拜尔下部。"},
            "desc": {"ru": "Долина каменных шаров Торыш и солончак Тузбаир.",
                     "kz": "Торыштың тас шарлар алқабы және Тұзбайыр соры.",
                     "en": "The Torysh valley of stone balls and the Tuzbair salt marsh.",
                     "zh": "托雷什石球谷与图兹拜尔盐沼。"},
        },
        {
            "title": {"ru": "Капамсай • Шакпак-Ата • Торыш • Кокала • Шеркала • Айракты",
                      "kz": "Қапамсай • Шақпақ-Ата • Торыш • Көкала • Шерқала • Айрақты",
                      "en": "Kapamsai • Shakpak-Ata • Torysh • Kokala • Sherkala • Airakty",
                      "zh": "卡帕姆赛 • 沙克帕克-阿塔 • 托雷什 • 科卡拉 • 舍尔卡拉 • 艾拉克特"},
            "km": 0,
            "desc": {"ru": "Самый насыщенный однодневный маршрут: каньон, подземная мечеть, "
                           "каменные шары, Шеркала и долина замков Айракты.",
                     "kz": "Ең қанық бір күндік бағыт: шатқал, жерасты мешіті, тас шарлар, "
                           "Шерқала және Айрақтының қамалдар алқабы.",
                     "en": "The fullest one-day route: canyon, underground mosque, stone balls, "
                           "Sherkala and the Airakty Valley of Castles.",
                     "zh": "内容最丰富的一日线路：峡谷、地下清真寺、石球、舍尔卡拉与艾拉克特城堡谷。"},
        },
        {
            "title": {"ru": "Ыбыкты-Сай • Кызылкуп • Бозжыра",
                      "kz": "Ыбықты-Сай • Қызылқұп • Бозжыра",
                      "en": "Ybykty-Sai • Kyzylkup • Bozzhyra",
                      "zh": "伊贝克提赛 • 克孜勒库普 • 博兹日拉"},
            "km": 0,
            "desc": {"ru": "От каньона Ыбыкты-Сай к полосатым холмам Кызылкупа и скалам Бозжыры.",
                     "kz": "Ыбықты-Сай шатқалынан Қызылқұптың жолақты төбелері мен "
                           "Бозжыра жартастарына дейін.",
                     "en": "From the Ybykty-Sai canyon to the striped hills of Kyzylkup "
                           "and the cliffs of Bozzhyra.",
                     "zh": "从伊贝克提赛峡谷到克孜勒库普的条纹丘陵与博兹日拉悬崖。"},
        },
        {
            "title": {"ru": "Кызылкуп • Бокты • Бозжыра",
                      "kz": "Қызылқұп • Боқты • Бозжыра",
                      "en": "Kyzylkup • Bokty • Bozzhyra",
                      "zh": "克孜勒库普 • 博克特 • 博兹日拉"},
            "km": 0,
            "note": {"ru": "При дождливой погоде Бокты не посещаем.",
                     "kz": "Жаңбырлы ауа райында Боқтыға бармаймыз.",
                     "en": "In rainy weather Bokty is not visited.",
                     "zh": "雨天不前往博克特。"},
            "desc": {"ru": "Кызылкуп, полосатая гора Бокты и панорамы Бозжыры.",
                     "kz": "Қызылқұп, жолақты Боқты тауы және Бозжыра панорамалары.",
                     "en": "Kyzylkup, the striped Mount Bokty and the Bozzhyra panoramas.",
                     "zh": "克孜勒库普、条纹状的博克特山与博兹日拉全景。"},
        },
    ],

    # =====================================================
    # 2 КҮН
    # =====================================================
    "day2": [
        {
            "title": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • SHERKALA • AIRAKTY",
            "km": 0,
            "desc": "Karamsai canyon, the Shakpak-Ata underground mosque above the Caspian "
                    "coast, the Torysh stone ball valley, Kokala and Mount Sherkala. "
                    "Overnight at the Airakty Valley of Castles.",
        },
        {
            "title": "BOZZHYRA (2 TOP LOCATIONS) • BOKTY • KYZYLKUP (TIRAMISU)",
            "km": 0,
            "desc": "Two main Bozzhyra viewpoints, then Mount Bokty and the red and white "
                    "layers of Kyzylkup. Return to Aktau in the evening.",
        },
    ],

    # =====================================================
    # 3 КҮН
    # =====================================================
    "day3": [
        {
            "title": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • SHERKALA • AIRAKTY",
            "km": 0,
            "desc": "Karamsai canyon, the Shakpak-Ata underground mosque, the Torysh valley, "
                    "Kokala and Sherkala. Overnight camp at Airakty.",
        },
        {
            "title": "AIRAKTY • BOZZHYRA",
            "km": 0,
            "desc": "A morning hike at Airakty, then Bozzhyra with the Martian panorama and "
                    "Dragon Ridge. Night at camp.",
        },
        {
            "title": "BOZZHYRA PANORAMA • BOKTY • KYZYLKUP • AKTAU",
            "km": 0,
            "desc": "The Bozzhyra viewpoints, Mount Bokty and Kyzylkup, then the return to Aktau.",
        },
    ],

    # =====================================================
    # 4 КҮН
    # =====================================================
    "day4": [
        {
            "title": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • SHERKALA • AIRAKTY",
            "km": 0,
            "desc": "Karamsai canyon and the Shakpak-Ata underground mosque, the Torysh stone "
                    "ball valley, Kokala, Sherkala and Airakty.",
        },
        {
            "title": "AIRAKTY • TUZBAIR • KARAMAN-ATA • YBYKTY-SAI",
            "km": 0,
            "desc": "The Tuzbair salt marsh and its natural arch, the Karaman-Ata necropolis "
                    "and underground mosque, then camp at Ybykty-Sai canyon.",
        },
        {
            "title": "YBYKTY-SAI • BOZZHYRA (UPPER AND LOWER PANORAMAS) • KYZYLKUP",
            "km": 0,
            "desc": "Both the upper and lower Bozzhyra panoramas, finishing at the colourful "
                    "Kyzylkup tract.",
        },
        {
            "title": "KYZYLKUP • BOKTY • TUYESU (SAND DUNES) • AKTAU",
            "km": 0,
            "desc": "Kyzylkup, Mount Bokty and the Tuyesu sand dunes, then back to Aktau.",
        },
    ],

    # =====================================================
    # 5 КҮН
    # =====================================================
    "day5": [
        {
            "title": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • SHERKALA • AIRAKTY",
            "km": 0,
            "desc": "Karamsai canyon, the Shakpak-Ata underground mosque, Torysh, Kokala and "
                    "Sherkala, with dinner and overnight at Airakty.",
        },
        {
            "title": "AIRAKTY • TUZBAYR • YURT CAMP KOGEZ",
            "km": 0,
            "desc": "A morning at Airakty, then the Tuzbayr salt marsh and its natural arch. "
                    "Night at the Kogez yurt camp.",
        },
        {
            "title": "YURT CAMP KOGEZ • KARAMAN-ATA • YBYKTY-SAI • KYZYLKUP",
            "km": 0,
            "desc": "The Karaman-Ata necropolis and underground mosque, Ybykty-Sai canyon and "
                    "the red and white hills of Kyzylkup.",
        },
        {
            "title": "KYZYLKUP • BOKTY • BOZZHYRA (2 TOP PANORAMAS + LOWER LOCATION)",
            "km": 0,
            "desc": "Mount Bokty, then both upper Bozzhyra panoramas and the lower location.",
        },
        {
            "title": "BOZZHYRA • TUYESU (SAND DUNES) • AKTAU",
            "km": 0,
            "desc": "A last morning at Bozzhyra, the Tuyesu sand dunes and the return to Aktau.",
        },
    ],

    # =====================================================
    # 6 КҮН
    # =====================================================
    "day6": [
        {
            "title": "AKTAU • ZHYGYLGAN • KAPAMSAI • SHAKPAK-ATA",
            "km": 0,
            "desc": "The Zhygylgan sinkhole known as the Fallen Land, Kapamsai gorge and the "
                    "Shakpak-Ata underground mosque.",
        },
        {
            "title": "AKESPE • TORYSH • KOKALA • SHERKALA • AIRAKTY",
            "km": 0,
            "desc": "Akespe, the Torysh valley of stone concretions, Kokala and Sherkala, "
                    "finishing at Airakty.",
        },
        {
            "title": "KARATAU BAYKISI • TUZBAYR",
            "km": 0,
            "desc": "The Karatau Baykisi gorge and the white plains of the Tuzbayr salt marsh.",
        },
        {
            "title": "SENEK (SAND DUNES) • BOKTY • KYZYLKUP",
            "km": 0,
            "desc": "The Senek sand dunes, Mount Bokty and the layers of Kyzylkup.",
        },
        {
            "title": "BOZZHYRA: MARS PANORAMA • DRAGON CREST • DRAGON FANGS",
            "km": 0,
            "desc": "A full day in Bozzhyra: the Mars panorama, Dragon Crest and Dragon Fangs.",
        },
        {
            "title": "YBYKTY-SAI • KARAMAN-ATA • AKTAU",
            "km": 0,
            "desc": "Ybykty-Sai canyon and the Karaman-Ata underground mosque, then the return "
                    "journey to Aktau.",
        },
    ],

    # =====================================================
    # 7 КҮН — ең ұзақ экспедиция
    # =====================================================
    # Басқа турлардан айырмашылығы: мәтіні үш тілде жазылған,
    # сондықтан орысша бетте орысша маршрут шығады.
    "day7": [
        {
            "title": {"ru": "АКТАУ • АКЕСПЕ • ТОРЫШ • КОККАЛА • ШЕРКАЛА • АЙРАКТЫ",
                      "kz": "АҚТАУ • АҚЕСПЕ • ТОРЫШ • КӨККАЛА • ШЕРҚАЛА • АЙРАҚТЫ",
                      "en": "AKTAU • AKESPE • TORYSH • KOKALA • SHERKALA • AIRAKTY",
                      "zh": "阿克套 • 阿克斯佩 • 托雷什 • 科卡拉 • 舍尔卡拉 • 艾拉克特"},
            "km": 0,
            "desc": {"ru": "Побережье Акеспе, долина каменных шаров Торыш, урочище "
                           "Коккала и гора Шеркала. Ночёвка в Долине замков Айракты.",
                     "kz": "Ақеспе жағалауы, Торыш шар даласы, Көккала шатқалы және "
                           "Шерқала тауы. Айрақты қамалдар аңғарында түнеу.",
                     "en": "The Akespe coast, the Torysh valley of stone balls, the "
                           "Kokala tract and Mount Sherkala. Night in the Airakty "
                           "Valley of Castles.",
                     "zh": "阿克斯佩海岸、托雷什石球谷、科卡拉与舍尔卡拉山，夜宿艾拉克特城堡谷。"},
        },
        {
            "title": {"ru": "ОНЕРЕ • КАРЫНЖАРЫК",
                      "kz": "ОНЕРЕ • ҚАРЫНЖАРЫҚ",
                      "en": "ONERE • KARYNZHARYK",
                      "zh": "奥内雷 • 卡伦扎雷克"},
            "km": 0,
            "desc": {"ru": "Прогулка среди скальных образований урочища Онере, затем "
                           "впадина Карынжарык — котловина меловых обрывов и цветных "
                           "склонов.",
                     "kz": "Онере шатқалының жартас пішіндері арасында серуен, одан соң "
                           "Қарынжарық ойысы — бор жарлары мен түрлі-түсті беткейлер.",
                     "en": "A walk among the rock formations of the Onere tract, then "
                           "the Karynzharyk depression, a basin of chalk cliffs and "
                           "colourful slopes.",
                     "zh": "漫步奥内雷岩层间，前往卡伦扎雷克洼地——白垩悬崖与彩色坡地。"},
        },
        {
            "title": {"ru": "КАРАТАУ БАЙКИСИ • ТУЗБАИР",
                      "kz": "ҚАРАТАУ БАЙҚИЫСЫ • ТҰЗБАЙЫР",
                      "en": "KARATAU BAYKISI • TUZBAYR",
                      "zh": "卡拉套拜基西 • 图兹拜尔"},
            "km": 0,
            "desc": {"ru": "Ущелье Каратау Байкиси, затем белая равнина солончака "
                           "Тузбаир в обрамлении известняковых обрывов.",
                     "kz": "Қаратау Байқиысы шатқалы, одан соң әктас жарларымен "
                           "көмкерілген Тұзбайыр сорының ақ жазығы.",
                     "en": "The Karatau Baykisi gorge, then the white plain of the "
                           "Tuzbayr salt marsh framed by limestone cliffs.",
                     "zh": "卡拉套拜基西峡谷，以及石灰岩崖环抱的图兹拜尔盐沼白色平原。"},
        },
        {
            "title": {"ru": "БАРХАНЫ СЕНЕК • БОКТЫ • КЫЗЫЛКУП",
                      "kz": "СЕНЕК БАРҚАНДАРЫ • БӨКТІ • ҚЫЗЫЛҚҰП",
                      "en": "SENEK (SAND DUNES) • BOKTY • KYZYLKUP",
                      "zh": "谢涅克沙丘 • 博克特 • 克兹尔库普"},
            "km": 0,
            "desc": {"ru": "Песчаные барханы Сенек, гора Бокты с банкноты в 1000 тенге "
                           "и красно-белые слоистые холмы Кызылкупа.",
                     "kz": "Сенек құм барқандары, 1000 теңгелік банкноттағы Бөкті тауы "
                           "және Қызылқұптың қызыл-ақ қабатты төбелері.",
                     "en": "The Senek sand dunes, Mount Bokty from the 1000 tenge "
                           "banknote, and the red and white layered hills of Kyzylkup.",
                     "zh": "谢涅克沙丘、1000坚戈纸币上的博克特山，以及克兹尔库普的红白层丘。"},
        },
        {
            "title": {"ru": "БОЗЖЫРА: МАРСИАНСКАЯ ПАНОРАМА • ГРЕБЕНЬ ДРАКОНА • КЛЫКИ",
                      "kz": "БОЗЖЫРА: МАРС ПАНОРАМАСЫ • АЙДАҺАР ЖОТАСЫ • АЗУЛАР",
                      "en": "BOZZHYRA: MARS PANORAMA • DRAGON CREST • DRAGON FANGS",
                      "zh": "博兹吉拉：火星全景 • 龙脊 • 龙牙"},
            "km": 0,
            "desc": {"ru": "Целый день в Бозжыре: верхняя, средняя и нижняя панорамы, "
                           "смотровая «Клыки дракона» над стометровыми обрывами.",
                     "kz": "Бозжырада толық күн: жоғарғы, ортаңғы және төменгі "
                           "панорамалар, жүз метрлік жар үстіндегі «Айдаһар азулары».",
                     "en": "A full day in Bozzhyra: the upper, middle and lower "
                           "panoramas and the Dragon Fangs deck above hundred-metre "
                           "cliffs.",
                     "zh": "在博兹吉拉整日游览：上中下三处全景，以及百米悬崖上的龙牙观景台。"},
        },
        {
            "title": {"ru": "КАРАТАУ БАЙКИСИ • ТУЗБАИР (ДРУГОЙ СВЕТ)",
                      "kz": "ҚАРАТАУ БАЙҚИЫСЫ • ТҰЗБАЙЫР (БАСҚА ЖАРЫҚТА)",
                      "en": "KARATAU BAYKISI • TUZBAYR (DIFFERENT LIGHT)",
                      "zh": "卡拉套拜基西 • 图兹拜尔（不同光线）"},
            "km": 0,
            "desc": {"ru": "Возвращаемся к тем же местам при другом свете: больше "
                           "времени на прогулки, каменная арка и белые обрывы.",
                     "kz": "Сол жерлерге басқа жарықта қайта ораламыз: серуенге көбірек "
                           "уақыт, тас доға және ақ жарлар.",
                     "en": "The same places in different light: more time to walk, the "
                           "natural arch and the white cliffs.",
                     "zh": "在不同光线下重访同一地点：更多步行时间、天然石拱与白色悬崖。"},
        },
        {
            "title": {"ru": "ЫБЫКТЫ-САЙ • КАРАМАН-АТА • АКТАУ",
                      "kz": "ЫБЫҚТЫ-САЙ • ҚАРАМАН-АТА • АҚТАУ",
                      "en": "YBYKTY-SAI • KARAMAN-ATA • AKTAU",
                      "zh": "伊贝克提赛 • 卡拉曼阿塔 • 阿克套"},
            "km": 0,
            "desc": {"ru": "Каньон Ыбыкты-Сай, подземная мечеть и некрополь "
                           "Караман-Ата, затем дорога в Актау с прибытием вечером.",
                     "kz": "Ыбықты-Сай шатқалы, Қараман-Ата жерасты мешіті мен кесенесі, "
                           "сосын Ақтауға қайтар жол — кешке жетеміз.",
                     "en": "The Ybykty-Sai canyon, the Karaman-Ata underground mosque "
                           "and necropolis, then the drive back to Aktau, arriving in "
                           "the evening.",
                     "zh": "伊贝克提赛峡谷、卡拉曼阿塔地下清真寺与墓地，傍晚返回阿克套。"},
        },
    ],
}


# Жеті күндіктің маршруты базада емес, осы кестеде тұр. Қалған
# төрт тілін де қосамыз — сонда сегіз тілде де өз тілінде шығады.

ROUTE_FALLBACK_I18N = {

    "day7": [
        {"title": {
            "it": "AKTAU • AKESPE • TORYSH • KOKALA • SHERKALA • AIRAKTY",
            "fr": "AKTAU • AKESPE • TORYSH • KOKALA • SHERKALA • AIRAKTY",
            "pl": "AKTAU • AKESPE • TORYSH • KOKALA • SHERKALA • AIRAKTY",
            "ja": "アクタウ • アケスペ • トルィシュ • ココラ • "
                  "シェルカラ • アイラクティ"},
         "desc": {
            "it": "La costa di Akespe, la valle delle sfere di pietra di "
                  "Torysh, Kokala e il monte Sherkala. Notte nella Valle "
                  "dei Castelli di Airakty.",
            "fr": "La côte d'Akespe, la vallée des boules de pierre de "
                  "Torysh, Kokala et le mont Sherkala. Nuit dans la "
                  "Vallée des Châteaux d'Airakty.",
            "pl": "Wybrzeże Akespe, dolina kamiennych kul Torysh, Kokala "
                  "i góra Sherkala. Nocleg w Dolinie Zamków Airakty.",
            "ja": "アケスペの海岸、石球の谷トルィシュ、ココラと"
                  "シェルカラ山。アイラクティの城の谷で宿泊。"}},

        {"title": {
            "it": "ONERE • KARYNZHARYK",
            "fr": "ONERE • KARYNZHARYK",
            "pl": "ONERE • KARYNZHARYK",
            "ja": "オネレ • カルィンジャルィク"},
         "desc": {
            "it": "Passeggiata tra le formazioni rocciose di Onere, poi la "
                  "depressione di Karynzharyk: falesie di gesso e pendii "
                  "colorati.",
            "fr": "Marche parmi les formations rocheuses d'Onere, puis la "
                  "dépression de Karynzharyk : falaises de craie et pentes "
                  "colorées.",
            "pl": "Spacer wśród formacji skalnych Onere, potem depresja "
                  "Karynzharyk: kredowe urwiska i kolorowe zbocza.",
            "ja": "オネレの岩層を歩き、続いてカルィンジャルィク低地へ。"
                  "白亜の断崖と色とりどりの斜面。"}},

        {"title": {
            "it": "KARATAU BAYKISI • TUZBAYR",
            "fr": "KARATAU BAYKISI • TUZBAYR",
            "pl": "KARATAU BAYKISI • TUZBAYR",
            "ja": "カラタウ・バイキシ • トゥズバイル"},
         "desc": {
            "it": "La gola di Karatau Baykisi, poi la pianura bianca della "
                  "distesa salata di Tuzbayr tra le falesie calcaree.",
            "fr": "Les gorges de Karatau Baykisi, puis la plaine blanche du "
                  "lac salé de Tuzbayr entre les falaises calcaires.",
            "pl": "Wąwóz Karatau Baykisi, potem biała równina solniska "
                  "Tuzbayr w obramowaniu wapiennych urwisk.",
            "ja": "カラタウ・バイキシ渓谷、続いて石灰岩の崖に"
                  "囲まれたトゥズバイル塩湖の白い平原へ。"}},

        {"title": {
            "it": "SENEK (DUNE DI SABBIA) • BOKTY • KYZYLKUP",
            "fr": "SENEK (DUNES DE SABLE) • BOKTY • KYZYLKUP",
            "pl": "SENEK (WYDMY) • BOKTY • KYZYLKUP",
            "ja": "セネク砂丘 • ボクティ • クズルクプ"},
         "desc": {
            "it": "Le dune di Senek, il monte Bokty della banconota da 1000 "
                  "tenge e le colline a strati rossi e bianchi di Kyzylkup.",
            "fr": "Les dunes de Senek, le mont Bokty du billet de 1000 tenge "
                  "et les collines stratifiées rouges et blanches de "
                  "Kyzylkup.",
            "pl": "Wydmy Senek, góra Bokty z banknotu 1000 tenge i "
                  "czerwono-białe warstwowe wzgórza Kyzylkup.",
            "ja": "セネク砂丘、1000テンゲ紙幣のボクティ山、"
                  "赤と白の層が重なるクズルクプ。"}},

        {"title": {
            "it": "BOZZHYRA: PANORAMA MARZIANO • CRESTA DEL DRAGO • "
                  "ZANNE DEL DRAGO",
            "fr": "BOZZHYRA : PANORAMA MARTIEN • CRÊTE DU DRAGON • "
                  "CROCS DU DRAGON",
            "pl": "BOZZHYRA: PANORAMA MARSJAŃSKA • GRZBIET SMOKA • "
                  "KŁY SMOKA",
            "ja": "ボズジラ：火星のパノラマ • 竜の背 • 竜の牙"},
         "desc": {
            "it": "Una giornata intera a Bozzhyra: panorami alto, medio e "
                  "basso e la terrazza sulle Zanne sopra falesie di cento "
                  "metri.",
            "fr": "Une journée entière à Bozzhyra : panoramas haut, médian "
                  "et bas, et le belvédère des Crocs au-dessus de falaises "
                  "de cent mètres.",
            "pl": "Cały dzień w Bozzhyrze: panoramy górna, środkowa i "
                  "dolna oraz taras widokowy na Kły nad stumetrowymi "
                  "urwiskami.",
            "ja": "ボズジラでまる1日。上・中・下のパノラマと、"
                  "100メートルの断崖の上の竜の牙展望台。"}},

        {"title": {
            "it": "KARATAU BAYKISI • TUZBAYR (ALTRA LUCE)",
            "fr": "KARATAU BAYKISI • TUZBAYR (AUTRE LUMIÈRE)",
            "pl": "KARATAU BAYKISI • TUZBAYR (INNE ŚWIATŁO)",
            "ja": "カラタウ・バイキシ • トゥズバイル（異なる光）"},
         "desc": {
            "it": "Torniamo negli stessi luoghi con un'altra luce: più tempo "
                  "per camminare, l'arco di pietra e le falesie bianche.",
            "fr": "Nous revenons aux mêmes endroits sous une autre "
                  "lumière : plus de temps pour marcher, l'arche de pierre "
                  "et les falaises blanches.",
            "pl": "Wracamy w te same miejsca w innym świetle: więcej czasu "
                  "na spacery, kamienny łuk i białe urwiska.",
            "ja": "同じ場所を違う光の下で再訪。歩く時間を多くとり、"
                  "石のアーチと白い断崖をめぐります。"}},

        {"title": {
            "it": "YBYKTY-SAI • KARAMAN-ATA • AKTAU",
            "fr": "YBYKTY-SAI • KARAMAN-ATA • AKTAU",
            "pl": "YBYKTY-SAI • KARAMAN-ATA • AKTAU",
            "ja": "ウビクティ・サイ • カラマン・アタ • アクタウ"},
         "desc": {
            "it": "Il canyon di Ybykty-Sai, la moschea sotterranea e la "
                  "necropoli di Karaman-Ata, poi la strada per Aktau con "
                  "arrivo in serata.",
            "fr": "Le canyon d'Ybykty-Sai, la mosquée souterraine et la "
                  "nécropole de Karaman-Ata, puis la route vers Aktau avec "
                  "arrivée en soirée.",
            "pl": "Kanion Ybykty-Sai, podziemny meczet i nekropolia "
                  "Karaman-Ata, potem droga do Aktau z przyjazdem "
                  "wieczorem.",
            "ja": "ウビクティ・サイ渓谷、カラマン・アタの地下"
                  "モスクと墓地、その後アクタウへ向かい夕方到着。"}},
    ],
}

for _code, _rows in ROUTE_FALLBACK_I18N.items():

    for _item, _extra in zip(ROUTE_FALLBACK.get(_code, []), _rows):

        if isinstance(_item.get("title"), dict):
            _item["title"].update(_extra["title"])

        if isinstance(_item.get("desc"), dict):
            _item["desc"].update(_extra["desc"])


def _route_rows(tour_id):
    """Турдың маршрут жолдары. all_route_rows() шақырылса — базасыз."""

    ready = g.get("_all_routes") if has_request_context() else None

    if ready is not None:
        return ready.get(tour_id, [])

    return once(("routes", tour_id), lambda: (
        TourRoute.query
        .filter_by(tour_id=tour_id)
        .order_by(TourRoute.day_number, TourRoute.sort_order)
        .all()
    ))


def all_route_rows():
    """Бірнеше тур шығатын бетте: бәрін БІР сұраныспен аламыз."""

    ready = {}

    for row in (
        TourRoute.query
        .order_by(TourRoute.day_number, TourRoute.sort_order)
        .all()
    ):
        ready.setdefault(row.tour_id, []).append(row)

    g._all_routes = ready


def routes_for(tour):
    """
    Турдың маршруттарын қайтарады.

    1) Алдымен дерекқордан (TourRoute) — админкадан өңделетін маршруттар
    2) Базада жоқ болса — ROUTE_FALLBACK ішіндегі дайын маршруттар

    Сондықтан әр турдың ӨЗ маршруты болады, база бос болса да.
    """
    if tour is None:
        return []

    rows = _route_rows(tour.id)

    items = []

    # Беттің тілі. Сол тілде жазылған болса — соны аламыз,
    # жазылмаған болса ағылшынына құламыз.
    suffix = "" if current_language() == "en" \
        else "_" + current_language()

    for index, row in enumerate(rows, start=1):

        title = _pick(
            row,
            ["title" + suffix, "title", "name", "route", "header"]
        )
        desc = _pick(
            row,
            ["description" + suffix, "description",
             "text", "details", "content"]
        )
        flags = route_flags(title, desc)

        items.append({
            "key": "route-{}".format(row.id),
            "n": getattr(row, "day_number", None) or index,
            "title": title,
            "note": _pick(row, ["note", "subtitle", "summary", "short_text"]),
            "desc": desc,
            "image": (
                static_url(_pick(row, ["image", "photo", "cover", "picture"]))
                or find_route_image(duration_days(getattr(tour, "duration", "")), index)
            ),
            "km": _int(_pick(row, ["km", "distance", "distance_km", "length"], 0)),
            "price": price_number(getattr(row, "price", "")),
            "rain": flags["rain"],
            "dress_code": flags["dress_code"],
        })

    if items:
        return items

    # --- дерекқорда маршрут жоқ: дайын деректер ---

    days = duration_days(getattr(tour, "duration", ""))

    for index, item in enumerate(ROUTE_FALLBACK.get("day{}".format(days), []), start=1):

        flags = route_flags(item["title"], item.get("desc", ""))

        items.append({
            "key": "route-d{}-{}".format(days, index),
            "n": index,
            "title": item["title"],
            "note": item.get("note", ""),
            "desc": item.get("desc", ""),
            "image": static_url(item.get("image", "")) or find_route_image(days, index),
            "km": item.get("km", 0),
            "price": price_number(item.get("price", 0)),
            "rain": flags["rain"],
            "dress_code": flags["dress_code"],
        })

    return items


def route_options(tour):
    """
    Бір күндік турда клиент 5 бағыттың БІРЕУІН таңдайды.
    Көп күндік турда бұл тізім бос — онда бәрі бірдей жүреді.
    """
    if duration_days(getattr(tour, "duration", "")) != 1:
        return []
    return routes_for(tour)


def has_route_choice(tour):
    return bool(route_options(tour))


def route_meta(tour):
    """
    Маршруттар "күн" бе, әлде бір күндік турдың "бағыттары" ма,
    жалпы шақырым қанша, ескерту керек пе — бәрі бір жерде.
    """
    items = routes_for(tour)
    days = duration_days(getattr(tour, "duration", ""))

    return {
        "unit": "day" if days > 1 else "route",
        "days": days,
        "total_km": sum(item["km"] for item in items),
        "has_rain": any(item["rain"] for item in items),
        "has_dress_code": any(item["dress_code"] for item in items),
    }
# =========================================================
# LANGUAGE
# =========================================================
# Бұрын тіл тек cookie-де (session) тұратын: сегіз тілдің
# бәрі БІР мекенжайда — mangystautour.kz/ — көрсетілетін.
# Google cookie сақтамайды, сондықтан ол тек бір нұсқаны
# (ағылшынын) көріп, орысша мен қазақша беттерді мүлде
# индекстемейтін. Енді әр тілдің өз мекенжайы бар:
#   /ru/, /ru/tour/3, /en/, /kz/ ...
# Префикссіз ескі жолдар тіл нұсқасына бұрады.


def current_language():
    """Осы сұраныстағы тіл: мекенжай басым, одан соң cookie."""

    lang = getattr(g, "page_language", None)

    if lang in LANGUAGE_CODES:
        return lang

    lang = session.get("language", DEFAULT_LANGUAGE)

    if lang not in LANGUAGE_CODES:
        lang = DEFAULT_LANGUAGE

    return lang


def browser_language():
    """Браузер сұрайтын тіл (Accept-Language), табылмаса None."""

    try:
        header = request.headers.get("Accept-Language") or ""
    except RuntimeError:
        return None

    for chunk in header.split(","):
        code = chunk.split(";")[0].strip().lower()

        if not code:
            continue

        # "ru-RU" → "ru", "kk" → "kz", "zh-CN" → "zh"
        short = code.split("-")[0]

        if short == "kk":
            short = "kz"

        if short in INDEXED_LANGUAGES:
            return short

    return None


def pick_language():
    """Префикссіз мекенжайдан қай тілге бұрамыз."""

    lang = session.get("language")

    if lang in LANGUAGE_CODES:
        return lang

    return browser_language() or DEFAULT_LANGUAGE


def localized_endpoint(endpoint=None):
    """Бұл беттің тіл мекенжайы бар ма?"""

    if endpoint is None:
        endpoint = request.endpoint

    if not endpoint:
        return False

    try:
        return current_app.url_map.is_endpoint_expecting(
            endpoint, "language"
        )
    except Exception:
        return False


@site_bp.url_value_preprocessor
def _pull_language(endpoint, values):
    """Мекенжайдағы тілді алып, сұранысқа жазады."""

    if not values:
        return

    lang = values.pop("language", None)

    if lang in LANGUAGE_CODES:
        g.page_language = lang

        if session.get("language") != lang:
            session["language"] = lang
            session.permanent = True


@site_bp.url_defaults
def _add_language(endpoint, values):
    """
    url_for() шақырылғанда тілді өзі қосады. Сондықтан
    шаблондардағы бар сілтемелерді қолмен өзгертудің қажеті жоқ:
    url_for('site.tour_detail', id=3) → /ru/tour/3
    """

    if "language" in values:
        return

    if not localized_endpoint(endpoint):
        return

    values["language"] = current_language()


def language_redirect():
    """
    Префикссіз мекенжай (/, /tour/3) → тіл нұсқасына 302.
    Тіл мекенжайы болса None қайтарады.
    """

    if getattr(g, "page_language", None) in LANGUAGE_CODES:
        return None

    target = url_for(
        request.endpoint,
        language=pick_language(),
        **(request.view_args or {})
    )

    query = request.query_string.decode("utf-8", "ignore")

    if query:
        target += "?" + query

    return redirect(target, code=302)


def swap_language_prefix(path, lang):
    """/ru/tour/3 + en → /en/tour/3. Префикс жоқ болса сол күйі."""

    path = path or "/"

    parts = path.split("/")

    # parts[0] — бос (жол "/" таңбасынан басталады)
    if len(parts) > 1 and parts[1] in LANGUAGE_CODES:
        parts[1] = lang
        return "/".join(parts)

    return path


def lang_url(code):
    """Осы беттің басқа тілдегі мекенжайы — тіл ауыстырғыш үшін."""

    if code not in LANGUAGE_CODES:
        code = DEFAULT_LANGUAGE

    if localized_endpoint():
        try:
            return url_for(
                request.endpoint,
                language=code,
                **(request.view_args or {})
            )
        except Exception:
            pass

    # Тіл мекенжайы жоқ бет (брондау, мәртебе) — ескі жол
    return url_for("site.set_language", lang=code, next=request.path)


def seo_alternates():
    """
    Google-ге: осы беттің басқа тілдегі нұсқалары.
    Тек шын аударылған тілдер кіреді.
    """

    if not localized_endpoint():
        return []

    base = site_base()
    view_args = request.view_args or {}

    items = []

    for code in INDEXED_LANGUAGES:
        try:
            path = url_for(
                request.endpoint, language=code, **view_args
            )
        except Exception:
            continue

        items.append({
            "hreflang": html_lang(code),
            "url": base + path,
        })

    # x-default — тілі сәйкеспеген қолданушыға көрсетілетін нұсқа
    try:
        items.append({
            "hreflang": "x-default",
            "url": base + url_for(
                request.endpoint,
                language=DEFAULT_LANGUAGE,
                **view_args
            ),
        })
    except Exception:
        pass

    return items


# =========================================================
# ТУРДЫҢ ӘР ТІЛДЕГІ МӘТІНІ
# =========================================================
# Админкада әр турға қазақша / орысша / ағылшынша / қытайша
# мәтін жазылады. Жазылмаса — төмендегі ереже бойынша құлайды.

def tour_description(tour, language=None):
    """
    Турдың осы тілдегі қысқа сипаттамасы (meta description).

    Бос болса, аударылған жалпы мәтінге құлайды — ағылшынға
    ЕМЕС: орысша бетте ағылшынша сипаттама тұрғаны Google
    нәтижесінде де, адамның көзіне де нашар.
    """

    if language is None:
        language = current_language()

    if language not in LANGUAGE_CODES:
        language = DEFAULT_LANGUAGE

    column = "description" if language == "en" \
        else "description_" + language

    value = (getattr(tour, column, "") or "").strip()

    if value:
        return value

    # IT / FR / PL / JA — мәтін өрісі жоқ, ағылшыны жарайды
    if language not in INDEXED_LANGUAGES:
        value = (getattr(tour, "description", "") or "").strip()

        if value:
            return value

    return Tr(language).get("seo_tour_desc", "")


def render_tour_text(value):
    """
    Админкадан келген мәтінді HTML-ге айналдырады.

    Қолдайтыны төртеу ғана — артығы керек емес:
        ## Тақырып      → бөлім тақырыбы
        ### Тақырып     → ішкі тақырып (мысалы «1-күн»)
        - тармақ        → тізім
        бос жол         → жаңа абзац

    Мәтін алдымен ЭКРАНДАЛАДЫ, сондықтан админкадан HTML
    енгізу мүмкін емес.

    «## Тақырып» бөлімдері екеуден көп болса, олар ЖИНАҚТАЛҒАН
    блокқа айналады: бірінші бөлім ашық, қалғаны басқанда
    ашылады. 600 сөз бірден төгіліп тұрмайды, бірақ мәтіннің
    бәрі беттің кодында қалады — Google оны толық оқиды.
    """

    text = (value or "").replace("\r\n", "\n").replace("\r", "\n").strip()

    if not text:
        return Markup("")

    # Бірінші «##» дейінгі бөлік — кіріспе, ол әрқашан көрінеді
    intro = []

    # [(тақырып, [html бөліктері]), ...]
    sections = []

    bullets = []

    def target():
        return sections[-1][1] if sections else intro

    def flush_bullets():
        if bullets:
            target().append("<ul>{}</ul>".format(
                "".join("<li>{}</li>".format(x) for x in bullets)
            ))
            del bullets[:]

    for block in text.split("\n\n"):

        block = block.strip()

        if not block:
            continue

        for line in block.split("\n"):

            line = line.strip()

            if not line:
                continue

            if line.startswith("### "):
                flush_bullets()
                target().append(
                    "<h5>{}</h5>".format(str(escape(line[4:].strip())))
                )

            elif line.startswith("## "):
                flush_bullets()
                sections.append((str(escape(line[3:].strip())), []))

            elif line.startswith("- "):
                bullets.append(str(escape(line[2:].strip())))

            else:
                flush_bullets()
                target().append("<p>{}</p>".format(str(escape(line))))

        flush_bullets()

    out = list(intro)

    # Бөлім біреу ғана болса, жинақтаудың мәні жоқ
    if len(sections) < 2:

        for head, blocks in sections:
            out.append("<h4>{}</h4>".format(head))
            out.extend(blocks)

        return Markup("".join(out))

    for index, (head, blocks) in enumerate(sections):
        out.append(
            '<details class="tour-sec"{open}>'
            '<summary><span>{head}</span></summary>'
            '<div class="tour-sec-body">{body}</div>'
            '</details>'.format(
                open=" open" if index == 0 else "",
                head=head,
                body="".join(blocks),
            )
        )

    return Markup("".join(out))


def tour_body(tour, language=None):
    """
    Турдың толық мәтіні — бет соңындағы бөлім.

    Жазылмаған тілде ештеңе көрсетпейміз: жарты беті
    ағылшынша тұрғаннан гөрі, мүлде болмағаны дұрыс.
    """

    if language is None:
        language = current_language()

    if language not in LANGUAGE_CODES:
        language = DEFAULT_LANGUAGE

    if language in INDEXED_LANGUAGES:
        return (getattr(tour, "body_" + language, "") or "").strip()

    return (getattr(tour, "body_en", "") or "").strip()


@site_bp.get("/language/<lang>")
def set_language(lang):
    """
    Ескі сілтемелер үшін қалды. Тіл ауыстырғыш енді тікелей
    /ru/..., /en/... мекенжайларына сілтейді.
    """

    if lang in LANGUAGE_CODES:
        session["language"] = lang
        session.permanent = True

    target = safe_next(request.args.get("next"))

    return redirect(swap_language_prefix(target, lang))


# =========================================================
# TOUR DURATION TRANSLATION
# =========================================================

def translate_duration(duration, language):
    """
    Алдымен қолмен жазылған сөздіктен іздейді.
    Табылмаса — саннан автоматты құрайды ("4 days" -> "4 күн / 3 түн").
    Бұрын табылмаған мән сол күйі шығатын.
    """
    duration = (duration or "").strip()

    translations = {
        "kz": {
            "5/4 ночь": "5 күн / 4 түн",
            "4/3 ночь": "4 күн / 3 түн",
            "3/2 ночь": "3 күн / 2 түн",
            "2/1 ночь": "2 күн / 1 түн",
            "1 день": "1 күн",
            "1/0 ночь": "1 күн",
            "1 DAY": "1 күн",
            "1 day": "1 күн",
            "1 DAY / 0 NIGHT": "1 күн",
            "1 day / 0 night": "1 күн",
        },

        "ru": {
            "5/4 ночь": "5/4 ночь",
            "4/3 ночь": "4/3 ночь",
            "3/2 ночь": "3/2 ночь",
            "2/1 ночь": "2/1 ночь",
            "1 день": "1 день",
            "1/0 ночь": "1 день",
            "1 DAY": "1 день",
            "1 day": "1 день",
            "1 DAY / 0 NIGHT": "1 день",
            "1 day / 0 night": "1 день",
        },

        "en": {
            "5/4 ночь": "5 days / 4 nights",
            "4/3 ночь": "4 days / 3 nights",
            "3/2 ночь": "3 days / 2 nights",
            "2/1 ночь": "2 days / 1 night",
            "1 день": "1 day",
            "1/0 ночь": "1 day",
            "1 DAY": "1 day",
            "1 day": "1 day",
            "1 DAY / 0 NIGHT": "1 day",
            "1 day / 0 night": "1 day",
        },

        "zh": {
            "5/4 ночь": "5天4晚",
            "4/3 ночь": "4天3晚",
            "3/2 ночь": "3天2晚",
            "2/1 ночь": "2天1晚",
            "1 день": "1天",
            "1/0 ночь": "1天",
            "1 DAY": "1天",
            "1 day": "1天",
            "1 DAY / 0 NIGHT": "1天",
            "1 day / 0 night": "1天",
        },
    }

    table = translations.get(language, translations["kz"])

    if duration in table:
        return table[duration]

    # --- сөздікте жоқ болса, саннан құраймыз ---

    days = duration_days(duration)

    if not days:
        return duration

    nights = max(days - 1, 0)

    if language == "zh":
        return "{}天{}晚".format(days, nights) if nights else "{}天".format(days)

    if language == "ja":
        return "{}日間{}泊".format(days, nights) if nights else "{}日間".format(days)

    if language == "kz":
        return "{} күн / {} түн".format(days, nights) if nights else "{} күн".format(days)

    if language == "ru":
        day_word = "дня" if 2 <= days <= 4 else "дней"
        night_word = "ночь" if nights == 1 else "ночи" if 2 <= nights <= 4 else "ночей"
        return "{} {} / {} {}".format(days, day_word, nights, night_word) if nights \
            else "{} {}".format(days, day_word)

    day_word = "days" if days > 1 else "day"
    night_word = "nights" if nights > 1 else "night"

    return "{} {} / {} {}".format(days, day_word, nights, night_word) if nights \
        else "{} {}".format(days, day_word)

# =========================================================
# ҚОСЫМША АДАМ (топ 3 адамнан аспайды)
# =========================================================
# Бір топта / бір көлікте ең көбі 3 қонақ.
# 4-ші адамнан бастап әр адам үшін турдың ұзақтығына
# қарай қосымша ақы алынады.

MAX_PER_GROUP = 3

MAX_GUESTS = 6

MAX_GROUPS = 4          # ең көбі 4 көлік = 12 қонақ          # 3 негізгі + 3 қосымша

EXTRA_PERSON_PRICES = {
    1: 25000,
    2: 50000,
    3: 85000,
    4: 115000,
    5: 145000,
    6: 175000,
}


def extra_person_price(days):
    """Турдың ұзақтығына сай бір қосымша адамның бағасы."""
    days = int(days or 0)

    if days in EXTRA_PERSON_PRICES:
        return EXTRA_PERSON_PRICES[days]

    if days > 6:
        # 6 күннен ұзақ болса, соңғы қадаммен (30 000/күн) жалғастырамыз
        return EXTRA_PERSON_PRICES[6] + (days - 6) * 30000

    return 0


def extra_guests_count(guests):
    """3 адамнан асқан қонақ саны."""
    try:
        guests = int(guests or 0)
    except (TypeError, ValueError):
        return 0
    return max(guests - MAX_PER_GROUP, 0)


def groups_count(guests):
    """Қанша топ / көлік керек."""
    try:
        guests = int(guests or 1)
    except (TypeError, ValueError):
        guests = 1
    return max(1, -(-guests // MAX_PER_GROUP))      # жоғары дөңгелектеу


# =========================================================
# ҚОСЫМША ҚЫЗМЕТТЕР
# =========================================================
# per_day=True  -> баға әр күнге көбейтіледі
# per_day=False -> бір реттік төлем

SERVICES = [
    {
        "code": "starlink",
        "price": 15000,
        "per_day": True,
        "included_in": ["deluxe"],
        "name": {"kz": "Starlink интернет", "ru": "Интернет Starlink",
                 "en": "Starlink internet", "zh": "星链网络"},
    },
    {
        "code": "guide_lang",
        "price": 30000,
        "per_day": True,
        "included_in": ["deluxe"],
        "name": {"kz": "Ағылшын / қытай тілді гид",
                 "ru": "Англо- или китайскоговорящий гид",
                 "en": "English or Chinese speaking guide",
                 "zh": "英语或中文向导"},
    },
    {
        "code": "drone",
        "price": 30000,
        "per_day": True,
        "included_in": ["plus", "deluxe"],
        "name": {"kz": "Дронмен түсірілім", "ru": "Съёмка с дрона",
                 "en": "Drone filming", "zh": "无人机拍摄"},
    },
    {
        "code": "shower",
        "price": 20000,
        "per_day": True,
        "included_in": ["deluxe"],
        "name": {"kz": "Душ", "ru": "Душ", "en": "Shower", "zh": "淋浴"},
    },
    {
        "code": "toilet",
        "price": 10000,
        "per_day": True,
        "included_in": ["plus", "deluxe"],
        "name": {"kz": "Дала дәретханасы", "ru": "Полевой туалет",
                 "en": "Portable toilet", "zh": "移动厕所"},
    },
    {
        "code": "generator",
        "price": 15000,
        "per_day": True,
        "included_in": ["deluxe"],
        "name": {"kz": "Генератор (құрылғы зарядтау)",
                 "ru": "Генератор для зарядки устройств",
                 "en": "Camp generator for charging devices",
                 "zh": "营地发电机（设备充电）"},
    },
    {
        "code": "transfer",
        "price": 10000,
        "per_day": False,
        "included_in": ["plus", "deluxe"],
        "name": {"kz": "Әуежайдан трансфер", "ru": "Трансфер из аэропорта",
                 "en": "Airport transfer", "zh": "机场接送"},
    },
]

SERVICE_CODES = [x["code"] for x in SERVICES]


def get_service(code):
    for service in SERVICES:
        if service["code"] == code:
            return service
    return None


def service_price(service, days):
    """Қызметтің жалпы бағасы (күндік болса — күнге көбейтіледі)."""
    days = max(int(days or 1), 1)
    return service["price"] * days if service["per_day"] else service["price"]


def is_included(service, package_code):
    """Қызмет таңдалған пакетте бар ма?"""
    return package_code in (service.get("included_in") or [])


def services_for(package_code=None):
    """
    Шаблонға арналған тізім. Пакетте бар қызмет
    "included" деген белгімен келеді — екі рет төленбейді.
    """
    return [
        dict(service, included=is_included(service, package_code))
        for service in SERVICES
    ]


def services_total(codes, days, package_code=None):
    total = 0
    for code in codes or []:
        service = get_service(code)
        if service and not is_included(service, package_code):
            total += service_price(service, days)
    return total


# =========================================================
# ТУР БАҒАСЫНА НЕ КІРЕДІ
# =========================================================
# Мәтіндер TRANSLATIONS ішінде төрт тілде дайын тұр,
# мұнда тек ретін және қай турға жарайтынын анықтаймыз.

INCLUDED_ALWAYS = [
    "include_transfer",            # 4×4 трансфер
    "include_experienced_guide",   # тәжірибелі гид
    "include_entrance",            # кіру билеттері
    "include_snacks",              # тіскебасар мен сусын
    "include_water",               # ауыз су
]

INCLUDED_OVERNIGHT = [
    "include_tents",               # шатырлар
    "include_sleeping",            # ұйықтайтын қап, төсеніш
    "include_lighting",            # лагерь жарығы
    "include_camping",             # кемпинг жабдығы
    "include_refrigerator",        # тоңазытқыш
]


def included_keys(tour):
    """
    Бір күндік турда шатыр мен ұйықтайтын қап болмайды,
    сондықтан оларды тек түнейтін турларда көрсетеміз.
    """
    keys = list(INCLUDED_ALWAYS)

    if duration_days(getattr(tour, "duration", "")) > 1:
        keys += INCLUDED_OVERNIGHT

    return keys


# =========================================================
# КАРТА НҮКТЕЛЕРІ
# =========================================================
# Координаттар index.html ішінен осында көшірілді.
# aliases — маршрут атауынан осы жерді табу үшін: маршрутта
# "Шеркала" деп жазылса да, "Sherkala" деп жазылса да табылады.
#
# Жаңа нүкте қосу: атауын, координатын және барлық жазылу
# нұсқасын aliases-ке қосасың — картада өзі шығады.

MAP_POINTS = [
    {
        "key": "aktau", "name": "AKTAU", "lat": 43.6353, "lng": 51.1682,
        "aliases": ["aktau", "ақтау", "актау"],
        "text": {"kz": "Саяхаттың бастау нүктесі.", "ru": "Отправная точка путешествия.",
                 "en": "Starting point of the journey.", "zh": "旅程的起点。"},
    },
    {
        "key": "karamsai", "name": "KARAMSAI", "lat": 44.409437, "lng": 51.078703,
        "aliases": ["karamsai", "kapamsai", "қарамсай", "карамсай", "капамсай"],
        "text": {"kz": "Қарамсай шатқалы.", "ru": "Каньон Карамсай.",
                 "en": "Karamsai canyon.", "zh": "卡拉姆赛峡谷。"},
    },
    {
        "key": "shakpak", "name": "SHAKPAK-ATA", "lat": 44.433512, "lng": 51.139109,
        "aliases": ["shakpak", "шақпақ", "шакпак", "沙克帕克"],
        "text": {"kz": "Шақпақ-Ата жерасты мешіті.", "ru": "Подземная мечеть Шакпак-Ата.",
                 "en": "Shakpak-Ata underground mosque.", "zh": "沙克帕克-阿塔地下清真寺。"},
    },
    {
        "key": "torysh", "name": "TORYSH", "lat": 44.361259, "lng": 51.561843,
        "aliases": ["torysh", "торыш", "托雷什"],
        "text": {"kz": "Құпия тас шарлар алқабы.", "ru": "Долина загадочных каменных шаров.",
                 "en": "Valley of mysterious stone balls.", "zh": "神秘石球谷。"},
    },
    {
        "key": "kokala", "name": "KOKALA", "lat": 44.247312, "lng": 51.885687,
        "aliases": ["kokala", "көкала", "кокала", "科卡拉"],
        "text": {"kz": "Түрлі-түсті геологиялық құрылымдар.",
                 "ru": "Разноцветные геологические образования.",
                 "en": "Colourful geological formations.", "zh": "五彩缤纷的地质构造。"},
    },
    {
        "key": "sherkala", "name": "SHERKALA", "lat": 44.257088, "lng": 52.005609,
        "aliases": ["sherkala", "шерқала", "шеркала", "舍尔卡拉", "谢尔卡拉"],
        "text": {"kz": "Әйгілі Шеркала тауы.", "ru": "Знаменитая гора Шеркала.",
                 "en": "The famous Mount Sherkala.", "zh": "著名的谢尔卡拉山。"},
    },
    {
        "key": "airakty", "name": "AIRAKTY", "lat": 44.240437, "lng": 52.083562,
        "aliases": ["airakty", "ayrakty", "айрақты", "айракты", "艾拉克特"],
        "text": {"kz": "Айракты — Қамалдар алқабы.", "ru": "Айракты — Долина замков.",
                 "en": "Airakty — Valley of Castles.", "zh": "艾拉克特——城堡谷。"},
    },
    {
        "key": "bozzhyra", "name": "BOZZHYRA", "lat": 43.399588, "lng": 54.096484,
        "aliases": ["bozzhyra", "bozjyra", "бозжыра", "бозжира", "博兹日拉"],
        "text": {"kz": "Маңғыстаудың ең әйгілі ландшафттарының бірі.",
                 "ru": "Один из самых знаковых пейзажей Мангистау.",
                 "en": "One of the most iconic landscapes of Mangystau.",
                 "zh": "曼吉斯套最具标志性的景观之一。"},
    },
    {
        "key": "bokty", "name": "BOKTY", "lat": 43.422987, "lng": 53.799391,
        "aliases": ["bokty", "боқты", "бокты", "博克特"],
        "text": {"kz": "Бөкті тауы.", "ru": "Гора Бокты.",
                 "en": "Mount Bokty.", "zh": "博克特山。"},
    },
    {
        "key": "karynzharyk", "name": "KARYNZHARYK",
        "lat": 42.466228, "lng": 53.778622,
        "aliases": ["karynzharyk", "karynjaryk", "karyn-zharyk", "karynzharyq",
                    "қарынжарық", "карынжарык", "карынжарык ойысы", "卡伦扎雷克"],
        "text": {"kz": "Қарынжарық ойысы — тұзды жазықтан көтерілген жалғыз таулар.",
                 "ru": "Впадина Карынжарык — одинокие горы посреди солончака.",
                 "en": "The Karynzharyk depression — lone mountains rising from a salt flat.",
                 "zh": "卡伦扎雷克洼地——盐滩上孤立的山峰。"},
    },
    {
        "key": "onere", "name": "ONERE",
        "lat": 42.608353, "lng": 54.153102,
        "aliases": ["onere", "önere", "өнере", "онере", "奥内雷"],
        "text": {"kz": "Өнере — Үстірт жотасының оңтүстігіндегі шолу нүктесі.",
                 "ru": "Онере — смотровая точка на юге плато Устюрт.",
                 "en": "Onere — a viewpoint in the south of the Ustyurt plateau.",
                 "zh": "奥内雷——乌斯秋尔特高原南部的观景点。"},
    },
    {
        "key": "karaman-ata", "name": "KARAMAN-ATA", "lat": 43.899917, "lng": 51.872307,
        "aliases": ["karaman", "қараман", "караман"],
        "text": {"kz": "Қараман-Ата жерасты мешіті мен некрополі.",
                 "ru": "Подземная мечеть и некрополь Караман-Ата.",
                 "en": "Karaman-Ata underground mosque and necropolis.",
                 "zh": "卡拉曼-阿塔地下清真寺与墓地。"},
    },
    {
        "key": "kyzylkup", "name": "KYZYLKUP · TIRAMISU", "lat": 43.474438, "lng": 53.809484,
        "aliases": ["kyzylkup", "kyzykup", "қызылқұп", "кызылкуп", "克孜勒库普"],
        "text": {"kz": "Қызылкүп — Маңғыстау тирамисуы.",
                 "ru": "Кызылкуп — мангистауский тирамису.",
                 "en": "Kyzylkup — the Mangystau Tiramisu.", "zh": "克孜勒库普——曼吉斯套提拉米苏。"},
    },
    {
        "key": "tuzbair", "name": "TUZBAIR", "lat": 44.047306, "lng": 53.225649,
        "aliases": ["tuzbair", "tuzbayr", "тұзбайыр", "тузбаир", "тузбайыр", "图兹拜尔"],
        "text": {"kz": "Тұзбайыр соры — ақ тұзды жазық пен әктас жартастар.",
                 "ru": "Солончак Тузбаир — белая равнина и меловые обрывы.",
                 "en": "Tuzbair salt marsh — white plains framed by limestone cliffs.",
                 "zh": "图兹拜尔盐沼——白色平原与石灰岩峭壁。"},
    },
    {
        "key": "ybykty-sai", "name": "YBYKTY-SAI", "lat": 43.934192, "lng": 51.724347,
        "aliases": ["ybykty", "ыбықты", "ыбыкты", "伊贝克提"],
        "text": {"kz": "Ыбықты-Сай шатқалы.",
                 "ru": "Каньон Ыбыкты-Сай.",
                 "en": "Ybykty-Sai canyon.",
                 "zh": "伊贝克提赛峡谷。"},
    },
    {
        "key": "akespe", "name": "AKESPE", "lat": 44.413904, "lng": 51.604118,
        "aliases": ["akespe", "ақеспе", "акеспе"],
        "text": {"kz": "Ақеспе — ақ бор жартастардың етегіндегі ауыл.",
                 "ru": "Акеспе — село у подножия белых меловых скал.",
                 "en": "Akespe — a village at the foot of white chalk cliffs.",
                 "zh": "阿克斯佩——白垩峭壁脚下的村庄。"},
    },
    {
        "key": "zhygylgan", "name": "ZHYGYLGAN", "lat": 44.6175, "lng": 50.825,
        "aliases": ["zhygylgan", "zhygylghan", "jygylgan", "жығылған",
                    "жыгылган", "жигалган", "жыгалган"],
        "text": {"kz": "Жығылған — теңізге құлаған жер, «Құлаған әлем».",
                 "ru": "Жыгылган — «Упавшая земля», обрыв у самого Каспия.",
                 "en": "Zhygylgan — the Fallen World, a collapsed cliff by the Caspian.",
                 "zh": "日格尔甘——“坠落之地”，里海边的塌陷崖壁。"},
    },
    {
        "key": "tuyesu", "name": "TUYESU DUNES", "lat": 43.372265, "lng": 53.391020,
        "aliases": ["tuyesu", "tuesu", "түйесу", "туесу", "тюесу"],
        "text": {"kz": "Түйесу құм төбелері.",
                 "ru": "Песчаные дюны Туйесу.",
                 "en": "Tuyesu sand dunes.",
                 "zh": "图耶苏沙丘。"},
    },
]


def points_for_tour(tour):
    """
    Турдың маршруттарынан картадағы нүктелерді табады.
    Реті сақталады: 1-күннен соңғы күнге дейін.
    """
    order = []

    for route in routes_for(tour):
        title = " ".join([
            str(localize(route.get("title"), "en")),
            str(route.get("title")),
        ]).lower()

        for point in MAP_POINTS:
            if point["key"] in order:
                continue
            for alias in point["aliases"]:
                if alias in title:
                    order.append(point["key"])
                    break

    return order


def find_point_image(point):
    """
    Нүктенің суреті. Екі жолы бар:
      1) MAP_POINTS ішінде "image" жазылса — сол
      2) Жазылмаса, static/map/<key>.jpg файлын іздейді

    Мысалы: static/map/bozzhyra.jpg  ->  BOZZHYRA нүктесінің суреті.
    .jpg, .jpeg, .png, .webp — бәрі жарайды. Файл жоқ болса,
    popup суретсіз шығады, қате болмайды.
    """
    if point.get("image"):
        return media_url(point["image"])

    try:
        folder = os.path.join(current_app.static_folder, "map")
    except RuntimeError:
        return ""

    if not os.path.isdir(folder):
        return ""

    for ext in IMAGE_EXTENSIONS:
        name = point["key"] + ext
        if os.path.exists(os.path.join(folder, name)):
            return url_for("static", filename="map/" + name)

    return ""


def map_data(tours, language):
    """Картаға арналған барлық дерек: нүктелер және тур бойынша сүзгі."""
    points = [
        {
            "key": p["key"],
            "name": p["name"],
            "lat": p["lat"],
            "lng": p["lng"],
            "text": localize(p["text"], language),
            "image": find_point_image(p),
        }
        for p in MAP_POINTS
    ]

    tour_list = []

    for tour in tours:
        keys = points_for_tour(tour)
        if keys:
            tour_list.append({
                "id": tour.id,
                "title": getattr(tour, "title", ""),
                "days": duration_days(getattr(tour, "duration", "")),
                "points": keys,
            })

    return {"points": points, "tours": tour_list}


# =========================================================
# ГАЛЕРЕЯ
# =========================================================
# static/gallery/ қалтасындағы суреттерді өзі тауып алады.
# Қанша файл тастасаң, сонша көрінеді — кодқа тиюдің қажеті жоқ.
#
# Реті: файл аты бойынша. Белгілі бір ретпен тұрғанын қаласаң,
# файлдарды 01-bozzhyra.jpg, 02-sherkala.jpg деп ата.

# =========================================================
# ГАЛЕРЕЯ: ҮШ БӨЛЕК БЛОК
# =========================================================
# Әр блоктың өз қалтасы бар, суреттер бір-біріне араласпайды:
#
#     static/gallery/1/   — сол жақтағы үлкен блок
#     static/gallery/2/   — оң жақ, үстіңгі
#     static/gallery/3/   — оң жақ, астыңғы
#
# Қалталар бос болса, бұрынғыдай static/gallery/ ішіндегі
# барлық сурет үш блокқа бөлініп көрсетіледі.

GALLERY_SLOTS = 3


def _slot_folder(slot):
    return os.path.join(current_app.static_folder, "gallery", str(slot))


def slot_images(slot):
    """Бір блоктың суреттері, файл аты бойынша реттелген."""
    try:
        folder = _slot_folder(slot)
    except RuntimeError:
        return []

    if not os.path.isdir(folder):
        return []

    names = sorted(
        name for name in os.listdir(folder)
        if name.lower().endswith(IMAGE_EXTENSIONS)
    )

    return [
        {
            "name": name,
            "url": url_for("static", filename="gallery/{}/{}".format(slot, name)),
            "label": "Mangystau",
        }
        for name in names
    ]


def db_slot_images(slot):
    """Базадағы (Cloudinary) суреттер — бір блок."""
    if GalleryImage is None:
        return []

    try:
        rows = (
            GalleryImage.query
            .filter_by(slot=slot)
            .order_by(GalleryImage.sort_order, GalleryImage.id)
            .all()
        )
    except Exception:
        _db_rollback()
        return []

    return [
        {
            "id": r.id,
            "name": r.public_id or str(r.id),
            "url": r.url,
            "label": (getattr(r, "caption", "") or "").strip() or "Mangystau",
            "caption": (getattr(r, "caption", "") or "").strip(),
        }
        for r in rows
    ]


def gallery_uses_db():
    """Базада кемінде бір галерея суреті болса — бәрі базадан оқылады."""
    if GalleryImage is None:
        return False
    try:
        return GalleryImage.query.count() > 0
    except Exception:
        _db_rollback()
        return False


def gallery_slots():
    """Бір бет ішінде базадан бір рет қана оқылады."""

    return once("gallery_slots", _load_gallery_slots)


def _load_gallery_slots():
    """
    [[блок 1 суреттері], [блок 2], [блок 3]]

    1) Базада суреттер болса — солар (Cloudinary, ешқашан жоғалмайды)
    2) Болмаса — static/gallery/1, /2, /3 бумалары
    3) Олар да бос болса — жалпы static/gallery/ үшке бөлінеді
    """
    if gallery_uses_db():
        return [db_slot_images(i) for i in range(1, GALLERY_SLOTS + 1)]

    slots = [slot_images(i) for i in range(1, GALLERY_SLOTS + 1)]

    if any(slots):
        return slots

    flat = gallery_images(limit=24)

    if not flat:
        return [[], [], []]

    step = max(len(flat) // GALLERY_SLOTS, 1)
    result = []

    for i in range(GALLERY_SLOTS):
        shift = step * i
        result.append(flat[shift:] + flat[:shift])

    return result


def cld_url(url, width=1600):
    """
    Cloudinary суретін керекті енге кішірейтеді: телефонға 4000 px
    сурет жүктеудің қажеті жоқ. Басқа сілтемелерге тиіспейді.

    .../upload/abc.jpg  ->  .../upload/w_800,c_limit/abc.jpg
    """

    url = url or ""

    if "res.cloudinary.com" not in url or "/upload/" not in url:
        return url

    try:
        width = int(width)
    except (TypeError, ValueError):
        return url

    if width < 100 or width > 4000:
        return url

    return url.replace(
        "/upload/", "/upload/w_{},c_limit/".format(width), 1
    )


def gallery_flat():
    """
    Галереяның барлық суреті ЖАЛҒЫЗ тізімде.

    Блок 1, 2, 3 енді бөлек слайдер емес — олар тек тәртіпті береді:
    1-блоктың 1-суреті, 2-блоктың 1-суреті, 3-блоктың 1-суреті, содан
    кейін екінші айналым. Сонда көрші суреттер бір-біріне ұқсамайды.
    """

    slots = gallery_slots() or [[], [], []]

    result = []
    seen = set()

    longest = max([len(s) for s in slots] or [0])

    for position in range(longest):
        for slot in slots:

            if position >= len(slot):
                continue

            item = slot[position]
            url = item.get("url")

            if not url or url in seen:
                continue

            seen.add(url)

            caption = (item.get("caption") or "").strip()

            result.append({
                "url": url,
                "caption": caption,
                "alt": (
                    "{} — Mangystau".format(caption) if caption
                    else "Mangystau, Kazakhstan — 4x4 jeep tour"
                ),
            })

    return result


def gallery_images(limit=12):
    try:
        folder = os.path.join(current_app.static_folder, "gallery")
    except RuntimeError:
        return []

    if not os.path.isdir(folder):
        return []

    names = sorted(
        name for name in os.listdir(folder)
        if name.lower().endswith(IMAGE_EXTENSIONS)
    )

    images = []

    for name in names[:limit]:
        # Файл атынан оқылатын тақырып жасаймыз:
        # "02-bozzhyra-sunset.jpg" -> "Bozzhyra sunset"
        label = os.path.splitext(name)[0]
        label = re.sub(r"^\d+[-_\s]*", "", label)
        label = label.replace("-", " ").replace("_", " ").strip()

        images.append({
            "url": url_for("static", filename="gallery/" + name),
            "label": label.capitalize() or "Mangystau",
        })

    return images


# =========================================================
# ЕЛ КОДТАРЫ
# =========================================================
# Телефон өрісіндегі тізім. Реті: алдымен Қазақстан мен көрші
# елдер, сосын туристер жиі келетін бағыттар, қалғаны әліпбимен.
#
# Жаңа ел қосу: тізімге бір жол қосасың — қалғанын код өзі істейді.

COUNTRY_CODES = [
    ("+7",   "🇰🇿", "Kazakhstan"),
    ("+7",   "🇷🇺", "Russia"),
    ("+996", "🇰🇬", "Kyrgyzstan"),
    ("+998", "🇺🇿", "Uzbekistan"),
    ("+992", "🇹🇯", "Tajikistan"),
    ("+993", "🇹🇲", "Turkmenistan"),
    ("+994", "🇦🇿", "Azerbaijan"),
    ("+995", "🇬🇪", "Georgia"),
    ("+374", "🇦🇲", "Armenia"),
    ("+375", "🇧🇾", "Belarus"),
    ("+380", "🇺🇦", "Ukraine"),
    ("+976", "🇲🇳", "Mongolia"),

    ("+90",  "🇹🇷", "Türkiye"),
    ("+86",  "🇨🇳", "China"),
    ("+81",  "🇯🇵", "Japan"),
    ("+82",  "🇰🇷", "South Korea"),
    ("+91",  "🇮🇳", "India"),
    ("+62",  "🇮🇩", "Indonesia"),
    ("+60",  "🇲🇾", "Malaysia"),
    ("+65",  "🇸🇬", "Singapore"),
    ("+66",  "🇹🇭", "Thailand"),
    ("+84",  "🇻🇳", "Vietnam"),
    ("+63",  "🇵🇭", "Philippines"),
    ("+92",  "🇵🇰", "Pakistan"),
    ("+880", "🇧🇩", "Bangladesh"),
    ("+977", "🇳🇵", "Nepal"),
    ("+94",  "🇱🇰", "Sri Lanka"),
    ("+93",  "🇦🇫", "Afghanistan"),
    ("+98",  "🇮🇷", "Iran"),
    ("+964", "🇮🇶", "Iraq"),
    ("+972", "🇮🇱", "Israel"),
    ("+962", "🇯🇴", "Jordan"),
    ("+961", "🇱🇧", "Lebanon"),
    ("+966", "🇸🇦", "Saudi Arabia"),
    ("+971", "🇦🇪", "UAE"),
    ("+974", "🇶🇦", "Qatar"),
    ("+973", "🇧🇭", "Bahrain"),
    ("+965", "🇰🇼", "Kuwait"),
    ("+968", "🇴🇲", "Oman"),

    ("+44",  "🇬🇧", "United Kingdom"),
    ("+49",  "🇩🇪", "Germany"),
    ("+33",  "🇫🇷", "France"),
    ("+39",  "🇮🇹", "Italy"),
    ("+34",  "🇪🇸", "Spain"),
    ("+351", "🇵🇹", "Portugal"),
    ("+31",  "🇳🇱", "Netherlands"),
    ("+32",  "🇧🇪", "Belgium"),
    ("+41",  "🇨🇭", "Switzerland"),
    ("+43",  "🇦🇹", "Austria"),
    ("+48",  "🇵🇱", "Poland"),
    ("+420", "🇨🇿", "Czechia"),
    ("+421", "🇸🇰", "Slovakia"),
    ("+36",  "🇭🇺", "Hungary"),
    ("+40",  "🇷🇴", "Romania"),
    ("+359", "🇧🇬", "Bulgaria"),
    ("+385", "🇭🇷", "Croatia"),
    ("+386", "🇸🇮", "Slovenia"),
    ("+381", "🇷🇸", "Serbia"),
    ("+30",  "🇬🇷", "Greece"),
    ("+46",  "🇸🇪", "Sweden"),
    ("+47",  "🇳🇴", "Norway"),
    ("+45",  "🇩🇰", "Denmark"),
    ("+358", "🇫🇮", "Finland"),
    ("+354", "🇮🇸", "Iceland"),
    ("+353", "🇮🇪", "Ireland"),
    ("+372", "🇪🇪", "Estonia"),
    ("+371", "🇱🇻", "Latvia"),
    ("+370", "🇱🇹", "Lithuania"),
    ("+373", "🇲🇩", "Moldova"),

    ("+1",   "🇺🇸", "United States"),
    ("+1",   "🇨🇦", "Canada"),
    ("+52",  "🇲🇽", "Mexico"),
    ("+55",  "🇧🇷", "Brazil"),
    ("+54",  "🇦🇷", "Argentina"),
    ("+56",  "🇨🇱", "Chile"),
    ("+57",  "🇨🇴", "Colombia"),
    ("+51",  "🇵🇪", "Peru"),

    ("+61",  "🇦🇺", "Australia"),
    ("+64",  "🇳🇿", "New Zealand"),

    ("+20",  "🇪🇬", "Egypt"),
    ("+212", "🇲🇦", "Morocco"),
    ("+216", "🇹🇳", "Tunisia"),
    ("+27",  "🇿🇦", "South Africa"),
    ("+254", "🇰🇪", "Kenya"),
    ("+234", "🇳🇬", "Nigeria"),
]


# =========================================================
# ВАЛЮТА
# =========================================================
# Курсты админкадан өзгертуге болады: "Настройки" → usd_rate.
# Бос болса, төмендегі әдепкі мән қолданылады.

DEFAULT_USD_RATE = 500


def usd_rate():
    """1 доллар неше теңге."""
    try:
        value = settings().get("usd_rate", "")
    except Exception:
        value = ""

    digits = re.sub(r"[^\d.]", "", str(value or ""))

    try:
        rate = float(digits)
    except ValueError:
        rate = 0

    return rate if rate > 0 else DEFAULT_USD_RATE


# =========================================================
# ТУР БЕТІНІҢ МӘТІНДЕРІ
# =========================================================
# Барлық турға ортақ. Аудармасын қосқың келсе, жолды сөздікке
# айналдыр — L() екеуін де түсінеді:
#     "text": {"en": "...", "ru": "...", "kz": "..."}

# --- Маршруттардың ҮСТІНДЕ: үш негізгі факт ---

OVERVIEW_HIGHLIGHTS = [
    {
        "label": "Departure",
        "text": "Guaranteed departure — even for one person",
    },
    {
        "label": "Distance",
        "text": "900+ km of on-road & off-road adventure",
    },
    {
        "label": "Transport",
        "text": "4WD off-road vehicles",
    },
]


# --- Маршруттардың АСТЫНДА, сол блок: кездесу және дайындық ---

ITINERARY_INTRO = {
    "title": "Meeting & preparation",
    "steps": [
        {
            "time": "08:30",
            "place": "Aktau airport",
            "text": "Our team will meet you at Aktau International Airport and "
                    "assist with your transfer to the starting point of the expedition.",
        },
        {
            "time": "09:00",
            "place": "Aktau hotels",
            "text": "Guests staying in Aktau hotels will be picked up directly "
                    "from their accommodation.",
        },
        {
            "time": "",
            "place": "Get ready for the journey",
            "text": "After meeting all travelers, we will gather together, make final "
                    "preparations, and begin our journey through the spectacular "
                    "landscapes of Mangystau.",
        },
    ],
}


# --- Маршруттардың АСТЫНДА, оң блок: не кіреді ---

INCLUDED_TEXT = [
    "Experience the raw beauty of Mangystau through a carefully organized adventure "
    "across its most remote and spectacular landscapes.",

    "Travel with an experienced local guide who knows the region, its roads, hidden "
    "places, and stories. Enjoy freshly prepared local meals throughout the journey "
    "and discover the warm hospitality of Mangystau.",

    "Your adventure includes comfortable camp accommodation, reliable 4WD transport, "
    "and everything you need to explore the desert, canyons, cliffs, and iconic "
    "landscapes of the region.",

    "Nature, adventure, local culture, and the freedom of the open road — brought "
    "together in one unforgettable Mangystau experience.",
]


# =========================================================
# ЖАЛПЫ БАҒА
# =========================================================

def booking_total(tour, package_code, groups, service_codes=None, days=None,
                  unit_price=None):
    """
    Жалпы баға = (тур × пакет) × ТОП САНЫ + қосымша қызметтер

    Бір топ = бір көлік = 3 қонаққа дейін.
    Екінші топ қосылса, тур бағасы толық тағы бір рет қосылады
    (295 000 → 590 000), өйткені бөлек көлік пен гид керек.

    booking.html ішіндегі JS ДӘЛ осылай есептейді.
    """
    service_codes = service_codes or []

    if days is None:
        days = duration_days(getattr(tour, "duration", "")) or 1

    try:
        groups = int(groups or 1)
    except (TypeError, ValueError):
        groups = 1

    groups = max(1, min(groups, MAX_GROUPS))

    # Бір күндік турда әр бағыттың өз бағасы болуы мүмкін.
    # unit_price берілсе, тур бағасының орнына сол алынады.
    if unit_price:
        one_group = int(round(float(unit_price) / 1000.0) * 1000)
    else:
        one_group = tour_package_price(tour, package_code)

    base = one_group * groups

    services = services_total(service_codes, days, package_code)

    return {
        "days": days,
        "one_group": one_group,
        "groups": groups,
        "base": base,
        "guests": groups * MAX_PER_GROUP,
        "extra_people": 0,
        "extra": 0,
        "services": services,
        "total": base + services,
    }


# =========================================================
# ТОПТЫҚ ШЫҒУЛАР
# =========================================================
# Жеке тур: баға бір КӨЛІККЕ (3 адамға дейін), күнді клиент таңдайды.
# Топтық тур: баға бір АДАМҒА, күні бекітілген, орын саны шектеулі.
#
# Топтық шығу 3 күндіктен басталады — қысқа турда топ жинау тиімсіз.

GROUP_MIN_DAYS = 3

# Шығудағы орын саны ШЕКТЕУЛІ ЕМЕС: 0 = шексіз.
# Адам көбейсе көлік қосыла береді, экипаж жетеді. Қажет болса
# админкадан нақты шығуға шек қоюға болады (мысалы сол аптада
# бір ғана экипаж бос болса).
GROUP_SEATS_TOTAL = 0

# Шығу үшін ең аз адам саны.
# 1 болғандықтан «топ жиналуда» деген күй мүлде болмайды —
# жазылған адам саны қанша болса да, тур шығады.
GROUP_SEATS_MIN = 1

# БІР ӨТІНІМГЕ ең көп орын = бір көлік = 3 адам.
# Көбірек адам келсе, бөлек өтінім қалдырады.
GROUP_MAX_SEATS_PER_BOOKING = 3

# Шексіз шығуда «қалған орын» шексіз болады. Есептеуде ыңғайлы
# болу үшін үлкен сан қайтарамыз.
GROUP_UNLIMITED = 10 ** 6

# Бас тартылған өтінім орынды бос санайды
CANCELLED_STATUS = "Отменена"


# Ай атаулары — тізімде «5 желтоқсан» деп шығару үшін.
# Тіл табылмаса ағылшынға түседі (Tr класы сияқты).

MONTH_NAMES = {

    "kz": ["қаңтар", "ақпан", "наурыз", "сәуір", "мамыр", "маусым",
           "шілде", "тамыз", "қыркүйек", "қазан", "қараша", "желтоқсан"],

    "ru": ["января", "февраля", "марта", "апреля", "мая", "июня",
           "июля", "августа", "сентября", "октября", "ноября", "декабря"],

    "en": ["January", "February", "March", "April", "May", "June",
           "July", "August", "September", "October", "November", "December"],

    "it": ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
           "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"],

    "fr": ["janvier", "février", "mars", "avril", "mai", "juin",
           "juillet", "août", "septembre", "octobre", "novembre", "décembre"],

    "pl": ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca",
           "lipca", "sierpnia", "września", "października", "listopada", "grudnia"],

    "zh": ["1月", "2月", "3月", "4月", "5月", "6月",
           "7月", "8月", "9月", "10月", "11月", "12月"],

    "ja": ["1月", "2月", "3月", "4月", "5月", "6月",
           "7月", "8月", "9月", "10月", "11月", "12月"],
}


# Орысшада күнмен бірге «14 декабря», ал жеке тақырыпта «Декабрь»
# деп жазылады. Басқа тілдерде екеуі бірдей, сондықтан тек орысша
# бөлек кесте керек.

MONTH_TITLES = {
    "ru": ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
           "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"],
}


def ru_plural(count, one, few, many):
    """1 выезд · 2 выезда · 5 выездов."""

    count = abs(int(count or 0))

    if count % 10 == 1 and count % 100 != 11:
        return one

    if 2 <= count % 10 <= 4 and not (12 <= count % 100 <= 14):
        return few

    return many


def month_title(index, language):
    """Тақырыпқа арналған ай атауы: «Декабрь», «желтоқсан», «December»."""

    table = MONTH_TITLES.get(language)

    if table:
        try:
            return table[int(index) - 1]
        except (TypeError, ValueError, IndexError):
            return ""

    return month_name(index, language)


def month_lang(language):
    """
    Ай атаулары бар тіл. Табылмаса — ағылшын.

    Бұл бөлек керек: тіл белгісіз болса, атауы ағылшынша шығады,
    сондықтан сөздің реті де ағылшынша болуы керек. Әйтпесе
    «14 March» деген араласқан нәрсе шығады.
    """

    return language if language in MONTH_NAMES else "en"


def month_name(index, language):
    """index — 1..12"""

    table = MONTH_NAMES[month_lang(language)]

    try:
        return table[int(index) - 1]
    except (TypeError, ValueError, IndexError):
        return ""


def date_label(value, language):
    """
    2027-03-14 → «14 наурыз» (kz), «14 марта» (ru), «March 14» (en),
    «3月14日» (zh/ja).
    """

    if not value:
        return ""

    lang = month_lang(language)
    name = month_name(value.month, lang)

    if lang in ("zh", "ja"):
        return "{}{}日".format(name, value.day)

    if lang == "en":
        return "{} {}".format(name, value.day)

    return "{} {}".format(value.day, name)


def date_range_label(start, end, language):
    """«14-16 наурыз» — бір айда болса айды қайталамаймыз."""

    if not start:
        return ""

    if not end or end == start:
        return date_label(start, language)

    lang = month_lang(language)

    if start.month == end.month and start.year == end.year:

        if lang in ("zh", "ja"):
            return "{}{}–{}日".format(
                month_name(start.month, lang), start.day, end.day
            )

        if lang == "en":
            return "{} {}–{}".format(
                month_name(start.month, lang), start.day, end.day
            )

        return "{}–{} {}".format(
            start.day, end.day, month_name(start.month, lang)
        )

    return "{} – {}".format(
        date_label(start, language), date_label(end, language)
    )


def tour_group_only(tour):
    """
    Тур ТЕК топтық шығуларда ғана сатыла ма?

    Мысалы 7 күндік тур: жеке турда ол тым қымбат болып кетеді,
    сондықтан брондау бетінде тек «Топпен» режимінде көрінеді.

    Ескі базада бағана жоқ болуы мүмкін — сонда әдепкі «жоқ».
    """

    return bool(getattr(tour, "group_only", False))


def tour_supports_group(tour):
    """Топтық шығу 3 күндіктен басталады."""

    if tour is None:
        return False

    days = duration_days(getattr(tour, "duration", "")) or 0

    return days >= GROUP_MIN_DAYS


def group_tours(tours):
    """Тізімнен топтық шығуға келетін турларды сүзіп береді."""

    return [t for t in tours if tour_supports_group(t)]


def departure_taken(departure):
    """
    Осы шығуға алынған орын саны.
    Бас тартылған өтінімдер есептелмейді — олардың орны бос.
    """

    if departure is None or Departure is None:
        return 0

    if not hasattr(Booking, "departure_id"):
        return 0

    rows = (
        Booking.query
        .filter(Booking.departure_id == departure.id)
        .all()
    )

    total = 0

    for row in rows:

        if (getattr(row, "status", "") or "") == CANCELLED_STATUS:
            continue

        # seats бағанасы жоқ болса, өтінім кемінде бір орын алады
        seats = getattr(row, "seats", 0) or 0
        total += max(1, int(seats))

    return total


def departure_bookings(departure):
    """
    Шығудың өтінімдері — ең ескісі бірінші.

    Бас тартылғандар да қайтарылады: админкада олар көрінуі керек
    (кім бас тартқанын білу керек), бірақ орын санына кірмейді.
    """

    if departure is None or Departure is None:
        return []

    if not hasattr(Booking, "departure_id"):
        return []

    rows = Booking.query.filter(Booking.departure_id == departure.id).all()

    rows.sort(key=lambda r: (getattr(r, "created_at", None) or datetime.min))

    return rows


def departure_unlimited(departure):
    """Орын саны шектелмеген бе? (seats_total = 0)"""

    if departure is None:
        return False

    return int(getattr(departure, "seats_total", 0) or 0) <= 0


def departure_left(departure):
    """
    Қалған бос орын.

    Шексіз шығуда үлкен сан қайтарылады — сонда
    min(қалған, бір өтінімге шек) әрқашан дұрыс жұмыс істейді.
    """

    if departure is None:
        return 0

    if departure_unlimited(departure):
        return GROUP_UNLIMITED

    total = int(getattr(departure, "seats_total", 0) or 0)

    return max(0, total - departure_taken(departure))


def departure_state(departure, today=None):
    """
    Шығудың күйі:
      "past"    — күні өтіп кеткен
      "closed"  — админка қолмен жапқан
      "full"    — орын қалмаған
      "filling" — ең аз саны жиналмаған (бірақ жазылуға болады)
      "open"    — орын бар, топ жиналған
    """

    if departure is None:
        return "closed"

    today = today or date.today()

    if getattr(departure, "start_date", None) and departure.start_date < today:
        return "past"

    if getattr(departure, "closed", False) or not getattr(departure, "active", True):
        return "closed"

    if departure_left(departure) <= 0:
        return "full"

    minimum = int(getattr(departure, "seats_min", 0) or 0)

    # Ең аз сан 1 болса, шынайы шектеу жоқ — тур бәрібір шығады.
    # Сондықтан «топ жиналуда» деген күйге түсірудің мәні жоқ:
    # әйтпесе бос шығудың бәрі сол күйде тұрып алады.
    if minimum > 1 and departure_taken(departure) < minimum:
        return "filling"

    return "open"


def departure_bookable(departure, today=None):
    """Клиент жазыла ала ма?"""

    return departure_state(departure, today) in ("open", "filling")


def departures_for(tour=None, only_bookable=True, limit=0):
    """
    Алдағы шығулар. Тур берілсе — сол турдың шығулары.
    Өтіп кеткен күндер әрқашан шығарылмайды.
    """

    if Departure is None:
        return []

    # Алдағы шығулар аз — бәрін бір рет алып, турға сай сүземіз
    rows = list(once("departures", lambda: (
        Departure.query
        .filter(Departure.start_date >= date.today())
        .order_by(Departure.start_date)
        .all()
    )))

    if tour is not None:
        tour_code = (getattr(tour, "code", "") or "").strip()

        rows = [
            r for r in rows
            if r.tour_id == tour.id
            or (tour_code and r.tour_code == tour_code)
        ]

    if only_bookable:
        rows = [r for r in rows if departure_bookable(r)]

    if limit:
        rows = rows[:limit]

    return rows


def group_total(departure, seats):
    """
    Топтық турдың сомасы = адам басына баға × орын саны.
    Пакет те, көлік саны да есептелмейді — бәрі бағаның ішінде.
    """

    seats = max(1, int(seats or 1))

    price = int(getattr(departure, "price_per_person", 0) or 0)

    return {
        "seats": seats,
        "price_per_person": price,
        "total": price * seats,
    }


def departure_data(departure, language):
    """Шаблон мен JS үшін бір шығудың деректері."""

    if departure is None:
        return {}

    left = departure_left(departure)
    state = departure_state(departure)

    return {
        "id": departure.id,
        "tour_id": getattr(departure, "tour_id", None),
        "tour_code": getattr(departure, "tour_code", "") or "",
        "start": departure.start_date.isoformat() if departure.start_date else "",
        "end": departure.end_date.isoformat() if getattr(departure, "end_date", None) else "",
        "label": date_range_label(
            departure.start_date, getattr(departure, "end_date", None), language
        ),
        "short": date_label(departure.start_date, language),
        "days": int(getattr(departure, "days", 0) or 0),
        "price": int(getattr(departure, "price_per_person", 0) or 0),
        "price_text": money(getattr(departure, "price_per_person", 0) or 0),
        "seats_total": int(getattr(departure, "seats_total", 0) or 0),
        "unlimited": departure_unlimited(departure),
        "left": left,
        "state": state,
        "bookable": state in ("open", "filling"),
    }


def tour_group_info(tour, language):
    """
    Тур карточкасына керек топтық мәлімет.

    Баға ЕҢ ЖАҚЫН шығудан алынады — әр шығудың өз бағасы болуы
    мүмкін (маусым, мереке). Карточкада «178 000 ₸ адамға» деп
    сол көрінеді.

    Шығуы жоқ тур үшін None қайтарады — сонда карточкада «Топпен»
    батырмасы мүлде шықпайды.
    """

    if Departure is None or not tour_supports_group(tour):
        return None

    rows = departures_for(tour, limit=1)

    if not rows:
        return None

    dep = rows[0]

    return {
        "price": int(getattr(dep, "price_per_person", 0) or 0),
        "price_text": money(getattr(dep, "price_per_person", 0) or 0),

        # Турдың ұзақтығы — карточкадағы «3 · 5 · 7 күн» жолы үшін
        "days": duration_days(getattr(tour, "duration", "")) or 0,

        "next_id": dep.id,
        "next_label": date_range_label(
            dep.start_date, getattr(dep, "end_date", None), language
        ),
        "next_short": date_label(dep.start_date, language),

        # Тек топпен сатыла ма? Олай болса жеке бағасы көрсетілмейді.
        "only": tour_group_only(tour),
    }


def tours_group_data(tours, language):
    """{тур id: {...}} — тек топтық шығуы бар турлар."""

    data = {}

    for tour in tours:

        info = tour_group_info(tour, language)

        if info:
            data[str(tour.id)] = info

    return data


def group_days_data(tours, group_data):
    """
    «3 · 5 · 7 күн» — топтық шығуы бар турлардың қысқа тізімі.

    Карточкада «Топпен» режимі қосылғанда шығады: адам 3 күндіктің
    карточкасында тұрып, 5 және 7 күндік те бар екенін көреді де,
    бір басуда соған өтеді. Тізім турлардың ӨЗІНЕН құралады —
    жаңа ұзақтық қосылса, өзі пайда болады.
    """

    rows = []

    for tour in tours:

        info = group_data.get(str(tour.id))

        if not info:
            continue

        rows.append({
            "id": tour.id,
            "days": info.get("days") or 0,
            "price_text": info.get("price_text", ""),
        })

    rows.sort(key=lambda item: item["days"])

    return rows


def booking_departures_data(tours, language):
    """
    {тур id: [шығулар]} — брондау бетінде тур таңдалғанда
    JS тиісті күндерді көрсетеді.
    """

    data = {}

    if Departure is None:
        return data

    for tour in group_tours(tours):

        # Толған шығуды да көрсетеміз — «орын қалмады» деп күңгірт
        # тұрады. Бұл турдың сұранысы бар екенін білдіреді, және
        # клиент келесі күнге қарайды. Ал жабық шығуды көрсетпейміз:
        # ол әдетте ауа райы немесе көлік мәселесі.

        rows = [
            r for r in departures_for(tour, only_bookable=False)
            if departure_state(r) != "closed"
        ]

        if rows:
            data[str(tour.id)] = [departure_data(r, language) for r in rows]

    return data


# =========================================================
# ЕРЕЖЕЛЕР МЕН ЕСКЕРТУЛЕР


# =========================================================
# TRANSLATIONS
# =========================================================

TRANSLATIONS = {

    # =====================================================
    # KAZAKH
    # =====================================================

    "kz": {

        "tours": "Турлар",
        "about": "Біз туралы",
        "gallery": "Галерея",
        "booking": "Брондау",
        "book": "Брондау",

        "hero_eyebrow": "МАҢҒЫСТАУ ТУР • АҚТАУДАН ДЖИП ТУРЛАРЫ",
        "hero_explore": "Турларды зерттеу",
        "hero_gallery": "Галереяны көру",

        "popular": "ТАНЫМАЛ БАҒЫТТАР",
        "choose": "Өзіңіздің\nприключениеңізді таңдаңыз.",
        "discover": (
            "Ұмытылмас жерлерді ашыңыз. "
            "Шөл каньондары, таулар, үстірттер "
            "және Каспий теңізі."
        ),

        "reserve": "Брондау",

        "discover_title": "МАНГЫСТАУДЫ ЗЕРТТЕНІЗ",
        "discover_text": (
            "Маңғыстаудың жабайы табиғатын зерттеңіз — "
            "аңызға айналған Бозжыра жартастарынан "
            "шексіз шөлдер мен Каспий жағалауына дейін."
        ),

        "why": "НЕГЕ MANGYSTAU TOUR",

        "benefit_1_title": "Сенімді 4×4",
        "benefit_1_text": (
            "Маршруттарға дайындалған жайлы "
            "жол талғамайтын көліктер."
        ),

        "benefit_2_title": "Жергілікті гидтер",
        "benefit_2_text": (
            "Маңғыстаудың әр бұрышын білетін "
            "тәжірибелі гидтер."
        ),

        "benefit_3_title": "Комфорт",
        "benefit_3_text": (
            "Уайымсыз саяхат үшін қажеттінің "
            "бәрі қарастырылған."
        ),

        "benefit_4_title": "Қауіпсіздік",
        "benefit_4_text": (
            "Тексерілген маршруттар және "
            "мұқият сүйемелдеу."
        ),

        "moments_label": "МАҢҒЫСТАУ",
        "moments_title": "Есте қалатын\nсәттер.",
        "moments_text": (
            "Мұнда әрбір шақырым кино кадрындай көрінеді."
        ),

        "ready": "САЯХАТҚА ДАЙЫНСЫЗ БА?",
        "time": "Маңғыстауды\nашатын уақыт.",

        "booking_text": (
            "Өтінім қалдырыңыз. Менеджеріміз сізбен "
            "байланысып, қолайлы маршрут таңдауға көмектеседі."
        ),

        "name": "Атыңыз",
        "name_placeholder": "Атыңызды енгізіңіз",
        "phone": "Телефон / WhatsApp",
        "tour_select": "Турды таңдаңыз",
        "route_select": "Маршрутты таңдаңыз",
        "guests": "Қонақтар саны",
        "comment": "Пікір",
        "comment_placeholder": (
            "Саяхатыңыз туралы айтып беріңіз..."
        ),
        "send": "Өтінім жіберу",
        "wild_nature": "Жабайы табиғат. Нағыз эмоциялар.",

        "reviews": "Пікірлер",
        "reviews_title": "Саяхатшылардың\nпікірлері.",
        "reviews_text": (
            "Маңғыстауға барған қонақтардың әсерлері."
        ),

        "map_title": "МАҢҒЫСТАУДЫ\nКАРТАДАН АШЫҢЫЗ.",
        "map_text": (
            "Маңғыстаудың ең танымал табиғи орындарын "
            "бір картадан зерттеңіз."
        ),

        "tour_duration_label": "Ұзақтығы",
        "tour_transport": "Көлік",
        "tour_group": "Топ",
        "tour_region": "Аймақ",
        "one_day": "ONE DAY",

        "routes_title": "1 күн маршруттар",

        "route_1": "Ыбыкты-Сай — Тұзбайыр",
        "route_2": "Торыш — Тұзбайыр",
        "route_2_note": (
            "Жаңбырлы ауа райында Тұзбайырдың "
            "төменгі бөлігіне түспейміз."
        ),

        "route_3": (
            "Қапамсай — Шақпақ-Ата — Торыш — "
            "Көкала — Шерқала — Айрақты"
        ),

        "route_4": (
            "Ыбыкты-Сай — Қызылқұп — Бозжыра"
        ),

        "route_5": (
            "Қызылқұп — Боқты — Бозжыра"
        ),

        "route_5_note": (
            "Жаңбырлы ауа райында Боқтыға бармаймыз."
        ),

        "tour_price_note": (
            "Баға таңдалған маршрутқа байланысты."
        ),

        "tour_includes": "Тур бағасына кіреді",
        "include_4x4": "4×4 жол талғамайтын көлік",
        "include_guide": "Жергілікті гид",
        "include_support": "Маршрут бойынша сүйемелдеу",
        "include_water": "Ауыз су",

        "tour_2day_title": "2 КҮНДІК JEEP ЭКСПЕДИЦИЯСЫ",

        "tour_2day_description": (
            "Маңғыстаудың ең танымал табиғи орындары арқылы "
            "жол талғамайтын саяхат — жайлылық, қауіпсіздік "
            "және ұмытылмас көріністер."
        ),

        "price": "Баға",
        "per_tour": "тур үшін",
        "duration": "Ұзақтығы",
        "vehicle": "Көлік",
        "start_end": "Басталуы / аяқталуы",
        "distance": "Қашықтық",
        "itinerary": "Маршрут",
        "day": "КҮН",
        "meals": "Тамақтану",
        "stay": "Қону",

        "day1_route": (
            "АКТАУ • ҚАРАМСАЙ • ШАҚПАҚ-АТА • ТОРЫШ • "
            "КӨКАЛА • ШЕРҚАЛА • АЙРАҚТЫ"
        ),

        "day1_text": (
            "Қонақүйіңізден немесе Ақтау әуежайынан гидпен кездесесіз. "
            "Алғашқы аялдама — Қарамай каньоны. Кейін Каспий жағалауындағы "
            "бор жартастың ішіне қашалып жасалған Шақпақ-Ата жерасты "
            "мешітіне барамыз. Одан әрі мыңдаған дөңгелек тас "
            "конкрецияларымен әйгілі Торыш алқабына жол тартамыз. "
            "Шерқала тауына тоқтап, суретке түсеміз. Содан кейін "
            "қара жолмен Айрақтының Қамалдар алқабына барамыз."
        ),

        "day1_meals": "Жеңіл тіскебасар, кешкі ас",
        "day1_stay": "Жұлдыздар астындағы шатыр",

        "day2_route": (
            "БОЗЖЫРА • БОҚТЫ • ҚЫЗЫЛҚҰП"
        ),

        "day2_text": (
            "Таңертең ежелгі Тетис мұхитының қалдықтарынан қалыптасқан "
            "керемет панорамаларымен әйгілі Бозжыраға барамыз. "
            "Ауа райын ескеріп, жылы киім алыңыз — климат Ақтауға "
            "қарағанда 10–15°C өзгеше болуы мүмкін. Кейін дала "
            "ортасында жеке тұрған жолақты пирамида тәрізді Боқты "
            "тауына және бор мен темір қабаттары ерекше көрініс "
            "беретін Қызылқұп алқабына барамыз. Күн соңында "
            "Ақтауға қайтамыз."
        ),

        "day2_meals": "Таңғы ас, жеңіл түскі ас",
        "day2_stay": "Ақтау, кешкі уақыт",

        "what_included": "Тур бағасына кіреді",
        "additional": "Қосымша",

        "include_transfer": "4×4 трансфер",
        "include_experienced_guide": "Тәжірибелі гид",
        "include_entrance": "Барлық кіру билеттері",
        "include_snacks": "Тіскебасарлар мен сусындар",
        "include_tents": "Шатырлар",
        "include_sleeping": "Ұйықтайтын қаптар және төсеніштер",
        "include_lighting": "Лагерь жарықтандыруы",
        "include_camping": "Кемпинг жабдықтары",
        "include_refrigerator": "Тоңазытқыш",
        "include_drone": "Дронмен түсірілім",
        "include_photo": "Фото сүйемелдеу",

        "additional_guide": "Ағылшын тілінде сөйлейтін гид",
        "on_request": "сұраныс бойынша",
    },


    # =====================================================
    # RUSSIAN
    # =====================================================

    "ru": {

        "tours": "Туры",
        "about": "О нас",
        "gallery": "Галерея",
        "booking": "Бронирование",
        "book": "Забронировать",

        "hero_eyebrow": "МАНГИСТАУ ТУР • ДЖИП-ТУРЫ ИЗ АКТАУ",
        "hero_explore": "Исследовать туры",
        "hero_gallery": "Смотреть галерею",

        "popular": "ПОПУЛЯРНЫЕ МАРШРУТЫ",
        "choose": "Выберите своё\nприключение.",
        "discover": (
            "Откройте места, которые невозможно забыть. "
            "Пустынные каньоны, горы, плато и Каспийское море."
        ),

        "reserve": "Забронировать",

        "discover_title": "ОТКРОЙТЕ МАНГИСТАУ",
        "discover_text": (
            "Исследуйте дикую природу Мангистау — "
            "от легендарных скал Бозжыры до бескрайних "
            "пустынь и побережья Каспийского моря."
        ),

        "why": "ПОЧЕМУ MANGYSTAU TOUR",

        "benefit_1_title": "Надёжные 4×4",
        "benefit_1_text": (
            "Комфортные внедорожники, подготовленные "
            "для маршрутов."
        ),

        "benefit_2_title": "Местные гиды",
        "benefit_2_text": (
            "Люди, которые знают каждый уголок Мангистау."
        ),

        "benefit_3_title": "Комфорт",
        "benefit_3_text": (
            "Всё необходимое для путешествия "
            "без лишних забот."
        ),

        "benefit_4_title": "Безопасность",
        "benefit_4_text": (
            "Проверенные маршруты и внимательное сопровождение."
        ),

        "moments_label": "MANGYSTAU",
        "moments_title": "Моменты,\nкоторые остаются.",
        "moments_text": (
            "Здесь каждый километр выглядит как кадр из фильма."
        ),

        "ready": "ГОТОВЫ К ПУТЕШЕСТВИЮ?",
        "time": "Время открыть\nМангистау.",

        "booking_text": (
            "Оставьте заявку. Наш менеджер свяжется "
            "с вами и поможет подобрать маршрут."
        ),

        "name": "Ваше имя",
        "name_placeholder": "Введите имя",
        "phone": "Телефон / WhatsApp",
        "tour_select": "Выберите тур",
        "route_select": "Выберите маршрут",
        "guests": "Количество гостей",
        "comment": "Комментарий",
        "comment_placeholder": (
            "Расскажите о вашем путешествии..."
        ),
        "send": "Отправить заявку",
        "wild_nature": "Дикая природа. Настоящие эмоции.",

        "reviews": "Отзывы",
        "reviews_title": "Отзывы\nпутешественников.",
        "reviews_text": (
            "Впечатления гостей, которые уже побывали в Мангистау."
        ),

        "map_title": "ОТКРОЙТЕ МАНГИСТАУ\nНА КАРТЕ.",
        "map_text": (
            "Исследуйте самые известные природные "
            "места Мангистау на одной карте."
        ),

        "tour_duration_label": "Продолжительность",
        "tour_transport": "Транспорт",
        "tour_group": "Группа",
        "tour_region": "Регион",
        "one_day": "ONE DAY",

        "routes_title": "Маршруты на 1 день",

        "route_1": "Ыбыкты-Сай — Тузбаир",
        "route_2": "Торыш — Тузбаир",
        "route_2_note": (
            "В дождливую погоду вниз в Тузбаир "
            "не спускаемся."
        ),

        "route_3": (
            "Капамсай — Шакпак-Ата — Торыш — "
            "Кокала — Шеркала — Айракты"
        ),

        "route_4": (
            "Ыбыкты-Сай — Кызылкуп — Бозжира"
        ),

        "route_5": (
            "Кызылкуп — Бокты — Бозжира"
        ),

        "route_5_note": (
            "В дождливую погоду Бокты не посещаем."
        ),

        "tour_price_note": (
            "Цена зависит от выбранного маршрута."
        ),

        "tour_includes": "В стоимость входит",
        "include_4x4": "Внедорожник 4×4",
        "include_guide": "Местный гид",
        "include_support": "Сопровождение по маршруту",
        "include_water": "Питьевая вода",

        "tour_2day_title": "2-ДНЕВНАЯ JEEP ЭКСПЕДИЦИЯ",

        "tour_2day_description": (
            "Путешествие по самым знаковым местам Мангистау — "
            "внедорожное приключение, комфорт, безопасность "
            "и незабываемые виды."
        ),

        "price": "Цена",
        "per_tour": "за тур",
        "duration": "Продолжительность",
        "vehicle": "Транспорт",
        "start_end": "Начало / конец",
        "distance": "Расстояние",
        "itinerary": "Маршрут",
        "day": "ДЕНЬ",
        "meals": "Питание",
        "stay": "Проживание",

        "day1_route": (
            "АКТАУ • КАРАМСАЙ • ШАКПАК-АТА • ТОРЫШ • "
            "КОКАЛА • ШЕРКАЛА • АЙРАКТЫ"
        ),

        "day1_text": (
            "Встреча с гидом у вашего отеля или в аэропорту Актау. "
            "Первая остановка — каньон Карамай. Затем посещаем "
            "подземную мечеть Шакпак-Ата, высеченную в меловой скале "
            "над побережьем Каспийского моря. Далее отправляемся "
            "в долину Торыш, знаменитую тысячами круглых каменных "
            "конкреций диаметром до 4 метров. После короткой остановки "
            "у горы Шеркала для фотографий продолжаем путь по грунтовой "
            "дороге в долину замков Айракты."
        ),

        "day1_meals": "Лёгкий перекус, ужин на месте",
        "day1_stay": "Палатка под звёздами",

        "day2_route": (
            "БОЗЖЫРА • БОКТЫ • КЫЗЫЛКУП"
        ),

        "day2_text": (
            "Утром отправляемся в урочище Бозжыра с фантастическими "
            "панорамными видами, сформированными остатками древнего "
            "океана Тетис. Следим за погодой и рекомендуем взять "
            "тёплую одежду — температура здесь может отличаться "
            "от Актау на 10–15°C. Далее посещаем гору Бокты — "
            "полосатую пирамиду, одиноко возвышающуюся над степью, "
            "и соседнее урочище Кызылкуп, где разноцветные слои "
            "мела и железа создают необычный пейзаж. "
            "В конце дня возвращаемся в Актау."
        ),

        "day2_meals": "Завтрак, лёгкий обед",
        "day2_stay": "Актау, вечер",

        "what_included": "В стоимость входит",
        "additional": "Дополнительно",

        "include_transfer": "Трансфер 4×4",
        "include_experienced_guide": "Опытный гид",
        "include_entrance": "Все входные билеты",
        "include_snacks": "Закуски и напитки",
        "include_tents": "Палатки",
        "include_sleeping": "Спальные мешки и коврики",
        "include_lighting": "Освещение лагеря",
        "include_camping": "Кемпинговое оборудование",
        "include_refrigerator": "Холодильник",
        "include_drone": "Съёмка с дрона",
        "include_photo": "Фотосопровождение",

        "additional_guide": "Англоговорящий гид",
        "on_request": "по запросу",
    },


    # =====================================================
    # ENGLISH
    # =====================================================

    "en": {

        "tours": "Tours",
        "about": "About Us",
        "gallery": "Gallery",
        "booking": "Booking",
        "book": "Book Now",

        "hero_eyebrow": "MANGYSTAU TOUR • JEEP TOURS FROM AKTAU",
        "hero_explore": "Explore Tours",
        "hero_gallery": "View Gallery",

        "popular": "POPULAR ROUTES",
        "choose": "Choose your\nadventure.",
        "discover": (
            "Discover places you will never forget. "
            "Desert canyons, mountains, plateaus and the Caspian Sea."
        ),

        "reserve": "Book Now",

        "discover_title": "DISCOVER MANGYSTAU",
        "discover_text": (
            "Explore the wild landscapes of Mangystau — "
            "from the legendary Bozzhyra cliffs to endless "
            "deserts and the Caspian coast."
        ),

        "why": "WHY MANGYSTAU TOUR",

        "benefit_1_title": "Reliable 4×4",
        "benefit_1_text": (
            "Comfortable off-road vehicles prepared for our routes."
        ),

        "benefit_2_title": "Local Guides",
        "benefit_2_text": (
            "People who know every corner of Mangystau."
        ),

        "benefit_3_title": "Comfort",
        "benefit_3_text": (
            "Everything you need for a worry-free journey."
        ),

        "benefit_4_title": "Safety",
        "benefit_4_text": (
            "Verified routes and attentive support."
        ),

        "moments_label": "MANGYSTAU",
        "moments_title": "Moments\nthat stay.",
        "moments_text": (
            "Every kilometer here looks like a movie scene."
        ),

        "ready": "READY FOR THE JOURNEY?",
        "time": "Time to discover\nMangystau.",

        "booking_text": (
            "Leave a request. Our manager will contact you "
            "and help you choose the right route."
        ),

        "name": "Your Name",
        "name_placeholder": "Enter your name",
        "phone": "Phone / WhatsApp",
        "tour_select": "Choose a tour",
        "route_select": "Choose a route",
        "guests": "Number of guests",
        "comment": "Comment",
        "comment_placeholder": "Tell us about your trip...",
        "send": "Send Request",
        "wild_nature": "Wild nature. Real emotions.",

        "reviews": "Reviews",
        "reviews_title": "Traveler\nreviews.",
        "reviews_text": (
            "Experiences from guests who have explored Mangystau."
        ),

        "map_title": "DISCOVER MANGYSTAU\nON THE MAP.",
        "map_text": (
            "Explore the most iconic natural places "
            "of Mangystau on one map."
        ),

        "tour_duration_label": "Duration",
        "tour_transport": "Transport",
        "tour_group": "Group",
        "tour_region": "Region",
        "one_day": "ONE DAY",

        "routes_title": "1 Day Routes",

        "route_1": "Ybykty-Sai — Tuzbair",
        "route_2": "Torysh — Tuzbair",
        "route_2_note": (
            "In rainy weather, we do not descend "
            "to the lower part of Tuzbair."
        ),

        "route_3": (
            "Kapamsai — Shakpak-Ata — Torysh — "
            "Kokala — Sherkala — Ayrakty"
        ),

        "route_4": (
            "Ybykty-Sai — Kyzylkup — Bozzhyra"
        ),

        "route_5": (
            "Kyzylkup — Bokty — Bozzhyra"
        ),

        "route_5_note": (
            "In rainy weather, Bokty is not visited."
        ),

        "tour_price_note": (
            "The price depends on the selected route."
        ),

        "tour_includes": "Tour includes",
        "include_4x4": "4×4 off-road vehicle",
        "include_guide": "Local guide",
        "include_support": "Route support",
        "include_water": "Drinking water",

        "tour_2day_title": "2-DAY JEEP EXPEDITION",

        "tour_2day_description": (
            "Off-road adventure through Mangystau's most iconic "
            "landscapes — comfort, safety and unforgettable views."
        ),

        "price": "PRICE",
        "per_tour": "per tour",
        "duration": "DURATION",
        "vehicle": "VEHICLE",
        "start_end": "START / END",
        "distance": "DISTANCE",
        "itinerary": "ITINERARY",
        "day": "DAY",
        "meals": "MEALS",
        "stay": "STAY",

        "day1_route": (
            "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • "
            "KOKALA • SHERKALA • AIRAKTY"
        ),

        "day1_text": (
            "Meet your guide at your hotel or the Aktau airport. "
            "First stop at the Karamsai canyon, then the underground "
            "mosque of Shakpak-Ata carved into a chalk cliff above "
            "the Caspian coast. Continue to the Torysh Valley, famous "
            "for its thousands of round stone concretions up to "
            "4 meters in diameter. Continue to Mount Sherkala with "
            "a short stop for photos, then drive along a dirt road "
            "to the Airakty Valley of Castles."
        ),

        "day1_meals": "Light snack, dinner on site",
        "day1_stay": "Tent under the stars",

        "day2_route": (
            "BOZZHYRA • BOKTY • KYZYLKUP"
        ),

        "day2_text": (
            "In the morning you head to the Bozzhyra tract for "
            "fantastic panoramic views formed by the remains of "
            "the ancient Tethys Ocean. Keep an eye on the weather "
            "and bring warm clothes — the climate can differ by "
            "10–15°C from Aktau. Next, visit Mount Bokty, a striped "
            "pyramid rising alone above the steppe, and the neighbouring "
            "Kyzylkup tract, where colourful layers of chalk and iron "
            "create a mesmerizing landscape. Return to Aktau at the "
            "end of the day."
        ),

        "day2_meals": "Breakfast, light lunch",
        "day2_stay": "Aktau, evening",

        "what_included": "WHAT'S INCLUDED",
        "additional": "ADDITIONAL",

        "include_transfer": "4×4 transfer",
        "include_experienced_guide": "Experienced guide",
        "include_entrance": "All entrance fees",
        "include_snacks": "Snacks & drinks",
        "include_tents": "Tents",
        "include_sleeping": "Sleeping bags & sleeping mats",
        "include_lighting": "Camp lighting",
        "include_camping": "Camping equipment",
        "include_refrigerator": "Refrigerator",
        "include_drone": "Drone footage",
        "include_photo": "Photo support",

        "additional_guide": "English-speaking guide",
        "on_request": "on request",
    },


    # =====================================================
    # CHINESE
    # =====================================================

    "zh": {

        "tours": "旅游线路",
        "about": "关于我们",
        "gallery": "画廊",
        "booking": "预订",
        "book": "立即预订",

        "hero_eyebrow": "原野自然 • 曼吉斯套",
        "hero_explore": "探索旅行",
        "hero_gallery": "查看画廊",

        "popular": "热门路线",
        "choose": "选择你的\n冒险之旅。",
        "discover": (
            "探索令人难忘的地方：沙漠峡谷、山脉、高原和里海。"
        ),

        "reserve": "立即预订",

        "discover_title": "探索曼吉斯套",
        "discover_text": (
            "探索曼吉斯套的原始自然风光——"
            "从传奇的博兹日拉悬崖，到无尽的沙漠和里海海岸。"
        ),

        "why": "为什么选择 MANGYSTAU TOUR",

        "benefit_1_title": "可靠的4×4",
        "benefit_1_text": (
            "为越野路线准备的舒适四驱车。"
        ),

        "benefit_2_title": "当地向导",
        "benefit_2_text": (
            "熟悉曼吉斯套每一个角落的当地向导。"
        ),

        "benefit_3_title": "舒适体验",
        "benefit_3_text": (
            "轻松旅行所需的一切都已准备好。"
        ),

        "benefit_4_title": "安全保障",
        "benefit_4_text": (
            "经过验证的路线和全程细致陪同。"
        ),

        "moments_label": "MANGYSTAU",
        "moments_title": "难忘的\n旅途瞬间。",
        "moments_text": (
            "这里的每一公里都像电影中的画面。"
        ),

        "ready": "准备好出发了吗？",
        "time": "是时候探索\n曼吉斯套了。",

        "booking_text": (
            "提交申请，我们的经理会联系您并帮助您选择合适的路线。"
        ),

        "name": "您的姓名",
        "name_placeholder": "请输入姓名",
        "phone": "电话 / WhatsApp",
        "tour_select": "选择旅游线路",
        "route_select": "选择路线",
        "guests": "游客人数",
        "comment": "备注",
        "comment_placeholder": "告诉我们您的旅行计划...",
        "send": "提交申请",
        "wild_nature": "原野自然。真实感受。",

        "reviews": "评价",
        "reviews_title": "旅行者的\n评价。",
        "reviews_text": (
            "来自探索过曼吉斯套的游客的真实体验。"
        ),

        "map_title": "在地图上\n探索曼吉斯套。",
        "map_text": (
            "在一张地图上探索曼吉斯套最著名的自然景观。"
        ),

        "tour_duration_label": "行程时间",
        "tour_transport": "交通",
        "tour_group": "团队",
        "tour_region": "地区",
        "one_day": "ONE DAY",

        "routes_title": "一日线路",

        "route_1": "伊贝克提赛 — 图兹拜尔",
        "route_2": "托雷什 — 图兹拜尔",
        "route_2_note": "下雨天气不前往图兹拜尔下部。",

        "route_3": (
            "卡帕姆赛 — 沙克帕克阿塔 — "
            "托雷什 — 科卡拉 — 舍尔卡拉 — 艾拉克特"
        ),

        "route_4": (
            "伊贝克提赛 — 克孜勒库普 — 博兹日拉"
        ),

        "route_5": (
            "克孜勒库普 — 博克特 — 博兹日拉"
        ),

        "route_5_note": "下雨天气不前往博克特。",

        "tour_price_note": "价格取决于所选择的路线。",

        "tour_includes": "费用包含",
        "include_4x4": "4×4越野车",
        "include_guide": "当地向导",
        "include_support": "全程路线陪同",
        "include_water": "饮用水",

        "tour_2day_title": "2天JEEP越野探险",

        "tour_2day_description": (
            "穿越曼吉斯套最具代表性的自然景观，"
            "体验越野探险、舒适旅程、安全保障和难忘的风景。"
        ),

        "price": "价格",
        "per_tour": "每团",
        "duration": "行程时间",
        "vehicle": "交通工具",
        "start_end": "开始 / 结束",
        "distance": "距离",
        "itinerary": "行程路线",
        "day": "天",
        "meals": "餐食",
        "stay": "住宿",

        "day1_route": (
            "阿克套 • 卡拉姆赛 • 沙克帕克阿塔 • 托雷什 • "
            "科卡拉 • 舍尔卡拉 • 艾拉克特"
        ),

        "day1_text": (
            "在您的酒店或阿克套机场与导游会合。"
            "第一站前往卡拉姆赛峡谷，随后参观沙克帕克阿塔地下清真寺，"
            "这座清真寺开凿于里海海岸上方的白垩悬崖之中。"
            "接着前往托雷什山谷，这里以数千个巨大的圆形石质结核而闻名，"
            "其中一些直径可达4米。随后前往舍尔卡拉山短暂停留拍照，"
            "再沿着土路前往艾拉克特城堡谷。"
        ),

        "day1_meals": "简单零食、现场晚餐",
        "day1_stay": "星空下的帐篷",

        "day2_route": (
            "博兹日拉 • 博克特 • 克孜勒库普"
        ),

        "day2_text": (
            "早晨前往博兹日拉地区，欣赏由古代特提斯海洋遗迹形成的"
            "壮丽全景。请关注天气并携带保暖衣物，因为这里的气候"
            "可能与阿克套相差10–15°C。随后参观博克特山，"
            "这是一座独立矗立在草原上的条纹金字塔形山峰。"
            "之后前往附近的克孜勒库普地区，白垩和铁矿形成的"
            "彩色岩层构成令人惊叹的景观。"
            "当天结束后返回阿克套。"
        ),

        "day2_meals": "早餐、简单午餐",
        "day2_stay": "阿克套，晚上",

        "what_included": "费用包含",
        "additional": "其他服务",

        "include_transfer": "4×4越野车接送",
        "include_experienced_guide": "经验丰富的导游",
        "include_entrance": "所有门票",
        "include_snacks": "零食和饮料",
        "include_tents": "帐篷",
        "include_sleeping": "睡袋和睡垫",
        "include_lighting": "营地照明",
        "include_camping": "露营设备",
        "include_refrigerator": "冰箱",
        "include_drone": "无人机拍摄",
        "include_photo": "摄影支持",

        "additional_guide": "英语导游",
        "on_request": "根据要求",
    },
}


# =========================================================
# ADDITIONAL LANGUAGES
# =========================================================

# Each language inherits any untranslated text from English,
# so all site sections remain visible while using local labels.
TRANSLATIONS["it"] = dict(
    TRANSLATIONS["en"],
    tours="Tour", about="Chi siamo", gallery="Galleria",
    booking="Prenotazione", book="Prenota", reserve="Prenota",
    reviews="Recensioni", name="Il tuo nome", phone="Telefono / WhatsApp",
    tour_select="Scegli un tour", route_select="Scegli un itinerario",
    guests="Numero di ospiti", comment="Commento", send="Invia richiesta",
    price="Prezzo", per_tour="per tour", duration="Durata",
    itinerary="Itinerario", back="Indietro",
)

TRANSLATIONS["fr"] = dict(
    TRANSLATIONS["en"],
    tours="Circuits", about="À propos", gallery="Galerie",
    booking="Réservation", book="Réserver", reserve="Réserver",
    reviews="Avis", name="Votre nom", phone="Téléphone / WhatsApp",
    tour_select="Choisissez un circuit", route_select="Choisissez un itinéraire",
    guests="Nombre de voyageurs", comment="Commentaire", send="Envoyer la demande",
    price="Prix", per_tour="par circuit", duration="Durée",
    itinerary="Itinéraire", back="Retour",
)

TRANSLATIONS["pl"] = dict(
    TRANSLATIONS["en"],
    tours="Wycieczki", about="O nas", gallery="Galeria",
    booking="Rezerwacja", book="Zarezerwuj", reserve="Zarezerwuj",
    reviews="Opinie", name="Twoje imię", phone="Telefon / WhatsApp",
    tour_select="Wybierz wycieczkę", route_select="Wybierz trasę",
    guests="Liczba gości", comment="Komentarz", send="Wyślij zgłoszenie",
    price="Cena", per_tour="za wycieczkę", duration="Czas trwania",
    itinerary="Trasa", back="Wstecz",
)

TRANSLATIONS["ja"] = dict(
    TRANSLATIONS["en"],
    tours="ツアー", about="私たちについて", gallery="ギャラリー",
    booking="予約", book="予約する", reserve="予約する",
    reviews="レビュー", name="お名前", phone="電話 / WhatsApp",
    tour_select="ツアーを選択", route_select="ルートを選択",
    guests="参加人数", comment="コメント", send="送信する",
    price="料金", per_tour="ツアーあたり", duration="所要時間",
    itinerary="旅程", back="戻る",
)

# Full landing-page copy for the additional languages.
TRANSLATIONS["it"].update({
    "hero_eyebrow": "NATURA SELVAGGIA • MANGYSTAU",
    "hero_explore": "Esplora i tour", "hero_gallery": "Guarda la galleria",
    "popular": "ITINERARI POPOLARI", "choose": "Scegli la tua\navventura.",
    "discover": "Scopri luoghi indimenticabili: canyon desertici, montagne, altopiani e il Mar Caspio.",
    "discover_title": "SCOPRI IL MANGYSTAU",
    "discover_text": "Esplora la natura selvaggia del Mangystau, dalle leggendarie scogliere di Bozzhyra ai deserti infiniti e alla costa del Mar Caspio.",
    "why": "PERCHÉ MANGYSTAU TOUR", "benefit_1_title": "Affidabili 4×4",
    "benefit_1_text": "Comodi fuoristrada preparati per gli itinerari.",
    "benefit_2_title": "Guide locali", "benefit_2_text": "Guide esperte che conoscono ogni angolo del Mangystau.",
    "benefit_3_title": "Comfort", "benefit_3_text": "Tutto il necessario per un viaggio senza pensieri.",
    "benefit_4_title": "Sicurezza", "benefit_4_text": "Itinerari verificati e assistenza attenta.",
    "moments_title": "Momenti\nindimenticabili.", "moments_text": "Qui ogni chilometro sembra una scena di un film.",
    "ready": "PRONTO PER IL VIAGGIO?", "time": "È il momento di scoprire\nil Mangystau.",
    "booking_text": "Lascia una richiesta: il nostro manager ti contatterà e ti aiuterà a scegliere l'itinerario.",
    "name_placeholder": "Inserisci il tuo nome", "comment_placeholder": "Raccontaci il tuo viaggio...",
    "wild_nature": "Natura selvaggia. Emozioni autentiche.", "reviews_title": "Recensioni dei\nviaggiatori.",
    "reviews_text": "Le impressioni degli ospiti che hanno già visitato il Mangystau.",
    "map_title": "SCOPRI IL MANGYSTAU\nSULLA MAPPA.", "map_text": "Esplora i luoghi naturali più famosi del Mangystau su un'unica mappa.",
})

TRANSLATIONS["fr"].update({
    "hero_eyebrow": "NATURE SAUVAGE • MANGYSTAU",
    "hero_explore": "Explorer les circuits", "hero_gallery": "Voir la galerie",
    "popular": "ITINÉRAIRES POPULAIRES", "choose": "Choisissez votre\naventure.",
    "discover": "Découvrez des lieux inoubliables : canyons désertiques, montagnes, plateaux et mer Caspienne.",
    "discover_title": "DÉCOUVREZ LE MANGYSTAU",
    "discover_text": "Explorez la nature sauvage du Mangystau, des falaises légendaires de Bozzhyra aux déserts infinis et à la côte de la mer Caspienne.",
    "why": "POURQUOI MANGYSTAU TOUR", "benefit_1_title": "4×4 fiables",
    "benefit_1_text": "Des véhicules tout-terrain confortables, préparés pour les itinéraires.",
    "benefit_2_title": "Guides locaux", "benefit_2_text": "Des guides expérimentés qui connaissent chaque recoin du Mangystau.",
    "benefit_3_title": "Confort", "benefit_3_text": "Tout le nécessaire pour voyager sans souci.",
    "benefit_4_title": "Sécurité", "benefit_4_text": "Des itinéraires vérifiés et un accompagnement attentif.",
    "moments_title": "Des moments\ninoubliables.", "moments_text": "Ici, chaque kilomètre ressemble à une scène de film.",
    "ready": "PRÊT À PARTIR ?", "time": "Il est temps de découvrir\nle Mangystau.",
    "booking_text": "Laissez une demande. Notre responsable vous contactera et vous aidera à choisir votre itinéraire.",
    "name_placeholder": "Entrez votre nom", "comment_placeholder": "Parlez-nous de votre voyage...",
    "wild_nature": "Nature sauvage. Émotions authentiques.", "reviews_title": "Avis des\nvoyageurs.",
    "reviews_text": "Les impressions des visiteurs qui ont déjà découvert le Mangystau.",
    "map_title": "DÉCOUVREZ LE MANGYSTAU\nSUR LA CARTE.", "map_text": "Explorez les sites naturels les plus célèbres du Mangystau sur une seule carte.",
})

TRANSLATIONS["pl"].update({
    "hero_eyebrow": "DZIKA PRZYRODA • MANGYSTAU",
    "hero_explore": "Odkryj wycieczki", "hero_gallery": "Zobacz galerię",
    "popular": "POPULARNE TRASY", "choose": "Wybierz swoją\nprzygodę.",
    "discover": "Odkryj niezapomniane miejsca: pustynne kaniony, góry, płaskowyże i Morze Kaspijskie.",
    "discover_title": "ODKRYJ MANGYSTAU",
    "discover_text": "Poznaj dziką przyrodę Mangystau — od legendarnych klifów Bozzhyry po bezkresne pustynie i wybrzeże Morza Kaspijskiego.",
    "why": "DLACZEGO MANGYSTAU TOUR", "benefit_1_title": "Niezawodne 4×4",
    "benefit_1_text": "Wygodne samochody terenowe przygotowane na każdą trasę.",
    "benefit_2_title": "Lokalni przewodnicy", "benefit_2_text": "Doświadczeni przewodnicy znający każdy zakątek Mangystau.",
    "benefit_3_title": "Komfort", "benefit_3_text": "Wszystko, czego potrzeba do beztroskiej podróży.",
    "benefit_4_title": "Bezpieczeństwo", "benefit_4_text": "Sprawdzone trasy i uważna opieka.",
    "moments_title": "Chwile,\nktóre zostają.", "moments_text": "Tutaj każdy kilometr wygląda jak kadr z filmu.",
    "ready": "GOTOWY NA PODRÓŻ?", "time": "Czas odkryć\nMangystau.",
    "booking_text": "Zostaw zgłoszenie. Nasz menedżer skontaktuje się z Tobą i pomoże wybrać trasę.",
    "name_placeholder": "Wpisz swoje imię", "comment_placeholder": "Opowiedz nam o swojej podróży...",
    "wild_nature": "Dzika przyroda. Prawdziwe emocje.", "reviews_title": "Opinie\npodróżników.",
    "reviews_text": "Wrażenia gości, którzy już odwiedzili Mangystau.",
    "map_title": "ODKRYJ MANGYSTAU\nNA MAPIE.", "map_text": "Odkryj na jednej mapie najpopularniejsze miejsca przyrodnicze Mangystau.",
})

TRANSLATIONS["ja"].update({
    "hero_eyebrow": "大自然 • マンギスタウ", "hero_explore": "ツアーを見る", "hero_gallery": "ギャラリーを見る",
    "popular": "人気のルート", "choose": "あなただけの\n冒険を選ぼう。",
    "discover": "砂漠の峡谷、山々、高原、カスピ海など、忘れられない場所を発見しましょう。",
    "discover_title": "マンギスタウを発見する", "discover_text": "伝説的なボズジラの断崖から果てしない砂漠、カスピ海沿岸まで、マンギスタウの大自然を探索しましょう。",
    "why": "MANGYSTAU TOURを選ぶ理由", "benefit_1_title": "信頼できる4×4",
    "benefit_1_text": "ルートに対応した快適な四輪駆動車。", "benefit_2_title": "現地ガイド",
    "benefit_2_text": "マンギスタウの隅々まで知る経験豊富なガイド。", "benefit_3_title": "快適さ",
    "benefit_3_text": "安心して旅を楽しむために必要なものを用意しています。", "benefit_4_title": "安全",
    "benefit_4_text": "確認済みのルートと丁寧なサポート。", "moments_title": "忘れられない\n瞬間。",
    "moments_text": "ここでは、すべての一キロが映画のワンシーンのようです。", "ready": "旅の準備はできましたか？",
    "time": "マンギスタウを発見する\n時間です。", "booking_text": "お申し込みください。担当者が連絡し、最適なルート選びをお手伝いします。",
    "name_placeholder": "お名前を入力", "comment_placeholder": "旅について教えてください...", "wild_nature": "大自然。本物の感動。",
    "reviews_title": "旅行者の\nレビュー。", "reviews_text": "マンギスタウを訪れたゲストの感想。",
    "map_title": "地図で\nマンギスタウを発見。", "map_text": "マンギスタウを代表する自然スポットを一つの地図で探索できます。",
})

# ===========================================================================
# ТОЛЫҚ АУДАРМА: IT / FR / PL / JA
# ---------------------------------------------------------------------------
# Бұрын бұл төрт тіл негізінен ағылшыншаға түсіп тұрған. Енді барлық
# интерфейс мәтіні аударылды.
#
# Жер атаулары (Бозжыра, Шеркала, Айрақты) аударылмайды — олар
# барлық тілде сол күйінде жазылады.
# ===========================================================================

TRANSLATIONS["it"].update({
    # --- жалпы ---
    "benefit_3_title": "Comfort",
    "moments_label": "MANGYSTAU",
    "tour_duration_label": "Durata",
    "tour_transport": "Trasporto",
    "tour_group": "Gruppo",
    "tour_region": "Regione",
    "one_day": "UN GIORNO",
    "routes_title": "Itinerari di un giorno",
    "route_1": "Ybykty-Sai — Tuzbair",
    "route_2": "Torysh — Tuzbair",
    "route_2_note": "Con la pioggia non scendiamo nella parte bassa di Tuzbair.",
    "route_3": "Kapamsai — Shakpak-Ata — Torysh — Kokala — Sherkala — Airakty",
    "route_4": "Ybykty-Sai — Kyzylkup — Bozzhyra",
    "route_5": "Kyzylkup — Bokty — Bozzhyra",
    "route_5_note": "Con la pioggia non si visita Bokty.",
    "tour_price_note": "Il prezzo dipende dall'itinerario scelto.",
    "tour_includes": "Il tour comprende",
    "include_4x4": "Fuoristrada 4×4",
    "include_guide": "Guida locale",
    "include_support": "Assistenza lungo il percorso",
    "include_water": "Acqua potabile",
    "tour_2day_title": "SPEDIZIONE IN JEEP DI 2 GIORNI",
    "tour_2day_description": "Avventura fuoristrada tra i paesaggi più iconici del Mangystau: comfort, sicurezza e panorami indimenticabili.",
    "per_tour": "per tour",
    "vehicle": "VEICOLO",
    "start_end": "INIZIO / FINE",
    "day": "GIORNO",
    "meals": "PASTI",
    "stay": "PERNOTTAMENTO",
    "day1_route": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • SHERKALA • AIRAKTY",
    "day1_text": "Incontro con la guida in hotel o all'aeroporto di Aktau. Prima sosta al canyon di Karamsai, poi la moschea sotterranea di Shakpak-Ata scavata nella roccia calcarea sopra la costa del Caspio. Si prosegue verso la valle di Torysh, famosa per le migliaia di concrezioni di pietra rotonde fino a 4 metri di diametro. Sosta fotografica al monte Sherkala e infine, lungo una pista sterrata, la Valle dei Castelli di Airakty.",
    "day1_meals": "Spuntino leggero, cena sul posto",
    "day1_stay": "Tenda sotto le stelle",
    "day2_route": "BOZZHYRA • BOKTY • KYZYLKUP",
    "day2_text": "Al mattino si parte per Bozzhyra, con panorami straordinari formati dai resti dell'antico oceano Tetide. Conviene portare indumenti caldi: il clima può differire di 10–15 °C rispetto ad Aktau. Poi il monte Bokty, una piramide striata che si erge solitaria sulla steppa, e il vicino Kyzylkup, dove strati colorati di gesso e ferro creano un paesaggio unico. Rientro ad Aktau in serata.",
    "day2_meals": "Colazione, pranzo leggero",
    "day2_stay": "Aktau, sera",
    "what_included": "COSA È INCLUSO",
    "additional": "SUPPLEMENTI",
    "include_transfer": "Transfer 4×4",
    "include_experienced_guide": "Guida esperta",
    "include_entrance": "Tutti i biglietti d'ingresso",
    "include_snacks": "Snack e bevande",
    "include_tents": "Tende",
    "include_sleeping": "Sacchi a pelo e materassini",
    "include_lighting": "Illuminazione del campo",
    "include_camping": "Attrezzatura da campeggio",
    "include_refrigerator": "Frigorifero",
    "include_drone": "Riprese con drone",
    "include_photo": "Servizio fotografico",
    "additional_guide": "Guida di lingua inglese",
    "on_request": "su richiesta",

    # --- навигация мен интерфейс ---
    "back_to_site": "Torna al sito",
    "menu": "Menu",
    "language": "Lingua",
    "close": "Chiudi",
    "skip": "Vai al contenuto",
    "email": "Email",
    "phone_placeholder": "700 000 00 00",
    "country_code": "Prefisso",
    "tour_date": "Data del tour",
    "guests_note": "Fino a 3 ospiti per gruppo. Dal 4º ospite si applica un supplemento.",
    "total_price": "Totale",
    "required_note": "I campi con * sono obbligatori.",
    "price_from": "A partire da",
    "price_on_request": "Prezzo su richiesta",
    "tour_label": "Tour",
    "view_tour": "Vedi il tour",
    "map_label": "Mappa",
    "route": "Percorso",
    "routes": "Percorsi",
    "days": "Giorni",
    "stop": "Tappa",
    "discover_mangystau": "Scopri il Mangystau",

    # --- пакеттер ---
    "package": "Pacchetto",
    "packages": "Pacchetti",
    "packages_title": "Scegli il pacchetto",
    "packages_text": "Stesso itinerario, diverso livello di comfort e di riprese.",
    "package_includes": "Include",
    "most_popular": "Il più scelto",
    "select_package": "Scegli",

    # --- брондау ---
    "booking_kicker": "Prenotazione",
    "booking_hero_lead": "Il tuo",
    "booking_hero_accent": "viaggio",
    "booking_hero_tail": "inizia qui",
    "booking_hero_text": "Scegli l'itinerario e prenota la tua esperienza privata nel Mangystau.",
    "private_tour": "Tour privato",
    "guests_1_3": "1–3 ospiti",
    "one_fixed_price": "Prezzo unico",
    "book_your_tour": "Prenota il tuo tour",
    "form_intro": "Compila i dati e scegli il percorso.",

    # --- хабарламалар ---
    "msg_ok": "Grazie! Abbiamo ricevuto la richiesta e ti contatteremo a breve.",
    "msg_name": "Inserisci il tuo nome.",
    "msg_phone": "Inserisci il numero di telefono.",
    "msg_email": "Inserisci un indirizzo email valido.",
    "msg_date": "Scegli la data del tour.",
    "msg_date_format": "Formato data non valido.",
    "msg_date_past": "Scegli una data futura.",
    "msg_date_far": "Scegli una data entro i prossimi 18 mesi.",
    "msg_tour": "Seleziona un tour dall'elenco.",
    "msg_package": "Seleziona un pacchetto.",
    "msg_guests": "Il numero di ospiti deve essere tra 1 e {max}.",
    "msg_groups": "Il numero di gruppi deve essere tra 1 e {max}.",
    "msg_route": "Scegli un percorso per questo tour.",

    # --- топтар мен қызметтер ---
    "group_note": "Un gruppo comprende fino a 3 ospiti. Dal 4º ospite si applica un supplemento in base alla durata del tour.",
    "groups": "Gruppi",
    "extra_guest_fee": "Supplemento ospite",
    "extra_guests": "Ospiti aggiuntivi",
    "extra_services": "Servizi extra",
    "extra_services_text": "Facoltativi, si aggiungono al totale. I servizi giornalieri si contano per ogni giorno del tour.",
    "services_price": "Servizi extra",
    "once": "una tantum",
    "per_day": "al giorno",
    "per_person": "a persona",
    "base_price": "Tour e pacchetto",
    "groups_label": "Numero di gruppi",
    "groups_note": "Un gruppo = un veicolo, fino a 3 ospiti. Un secondo gruppo raddoppia il prezzo.",
    "group_word": "gruppo",
    "groups_word": "gruppi",
    "up_to_guests": "fino a {n} ospiti",
    "guests_label": "Numero di ospiti",
    "guests_hint": "Fino a 3 per veicolo",

    # --- маршрут ---
    "distance_note": "circa",
    "rain_short": "Chiuso con la pioggia",
    "dress_short": "Abbigliamento coprente",
    "choose_route": "Scegli il percorso",
    "choose_route_text": "Un giorno, un percorso. Scegli quello che preferisci.",
    "route_label": "Percorso",
    "select_route": "Scegli il percorso",
    "book_this_route": "Prenota questo percorso",
    "rain_title": "Pioggia e forza maggiore",
    "rain_text": "Con la pioggia alcuni luoghi sono chiusi per sicurezza: Tuzbair, il monte Bokty e la parte bassa di Bozzhyra. La guida propone un'alternativa nello stesso giorno.",
    "dress_title": "Visita alle moschee",
    "dress_text": "Shakpak-Ata e Karaman-Ata sono moschee sotterranee ancora in uso. Si richiede abbigliamento coprente: spalle e ginocchia coperte. Per le donne è consigliato un foulard.",

    # --- шолу ---
    "overview": "Il tour in breve",
    "overview_text": "Tutto quello che serve sapere prima di partire.",
    "included_title": "Cosa è incluso",
    "extras_title": "Disponibile a pagamento",
    "start_point": "Aktau — hotel o aeroporto",
    "group_size": "1–3 ospiti per veicolo",
    "vehicle_type": "4×4 attrezzato",

    # --- қорытынды карточка ---
    "confirm_24h": "Conferma entro 24 ore",
    "pay_after": "Pagamento dopo la conferma",
    "tour_price_label": "Prezzo del tour",
    "your_booking": "La tua prenotazione",
    "pick_tour_first": "Scegli un tour per vedere i dettagli.",
    "summary_package": "Pacchetto",
    "summary_route": "Percorso",
    "summary_groups": "Gruppi",
    "summary_date": "Data",
    "summary_total": "Totale",
    "contacts_step": "Contatti",
    "trip_step": "Il tuo viaggio",
    "not_selected": "Non selezionato",
    "select_tour_hint": "Scegli dall'elenco",
    "sending": "Invio",
    "sent": "Richiesta inviata",

    # --- валюта мен карта ---
    "currency_note": "Indicativo, al cambio attuale",
    "currency": "Valuta",
    "all_points": "Tutti i luoghi",
    "map_filter": "Mostra il percorso di",
})


TRANSLATIONS["fr"].update({
    "benefit_3_title": "Confort",
    "moments_label": "MANGYSTAU",
    "tour_duration_label": "Durée",
    "tour_transport": "Transport",
    "tour_group": "Groupe",
    "tour_region": "Région",
    "one_day": "UN JOUR",
    "routes_title": "Itinéraires d'une journée",
    "route_1": "Ybykty-Saï — Touzbaïr",
    "route_2": "Torych — Touzbaïr",
    "route_2_note": "Par temps de pluie, nous ne descendons pas dans la partie basse de Touzbaïr.",
    "route_3": "Kapamsaï — Chakpak-Ata — Torych — Kokala — Cherkala — Aïrakty",
    "route_4": "Ybykty-Saï — Kyzylkoup — Bozzhyra",
    "route_5": "Kyzylkoup — Bokty — Bozzhyra",
    "route_5_note": "Par temps de pluie, Bokty n'est pas visité.",
    "tour_price_note": "Le prix dépend de l'itinéraire choisi.",
    "tour_includes": "Le circuit comprend",
    "include_4x4": "Véhicule tout-terrain 4×4",
    "include_guide": "Guide local",
    "include_support": "Accompagnement sur tout le parcours",
    "include_water": "Eau potable",
    "tour_2day_title": "EXPÉDITION EN JEEP DE 2 JOURS",
    "tour_2day_description": "Aventure tout-terrain à travers les paysages les plus emblématiques du Mangystau : confort, sécurité et panoramas inoubliables.",
    "per_tour": "par circuit",
    "vehicle": "VÉHICULE",
    "start_end": "DÉBUT / FIN",
    "day": "JOUR",
    "meals": "REPAS",
    "stay": "HÉBERGEMENT",
    "day1_route": "AKTAU • KARAMSAÏ • CHAKPAK-ATA • TORYCH • KOKALA • CHERKALA • AÏRAKTY",
    "day1_text": "Rencontre avec votre guide à l'hôtel ou à l'aéroport d'Aktau. Premier arrêt au canyon de Karamsaï, puis la mosquée souterraine de Chakpak-Ata creusée dans la falaise crayeuse au-dessus de la mer Caspienne. Direction la vallée de Torych, célèbre pour ses milliers de concrétions rocheuses rondes atteignant 4 mètres de diamètre. Arrêt photo au mont Cherkala, puis route de terre jusqu'à la vallée des Châteaux d'Aïrakty.",
    "day1_meals": "Collation, dîner sur place",
    "day1_stay": "Tente sous les étoiles",
    "day2_route": "BOZZHYRA • BOKTY • KYZYLKOUP",
    "day2_text": "Le matin, cap sur Bozzhyra et ses panoramas façonnés par les vestiges de l'ancien océan Téthys. Prévoyez des vêtements chauds : la température peut différer de 10 à 15 °C par rapport à Aktau. Ensuite, le mont Bokty, pyramide rayée dressée seule au-dessus de la steppe, puis Kyzylkoup, où les couches colorées de craie et de fer créent un paysage saisissant. Retour à Aktau en fin de journée.",
    "day2_meals": "Petit-déjeuner, déjeuner léger",
    "day2_stay": "Aktau, en soirée",
    "what_included": "CE QUI EST INCLUS",
    "additional": "EN SUPPLÉMENT",
    "include_transfer": "Transfert 4×4",
    "include_experienced_guide": "Guide expérimenté",
    "include_entrance": "Tous les droits d'entrée",
    "include_snacks": "En-cas et boissons",
    "include_tents": "Tentes",
    "include_sleeping": "Sacs de couchage et matelas",
    "include_lighting": "Éclairage du campement",
    "include_camping": "Matériel de camping",
    "include_refrigerator": "Réfrigérateur",
    "include_drone": "Prises de vue par drone",
    "include_photo": "Accompagnement photo",
    "additional_guide": "Guide anglophone",
    "on_request": "sur demande",

    "back_to_site": "Retour au site",
    "menu": "Menu",
    "language": "Langue",
    "close": "Fermer",
    "skip": "Aller au contenu",
    "email": "E-mail",
    "phone_placeholder": "700 000 00 00",
    "country_code": "Indicatif",
    "tour_date": "Date du circuit",
    "guests_note": "Jusqu'à 3 voyageurs par groupe. À partir du 4e, un supplément s'applique.",
    "total_price": "Total",
    "required_note": "Les champs marqués d'un * sont obligatoires.",
    "price_from": "À partir de",
    "price_on_request": "Prix sur demande",
    "tour_label": "Circuit",
    "view_tour": "Voir le circuit",
    "map_label": "Carte",
    "route": "Étape",
    "routes": "Étapes",
    "days": "Jours",
    "stop": "Arrêt",
    "discover_mangystau": "Découvrez le Mangystau",

    "package": "Formule",
    "packages": "Formules",
    "packages_title": "Choisissez votre formule",
    "packages_text": "Même itinéraire, niveau de confort et de prise de vue différent.",
    "package_includes": "Comprend",
    "most_popular": "Le plus choisi",
    "select_package": "Choisir",

    "booking_kicker": "Réservation",
    "booking_hero_lead": "Votre",
    "booking_hero_accent": "voyage",
    "booking_hero_tail": "commence ici",
    "booking_hero_text": "Choisissez votre itinéraire et réservez votre circuit privé au Mangystau.",
    "private_tour": "Circuit privé",
    "guests_1_3": "1–3 voyageurs",
    "one_fixed_price": "Prix unique",
    "book_your_tour": "Réservez votre circuit",
    "form_intro": "Remplissez vos informations et choisissez l'itinéraire.",

    "msg_ok": "Merci ! Nous avons bien reçu votre demande et vous recontacterons rapidement.",
    "msg_name": "Veuillez indiquer votre nom.",
    "msg_phone": "Veuillez indiquer votre numéro de téléphone.",
    "msg_email": "Veuillez saisir une adresse e-mail valide.",
    "msg_date": "Veuillez choisir la date du circuit.",
    "msg_date_format": "Format de date invalide.",
    "msg_date_past": "Veuillez choisir une date future.",
    "msg_date_far": "Veuillez choisir une date dans les 18 prochains mois.",
    "msg_tour": "Veuillez sélectionner un circuit dans la liste.",
    "msg_package": "Veuillez sélectionner une formule.",
    "msg_guests": "Le nombre de voyageurs doit être entre 1 et {max}.",
    "msg_groups": "Le nombre de groupes doit être entre 1 et {max}.",
    "msg_route": "Veuillez choisir un itinéraire pour ce circuit.",

    "group_note": "Un groupe compte jusqu'à 3 voyageurs. À partir du 4e, un supplément s'applique selon la durée du circuit.",
    "groups": "Groupes",
    "extra_guest_fee": "Supplément voyageur",
    "extra_guests": "Voyageurs supplémentaires",
    "extra_services": "Services supplémentaires",
    "extra_services_text": "Facultatifs, ajoutés au total. Les services journaliers sont comptés pour chaque jour du circuit.",
    "services_price": "Services supplémentaires",
    "once": "une fois",
    "per_day": "par jour",
    "per_person": "par personne",
    "base_price": "Circuit et formule",
    "groups_label": "Nombre de groupes",
    "groups_note": "Un groupe = un véhicule, jusqu'à 3 voyageurs. Un second groupe double le prix.",
    "group_word": "groupe",
    "groups_word": "groupes",
    "up_to_guests": "jusqu'à {n} voyageurs",
    "guests_label": "Nombre de voyageurs",
    "guests_hint": "Jusqu'à 3 par véhicule",

    "distance_note": "environ",
    "rain_short": "Fermé par temps de pluie",
    "dress_short": "Tenue couvrante exigée",
    "choose_route": "Choisissez votre itinéraire",
    "choose_route_text": "Un jour, un itinéraire. Choisissez celui qui vous plaît.",
    "route_label": "Itinéraire",
    "select_route": "Choisir l'itinéraire",
    "book_this_route": "Réserver cet itinéraire",
    "rain_title": "Pluie et force majeure",
    "rain_text": "Par temps de pluie, certains sites sont fermés pour des raisons de sécurité : Touzbaïr, le mont Bokty et la partie basse de Bozzhyra. Le guide propose alors une alternative le jour même.",
    "dress_title": "Visite des mosquées",
    "dress_text": "Chakpak-Ata et Karaman-Ata sont des mosquées souterraines toujours en activité. Une tenue couvrante est demandée : épaules et genoux couverts. Un foulard est recommandé pour les femmes.",

    "overview": "Aperçu du circuit",
    "overview_text": "Tout ce qu'il faut savoir avant le départ.",
    "included_title": "Ce qui est inclus",
    "extras_title": "Disponible en supplément",
    "start_point": "Aktau — hôtel ou aéroport",
    "group_size": "1–3 voyageurs par véhicule",
    "vehicle_type": "4×4 préparé",

    "confirm_24h": "Confirmation sous 24 heures",
    "pay_after": "Paiement après confirmation",
    "tour_price_label": "Prix du circuit",
    "your_booking": "Votre réservation",
    "pick_tour_first": "Choisissez un circuit pour voir les détails.",
    "summary_package": "Formule",
    "summary_route": "Itinéraire",
    "summary_groups": "Groupes",
    "summary_date": "Date",
    "summary_total": "Total",
    "contacts_step": "Coordonnées",
    "trip_step": "Votre voyage",
    "not_selected": "Non sélectionné",
    "select_tour_hint": "Choisir dans la liste",
    "sending": "Envoi",
    "sent": "Demande envoyée",

    "currency_note": "Approximatif, au taux actuel",
    "currency": "Devise",
    "all_points": "Tous les lieux",
    "map_filter": "Afficher l'itinéraire de",
})


TRANSLATIONS["pl"].update({
    "benefit_3_title": "Komfort",
    "moments_label": "MANGYSTAU",
    "tour_duration_label": "Czas trwania",
    "tour_transport": "Transport",
    "tour_group": "Grupa",
    "tour_region": "Region",
    "one_day": "JEDEN DZIEŃ",
    "routes_title": "Trasy jednodniowe",
    "route_1": "Ybykty-Saj — Tuzbair",
    "route_2": "Torysz — Tuzbair",
    "route_2_note": "Przy deszczowej pogodzie nie zjeżdżamy do dolnej części Tuzbairu.",
    "route_3": "Kapamsaj — Szakpak-Ata — Torysz — Kokala — Szerkala — Airakty",
    "route_4": "Ybykty-Saj — Kyzyłkup — Bozzhyra",
    "route_5": "Kyzyłkup — Bokty — Bozzhyra",
    "route_5_note": "Przy deszczowej pogodzie nie odwiedzamy Bokty.",
    "tour_price_note": "Cena zależy od wybranej trasy.",
    "tour_includes": "Wycieczka obejmuje",
    "include_4x4": "Samochód terenowy 4×4",
    "include_guide": "Lokalny przewodnik",
    "include_support": "Opieka na całej trasie",
    "include_water": "Woda pitna",
    "tour_2day_title": "2-DNIOWA WYPRAWA JEEPEM",
    "tour_2day_description": "Terenowa przygoda przez najbardziej charakterystyczne krajobrazy Mangystau — komfort, bezpieczeństwo i niezapomniane widoki.",
    "per_tour": "za wycieczkę",
    "vehicle": "POJAZD",
    "start_end": "START / META",
    "day": "DZIEŃ",
    "meals": "WYŻYWIENIE",
    "stay": "NOCLEG",
    "day1_route": "AKTAU • KARAMSAJ • SZAKPAK-ATA • TORYSZ • KOKALA • SZERKALA • AIRAKTY",
    "day1_text": "Spotkanie z przewodnikiem w hotelu lub na lotnisku w Aktau. Pierwszy przystanek w kanionie Karamsaj, następnie podziemny meczet Szakpak-Ata wykuty w kredowej skale nad brzegiem Morza Kaspijskiego. Dalej dolina Torysz, słynąca z tysięcy okrągłych konkrecji o średnicy do 4 metrów. Krótki postój na zdjęcia pod górą Szerkala, a na koniec droga gruntowa do Doliny Zamków Airakty.",
    "day1_meals": "Lekka przekąska, kolacja na miejscu",
    "day1_stay": "Namiot pod gwiazdami",
    "day2_route": "BOZZHYRA • BOKTY • KYZYŁKUP",
    "day2_text": "Rano wyruszamy do Bozzhyry, gdzie rozciągają się panoramy uformowane przez pozostałości dawnego oceanu Tetydy. Warto zabrać ciepłe ubranie — temperatura potrafi różnić się o 10–15 °C od Aktau. Następnie góra Bokty, pasiasta piramida wznosząca się samotnie nad stepem, oraz pobliski Kyzyłkup, gdzie kolorowe warstwy kredy i żelaza tworzą niezwykły krajobraz. Wieczorem powrót do Aktau.",
    "day2_meals": "Śniadanie, lekki obiad",
    "day2_stay": "Aktau, wieczorem",
    "what_included": "CO JEST WLICZONE",
    "additional": "DODATKOWO",
    "include_transfer": "Transfer 4×4",
    "include_experienced_guide": "Doświadczony przewodnik",
    "include_entrance": "Wszystkie bilety wstępu",
    "include_snacks": "Przekąski i napoje",
    "include_tents": "Namioty",
    "include_sleeping": "Śpiwory i maty",
    "include_lighting": "Oświetlenie obozu",
    "include_camping": "Sprzęt kempingowy",
    "include_refrigerator": "Lodówka",
    "include_drone": "Ujęcia z drona",
    "include_photo": "Obsługa fotograficzna",
    "additional_guide": "Przewodnik anglojęzyczny",
    "on_request": "na życzenie",

    "back_to_site": "Powrót na stronę",
    "menu": "Menu",
    "language": "Język",
    "close": "Zamknij",
    "skip": "Przejdź do treści",
    "email": "E-mail",
    "phone_placeholder": "700 000 00 00",
    "country_code": "Numer kierunkowy",
    "tour_date": "Data wyjazdu",
    "guests_note": "Do 3 gości w grupie. Od 4. gościa doliczana jest dopłata.",
    "total_price": "Razem",
    "required_note": "Pola oznaczone * są obowiązkowe.",
    "price_from": "Cena od",
    "price_on_request": "Cena na życzenie",
    "tour_label": "Wycieczka",
    "view_tour": "Zobacz wycieczkę",
    "map_label": "Mapa",
    "route": "Trasa",
    "routes": "Trasy",
    "days": "Dni",
    "stop": "Przystanek",
    "discover_mangystau": "Odkryj Mangystau",

    "package": "Pakiet",
    "packages": "Pakiety",
    "packages_title": "Wybierz pakiet",
    "packages_text": "Ta sama trasa, inny poziom komfortu i materiałów zdjęciowych.",
    "package_includes": "Zawiera",
    "most_popular": "Najczęściej wybierany",
    "select_package": "Wybierz",

    "booking_kicker": "Rezerwacja",
    "booking_hero_lead": "Twoja",
    "booking_hero_accent": "podróż",
    "booking_hero_tail": "zaczyna się tutaj",
    "booking_hero_text": "Wybierz trasę i zarezerwuj prywatną wyprawę po Mangystau.",
    "private_tour": "Wycieczka prywatna",
    "guests_1_3": "1–3 gości",
    "one_fixed_price": "Jedna stała cena",
    "book_your_tour": "Zarezerwuj wycieczkę",
    "form_intro": "Uzupełnij dane i wybierz trasę.",

    "msg_ok": "Dziękujemy! Otrzymaliśmy zgłoszenie i wkrótce się odezwiemy.",
    "msg_name": "Podaj swoje imię.",
    "msg_phone": "Podaj numer telefonu.",
    "msg_email": "Podaj poprawny adres e-mail.",
    "msg_date": "Wybierz datę wyjazdu.",
    "msg_date_format": "Nieprawidłowy format daty.",
    "msg_date_past": "Wybierz datę w przyszłości.",
    "msg_date_far": "Wybierz datę w ciągu najbliższych 18 miesięcy.",
    "msg_tour": "Wybierz wycieczkę z listy.",
    "msg_package": "Wybierz pakiet.",
    "msg_guests": "Liczba gości musi wynosić od 1 do {max}.",
    "msg_groups": "Liczba grup musi wynosić od 1 do {max}.",
    "msg_route": "Wybierz trasę dla tej wycieczki.",

    "group_note": "Jedna grupa to maksymalnie 3 gości. Od 4. gościa doliczana jest dopłata zależna od długości wycieczki.",
    "groups": "Grupy",
    "extra_guest_fee": "Dopłata za gościa",
    "extra_guests": "Dodatkowi goście",
    "extra_services": "Usługi dodatkowe",
    "extra_services_text": "Opcjonalne, doliczane do sumy. Usługi dzienne liczone są za każdy dzień wycieczki.",
    "services_price": "Usługi dodatkowe",
    "once": "jednorazowo",
    "per_day": "za dzień",
    "per_person": "za osobę",
    "base_price": "Wycieczka i pakiet",
    "groups_label": "Liczba grup",
    "groups_note": "Jedna grupa = jeden samochód, do 3 gości. Druga grupa podwaja cenę.",
    "group_word": "grupa",
    "groups_word": "grupy",
    "up_to_guests": "do {n} gości",
    "guests_label": "Liczba gości",
    "guests_hint": "Do 3 osób na samochód",

    "distance_note": "ok.",
    "rain_short": "Niedostępne podczas deszczu",
    "dress_short": "Wymagany zakryty strój",
    "choose_route": "Wybierz trasę",
    "choose_route_text": "Jeden dzień, jedna trasa. Wybierz tę, która najbardziej Ci odpowiada.",
    "route_label": "Trasa",
    "select_route": "Wybierz trasę",
    "book_this_route": "Zarezerwuj tę trasę",
    "rain_title": "Deszcz i siła wyższa",
    "rain_text": "Przy deszczowej pogodzie niektóre miejsca są zamknięte ze względów bezpieczeństwa: Tuzbair, góra Bokty i dolna część Bozzhyry. Przewodnik zaproponuje wtedy alternatywę tego samego dnia.",
    "dress_title": "Zwiedzanie meczetów",
    "dress_text": "Szakpak-Ata i Karaman-Ata to czynne meczety podziemne. Prosimy o zakryty strój: ramiona i kolana zasłonięte. Kobietom zalecamy chustę na głowę.",

    "overview": "O wycieczce",
    "overview_text": "Wszystko, co warto wiedzieć przed wyjazdem.",
    "included_title": "Co jest wliczone",
    "extras_title": "Dostępne za dopłatą",
    "start_point": "Aktau — hotel lub lotnisko",
    "group_size": "1–3 gości na samochód",
    "vehicle_type": "Przygotowany 4×4",

    "confirm_24h": "Potwierdzenie w ciągu 24 godzin",
    "pay_after": "Płatność po potwierdzeniu",
    "tour_price_label": "Cena wycieczki",
    "your_booking": "Twoja rezerwacja",
    "pick_tour_first": "Wybierz wycieczkę, aby zobaczyć szczegóły.",
    "summary_package": "Pakiet",
    "summary_route": "Trasa",
    "summary_groups": "Grupy",
    "summary_date": "Data",
    "summary_total": "Razem",
    "contacts_step": "Kontakt",
    "trip_step": "Twoja podróż",
    "not_selected": "Nie wybrano",
    "select_tour_hint": "Wybierz z listy",
    "sending": "Wysyłanie",
    "sent": "Zgłoszenie wysłane",

    "currency_note": "Orientacyjnie, po aktualnym kursie",
    "currency": "Waluta",
    "all_points": "Wszystkie miejsca",
    "map_filter": "Pokaż trasę",
})


TRANSLATIONS["ja"].update({
    "benefit_3_title": "快適さ",
    "moments_label": "マンギスタウ",
    "tour_duration_label": "所要日数",
    "tour_transport": "移動手段",
    "tour_group": "グループ",
    "tour_region": "地域",
    "one_day": "1日",
    "routes_title": "1日ルート",
    "route_1": "ウビクティ・サイ — トゥズバイル",
    "route_2": "トリシュ — トゥズバイル",
    "route_2_note": "雨天時はトゥズバイル下部へは下りません。",
    "route_3": "カパムサイ — シャクパク・アタ — トリシュ — ココラ — シェルカラ — アイラクティ",
    "route_4": "ウビクティ・サイ — クズルクプ — ボズジラ",
    "route_5": "クズルクプ — ボクティ — ボズジラ",
    "route_5_note": "雨天時はボクティには行きません。",
    "tour_price_note": "料金は選んだルートによって変わります。",
    "tour_includes": "ツアーに含まれるもの",
    "include_4x4": "4×4オフロード車",
    "include_guide": "現地ガイド",
    "include_support": "全行程のサポート",
    "include_water": "飲料水",
    "tour_2day_title": "2日間ジープ遠征",
    "tour_2day_description": "マンギスタウを代表する風景をめぐるオフロードの旅。快適さ、安全、そして忘れられない絶景。",
    "per_tour": "1ツアーあたり",
    "vehicle": "車両",
    "start_end": "出発 / 到着",
    "day": "日目",
    "meals": "食事",
    "stay": "宿泊",
    "day1_route": "アクタウ • カラムサイ • シャクパク・アタ • トリシュ • ココラ • シェルカラ • アイラクティ",
    "day1_text": "ホテルまたはアクタウ空港でガイドと合流します。最初にカラムサイ渓谷へ、続いてカスピ海を望む白亜の崖に彫られたシャクパク・アタ地下モスクを訪ねます。その後、直径4メートルにもなる丸い石の塊が点在するトリシュ渓谷へ。シェルカラ山で写真休憩をとり、未舗装路を進んでアイラクティの「城の谷」に到着します。",
    "day1_meals": "軽食、現地での夕食",
    "day1_stay": "星空の下のテント",
    "day2_route": "ボズジラ • ボクティ • クズルクプ",
    "day2_text": "朝、古代テチス海の名残が生んだ絶景で知られるボズジラへ向かいます。アクタウとは10〜15℃気温が違うことがあるため、暖かい服装をご用意ください。その後、草原にそびえる縞模様のピラミッド、ボクティ山へ。さらに白亜と鉄の地層が鮮やかな色を描くクズルクプを訪れ、夕方アクタウへ戻ります。",
    "day2_meals": "朝食、軽めの昼食",
    "day2_stay": "アクタウ、夕方",
    "what_included": "含まれるもの",
    "additional": "オプション",
    "include_transfer": "4×4送迎",
    "include_experienced_guide": "経験豊富なガイド",
    "include_entrance": "すべての入場料",
    "include_snacks": "軽食と飲み物",
    "include_tents": "テント",
    "include_sleeping": "寝袋とマット",
    "include_lighting": "キャンプ照明",
    "include_camping": "キャンプ用品",
    "include_refrigerator": "冷蔵庫",
    "include_drone": "ドローン撮影",
    "include_photo": "写真サポート",
    "additional_guide": "英語ガイド",
    "on_request": "リクエストに応じて",

    "back_to_site": "サイトに戻る",
    "menu": "メニュー",
    "language": "言語",
    "close": "閉じる",
    "skip": "本文へ移動",
    "email": "メールアドレス",
    "phone_placeholder": "700 000 00 00",
    "country_code": "国番号",
    "tour_date": "出発日",
    "guests_note": "1グループにつき3名まで。4名目からは追加料金がかかります。",
    "total_price": "合計",
    "required_note": "* の項目は必須です。",
    "price_from": "料金",
    "price_on_request": "料金はお問い合わせください",
    "tour_label": "ツアー",
    "view_tour": "ツアーを見る",
    "map_label": "地図",
    "route": "ルート",
    "routes": "ルート",
    "days": "日間",
    "stop": "立ち寄り",
    "discover_mangystau": "マンギスタウを発見する",

    "package": "プラン",
    "packages": "プラン",
    "packages_title": "プランを選ぶ",
    "packages_text": "ルートは同じ。快適さと撮影サービスのレベルが異なります。",
    "package_includes": "含まれるもの",
    "most_popular": "人気No.1",
    "select_package": "選ぶ",

    "booking_kicker": "予約",
    "booking_hero_lead": "あなたの",
    "booking_hero_accent": "旅",
    "booking_hero_tail": "はここから",
    "booking_hero_text": "ルートを選んで、マンギスタウのプライベートツアーを予約しましょう。",
    "private_tour": "プライベートツアー",
    "guests_1_3": "1〜3名",
    "one_fixed_price": "均一料金",
    "book_your_tour": "ツアーを予約する",
    "form_intro": "情報を入力し、ルートをお選びください。",

    "msg_ok": "ありがとうございます。リクエストを受け付けました。追ってご連絡します。",
    "msg_name": "お名前をご入力ください。",
    "msg_phone": "電話番号をご入力ください。",
    "msg_email": "有効なメールアドレスをご入力ください。",
    "msg_date": "出発日をお選びください。",
    "msg_date_format": "日付の形式が正しくありません。",
    "msg_date_past": "未来の日付をお選びください。",
    "msg_date_far": "今後18か月以内の日付をお選びください。",
    "msg_tour": "リストからツアーをお選びください。",
    "msg_package": "プランをお選びください。",
    "msg_guests": "人数は1〜{max}名の範囲でご指定ください。",
    "msg_groups": "グループ数は1〜{max}の範囲でご指定ください。",
    "msg_route": "このツアーのルートをお選びください。",

    "group_note": "1グループは3名までです。4名目からはツアーの日数に応じた追加料金がかかります。",
    "groups": "グループ",
    "extra_guest_fee": "追加人数料金",
    "extra_guests": "追加のお客様",
    "extra_services": "追加サービス",
    "extra_services_text": "任意です。合計に加算されます。日額サービスはツアーの日数分が計算されます。",
    "services_price": "追加サービス",
    "once": "1回のみ",
    "per_day": "1日あたり",
    "per_person": "1名あたり",
    "base_price": "ツアーとプラン",
    "groups_label": "グループ数",
    "groups_note": "1グループ＝1台、3名まで。2グループ目で料金は2倍になります。",
    "group_word": "グループ",
    "groups_word": "グループ",
    "up_to_guests": "{n}名まで",
    "guests_label": "人数",
    "guests_hint": "1台につき3名まで",

    "distance_note": "約",
    "rain_short": "雨天時は立ち入り不可",
    "dress_short": "肌を覆う服装が必要",
    "choose_route": "ルートを選ぶ",
    "choose_route_text": "1日に1ルート。お好みのルートをお選びください。",
    "route_label": "ルート",
    "select_route": "ルートを選択",
    "book_this_route": "このルートを予約する",
    "rain_title": "雨天と不可抗力について",
    "rain_text": "雨天時は安全のため、トゥズバイル、ボクティ山、ボズジラ下部へは立ち入れません。ガイドが同じ日に代わりの立ち寄り先をご案内します。",
    "dress_title": "モスクの見学について",
    "dress_text": "シャクパク・アタとカラマン・アタは現在も使われている地下モスクです。肩と膝が隠れる服装をお願いします。女性はスカーフをご用意ください。",

    "overview": "ツアー概要",
    "overview_text": "出発前に知っておきたいことをまとめました。",
    "included_title": "含まれるもの",
    "extras_title": "追加料金で利用可能",
    "start_point": "アクタウ — ホテルまたは空港",
    "group_size": "1台につき1〜3名",
    "vehicle_type": "整備済みの4×4",

    "confirm_24h": "24時間以内に確認のご連絡",
    "pay_after": "お支払いは確認後",
    "tour_price_label": "ツアー料金",
    "your_booking": "ご予約内容",
    "pick_tour_first": "ツアーを選ぶと詳細が表示されます。",
    "summary_package": "プラン",
    "summary_route": "ルート",
    "summary_groups": "グループ",
    "summary_date": "日付",
    "summary_total": "合計",
    "contacts_step": "連絡先",
    "trip_step": "ご旅行について",
    "not_selected": "未選択",
    "select_tour_hint": "リストから選択",
    "sending": "送信中",
    "sent": "リクエスト送信済み",

    "currency_note": "現在のレートによる概算です",
    "currency": "通貨",
    "all_points": "すべての場所",
    "map_filter": "ルートを表示",
})


# ===========================================================================
# БРОНДАУДЫҢ НӨМІРІ ЖӘНЕ ОДАН БАС ТАРТУ
# ---------------------------------------------------------------------------
# Клиент өтінім қалдырғанда нөмір алады (MTX7M53H6HM). Сол нөмірмен
# брондауын тауып, керек болса өзі бас тарта алады.
# ===========================================================================

TRANSLATIONS["en"].update({
    "bs_number": "Booking number",
    "bs_thanks_title": "Request received",
    "bs_thanks_text": "Save this number — you can use it to check or cancel your booking at any time.",
    "bs_find_title": "Find your booking",
    "bs_find_text": "Enter the booking number you received when you made the request.",
    "bs_find_button": "Find booking",
    "bs_find_placeholder": "MT…",
    "bs_not_found": "No booking was found with that number. Please check the number and try again.",
    "bs_details": "Booking details",
    "bs_status": "Status",
    "bs_cancel_title": "Need to cancel?",
    "bs_cancel_text": "You can cancel this booking yourself. We will be notified right away.",
    "bs_cancel_reason": "Reason (optional)",
    "bs_cancel_button": "Cancel booking",
    "bs_cancel_confirm": "Cancel this booking?",
    "bs_cancelled_title": "Booking cancelled",
    "bs_cancelled_text": "Your booking has been cancelled. If this was a mistake, contact us and we will restore it.",
    "bs_check_link": "Check a booking",
    "bs_new": "New",
    "bs_mail_sent": "We also sent the details to {email}. If you don't see the email, check your Spam folder.",
    "bs_in_work": "In progress",
    "bs_confirmed": "Confirmed",
    "bs_cancelled": "Cancelled",
    "bs_total": "Total",
    "bs_created": "Request date",
    "bs_tour": "Tour",
    "bs_route": "Route",
    "bs_package": "Package",
    "bs_guests": "Guests",
})

TRANSLATIONS["kz"].update({
    "bs_number": "Брондау нөмірі",
    "bs_thanks_title": "Өтінішіңіз қабылданды",
    "bs_thanks_text": "Осы нөмірді сақтап қойыңыз — кез келген уақытта брондауыңызды тексеріп, қажет болса бас тарта аласыз.",
    "bs_find_title": "Брондауыңызды табу",
    "bs_find_text": "Өтінім қалдырған кезде алған нөміріңізді енгізіңіз.",
    "bs_find_button": "Табу",
    "bs_find_placeholder": "MT…",
    "bs_not_found": "Мұндай нөмірмен брондау табылмады. Нөмірді тексеріп, қайта көріңіз.",
    "bs_details": "Брондау туралы",
    "bs_status": "Күйі",
    "bs_cancel_title": "Бас тарту керек пе?",
    "bs_cancel_text": "Брондаудан өзіңіз бас тарта аласыз. Бізге бірден хабар жетеді.",
    "bs_cancel_reason": "Себебі (міндетті емес)",
    "bs_cancel_button": "Брондаудан бас тарту",
    "bs_cancel_confirm": "Брондаудан бас тартасыз ба?",
    "bs_cancelled_title": "Брондау тоқтатылды",
    "bs_cancelled_text": "Брондауыңыз тоқтатылды. Егер бұл қателік болса, бізге хабарласыңыз — қайта қалпына келтіреміз.",
    "bs_check_link": "Брондауды тексеру",
    "bs_new": "Жаңа",
    "bs_mail_sent": "Мәліметті {email} поштасына да жібердік. Хат көрінбесе, «Спам» папкасын қараңыз.",
    "bs_in_work": "Қаралуда",
    "bs_confirmed": "Расталды",
    "bs_cancelled": "Тоқтатылды",
    "bs_total": "Жалпы сома",
    "bs_created": "Өтінім күні",
    "bs_tour": "Тур",
    "bs_route": "Бағыт",
    "bs_package": "Пакет",
    "bs_guests": "Қонақ саны",
})

TRANSLATIONS["ru"].update({
    "bs_number": "Номер заявки",
    "bs_thanks_title": "Заявка принята",
    "bs_thanks_text": "Сохраните этот номер — по нему вы в любой момент можете проверить или отменить бронирование.",
    "bs_find_title": "Найти бронирование",
    "bs_find_text": "Введите номер, который вы получили при оформлении заявки.",
    "bs_find_button": "Найти",
    "bs_find_placeholder": "MT…",
    "bs_not_found": "Бронирование с таким номером не найдено. Проверьте номер и попробуйте снова.",
    "bs_details": "О бронировании",
    "bs_status": "Статус",
    "bs_cancel_title": "Нужно отменить?",
    "bs_cancel_text": "Вы можете отменить бронирование сами — мы сразу получим уведомление.",
    "bs_cancel_reason": "Причина (необязательно)",
    "bs_cancel_button": "Отменить бронирование",
    "bs_cancel_confirm": "Отменить это бронирование?",
    "bs_cancelled_title": "Бронирование отменено",
    "bs_cancelled_text": "Ваше бронирование отменено. Если это произошло по ошибке — напишите нам, мы восстановим заявку.",
    "bs_check_link": "Проверить бронирование",
    "bs_new": "Новая",
    "bs_mail_sent": "Мы также отправили детали на {email}. Если письма нет, проверьте папку «Спам».",
    "bs_in_work": "В работе",
    "bs_confirmed": "Подтверждена",
    "bs_cancelled": "Отменена",
    "bs_total": "Сумма",
    "bs_created": "Дата заявки",
    "bs_tour": "Тур",
    "bs_route": "Маршрут",
    "bs_package": "Пакет",
    "bs_guests": "Гостей",
})

TRANSLATIONS["zh"].update({
    "bs_number": "预订编号",
    "bs_thanks_title": "已收到您的申请",
    "bs_thanks_text": "请保存此编号，您随时可以用它查询或取消预订。",
    "bs_find_title": "查询预订",
    "bs_find_text": "请输入您提交申请时收到的编号。",
    "bs_find_button": "查询",
    "bs_find_placeholder": "MT…",
    "bs_not_found": "未找到该编号的预订，请核对后重试。",
    "bs_details": "预订信息",
    "bs_status": "状态",
    "bs_cancel_title": "需要取消吗？",
    "bs_cancel_text": "您可以自行取消预订，我们会立即收到通知。",
    "bs_cancel_reason": "原因（可选）",
    "bs_cancel_button": "取消预订",
    "bs_cancel_confirm": "确定要取消此预订吗？",
    "bs_cancelled_title": "预订已取消",
    "bs_cancelled_text": "您的预订已取消。如果操作有误，请联系我们，我们会为您恢复。",
    "bs_check_link": "查询预订",
    "bs_new": "新申请",
    "bs_mail_sent": "我们也已将详情发送至 {email}。如未收到，请查看垃圾邮件文件夹。",
    "bs_in_work": "处理中",
    "bs_confirmed": "已确认",
    "bs_cancelled": "已取消",
    "bs_total": "总价",
    "bs_created": "申请日期",
    "bs_tour": "行程",
    "bs_route": "路线",
    "bs_package": "套餐",
    "bs_guests": "人数",
})

TRANSLATIONS["it"].update({
    "bs_number": "Numero di prenotazione",
    "bs_thanks_title": "Richiesta ricevuta",
    "bs_thanks_text": "Conserva questo numero: ti servirà per controllare o annullare la prenotazione in qualsiasi momento.",
    "bs_find_title": "Trova la tua prenotazione",
    "bs_find_text": "Inserisci il numero ricevuto al momento della richiesta.",
    "bs_find_button": "Cerca",
    "bs_find_placeholder": "MT…",
    "bs_not_found": "Nessuna prenotazione trovata con questo numero. Controlla e riprova.",
    "bs_details": "Dettagli della prenotazione",
    "bs_status": "Stato",
    "bs_cancel_title": "Devi annullare?",
    "bs_cancel_text": "Puoi annullare la prenotazione da solo: riceveremo subito una notifica.",
    "bs_cancel_reason": "Motivo (facoltativo)",
    "bs_cancel_button": "Annulla prenotazione",
    "bs_cancel_confirm": "Annullare questa prenotazione?",
    "bs_cancelled_title": "Prenotazione annullata",
    "bs_cancelled_text": "La tua prenotazione è stata annullata. Se è stato un errore, scrivici e la ripristineremo.",
    "bs_check_link": "Controlla prenotazione",
    "bs_new": "Nuova",
    "bs_mail_sent": "Abbiamo inviato i dettagli anche a {email}. Se non vedi l'email, controlla la cartella Spam.",
    "bs_in_work": "In lavorazione",
    "bs_confirmed": "Confermata",
    "bs_cancelled": "Annullata",
    "bs_total": "Totale",
    "bs_created": "Data della richiesta",
    "bs_tour": "Tour",
    "bs_route": "Percorso",
    "bs_package": "Pacchetto",
    "bs_guests": "Ospiti",
})

TRANSLATIONS["fr"].update({
    "bs_number": "Numéro de réservation",
    "bs_thanks_title": "Demande reçue",
    "bs_thanks_text": "Conservez ce numéro : il vous permet de vérifier ou d'annuler votre réservation à tout moment.",
    "bs_find_title": "Retrouver votre réservation",
    "bs_find_text": "Saisissez le numéro reçu lors de votre demande.",
    "bs_find_button": "Rechercher",
    "bs_find_placeholder": "MT…",
    "bs_not_found": "Aucune réservation trouvée avec ce numéro. Vérifiez et réessayez.",
    "bs_details": "Détails de la réservation",
    "bs_status": "Statut",
    "bs_cancel_title": "Besoin d'annuler ?",
    "bs_cancel_text": "Vous pouvez annuler vous-même : nous serons prévenus immédiatement.",
    "bs_cancel_reason": "Motif (facultatif)",
    "bs_cancel_button": "Annuler la réservation",
    "bs_cancel_confirm": "Annuler cette réservation ?",
    "bs_cancelled_title": "Réservation annulée",
    "bs_cancelled_text": "Votre réservation a été annulée. S'il s'agit d'une erreur, écrivez-nous et nous la rétablirons.",
    "bs_check_link": "Vérifier une réservation",
    "bs_new": "Nouvelle",
    "bs_mail_sent": "Nous avons aussi envoyé les détails à {email}. Si vous ne voyez pas l'e-mail, vérifiez vos spams.",
    "bs_in_work": "En cours",
    "bs_confirmed": "Confirmée",
    "bs_cancelled": "Annulée",
    "bs_total": "Total",
    "bs_created": "Date de la demande",
    "bs_tour": "Circuit",
    "bs_route": "Itinéraire",
    "bs_package": "Formule",
    "bs_guests": "Voyageurs",
})

TRANSLATIONS["pl"].update({
    "bs_number": "Numer rezerwacji",
    "bs_thanks_title": "Zgłoszenie przyjęte",
    "bs_thanks_text": "Zachowaj ten numer — w każdej chwili sprawdzisz nim lub anulujesz rezerwację.",
    "bs_find_title": "Znajdź swoją rezerwację",
    "bs_find_text": "Wpisz numer otrzymany przy składaniu zgłoszenia.",
    "bs_find_button": "Szukaj",
    "bs_find_placeholder": "MT…",
    "bs_not_found": "Nie znaleziono rezerwacji o takim numerze. Sprawdź numer i spróbuj ponownie.",
    "bs_details": "Szczegóły rezerwacji",
    "bs_status": "Status",
    "bs_cancel_title": "Chcesz anulować?",
    "bs_cancel_text": "Możesz anulować rezerwację samodzielnie — od razu otrzymamy powiadomienie.",
    "bs_cancel_reason": "Powód (opcjonalnie)",
    "bs_cancel_button": "Anuluj rezerwację",
    "bs_cancel_confirm": "Anulować tę rezerwację?",
    "bs_cancelled_title": "Rezerwacja anulowana",
    "bs_cancelled_text": "Twoja rezerwacja została anulowana. Jeśli to pomyłka, napisz do nas — przywrócimy zgłoszenie.",
    "bs_check_link": "Sprawdź rezerwację",
    "bs_new": "Nowa",
    "bs_mail_sent": "Szczegóły wysłaliśmy też na {email}. Jeśli nie widzisz wiadomości, sprawdź folder Spam.",
    "bs_in_work": "W trakcie",
    "bs_confirmed": "Potwierdzona",
    "bs_cancelled": "Anulowana",
    "bs_total": "Razem",
    "bs_created": "Data zgłoszenia",
    "bs_tour": "Wycieczka",
    "bs_route": "Trasa",
    "bs_package": "Pakiet",
    "bs_guests": "Goście",
})

TRANSLATIONS["ja"].update({
    "bs_number": "予約番号",
    "bs_thanks_title": "リクエストを受け付けました",
    "bs_thanks_text": "この番号を保存してください。いつでも予約の確認やキャンセルができます。",
    "bs_find_title": "予約を確認する",
    "bs_find_text": "リクエスト時に受け取った番号を入力してください。",
    "bs_find_button": "検索",
    "bs_find_placeholder": "MT…",
    "bs_not_found": "その番号の予約は見つかりませんでした。番号をご確認のうえ、もう一度お試しください。",
    "bs_details": "予約内容",
    "bs_status": "ステータス",
    "bs_cancel_title": "キャンセルしますか？",
    "bs_cancel_text": "ご自身でキャンセルできます。こちらにはすぐに通知が届きます。",
    "bs_cancel_reason": "理由（任意）",
    "bs_cancel_button": "予約をキャンセル",
    "bs_cancel_confirm": "この予約をキャンセルしますか？",
    "bs_cancelled_title": "予約をキャンセルしました",
    "bs_cancelled_text": "予約はキャンセルされました。お間違いの場合はご連絡ください。元に戻します。",
    "bs_check_link": "予約の確認",
    "bs_new": "新規",
    "bs_mail_sent": "詳細を {email} にもお送りしました。届かない場合は迷惑メールフォルダをご確認ください。",
    "bs_in_work": "対応中",
    "bs_confirmed": "確定",
    "bs_cancelled": "キャンセル済み",
    "bs_total": "合計",
    "bs_created": "リクエスト日",
    "bs_tour": "ツアー",
    "bs_route": "ルート",
    "bs_package": "プラン",
    "bs_guests": "参加人数",
})



# ===========================================================================
# САЙТТАҒЫ ЧАТ
# ===========================================================================

TRANSLATIONS["en"].update({
    "chat_open": "Chat with us",
    "chat_title": "Chat with us",
    "chat_sub": "We usually reply within a few minutes",
    "chat_hello": "Hi! Ask us anything about the tours, dates or prices — we'll answer right here.",
    "chat_name": "Your name",
    "chat_placeholder": "Write a message…",
    "chat_send": "Send",
    "chat_close": "Close",
    "chat_you": "You",
    "chat_error": "Message not sent. Please try again.",
    "chat_slow": "Just a moment before sending again.",
    "chat_sending": "Sending…",
})

TRANSLATIONS["kz"].update({
    "chat_open": "Бізбен сөйлесу",
    "chat_title": "Бізбен сөйлесу",
    "chat_sub": "Әдетте бірнеше минутта жауап береміз",
    "chat_hello": "Сәлем! Турлар, күндер мен бағалар туралы не сұрасаңыз да — осы жерде жауап береміз.",
    "chat_name": "Атыңыз",
    "chat_placeholder": "Хабар жазыңыз…",
    "chat_send": "Жіберу",
    "chat_close": "Жабу",
    "chat_you": "Сіз",
    "chat_error": "Хабар жіберілмеді. Қайта көріңіз.",
    "chat_slow": "Сәл күте тұрыңыз.",
    "chat_sending": "Жіберілуде…",
})

TRANSLATIONS["ru"].update({
    "chat_open": "Написать нам",
    "chat_title": "Напишите нам",
    "chat_sub": "Обычно отвечаем в течение нескольких минут",
    "chat_hello": "Здравствуйте! Спрашивайте о турах, датах и ценах — ответим прямо здесь.",
    "chat_name": "Ваше имя",
    "chat_placeholder": "Напишите сообщение…",
    "chat_send": "Отправить",
    "chat_close": "Закрыть",
    "chat_you": "Вы",
    "chat_error": "Сообщение не отправлено. Попробуйте ещё раз.",
    "chat_slow": "Подождите немного перед следующим сообщением.",
    "chat_sending": "Отправляем…",
})

TRANSLATIONS["zh"].update({
    "chat_open": "在线咨询",
    "chat_title": "在线咨询",
    "chat_sub": "我们通常几分钟内回复",
    "chat_hello": "您好！关于行程、日期或价格有任何问题，都可以在这里问我们。",
    "chat_name": "您的姓名",
    "chat_placeholder": "输入消息…",
    "chat_send": "发送",
    "chat_close": "关闭",
    "chat_you": "您",
    "chat_error": "消息未能发送，请重试。",
    "chat_slow": "请稍等片刻再发送。",
    "chat_sending": "发送中…",
})

TRANSLATIONS["it"].update({
    "chat_open": "Scrivici",
    "chat_title": "Scrivici",
    "chat_sub": "Di solito rispondiamo in pochi minuti",
    "chat_hello": "Ciao! Chiedici tutto su tour, date e prezzi — ti rispondiamo qui.",
    "chat_name": "Il tuo nome",
    "chat_placeholder": "Scrivi un messaggio…",
    "chat_send": "Invia",
    "chat_close": "Chiudi",
    "chat_you": "Tu",
    "chat_error": "Messaggio non inviato. Riprova.",
    "chat_slow": "Attendi un momento prima di inviare di nuovo.",
    "chat_sending": "Invio…",
})

TRANSLATIONS["fr"].update({
    "chat_open": "Écrivez-nous",
    "chat_title": "Écrivez-nous",
    "chat_sub": "Nous répondons généralement en quelques minutes",
    "chat_hello": "Bonjour ! Posez-nous vos questions sur les circuits, les dates ou les prix — nous répondons ici.",
    "chat_name": "Votre nom",
    "chat_placeholder": "Écrivez un message…",
    "chat_send": "Envoyer",
    "chat_close": "Fermer",
    "chat_you": "Vous",
    "chat_error": "Message non envoyé. Réessayez.",
    "chat_slow": "Patientez un instant avant d'envoyer à nouveau.",
    "chat_sending": "Envoi…",
})

TRANSLATIONS["pl"].update({
    "chat_open": "Napisz do nas",
    "chat_title": "Napisz do nas",
    "chat_sub": "Zwykle odpowiadamy w kilka minut",
    "chat_hello": "Cześć! Pytaj o wycieczki, terminy i ceny — odpowiemy tutaj.",
    "chat_name": "Twoje imię",
    "chat_placeholder": "Napisz wiadomość…",
    "chat_send": "Wyślij",
    "chat_close": "Zamknij",
    "chat_you": "Ty",
    "chat_error": "Wiadomość nie została wysłana. Spróbuj ponownie.",
    "chat_slow": "Poczekaj chwilę przed kolejną wiadomością.",
    "chat_sending": "Wysyłanie…",
})

TRANSLATIONS["ja"].update({
    "chat_open": "チャットで相談",
    "chat_title": "チャットで相談",
    "chat_sub": "通常数分以内に返信します",
    "chat_hello": "こんにちは！ツアー・日程・料金など、何でもこちらでお尋ねください。",
    "chat_name": "お名前",
    "chat_placeholder": "メッセージを入力…",
    "chat_send": "送信",
    "chat_close": "閉じる",
    "chat_you": "あなた",
    "chat_error": "送信できませんでした。もう一度お試しください。",
    "chat_slow": "少し待ってから送信してください。",
    "chat_sending": "送信中…",
})



# ===========================================================================
# ЧАТТЫҢ АВТОМАТТЫ СҰРАҚТАРЫ
# ===========================================================================

TRANSLATIONS["en"].update({
    "dp_choose": "Choose a date",
    "cq_name": "Hi! I'm the Mangystau Tour assistant. A few quick questions and our manager will have everything ready.\n\nWhat's your name?",
    "cq_nice": "Nice to meet you",
    "cq_tour": "Which tour are you interested in?",
    "cq_tour_1": "1 day",
    "cq_tour_2": "2–3 days",
    "cq_tour_3": "4–6 days",
    "cq_unsure": "Not sure yet",
    "cq_date": "When would you like to go?",
    "cq_date_1": "This month",
    "cq_date_2": "Next month",
    "cq_date_3": "Later",
    "cq_guests": "How many people?",
    "cq_guests_1": "1–2",
    "cq_guests_2": "3–4",
    "cq_guests_3": "5–6",
    "cq_guests_4": "7 or more",
    "cq_contact": "Leave a phone number or WhatsApp so we can reach you.",
    "cq_later": "I'll say later",
    "cq_email": "And your email? If you leave the site, our reply will reach you there.",
    "cq_done": "Thank you! Our manager will reply here shortly. You can keep writing — we read everything.",
})

TRANSLATIONS["kz"].update({
    "dp_choose": "Күнді таңдаңыз",
    "cq_name": "Сәлем! Мен Mangystau Tour көмекшісімін. Бірер сұрақ қойсам, менеджерге бәрі дайын күйінде барады.\n\nАтыңыз кім?",
    "cq_nice": "Танысқаныма қуаныштымын",
    "cq_tour": "Қандай турға қызығасыз?",
    "cq_tour_1": "1 күндік",
    "cq_tour_2": "2–3 күндік",
    "cq_tour_3": "4–6 күндік",
    "cq_unsure": "Әлі білмеймін",
    "cq_date": "Қашан барғыңыз келеді?",
    "cq_date_1": "Осы айда",
    "cq_date_2": "Келесі айда",
    "cq_date_3": "Кейінірек",
    "cq_guests": "Неше адам боласыздар?",
    "cq_guests_1": "1–2",
    "cq_guests_2": "3–4",
    "cq_guests_3": "5–6",
    "cq_guests_4": "7-ден көп",
    "cq_contact": "Нөміріңізді немесе WhatsApp-ыңызды жазыңыз — хабарласамыз.",
    "cq_later": "Кейін айтамын",
    "cq_email": "Email-іңізді де жазыңызшы. Сайттан шығып кетсеңіз, жауабымыз сол жерге барады.",
    "cq_done": "Рақмет! Менеджер жақын арада осы жерде жауап береді. Жаза беріңіз — бәрін оқимыз.",
})

TRANSLATIONS["ru"].update({
    "dp_choose": "Выберите дату",
    "cq_name": "Здравствуйте! Я помощник Mangystau Tour. Задам пару вопросов — и менеджер получит всё сразу.\n\nКак вас зовут?",
    "cq_nice": "Очень приятно",
    "cq_tour": "Какой тур вас интересует?",
    "cq_tour_1": "1 день",
    "cq_tour_2": "2–3 дня",
    "cq_tour_3": "4–6 дней",
    "cq_unsure": "Пока не знаю",
    "cq_date": "Когда хотите поехать?",
    "cq_date_1": "В этом месяце",
    "cq_date_2": "В следующем месяце",
    "cq_date_3": "Позже",
    "cq_guests": "Сколько человек?",
    "cq_guests_1": "1–2",
    "cq_guests_2": "3–4",
    "cq_guests_3": "5–6",
    "cq_guests_4": "7 и больше",
    "cq_contact": "Оставьте номер или WhatsApp — мы свяжемся с вами.",
    "cq_later": "Скажу позже",
    "cq_email": "И ваш email? Если вы закроете сайт, наш ответ придёт туда.",
    "cq_done": "Спасибо! Менеджер ответит здесь в ближайшее время. Пишите — мы всё читаем.",
})

TRANSLATIONS["zh"].update({
    "dp_choose": "选择日期",
    "cq_name": "您好！我是 Mangystau Tour 的助手。几个简单问题，经理就能掌握全部信息。\n\n请问您怎么称呼？",
    "cq_nice": "很高兴认识您",
    "cq_tour": "您对哪种行程感兴趣？",
    "cq_tour_1": "1 天",
    "cq_tour_2": "2–3 天",
    "cq_tour_3": "4–6 天",
    "cq_unsure": "还没决定",
    "cq_date": "您想什么时候出发？",
    "cq_date_1": "本月",
    "cq_date_2": "下个月",
    "cq_date_3": "以后",
    "cq_guests": "一共几位？",
    "cq_guests_1": "1–2",
    "cq_guests_2": "3–4",
    "cq_guests_3": "5–6",
    "cq_guests_4": "7 位以上",
    "cq_contact": "请留下电话或 WhatsApp，我们会联系您。",
    "cq_later": "稍后再说",
    "cq_email": "您的邮箱是？如果您离开网站，我们会把回复发到邮箱。",
    "cq_done": "谢谢！客服稍后会在这里回复您。您可以继续留言，我们都会看到。",
})

TRANSLATIONS["it"].update({
    "dp_choose": "Scegli una data",
    "cq_name": "Ciao! Sono l'assistente di Mangystau Tour. Poche domande e il nostro referente avrà tutto pronto.\n\nCome ti chiami?",
    "cq_nice": "Piacere di conoscerti",
    "cq_tour": "Quale tour ti interessa?",
    "cq_tour_1": "1 giorno",
    "cq_tour_2": "2–3 giorni",
    "cq_tour_3": "4–6 giorni",
    "cq_unsure": "Non lo so ancora",
    "cq_date": "Quando vorresti partire?",
    "cq_date_1": "Questo mese",
    "cq_date_2": "Il mese prossimo",
    "cq_date_3": "Più avanti",
    "cq_guests": "Quante persone?",
    "cq_guests_1": "1–2",
    "cq_guests_2": "3–4",
    "cq_guests_3": "5–6",
    "cq_guests_4": "7 o più",
    "cq_contact": "Lascia un numero o WhatsApp, ti ricontattiamo.",
    "cq_later": "Lo dico dopo",
    "cq_email": "E la tua email? Se lasci il sito, ti risponderemo lì.",
    "cq_done": "Grazie! Il nostro referente ti risponderà qui a breve. Scrivi pure, leggiamo tutto.",
})

TRANSLATIONS["fr"].update({
    "dp_choose": "Choisissez une date",
    "cq_name": "Bonjour ! Je suis l'assistant de Mangystau Tour. Quelques questions et notre conseiller aura tout sous la main.\n\nComment vous appelez-vous ?",
    "cq_nice": "Enchanté",
    "cq_tour": "Quel circuit vous intéresse ?",
    "cq_tour_1": "1 jour",
    "cq_tour_2": "2–3 jours",
    "cq_tour_3": "4–6 jours",
    "cq_unsure": "Je ne sais pas encore",
    "cq_date": "Quand souhaitez-vous partir ?",
    "cq_date_1": "Ce mois-ci",
    "cq_date_2": "Le mois prochain",
    "cq_date_3": "Plus tard",
    "cq_guests": "Combien de personnes ?",
    "cq_guests_1": "1–2",
    "cq_guests_2": "3–4",
    "cq_guests_3": "5–6",
    "cq_guests_4": "7 ou plus",
    "cq_contact": "Laissez un numéro ou WhatsApp, nous vous recontactons.",
    "cq_later": "Je le dirai plus tard",
    "cq_email": "Et votre e-mail ? Si vous quittez le site, notre réponse vous y attendra.",
    "cq_done": "Merci ! Notre équipe vous répondra ici très vite. Écrivez-nous, nous lisons tout.",
})

TRANSLATIONS["pl"].update({
    "dp_choose": "Wybierz datę",
    "cq_name": "Cześć! Jestem asystentem Mangystau Tour. Kilka pytań i nasz menedżer będzie miał wszystko gotowe.\n\nJak masz na imię?",
    "cq_nice": "Miło mi",
    "cq_tour": "Która wycieczka Cię interesuje?",
    "cq_tour_1": "1 dzień",
    "cq_tour_2": "2–3 dni",
    "cq_tour_3": "4–6 dni",
    "cq_unsure": "Jeszcze nie wiem",
    "cq_date": "Kiedy chcesz pojechać?",
    "cq_date_1": "W tym miesiącu",
    "cq_date_2": "W przyszłym miesiącu",
    "cq_date_3": "Później",
    "cq_guests": "Ile osób?",
    "cq_guests_1": "1–2",
    "cq_guests_2": "3–4",
    "cq_guests_3": "5–6",
    "cq_guests_4": "7 lub więcej",
    "cq_contact": "Zostaw numer lub WhatsApp — odezwiemy się.",
    "cq_later": "Powiem później",
    "cq_email": "A Twój e-mail? Jeśli opuścisz stronę, tam wyślemy odpowiedź.",
    "cq_done": "Dziękujemy! Nasz opiekun odpowie tutaj wkrótce. Pisz śmiało — czytamy wszystko.",
})

TRANSLATIONS["ja"].update({
    "dp_choose": "日付を選択",
    "cq_name": "こんにちは！Mangystau Tour のアシスタントです。いくつか質問させていただくと、担当者がすぐに対応できます。\n\nお名前を教えてください。",
    "cq_nice": "よろしくお願いします",
    "cq_tour": "どのツアーにご興味がありますか？",
    "cq_tour_1": "1日",
    "cq_tour_2": "2〜3日",
    "cq_tour_3": "4〜6日",
    "cq_unsure": "まだ決めていません",
    "cq_date": "いつ頃のご出発をお考えですか？",
    "cq_date_1": "今月",
    "cq_date_2": "来月",
    "cq_date_3": "もっと先",
    "cq_guests": "何名様ですか？",
    "cq_guests_1": "1〜2名",
    "cq_guests_2": "3〜4名",
    "cq_guests_3": "5〜6名",
    "cq_guests_4": "7名以上",
    "cq_contact": "お電話番号か WhatsApp をお知らせください。こちらからご連絡します。",
    "cq_later": "後で伝えます",
    "cq_email": "メールアドレスもお知らせください。サイトを離れても、返信をメールでお届けします。",
    "cq_done": "ありがとうございます！担当者がまもなくこちらで返信します。お気軽にお書きください。",
})



# ===========================================================================
# ТУРҒА ДАЙЫНДЫҚ ЖӘНЕ КЕРІ САНАҚ
# ===========================================================================

TRANSLATIONS["en"].update({
    "cd_word_1": "day",
    "cd_word_2": "days",
    "cd_word_5": "days",
    "cd_until": "to go",
    "cd_today": "Your tour is today",
    "cd_tomorrow": "Your tour is tomorrow",
    "cd_past": "This tour has already taken place",
    "prep_title": "Before you go",
    "prep_text": "The desert is far from towns. A short list so nothing catches you out.",
    "prep_items": "Closed, comfortable shoes — there is loose stone and sand everywhere\n"
                  "A warm jacket or fleece: out in the desert it can be 10–15 °C colder than in Aktau\n"
                  "Sunscreen, a hat and sunglasses\n"
                  "Cash in tenge — there are no shops or ATMs along the route\n"
                  "A power bank: no electricity and almost no signal\n"
                  "Your own medication, if you take any\n"
                  "A camera or a charged phone — there is a lot to photograph",
    "prep_items_long": "Warm clothes for the night — it gets cold after sunset\n"
                       "A change of clothes and a towel\n"
                       "Wet wipes — there is no shower on the route\n"
                       "A head torch",
    "weather_title": "Weather on your tour day",
    "weather_note": "Forecast for the Mangystau region",
})

TRANSLATIONS["kz"].update({
    "cd_word_1": "күн",
    "cd_word_2": "күн",
    "cd_word_5": "күн",
    "cd_until": "қалды",
    "cd_today": "Тур бүгін",
    "cd_tomorrow": "Тур ертең",
    "cd_past": "Бұл тур өтіп кетті",
    "prep_title": "Турға дайындық",
    "prep_text": "Шөл дала қаладан алыс. Ештеңе күтпеген жерден шықпас үшін қысқа тізім.",
    "prep_items": "Жабық, ыңғайлы аяқкиім — жол бойы тас пен құм\n"
                  "Жылы күрте немесе флис: далада Ақтаудан 10–15 °C суық болуы мүмкін\n"
                  "Күннен қорғайтын крем, бас киім, көзілдірік\n"
                  "Қолма-қол теңге — жолда дүкен де, банкомат та жоқ\n"
                  "Повербанк: ток жоқ, байланыс та әрең\n"
                  "Қабылдайтын дәріңіз болса, өзіңізбен алыңыз\n"
                  "Фотоаппарат немесе зарядталған телефон — түсіретін жер көп",
    "prep_items_long": "Түнге жылы киім — күн батқан соң салқындайды\n"
                       "Ауыстыратын киім және сүлгі\n"
                       "Дымқыл майлық — жолда душ жоқ\n"
                       "Маңдай шам",
    "weather_title": "Тур күніндегі ауа райы",
    "weather_note": "Маңғыстау облысы бойынша болжам",
})

TRANSLATIONS["ru"].update({
    "cd_word_1": "день",
    "cd_word_2": "дня",
    "cd_word_5": "дней",
    "cd_until": "до тура",
    "cd_today": "Тур сегодня",
    "cd_tomorrow": "Тур завтра",
    "cd_past": "Этот тур уже прошёл",
    "prep_title": "Подготовка к туру",
    "prep_text": "Пустыня далеко от городов. Короткий список, чтобы ничего не застало врасплох.",
    "prep_items": "Закрытая удобная обувь — всюду камень и песок\n"
                  "Тёплая куртка или флис: в пустыне бывает на 10–15 °C холоднее, чем в Актау\n"
                  "Крем от солнца, головной убор, очки\n"
                  "Наличные в тенге — по маршруту нет ни магазинов, ни банкоматов\n"
                  "Повербанк: электричества нет, связь почти не ловит\n"
                  "Свои лекарства, если вы их принимаете\n"
                  "Фотоаппарат или заряженный телефон — снимать будет что",
    "prep_items_long": "Тёплая одежда на ночь — после заката холодает\n"
                       "Сменная одежда и полотенце\n"
                       "Влажные салфетки — душа на маршруте нет\n"
                       "Налобный фонарик",
    "weather_title": "Погода в день тура",
    "weather_note": "Прогноз по Мангистауской области",
})

TRANSLATIONS["zh"].update({
    "cd_word_1": "天",
    "cd_word_2": "天",
    "cd_word_5": "天",
    "cd_until": "后出发",
    "cd_today": "今天出发",
    "cd_tomorrow": "明天出发",
    "cd_past": "此行程已结束",
    "prep_title": "出行准备",
    "prep_text": "沙漠远离城镇。请对照这份清单，以免措手不及。",
    "prep_items": "包头舒适的鞋子——沿途都是碎石和沙子\n"
                  "保暖外套或抓绒衣：沙漠里可能比阿克套低 10–15 °C\n"
                  "防晒霜、帽子和墨镜\n"
                  "坚戈现金——沿途没有商店和取款机\n"
                  "充电宝：没有电源，信号也很弱\n"
                  "您常用的药品\n"
                  "相机或充满电的手机——值得拍的地方很多",
    "prep_items_long": "夜间保暖衣物——日落后会变冷\n"
                       "换洗衣物和毛巾\n"
                       "湿巾——路线上没有淋浴\n"
                       "头灯",
    "weather_title": "出行当天天气",
    "weather_note": "曼格斯套州天气预报",
})

TRANSLATIONS["it"].update({
    "cd_word_1": "giorno",
    "cd_word_2": "giorni",
    "cd_word_5": "giorni",
    "cd_until": "al viaggio",
    "cd_today": "Il tour è oggi",
    "cd_tomorrow": "Il tour è domani",
    "cd_past": "Questo tour si è già svolto",
    "prep_title": "Prima di partire",
    "prep_text": "Il deserto è lontano dai centri abitati. Una lista breve per non farsi cogliere impreparati.",
    "prep_items": "Scarpe chiuse e comode — ovunque pietre e sabbia\n"
                  "Giacca calda o pile: nel deserto può fare 10–15 °C in meno che ad Aktau\n"
                  "Crema solare, cappello e occhiali da sole\n"
                  "Contanti in tenge — lungo il percorso non ci sono negozi né bancomat\n"
                  "Power bank: niente elettricità e quasi nessun segnale\n"
                  "I tuoi medicinali, se ne prendi\n"
                  "Macchina fotografica o telefono carico — c'è molto da fotografare",
    "prep_items_long": "Vestiti caldi per la notte — dopo il tramonto fa freddo\n"
                       "Un cambio di vestiti e un asciugamano\n"
                       "Salviette umidificate — lungo il percorso non ci sono docce\n"
                       "Una torcia frontale",
    "weather_title": "Meteo il giorno del tour",
    "weather_note": "Previsioni per la regione di Mangystau",
})

TRANSLATIONS["fr"].update({
    "cd_word_1": "jour",
    "cd_word_2": "jours",
    "cd_word_5": "jours",
    "cd_until": "avant le départ",
    "cd_today": "Le circuit a lieu aujourd'hui",
    "cd_tomorrow": "Le circuit a lieu demain",
    "cd_past": "Ce circuit a déjà eu lieu",
    "prep_title": "Avant de partir",
    "prep_text": "Le désert est loin des villes. Une courte liste pour ne pas être pris au dépourvu.",
    "prep_items": "Des chaussures fermées et confortables — pierres et sable partout\n"
                  "Une veste chaude ou une polaire : dans le désert il peut faire 10–15 °C de moins qu'à Aktau\n"
                  "Crème solaire, chapeau et lunettes de soleil\n"
                  "Des espèces en tenge — ni magasins ni distributeurs sur le trajet\n"
                  "Une batterie externe : pas d'électricité et presque pas de réseau\n"
                  "Vos médicaments, si vous en prenez\n"
                  "Un appareil photo ou un téléphone chargé — il y a beaucoup à photographier",
    "prep_items_long": "Des vêtements chauds pour la nuit — il fait froid après le coucher du soleil\n"
                       "Des vêtements de rechange et une serviette\n"
                       "Des lingettes — il n'y a pas de douche sur le trajet\n"
                       "Une lampe frontale",
    "weather_title": "Météo le jour du circuit",
    "weather_note": "Prévisions pour la région de Mangystau",
})

TRANSLATIONS["pl"].update({
    "cd_word_1": "dzień",
    "cd_word_2": "dni",
    "cd_word_5": "dni",
    "cd_until": "do wyjazdu",
    "cd_today": "Wyjazd jest dzisiaj",
    "cd_tomorrow": "Wyjazd jest jutro",
    "cd_past": "Ta wycieczka już się odbyła",
    "prep_title": "Przed wyjazdem",
    "prep_text": "Pustynia jest daleko od miast. Krótka lista, żeby nic nie zaskoczyło.",
    "prep_items": "Zabudowane, wygodne buty — wszędzie kamienie i piasek\n"
                  "Ciepła kurtka lub polar: na pustyni bywa o 10–15 °C chłodniej niż w Aktau\n"
                  "Krem z filtrem, nakrycie głowy i okulary\n"
                  "Gotówka w tenge — na trasie nie ma sklepów ani bankomatów\n"
                  "Powerbank: brak prądu i prawie brak zasięgu\n"
                  "Własne leki, jeśli je przyjmujesz\n"
                  "Aparat albo naładowany telefon — będzie co fotografować",
    "prep_items_long": "Ciepłe ubranie na noc — po zachodzie słońca robi się zimno\n"
                       "Ubranie na zmianę i ręcznik\n"
                       "Chusteczki nawilżane — na trasie nie ma prysznica\n"
                       "Latarka czołowa",
    "weather_title": "Pogoda w dniu wyjazdu",
    "weather_note": "Prognoza dla obwodu mangystauskiego",
})

TRANSLATIONS["ja"].update({
    "cd_word_1": "日",
    "cd_word_2": "日",
    "cd_word_5": "日",
    "cd_until": "後に出発",
    "cd_today": "本日が出発日です",
    "cd_tomorrow": "明日が出発日です",
    "cd_past": "このツアーは終了しました",
    "prep_title": "出発前の準備",
    "prep_text": "砂漠は町から遠く離れています。慌てないための短いリストです。",
    "prep_items": "歩きやすい、つま先の覆われた靴 — 一面が石と砂です\n"
                  "暖かい上着かフリース：砂漠はアクタウより 10〜15 °C 低いことがあります\n"
                  "日焼け止め、帽子、サングラス\n"
                  "テンゲの現金 — ルート上に店もATMもありません\n"
                  "モバイルバッテリー：電源はなく、電波もほとんど入りません\n"
                  "常用のお薬があればご持参ください\n"
                  "カメラか充電した携帯 — 撮りたい景色がたくさんあります",
    "prep_items_long": "夜用の暖かい服 — 日没後は冷え込みます\n"
                       "着替えとタオル\n"
                       "ウェットティッシュ — ルート上にシャワーはありません\n"
                       "ヘッドライト",
    "weather_title": "出発日の天気",
    "weather_note": "マンギスタウ州の予報",
})


# ===========================================================================
# ІЗДЕУ ЖҮЙЕЛЕРІНЕ АРНАЛҒАН ТАҚЫРЫП ЖӘНЕ СИПАТТАМА
# ---------------------------------------------------------------------------
# Бұрын барлық тілде тақырып біреу болатын: "Mangystau Tour — ADVENTURES
# IN A 4X4 JEEP". Онда адамдар Google-ге жазатын сөздер жоқ. Адамдар
# "джип тур Мангистау", "Бозжыра тур Актау", "Mangystau jeep tour"
# деп іздейді — сол сөздер енді тақырыпта тұрады, әр тілде өзінше.
# ===========================================================================

TRANSLATIONS["en"].update({
    "seo_home_title":
        "Mangystau Tour: 4x4 Jeep Tours from Aktau, Kazakhstan",
    "seo_home_desc":
        "Mangystau Tour (Mangistau) runs 4x4 jeep tours from Aktau and "
        "Zhanaozen: Bozzhyra, Tuzbair, Sherkala, Kyzylkup, Torysh. "
        "Local guides, 1-7 days.",
    "seo_tour_suffix":
        "Mangystau Jeep Tour from Aktau",
    "seo_tour_desc":
        "A 4x4 jeep tour of Mangystau with a local guide. Route, prices "
        "and online booking.",
    "tour_text_label": "About this tour",
})

TRANSLATIONS["ru"].update({
    "seo_home_title":
        "Мангистау тур: джип-туры из Актау | Mangystau Tour",
    "seo_home_desc":
        "Мангистау тур (Mangystau Tour) — джип-туры из Актау и "
        "Жанаозена: Бозжыра, Тузбаир, Шеркала, Кызылкуп, Торыш. "
        "Подготовленные 4x4, местные гиды, 1-7 дней.",
    "seo_tour_suffix":
        "джип-тур по Мангистау из Актау",
    "seo_tour_desc":
        "Джип-тур по Мангистау на подготовленном 4x4 с местным гидом. "
        "Маршрут, цены и бронирование онлайн.",
    "tour_text_label": "О туре",
})

TRANSLATIONS["kz"].update({
    "seo_home_title":
        "Маңғыстау тур: Ақтаудан джип турлары | Mangystau Tour",
    "seo_home_desc":
        "Маңғыстау тур (Mangystau Tour) — Ақтау мен Жаңаөзеннен джип "
        "турлары: Бозжыра, Тұзбайыр, Шерқала, Қызылқұп, Торыш. "
        "Дайындалған 4x4, жергілікті гидтер, 1-7 күн.",
    "seo_tour_suffix":
        "Маңғыстау джип туры, Ақтаудан",
    "seo_tour_desc":
        "Жергілікті гидпен, дайындалған 4x4 көлікте Маңғыстау бойынша "
        "джип тур. Бағыты, бағасы және онлайн брондау.",
    "tour_text_label": "Тур туралы",
})

TRANSLATIONS["zh"].update({
    "seo_home_title":
        "曼吉斯套越野吉普之旅（阿克套出发）| Mangystau Tour",
    "seo_home_desc":
        "从阿克套和扎瑙津出发的曼吉斯套四驱越野之旅：博兹吉拉、图兹巴伊尔、"
        "舍尔卡拉、克兹尔库普与球石谷。当地向导，1-7 天。",
    "seo_tour_suffix":
        "曼吉斯套越野吉普之旅（阿克套出发）",
    "seo_tour_desc":
        "由当地向导带领的四驱越野曼吉斯套之旅。行程、价格与在线预订。",
    "tour_text_label": "关于本次行程",
})



# ===========================================================================
# ДЕРЕКТЕРДІҢ АУДАРМАСЫ: IT / FR / PL / JA
# ---------------------------------------------------------------------------
# Пакеттердің құрамы, қосымша қызметтер және картадағы сипаттамалар
# бұрын тек kz / ru / en / zh тілінде болатын. Мұнда қалған төрт тіл
# қосылады.
#
# Жұмыс принципі: ағылшын мәтіні кілт ретінде алынады да, сол мәтін
# кездескен жердің бәріне аударма қосылады. Сондықтан жаңа пакет
# немесе қызмет қосқанда, оның ағылшыншасын осы тізімге қоссаң
# жеткілікті — қалғанын код өзі табады.
# ===========================================================================

DATA_TRANSLATIONS = {

    # --- пакеттердің сипаттамасы ---
    "The route itself, done properly.": {
        "it": "Il percorso vero e proprio, fatto come si deve.",
        "fr": "L'itinéraire lui-même, fait comme il faut.",
        "pl": "Sama trasa, zrobiona porządnie.",
        "ja": "ルートそのものを、しっかりと。",
    },
    "Everything in Basic, plus real photos of your trip.": {
        "it": "Tutto quello che c'è in Basic, più vere foto del tuo viaggio.",
        "fr": "Tout ce que comprend Basic, plus de vraies photos de votre voyage.",
        "pl": "Wszystko z pakietu Basic oraz prawdziwe zdjęcia z Twojej podróży.",
        "ja": "Basicの内容すべてに、旅の本格的な写真をプラス。",
    },
    "A separate guide and a full film crew for your trip.": {
        "it": "Una guida dedicata e una troupe completa per il tuo viaggio.",
        "fr": "Un guide dédié et une équipe de tournage complète pour votre voyage.",
        "pl": "Osobny przewodnik i pełna ekipa filmowa na Twoją wyprawę.",
        "ja": "専属ガイドと撮影チームが旅に同行します。",
    },

    # --- пакеттердің құрамы ---
    "Hotel pick-up (Aktau only)": {
        "it": "Prelievo in hotel (solo ad Aktau)",
        "fr": "Prise en charge à l'hôtel (Aktau uniquement)",
        "pl": "Odbiór z hotelu (tylko w Aktau)",
        "ja": "ホテルお迎え（アクタウ市内のみ）",
    },
    "4×4 vehicle with air conditioning": {
        "it": "Fuoristrada 4×4 con aria condizionata",
        "fr": "Véhicule 4×4 climatisé",
        "pl": "Samochód 4×4 z klimatyzacją",
        "ja": "エアコン付き4×4車",
    },
    "Comfortable camping equipment": {
        "it": "Attrezzatura da campeggio confortevole",
        "fr": "Matériel de camping confortable",
        "pl": "Wygodny sprzęt kempingowy",
        "ja": "快適なキャンプ用品",
    },
    "Comfortable travel equipment": {
        "it": "Attrezzatura da viaggio confortevole",
        "fr": "Matériel de voyage confortable",
        "pl": "Wygodny sprzęt podróżny",
        "ja": "快適な旅行用装備",
    },
    "Upgraded camping equipment": {
        "it": "Attrezzatura da campeggio di livello superiore",
        "fr": "Matériel de camping haut de gamme",
        "pl": "Ulepszony sprzęt kempingowy",
        "ja": "アップグレードされたキャンプ用品",
    },
    "Three meals a day": {
        "it": "Tre pasti al giorno",
        "fr": "Trois repas par jour",
        "pl": "Trzy posiłki dziennie",
        "ja": "1日3食",
    },
    "Three chef-prepared meals a day": {
        "it": "Tre pasti al giorno preparati dallo chef",
        "fr": "Trois repas par jour préparés par un chef",
        "pl": "Trzy posiłki dziennie przygotowane przez kucharza",
        "ja": "シェフが用意する1日3食",
    },
    "Water (1 l per person per day)": {
        "it": "Acqua (1 l a persona al giorno)",
        "fr": "Eau (1 l par personne et par jour)",
        "pl": "Woda (1 l na osobę dziennie)",
        "ja": "飲料水（1人1日1リットル）",
    },
    "Travel insurance": {
        "it": "Assicurazione di viaggio",
        "fr": "Assurance voyage",
        "pl": "Ubezpieczenie turystyczne",
        "ja": "旅行保険",
    },
    "Airport transfer": {
        "it": "Transfer dall'aeroporto",
        "fr": "Transfert depuis l'aéroport",
        "pl": "Transfer z lotniska",
        "ja": "空港送迎",
    },
    "Meeting at your hotel": {
        "it": "Incontro in hotel",
        "fr": "Accueil à votre hôtel",
        "pl": "Spotkanie w hotelu",
        "ja": "ホテルでのお出迎え",
    },
    "Hotel transfer": {
        "it": "Transfer dall'hotel",
        "fr": "Transfert depuis l'hôtel",
        "pl": "Transfer z hotelu",
        "ja": "ホテル送迎",
    },
    "Local English-speaking guide": {
        "it": "Guida locale di lingua inglese",
        "fr": "Guide local anglophone",
        "pl": "Lokalny przewodnik anglojęzyczny",
        "ja": "英語を話す現地ガイド",
    },
    "Camping toilet": {
        "it": "Toilette da campeggio",
        "fr": "Toilettes de camp",
        "pl": "Toaleta kempingowa",
        "ja": "キャンプ用トイレ",
    },
    "Camping shower": {
        "it": "Doccia da campeggio",
        "fr": "Douche de camp",
        "pl": "Prysznic kempingowy",
        "ja": "キャンプ用シャワー",
    },
    "Drone filming": {
        "it": "Riprese con drone",
        "fr": "Prises de vue par drone",
        "pl": "Ujęcia z drona",
        "ja": "ドローン撮影",
    },
    "Generator for charging devices": {
        "it": "Generatore per ricaricare i dispositivi",
        "fr": "Générateur pour recharger les appareils",
        "pl": "Generator do ładowania urządzeń",
        "ja": "機器充電用の発電機",
    },
    "Wi-Fi": {
        "it": "Wi-Fi", "fr": "Wi-Fi", "pl": "Wi-Fi", "ja": "Wi-Fi",
    },

    # --- қосымша қызметтер ---
    "Starlink internet": {
        "it": "Internet Starlink",
        "fr": "Internet Starlink",
        "pl": "Internet Starlink",
        "ja": "スターリンク・インターネット",
    },
    "English or Chinese speaking guide": {
        "it": "Guida di lingua inglese o cinese",
        "fr": "Guide anglophone ou sinophone",
        "pl": "Przewodnik anglo- lub chińskojęzyczny",
        "ja": "英語または中国語ガイド",
    },
    "Shower": {
        "it": "Doccia", "fr": "Douche", "pl": "Prysznic", "ja": "シャワー",
    },
    "Portable toilet": {
        "it": "Toilette portatile",
        "fr": "Toilettes portatives",
        "pl": "Toaleta przenośna",
        "ja": "移動式トイレ",
    },
    "Camp generator for charging devices": {
        "it": "Generatore da campo per ricaricare i dispositivi",
        "fr": "Générateur de camp pour recharger les appareils",
        "pl": "Generator obozowy do ładowania urządzeń",
        "ja": "機器充電用のキャンプ発電機",
    },

    # --- картадағы сипаттамалар ---
    "Starting point of the journey.": {
        "it": "Punto di partenza del viaggio.",
        "fr": "Point de départ du voyage.",
        "pl": "Punkt startowy wyprawy.",
        "ja": "旅の出発地点。",
    },
    "Karamsai canyon.": {
        "it": "Canyon di Karamsai.",
        "fr": "Canyon de Karamsaï.",
        "pl": "Kanion Karamsaj.",
        "ja": "カラムサイ渓谷。",
    },
    "Shakpak-Ata underground mosque.": {
        "it": "Moschea sotterranea di Shakpak-Ata.",
        "fr": "Mosquée souterraine de Chakpak-Ata.",
        "pl": "Podziemny meczet Szakpak-Ata.",
        "ja": "シャクパク・アタ地下モスク。",
    },
    "Valley of mysterious stone balls.": {
        "it": "Valle delle misteriose sfere di pietra.",
        "fr": "Vallée des mystérieuses boules de pierre.",
        "pl": "Dolina tajemniczych kamiennych kul.",
        "ja": "謎の石球が広がる谷。",
    },
    "Colourful geological formations.": {
        "it": "Formazioni geologiche variopinte.",
        "fr": "Formations géologiques colorées.",
        "pl": "Barwne formacje geologiczne.",
        "ja": "色鮮やかな地層。",
    },
    "The famous Mount Sherkala.": {
        "it": "Il celebre monte Sherkala.",
        "fr": "Le célèbre mont Cherkala.",
        "pl": "Słynna góra Szerkala.",
        "ja": "有名なシェルカラ山。",
    },
    "Airakty — Valley of Castles.": {
        "it": "Airakty — la Valle dei Castelli.",
        "fr": "Aïrakty — la vallée des Châteaux.",
        "pl": "Airakty — Dolina Zamków.",
        "ja": "アイラクティ — 城の谷。",
    },
    "One of the most iconic landscapes of Mangystau.": {
        "it": "Uno dei paesaggi più iconici del Mangystau.",
        "fr": "L'un des paysages les plus emblématiques du Mangystau.",
        "pl": "Jeden z najbardziej rozpoznawalnych krajobrazów Mangystau.",
        "ja": "マンギスタウを代表する風景のひとつ。",
    },
    "Mount Bokty.": {
        "it": "Monte Bokty.",
        "fr": "Mont Bokty.",
        "pl": "Góra Bokty.",
        "ja": "ボクティ山。",
    },
    "Karaman-Ata underground mosque and necropolis.": {
        "it": "Moschea sotterranea e necropoli di Karaman-Ata.",
        "fr": "Mosquée souterraine et nécropole de Karaman-Ata.",
        "pl": "Podziemny meczet i nekropolia Karaman-Ata.",
        "ja": "カラマン・アタ地下モスクと墓地。",
    },
    "Kyzylkup — the Mangystau Tiramisu.": {
        "it": "Kyzylkup — il «tiramisù» del Mangystau.",
        "fr": "Kyzylkoup — le « tiramisu » du Mangystau.",
        "pl": "Kyzyłkup — „tiramisu” Mangystau.",
        "ja": "クズルクプ — マンギスタウのティラミス。",
    },
    "Tuzbair salt marsh — white plains framed by limestone cliffs.": {
        "it": "Salina di Tuzbair — pianure bianche incorniciate da falesie calcaree.",
        "fr": "Marais salant de Touzbaïr — plaines blanches encadrées de falaises calcaires.",
        "pl": "Solnisko Tuzbair — białe równiny otoczone wapiennymi klifami.",
        "ja": "トゥズバイル塩原 — 石灰岩の崖に囲まれた白い平原。",
    },
    "Ybykty-Sai canyon.": {
        "it": "Canyon di Ybykty-Sai.",
        "fr": "Canyon d'Ybykty-Saï.",
        "pl": "Kanion Ybykty-Saj.",
        "ja": "ウビクティ・サイ渓谷。",
    },
    "Akespe — a village at the foot of white chalk cliffs.": {
        "it": "Akespe — un villaggio ai piedi di bianche falesie di gesso.",
        "fr": "Akespé — un village au pied de falaises de craie blanche.",
        "pl": "Akespe — wieś u podnóża białych kredowych klifów.",
        "ja": "アケスペ — 白亜の崖のふもとにある村。",
    },
    "Tuyesu sand dunes.": {
        "it": "Dune di sabbia di Tuyesu.",
        "fr": "Dunes de sable de Touyesou.",
        "pl": "Wydmy Tujesu.",
        "ja": "トゥイェス砂丘。",
    },
}


def _enrich(value):
    """
    {"en": "...", "ru": "..."} сөздігіне жоқ тілдерді қосады.
    Ағылшын мәтіні DATA_TRANSLATIONS ішінде табылса ғана.
    """
    if not isinstance(value, dict):
        return value

    source = value.get("en")
    extra = DATA_TRANSLATIONS.get(source)

    if not extra:
        return value

    for lang, text in extra.items():
        value.setdefault(lang, text)

    return value


def _enrich_all():
    """Пакеттер, қызметтер және карта нүктелерін толықтырады."""

    for package in PACKAGES:
        _enrich(package.get("tagline"))
        for feature in package.get("features", []):
            _enrich(feature)

    for service in SERVICES:
        _enrich(service.get("name"))

    for point in MAP_POINTS:
        _enrich(point.get("text"))

    for items in ROUTE_FALLBACK.values():
        for item in items:
            _enrich(item.get("title"))
            _enrich(item.get("note"))
            _enrich(item.get("desc"))


_enrich_all()


# =========================================================
# EXTRA TEXTS
# =========================================================
# Жаңа шаблондарға керек кілттер (пакеттер, форма, хабарламалар).
# Аудармасы жоқ тіл EN нұсқасын алады — Tr класы төменде.

EXTRA_TEXTS = {

    "en": {
        "back": "Back",
        "back_to_site": "Back to website",
        "menu": "Menu",
        "language": "Language",
        "close": "Close",
        "skip": "Skip to content",
        "email": "Email",
        "phone_placeholder": "700 000 00 00",
        "country_code": "Country code",
        "tour_date": "Date of tour",
        "guests_note": "Up to 3 guests per group. From the 4th guest an extra fee applies.",
        "total_price": "Total price",
        "required_note": "Fields marked with * are required.",
        "price_from": "Price from",
        "price_on_request": "Price on request",
        "tour_label": "Tour",
        "view_tour": "View tour",
        "map_label": "Map",
        "route": "Route",
        "routes": "Routes",
        "days": "Days",
        "stop": "Stop",
        "discover_mangystau": "Discover Mangystau",

        "package": "Package",
        "packages": "Packages",
        "packages_title": "Choose your package",
        "packages_text": "Same route, different level of comfort and media coverage.",
        "package_includes": "Includes",
        "most_popular": "Most popular",
        "select_package": "Choose",

        "booking_kicker": "Booking",
        "booking_hero_lead": "Your",
        "booking_hero_accent": "journey",
        "booking_hero_tail": "starts here",
        "booking_hero_text": "Choose your route and reserve your private Mangystau experience.",
        "private_tour": "Private tour",
        "guests_1_3": "1–3 guests",
        "one_fixed_price": "One fixed price",
        "book_your_tour": "Book your tour",
        "form_intro": "Fill in your details and choose your route.",

        "msg_ok": "Thank you. We received your request and will contact you shortly.",
        "msg_name": "Please enter your name.",
        "msg_phone": "Please enter your phone number.",
        "msg_email": "Please enter a valid email address.",
        "msg_date": "Please choose a date for the tour.",
        "msg_date_format": "Invalid date format.",
        "msg_date_past": "Please choose a date in the future.",
        "msg_date_far": "Please choose a date within the next 18 months.",
        "msg_tour": "Please select a tour from the list.",
        "msg_package": "Please select a package.",
        "msg_guests": "Number of guests must be between 1 and {max}.",

        "group_note": "One vehicle takes up to 3 guests. From the 4th guest an extra fee is added.",
        "groups": "Vehicles",
        "extra_guest_fee": "Extra guests",
        "extra_services": "Additional services",
        "extra_services_text": "Optional. Per-day services are multiplied by the length of the tour.",
        "services_price": "Additional services",
        "once": "one time",
        "distance_note": "Distance is approximate and depends on weather and road conditions.",
        "rain_short": "Not visited in rain",
        "dress_short": "Covered clothing required",

        "choose_route": "Choose your route",
        "choose_route_text": "One day, one route. Pick the one you like most.",
        "route_label": "Route",
        "select_route": "Choose route",
        "msg_route": "Please choose a route for this tour.",
        "book_this_route": "Book this route",

        "overview": "Tour overview",
        "overview_text": "Everything you need to know before the trip.",
        "included_title": "What is included",
        "extras_title": "Available for an extra fee",
        "start_point": "Aktau — hotel or airport",
        "group_size": "1–3 guests per vehicle",
        "vehicle_type": "Prepared 4×4",

        "groups_label": "Number of groups",
        "groups_note": "One group = one vehicle, up to 3 guests. A second group doubles the price.",
        "group_word": "group",
        "groups_word": "groups",
        "up_to_guests": "up to {n} guests",
        "confirm_24h": "Confirmation within 24 hours",
        "pay_after": "Payment after confirmation",
        "tour_price_label": "Tour price",

        "your_booking": "Your booking",
        "pick_tour_first": "Choose a tour to see the details here.",
        "summary_package": "Package",
        "summary_route": "Route",
        "summary_groups": "Groups",
        "summary_date": "Date",
        "summary_total": "Total",
        "contacts_step": "Contacts",
        "trip_step": "Your trip",
        "not_selected": "Not selected",

        "currency_note": "Approximate, at the current rate",
        "currency": "Currency",

        "all_points": "All places",
        "map_filter": "Show route of",

        "msg_groups": "Number of groups must be between 1 and {max}.",
        "guests_label": "Number of guests",
        "guests_hint": "Up to 3 per vehicle",
        "select_tour_hint": "Choose from the list",
        "sending": "Sending",
        "sent": "Request sent",

        "search_country": "Search country",

        "distance": "Distance",
        "distance_note": "approx.",
        "rain_title": "Rain and force majeure",
        "rain_text": "In rainy weather some places are closed for safety: Tuzbair, "
                     "Mount Bokty and the lower part of Bozzhyra. The guide replaces "
                     "them with an alternative stop on the same day.",
        "rain_short": "Closed in rainy weather",
        "dress_title": "Visiting the mosques",
        "dress_text": "Shakpak-Ata and Karaman-Ata are working underground mosques. "
                      "Please wear closed clothing: shoulders and knees covered. "
                      "A scarf is recommended for women.",
        "dress_short": "Closed clothing required",

        "group_note": "One group is up to 3 guests. From the 4th guest an extra "
                      "fee applies, depending on the tour length.",
        "extra_guests": "Extra guests",
        "extra_guest_fee": "Extra guest fee",
        "base_price": "Tour and package",
        "groups": "Groups",
        "per_person": "per person",

        "extra_services": "Extra services",
        "extra_services_text": "Optional, added to the total. Daily services are "
                               "charged for every day of the tour.",
        "per_day": "per day",
        "once": "one-time",
        "services_price": "Extra services",
    },

    "kz": {
        "back": "Артқа",
        "back_to_site": "Сайтқа оралу",
        "menu": "Мәзір",
        "language": "Тіл",
        "close": "Жабу",
        "skip": "Мазмұнға өту",
        "email": "Email",
        "phone_placeholder": "700 000 00 00",
        "country_code": "Ел коды",
        "tour_date": "Тур күні",
        "guests_note": "Бір топта 3 қонаққа дейін. 4-ші қонақтан бастап қосымша ақы.",
        "total_price": "Жалпы баға",
        "required_note": "* белгісі қойылған өрістер міндетті.",
        "price_from": "Бағасы",
        "price_on_request": "Баға сұраныс бойынша",
        "tour_label": "Тур",
        "view_tour": "Турды көру",
        "map_label": "Карта",
        "route": "Бағыт",
        "routes": "Бағыттар",
        "days": "Күн",
        "stop": "Аялдама",
        "discover_mangystau": "Маңғыстауды ашыңыз",

        "package": "Пакет",
        "packages": "Пакеттер",
        "packages_title": "Пакетті таңдаңыз",
        "packages_text": "Маршрут бірдей — қызмет пен түсірілім деңгейі әртүрлі.",
        "package_includes": "Құрамында",
        "most_popular": "Ең сұранысқа ие",
        "select_package": "Таңдау",

        "booking_kicker": "Брондау",
        "booking_hero_lead": "Сапарыңыз",
        "booking_hero_accent": "осы жерден",
        "booking_hero_tail": "басталады",
        "booking_hero_text": "Бағытты таңдап, жеке сапарыңызды брондаңыз.",
        "private_tour": "Жеке тур",
        "guests_1_3": "1–3 қонақ",
        "one_fixed_price": "Бір тұрақты баға",
        "book_your_tour": "Тур брондау",
        "form_intro": "Мәліметтеріңізді толтырып, бағытты таңдаңыз.",

        "msg_ok": "Рақмет! Өтінішіңіз қабылданды, жақын арада хабарласамыз.",
        "msg_name": "Атыңызды жазыңыз.",
        "msg_phone": "Телефон нөмірін жазыңыз.",
        "msg_email": "Жарамды email мекенжайын енгізіңіз.",
        "msg_date": "Тур күнін таңдаңыз.",
        "msg_date_format": "Күн форматы дұрыс емес.",
        "msg_date_past": "Болашақтағы күнді таңдаңыз.",
        "msg_date_far": "Алдағы 18 ай ішіндегі күнді таңдаңыз.",
        "msg_tour": "Тізімнен турды таңдаңыз.",
        "msg_package": "Пакетті таңдаңыз.",
        "msg_guests": "Қонақ саны 1-ден {max}-ге дейін болуы керек.",

        "group_note": "Бір көлікке 3 қонаққа дейін. 4-ші қонақтан бастап қосымша ақы қосылады.",
        "groups": "Көлік",
        "extra_guest_fee": "Қосымша қонақ",
        "extra_services": "Қосымша қызметтер",
        "extra_services_text": "Қалауыңыз бойынша. Күндік қызметтер тур ұзақтығына көбейтіледі.",
        "services_price": "Қосымша қызметтер",
        "once": "бір рет",
        "distance_note": "Қашықтық шамамен, ауа райы мен жол жағдайына байланысты өзгереді.",
        "rain_short": "Жаңбырда барылмайды",
        "dress_short": "Жабық киім қажет",

        "choose_route": "Бағытты таңдаңыз",
        "choose_route_text": "Бір күн — бір бағыт. Ұнағанын таңдаңыз.",
        "route_label": "Бағыт",
        "select_route": "Бағытты таңдау",
        "msg_route": "Осы турға бағыт таңдаңыз.",
        "book_this_route": "Осы бағытты брондау",

        "overview": "Тур туралы",
        "overview_text": "Сапарға дейін білуге қажет негізгі мәліметтер.",
        "included_title": "Бағаға не кіреді",
        "extras_title": "Қосымша ақыға",
        "start_point": "Ақтау — қонақүй немесе әуежай",
        "group_size": "Бір көлікке 1–3 қонақ",
        "vehicle_type": "Дайындалған 4×4",

        "groups_label": "Топ саны",
        "groups_note": "Бір топ = бір көлік, 3 қонаққа дейін. Екінші топ қосылса, баға еселенеді.",
        "group_word": "топ",
        "groups_word": "топ",
        "up_to_guests": "{n} қонаққа дейін",
        "confirm_24h": "24 сағат ішінде растаймыз",
        "pay_after": "Төлем растағаннан кейін",
        "tour_price_label": "Тур бағасы",

        "your_booking": "Сіздің брондауыңыз",
        "pick_tour_first": "Мәліметтерді көру үшін турды таңдаңыз.",
        "summary_package": "Пакет",
        "summary_route": "Бағыт",
        "summary_groups": "Топ",
        "summary_date": "Күні",
        "summary_total": "Барлығы",
        "contacts_step": "Байланыс",
        "trip_step": "Сапарыңыз",
        "not_selected": "Таңдалмаған",

        "currency_note": "Ағымдағы курс бойынша шамамен",
        "currency": "Валюта",

        "all_points": "Барлық орын",
        "map_filter": "Маршрутты көрсету",

        "msg_groups": "Топ саны 1-ден {max}-ке дейін болуы керек.",
        "guests_label": "Қонақ саны",
        "guests_hint": "Бір көлікке 3 адамға дейін",
        "select_tour_hint": "Тізімнен таңдаңыз",
        "sending": "Жіберілуде",
        "sent": "Өтінім жіберілді",

        "search_country": "Елді іздеу",

        "distance": "Қашықтық",
        "distance_note": "шамамен",
        "rain_title": "Жаңбыр және форс-мажор",
        "rain_text": "Жаңбырлы ауа райында кейбір жерлерге қауіпсіздік үшін "
                     "бармаймыз: Тұзбайыр, Боқты тауы және төменгі Бозжыра. "
                     "Гид сол күні орнына басқа орын ұсынады.",
        "rain_short": "Жаңбырда жабық",
        "dress_title": "Мешітке кіру ережесі",
        "dress_text": "Шақпақ-Ата және Қараман-Ата — жұмыс істеп тұрған жерасты "
                      "мешіттері. Жабық киім киіңіз: иық пен тізе жабылуы керек. "
                      "Әйелдерге орамал ұсынылады.",
        "dress_short": "Жабық киім қажет",

        "group_note": "Бір топта 3 қонаққа дейін. 4-ші қонақтан бастап турдың "
                      "ұзақтығына қарай қосымша ақы қосылады.",
        "extra_guests": "Қосымша қонақ",
        "extra_guest_fee": "Қосымша қонақ ақысы",
        "base_price": "Тур және пакет",
        "groups": "Топ саны",
        "per_person": "бір адамға",

        "extra_services": "Қосымша қызметтер",
        "extra_services_text": "Қалауыңыз бойынша, жалпы бағаға қосылады. "
                               "Күндік қызметтер турдың әр күніне есептеледі.",
        "per_day": "күніне",
        "once": "бір рет",
        "services_price": "Қосымша қызметтер",
    },

    "ru": {
        "back": "Назад",
        "back_to_site": "Вернуться на сайт",
        "menu": "Меню",
        "language": "Язык",
        "close": "Закрыть",
        "skip": "Перейти к содержимому",
        "email": "Email",
        "phone_placeholder": "700 000 00 00",
        "country_code": "Код страны",
        "tour_date": "Дата тура",
        "guests_note": "До 3 гостей в группе. С 4-го гостя — доплата.",
        "total_price": "Итоговая цена",
        "required_note": "Поля со знаком * обязательны.",
        "price_from": "Цена от",
        "price_on_request": "Цена по запросу",
        "tour_label": "Тур",
        "view_tour": "Смотреть тур",
        "map_label": "Карта",
        "route": "Маршрут",
        "routes": "Маршруты",
        "days": "Дней",
        "stop": "Остановка",
        "discover_mangystau": "Откройте Мангистау",

        "package": "Пакет",
        "packages": "Пакеты",
        "packages_title": "Выберите пакет",
        "packages_text": "Маршрут тот же — отличается уровень сервиса и съёмки.",
        "package_includes": "Включено",
        "most_popular": "Чаще всего выбирают",
        "select_package": "Выбрать",

        "booking_kicker": "Бронирование",
        "booking_hero_lead": "Ваше",
        "booking_hero_accent": "путешествие",
        "booking_hero_tail": "начинается здесь",
        "booking_hero_text": "Выберите маршрут и забронируйте индивидуальный тур по Мангистау.",
        "private_tour": "Индивидуальный тур",
        "guests_1_3": "1–3 гостя",
        "one_fixed_price": "Одна фиксированная цена",
        "book_your_tour": "Забронировать тур",
        "form_intro": "Заполните данные и выберите маршрут.",

        "msg_ok": "Спасибо! Заявка получена, мы свяжемся с вами в ближайшее время.",
        "msg_name": "Пожалуйста, укажите имя.",
        "msg_phone": "Пожалуйста, укажите телефон.",
        "msg_email": "Пожалуйста, укажите корректный Email.",
        "msg_date": "Пожалуйста, выберите дату тура.",
        "msg_date_format": "Неверный формат даты.",
        "msg_date_past": "Выберите дату в будущем.",
        "msg_date_far": "Выберите дату в пределах ближайших 18 месяцев.",
        "msg_tour": "Пожалуйста, выберите тур из списка.",
        "msg_package": "Пожалуйста, выберите пакет.",
        "msg_guests": "Количество гостей — от 1 до {max}.",

        "group_note": "В одной машине до 3 гостей. С 4-го гостя добавляется доплата.",
        "groups": "Машин",
        "extra_guest_fee": "Дополнительные гости",
        "extra_services": "Дополнительные услуги",
        "extra_services_text": "По желанию. Услуги «в день» умножаются на длительность тура.",
        "services_price": "Дополнительные услуги",
        "once": "разово",
        "distance_note": "Расстояние приблизительное и зависит от погоды и состояния дорог.",
        "rain_short": "Не посещается в дождь",
        "dress_short": "Нужна закрытая одежда",

        "choose_route": "Выберите маршрут",
        "choose_route_text": "Один день — один маршрут. Выберите тот, что вам ближе.",
        "route_label": "Маршрут",
        "select_route": "Выбрать маршрут",
        "msg_route": "Пожалуйста, выберите маршрут для этого тура.",
        "book_this_route": "Забронировать этот маршрут",

        "overview": "О туре",
        "overview_text": "Всё, что нужно знать перед поездкой.",
        "included_title": "Что входит в стоимость",
        "extras_title": "За дополнительную плату",
        "start_point": "Актау — отель или аэропорт",
        "group_size": "1–3 гостя в машине",
        "vehicle_type": "Подготовленный 4×4",

        "groups_label": "Количество групп",
        "groups_note": "Одна группа = одна машина, до 3 гостей. Вторая группа удваивает стоимость.",
        "group_word": "группа",
        "groups_word": "группы",
        "up_to_guests": "до {n} гостей",
        "confirm_24h": "Подтверждение в течение 24 часов",
        "pay_after": "Оплата после подтверждения",
        "tour_price_label": "Стоимость тура",

        "your_booking": "Ваше бронирование",
        "pick_tour_first": "Выберите тур, чтобы увидеть детали здесь.",
        "summary_package": "Пакет",
        "summary_route": "Маршрут",
        "summary_groups": "Группы",
        "summary_date": "Дата",
        "summary_total": "Итого",
        "contacts_step": "Контакты",
        "trip_step": "Ваша поездка",
        "not_selected": "Не выбрано",

        "currency_note": "Примерно, по текущему курсу",
        "currency": "Валюта",

        "all_points": "Все места",
        "map_filter": "Показать маршрут",

        "msg_groups": "Количество групп — от 1 до {max}.",
        "guests_label": "Количество гостей",
        "guests_hint": "До 3 человек в машине",
        "select_tour_hint": "Выберите из списка",
        "sending": "Отправка",
        "sent": "Заявка отправлена",

        "search_country": "Поиск страны",

        "distance": "Расстояние",
        "distance_note": "примерно",
        "rain_title": "Дождь и форс-мажор",
        "rain_text": "В дождливую погоду часть локаций закрыта по соображениям "
                     "безопасности: Тузбаир, гора Бокты и нижняя Бозжыра. "
                     "Гид предложит альтернативную остановку в тот же день.",
        "rain_short": "Закрыто в дождь",
        "dress_title": "Посещение мечетей",
        "dress_text": "Шакпак-Ата и Караман-Ата — действующие подземные мечети. "
                      "Пожалуйста, наденьте закрытую одежду: плечи и колени должны "
                      "быть закрыты. Женщинам рекомендуется платок.",
        "dress_short": "Нужна закрытая одежда",

        "group_note": "В одной группе до 3 гостей. С 4-го гостя добавляется "
                      "доплата в зависимости от длительности тура.",
        "extra_guests": "Дополнительные гости",
        "extra_guest_fee": "Доплата за гостей",
        "base_price": "Тур и пакет",
        "groups": "Групп",
        "per_person": "за человека",

        "extra_services": "Дополнительные услуги",
        "extra_services_text": "По желанию, добавляются к итоговой цене. "
                               "Ежедневные услуги считаются за каждый день тура.",
        "per_day": "в день",
        "once": "разово",
        "services_price": "Дополнительные услуги",
    },

    "zh": {
        "back": "返回",
        "back_to_site": "返回网站",
        "menu": "菜单",
        "language": "语言",
        "close": "关闭",
        "skip": "跳到主要内容",
        "email": "电子邮箱",
        "phone_placeholder": "700 000 00 00",
        "country_code": "国家代码",
        "tour_date": "出行日期",
        "guests_note": "每组最多 3 人，从第 4 人起收取附加费。",
        "total_price": "总价",
        "required_note": "带 * 的为必填项。",
        "price_from": "价格起",
        "price_on_request": "价格面议",
        "tour_label": "线路",
        "view_tour": "查看线路",
        "map_label": "地图",
        "route": "路线",
        "routes": "路线",
        "days": "天",
        "stop": "站点",
        "discover_mangystau": "探索曼吉斯套",

        "package": "套餐",
        "packages": "套餐",
        "packages_title": "选择套餐",
        "packages_text": "路线相同，服务与拍摄级别不同。",
        "package_includes": "包含",
        "most_popular": "最受欢迎",
        "select_package": "选择",

        "booking_kicker": "预订",
        "booking_hero_lead": "您的",
        "booking_hero_accent": "旅程",
        "booking_hero_tail": "从这里开始",
        "booking_hero_text": "选择路线，预订您的曼吉斯套私人行程。",
        "private_tour": "私人行程",
        "guests_1_3": "1–3 位客人",
        "one_fixed_price": "统一价格",
        "book_your_tour": "预订行程",
        "form_intro": "填写您的信息并选择路线。",

        "msg_ok": "谢谢！我们已收到您的申请，会尽快与您联系。",
        "msg_name": "请填写您的姓名。",
        "msg_phone": "请填写您的电话号码。",
        "msg_email": "请输入有效的电子邮箱。",
        "msg_date": "请选择出行日期。",
        "msg_date_format": "日期格式无效。",
        "msg_date_past": "请选择未来的日期。",
        "msg_date_far": "请选择未来 18 个月内的日期。",
        "msg_tour": "请从列表中选择线路。",
        "msg_package": "请选择套餐。",
        "msg_guests": "人数必须在 1 至 {max} 之间。",

        "group_note": "每辆车最多 3 位客人，第 4 位客人起需加收费用。",
        "groups": "车辆",
        "extra_guest_fee": "额外客人",
        "extra_services": "附加服务",
        "extra_services_text": "可选。按天计费的服务将乘以行程天数。",
        "services_price": "附加服务",
        "once": "一次性",
        "distance_note": "距离为大致数值，会因天气和路况而变化。",
        "rain_short": "雨天不前往",
        "dress_short": "需着装遮体",

        "choose_route": "选择路线",
        "choose_route_text": "一天一条路线，选择您最喜欢的那条。",
        "route_label": "路线",
        "select_route": "选择路线",
        "msg_route": "请为该行程选择一条路线。",
        "book_this_route": "预订此路线",

        "overview": "行程概览",
        "overview_text": "出发前需要了解的全部信息。",
        "included_title": "费用包含",
        "extras_title": "额外收费项目",
        "start_point": "阿克套 — 酒店或机场",
        "group_size": "每车 1–3 位客人",
        "vehicle_type": "专业四驱车",

        "groups_label": "团队数量",
        "groups_note": "一个团队 = 一辆车，最多 3 位客人。增加第二队价格翻倍。",
        "group_word": "团",
        "groups_word": "团",
        "up_to_guests": "最多 {n} 位客人",
        "confirm_24h": "24 小时内确认",
        "pay_after": "确认后付款",
        "tour_price_label": "行程价格",

        "your_booking": "您的预订",
        "pick_tour_first": "请选择线路以查看详情。",
        "summary_package": "套餐",
        "summary_route": "路线",
        "summary_groups": "团队",
        "summary_date": "日期",
        "summary_total": "合计",
        "contacts_step": "联系方式",
        "trip_step": "您的行程",
        "not_selected": "未选择",

        "currency_note": "按当前汇率约合",
        "currency": "货币",

        "all_points": "全部地点",
        "map_filter": "显示路线",

        "msg_groups": "团队数量必须在 1 至 {max} 之间。",
        "guests_label": "客人数量",
        "guests_hint": "每车最多 3 人",
        "select_tour_hint": "请从列表中选择",
        "sending": "发送中",
        "sent": "已提交",

        "search_country": "搜索国家",

        "distance": "距离",
        "distance_note": "约",
        "rain_title": "雨天与不可抗力",
        "rain_text": "雨天出于安全考虑，部分地点不开放：图兹拜尔、博克特山和下博兹日拉。"
                     "向导会在当天安排其他景点替代。",
        "rain_short": "雨天关闭",
        "dress_title": "参观清真寺",
        "dress_text": "沙克帕克-阿塔和卡拉曼-阿塔是正在使用的地下清真寺。"
                      "请穿着遮盖肩膀和膝盖的衣物，女士建议佩戴头巾。",
        "dress_short": "需着装得体",

        "group_note": "每组最多 3 位客人。从第 4 位客人起，按行程天数收取附加费。",
        "extra_guests": "额外客人",
        "extra_guest_fee": "额外客人费用",
        "base_price": "行程与套餐",
        "groups": "组数",
        "per_person": "每人",

        "extra_services": "附加服务",
        "extra_services_text": "可选，计入总价。按日计费的服务将按行程天数收取。",
        "per_day": "每天",
        "once": "一次性",
        "services_price": "附加服务",
    },
}

# ---------------------------------------------------------------------------
# ТОПТЫҚ ТУР МӘТІНДЕРІ
# ---------------------------------------------------------------------------
# Тек kz / ru / en жазылған. Қалған бес тіл төмендегі цикл арқылы
# ағылшын нұсқасына түседі — Tr класының әдеттегі мінезі.

GROUP_TEXTS = {

    "kz": {
        "tour_type": "Тур түрі",
        "group_tour": "Топпен",
        "private_tour_short": "Жеке тур",
        "group_note": "Басқа саяхатшылармен бірге. Адам басына төлейсің.",
        "private_note": "Тек сенің тобың. Көлік толық сенікі.",
        "departure_date": "Шығу күні",
        "departures_none": "Бұл турға топтық шығу әзірше жоспарланбаған.",
        "departures_none_hint": "Жеке турды кез келген күнге брондауға болады.",
        "seats_left_one": "{n} {word} қалды",
        "seats_available": "{n} {word} бос",
        "seats_word": "орын|орын|орын",
        "sold_out": "Орын қалмады",
        "group_filling": "Топ жиналуда",
        "per_person": "адамға",
        "seats_label": "Орын саны",
        "seats_taken_note": "{n} орын аласың",
        "group_from_days": "Топтық шығу {days} күндіктен басталады",
        "book_seats": "{n} орынды брондау",
        "group_min_note": "Шығу үшін кемінде {n} адам керек. Жиналмаса, ақша алынбайды.",
        "group_total_line": "{price} ₸ × {n} адам",
        "other_date_link": "Басқа күн керек пе? Жеке тур брондаңыз →",
        "show_more_departures": "Тағы {n} шығуды көрсету",
        "msg_departure": "Шығу күнін таңдаңыз.",
        "msg_seats": "Бұл шығуда {max} орын қалды.",
        "msg_group_tour": "Бұл турда топтық шығу жоқ.",
        "msg_departure_closed": "Бұл шығуға жазылу жабылған.",
        "msg_group_only": "Бұл тур тек топтық шығуларда сатылады.",

        # Басты беттегі тур карточкасы
        "card_per_tour": "тур үшін",
        "card_next": "жақын шығу",
        "card_days_word": "күн",

        # Турдың өз беті
        "group_card_title": "Топтық шығу",
        "group_dates_label": "Жақын шығулар",
        "book_group": "Топпен брондау",
    },

    "ru": {
        "tour_type": "Тип тура",
        "group_tour": "В группе",
        "private_tour_short": "Частный тур",
        "group_note": "Вместе с другими путешественниками. Оплата за человека.",
        "private_note": "Только ваша группа. Весь автомобиль ваш.",
        "departure_date": "Дата выезда",
        "departures_none": "Групповые выезды по этому туру пока не запланированы.",
        "departures_none_hint": "Частный тур можно забронировать на любую дату.",
        "seats_left_one": "осталось {n} {word}",
        "seats_available": "{n} {word} свободно",
        "seats_word": "место|места|мест",
        "sold_out": "Мест нет",
        "group_filling": "Группа набирается",
        "per_person": "с человека",
        "seats_label": "Количество мест",
        "seats_taken_note": "вы берёте {n} мест",
        "group_from_days": "Групповые выезды — от {days} дней",
        "book_seats": "Забронировать {n} мест",
        "group_min_note": "Для выезда нужно минимум {n} человек. Если группа не соберётся, оплата не взимается.",
        "group_total_line": "{price} ₸ × {n} чел.",
        "other_date_link": "Нужна другая дата? Забронируйте частный тур →",
        "show_more_departures": "Показать ещё {n} выездов",
        "msg_departure": "Выберите дату выезда.",
        "msg_seats": "На этом выезде осталось {max} мест.",
        "msg_group_tour": "По этому туру нет групповых выездов.",
        "msg_departure_closed": "Запись на этот выезд закрыта.",
        "msg_group_only": "Этот тур продаётся только в групповых выездах.",

        # Карточка тура на главной
        "card_per_tour": "за тур",
        "card_next": "ближайший выезд",
        "card_days_word": "дн.",

        # Страница тура
        "group_card_title": "Групповой выезд",
        "group_dates_label": "Ближайшие выезды",
        "book_group": "Забронировать в группе",
    },

    "en": {
        "tour_type": "Tour type",
        "group_tour": "Join a group",
        "private_tour_short": "Private tour",
        "group_note": "Travel with others. You pay per person.",
        "private_note": "Your group only. The vehicle is all yours.",
        "departure_date": "Departure date",
        "departures_none": "No group departures scheduled for this tour yet.",
        "departures_none_hint": "A private tour can be booked for any date.",
        "seats_left_one": "{n} {word} left",
        "seats_available": "{n} {word} available",
        "seats_word": "seat|seats|seats",
        "sold_out": "Sold out",
        "group_filling": "Group forming",
        "per_person": "per person",
        "seats_label": "Seats",
        "seats_taken_note": "you are taking {n} seats",
        "group_from_days": "Group departures start from {days}-day tours",
        "book_seats": "Book {n} seats",
        "group_min_note": "At least {n} travellers are needed to run the trip. If the group does not fill, you are not charged.",
        "group_total_line": "{price} ₸ × {n} people",
        "other_date_link": "Need another date? Book a private tour →",
        "show_more_departures": "Show {n} more departures",
        "msg_departure": "Please choose a departure date.",
        "msg_seats": "Only {max} seats are left on this departure.",
        "msg_group_tour": "This tour has no group departures.",
        "msg_departure_closed": "Bookings for this departure are closed.",
        "msg_group_only": "This tour is sold only as a group departure.",

        # Tour card on the home page
        "card_per_tour": "per tour",
        "card_next": "next departure",
        "card_days_word": "days",

        # Tour page
        "group_card_title": "Group departure",
        "group_dates_label": "Upcoming departures",
        "book_group": "Book in a group",
    },
}

for _glang, _gtexts in GROUP_TEXTS.items():
    EXTRA_TEXTS.setdefault(_glang, {}).update(_gtexts)


for _lang, _texts in EXTRA_TEXTS.items():
    TRANSLATIONS.setdefault(_lang, {}).update(_texts)

# Қалған тілдерге ағылшын нұсқасын қосамыз (жоқ кілттерді ғана)
for _lang in LANGUAGE_CODES:
    for _key, _value in EXTRA_TEXTS["en"].items():
        TRANSLATIONS.setdefault(_lang, {}).setdefault(_key, _value)


# ---------------------------------------------------------------------------
# ЖОЛ АУЫСТЫРУДЫ БІРІЗДЕНДІРУ
# ---------------------------------------------------------------------------
# Аудармаларда жол ауыстыру үш түрлі жазылып қалған: <br>, \n және
# нағыз жол ауыстыру. Барлығын біріне келтіреміз — сонда шаблондағы
# |nl2br сүзгісі оларды дұрыс <br> тегіне айналдырады.

def _normalize_breaks(value):
    if not isinstance(value, str):
        return value
    return (value
            .replace("<br/>", "\n")
            .replace("<br />", "\n")
            .replace("<br>", "\n")
            .replace("\\n", "\n"))


for _lang_code, _dictionary in TRANSLATIONS.items():
    for _key, _value in list(_dictionary.items()):
        _dictionary[_key] = _normalize_breaks(_value)


# ===========================================================================
# ТОЛЫҚ АУДАРМА — IT / FR / PL / JA / ZH
# ---------------------------------------------------------------------------
# Бұл тілдер бұрын жартылай ғана аударылған еді: мәзір ағылшынша,
# ауа райы блогы өз тілінде болып араласып тұратын. Төмендегі
# сөздіктер соны бітіреді.
#
# Кілт үш сөздіктің қайсысында болса, соған жазылады. Бұрыннан
# аудармасы бар кілтке ТИІСПЕЙДІ — тек ағылшынша күйінде
# тұрғандары ғана толтырылады.
#
# Жер-су атаулары (AKTAU, BOZZHYRA), «Email», телефон үлгісі
# сияқты жолдар әдейі өзгермейді.
# ===========================================================================

FULL_I18N = {}

FULL_I18N["it"] = {
    "all_points": "Tutti i luoghi",
    "back": "Indietro",
    "back_to_site": "Torna al sito",
    "base_price": "Tour e pacchetto",
    "benefit_3_title": "Comodità",
    "book_group": "Prenota in gruppo",
    "book_seats": "Prenota {n} posti",
    "book_this_route": "Prenota questo itinerario",
    "book_your_tour": "Prenota il tuo tour",
    "booking_hero_accent": "viaggio",
    "booking_hero_lead": "Il tuo",
    "booking_hero_tail": "inizia qui",
    "booking_hero_text": "Scegli il tuo itinerario e prenota la tua "
                         "esperienza privata nel Mangystau.",
    "booking_kicker": "Prenotazione",
    "card_days_word": "giorni",
    "card_next": "prossima partenza",
    "card_per_tour": "a tour",
    "choose_route": "Scegli il tuo itinerario",
    "choose_route_text": "Un giorno, un itinerario. Scegli quello che "
                         "preferisci.",
    "close": "Chiudi",
    "confirm_24h": "Conferma entro 24 ore",
    "contacts_step": "Contatti",
    "country_code": "Prefisso del paese",
    "currency": "Valuta",
    "currency_note": "Indicativo, al cambio attuale",
    "days": "Giorni",
    "departure_date": "Data di partenza",
    "departures_none": "Per questo tour non ci sono ancora partenze di "
                       "gruppo in programma.",
    "departures_none_hint": "Un tour privato si può prenotare per "
                            "qualsiasi data.",
    "discover_mangystau": "Scopri il Mangystau",
    "distance": "Distanza",
    "distance_note": "circa",
    "dress_short": "Abbigliamento coprente",
    "dress_text": "Shakpak-Ata e Karaman-Ata sono moschee sotterranee in "
                  "uso. Indossa abiti che coprano spalle e ginocchia. Per "
                  "le donne è consigliato un foulard.",
    "dress_title": "Visita alle moschee",
    "extra_guest_fee": "Supplemento per ospite",
    "extra_guests": "Ospiti aggiuntivi",
    "extra_services": "Servizi extra",
    "extra_services_text": "Facoltativi, si aggiungono al totale. I servizi "
                           "giornalieri si pagano per ogni giorno del tour.",
    "extras_title": "Disponibile a pagamento",
    "form_intro": "Inserisci i tuoi dati e scegli l'itinerario.",
    "group_card_title": "Partenza di gruppo",
    "group_dates_label": "Prossime partenze",
    "group_filling": "Gruppo in formazione",
    "group_from_days": "Le partenze di gruppo iniziano dai tour di "
                       "{days} giorni",
    "group_min_note": "Servono almeno {n} viaggiatori per confermare la "
                      "partenza. Se il gruppo non si completa, non paghi "
                      "nulla.",
    "group_note": "Viaggi insieme ad altri. Paghi a persona.",
    "group_size": "1–3 ospiti per veicolo",
    "group_total_line": "{price} ₸ × {n} persone",
    "group_tour": "Unisciti a un gruppo",
    "group_word": "gruppo",
    "groups": "Gruppi",
    "groups_label": "Numero di gruppi",
    "groups_note": "Un gruppo = un veicolo, fino a 3 ospiti. Un secondo "
                   "gruppo raddoppia il prezzo.",
    "groups_word": "gruppi",
    "guests_1_3": "1–3 ospiti",
    "guests_hint": "Fino a 3 per veicolo",
    "guests_label": "Numero di ospiti",
    "guests_note": "Fino a 3 ospiti per gruppo. Dal quarto ospite si "
                   "applica un supplemento.",
    "included_title": "Cosa è incluso",
    "language": "Lingua",
    "map_filter": "Mostra l'itinerario di",
    "map_label": "Mappa",
    "menu": "Menu",
    "most_popular": "Il più richiesto",
    "msg_date": "Scegli una data per il tour.",
    "msg_date_far": "Scegli una data entro i prossimi 18 mesi.",
    "msg_date_format": "Formato della data non valido.",
    "msg_date_past": "Scegli una data futura.",
    "msg_departure": "Scegli una data di partenza.",
    "msg_departure_closed": "Le prenotazioni per questa partenza sono "
                            "chiuse.",
    "msg_email": "Inserisci un indirizzo email valido.",
    "msg_group_only": "Questo tour è venduto solo come partenza di gruppo.",
    "msg_group_tour": "Questo tour non ha partenze di gruppo.",
    "msg_groups": "Il numero di gruppi deve essere tra 1 e {max}.",
    "msg_guests": "Il numero di ospiti deve essere tra 1 e {max}.",
    "msg_name": "Inserisci il tuo nome.",
    "msg_ok": "Grazie. Abbiamo ricevuto la tua richiesta e ti "
              "contatteremo a breve.",
    "msg_package": "Seleziona un pacchetto.",
    "msg_phone": "Inserisci il tuo numero di telefono.",
    "msg_route": "Scegli un itinerario per questo tour.",
    "msg_seats": "Restano solo {max} posti per questa partenza.",
    "msg_tour": "Seleziona un tour dall'elenco.",
    "not_selected": "Non selezionato",
    "once": "una tantum",
    "one_fixed_price": "Un prezzo fisso",
    "other_date_link": "Ti serve un'altra data? Prenota un tour privato →",
    "overview": "Panoramica del tour",
    "overview_text": "Tutto quello che serve sapere prima di partire.",
    "package": "Pacchetto",
    "package_includes": "Include",
    "packages": "Pacchetti",
    "packages_text": "Stesso itinerario, diverso livello di comfort e di "
                     "riprese.",
    "packages_title": "Scegli il tuo pacchetto",
    "pay_after": "Pagamento dopo la conferma",
    "per_day": "al giorno",
    "per_person": "a persona",
    "per_tour": "a tour",
    "pick_tour_first": "Scegli un tour per vedere qui i dettagli.",
    "price_from": "Prezzo da",
    "price_on_request": "Prezzo su richiesta",
    "private_note": "Solo il tuo gruppo. Il veicolo è tutto vostro.",
    "private_tour": "Tour privato",
    "private_tour_short": "Tour privato",
    "rain_short": "Chiuso con la pioggia",
    "rain_text": "Con la pioggia alcuni luoghi vengono chiusi per "
                 "sicurezza: Tuzbair, il monte Bokty e la parte bassa di "
                 "Bozzhyra. La guida li sostituisce con una tappa "
                 "alternativa nello stesso giorno.",
    "rain_title": "Pioggia e cause di forza maggiore",
    "required_note": "I campi contrassegnati con * sono obbligatori.",
    "route": "Itinerario",
    "route_label": "Itinerario",
    "routes": "Itinerari",
    "search_country": "Cerca paese",
    "seats_available": "{n} {word} disponibili",
    "seats_label": "Posti",
    "seats_left_one": "{n} {word} rimasti",
    "seats_taken_note": "stai prenotando {n} posti",
    "seats_word": "posto|posti|posti",
    "select_package": "Scegli",
    "select_route": "Scegli l'itinerario",
    "select_tour_hint": "Scegli dall'elenco",
    "sending": "Invio in corso",
    "sent": "Richiesta inviata",
    "services_price": "Servizi extra",
    "show_more_departures": "Mostra altre {n} partenze",
    "skip": "Vai al contenuto",
    "sold_out": "Esaurito",
    "start_point": "Aktau — hotel o aeroporto",
    "stop": "Tappa",
    "summary_date": "Data",
    "summary_groups": "Gruppi",
    "summary_package": "Pacchetto",
    "summary_route": "Itinerario",
    "summary_total": "Totale",
    "total_price": "Prezzo totale",
    "tour_date": "Data del tour",
    "tour_price_label": "Prezzo del tour",
    "tour_text_label": "Informazioni sul tour",
    "tour_type": "Tipo di tour",
    "trip_step": "Il tuo viaggio",
    "up_to_guests": "fino a {n} ospiti",
    "vehicle_type": "4×4 attrezzato",
    "view_tour": "Scopri il tour",
    "your_booking": "La tua prenotazione",

    "seo_home_title": "Tour in jeep nel Mangystau da Aktau | Mangystau Tour",
    "seo_home_desc": "Tour in jeep 4×4 nel Mangystau da Aktau e Zhanaozen: "
                     "Bozzhyra, Tuzbair, Sherkala, Kyzylkup e la valle "
                     "delle sfere di pietra. Guide locali, 1–7 giorni.",
    "seo_tour_desc": "Tour in jeep 4×4 nel Mangystau con guida locale. "
                     "Itinerario, prezzi e prenotazione online.",
    "seo_tour_suffix": "tour in jeep nel Mangystau da Aktau",
}

FULL_I18N["fr"] = {
    "all_points": "Tous les lieux",
    "back": "Retour",
    "back_to_site": "Retour au site",
    "base_price": "Tour et formule",
    "book_group": "Réserver en groupe",
    "book_seats": "Réserver {n} places",
    "book_this_route": "Réserver cet itinéraire",
    "book_your_tour": "Réservez votre tour",
    "booking_hero_accent": "voyage",
    "booking_hero_lead": "Votre",
    "booking_hero_tail": "commence ici",
    "booking_hero_text": "Choisissez votre itinéraire et réservez votre "
                         "expédition privée au Mangystau.",
    "booking_kicker": "Réservation",
    "bs_total": "Total",
    "card_days_word": "jours",
    "card_next": "prochain départ",
    "card_per_tour": "par tour",
    "choose_route": "Choisissez votre itinéraire",
    "choose_route_text": "Un jour, un itinéraire. Choisissez celui qui "
                         "vous tente le plus.",
    "close": "Fermer",
    "confirm_24h": "Confirmation sous 24 heures",
    "contacts_step": "Coordonnées",
    "country_code": "Indicatif du pays",
    "currency": "Devise",
    "currency_note": "Approximatif, au taux du jour",
    "days": "Jours",
    "departure_date": "Date de départ",
    "departures_none": "Aucun départ en groupe n'est encore prévu pour "
                       "ce tour.",
    "departures_none_hint": "Un tour privé peut être réservé à n'importe "
                            "quelle date.",
    "discover_mangystau": "Découvrez le Mangystau",
    "distance": "Distance",
    "distance_note": "environ",
    "dress_short": "Tenue couvrante exigée",
    "dress_text": "Shakpak-Ata et Karaman-Ata sont des mosquées "
                  "souterraines en activité. Portez une tenue couvrant les "
                  "épaules et les genoux. Un foulard est recommandé pour "
                  "les femmes.",
    "dress_title": "Visite des mosquées",
    "extra_guest_fee": "Supplément par voyageur",
    "extra_guests": "Voyageurs supplémentaires",
    "extra_services": "Services en option",
    "extra_services_text": "En option, ajoutés au total. Les services "
                           "journaliers sont facturés pour chaque jour du "
                           "tour.",
    "extras_title": "Disponible en supplément",
    "form_intro": "Renseignez vos coordonnées et choisissez l'itinéraire.",
    "group_card_title": "Départ en groupe",
    "group_dates_label": "Prochains départs",
    "group_filling": "Groupe en formation",
    "group_from_days": "Les départs en groupe commencent à partir des "
                       "tours de {days} jours",
    "group_min_note": "Il faut au moins {n} voyageurs pour que le départ "
                      "soit confirmé. Si le groupe ne se remplit pas, rien "
                      "ne vous est facturé.",
    "group_note": "Vous voyagez avec d'autres. Le prix est par personne.",
    "group_size": "1 à 3 voyageurs par véhicule",
    "group_total_line": "{price} ₸ × {n} personnes",
    "group_tour": "Rejoindre un groupe",
    "group_word": "groupe",
    "groups": "Groupes",
    "groups_label": "Nombre de groupes",
    "groups_note": "Un groupe = un véhicule, jusqu'à 3 voyageurs. Un "
                   "deuxième groupe double le prix.",
    "groups_word": "groupes",
    "guests_1_3": "1 à 3 voyageurs",
    "guests_hint": "Jusqu'à 3 par véhicule",
    "guests_label": "Nombre de voyageurs",
    "guests_note": "Jusqu'à 3 voyageurs par groupe. À partir du quatrième, "
                   "un supplément s'applique.",
    "included_title": "Ce qui est inclus",
    "language": "Langue",
    "map_filter": "Afficher l'itinéraire de",
    "map_label": "Carte",
    "menu": "Menu",
    "most_popular": "Le plus demandé",
    "msg_date": "Choisissez une date pour le tour.",
    "msg_date_far": "Choisissez une date dans les 18 prochains mois.",
    "msg_date_format": "Format de date invalide.",
    "msg_date_past": "Choisissez une date future.",
    "msg_departure": "Choisissez une date de départ.",
    "msg_departure_closed": "Les réservations pour ce départ sont closes.",
    "msg_email": "Saisissez une adresse email valide.",
    "msg_group_only": "Ce tour est vendu uniquement en départ de groupe.",
    "msg_group_tour": "Ce tour n'a pas de départs en groupe.",
    "msg_groups": "Le nombre de groupes doit être compris entre 1 et {max}.",
    "msg_guests": "Le nombre de voyageurs doit être compris entre 1 et "
                  "{max}.",
    "msg_name": "Saisissez votre nom.",
    "msg_ok": "Merci. Nous avons bien reçu votre demande et nous vous "
              "contacterons rapidement.",
    "msg_package": "Sélectionnez une formule.",
    "msg_phone": "Saisissez votre numéro de téléphone.",
    "msg_route": "Choisissez un itinéraire pour ce tour.",
    "msg_seats": "Il ne reste que {max} places sur ce départ.",
    "msg_tour": "Sélectionnez un tour dans la liste.",
    "not_selected": "Non sélectionné",
    "once": "une seule fois",
    "one_fixed_price": "Un prix fixe",
    "other_date_link": "Une autre date ? Réservez un tour privé →",
    "overview": "Aperçu du tour",
    "overview_text": "Tout ce qu'il faut savoir avant le départ.",
    "package": "Formule",
    "package_includes": "Comprend",
    "packages": "Formules",
    "packages_text": "Même itinéraire, niveau de confort et de prise de "
                     "vue différent.",
    "packages_title": "Choisissez votre formule",
    "pay_after": "Paiement après confirmation",
    "per_day": "par jour",
    "per_person": "par personne",
    "pick_tour_first": "Choisissez un tour pour voir les détails ici.",
    "price_from": "Prix à partir de",
    "price_on_request": "Prix sur demande",
    "private_note": "Votre groupe uniquement. Le véhicule est à vous.",
    "private_tour": "Tour privé",
    "private_tour_short": "Tour privé",
    "rain_short": "Fermé par temps de pluie",
    "rain_text": "Par temps de pluie, certains lieux sont fermés pour des "
                 "raisons de sécurité : Tuzbair, le mont Bokty et la partie "
                 "basse de Bozzhyra. Le guide les remplace par une étape "
                 "alternative le même jour.",
    "rain_title": "Pluie et force majeure",
    "required_note": "Les champs marqués d'un * sont obligatoires.",
    "route": "Itinéraire",
    "route_label": "Itinéraire",
    "routes": "Itinéraires",
    "search_country": "Rechercher un pays",
    "seats_available": "{n} {word} disponibles",
    "seats_label": "Places",
    "seats_left_one": "{n} {word} restantes",
    "seats_taken_note": "vous réservez {n} places",
    "seats_word": "place|places|places",
    "select_package": "Choisir",
    "select_route": "Choisir l'itinéraire",
    "select_tour_hint": "Choisissez dans la liste",
    "sending": "Envoi en cours",
    "sent": "Demande envoyée",
    "services_price": "Services en option",
    "show_more_departures": "Afficher {n} départs de plus",
    "skip": "Aller au contenu",
    "sold_out": "Complet",
    "start_point": "Aktau — hôtel ou aéroport",
    "stop": "Étape",
    "summary_date": "Date",
    "summary_groups": "Groupes",
    "summary_package": "Formule",
    "summary_route": "Itinéraire",
    "summary_total": "Total",
    "total_price": "Prix total",
    "tour_date": "Date du tour",
    "tour_label": "Tour",
    "tour_price_label": "Prix du tour",
    "tour_text_label": "À propos de ce tour",
    "tour_transport": "Transport",
    "tour_type": "Type de tour",
    "trip_step": "Votre voyage",
    "up_to_guests": "jusqu'à {n} voyageurs",
    "vehicle_type": "4×4 préparé",
    "view_tour": "Voir le tour",
    "your_booking": "Votre réservation",

    "seo_home_title": "Tours en jeep au Mangystau depuis Aktau | "
                      "Mangystau Tour",
    "seo_home_desc": "Tours en 4×4 au Mangystau depuis Aktau et Zhanaozen : "
                     "Bozzhyra, Tuzbair, Sherkala, Kyzylkup et la vallée "
                     "des boules de pierre. Guides locaux, 1 à 7 jours.",
    "seo_tour_desc": "Tour en 4×4 au Mangystau avec un guide local. "
                     "Itinéraire, tarifs et réservation en ligne.",
    "seo_tour_suffix": "tour en jeep au Mangystau depuis Aktau",
}

FULL_I18N["pl"] = {
    "all_points": "Wszystkie miejsca",
    "back": "Wstecz",
    "back_to_site": "Powrót do strony",
    "base_price": "Tour i pakiet",
    "book_group": "Rezerwuj w grupie",
    "book_seats": "Rezerwuj {n} miejsc",
    "book_this_route": "Rezerwuj tę trasę",
    "book_your_tour": "Zarezerwuj swój tour",
    "booking_hero_accent": "podróż",
    "booking_hero_lead": "Twoja",
    "booking_hero_tail": "zaczyna się tutaj",
    "booking_hero_text": "Wybierz trasę i zarezerwuj prywatną wyprawę po "
                         "Mangystau.",
    "booking_kicker": "Rezerwacja",
    "bs_status": "Status",
    "card_days_word": "dni",
    "card_next": "najbliższy wyjazd",
    "card_per_tour": "za tour",
    "choose_route": "Wybierz trasę",
    "choose_route_text": "Jeden dzień, jedna trasa. Wybierz tę, która "
                         "podoba ci się najbardziej.",
    "close": "Zamknij",
    "confirm_24h": "Potwierdzenie w ciągu 24 godzin",
    "contacts_step": "Kontakt",
    "country_code": "Numer kierunkowy",
    "currency": "Waluta",
    "currency_note": "Orientacyjnie, po bieżącym kursie",
    "days": "Dni",
    "departure_date": "Data wyjazdu",
    "departures_none": "Dla tego touru nie zaplanowano jeszcze wyjazdów "
                       "grupowych.",
    "departures_none_hint": "Tour prywatny można zarezerwować na dowolny "
                            "termin.",
    "discover_mangystau": "Odkryj Mangystau",
    "distance": "Dystans",
    "distance_note": "ok.",
    "dress_short": "Wymagany zakryty strój",
    "dress_text": "Shakpak-Ata i Karaman-Ata to czynne meczety podziemne. "
                  "Prosimy o strój zakrywający ramiona i kolana. Kobietom "
                  "zalecamy chustę.",
    "dress_title": "Zwiedzanie meczetów",
    "extra_guest_fee": "Dopłata za osobę",
    "extra_guests": "Dodatkowe osoby",
    "extra_services": "Usługi dodatkowe",
    "extra_services_text": "Opcjonalne, doliczane do sumy. Usługi dzienne "
                           "są naliczane za każdy dzień touru.",
    "extras_title": "Dostępne za dopłatą",
    "form_intro": "Podaj swoje dane i wybierz trasę.",
    "group_card_title": "Wyjazd grupowy",
    "group_dates_label": "Najbliższe wyjazdy",
    "group_filling": "Grupa się tworzy",
    "group_from_days": "Wyjazdy grupowe zaczynają się od tourów "
                       "{days}-dniowych",
    "group_min_note": "Do realizacji wyjazdu potrzeba co najmniej {n} "
                      "uczestników. Jeśli grupa się nie zbierze, nie "
                      "płacisz nic.",
    "group_note": "Jedziesz z innymi. Płacisz za osobę.",
    "group_size": "1–3 osoby na pojazd",
    "group_total_line": "{price} ₸ × {n} osób",
    "group_tour": "Dołącz do grupy",
    "group_word": "grupa",
    "groups": "Grupy",
    "groups_label": "Liczba grup",
    "groups_note": "Jedna grupa = jeden pojazd, do 3 osób. Druga grupa "
                   "podwaja cenę.",
    "groups_word": "grupy",
    "guests_1_3": "1–3 osoby",
    "guests_hint": "Do 3 osób na pojazd",
    "guests_label": "Liczba osób",
    "guests_note": "Do 3 osób w grupie. Od czwartej osoby obowiązuje "
                   "dopłata.",
    "included_title": "Co jest wliczone",
    "language": "Język",
    "map_filter": "Pokaż trasę",
    "map_label": "Mapa",
    "menu": "Menu",
    "most_popular": "Najczęściej wybierany",
    "msg_date": "Wybierz datę touru.",
    "msg_date_far": "Wybierz datę w ciągu najbliższych 18 miesięcy.",
    "msg_date_format": "Nieprawidłowy format daty.",
    "msg_date_past": "Wybierz datę w przyszłości.",
    "msg_departure": "Wybierz datę wyjazdu.",
    "msg_departure_closed": "Rezerwacje na ten wyjazd są zamknięte.",
    "msg_email": "Podaj prawidłowy adres email.",
    "msg_group_only": "Ten tour sprzedawany jest wyłącznie jako wyjazd "
                      "grupowy.",
    "msg_group_tour": "Ten tour nie ma wyjazdów grupowych.",
    "msg_groups": "Liczba grup musi mieścić się między 1 a {max}.",
    "msg_guests": "Liczba osób musi mieścić się między 1 a {max}.",
    "msg_name": "Podaj swoje imię.",
    "msg_ok": "Dziękujemy. Otrzymaliśmy zgłoszenie i wkrótce się "
              "skontaktujemy.",
    "msg_package": "Wybierz pakiet.",
    "msg_phone": "Podaj swój numer telefonu.",
    "msg_route": "Wybierz trasę dla tego touru.",
    "msg_seats": "Na tym wyjeździe zostało tylko {max} miejsc.",
    "msg_tour": "Wybierz tour z listy.",
    "not_selected": "Nie wybrano",
    "once": "jednorazowo",
    "one_fixed_price": "Jedna stała cena",
    "other_date_link": "Potrzebujesz innego terminu? Zarezerwuj tour "
                       "prywatny →",
    "overview": "O tourze",
    "overview_text": "Wszystko, co warto wiedzieć przed wyjazdem.",
    "package": "Pakiet",
    "package_includes": "Zawiera",
    "packages": "Pakiety",
    "packages_text": "Ta sama trasa, inny poziom komfortu i materiału "
                     "filmowego.",
    "packages_title": "Wybierz pakiet",
    "pay_after": "Płatność po potwierdzeniu",
    "per_day": "za dzień",
    "per_person": "za osobę",
    "pick_tour_first": "Wybierz tour, aby zobaczyć tu szczegóły.",
    "price_from": "Cena od",
    "price_on_request": "Cena na zapytanie",
    "private_note": "Tylko twoja grupa. Pojazd jest wyłącznie dla was.",
    "private_tour": "Tour prywatny",
    "private_tour_short": "Tour prywatny",
    "rain_short": "Zamknięte przy deszczu",
    "rain_text": "Przy deszczowej pogodzie część miejsc jest zamykana ze "
                 "względów bezpieczeństwa: Tuzbair, góra Bokty i dolna "
                 "część Bozzhyry. Przewodnik zastępuje je innym punktem "
                 "tego samego dnia.",
    "rain_title": "Deszcz i siła wyższa",
    "required_note": "Pola oznaczone * są obowiązkowe.",
    "route": "Trasa",
    "route_label": "Trasa",
    "routes": "Trasy",
    "search_country": "Szukaj kraju",
    "seats_available": "{n} {word} dostępnych",
    "seats_label": "Miejsca",
    "seats_left_one": "zostało {n} {word}",
    "seats_taken_note": "rezerwujesz {n} miejsc",
    "seats_word": "miejsce|miejsca|miejsc",
    "select_package": "Wybierz",
    "select_route": "Wybierz trasę",
    "select_tour_hint": "Wybierz z listy",
    "sending": "Wysyłanie",
    "sent": "Zgłoszenie wysłane",
    "services_price": "Usługi dodatkowe",
    "show_more_departures": "Pokaż jeszcze {n} wyjazdów",
    "skip": "Przejdź do treści",
    "sold_out": "Brak miejsc",
    "start_point": "Aktau — hotel lub lotnisko",
    "stop": "Przystanek",
    "summary_date": "Data",
    "summary_groups": "Grupy",
    "summary_package": "Pakiet",
    "summary_route": "Trasa",
    "summary_total": "Razem",
    "total_price": "Cena łączna",
    "tour_date": "Data touru",
    "tour_label": "Tour",
    "tour_price_label": "Cena touru",
    "tour_region": "Region",
    "tour_text_label": "O tym tourze",
    "tour_transport": "Transport",
    "tour_type": "Rodzaj touru",
    "trip_step": "Twoja podróż",
    "up_to_guests": "do {n} osób",
    "vehicle_type": "Przygotowany 4×4",
    "view_tour": "Zobacz tour",
    "your_booking": "Twoja rezerwacja",

    "seo_home_title": "Tury jeepem po Mangystau z Aktau | Mangystau Tour",
    "seo_home_desc": "Wyprawy 4×4 po Mangystau z Aktau i Żanaozen: "
                     "Bozzhyra, Tuzbair, Sherkala, Kyzylkup i dolina "
                     "kamiennych kul. Lokalni przewodnicy, 1–7 dni.",
    "seo_tour_desc": "Wyprawa 4×4 po Mangystau z lokalnym przewodnikiem. "
                     "Trasa, ceny i rezerwacja online.",
    "seo_tour_suffix": "tura jeepem po Mangystau z Aktau",
}

FULL_I18N["ja"] = {
    "all_points": "すべてのスポット",
    "back": "戻る",
    "back_to_site": "サイトに戻る",
    "base_price": "ツアーとプラン",
    "book_group": "グループで予約",
    "book_seats": "{n}席を予約",
    "book_this_route": "このルートを予約",
    "book_your_tour": "ツアーを予約する",
    "booking_hero_accent": "旅",
    "booking_hero_lead": "あなたの",
    "booking_hero_tail": "はここから",
    "booking_hero_text": "ルートを選んで、マンギスタウのプライベートツアーを"
                         "ご予約ください。",
    "booking_kicker": "予約",
    "card_days_word": "日間",
    "card_next": "次回出発",
    "card_per_tour": "ツアーあたり",
    "choose_route": "ルートを選ぶ",
    "choose_route_text": "1日に1ルート。お好きなものをお選びください。",
    "close": "閉じる",
    "confirm_24h": "24時間以内に確定のご連絡",
    "contacts_step": "連絡先",
    "country_code": "国番号",
    "currency": "通貨",
    "currency_note": "現在のレートによる概算です",
    "days": "日数",
    "departure_date": "出発日",
    "departures_none": "このツアーのグループ出発はまだ予定されていません。",
    "departures_none_hint": "プライベートツアーはご希望の日程で予約できます。",
    "discover_mangystau": "マンギスタウを旅する",
    "distance": "走行距離",
    "distance_note": "約",
    "dress_short": "肌を覆う服装が必要",
    "dress_text": "シャクパク・アタとカラマン・アタは現役の地下モスクです。"
                  "肩と膝が隠れる服装でお越しください。女性はスカーフの"
                  "着用をおすすめします。",
    "dress_title": "モスクの見学について",
    "extra_guest_fee": "追加人数の料金",
    "extra_guests": "追加の参加者",
    "extra_services": "オプション",
    "extra_services_text": "任意で、合計に加算されます。1日単位のサービスは"
                           "ツアーの全日数分が加算されます。",
    "extras_title": "別料金で追加できるもの",
    "form_intro": "お客様情報を入力し、ルートをお選びください。",
    "group_card_title": "グループ出発",
    "group_dates_label": "今後の出発日",
    "group_filling": "グループ募集中",
    "group_from_days": "グループ出発は{days}日間ツアーからご利用いただけます",
    "group_min_note": "催行には最少{n}名が必要です。グループが成立しなかった"
                      "場合、料金はかかりません。",
    "group_note": "他の参加者と一緒に回ります。料金はお一人様あたりです。",
    "group_size": "1台につき1〜3名",
    "group_total_line": "{price} ₸ × {n}名",
    "group_tour": "グループに参加",
    "group_word": "グループ",
    "groups": "グループ",
    "groups_label": "グループ数",
    "groups_note": "1グループ＝車両1台、最大3名です。2グループ目で料金は"
                   "2倍になります。",
    "groups_word": "グループ",
    "guests_1_3": "1〜3名",
    "guests_hint": "車両1台につき3名まで",
    "guests_label": "参加人数",
    "guests_note": "1グループ3名まで。4名目から追加料金がかかります。",
    "included_title": "料金に含まれるもの",
    "language": "言語",
    "map_filter": "ルートを表示",
    "map_label": "地図",
    "menu": "メニュー",
    "most_popular": "一番人気",
    "msg_date": "ツアーの日付をお選びください。",
    "msg_date_far": "18か月以内の日付をお選びください。",
    "msg_date_format": "日付の形式が正しくありません。",
    "msg_date_past": "未来の日付をお選びください。",
    "msg_departure": "出発日をお選びください。",
    "msg_departure_closed": "この出発日の予約は締め切りました。",
    "msg_email": "有効なメールアドレスを入力してください。",
    "msg_group_only": "このツアーはグループ出発のみの販売です。",
    "msg_group_tour": "このツアーにグループ出発はありません。",
    "msg_groups": "グループ数は1〜{max}の範囲で指定してください。",
    "msg_guests": "人数は1〜{max}の範囲で指定してください。",
    "msg_name": "お名前を入力してください。",
    "msg_ok": "ありがとうございます。お申し込みを受け付けました。"
              "追ってご連絡いたします。",
    "msg_package": "プランをお選びください。",
    "msg_phone": "電話番号を入力してください。",
    "msg_route": "このツアーのルートをお選びください。",
    "msg_seats": "この出発日の残席は{max}席のみです。",
    "msg_tour": "一覧からツアーをお選びください。",
    "not_selected": "未選択",
    "once": "1回のみ",
    "one_fixed_price": "料金は一律",
    "other_date_link": "別の日程をご希望ですか？プライベートツアーはこちら →",
    "overview": "ツアー概要",
    "overview_text": "出発前に知っておきたいことをまとめました。",
    "package": "プラン",
    "package_includes": "含まれるもの",
    "packages": "プラン",
    "packages_text": "ルートは同じ、快適さと撮影サービスの内容が異なります。",
    "packages_title": "プランをお選びください",
    "pay_after": "お支払いは確定後",
    "per_day": "1日あたり",
    "per_person": "お一人様あたり",
    "pick_tour_first": "ツアーを選ぶと、ここに詳細が表示されます。",
    "price_from": "料金",
    "price_on_request": "料金はお問い合わせください",
    "private_note": "貸切です。車両はあなたのグループ専用になります。",
    "private_tour": "プライベートツアー",
    "private_tour_short": "プライベートツアー",
    "rain_short": "雨天時は閉鎖",
    "rain_text": "雨天時は安全のため一部の場所が閉鎖されます（トゥズバイル、"
                 "ボクティ山、ボズジラ下部）。その日のうちに別のスポットへ"
                 "ご案内します。",
    "rain_title": "雨天と不可抗力について",
    "required_note": "＊印の項目は必須です。",
    "route": "ルート",
    "route_label": "ルート",
    "routes": "ルート",
    "search_country": "国を検索",
    "seats_available": "残り{n}{word}",
    "seats_label": "座席",
    "seats_left_one": "残り{n}{word}",
    "seats_taken_note": "{n}席を予約します",
    "seats_word": "席|席|席",
    "select_package": "選ぶ",
    "select_route": "ルートを選ぶ",
    "select_tour_hint": "一覧から選択",
    "sending": "送信中",
    "sent": "送信しました",
    "services_price": "オプション",
    "show_more_departures": "さらに{n}件の出発日を表示",
    "skip": "本文へ移動",
    "sold_out": "満席",
    "start_point": "アクタウ — ホテルまたは空港",
    "stop": "立ち寄り先",
    "summary_date": "日付",
    "summary_groups": "グループ数",
    "summary_package": "プラン",
    "summary_route": "ルート",
    "summary_total": "合計",
    "total_price": "合計金額",
    "tour_date": "ツアー日",
    "tour_label": "ツアー",
    "tour_price_label": "ツアー料金",
    "tour_text_label": "このツアーについて",
    "tour_type": "ツアーの種類",
    "trip_step": "ご旅行の内容",
    "up_to_guests": "{n}名まで",
    "vehicle_type": "装備された4×4",
    "view_tour": "ツアーを見る",
    "your_booking": "ご予約内容",

    "seo_home_title": "アクタウ発マンギスタウ4WDツアー | Mangystau Tour",
    "seo_home_desc": "アクタウ・ジャナオゼン発のマンギスタウ4WDツアー。"
                     "ボズジラ、トゥズバイル、シェルカラ、クズルクプ、"
                     "石球の谷へ。地元ガイド同行、1〜7日間。",
    "seo_tour_desc": "地元ガイドと行くマンギスタウ4WDツアー。ルート、料金、"
                     "オンライン予約。",
    "seo_tour_suffix": "アクタウ発マンギスタウ4WDツアー",
}

FULL_I18N["zh"] = {
    "book_group": "拼团预订",
    "book_seats": "预订 {n} 个座位",
    "card_days_word": "天",
    "card_next": "下次出发",
    "card_per_tour": "每团",
    "departure_date": "出发日期",
    "departures_none": "该行程暂未安排拼团出发。",
    "departures_none_hint": "包团行程可按任意日期预订。",
    "group_card_title": "拼团出发",
    "group_dates_label": "近期出发日",
    "group_filling": "正在组团",
    "group_from_days": "{days} 天及以上的行程可拼团出发",
    "group_min_note": "成行至少需要 {n} 位旅客。若未能成团，不收取任何费用。",
    "group_note": "与其他旅客同行，按人收费。",
    "group_total_line": "{price} ₸ × {n} 人",
    "group_tour": "加入拼团",
    "msg_departure": "请选择出发日期。",
    "msg_departure_closed": "该出发日的预订已截止。",
    "msg_group_only": "该行程仅以拼团形式出售。",
    "msg_group_tour": "该行程没有拼团出发。",
    "msg_seats": "该出发日仅剩 {max} 个座位。",
    "one_day": "一天",
    "other_date_link": "需要其他日期？预订包团行程 →",
    "per_person": "每人",
    "private_note": "仅限您的同行者，整车由您包用。",
    "private_tour_short": "包团行程",
    "seats_available": "尚余 {n} {word}",
    "seats_label": "座位",
    "seats_left_one": "仅剩 {n} {word}",
    "seats_taken_note": "您将预订 {n} 个座位",
    "seats_word": "座|座|座",
    "show_more_departures": "再显示 {n} 个出发日",
    "sold_out": "已售罄",
    "tour_type": "行程类型",
}

# Қазақша мен орысшада бір-екі жол ғана қалған
FULL_I18N["kz"] = {
    "one_day": "БІР КҮН",
}

FULL_I18N["ru"] = {
    "one_day": "ОДИН ДЕНЬ",
}


# Кілт қай сөздікте болса, соған жазамыз. Бұрыннан аудармасы
# бар кілтке тиіспейміз — тек ағылшынша күйінде тұрғандары.
for _code, _pairs in FULL_I18N.items():

    for _store in (TRANSLATIONS, EXTRA_TEXTS, GROUP_TEXTS):

        _base = _store.get("en")

        if not _base:
            continue

        _target = _store.setdefault(_code, {})

        for _key, _value in _pairs.items():

            if _key not in _base:
                continue

            if _target.get(_key, _base[_key]) == _base[_key]:
                _target[_key] = _value


# ===========================================================================
# ГАЛЕРЕЯ: батырма жазулары (8 тіл)
# ---------------------------------------------------------------------------
# Сайт жазулары TRANSLATIONS ішінде тұрады. Жаңа кілттерді барлық
# тілге бірден қосамыз, сонда ешбір тілде ағылшынша жазу қалмайды.
# ===========================================================================

GALLERY_TEXTS = {
    "en": {"gallery_all": "View all photos", "gallery_prev": "Previous photo",
           "gallery_next": "Next photo", "gallery_close": "Close",
           "gallery_pause": "Pause slideshow", "gallery_play": "Play slideshow"},
    "ru": {"gallery_all": "Все фото", "gallery_prev": "Предыдущее фото",
           "gallery_next": "Следующее фото", "gallery_close": "Закрыть",
           "gallery_pause": "Остановить показ", "gallery_play": "Запустить показ"},
    "kz": {"gallery_all": "Барлық фото", "gallery_prev": "Алдыңғы фото",
           "gallery_next": "Келесі фото", "gallery_close": "Жабу",
           "gallery_pause": "Слайдты тоқтату", "gallery_play": "Слайдты қосу"},
    "zh": {"gallery_all": "查看全部照片", "gallery_prev": "上一张",
           "gallery_next": "下一张", "gallery_close": "关闭",
           "gallery_pause": "暂停播放", "gallery_play": "继续播放"},
    "it": {"gallery_all": "Tutte le foto", "gallery_prev": "Foto precedente",
           "gallery_next": "Foto successiva", "gallery_close": "Chiudi",
           "gallery_pause": "Metti in pausa", "gallery_play": "Riprendi"},
    "fr": {"gallery_all": "Toutes les photos", "gallery_prev": "Photo précédente",
           "gallery_next": "Photo suivante", "gallery_close": "Fermer",
           "gallery_pause": "Mettre en pause", "gallery_play": "Reprendre"},
    "pl": {"gallery_all": "Wszystkie zdjęcia", "gallery_prev": "Poprzednie zdjęcie",
           "gallery_next": "Następne zdjęcie", "gallery_close": "Zamknij",
           "gallery_pause": "Zatrzymaj pokaz", "gallery_play": "Wznów pokaz"},
    "ja": {"gallery_all": "すべての写真", "gallery_prev": "前の写真",
           "gallery_next": "次の写真", "gallery_close": "閉じる",
           "gallery_pause": "一時停止", "gallery_play": "再生"},
}

for _code, _pairs in GALLERY_TEXTS.items():
    TRANSLATIONS.setdefault(_code, {}).update(_pairs)


class Tr(dict):
    """
    Аудармасы жоқ кілт EN нұсқасына түседі — бет ешқашан бос шықпайды.
    tr.tours, tr["tours"], tr.get("tours", "-") — үшеуі де жұмыс істейді.
    """

    def __init__(self, language):
        merged = dict(TRANSLATIONS["en"])
        merged.update(TRANSLATIONS.get(language, {}))
        super().__init__(merged)
        self.language = language

    def __getattr__(self, item):
        try:
            return self[item]
        except KeyError:
            return ""


# =========================================================
# TEMPLATE HELPERS
# =========================================================
# record_once — blueprint тіркелген сәтте бір рет іске қосылады.
# Сондықтан __init__.py файлын өзгертудің қажеті жоқ.

@site_bp.record_once
def _register_template_helpers(state):

    app = state.app

    app.jinja_env.filters["money"] = money
    app.jinja_env.filters["nl2br"] = nl2br
    app.jinja_env.filters["cld"] = cld_url

    app.jinja_env.globals.update(
        LANGUAGES=LANGUAGES,
        COUNTRY_CODES=COUNTRY_CODES,
        PACKAGES=PACKAGES,
        html_lang=html_lang,
        media_url=media_url,
        asset=asset,
        usd_rate=usd_rate,
        package_price=package_price,
        tour_package_price=tour_package_price,
        PACKAGE_PRICES=PACKAGE_PRICES,
        get_package=get_package,
        routes_for=routes_for,
        route_options=route_options,
        included_keys=included_keys,
        OVERVIEW_HIGHLIGHTS=OVERVIEW_HIGHLIGHTS,
        ITINERARY_INTRO=ITINERARY_INTRO,
        INCLUDED_TEXT=INCLUDED_TEXT,
        has_route_choice=has_route_choice,
        route_meta=route_meta,
        L=localize,
        translate_duration=translate_duration,
        price_number=price_number,
        duration_days=duration_days,
        SERVICES=SERVICES,
        MAX_PER_GROUP=MAX_PER_GROUP,
        MAX_GROUPS=MAX_GROUPS,
        MAX_GUESTS=MAX_GUESTS,
        extra_person_price=extra_person_price,
        service_price=service_price,
        services_for=services_for,
        get_service=get_service,
        groups_count=groups_count,
        extra_guests_count=extra_guests_count,
        booking_total=booking_total,
        tour_description=tour_description,
        tour_body=tour_body,
        render_tour_text=render_tour_text,
        INDEXED_LANGUAGES=INDEXED_LANGUAGES,
    )

    # flask-wtf орнатылмаған болса, шаблон құламауы үшін
    if "csrf_token" not in app.jinja_env.globals:
        app.jinja_env.globals["csrf_token"] = lambda: ""


# =========================================================
# ЖАҢАЖЫЛДЫҚ ТЕМА
# =========================================================
# Админка → Настройки → «Праздничная тема».
#   авто  — 15 желтоқсаннан 20 қаңтарға дейін өзі қосылады
#   on    — әрқашан қосулы
#   off   — өшірулі
# Стандартты құттықтауда жеңілдік не акция ЖОҚ — бағаны өзің қоясың.

NEWYEAR_GREETING = {
    "en": "Happy New Year {year}! Book your Mangystau adventure",
    "ru": "С Новым годом {year}! Бронируйте приключение в Мангистау",
    "kz": "Жаңа жылыңызбен {year}! Маңғыстау сапарын брондаңыз",
    "zh": "{year} 新年快乐！预订您的曼格斯套之旅",
    "it": "Buon Anno {year}! Prenota la tua avventura nel Mangystau",
    "fr": "Bonne année {year} ! Réservez votre aventure au Mangystau",
    "pl": "Szczęśliwego Nowego Roku {year}! Zarezerwuj przygodę w Mangystau",
    "ja": "{year}年あけましておめでとうございます！マンギスタウの旅をご予約ください",
}

NEWYEAR_TEXTS = {
    "en": {"ny_close": "Close", "ny_snow_off": "Turn snow off", "ny_snow_on": "Turn snow on", "ny_day": "Day mode", "ny_night": "Night mode"},
    "ru": {"ny_close": "Закрыть", "ny_snow_off": "Выключить снег", "ny_snow_on": "Включить снег", "ny_day": "Дневной режим", "ny_night": "Ночной режим"},
    "kz": {"ny_close": "Жабу", "ny_snow_off": "Қарды өшіру", "ny_snow_on": "Қарды қосу", "ny_day": "Күндізгі режим", "ny_night": "Түнгі режим"},
    "zh": {"ny_close": "关闭", "ny_snow_off": "关闭雪花", "ny_snow_on": "开启雪花", "ny_day": "日间模式", "ny_night": "夜间模式"},
    "it": {"ny_close": "Chiudi", "ny_snow_off": "Disattiva la neve", "ny_snow_on": "Attiva la neve", "ny_day": "Modalità giorno", "ny_night": "Modalità notte"},
    "fr": {"ny_close": "Fermer", "ny_snow_off": "Désactiver la neige", "ny_snow_on": "Activer la neige", "ny_day": "Mode jour", "ny_night": "Mode nuit"},
    "pl": {"ny_close": "Zamknij", "ny_snow_off": "Wyłącz śnieg", "ny_snow_on": "Włącz śnieg", "ny_day": "Tryb dzienny", "ny_night": "Tryb nocny"},
    "ja": {"ny_close": "閉じる", "ny_snow_off": "雪を止める", "ny_snow_on": "雪を降らせる", "ny_day": "昼モード", "ny_night": "夜モード"},
}

for _code, _pairs in NEWYEAR_TEXTS.items():
    TRANSLATIONS.setdefault(_code, {}).update(_pairs)


def newyear_context(language, values, today=None):
    """Жаңажылдық тема қосулы ма, қандай жылмен және қандай мәтінмен."""

    today = today or date.today()

    mode = ((values or {}).get("newyear_mode") or "").strip().lower()

    in_season = (
        (today.month == 12 and today.day >= 15)
        or (today.month == 1 and today.day <= 20)
    )

    on = mode == "on" or (mode != "off" and in_season)

    # Желтоқсанда келесі жылды құттықтаймыз
    year = today.year + 1 if today.month == 12 else today.year

    custom = ((values or {}).get("newyear_text") or "").strip()

    text = custom or NEWYEAR_GREETING.get(
        language, NEWYEAR_GREETING["en"]
    ).replace("{year}", str(year))

    return {"on": on, "year": year, "text": text}


@site_bp.after_app_request
def _refresh_pages(response):
    """
    Админкада бірдеңе өзгерсе немесе бронь түссе/тоқтатылса — сақталған
    беттерді тазалаймыз. Чат хабарламалары беттерге әсер етпейді.
    """

    if request.method in ("GET", "HEAD", "OPTIONS"):
        return response

    endpoint = request.endpoint or ""

    if ((endpoint.startswith("admin.") and "chat" not in endpoint
            and endpoint != "admin.login")
            or endpoint.startswith("site.booking")
            or endpoint.startswith("site.cancel")):
        page_cache.clear()

    return response


@site_bp.app_context_processor
def _inject_site_context():
    """
    Бұрын әр роутта language / tr / settings қайталанып жазылатын.
    Енді бір жерде — барлық шаблонға автоматты түрде беріледі.
    """
    language = current_language()

    site_settings = settings()

    return {
        "language": language,
        "tr": Tr(language),
        "settings": site_settings,
        "ny": newyear_context(language, site_settings),
        "now_year": date.today().year,

        # Іздеу жүйелері үшін — толық https мекенжайлар
        "canonical_url": canonical_url,
        "absolute_url": absolute_url,
        "site_base": site_base,

        # Тіл мекенжайлары
        "lang_url": lang_url,
        "seo_alternates": seo_alternates(),
        "seo_noindex": language not in INDEXED_LANGUAGES,
    }


# =========================================================
# ІЗДЕУ ЖҮЙЕЛЕРІ: robots.txt, sitemap.xml, canonical
# =========================================================

def site_base():
    """
    Сайттың толық мекенжайы: https://mangystautour.kz

    nginx-тің артында тұрғандықтан Flask-тің өзі http деп
    ойлайды — шын схеманы X-Forwarded-Proto тақырыбынан
    аламыз. Әйтпесе canonical мен sitemap https емес, http
    сілтемелер береді де, Google екі түрлі сайт деп санайды.
    """

    proto = (
        request.headers.get("X-Forwarded-Proto")
        or request.scheme
        or "https"
    ).split(",")[0].strip()

    host = (
        request.headers.get("X-Forwarded-Host")
        or request.host
        or ""
    ).split(",")[0].strip()

    return "{}://{}".format(proto, host)


def canonical_url(path=None):
    """Беттің жалғыз дұрыс мекенжайы — қайталанбасы үшін."""

    if path is None:
        path = request.path

    return site_base() + path


def absolute_url(url):
    """Суреттің толық мекенжайы — әлеуметтік желілер үшін."""

    url = (url or "").strip()

    if not url:
        return ""

    if url.startswith("http://") or url.startswith("https://"):
        return url

    if not url.startswith("/"):
        url = "/" + url

    return site_base() + url


@site_bp.get("/robots.txt")
def robots_txt():
    """
    Іздеу роботтарына нұсқау.

    Әкімшілік, чат және жеке брондау беттері индекстелмеуі керек:
    оларда басқа адамға керегі жоқ (әрі құпия) мәлімет тұр.
    """

    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /admin",
        "Disallow: /chat/",
        "Disallow: /language/",
        "Disallow: /booking/status",
        "",
        "Sitemap: {}/sitemap.xml".format(site_base()),
        "",
    ]

    return Response("\n".join(lines), mimetype="text/plain")


@site_bp.get("/sitemap.xml")
def sitemap_xml():
    """
    Google-ға сайттың картасы: қандай беттер бар.

    Бұл файлсыз робот беттерді сілтемелер арқылы өзі іздеп
    табуға мәжбүр — ол баяу. Картамен бірнеше күнде индекстейді.
    """

    base = site_base()

    try:
        barlygy = Tour.query.order_by(Tour.sort_order, Tour.id).all()
    except Exception:
        barlygy = []

    tours = [t for t in barlygy if getattr(t, "active", True)]

    # Әр бет әр тілде жеке мекенжай. Бір беттің ішінде
    # xhtml:link арқылы басқа тілдегі нұсқаларын көрсетеміз —
    # Google сол арқылы "бұл аударма, қайталанба емес" деп түсінеді.
    groups = [("site.index", {}, "weekly", "1.0")]

    for tour in tours:
        groups.append((
            "site.tour_detail", {"id": tour.id}, "monthly", "0.9"
        ))

    # Орын беттері: Бозжыра, Тұзбайыр, Шерқала ...
    for place in PLACES:
        groups.append((
            "site.place_page", {"key": place["key"]}, "monthly", "0.8"
        ))

    groups.append(("site.booking", {}, "monthly", "0.6"))

    bugin = date.today().isoformat()

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"',
        '        xmlns:xhtml="http://www.w3.org/1999/xhtml">',
    ]

    for endpoint, args, freq, priority in groups:

        if not localized_endpoint(endpoint):
            # Тіл мекенжайы жоқ бет — бір жолмен жазамыз
            try:
                loc = base + url_for(endpoint, **args)
            except Exception:
                continue

            parts.append("  <url>")
            parts.append("    <loc>{}</loc>".format(escape(loc)))
            parts.append("    <lastmod>{}</lastmod>".format(bugin))
            parts.append("    <changefreq>{}</changefreq>".format(freq))
            parts.append("    <priority>{}</priority>".format(priority))
            parts.append("  </url>")
            continue

        alternates = []

        for code in INDEXED_LANGUAGES:
            try:
                alternates.append((
                    code,
                    base + url_for(endpoint, language=code, **args),
                ))
            except Exception:
                continue

        for code, loc in alternates:
            parts.append("  <url>")
            parts.append("    <loc>{}</loc>".format(escape(loc)))

            for other_code, other_loc in alternates:
                parts.append(
                    '    <xhtml:link rel="alternate" '
                    'hreflang="{}" href="{}"/>'.format(
                        html_lang(other_code), escape(other_loc)
                    )
                )

            parts.append("    <lastmod>{}</lastmod>".format(bugin))
            parts.append("    <changefreq>{}</changefreq>".format(freq))
            parts.append("    <priority>{}</priority>".format(priority))
            parts.append("  </url>")

    parts.append("</urlset>")

    return Response("\n".join(parts), mimetype="application/xml")


# =========================================================
# MAIN SITE
# =========================================================

@site_bp.get("/")
@site_bp.get("/<lang:language>/")
def index():

    # Префикссіз "/" келсе — тіл мекенжайына бұрамыз
    moved = language_redirect()

    if moved:
        return moved

    return page_cache.cached(site_base(), _index_html)


def _index_html():

    all_route_rows()

    tours = (
        Tour.query
        .filter_by(active=True)
        .order_by(Tour.sort_order)
        .all()
    )

    # Отзывы из базы — только включённые. Если пусто, шаблон покажет
    # встроенные отзывы, чтобы блок не был пустым.
    try:
        db_reviews = (
            Review.query
            .filter_by(active=True)
            .order_by(Review.created_at.desc())
            .all()
        )
    except Exception:
        _db_rollback()
        db_reviews = []

    language = session.get("language", DEFAULT_LANGUAGE)

    if language not in LANGUAGE_CODES:
        language = DEFAULT_LANGUAGE

    # Тур карточкасындағы «P / G» ауыстырғышы үшін
    group_data = tours_group_data(tours, language)

    spots, spots_photo = place_cards(language)

    return render_template(
        "index.html",
        tours=tours,
        group_data=group_data,
        group_days=group_days_data(tours, group_data),
        map_data=map_data(tours, language),
        place_links=spots,
        places_photo=spots_photo,
        place_ui=PLACE_UI.get(language) or PLACE_UI["en"],
        gallery=gallery_images(),
        gallery_slots=gallery_slots(),
        gallery_items=gallery_flat(),
        db_reviews=db_reviews,
    )


# =========================================================
# FAVICON
# =========================================================
# Браузер ең алдымен сайттың түбіріндегі /favicon.ico файлын сұрайды.
# Бұрын бұл жол жоқ еді — сондықтан қойындыда белгіше шықпайтын.

@site_bp.get("/favicon.ico")
def favicon():
    return send_from_directory(
        current_app.static_folder,
        "favicon.ico",
        mimetype="image/vnd.microsoft.icon",
        max_age=60 * 60 * 24 * 7,
    )


@site_bp.get("/apple-touch-icon.png")
@site_bp.get("/apple-touch-icon-precomposed.png")
def apple_touch_icon():
    return send_from_directory(
        current_app.static_folder,
        "apple-touch-icon.png",
        mimetype="image/png",
        max_age=60 * 60 * 24 * 7,
    )


# =========================================================
# TOUR DETAIL
# =========================================================

@site_bp.get("/tour/<int:id>")
@site_bp.get("/<lang:language>/tour/<int:id>")
def tour_detail(id):

    # Префикссіз /tour/3 келсе — тіл мекенжайына бұрамыз
    moved = language_redirect()

    if moved:
        return moved

    return page_cache.cached(site_base(), lambda: _tour_html(id))


def _tour_html(id):

    tour = db.get_or_404(Tour, id)

    selected_package = request.args.get("package", DEFAULT_PACKAGE)

    if selected_package not in PACKAGE_CODES:
        selected_package = DEFAULT_PACKAGE

    # Бір күндік турда бағыт таңдалады (?route=3)
    try:
        selected_route = int(request.args.get("route") or 0)
    except (TypeError, ValueError):
        selected_route = 0

    language = session.get("language", DEFAULT_LANGUAGE)

    if language not in LANGUAGE_CODES:
        language = DEFAULT_LANGUAGE

    # Топтық шығу. Жоқ болса — group None, бетте P / G мүлде шықпайды.
    group = tour_group_info(tour, language)

    departures = []

    if group:
        departures = [
            departure_data(item, language)
            for item in departures_for(tour)
        ]

    return render_template(
        "tour_detail.html",
        tour=tour,
        selected_package=selected_package,
        selected_route=selected_route,
        group=group,
        departures=departures,
    )


# Мәзірдегі «О нас» енді орындар бөліміне апарады
for _code, _ui in PLACE_UI.items():
    if _code in TRANSLATIONS:
        TRANSLATIONS[_code]["about"] = _ui["nav"]


# =========================================================
# ОРЫН БЕТТЕРІ — /ru/place/bozzhyra
# =========================================================
# Мәтіндер places_data.py файлында. Осы орынға баратын турлар
# маршрут атауларынан өздігінен табылады (points_for_tour).

def place_links(language):
    """Орын беттерінің сілтемелері — басты бет пен орын беттеріне."""

    return [
        {
            "key": p["key"],
            "name": p["text"][language]["name"],
            "short": p["text"][language]["see"][0],
            "url": url_for(
                "site.place_page", language=language, key=p["key"]
            ),
        }
        for p in PLACES
    ]


def place_cards(language):
    """
    Басты беттегі орын карточкалары.
    Алты орынның БӘРІНІҢ фотосы табылса ғана фотомен шығады,
    әйтпесе бәрі мәтінмен — аралас болып кетпес үшін.
    """

    cards = place_links(language)
    points = {p["key"]: p for p in MAP_POINTS}

    for card in cards:
        card["image"] = place_image(points[card["key"]], [], 800)
        card["full"] = place_image(points[card["key"]], [])

    return cards, all(card["image"] for card in cards)


def place_image(point, tours, width=1920):
    """Алдымен галереядағы осы атты фото, болмаса карта/тур суреті."""

    for item in gallery_flat():
        caption = (item.get("caption") or "").lower()

        if caption and any(a in caption for a in point["aliases"]):
            return cld_url(item["url"], width)

    found = find_point_image(point)

    if found:
        return found

    for tour in tours:
        found = media_url(getattr(tour, "image", ""))
        if found:
            return cld_url(found, width)

    return ""


@site_bp.get("/place/<key>")
@site_bp.get("/<lang:language>/place/<key>")
def place_page(key):

    place = PLACES_BY_KEY.get(key)
    point = next((p for p in MAP_POINTS if p["key"] == key), None)

    if not place or not point:
        abort(404)

    moved = language_redirect()

    if moved:
        return moved

    return page_cache.cached(
        site_base(), lambda: _place_html(key, place, point)
    )


def _place_html(key, place, point):

    all_route_rows()

    language = session.get("language", DEFAULT_LANGUAGE)

    if language not in PLACE_UI:
        language = DEFAULT_LANGUAGE

    tours = (
        Tour.query
        .filter_by(active=True)
        .order_by(Tour.sort_order)
        .all()
    )

    visiting = [t for t in tours if key in points_for_tour(t)]
    text = place["text"][language]
    image = place_image(point, visiting or tours)

    # Басты беттегі карточканың суреті: үлкені жүктелгенше соның орнында тұрады
    thumb = place_image(point, visiting or tours, 800)
    home = site_base() + url_for("site.index", language=language)

    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "TouristAttraction",
                "name": text["name"],
                "description": text["lead"],
                "url": canonical_url(),
                "image": absolute_url(image),
                "geo": {
                    "@type": "GeoCoordinates",
                    "latitude": point["lat"],
                    "longitude": point["lng"],
                },
                "address": {
                    "@type": "PostalAddress",
                    "addressRegion": "Mangystau Region",
                    "addressCountry": "KZ",
                },
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1,
                     "name": "Mangystau Tour", "item": home},
                    {"@type": "ListItem", "position": 2,
                     "name": text["name"], "item": canonical_url()},
                ],
            },
        ],
    }

    return render_template(
        "place.html",
        key=key,
        place=text,
        km=place["km"],
        ui=PLACE_UI[language],
        image=image,
        thumb=thumb,
        tours=visiting or tours,
        visiting=bool(visiting),
        place_links=place_links(language),
        schema=schema,
    )


# =========================================================
# BOOKING
# =========================================================

def booking_tours_data(tours, language):
    """
    Брондау бетіндегі тірі карточка үшін тур деректері.
    {тур id: {title, image, duration, days, prices: {basic: ...}}}
    """
    data = {}

    for tour in tours:
        days = duration_days(getattr(tour, "duration", "")) or 1

        prices = {}
        for package in PACKAGES:
            prices[package["code"]] = tour_package_price(tour, package["code"])

        data[str(tour.id)] = {
            "title": getattr(tour, "title", ""),
            "image": media_url(getattr(tour, "image", "")),
            "duration": translate_duration(getattr(tour, "duration", ""), language),
            "days": days,
            "prices": prices,
            "has_routes": bool(route_options(tour)),
        }

    return data


def route_choices(tours):
    """
    {тур id: [{"n": 1, "title": "..."}]} — booking бетіндегі JS
    осы арқылы бағыт тізімін толтырады.
    Тек бір күндік турлар кіреді.
    """
    language = session.get("language", DEFAULT_LANGUAGE)
    data = {}

    for tour in tours:
        options = route_options(tour)
        if options:
            data[str(tour.id)] = [
                {
                    "n": item["n"],
                    "title": localize(item["title"], language),
                    "price": item.get("price") or 0,
                }
                for item in options
            ]

    return data


EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$")

MAX_BOOKING_DAYS = 550          # шамамен 18 ай


# =========================================================
# ӨТІНІМНІҢ НӨМІРІ
# =========================================================
# Әр өтінімге MTX7M53H6HM тәрізді нөмір беріледі. Клиент сол
# нөмірмен брондауын тауып, керек болса өзі бас тарта алады.
#
# Әліпбиде 0/O және 1/I жоқ — телефонмен оқығанда шатаспау үшін.

BOOKING_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

# Клиентке көрсетілетін күй: орысша статус → аударма кілті
CLIENT_STATUS_KEYS = {
    "Новая": "bs_new",
    "В работе": "bs_in_work",
    "Подтверждена": "bs_confirmed",
    "Отменена": "bs_cancelled",
}


def generate_booking_code():
    """Қайталанбайтын нөмір құрады."""
    import secrets

    for _ in range(25):
        code = "MT" + "".join(
            secrets.choice(BOOKING_CODE_ALPHABET) for _ in range(9)
        )

        if not Booking.query.filter_by(code=code).first():
            return code

    # Өте сирек жағдай — бәрібір қайталанбайтын нәрсе қайтарамыз
    return "MT{}".format(int(datetime.utcnow().timestamp()))


def booking_code(item):
    """
    Нөмірді көрсету. Ескі өтінімдерде code бағанасы бос —
    ондайда id-дан MT000123 деп құрастырамыз.
    """
    code = (getattr(item, "code", "") or "").strip()

    if code:
        return code

    return "MT{:06d}".format(getattr(item, "id", 0) or 0)


def find_booking_by_code(value):
    """Бос орын, сызықша, кіші әріп — бәрін кешіреміз."""
    clean = re.sub(r"[^A-Za-z0-9]", "", str(value or "")).upper()

    if not clean:
        return None

    found = Booking.query.filter_by(code=clean).first()

    if found:
        return found

    # Ескі өтінім: MT000123
    if clean.startswith("MT") and clean[2:].isdigit():
        return db.session.get(Booking, int(clean[2:]))

    return None


# =========================================================
# ТОПТЫҚ БРОНДАУ
# =========================================================


def booking_extra(tours, language):
    """
    Брондау бетіне топтық тур үшін керек деректер.
    Үш render_template шақыруы да осыны қолданады — сонда
    біреуінде жаңарып, екіншісінде ескіріп қалмайды.
    """

    available = []

    if Departure is not None:
        available = group_tours(tours)

    departures = booking_departures_data(tours, language)

    return {
        # Топтық режим мүлде бар ма (модель бар, шығулар жоспарланған)
        "group_available": bool(departures),

        # Тек топпен сатылатын турлар — жеке режимде көрінбейді
        "group_only_ids": [str(t.id) for t in tours if tour_group_only(t)],

        # Қай турларда топтық шығу бар
        "group_tour_ids": [str(t.id) for t in available if str(t.id) in departures],

        # {тур id: [шығулар]}
        "departures_data": departures,

        "group_min_days": GROUP_MIN_DAYS,
        "group_seats_min": GROUP_SEATS_MIN,
        "group_max_seats": GROUP_MAX_SEATS_PER_BOOKING,
    }


def booking_group_post(form, tours, language, tr):
    """
    Топтық брондауды сақтау.

    Жеке турдан мүлде бөлек жүреді: пакет те, бағыт та, көлік саны да
    жоқ. Клиент бекітілген шығуды таңдап, орын санын көрсетеді.

    Турды формадан АЛМАЙМЫЗ — шығудың өзінен аламыз. Сонда клиент
    формаға басқа тур жазып, арзан бағамен қымбат тур алмайды.
    """

    errors = []

    name = (form.get("name") or "").strip()
    email = (form.get("email") or "").strip()
    country_code = (form.get("country_code") or "+7").strip()
    phone_number = (form.get("phone") or "").strip()
    message = (form.get("message") or "").strip()

    # --- ШЫҒУ -------------------------------------------------

    departure = None

    try:
        departure_id = int(form.get("departure") or 0)
    except (TypeError, ValueError):
        departure_id = 0

    if Departure is None or not departure_id:
        errors.append(tr.msg_departure)
    else:
        departure = db.session.get(Departure, departure_id)

        if departure is None:
            errors.append(tr.msg_departure)
        elif not departure_bookable(departure):
            errors.append(tr.msg_departure_closed)

    # --- ОРЫН САНЫ --------------------------------------------

    try:
        seats = int(form.get("seats") or 1)
    except (TypeError, ValueError):
        seats = 0

    if departure is not None and not errors:

        left = departure_left(departure)
        ceiling = min(left, GROUP_MAX_SEATS_PER_BOOKING)

        if not 1 <= seats <= ceiling:
            errors.append(tr.msg_seats.replace("{max}", str(ceiling)))

    # --- ҚАЛҒАН ӨРІСТЕР ---------------------------------------

    if not name:
        errors.append(tr.msg_name)

    if not phone_number:
        errors.append(tr.msg_phone)

    if not email or not EMAIL_RE.match(email):
        errors.append(tr.msg_email)

    # --- ҚАТЕ БОЛСА -------------------------------------------

    if errors:

        for text in errors:
            flash(text, "error")

        return render_template(
            "booking.html",
            tours=tours,
            preselected=(departure.tour if departure is not None else None),
            selected_package=DEFAULT_PACKAGE,
            selected_route=0,
            selected_services=[],
            route_choices=route_choices(tours),
            tours_data=booking_tours_data(tours, language),
            form_data=form,
            selected_mode="group",
            selected_departure=departure_id,
            **booking_extra(tours, language)
        )

    # --- САҚТАУ -----------------------------------------------

    summary = group_total(departure, seats)

    # Тур атауы: шығудың туры болмаса (тур өшірілген), кодпен жазамыз
    tour_title = ""

    if getattr(departure, "tour", None) is not None:
        tour_title = departure.tour.title or ""

    if not tour_title:
        tour_title = "{} ({} {})".format(
            departure.tour_code or "Group", departure.days or 0, tr.days
        )

    label = date_range_label(
        departure.start_date, getattr(departure, "end_date", None), language
    )

    # Бұл жазба КЛИЕНТКЕ емес, админге арналған: өтінімдер бетінде
    # және Telegram-да көрінеді. Сондықтан клиенттің тілінде емес,
    # әрқашан орысша жазылады — әйтпесе қытай тілінде брондаған
    # клиенттің өтінімін оқу мүмкін болмай қалады.
    details = [
        "[В группе · {} ₸]".format(money(summary["total"])),
        "Выезд: {}".format(date_range_label(
            departure.start_date, getattr(departure, "end_date", None), "ru")),
        "Мест: {}".format(seats),
        "{} ₸ × {} = {} ₸".format(
            money(summary["price_per_person"]), seats, money(summary["total"])
        ),
    ]

    booking_row = Booking(
        name=name,
        email=email,
        phone="{} {}".format(country_code, phone_number),
        tour=tour_title,
        guests=seats,
        tour_date=departure.start_date,
        message=message,
    )

    # Топтық турға тиесілі бағаналар. Ескі базада жоқ болса,
    # мәліметтің бәрі message ішінде қалады — өтінім жоғалмайды.

    if hasattr(booking_row, "mode"):
        booking_row.mode = "group"

    if hasattr(booking_row, "departure_id"):
        booking_row.departure_id = departure.id

    if hasattr(booking_row, "seats"):
        booking_row.seats = seats

    if hasattr(booking_row, "total_price"):
        booking_row.total_price = summary["total"]

    # Топтық турда пакет жоқ, бірақ бағана NULL қалмауы үшін
    if hasattr(booking_row, "package"):
        booking_row.package = DEFAULT_PACKAGE

    if hasattr(booking_row, "groups"):
        booking_row.groups = 0

    if hasattr(booking_row, "services"):
        booking_row.services = ""

    booking_row.message = (message + "\n\n" + "\n".join(details)).strip()

    if hasattr(booking_row, "code"):
        booking_row.code = generate_booking_code()

    booking_row.language = language

    db.session.add(booking_row)
    db.session.commit()

    booking_mail_new(booking_row)

    # --- TELEGRAM ---------------------------------------------

    if telegram_notify is not None:
        try:
            text, buttons = telegram_notify.booking_message(
                booking_row,
                tour_title=tour_title,
                package_name="В группе",
                total=money(summary["total"]),
                details=details[1:],
            )
            telegram_notify.notify(text, buttons, topic="booking")
        except Exception:
            current_app.logger.exception("Telegram хабарламасын құру сәтсіз")

    # Топ жиналды / орын толды деген бөлек хабар
    departure_milestone(departure, seats, tour_title, label)

    return redirect(
        url_for("site.booking_status", code=booking_code(booking_row), new=1)
    )


def departure_milestone(departure, seats, tour_title, label):
    """
    Шығу маңызды шекараны аттағанда Telegram-ға хабарлайды.

    Екі сәт маңызды:
      • ең аз сан жиналды — тур ШЫҒАТЫНЫ АНЫҚ болды, клиенттерге
        растау жіберуге болады
      • орын толды — жарнаманы тоқтатып, келесі күнге бағыттау керек

    Хабар жетпей қалса да брондау бұзылмайды: бәрі try ішінде.
    """

    if telegram_notify is None or departure is None:
        return

    try:
        keyin = departure_taken(departure)
        deyin = keyin - int(seats or 0)

        az = int(getattr(departure, "seats_min", 0) or 0)
        bari = int(getattr(departure, "seats_total", 0) or 0)

        text = None

        if bari > 0 and keyin >= bari and deyin < bari:
            text = (
                "🔴 ОРЫН ҚАЛМАДЫ\n\n"
                "{}\n{}\n\n"
                "{} орынның бәрі сатылды. Жарнамада келесі күнді көрсетіңіз."
            ).format(tour_title, label, bari)

        elif az > 1 and keyin >= az and deyin < az:
            text = (
                "🟢 ТОП ЖИНАЛДЫ\n\n"
                "{}\n{}\n\n"
                "{} адам жазылды — тур шығады. Клиенттерге растау жіберіңіз.\n"
                "Қалған орын: {}"
            ).format(tour_title, label, keyin, max(0, bari - keyin))

        if text is None:
            return

        try:
            telegram_notify.notify(text, [], topic="booking")
        except TypeError:
            telegram_notify.notify(text)

    except Exception:
        current_app.logger.exception("Шығу туралы хабар жіберілмеді")


@site_bp.route("/booking", methods=["GET", "POST"])
def booking():

    language = session.get("language", DEFAULT_LANGUAGE)

    if language not in LANGUAGE_CODES:
        language = DEFAULT_LANGUAGE

    tr = Tr(language)

    tours = (
        Tour.query
        .filter_by(active=True)
        .order_by(Tour.sort_order)
        .all()
    )

    # -----------------------------------------------------
    # GET — форманы ашу
    # -----------------------------------------------------

    if request.method == "GET":

        # ?tour=3 немесе ?tour=TWO DAY ULTIMATE — екеуі де жұмыс істейді
        raw_tour = (request.args.get("tour") or "").strip()

        preselected = None

        if raw_tour.isdigit():
            preselected = db.session.get(Tour, int(raw_tour))

        if preselected is None and raw_tour:
            preselected = Tour.query.filter_by(title=raw_tour).first()

        selected_package = request.args.get("package", DEFAULT_PACKAGE)

        if selected_package not in PACKAGE_CODES:
            selected_package = DEFAULT_PACKAGE

        try:
            selected_route = int(request.args.get("route") or 0)
        except (TypeError, ValueError):
            selected_route = 0

        # ?mode=group — тур бетіндегі «Топпен» батырмасынан келеді
        selected_mode = (request.args.get("mode") or "").strip().lower()

        if selected_mode != "group":
            selected_mode = "private"

        try:
            selected_departure = int(request.args.get("departure") or 0)
        except (TypeError, ValueError):
            selected_departure = 0

        return render_template(
            "booking.html",
            tours=tours,
            preselected=preselected,
            selected_package=selected_package,
            selected_route=selected_route,
            selected_services=[],
            route_choices=route_choices(tours),
            tours_data=booking_tours_data(tours, language),
            form_data=None,
            selected_mode=selected_mode,
            selected_departure=selected_departure,
            **booking_extra(tours, language)
        )

    # -----------------------------------------------------
    # HONEYPOT
    # -----------------------------------------------------
    # Боттар бұл өрісті толтырады, адам көрмейді.
    # Ботқа сәтті сияқты көрсетіп, ештеңе сақтамаймыз.

    if request.form.get("website"):
        flash(tr.msg_ok, "success")
        return redirect(url_for("site.booking"))

    form = request.form

    # -----------------------------------------------------
    # РЕЖИМ: жеке тур ма, топтық па
    # -----------------------------------------------------
    # Топтық брондау мүлде басқа логика (баға адам басына, күн
    # бекітілген), сондықтан бөлек функцияға жібереміз. Жеке турдың
    # жолы бұрынғыдай қалады.

    mode = (form.get("mode") or "private").strip().lower()

    if mode == "group" and Departure is not None:
        return booking_group_post(form, tours, language, tr)

    name = (form.get("name") or "").strip()
    email = (form.get("email") or "").strip()
    country_code = (form.get("country_code") or "+7").strip()
    phone_number = (form.get("phone") or "").strip()
    tour_raw = (form.get("tour") or "").strip()
    package = (form.get("package") or DEFAULT_PACKAGE).strip()
    tour_date_text = (form.get("tour_date") or "").strip()
    message = (form.get("message") or "").strip()

    # қосымша қызметтер (checkbox)
    selected_services = [
        code for code in form.getlist("services") if code in SERVICE_CODES
    ]

    try:
        selected_route = int(form.get("route") or 0)
    except (TypeError, ValueError):
        selected_route = 0

    errors = []

    # --- ТУР: базада бар ма? ---------------------------------
    # Бұрын форманың кез келген мәтіні сол күйі сақталатын.

    selected_tour = None

    if tour_raw.isdigit():
        selected_tour = db.session.get(Tour, int(tour_raw))

    if selected_tour is None and tour_raw:
        selected_tour = Tour.query.filter_by(title=tour_raw).first()

    if selected_tour is None:
        errors.append(tr.msg_tour)

    # Тек топпен сатылатын турды жеке брондауға болмайды.
    # Бетте ол көрінбейді, бірақ форманы қолмен жіберуге болады.
    elif tour_group_only(selected_tour):
        errors.append(tr.msg_group_only)
        selected_tour = None

    # --- БАҒЫТ (тек бір күндік турда) --------------------------

    route_title = ""
    route_price = 0

    if selected_tour is not None:
        options = route_options(selected_tour)

        if options:
            # Бір күндік тур: бағыт МІНДЕТТІ
            match = [r for r in options if r["n"] == selected_route]

            if not match:
                errors.append(tr.msg_route)
            else:
                route_title = localize(match[0]["title"], language)
                # Бағыттың өз бағасы болса, сол қолданылады
                route_price = match[0].get("price") or 0

            # Бір күндік турда пакет жоқ — әрқашан базалық
            package = DEFAULT_PACKAGE

    # --- ПАКЕТ ------------------------------------------------

    if package not in PACKAGE_CODES:
        errors.append(tr.msg_package)
        package = DEFAULT_PACKAGE

    # --- ҚОСЫМША ҚЫЗМЕТТЕР -----------------------------------
    # Формадан келген белгісіз кодтарды алып тастаймыз

    chosen_services = [
        code for code in form.getlist("services")
        if code in SERVICE_CODES
    ]

    # --- ҚОНАҚ САНЫ -------------------------------------------
    # Бір көлікке 3 адам. 4-ші адамнан екінші көлік қосылады,
    # оның ақысы booking_total() ішінде есептеледі.

    try:
        groups = int(form.get("groups") or 1)
    except (TypeError, ValueError):
        groups = 0

    if not 1 <= groups <= MAX_GROUPS:
        errors.append(tr.msg_groups.replace("{max}", str(MAX_GROUPS)))

    # --- ҚОНАҚ САНЫ -------------------------------------------
    # Топ саны көліктің санын береді, ал қонақ саны нақты адам саны.
    # Бір көлікке 3 адамнан аспауы керек.

    try:
        guests = int(form.get("guests") or 0)
    except (TypeError, ValueError):
        guests = 0

    max_guests = max(groups, 1) * MAX_PER_GROUP

    if guests and not 1 <= guests <= max_guests:
        errors.append(tr.msg_guests.replace("{max}", str(max_guests)))

    # --- КҮН ---------------------------------------------------
    # input min= тек браузерде істейді, сондықтан серверде де тексереміз.

    tour_date = None

    if not tour_date_text:
        errors.append(tr.msg_date)
    else:
        try:
            tour_date = date.fromisoformat(tour_date_text)
        except ValueError:
            errors.append(tr.msg_date_format)
        else:
            if tour_date < date.today():
                errors.append(tr.msg_date_past)
            elif tour_date > date.today() + timedelta(days=MAX_BOOKING_DAYS):
                errors.append(tr.msg_date_far)

    # --- ҚАЛҒАН ӨРІСТЕР ---------------------------------------

    if not name:
        errors.append(tr.msg_name)

    if not phone_number:
        errors.append(tr.msg_phone)

    if not email or not EMAIL_RE.match(email):
        errors.append(tr.msg_email)

    # -----------------------------------------------------
    # ҚАТЕ БОЛСА
    # -----------------------------------------------------
    # Бұрын redirect жасалатын да, пайдаланушы жазғанының бәрі
    # жоғалатын. Енді форма толтырылған күйі қайта көрсетіледі.

    if errors:

        for text in errors:
            flash(text, "error")

        return render_template(
            "booking.html",
            tours=tours,
            preselected=selected_tour,
            selected_package=package,
            selected_route=selected_route,
            selected_services=selected_services,
            route_choices=route_choices(tours),
            tours_data=booking_tours_data(tours, language),
            form_data=form,
            selected_mode="private",
            selected_departure=0,
            **booking_extra(tours, language)
        )

    # -----------------------------------------------------
    # САҚТАУ
    # -----------------------------------------------------

    summary = booking_total(
        selected_tour, package, groups, chosen_services,
        unit_price=route_price or None,
    )

    total = summary["total"]

    package_name = get_package(package)["name"]

    # Өтінімнің толық мазмұны — менеджер бәрін бір жерден көреді

    details = ["[{} · {} ₸]".format(package_name, money(total))]

    # Бір күндік турда таңдалған бағыт
    if route_title:
        details.append("{}: {}".format(tr.route_label, route_title))

    if guests:
        details.append("{}: {}".format(tr.guests_label, guests))

    if summary["groups"] > 1:
        details.append("{}: {} × {} ₸".format(
            tr.groups_label, summary["groups"], money(summary["one_group"])
        ))

    # Пакетте бар қызметтерді бөлек жазбаймыз — олар тегін,
    # әйтпесе өтінімде "0 ₸" деген түсініксіз жол шығады.
    paid_services = [
        code for code in chosen_services
        if not is_included(get_service(code) or {}, package)
    ]

    if paid_services:
        names = [
            localize(get_service(code)["name"], language)
            for code in paid_services
        ]
        details.append("{}: {} ({} ₸)".format(
            tr.extra_services, ", ".join(names), money(summary["services"])
        ))

    booking_row = Booking(
        name=name,
        email=email,
        phone="{} {}".format(country_code, phone_number),
        tour=selected_tour.title,
        guests=guests or summary["guests"],
        tour_date=tour_date,
        message=message,
    )

    # Booking моделінде package / total бағаналары бар болса — жазамыз.
    # Жоқ болса, ақпарат жоғалмас үшін message ішіне қосамыз.

    if hasattr(booking_row, "package"):
        booking_row.package = package
    if hasattr(booking_row, "total_price"):
        booking_row.total_price = total
    if hasattr(booking_row, "route"):
        booking_row.route = route_title

    if hasattr(booking_row, "groups"):
        booking_row.groups = summary["groups"]

    if hasattr(booking_row, "services"):
        booking_row.services = ",".join(chosen_services)

    # Модельде арнайы бағаналар жоқ болса, ақпарат жоғалмас үшін
    # бәрін message ішіне жазамыз.

    booking_row.message = (message + "\n\n" + "\n".join(details)).strip()

    # Өтінімнің нөмірі — клиент осымен брондауын тауып, бас тарта алады
    if hasattr(booking_row, "code"):
        booking_row.code = generate_booking_code()

    booking_row.language = language

    db.session.add(booking_row)
    db.session.commit()

    booking_mail_new(booking_row)

    # -----------------------------------------------------
    # TELEGRAM ХАБАРЛАМАСЫ
    # -----------------------------------------------------
    # Фонда жіберіледі: Telegram жауап бермей қалса да, клиент
    # растауды бірден көреді. Хабар жетпесе, өтінім базада қалады.

    if telegram_notify is not None:
        try:
            text, buttons = telegram_notify.booking_message(
                booking_row,
                tour_title=selected_tour.title,
                package_name=package_name,
                total=money(total),
                details=details[1:],          # бірінші жол — баға, ол бөлек тұр
            )
            telegram_notify.notify(text, buttons, topic="booking")
        except Exception:
            current_app.logger.exception("Telegram хабарламасын құру сәтсіз")

    # Рақмет бетіне — клиент сонда өз нөмірін көреді
    return redirect(
        url_for("site.booking_status", code=booking_code(booking_row), new=1)
    )


# =========================================================
# БРОНЬ ТУРАЛЫ ХАТ (email_notify.py)
# =========================================================

# Статус → хаттың түрі. «В работе» туралы хат бармайды.
MAIL_EVENTS = {"Подтверждена": "confirmed", "Отменена": "cancelled"}


def booking_mail(item, event, delay=None):
    """
    Клиентке бронь туралы хат. Кетсе — True.
    Қате шықса да бронь бұзылмайды.
    """

    try:
        if (email_notify is None or not email_notify.is_enabled()
                or not email_notify.valid(item.email)):
            return False

        if event == "new":
            # Біреу бөтен адрес жазып, хатпен мазаламасын:
            # бір адреске тәулігіне 3 хаттан артық емес
            day_ago = datetime.utcnow() - timedelta(days=1)

            if Booking.query.filter(
                Booking.email == item.email,
                Booking.created_at >= day_ago,
            ).count() > 3:
                return False

        elif item.tour_date and item.tour_date < date.today():
            # Өтіп кеткен турдың статусын реттегенде хат жібермейміз
            return False

        language = item.language or ""

        if language not in LANGUAGE_CODES:
            language = "ru" if (item.phone or "").startswith("+7") else "en"

        words = Tr(language)
        when = date_label(item.tour_date, language) if item.tour_date else ""

        if item.departure_id and Departure is not None:
            departure = db.session.get(Departure, item.departure_id)

            if departure is not None:
                when = date_range_label(
                    departure.start_date, departure.end_date, language
                )

        price = ""

        if item.total_price:
            price = "{} ₸".format(money(item.total_price))
            rate = usd_rate()

            if rate and language not in ("ru", "kz"):
                price += " (≈ ${})".format(money(item.total_price / rate))

        code = booking_code(item)

        letter = email_notify.build_booking(
            event, language, item.name,
            [
                (words.bs_number, code),
                (words.bs_tour, item.tour),
                (words.bs_route, item.route),
                (words.tour_date, when),
                (words.bs_guests, item.guests or 1),
                (words.bs_total, price),
            ],
            # Қысқа тура сілтеме: бағыттайтын (redirect) сілтемені
            # пошталар спам деп санауы мүмкін
            site_base() + url_for(
                "site.booking_status", code=code, lang=language
            ),
            settings().get("whatsapp", ""),
        )

        email_notify.notify_booking(
            current_app._get_current_object(),
            item.id, event, item.status or "", letter, delay,
        )
        return True

    except Exception:
        _db_rollback()
        current_app.logger.exception("Email: бронь хатын құру сәтсіз")
        return False


def booking_mail_new(booking_row):
    """Жаңа өтінім: хат кетсе, рақмет бетінде адресін көрсетеміз."""

    email = booking_row.email

    if booking_mail(booking_row, "new", delay=0):
        session["booking_mail"] = email


@admin_bp.app_template_global("booking_mail_line")
def booking_mail_line(item):
    """Админкаға: соңғы хат туралы бір жол."""

    event, _, rest = (getattr(item, "mail_note", "") or "").partition("|")
    state, _, value = rest.partition("|")

    name = {"new": "Заявка получена", "confirmed": "Бронь подтверждена",
            "cancelled": "Бронь отменена"}.get(event)

    if not name:
        return ""

    if state != "ok":
        return "«{}» не ушло: {}".format(name, value)

    try:
        when = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ") + timedelta(hours=5)
        return "«{}», {}".format(name, when.strftime("%d.%m.%Y %H:%M"))
    except ValueError:
        return "«{}»".format(name)


# =========================================================
# БРОНДАУДЫ ТЕКСЕРУ ЖӘНЕ БАС ТАРТУ
# =========================================================

@site_bp.route("/booking/status", methods=["GET", "POST"])
def booking_lookup():
    """Нөмірді енгізу беті."""

    language = session.get("language", DEFAULT_LANGUAGE)

    if language not in LANGUAGE_CODES:
        language = DEFAULT_LANGUAGE

    tr = Tr(language)

    if request.method == "POST":

        value = (request.form.get("code") or "").strip()
        found = find_booking_by_code(value)

        if found:
            return redirect(
                url_for("site.booking_status", code=booking_code(found))
            )

        flash(tr.bs_not_found, "error")

    return render_template(
        "booking_status.html",
        item=None,
        is_new=False,
    )


# =========================================================
# ТУРҒА ДАЙЫНДЫҚ
# =========================================================

def days_word(count, language):
    """
    Орысша «1 день / 2 дня / 5 дней». Басқа тілдерде бір түрі жетеді.
    """
    words = Tr(language)

    number = abs(int(count or 0))

    if language == "ru":
        if number % 10 == 1 and number % 100 != 11:
            return words.cd_word_1
        if number % 10 in (2, 3, 4) and number % 100 not in (12, 13, 14):
            return words.cd_word_2
        return words.cd_word_5

    if number == 1:
        return words.cd_word_1

    return words.cd_word_2


def prep_list(booking, language):
    """
    Турға дайындық тізімі.

    Баптауларда өз тізімі жазылған болса — сол көрсетіледі.
    Әйтпесе әр тілдегі дайын тізім алынады, ал тур бір күннен
    ұзақ болса, оған түнеуге қатысты қосымша жолдар қосылады.
    """
    custom = (settings().get("prep_notes", "") or "").strip()

    if custom:
        return [line.strip() for line in custom.splitlines() if line.strip()]

    words = Tr(language)

    items = [
        line.strip()
        for line in str(words.prep_items or "").splitlines()
        if line.strip()
    ]

    # Турдың ұзақтығын атауы бойынша табамыз
    days = 0

    title = (getattr(booking, "tour", "") or "").strip()

    if title:
        found = Tour.query.filter_by(title=title).first()

        if found is not None:
            days = duration_days(found.duration)

    if days > 1:
        items += [
            line.strip()
            for line in str(words.prep_items_long or "").splitlines()
            if line.strip()
        ]

    return items


@site_bp.get("/booking/<code>")
def booking_status(code):
    """Брондаудың беті: нөмірі, мәліметі және бас тарту түймесі."""

    # Хаттан келді: клиенттің тілін қоямыз
    if request.args.get("lang") in LANGUAGE_CODES:
        session["language"] = request.args["lang"]
        session.permanent = True

        return redirect(url_for("site.booking_status", code=code))

    item = find_booking_by_code(code)

    if item is None:
        language = session.get("language", DEFAULT_LANGUAGE)

        if language not in LANGUAGE_CODES:
            language = DEFAULT_LANGUAGE

        flash(Tr(language).bs_not_found, "error")

        return redirect(url_for("site.booking_lookup"))

    language = session.get("language", DEFAULT_LANGUAGE)

    if language not in LANGUAGE_CODES:
        language = DEFAULT_LANGUAGE

    is_cancelled = (item.status or "") == "Отменена"

    # Турға қанша күн қалды
    days_left = None

    if item.tour_date and not is_cancelled:
        days_left = (item.tour_date - date.today()).days

    return render_template(
        "booking_status.html",
        item=item,
        code=booking_code(item),
        is_new=request.args.get("new") == "1",
        mail_to=session.pop("booking_mail", ""),
        status_key=CLIENT_STATUS_KEYS.get(item.status or "Новая", "bs_new"),
        is_cancelled=is_cancelled,
        days_left=days_left,
        days_word=days_word(days_left or 0, language),
        prep=prep_list(item, language) if not is_cancelled else [],
    )


@site_bp.post("/booking/<code>/cancel")
def booking_cancel(code):
    """Клиент брондаудан өзі бас тартады."""

    item = find_booking_by_code(code)

    if item is None:
        return redirect(url_for("site.booking_lookup"))

    if (item.status or "") != "Отменена":

        item.status = "Отменена"

        reason = (request.form.get("reason") or "").strip()[:300]

        if hasattr(item, "cancelled_at"):
            item.cancelled_at = datetime.utcnow()

        if hasattr(item, "cancelled_by"):
            item.cancelled_by = "client"

        if hasattr(item, "cancel_reason"):
            item.cancel_reason = reason

        db.session.commit()

        booking_mail(item, "cancelled", delay=0)

        # Бізге Telegram-ға хабар
        if telegram_notify is not None:
            try:
                text, buttons = telegram_notify.cancel_message(
                    item,
                    reason=reason,
                    admin_url=url_for("admin.bookings", _external=True),
                )
                telegram_notify.notify(text, buttons, topic="booking")
            except Exception:
                current_app.logger.exception("Telegram: бас тарту хабары сәтсіз")

    return redirect(
        url_for("site.booking_status", code=booking_code(item))
    )


# =========================================================
# САЙТТАҒЫ ЧАТ
# =========================================================
# WhatsApp-ы жоқ клиент те жаза алуы керек. Тіркелудің қажеті жоқ:
# әр келушіге браузерінде сақталатын құпия код беріледі.
#
# Жаңа хабар келгенде Telegram-ға хабарлама жүреді — менеджер
# админканы ашып отырмаса да біледі.

CHAT_MESSAGE_LIMIT = 2000        # бір хабардың ең көп таңбасы

# ---------------------------------------------------------
# АВТОМАТТЫ СҰРАҚТАР
# ---------------------------------------------------------
# Клиент чатты ашқанда бот өзі сұрайды: қандай тур, қашан,
# неше адам, байланысы. Жауаптар жиналып, менеджерге дайын
# қорытынды болып көрінеді.
#
# Сұрақтың мәтіні аудармаларда (cq_*) тұр, сондықтан клиент
# өз тілінде көреді.

CHAT_FLOW = [
    {
        "key": "name",
        "label": "Имя",
        "q": "cq_name",
        "options": [],
    },
    {
        "key": "tour",
        "label": "Тур",
        "q": "cq_tour",
        "options": ["cq_tour_1", "cq_tour_2", "cq_tour_3", "cq_unsure"],
    },
    {
        "key": "date",
        "label": "Когда",
        "q": "cq_date",
        "options": ["cq_date_1", "cq_date_2", "cq_date_3", "cq_unsure"],
    },
    {
        "key": "guests",
        "label": "人 / человек",
        "q": "cq_guests",
        "options": ["cq_guests_1", "cq_guests_2", "cq_guests_3", "cq_guests_4"],
    },
    {
        "key": "contact",
        "label": "Контакт",
        "q": "cq_contact",
        "options": ["cq_later"],
    },
    # Пошта бапталмаған болса немесе email белгілі болса — сұралмайды
    # (_chat_skip_email). Әрқашан СОҢҒЫ қадам болып тұрсын.
    {
        "key": "email",
        "label": "Email",
        "q": "cq_email",
        "options": ["cq_later"],
    },
]

# Менеджерге орысша көрінеді
CHAT_FLOW_LABELS = {
    "name": "Имя",
    "tour": "Тур",
    "date": "Когда",
    "guests": "Человек",
    "contact": "Контакт",
    "email": "Email",
}
CHAT_FLOOD_SECONDS = 2           # хабарлар арасындағы ең аз уақыт
CHAT_MAX_PER_HOUR = 60           # бір әңгімеден сағатына


def _db_rollback():
    """
    Postgres-те сәтсіз сұрау бүкіл транзакцияны бұзады: одан кейінгі
    әрбір сұрау "current transaction is aborted" деп құлайды.
    Сондықтан қатені ұстаған әр жерде транзакцияны тазалаймыз.
    """
    try:
        db.session.rollback()
    except Exception:
        pass


def _chat_ready():
    return ChatThread is not None and ChatMessage is not None


def _chat_token():
    """Жаңа құпия код."""
    import secrets
    return secrets.token_urlsafe(24)[:32]


def _chat_find(token):
    clean = re.sub(r"[^A-Za-z0-9_\-]", "", str(token or ""))[:40]

    if not clean or not _chat_ready():
        return None

    return ChatThread.query.filter_by(token=clean).first()


def chat_question(index, language):
    """Нөмірі бойынша сұрақты клиенттің тілінде құрайды."""

    if index is None or index < 0 or index >= len(CHAT_FLOW):
        return None

    step = CHAT_FLOW[index]
    words = Tr(language)

    return {
        "step": index,
        "key": step["key"],
        "text": words[step["q"]],
        "options": [words[code] for code in step.get("options", [])],
    }


def chat_answers(thread):
    """Жиналған жауаптар: {"tour": "1 күндік", ...}"""
    import json

    try:
        data = json.loads(thread.answers or "{}")
    except (ValueError, TypeError):
        return {}

    return data if isinstance(data, dict) else {}


def chat_answer_rows(thread):
    """Админкаға: ретімен, орысша атауымен."""
    data = chat_answers(thread)

    rows = []

    for step in CHAT_FLOW:
        value = data.get(step["key"])

        if value:
            rows.append({
                "label": CHAT_FLOW_LABELS.get(step["key"], step["key"]),
                "value": value,
            })

    return rows


def _chat_skip_email(thread):
    """Email сұрағын қоюдың қажеті жоқ болса — өткізіп жібереміз."""

    index = int(thread.step or 0)

    if index >= len(CHAT_FLOW) or CHAT_FLOW[index]["key"] != "email":
        return

    if thread.email or email_notify is None or not email_notify.is_enabled():
        thread.step = index + 1


def chat_save_answer(thread, text):
    """
    Клиенттің жауабын жазып, келесі сұраққа көшеді.
    Сұрақтар бітсе — None қайтарады.
    """
    import json

    index = int(thread.step or 0)

    if index >= len(CHAT_FLOW):
        thread.bot_done = True
        return None

    step = CHAT_FLOW[index]

    data = chat_answers(thread)
    data[step["key"]] = str(text or "")[:200]

    thread.answers = json.dumps(data, ensure_ascii=False)

    # Аты жеке бағанада да тұрсын — тізімде сол көрінеді
    if step["key"] == "name":
        clean = str(text or "").strip()[:120]

        if clean:
            thread.name = clean

    # Байланыс жеке бағанада да тұрсын — WhatsApp түймесі сол жерден
    if step["key"] == "contact" and not (thread.contact or "").strip():
        clean = str(text or "").strip()[:160]

        # "Кейін айтамын" дегенді байланыс деп жазбаймыз
        if any(ch.isdigit() for ch in clean) or "@" in clean:
            thread.contact = clean

    thread.step = index + 1

    _chat_skip_email(thread)

    if thread.step >= len(CHAT_FLOW):
        thread.bot_done = True
        return None

    return chat_question(thread.step, thread.language or DEFAULT_LANGUAGE)


def chat_options(thread):
    """Қазіргі қадамның дайын жауаптары (түймелер)."""

    if thread is None or thread.bot_done:
        return []

    question = chat_question(
        int(thread.step or 0),
        thread.language or DEFAULT_LANGUAGE,
    )

    return question["options"] if question else []


def _chat_tell_manager(thread, text, summary=False):
    """Telegram-ға хабарлау. Сұрақтар бітсе — жиналғанның бәрімен."""

    if telegram_notify is None:
        return

    body = text

    if summary:
        rows = chat_answer_rows(thread)

        if rows:
            body = "\n".join(
                "{}: {}".format(row["label"], row["value"]) for row in rows
            )

    try:
        message, buttons = telegram_notify.chat_message(
            thread,
            body,
            admin_url=url_for("admin.chat", id=thread.id, _external=True),
        )
        telegram_notify.notify(message, buttons, topic="chat")
    except Exception:
        current_app.logger.exception("Telegram: чат хабары сәтсіз")


def chat_bot_say(thread, text):
    """Боттың хабарын сақтайды."""

    message = ChatMessage(
        thread_id=thread.id,
        sender="bot",
        text=text,
        created_at=datetime.utcnow(),
    )

    db.session.add(message)
    db.session.flush()

    return message


def _chat_json(message):
    # Уақыт UTC-пен беріледі, браузер оны өз белдеуіне айналдырады —
    # әйтпесе клиент 5 сағат бұрынғы уақытты көреді.
    stamp = message.created_at

    return {
        "id": message.id,
        "sender": message.sender or "client",
        "text": message.text or "",
        "iso": stamp.strftime("%Y-%m-%dT%H:%M:%SZ") if stamp else "",
        "time": stamp.strftime("%H:%M") if stamp else "",
        "date": stamp.strftime("%d.%m.%Y") if stamp else "",
    }


@site_bp.post("/chat/start")
def chat_start():
    """Бірінші хабар: әңгіме ашылады."""

    if not _chat_ready():
        return jsonify({"ok": False, "error": "off"}), 503

    text = (request.form.get("text") or "").strip()[:CHAT_MESSAGE_LIMIT]

    if not text:
        return jsonify({"ok": False, "error": "empty"}), 400

    # Боттарға арналған жасырын өріс
    if request.form.get("website"):
        return jsonify({"ok": True, "token": _chat_token(), "messages": []})

    language = session.get("language", DEFAULT_LANGUAGE)

    if language not in LANGUAGE_CODES:
        language = DEFAULT_LANGUAGE

    token = (request.form.get("token") or "").strip()
    thread = _chat_find(token)

    if thread is None:
        thread = ChatThread(
            token=_chat_token(),
            name=(request.form.get("name") or "").strip()[:120],
            contact=(request.form.get("contact") or "").strip()[:160],
            language=language,
            page=(request.form.get("page") or "").strip()[:300],
        )
        db.session.add(thread)
        db.session.flush()
    else:
        # Аты кейін жазылса — жаңартамыз
        name = (request.form.get("name") or "").strip()[:120]
        contact = (request.form.get("contact") or "").strip()[:160]

        if name:
            thread.name = name
        if contact:
            thread.contact = contact

    now = datetime.utcnow()

    # Тым жиі жазудан қорғау
    last = (
        ChatMessage.query
        .filter_by(thread_id=thread.id, sender="client")
        .order_by(ChatMessage.id.desc())
        .first()
    )

    if last and last.created_at:
        if (now - last.created_at).total_seconds() < CHAT_FLOOD_SECONDS:
            return jsonify({"ok": False, "error": "slow"}), 429

    hour_ago = now - timedelta(hours=1)

    recent = (
        ChatMessage.query
        .filter(
            ChatMessage.thread_id == thread.id,
            ChatMessage.sender == "client",
            ChatMessage.created_at >= hour_ago,
        )
        .count()
    )

    if recent >= CHAT_MAX_PER_HOUR:
        return jsonify({"ok": False, "error": "limit"}), 429

    message = ChatMessage(
        thread_id=thread.id,
        sender="client",
        text=text,
        created_at=now,
    )

    db.session.add(message)
    db.session.flush()

    thread.last_at = now
    thread.closed = False

    # Клиент email-ін кез келген хабарда жазса да, танып аламыз
    if email_notify is not None:
        found = email_notify.find_email(text)

        if found:
            thread.email = found

    replies = [message]

    words = Tr(thread.language or language)

    # -------------------------------------------------
    # АВТОМАТТЫ КӨМЕКШІ
    # -------------------------------------------------
    # Сұрақтар біткенше бот жауап береді. Менеджер араласқан
    # болса (bot_done), бот үндемейді.

    if not thread.bot_done:

        was_name = int(thread.step or 0) == 0

        question = chat_save_answer(thread, text)

        if question is not None:
            greeting = ""

            # Атын айтқан бойда амандасамыз
            if was_name and (thread.name or "").strip():
                greeting = "{}, {}! ".format(
                    words.cq_nice, thread.name.strip()
                ).replace("  ", " ")

            replies.append(
                chat_bot_say(thread, greeting + question["text"])
            )
        else:
            # Сұрақтар бітті — енді менеджерге
            replies.append(chat_bot_say(thread, words.cq_done))

            thread.unread = (thread.unread or 0) + 1

            _chat_tell_manager(thread, text, summary=True)
    else:
        thread.unread = (thread.unread or 0) + 1
        _chat_tell_manager(thread, text)

    db.session.commit()

    return jsonify({
        "ok": True,
        "token": thread.token,
        "messages": [_chat_json(row) for row in replies],
        "options": chat_options(thread),
    })


@site_bp.get("/chat/poll")
def chat_poll():
    """Жаңа жауаптарды тексеру."""

    if not _chat_ready():
        return jsonify({"ok": False, "messages": []})

    thread = _chat_find(request.args.get("token"))

    if thread is None:
        return jsonify({"ok": True, "messages": [], "unread": 0})

    try:
        after = int(request.args.get("after") or 0)
    except (TypeError, ValueError):
        after = 0

    rows = (
        ChatMessage.query
        .filter(ChatMessage.thread_id == thread.id, ChatMessage.id > after)
        .order_by(ChatMessage.id)
        .limit(80)
        .all()
    )

    # Терезе ашық тұрса, жауаптарды оқылды деп белгілейміз
    if request.args.get("open") == "1" and (thread.unread_client or 0):
        thread.unread_client = 0
        db.session.commit()

    return jsonify({
        "ok": True,
        "messages": [_chat_json(row) for row in rows],
        "options": chat_options(thread),
        "unread": thread.unread_client or 0,
    })


@site_bp.get("/chat/history")
def chat_history():
    """Бетті қайта ашқанда — бұрынғы хабарлар."""

    if not _chat_ready():
        return jsonify({"ok": False, "messages": []})

    thread = _chat_find(request.args.get("token"))

    if thread is None:
        return jsonify({"ok": True, "messages": [], "unread": 0})

    rows = (
        ChatMessage.query
        .filter_by(thread_id=thread.id)
        .order_by(ChatMessage.id.desc())
        .limit(50)
        .all()
    )

    rows.reverse()

    return jsonify({
        "ok": True,
        "name": thread.name or "",
        "messages": [_chat_json(row) for row in rows],
        "options": chat_options(thread),
        "unread": thread.unread_client or 0,
    })

# =========================================================
# ADMIN LOGIN
# =========================================================

def _read_env_file():
    """
    .env файлын өзіміз оқимыз — python-dotenv қажет емес.
    Жобаның түбірінде де, app/ ішінде де іздейді.
    """
    values = {}

    here = os.path.dirname(os.path.abspath(__file__))

    candidates = [
        os.path.join(os.getcwd(), ".env"),
        os.path.join(os.path.dirname(here), ".env"),
        os.path.join(here, ".env"),
    ]

    for path in candidates:
        if not os.path.isfile(path):
            continue

        try:
            with open(path, encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()

                    if not line or line.startswith("#") or "=" not in line:
                        continue

                    key, _, value = line.partition("=")
                    key = key.strip()
                    value = value.strip().strip('"').strip("'")

                    if key and key not in values:
                        values[key] = value
        except OSError:
            continue

        break

    return values


def admin_credentials():
    """
    Логин мен пароль — басымдық реті:
      1) жүйенің айнымалысы (os.environ)
      2) .env файлы
      3) app.config
      4) әдепкі: admin / admin123
    """
    env_file = _read_env_file()

    def pick(key, default):
        return (
            (os.environ.get(key) or "").strip()
            or env_file.get(key, "").strip()
            or str(current_app.config.get(key) or "").strip()
            or default
        )

    return pick("ADMIN_USERNAME", "admin"), pick("ADMIN_PASSWORD", "admin123")


@admin_bp.route("/login", methods=["GET", "POST"])
def login():

    if session.get("admin_logged_in"):
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        admin_username, admin_password = admin_credentials()

        # Салыстыру уақыт бойынша бірдей — пароль ұзындығы білінбейді
        import hmac

        ok = (
            hmac.compare_digest(username, admin_username)
            and hmac.compare_digest(password, admin_password)
        )

        if ok:
            session.clear()
            session["admin_logged_in"] = True
            session.permanent = True

            flash("Добро пожаловать в панель управления.", "success")

            return redirect(url_for("admin.dashboard"))

        flash("Неверный логин или пароль.", "error")

    # Әдепкі пароль әлі тұр ма — ескерту көрсетеміз
    using_default = admin_credentials()[1] == "admin123"

    return render_template(
        "admin/login.html",
        using_default=using_default,
    )


# =========================================================
# ADMIN LOGOUT
# =========================================================

@admin_bp.get("/logout")
@login_required
def logout():

    session.pop(
        "admin_logged_in",
        None
    )

    return redirect(
        url_for("admin.login")
    )


# =========================================================
# ADMIN: ОРТАҚ КӨМЕКШІЛЕР
# =========================================================

# Сол жақ мәзір. Бет әлі жасалмаған болса, сілтеме автоматты
# жасырылады — сондықтан тізімге алдын ала жазып қоюға болады.
ADMIN_MENU = [
    ("admin.dashboard", "Главная",  "grid"),
    ("admin.bookings",  "Заявки",  "inbox"),
    ("admin.chat",      "Чат",     "chat"),
    ("admin.tours_page", "Туры", "map"),
    ("admin.routes_page", "Маршруты", "route"),
    ("admin.departures_page", "Групповые выезды", "route"),
    ("admin.gallery_page", "Галерея", "image"),
    ("admin.reviews",   "Отзывы",   "star"),
    ("admin.settings_page", "Настройки", "gear"),
]


@admin_bp.app_context_processor
def inject_admin_menu():
    """Мәзірді барлық админ бетіне береді."""
    items = []

    for endpoint, label, icon in ADMIN_MENU:
        if endpoint in current_app.view_functions:
            items.append({
                "endpoint": endpoint,
                "label": label,
                "icon": icon,
            })

    # Бұл процессор сайт беттеріне де тиеді. Әр бетте базаға
    # бармас үшін есепті тек админкада ғана санаймыз.
    if not str(request.endpoint or "").startswith("admin."):
        return {"admin_menu": items, "chat_unread": 0}

    return {
        "admin_menu": items,
        "chat_unread": chat_unread_total(),
    }


def money_kzt(value):
    try:
        return "{:,.0f}".format(float(value or 0)).replace(",", " ")
    except (TypeError, ValueError):
        return "0"


BOOKING_STATUSES = ["Новая", "В работе", "Подтверждена", "Отменена"]


# =========================================================
# ADMIN DASHBOARD
# =========================================================

@admin_bp.get("/")
@login_required
def dashboard():

    from datetime import date, timedelta

    bookings = (
        Booking.query
        .order_by(Booking.created_at.desc())
        .all()
    )

    tours = Tour.query.order_by(Tour.sort_order, Tour.id).all()
    reviews = Review.query.order_by(Review.created_at.desc()).all()
    routes = TourRoute.query.all()

    today = date.today()
    month_start = today.replace(day=1)

    def created_date(item):
        value = getattr(item, "created_at", None)
        return value.date() if value else None

    new_count = len([b for b in bookings if (b.status or "") == "Новая"])

    month_bookings = [
        b for b in bookings
        if created_date(b) and created_date(b) >= month_start
        # бас тартылған өтінім ай сомасына кірмейді
        and (b.status or "") != "Отменена"
    ]

    month_total = sum(int(getattr(b, "total_price", 0) or 0) for b in month_bookings)

    week_start = today - timedelta(days=6)
    week_count = len([
        b for b in bookings
        if created_date(b) and created_date(b) >= week_start
    ])

    # Алдағы сапарлар — күні әлі өтпегендер
    upcoming = [
        b for b in bookings
        if b.tour_date and b.tour_date >= today
           and (b.status or "") != "Отменена"
    ]
    upcoming.sort(key=lambda b: b.tour_date)

    stats = {
        "new": new_count,
        "week": week_count,
        "month_total": money_kzt(month_total),
        "month_count": len(month_bookings),
        "tours": len([t for t in tours if t.active]),
        "routes": len(routes),
        "reviews": len(reviews),
        "upcoming": len(upcoming),
    }

    return render_template(
        "admin/dashboard.html",
        stats=stats,
        latest=bookings[:6],
        upcoming=upcoming[:5],
        tours=tours,
        money=money_kzt,
    )


# =========================================================
# ADMIN: ӨТІНІМДЕР
# =========================================================

@admin_bp.get("/bookings")
@login_required
def bookings():

    from datetime import date

    status = (request.args.get("status") or "").strip()
    query = (request.args.get("q") or "").strip()

    every = (
        Booking.query
        .order_by(Booking.created_at.desc())
        .all()
    )

    # Аралық сүзгісі: үстіңгі қаржы блогына да, тізімге де әсер етеді.
    # Әдепкісі — "бәрі", сонда бет бұрынғыдай толық көрінеді.
    period, day_from, day_to = _finance_period(default="all")

    finance_data = build_finance(every, period, day_from, day_to)

    all_items = [
        b for b in every
        if _in_range(booking_fin_date(b), day_from, day_to)
    ]

    items = list(all_items)

    if status:
        items = [b for b in items if (b.status or "Новая") == status]

    if query:
        needle = query.lower()

        def matches(b):
            haystack = " ".join([
                str(b.name or ""), str(b.phone or ""),
                str(b.email or ""), str(b.tour or ""),
            ]).lower()
            return needle in haystack

        items = [b for b in items if matches(b)]

    # Әр статустың саны — сүзгі түймелеріне
    counts = {"": len(all_items)}

    for name in BOOKING_STATUSES:
        counts[name] = len([b for b in all_items if (b.status or "Новая") == name])

    total_sum = money_kzt(
        sum(int(getattr(b, "total_price", 0) or 0) for b in items)
    )

    # Қызмет кодтарын оқылатын атауға айналдырамыз
    language = session.get("language", DEFAULT_LANGUAGE)

    services_map = {
        service["code"]: localize(service["name"], language)
        for service in SERVICES
    }

    menu_stats = dict(finance_data["stats"])
    menu_stats["new"] = len([b for b in every if (b.status or "Новая") == "Новая"])

    return render_template(
        "admin/bookings.html",
        items=items,
        # Топтық өтінімдердің шығуы: {өтінім id: {күні, сілтемесі}}
        group_info=bookings_group_data(items),
        seats_of=booking_seats,
        counts=counts,
        statuses=BOOKING_STATUSES,
        current_status=status,
        query=query,
        total_sum=total_sum,
        money=money_kzt,
        code=booking_code,
        services_map=services_map,
        today=date.today(),
        stats=menu_stats,
        status_rows=finance_data["status_rows"],
        previous=finance_data["previous"],
        rate=finance_data["rate"],
        rate_text=finance_data["rate_text"],
        period=finance_data["period"],
        period_label=finance_data["period_label"],
        day_from=day_from,
        day_to=day_to,
    )


# =========================================================
# ADMIN: ЧАТ
# =========================================================

def chat_unread_total():
    """Мәзірдегі белгіше үшін: оқылмаған хабары бар әңгіме саны."""
    if not _chat_ready():
        return 0

    try:
        return ChatThread.query.filter(ChatThread.unread > 0).count()

    except Exception:
        # Кесте әлі жасалмаған болуы мүмкін
        _db_rollback()
        return 0


@admin_bp.get("/chat")
@admin_bp.get("/chat/<int:id>")
@login_required
def chat(id=None):

    if not _chat_ready():
        return render_template(
            "admin/chat.html",
            threads=[],
            current=None,
            messages=[],
            unread_total=0,
            stats={"new": 0, "chat": 0},
            ready=False,
        )

    show_closed = request.args.get("closed") == "1"

    query = ChatThread.query

    if not show_closed:
        query = query.filter(ChatThread.closed.is_(False))

    threads = query.order_by(ChatThread.last_at.desc()).limit(80).all()

    # Тізімге соңғы хабардың қысқа мәтіні керек
    cards = []

    for item in threads:
        last = (
            ChatMessage.query
            .filter_by(thread_id=item.id)
            .order_by(ChatMessage.id.desc())
            .first()
        )

        cards.append({
            "t": item,
            "preview": (last.text or "")[:70] if last else "",
            "from_admin": bool(last and last.sender == "admin"),
        })

    current = None
    messages = []
    answers = []

    if id is not None:
        current = db.session.get(ChatThread, id)

    if current is None and cards:
        current = cards[0]["t"]

    if current is not None:
        messages = (
            ChatMessage.query
            .filter_by(thread_id=current.id)
            .order_by(ChatMessage.id)
            .all()
        )

        # Ашқан бойда оқылды деп белгілейміз
        if current.unread:
            current.unread = 0
            db.session.commit()

        answers = chat_answer_rows(current)

    return render_template(
        "admin/chat.html",
        threads=cards,
        current=current,
        messages=messages,
        answers=answers,
        show_closed=show_closed,
        mail_ready=bool(email_notify and email_notify.is_enabled()),
        unread_total=chat_unread_total(),
        stats={
            "new": Booking.query.filter_by(status="Новая").count(),
            "chat": chat_unread_total(),
        },
        ready=True,
    )


@admin_bp.post("/chat/<int:id>/send")
@login_required
def chat_reply(id):
    """Менеджердің жауабы."""

    if not _chat_ready():
        return redirect(url_for("admin.chat"))

    thread = db.get_or_404(ChatThread, id)

    text = (request.form.get("text") or "").strip()[:CHAT_MESSAGE_LIMIT]

    message = None

    if text:
        now = datetime.utcnow()

        message = ChatMessage(
            thread_id=thread.id,
            sender="admin",
            text=text,
            created_at=now,
        )

        db.session.add(message)

        thread.last_at = now
        thread.unread = 0
        thread.unread_client = (thread.unread_client or 0) + 1
        thread.closed = False

        # Менеджер араласты — бот енді сұрақ қоймайды
        thread.bot_done = True

        db.session.commit()

        # Клиент сайтта болмаса, жауап поштасына барады (1 минуттан соң)
        if email_notify is not None and thread.email:
            language = thread.language if thread.language in LANGUAGE_CODES \
                else DEFAULT_LANGUAGE

            email_notify.notify_client(
                current_app._get_current_object(),
                thread.id,
                message.id,
                "{}{}#chat={}".format(
                    site_base(),
                    url_for("site.index", language=language),
                    thread.token,
                ),
            )

    # Бет JavaScript арқылы жіберсе — жауапты JSON-мен қайтарамыз.
    # Сонда бет қайта жүктелмейді: хабар орнында шығады, курсор қалады.
    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify({
            "ok": True,
            "message": _chat_json(message) if message is not None else None,
        })

    return redirect(url_for("admin.chat", id=thread.id))


@admin_bp.get("/chat/<int:id>/messages")
@login_required
def chat_messages(id):
    """Админка беті жаңа хабарды өзі тексереді (JSON)."""

    if not _chat_ready():
        return jsonify({"ok": False, "messages": []})

    thread = db.session.get(ChatThread, id)

    if thread is None:
        return jsonify({"ok": False, "messages": []})

    try:
        after = int(request.args.get("after") or 0)
    except (TypeError, ValueError):
        after = 0

    rows = (
        ChatMessage.query
        .filter(ChatMessage.thread_id == thread.id, ChatMessage.id > after)
        .order_by(ChatMessage.id)
        .limit(80)
        .all()
    )

    if rows and thread.unread:
        thread.unread = 0
        db.session.commit()

    return jsonify({
        "ok": True,
        "messages": [_chat_json(row) for row in rows],
        "unread_total": chat_unread_total(),
        "email": thread.email or "",
        "email_note": thread.email_note or "",
    })


@admin_bp.post("/chat/<int:id>/close")
@login_required
def chat_close(id):
    """Әңгімені мұрағатқа жіберу."""

    if not _chat_ready():
        return redirect(url_for("admin.chat"))

    thread = db.get_or_404(ChatThread, id)

    thread.closed = not bool(thread.closed)
    thread.unread = 0

    db.session.commit()

    flash(
        "Диалог закрыт." if thread.closed else "Диалог снова активен.",
        "success",
    )

    return redirect(url_for("admin.chat"))


@admin_bp.post("/chat/<int:id>/delete")
@login_required
def chat_delete(id):

    if not _chat_ready():
        return redirect(url_for("admin.chat"))

    thread = db.get_or_404(ChatThread, id)

    db.session.delete(thread)
    db.session.commit()

    flash("Диалог удалён.", "success")

    return redirect(url_for("admin.chat"))

@admin_bp.post("/bookings/<int:id>/status")
@login_required
def booking_status(id):
    """Кестедегі тізімнен статусты ауыстыру."""
    item = db.get_or_404(Booking, id)

    value = (request.form.get("status") or "").strip()

    if value in BOOKING_STATUSES:
        changed = (item.status or "Новая") != value

        item.status = value
        db.session.commit()

        # Клиентке хат: 1 минуттан соң, статус сол күйі тұрса
        if changed and value in MAIL_EVENTS:
            booking_mail(item, MAIL_EVENTS[value])

    return redirect(request.referrer or url_for("admin.bookings"))


@admin_bp.post("/bookings/<int:id>/note")
@login_required
def booking_note(id):
    """Менеджердің жеке жазбасы — клиентке көрінбейді."""
    item = db.get_or_404(Booking, id)

    if hasattr(item, "admin_note"):
        item.admin_note = (request.form.get("admin_note") or "").strip()
        db.session.commit()
        flash("Заметка сохранена.", "success")

    return redirect(request.referrer or url_for("admin.bookings"))


@admin_bp.post("/bookings/<int:id>/delete")
@login_required
def delete_booking(id):
    item = db.get_or_404(Booking, id)

    db.session.delete(item)
    db.session.commit()

    flash("Заявка удалена.", "success")

    return redirect(url_for("admin.bookings"))


# =========================================================
# ADMIN: СУРЕТ ЖҮКТЕУ
# =========================================================
# Файлды static/<folder>/ ішіне сақтайды да, жолын қайтарады.
# Мысалы: "routes/day2-01.jpg"

# .heic / .heif — iPhone-ның әдепкі форматы. Онсыз телефоннан
# сурет жүктеу мүлдем мүмкін емес: "тип файла не поддерживается"
# деп қайтарып тастайды.
UPLOAD_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".heif"}

# Видео файлдары — тек баптаулар бетінде
VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov"}

# Жаңа телефондардың суреті 10–20 МБ болуы мүмкін.
# (Браузерде алдын ала кішірейтеміз, бұл — қор жинақ.)
MAX_UPLOAD_BYTES = 20 * 1024 * 1024       # 20 МБ


def _safe_name(name):
    """Файл атын қауіпсіз түрге келтіреді: тек әріп, сан, сызықша."""
    name = os.path.basename(str(name or "")).strip().lower()
    name = re.sub(r"[^a-z0-9._-]+", "-", name)
    return name.strip("-._") or "file"


# ---------------------------------------------------------
# CLOUDINARY
# ---------------------------------------------------------
# .env немесе Render-де CLOUDINARY_URL болса — файлдар бұлтқа
# жүктеледі және ешқашан жоғалмайды. Болмаса — бұрынғыдай static/.

def _cloudinary():
    """Бапталған cloudinary модулін қайтарады, болмаса None."""
    url = (os.environ.get("CLOUDINARY_URL") or "").strip()

    if not url.startswith("cloudinary://"):
        return None

    try:
        import cloudinary
        import cloudinary.uploader
    except ImportError:
        current_app.logger.warning("cloudinary кітапханасы орнатылмаған")
        return None

    # cloudinary://API_KEY:API_SECRET@CLOUD_NAME — өзіміз бөлшектейміз
    try:
        creds, cloud_name = url[len("cloudinary://"):].rsplit("@", 1)
        api_key, api_secret = creds.split(":", 1)
    except ValueError:
        current_app.logger.warning("CLOUDINARY_URL пішімі қате")
        return None

    # .env ішінде үлгі қалып қойған жағдай:
    #   CLOUDINARY_URL=cloudinary://<your_api_key>:<your_api_secret>@<cloud_name>
    # Мұны бұлт бапталған деп санауға болмайды — әйтпесе әр жүктеу
    # "Invalid api_key <your_api_key>" деген түсініксіз қатемен құлайды.
    # Ондайда бұлтты өшірулі деп санап, файлды static/ ішіне сақтаймыз:
    # сурет бәрібір жүктеледі, сайт жұмыс істей береді.
    for part in (api_key, api_secret, cloud_name):
        clean = part.strip()

        if not clean or "<" in clean or ">" in clean:
            current_app.logger.warning(
                "CLOUDINARY_URL толтырылмаған: .env ішінде үлгі тұр"
            )
            return None

    if api_key.strip().lower().startswith("your")           \
            or cloud_name.strip().lower().startswith("your"):
        current_app.logger.warning(
            "CLOUDINARY_URL толтырылмаған: .env ішінде үлгі тұр"
        )
        return None

    cloudinary.config(
        cloud_name=cloud_name.strip(),
        api_key=api_key.strip(),
        api_secret=api_secret.strip(),
        secure=True,
    )

    return cloudinary


def cloud_enabled():
    return _cloudinary() is not None


def _cloud_upload(file_storage, folder, is_video):
    """
    Файлды Cloudinary-ге жүктейді.
    Қайтарады: (сілтеме, public_id) немесе ("", "") қате болса.
    """
    cloud = _cloudinary()
    if cloud is None:
        return "", ""

    try:
        result = cloud.uploader.upload(
            file_storage.stream,
            folder="mangystau/" + (folder or "uploads").strip("/"),
            resource_type="video" if is_video else "image",
            use_filename=True,
            unique_filename=True,
            overwrite=False,
        )
    except Exception as error:
        current_app.logger.exception("Cloudinary-ге жүктеу сәтсіз")
        flash("Не удалось загрузить в облако: {}".format(str(error)[:300]), "error")
        return "", ""

    url = result.get("secure_url", "")

    # Суреттерді браузерге қарай өзі сығып, форматын таңдайды:
    # WebP/AVIF, сапасы автоматты — бет әлдеқайда жылдам ашылады
    if url and not is_video and "/upload/" in url:
        url = url.replace("/upload/", "/upload/f_auto,q_auto/", 1)

    return url, result.get("public_id", "")


def cloud_delete(public_id, is_video=False):
    """Cloudinary-ден жояды. Қате болса — үнсіз өтеді."""
    cloud = _cloudinary()

    if cloud is None or not public_id:
        return

    try:
        cloud.uploader.destroy(
            public_id,
            resource_type="video" if is_video else "image",
        )
    except Exception:
        current_app.logger.exception("Cloudinary-ден жою сәтсіз")


LAST_PUBLIC_ID = {"value": ""}


def save_upload(file_storage, folder="uploads", prefix="", allow_video=False):
    """
    Жүктелген файлды сақтайды.

    Қайтарады: "routes/day2-01.jpg" немесе бос жол (файл жоқ/жарамсыз).
    Бір атты файл болса, соңына сан қосылады — ескісі жоғалмайды.
    """
    if not file_storage or not getattr(file_storage, "filename", ""):
        return ""

    name = _safe_name(file_storage.filename)
    base, ext = os.path.splitext(name)

    allowed = set(UPLOAD_EXTENSIONS)

    if allow_video:
        allowed |= VIDEO_EXTENSIONS

    if ext.lower() not in allowed:
        flash("Этот тип файла не поддерживается: {}".format(ext), "error")
        return ""

    # --- Бұлт қосулы болса — сонда жүктейміз ---
    LAST_PUBLIC_ID["value"] = ""

    if cloud_enabled():
        url, public_id = _cloud_upload(
            file_storage,
            folder=folder,
            is_video=ext.lower() in VIDEO_EXTENSIONS,
        )
        LAST_PUBLIC_ID["value"] = public_id
        return url

    if prefix:
        base = "{}-{}".format(_safe_name(prefix), base)

    folder_path = os.path.join(current_app.static_folder, folder)
    os.makedirs(folder_path, exist_ok=True)

    final = base + ext.lower()
    counter = 2

    while os.path.exists(os.path.join(folder_path, final)):
        final = "{}-{}{}".format(base, counter, ext.lower())
        counter += 1

    path = os.path.join(folder_path, final)

    try:
        file_storage.save(path)
    except Exception:
        current_app.logger.exception("Файлды сақтау сәтсіз")
        flash("Не удалось сохранить файл.", "error")
        return ""

    # Тым үлкен файлды қабылдамаймыз
    limit = MAX_UPLOAD_BYTES * 8 if ext.lower() in VIDEO_EXTENSIONS else MAX_UPLOAD_BYTES

    if os.path.getsize(path) > limit:
        os.remove(path)
        flash("Файл слишком большой (не более {} МБ).".format(limit // (1024 * 1024)), "error")
        return ""

    return "{}/{}".format(folder, final)


# =========================================================
# ADMIN: МАРШРУТТАР
# =========================================================

@admin_bp.get("/routes")
@login_required
def routes_page():

    tour_id = (request.args.get("tour") or "").strip()

    tours = Tour.query.order_by(Tour.sort_order, Tour.id).all()

    query = TourRoute.query

    if tour_id.isdigit():
        query = query.filter_by(tour_id=int(tour_id))

    items = query.order_by(
        TourRoute.tour_id,
        TourRoute.day_number,
        TourRoute.sort_order,
    ).all()

    # Тур бойынша топтаймыз
    groups = []

    for tour in tours:
        tour_routes = [r for r in items if r.tour_id == tour.id]

        if tour_routes or not tour_id:
            groups.append({"tour": tour, "routes": tour_routes})

    counts = {t.id: len([r for r in TourRoute.query.all() if r.tour_id == t.id])
              for t in tours}

    return render_template(
        "admin/routes.html",
        groups=groups,
        tours=tours,
        counts=counts,
        current_tour=tour_id,
        total=len(TourRoute.query.all()),
    )


def _route_form_data(item=None):
    """Формадағы мәндерді оқиды."""
    form = request.form

    try:
        day_number = int(form.get("day_number") or 1)
    except ValueError:
        day_number = 1

    try:
        sort_order = int(form.get("sort_order") or 0)
    except ValueError:
        sort_order = 0

    try:
        km = int(re.sub(r"[^\d]", "", form.get("km") or "0") or 0)
    except ValueError:
        km = 0

    return {
        "tour_id": int(form.get("tour_id") or 0),
        "day_number": day_number,
        "sort_order": sort_order,
        "km": km,
        "title": (form.get("title") or "").strip(),
        "description": (form.get("description") or "").strip(),

        # Әр тілдегі нұсқасы
        "title_kz": (form.get("title_kz") or "").strip(),
        "title_ru": (form.get("title_ru") or "").strip(),
        "title_zh": (form.get("title_zh") or "").strip(),
        "title_it": (form.get("title_it") or "").strip(),
        "title_fr": (form.get("title_fr") or "").strip(),
        "title_pl": (form.get("title_pl") or "").strip(),
        "title_ja": (form.get("title_ja") or "").strip(),
        "description_kz": (form.get("description_kz") or "").strip(),
        "description_ru": (form.get("description_ru") or "").strip(),
        "description_zh": (form.get("description_zh") or "").strip(),
        "description_it": (form.get("description_it") or "").strip(),
        "description_fr": (form.get("description_fr") or "").strip(),
        "description_pl": (form.get("description_pl") or "").strip(),
        "description_ja": (form.get("description_ja") or "").strip(),

        "note": (form.get("note") or "").strip(),
        "duration": (form.get("duration") or "").strip(),
        "vehicle": (form.get("vehicle") or "").strip(),
        "group_size": (form.get("group_size") or "").strip(),
        "price": (form.get("price") or "").strip(),
        "active": "active" in form,
    }


@admin_bp.route("/routes/new", methods=["GET", "POST"])
@login_required
def new_route():

    tours = Tour.query.order_by(Tour.sort_order, Tour.id).all()

    if request.method == "POST":
        data = _route_form_data()

        if not data["title"] or not data["tour_id"]:
            flash("Укажите тур и название.", "error")
            return render_template("admin/route_form.html", route=None, tours=tours)

        item = TourRoute(**data)

        # Сурет: жүктелген файл немесе қолмен жазылған жол
        uploaded = save_upload(
            request.files.get("image_file"),
            folder="routes",
            prefix="day{}".format(data["day_number"]),
        )

        item.image = uploaded or (request.form.get("image") or "").strip()

        db.session.add(item)
        db.session.commit()

        flash("Маршрут добавлен.", "success")

        return redirect(url_for("admin.routes_page", tour=data["tour_id"]))

    return render_template("admin/route_form.html", route=None, tours=tours)


@admin_bp.route("/routes/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit_route(id):

    item = db.get_or_404(TourRoute, id)
    tours = Tour.query.order_by(Tour.sort_order, Tour.id).all()

    if request.method == "POST":
        data = _route_form_data(item)

        if not data["title"] or not data["tour_id"]:
            flash("Укажите тур и название.", "error")
            return render_template("admin/route_form.html", route=item, tours=tours)

        for field, value in data.items():
            setattr(item, field, value)

        uploaded = save_upload(
            request.files.get("image_file"),
            folder="routes",
            prefix="day{}".format(data["day_number"]),
        )

        if uploaded:
            item.image = uploaded
        elif "image" in request.form:
            item.image = (request.form.get("image") or "").strip()

        db.session.commit()

        flash("Маршрут обновлён.", "success")

        return redirect(url_for("admin.routes_page", tour=item.tour_id))

    return render_template("admin/route_form.html", route=item, tours=tours)


@admin_bp.post("/routes/<int:id>/delete")
@login_required
def delete_route(id):
    item = db.get_or_404(TourRoute, id)
    tour_id = item.tour_id

    db.session.delete(item)
    db.session.commit()

    flash("Маршрут удалён.", "success")

    return redirect(url_for("admin.routes_page", tour=tour_id))


@admin_bp.post("/routes/<int:id>/move")
@login_required
def move_route(id):
    """Маршруттың ретін жоғары-төмен жылжыту."""
    item = db.get_or_404(TourRoute, id)

    step = -1 if request.form.get("dir") == "up" else 1

    item.sort_order = (item.sort_order or 0) + step
    db.session.commit()

    return redirect(url_for("admin.routes_page", tour=item.tour_id))


# =========================================================
# ADMIN: ГАЛЕРЕЯ (три отдельных блока)
# =========================================================

SLOT_TITLES = {
    1: "Блок 1 — первым в ленте",
    2: "Блок 2 — вторым в ленте",
    3: "Блок 3 — третьим в ленте",
}


@admin_bp.get("/gallery")
@login_required
def gallery_page():

    use_db = gallery_uses_db()

    slots = []

    for n in range(1, GALLERY_SLOTS + 1):
        slots.append({
            "n": n,
            "title": SLOT_TITLES.get(n, "Блок {}".format(n)),
            "images": db_slot_images(n) if use_db else slot_images(n),
        })

    # Бумадағы суреттер — бұлтқа көшіруге болады
    folder_count = sum(len(slot_images(n)) for n in range(1, GALLERY_SLOTS + 1))

    return render_template(
        "admin/gallery.html",
        slots=slots,
        use_db=use_db,
        cloud=cloud_enabled(),
        folder_count=folder_count,
        legacy=[] if use_db else gallery_images(limit=100),
        using_fallback=not use_db and not any(s["images"] for s in slots),
    )


@admin_bp.post("/gallery/<int:slot>/upload")
@login_required
def gallery_upload(slot):
    """Бір блокқа бірден бірнеше сурет."""
    if slot not in range(1, GALLERY_SLOTS + 1):
        abort(404)

    files = [f for f in request.files.getlist("photos") if f and f.filename]

    if not files:
        flash("Выберите хотя бы одно фото.", "error")
        return redirect(url_for("admin.gallery_page"))

    # Бұлт қосулы болса — базаға жазамыз, әйтпесе бұрынғыдай бумаға
    if cloud_enabled() and GalleryImage is not None:
        start = (
            db.session.query(db.func.max(GalleryImage.sort_order))
            .filter_by(slot=slot).scalar() or 0
        )
        saved = 0

        for index, file in enumerate(files, start=1):
            url = save_upload(file, folder="gallery/{}".format(slot))
            if url:
                db.session.add(GalleryImage(
                    slot=slot,
                    url=url,
                    public_id=LAST_PUBLIC_ID["value"],
                    sort_order=start + index,
                ))
                saved += 1

        db.session.commit()
    else:
        import time
        stamp = time.strftime("%Y%m%d%H%M%S")
        saved = 0
        for index, file in enumerate(files, start=1):
            if save_upload(file, folder="gallery/{}".format(slot),
                           prefix="{}-{:02d}".format(stamp, index)):
                saved += 1

    if saved:
        flash("Загружено фото: {} — в блок {}.".format(saved, slot), "success")

    return redirect(url_for("admin.gallery_page") + "#slot-{}".format(slot))


def _gallery_file(slot, name):
    """Бумадағы файлдың қауіпсіз жолы."""
    safe = os.path.basename(name or "")
    if not safe or slot not in range(1, GALLERY_SLOTS + 1):
        return None
    path = os.path.join(_slot_folder(slot), safe)
    return path if os.path.isfile(path) else None


@admin_bp.post("/gallery/<int:slot>/delete")
@login_required
def gallery_delete(slot):
    image_id = request.form.get("id")

    if image_id and GalleryImage is not None:
        row = db.session.get(GalleryImage, int(image_id))
        if row:
            cloud_delete(row.public_id)
            db.session.delete(row)
            db.session.commit()
            flash("Фото удалено.", "success")
    else:
        path = _gallery_file(slot, request.form.get("name"))
        if path:
            os.remove(path)
            flash("Фото удалено.", "success")

    return redirect(url_for("admin.gallery_page") + "#slot-{}".format(slot))


@admin_bp.post("/gallery/<int:id>/caption")
@login_required
def gallery_caption(id):
    """Суретке орын атауын жазу — галереяда суреттің астында көрінеді."""

    if GalleryImage is None or not hasattr(GalleryImage, "caption"):
        abort(404)

    row = db.get_or_404(GalleryImage, id)

    row.caption = (request.form.get("caption") or "").strip()[:160]

    db.session.commit()

    flash("Подпись сохранена.", "success")

    return redirect(
        request.referrer
        or url_for("admin.gallery_page") + "#slot-{}".format(row.slot)
    )


@admin_bp.post("/gallery/<int:slot>/move")
@login_required
def gallery_move(slot):
    try:
        target = int(request.form.get("to") or 0)
    except ValueError:
        target = 0

    if target not in range(1, GALLERY_SLOTS + 1) or target == slot:
        return redirect(url_for("admin.gallery_page"))

    image_id = request.form.get("id")

    if image_id and GalleryImage is not None:
        row = db.session.get(GalleryImage, int(image_id))
        if row:
            row.slot = target
            db.session.commit()
    else:
        path = _gallery_file(slot, request.form.get("name"))
        if path:
            folder = _slot_folder(target)
            os.makedirs(folder, exist_ok=True)
            os.replace(path, os.path.join(folder, os.path.basename(path)))

    flash("Фото перенесено в блок {}.".format(target), "success")
    return redirect(url_for("admin.gallery_page") + "#slot-{}".format(target))


@admin_bp.post("/gallery/to-cloud")
@login_required
def gallery_to_cloud():
    """
    static/gallery/1, /2, /3 бумаларындағы суреттерді Cloudinary-ге
    көшіреді және базаға жазады. Бір рет басу жеткілікті.
    """
    if not cloud_enabled() or GalleryImage is None:
        flash("Облако не настроено: добавьте CLOUDINARY_URL.", "error")
        return redirect(url_for("admin.gallery_page"))

    cloud = _cloudinary()
    moved = 0
    errors = []
    found = 0

    for n in range(1, GALLERY_SLOTS + 1):
        for index, img in enumerate(slot_images(n), start=1):
            found += 1
            path = os.path.join(_slot_folder(n), img["name"])
            try:
                result = cloud.uploader.upload(
                    path,
                    folder="mangystau/gallery/{}".format(n),
                    resource_type="image",
                    use_filename=True,
                    unique_filename=True,
                )
            except Exception as error:
                current_app.logger.exception("Көшіру сәтсіз: %s", path)
                errors.append("{}: {}".format(img["name"], error))
                continue

            url = result.get("secure_url", "").replace("/upload/", "/upload/f_auto,q_auto/", 1)

            db.session.add(GalleryImage(
                slot=n,
                url=url,
                public_id=result.get("public_id", ""),
                sort_order=index,
            ))
            moved += 1

    db.session.commit()

    if moved:
        flash("Перенесено в облако: {} фото. Теперь галерея хранится там.".format(moved), "success")

    if errors:
        # Бірінші қатені толық көрсетеміз — себебін бірден көру үшін
        flash("Ошибка Cloudinary ({} из {}): {}".format(
            len(errors), found, errors[0][:300]), "error")
    elif not moved:
        flash("Нечего переносить: в папках static/gallery/1, 2, 3 не найдено фото "
              "(найдено: {}).".format(found), "error")

    return redirect(url_for("admin.gallery_page"))


@admin_bp.post("/gallery/legacy/assign")
@login_required
def gallery_assign_legacy():
    """Жалпы static/gallery/ суретін блокқа қосу (тек бума режимінде)."""
    name = os.path.basename(request.form.get("name") or "")

    try:
        target = int(request.form.get("to") or 0)
    except ValueError:
        target = 0

    source = os.path.join(current_app.static_folder, "gallery", name)

    if name and os.path.isfile(source) and target in range(1, GALLERY_SLOTS + 1):
        folder = _slot_folder(target)
        os.makedirs(folder, exist_ok=True)

        import shutil
        shutil.copy2(source, os.path.join(folder, name))

        flash("Фото добавлено в блок {}.".format(target), "success")

    return redirect(url_for("admin.gallery_page"))


# =========================================================
# ADMIN: ОТЗЫВЫ
# =========================================================

def _review_form_data():
    """Формадан отзыв деректерін оқиды."""
    form = request.form

    try:
        rating = int(form.get("rating") or 5)
    except ValueError:
        rating = 5

    rating = max(1, min(rating, 5))

    return {
        "name": (form.get("name") or "").strip(),
        "country": (form.get("country") or "").strip(),
        "text": (form.get("text") or "").strip(),
        "tour": (form.get("tour") or "").strip(),
        "rating": rating,
        "active": "active" in form,
    }


def _apply_review(item, data):
    """Модельде бар өрістерге ғана жазамыз — ескі база да бұзылмайды."""
    for field, value in data.items():
        if hasattr(item, field) or field in ("name", "text", "rating", "active"):
            setattr(item, field, value)


@admin_bp.get("/reviews")
@login_required
def reviews():

    show = (request.args.get("show") or "").strip()

    items = (
        Review.query
        .order_by(Review.created_at.desc())
        .all()
    )

    all_count = len(items)
    active_count = len([r for r in items if r.active])

    if show == "active":
        items = [r for r in items if r.active]
    elif show == "hidden":
        items = [r for r in items if not r.active]

    ratings = [int(r.rating or 0) for r in Review.query.all() if r.rating]
    average = round(sum(ratings) / len(ratings), 1) if ratings else 0

    return render_template(
        "admin/reviews.html",
        items=items,
        show=show,
        counts={
            "all": all_count,
            "active": active_count,
            "hidden": all_count - active_count,
        },
        average=average,
    )


@admin_bp.route("/reviews/new", methods=["GET", "POST"])
@login_required
def new_review():

    tours = Tour.query.order_by(Tour.sort_order, Tour.id).all()

    if request.method == "POST":
        data = _review_form_data()

        if not data["name"] or not data["text"]:
            flash("Укажите имя и текст отзыва.", "error")
            return render_template("admin/review_form.html", review=None, tours=tours)

        item = Review(name=data["name"], text=data["text"],
                      rating=data["rating"], active=data["active"])

        _apply_review(item, data)

        photo = save_upload(request.files.get("photo_file"), folder="reviews")

        if hasattr(item, "photo"):
            item.photo = photo or (request.form.get("photo") or "").strip()

        db.session.add(item)
        db.session.commit()

        flash("Отзыв добавлен.", "success")

        return redirect(url_for("admin.reviews"))

    return render_template("admin/review_form.html", review=None, tours=tours)


@admin_bp.route("/reviews/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit_review(id):

    item = db.get_or_404(Review, id)
    tours = Tour.query.order_by(Tour.sort_order, Tour.id).all()

    if request.method == "POST":
        data = _review_form_data()

        if not data["name"] or not data["text"]:
            flash("Укажите имя и текст отзыва.", "error")
            return render_template("admin/review_form.html", review=item, tours=tours)

        _apply_review(item, data)

        photo = save_upload(request.files.get("photo_file"), folder="reviews")

        if hasattr(item, "photo"):
            if photo:
                item.photo = photo
            elif "photo" in request.form:
                item.photo = (request.form.get("photo") or "").strip()

        db.session.commit()

        flash("Отзыв обновлён.", "success")

        return redirect(url_for("admin.reviews"))

    return render_template("admin/review_form.html", review=item, tours=tours)


@admin_bp.post("/reviews/<int:id>/toggle")
@login_required
def toggle_review(id):
    """Показать / скрыть отзыв одним нажатием."""
    item = db.get_or_404(Review, id)

    item.active = not item.active
    db.session.commit()

    return redirect(request.referrer or url_for("admin.reviews"))


@admin_bp.post("/reviews/<int:id>/delete")
@login_required
def delete_review(id):

    item = db.get_or_404(Review, id)

    db.session.delete(item)
    db.session.commit()

    flash("Отзыв удалён.", "success")

    return redirect(url_for("admin.reviews"))


# =========================================================
# ADMIN: ТУРЫ
# =========================================================

def _int_money(value):
    """'295 000 ₸' → 295000; пусто → 0"""
    digits = re.sub(r"[^\d]", "", str(value or ""))
    return int(digits) if digits else 0


def bookings_group_data(items):
    """
    Өтінімдердің топтық шығуы: {өтінім id: {шығу туралы}}.

    Админканың өтінімдер бетіне керек: онда шығудың күні мен
    сілтемесі көрсетіледі. Booking-те departure_id ғана тұр,
    ал байланыс (relationship) жоқ — сондықтан қолмен жинаймыз.

    Шығулар саны аз (жылына 54), сондықтан бәрін бір рет оқып,
    Python жағында сәйкестендіреміз: IN(...) сұранысының қажеті жоқ.
    """

    if Departure is None:
        return {}

    kerek = set()

    for row in items:
        nomer = int(getattr(row, "departure_id", 0) or 0)
        if nomer:
            kerek.add(nomer)

    if not kerek:
        return {}

    barlygy = {}

    for dep in Departure.query.all():
        if dep.id in kerek:
            barlygy[dep.id] = dep

    data = {}

    for row in items:

        dep = barlygy.get(int(getattr(row, "departure_id", 0) or 0))

        if dep is None:
            continue

        tour = getattr(dep, "tour", None)

        data[str(row.id)] = {
            "id": dep.id,
            # Әкімшіге арналған, сондықтан әрқашан орысша
            "label": date_range_label(
                dep.start_date, getattr(dep, "end_date", None), "ru"),
            "days": getattr(dep, "days", 0) or 0,
            "tour": (tour.title if tour is not None else "")
                    or (dep.tour_code or ""),
            "price": int(getattr(dep, "price_per_person", 0) or 0),
        }

    return data


def booking_seats(row):
    """Топтық өтінімдегі орын саны."""
    return int(getattr(row, "seats", 0) or getattr(row, "guests", 0) or 1)


def _tour_form_data():
    form = request.form

    try:
        sort_order = int(form.get("sort_order") or 0)
    except ValueError:
        sort_order = 0

    return {
        "title": (form.get("title") or "").strip(),
        "duration": (form.get("duration") or "").strip(),
        "price": (form.get("price") or "").strip(),
        "description": (form.get("description") or "").strip(),
        "badge": (form.get("badge") or "").strip(),
        "code": (form.get("code") or "").strip(),
        "sort_order": sort_order,
        "active": "active" in form,
        "price_basic": _int_money(form.get("price_basic")),
        "price_plus": _int_money(form.get("price_plus")),
        "price_deluxe": _int_money(form.get("price_deluxe")),

        # Әр тілдегі мәтін. description — ағылшыны, жоғарыда тұр.
        "description_kz": (form.get("description_kz") or "").strip(),
        "description_ru": (form.get("description_ru") or "").strip(),
        "description_zh": (form.get("description_zh") or "").strip(),
        "description_it": (form.get("description_it") or "").strip(),
        "description_fr": (form.get("description_fr") or "").strip(),
        "description_pl": (form.get("description_pl") or "").strip(),
        "description_ja": (form.get("description_ja") or "").strip(),

        "body_en": (form.get("body_en") or "").strip(),
        "body_kz": (form.get("body_kz") or "").strip(),
        "body_ru": (form.get("body_ru") or "").strip(),
        "body_zh": (form.get("body_zh") or "").strip(),
        "body_it": (form.get("body_it") or "").strip(),
        "body_fr": (form.get("body_fr") or "").strip(),
        "body_pl": (form.get("body_pl") or "").strip(),
        "body_ja": (form.get("body_ja") or "").strip(),
    }


def _apply_tour(item, data):
    """Пишем только в поля, которые есть в модели — старая база не сломается."""
    for field, value in data.items():
        if hasattr(item, field) or field in ("title", "duration", "price",
                                             "description", "badge",
                                             "sort_order", "active"):
            setattr(item, field, value)


def _tour_view(tour):
    """Данные для карточки тура в списке."""
    days = duration_days(tour.duration or "")
    prices = {p["code"]: tour_package_price(tour, p["code"]) for p in PACKAGES}

    custom = any(int(getattr(tour, "price_" + code, 0) or 0) > 0
                 for code in ("basic", "plus", "deluxe"))

    # Қай тілде мәтін жазылған — тізімде бірден көрінсін
    text_langs = []

    for code in INDEXED_LANGUAGES:
        column = "description" if code == "en" else "description_" + code

        text_langs.append({
            "code": code.upper(),
            "desc": bool((getattr(tour, column, "") or "").strip()),
            "body": bool((getattr(tour, "body_" + code, "") or "").strip()),
        })

    return {
        "tour": tour,
        "days": days,
        "prices": prices,
        "custom_prices": custom,
        "routes": TourRoute.query.filter_by(tour_id=tour.id).count(),
        "one_day": days == 1,
        "text_langs": text_langs,
    }


@admin_bp.get("/tours")
@login_required
def tours_page():

    tours = Tour.query.order_by(Tour.sort_order, Tour.id).all()

    return render_template(
        "admin/tours.html",
        items=[_tour_view(t) for t in tours],
        packages=PACKAGES,
        money=money_kzt,
    )


@admin_bp.route("/tours/new", methods=["GET", "POST"])
@login_required
def new_tour():

    if request.method == "POST":
        data = _tour_form_data()

        if not data["title"]:
            flash("Укажите название тура.", "error")
            return render_template("admin/tour_form.html", tour=None,
                                   packages=PACKAGES, defaults={})

        item = Tour(title=data["title"])
        _apply_tour(item, data)

        image = save_upload(request.files.get("image_file"), folder="tours")
        item.image = image or (request.form.get("image") or "").strip()

        db.session.add(item)
        db.session.commit()

        flash("Тур добавлен.", "success")

        return redirect(url_for("admin.tours_page"))

    return render_template("admin/tour_form.html", tour=None,
                           packages=PACKAGES, defaults={})


@admin_bp.route("/tours/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit_tour(id):

    item = db.get_or_404(Tour, id)

    if request.method == "POST":
        data = _tour_form_data()

        if not data["title"]:
            flash("Укажите название тура.", "error")
        else:
            _apply_tour(item, data)

            image = save_upload(request.files.get("image_file"), folder="tours")

            if image:
                item.image = image
            elif "image" in request.form:
                item.image = (request.form.get("image") or "").strip()

            db.session.commit()

            flash("Тур обновлён.", "success")

            return redirect(url_for("admin.tours_page"))

    # Цены из кода — подсказка, какие цены стоят сейчас, если поле пустое
    days = duration_days(item.duration or "")
    defaults = PACKAGE_PRICES.get(days, {})

    return render_template("admin/tour_form.html", tour=item,
                           packages=PACKAGES, defaults=defaults)


@admin_bp.post("/tours/<int:id>/toggle")
@login_required
def toggle_tour(id):
    item = db.get_or_404(Tour, id)
    item.active = not item.active
    db.session.commit()
    return redirect(request.referrer or url_for("admin.tours_page"))


@admin_bp.post("/tours/<int:id>/move")
@login_required
def move_tour(id):
    """Поменять местами с соседним туром."""
    tours = Tour.query.order_by(Tour.sort_order, Tour.id).all()

    # сначала пронумеруем по порядку — чтобы не было одинаковых номеров
    for index, tour in enumerate(tours):
        tour.sort_order = index

    position = next((i for i, t in enumerate(tours) if t.id == id), None)

    if position is not None:
        step = -1 if request.form.get("dir") == "up" else 1
        other = position + step

        if 0 <= other < len(tours):
            tours[position].sort_order, tours[other].sort_order = other, position

    db.session.commit()
    return redirect(url_for("admin.tours_page"))


@admin_bp.post("/tours/<int:id>/delete")
@login_required
def delete_tour(id):
    item = db.get_or_404(Tour, id)

    db.session.delete(item)
    db.session.commit()

    flash("Тур удалён вместе с его маршрутами.", "success")

    return redirect(url_for("admin.tours_page"))


# =========================================================
# ADMIN: БАПТАУЛАР
# =========================================================
# Әр өріс түсіндірмесімен бір бетте. Сурет пен видеоны
# қолмен көшірмей, бірден жүктеуге болады.

SETTING_FIELDS = [
    {
        "group": "Бренд",
        "items": [
            {"key": "brand_name",     "label": "Название",
             "hint": "Показывается в шапке и подвале сайта", "type": "text"},
            {"key": "brand_subtitle", "label": "Подзаголовок",
             "hint": "Жёлтая надпись под логотипом", "type": "text"},
            {"key": "logo",           "label": "Логотип",
             "hint": "Значок в шапке. Лучше PNG с прозрачным фоном",
             "type": "image", "folder": "", "preview": True},
        ],
    },
    {
        "group": "Главная страница",
        "items": [
            {"key": "hero_video",  "label": "Видео",
             "hint": "Видео в верхней части главной страницы (MP4)", "type": "video"},
            {"key": "hero_poster", "label": "Обложка видео",
             "hint": "Показывается, пока грузится видео. Если пусто — тёмный фон",
             "type": "image", "folder": "", "preview": True},
            {"key": "hero_image",  "label": "Картинка для ссылок",
             "hint": "Показывается, когда ссылку на сайт отправляют в WhatsApp",
             "type": "image", "folder": "", "preview": True},
        ],
    },
    {
        "group": "Памятка к туру",
        "items": [
            {"key": "prep_notes", "label": "Что взять с собой",
             "hint": "По одному пункту на строку. Показывается клиенту на странице "
                     "его брони. Если оставить пусто — покажется наш список, "
                     "переведённый на все языки сайта",
             "type": "textarea"},
        ],
    },
    {
        "group": "Праздничная тема",
        "items": [
            {"key": "newyear_mode", "label": "Новогоднее оформление",
             "hint": "Снег и гирлянда на шапке, ледяная бегущая строка и замёрзший подвал. «Авто» — включается "
                     "само с 15 декабря и выключается 20 января",
             "type": "choice",
             "options": [
                 ["", "Авто (15 дек — 20 янв)"],
                 ["on", "Всегда включено"],
                 ["off", "Выключено"],
             ]},
        ],
    },
    {
        "group": "Контакты",
        "items": [
            {"key": "whatsapp",  "label": "Номер WhatsApp",
             "hint": "Только цифры: 77001234567", "type": "text"},
            {"key": "phone",     "label": "Телефон",
             "hint": "Номер для показа на сайте: +7 700 123 45 67", "type": "text"},
            {"key": "instagram", "label": "Instagram",
             "hint": "Только имя аккаунта, без ссылки: mangystau.tour", "type": "text"},
        ],
    },
    {
        "group": "Цены",
        "items": [
            {"key": "usd_rate", "label": "Курс доллара",
             "hint": "Сколько тенге за 1 доллар. Переключатель ₸ / $ берёт это число",
             "type": "text"},
        ],
    },
]


def _setting_keys():
    keys = []
    for group in SETTING_FIELDS:
        for item in group["items"]:
            keys.append(item["key"])
    return keys


@admin_bp.get("/settings")
@login_required
def settings_page():

    values = settings()

    return render_template(
        "admin/settings.html",
        groups=SETTING_FIELDS,
        values=values,
        usd_rate=usd_rate(),
        mail_ready=bool(email_notify and email_notify.is_enabled()),
        mail_from=email_notify.sender() if email_notify else "",
    )


@admin_bp.post("/settings/mail-test")
@login_required
def mail_test():
    """Өзіңнің поштаңа сынақ хат — баптау дұрыс па, соны көрсетеді."""

    if email_notify is None or not email_notify.is_enabled():
        flash("Почта ещё не подключена.", "error")
        return redirect(url_for("admin.settings_page"))

    link = site_base() + url_for("site.index", language="ru")

    try:
        email_notify.send(
            email_notify.inbox(),
            *email_notify.build(
                "ru", "", ["Это проверка. Так клиент увидит ваш ответ."], link
            )
        )
        flash("Тестовое письмо отправлено на " + email_notify.inbox(), "success")
    except Exception as error:
        current_app.logger.warning("Email сынағы: %s", type(error).__name__)
        flash("Не получилось: " + email_notify.explain(error) + ".", "error")

    return redirect(url_for("admin.settings_page"))


@admin_bp.post("/settings")
@login_required
def update_settings():

    for key in _setting_keys():

        row = SiteSetting.query.filter_by(key=key).first()

        value = (request.form.get(key) or "").strip()

        # --- файл жүктелген болса, ол басым ---
        uploaded = save_upload(
            request.files.get(key + "_file"),
            folder="",
            prefix="",
            allow_video=True,
        )

        if uploaded:
            value = uploaded

        if row:
            row.value = value
        else:
            db.session.add(SiteSetting(key=key, value=value))

    db.session.commit()

    flash("Настройки сохранены.", "success")

    return redirect(url_for("admin.settings_page"))


# =========================================================
# ADMIN BOOKING STATUS
# =========================================================

@admin_bp.post(
    "/bookings/<int:id>/status"
)
@login_required
def status(id):

    b = db.get_or_404(
        Booking,
        id
    )

    b.status = request.form.get(
        "status",
        "Новая"
    )

    db.session.commit()

    return redirect(
        url_for("admin.dashboard")
    )


# =========================================================
# ADMIN: ҚАРЖЫ (ФИНАНСЫ)
# =========================================================
#
# Түсім Booking кестесінен өзі шығады (total_price), ал шығынды
# қолмен енгізу керек. Таза пайда = расталған түсім − шығын.
#
# Қай күн бойынша санаймыз: тур күні (tour_date). Егер ол
# көрсетілмесе — өтінім келген күн (created_at).
# ---------------------------------------------------------

EXPENSE_CATEGORIES = [
    "Топливо",
    "Транспорт и ремонт",
    "Водитель и гид",
    "Питание",
    "Проживание",
    "Снаряжение",
    "Реклама",
    "Налоги и сборы",
    "Зарплата",
    "Прочее",
]

# Түсім болып саналатын статус
INCOME_STATUSES = ["Подтверждена"]

# Әлі расталмаған — "күтілетін түсім"
PENDING_STATUSES = ["Новая", "В работе"]

RU_MONTHS = [
    "январь", "февраль", "март", "апрель", "май", "июнь",
    "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь",
]

RU_MONTHS_SHORT = [
    "янв", "фев", "мар", "апр", "май", "июн",
    "июл", "авг", "сен", "окт", "ноя", "дек",
]


def _money_int(value):
    """'1 250 000 ₸' → 1250000"""
    digits = re.sub(r"[^\d]", "", str(value or ""))
    return int(digits) if digits else 0


def _parse_day(value):
    try:
        return datetime.strptime((value or "").strip(), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _month_end(day):
    if day.month == 12:
        return day.replace(day=31)
    return day.replace(month=day.month + 1, day=1) - timedelta(days=1)


def booking_fin_date(b):
    """Өтінімнің қаржы күні."""
    if getattr(b, "tour_date", None):
        return b.tour_date

    created = getattr(b, "created_at", None)
    return created.date() if created else None


def _finance_period(default="month"):
    """Сүзгі: қай аралықты көрсетеміз."""
    today = date.today()

    period = (request.args.get("period") or default).strip()

    day_from = _parse_day(request.args.get("from"))
    day_to = _parse_day(request.args.get("to"))

    if day_from or day_to:
        period = "custom"
        day_from = day_from or date(2000, 1, 1)
        day_to = day_to or today

    elif period == "prev":
        first = today.replace(day=1)
        day_to = first - timedelta(days=1)
        day_from = day_to.replace(day=1)

    elif period == "year":
        day_from = date(today.year, 1, 1)
        day_to = date(today.year, 12, 31)

    elif period == "all":
        day_from = None
        day_to = None

    elif period == "month":
        day_from = today.replace(day=1)
        day_to = _month_end(day_from)

    else:
        period = default

        if period == "all":
            day_from = None
            day_to = None
        else:
            period = "month"
            day_from = today.replace(day=1)
            day_to = _month_end(day_from)

    return period, day_from, day_to


def _period_label(period, day_from, day_to):
    today = date.today()

    if period == "month":
        return "{} {}".format(RU_MONTHS[today.month - 1].capitalize(), today.year)

    if period == "prev":
        return "{} {}".format(RU_MONTHS[day_from.month - 1].capitalize(), day_from.year)

    if period == "year":
        return "{} год".format(today.year)

    if period == "all":
        return "Всё время"

    return "{} — {}".format(
        day_from.strftime("%d.%m.%Y"),
        day_to.strftime("%d.%m.%Y"),
    )


def _in_range(day, day_from, day_to):
    if day is None:
        return False
    if day_from and day < day_from:
        return False
    if day_to and day > day_to:
        return False
    return True


def _percent(part, whole):
    try:
        if not whole:
            return 0
        return int(round(float(part) * 100.0 / float(whole)))
    except (TypeError, ValueError, ZeroDivisionError):
        return 0


def months_back(day, count):
    """3 ай бұрынғы күн. Айда ондай күн болмаса — айдың соңы."""
    month = day.month - count
    year = day.year

    while month <= 0:
        month += 12
        year -= 1

    last_day = _month_end(date(year, month, 1)).day

    return date(year, month, min(day.day, last_day))


def build_finance(bookings, period, day_from, day_to):
    """
    Қаржы қорытындысын құрайды: үлкен сан, 3 ай / 1 жыл есебі,
    статус статистикасы. Өтінімдер бетінің үстінде көрсетіледі.
    """

    today = date.today()

    def in_period(start, end):
        return [
            b for b in bookings
            if _in_range(booking_fin_date(b), start, end)
        ]

    def with_money(items):
        """Бас тартылмаған, сомасы бар өтінімдер."""
        return [
            b for b in items
            if (b.status or "Новая") != "Отменена"
               and int(getattr(b, "total_price", 0) or 0) > 0
        ]

    def total_of(items):
        return sum(int(getattr(b, "total_price", 0) or 0) for b in items)

    everything = in_period(day_from, day_to)
    items = with_money(everything)

    total = total_of(items)

    rate = usd_rate()

    def usd(value):
        if not rate:
            return "0"
        return "{:,.0f}".format(float(value) / rate).replace(",", " ")

    # ---------- есеп: соңғы 3 ай және 1 жыл ----------
    # Сүзгіге тәуелсіз: бүгіннен артқа қарай саналады.

    quarter = with_money(in_period(months_back(today, 3), today))
    year = with_money(in_period(months_back(today, 12), today))

    quarter_total = total_of(quarter)
    year_total = total_of(year)

    # ---------- статус бойынша ----------

    status_meta = [
        ("Подтверждена", "Подтверждено", "ok"),
        ("В работе",     "В работе",     "warn"),
        ("Новая",        "Новые",        "accent"),
        ("Отменена",     "Отменено",     "bad"),
    ]

    status_rows = []

    for key, label, tone in status_meta:
        rows = [b for b in everything if (b.status or "Новая") == key]
        amount = total_of(rows)

        status_rows.append({
            "label": label,
            "tone": tone,
            "count": len(rows),
            "percent": _percent(len(rows), len(everything)),
            "amount": money_kzt(amount),
            "amount_usd": usd(amount),
        })

    # ---------- өткен аймен салыстыру ----------

    previous = None

    if day_from and day_to and period in ("month", "prev"):
        prev_end = day_from - timedelta(days=1)
        prev_start = prev_end.replace(day=1)
        prev_total = total_of(with_money(in_period(prev_start, prev_end)))

        if prev_total:
            change = int(round((total - prev_total) * 100.0 / prev_total))
        else:
            change = None

        previous = {
            "total": money_kzt(prev_total),
            "label": "{} {}".format(
                RU_MONTHS[prev_start.month - 1].capitalize(), prev_start.year
            ),
            "change": change,
            "is_up": change is not None and change >= 0,
        }

    return {
        "stats": {
            "total": money_kzt(total),
            "total_usd": usd(total),
            "total_raw": total,
            "count": len(items),

            "quarter": money_kzt(quarter_total),
            "quarter_usd": usd(quarter_total),
            "quarter_count": len(quarter),

            "year": money_kzt(year_total),
            "year_usd": usd(year_total),
            "year_count": len(year),

            "all_count": len(everything),
        },
        "status_rows": status_rows,
        "previous": previous,
        "rate": rate,
        "rate_text": money_kzt(rate),
        "period": period,
        "period_label": _period_label(period, day_from, day_to),
    }


@admin_bp.get("/finance")
@login_required
def finance():
    """Қаржы енді «Заявки» бетінің үстінде тұр."""
    return redirect(
        url_for("admin.bookings", **request.args.to_dict())
    )


# ---------------------------------------------------------
# ШЫҒЫН ҚОСУ / ӨЗГЕРТУ / ЖОЮ
# ---------------------------------------------------------

def _read_expense_form(item):
    item.date = _parse_day(request.form.get("date")) or date.today()
    item.category = (request.form.get("category") or "Прочее").strip() or "Прочее"
    item.title = (request.form.get("title") or "").strip()
    item.amount = _money_int(request.form.get("amount"))
    item.note = (request.form.get("note") or "").strip()

    tour_id = (request.form.get("tour_id") or "").strip()
    item.tour_id = int(tour_id) if tour_id.isdigit() else None

    booking_id = (request.form.get("booking_id") or "").strip()
    item.booking_id = int(booking_id) if booking_id.isdigit() else None


@admin_bp.post("/finance/expenses")
@login_required
def new_expense():

    if Expense is None:
        flash("Таблица расходов не создана. Запустите: python migrate.py", "error")
        return redirect(url_for("admin.finance"))

    item = Expense()
    _read_expense_form(item)

    if not item.amount:
        flash("Укажите сумму расхода.", "error")
        return redirect(request.referrer or url_for("admin.finance"))

    if not item.title:
        item.title = item.category

    db.session.add(item)
    db.session.commit()

    flash("Расход добавлен: {} ₸".format(money_kzt(item.amount)), "success")

    return redirect(request.referrer or url_for("admin.finance"))


@admin_bp.route("/finance/expenses/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit_expense(id):

    if Expense is None:
        return redirect(url_for("admin.finance"))

    item = db.get_or_404(Expense, id)

    if request.method == "POST":
        _read_expense_form(item)

        if not item.title:
            item.title = item.category

        db.session.commit()

        flash("Расход сохранён.", "success")

        return redirect(url_for("admin.finance"))

    return render_template(
        "admin/expense_form.html",
        item=item,
        categories=EXPENSE_CATEGORIES,
        tours=Tour.query.order_by(Tour.sort_order, Tour.id).all(),
        bookings=Booking.query.order_by(Booking.created_at.desc()).limit(80).all(),
        today=date.today(),
    )


@admin_bp.post("/finance/expenses/<int:id>/delete")
@login_required
def delete_expense(id):

    if Expense is None:
        return redirect(url_for("admin.finance"))

    item = db.get_or_404(Expense, id)

    db.session.delete(item)
    db.session.commit()

    flash("Расход удалён.", "success")

    return redirect(request.referrer or url_for("admin.finance"))


# ---------------------------------------------------------
# ТӨЛЕМ СОМАСЫН ЖАҢАРТУ
# ---------------------------------------------------------

@admin_bp.post("/bookings/<int:id>/paid")
@login_required
def booking_paid(id):

    item = db.get_or_404(Booking, id)

    if not hasattr(item, "paid"):
        flash("Поле «оплачено» не создано. Запустите: python migrate.py", "error")
        return redirect(request.referrer or url_for("admin.finance"))

    total = int(getattr(item, "total_price", 0) or 0)

    action = (request.form.get("action") or "").strip()

    if action == "full":
        item.paid = total
    elif action == "clear":
        item.paid = 0
    else:
        item.paid = _money_int(request.form.get("paid"))

    if total and item.paid > total:
        item.paid = total

    db.session.commit()

    return redirect(request.referrer or url_for("admin.finance"))


# =========================================================
# ADMIN: ТОПТЫҚ ШЫҒУЛАР
# =========================================================
# Шығуларды қолмен басқару: күні, бағасы, орын саны.
# 2027 жылдың кестесі скриптпен бір рет жазылады, ал мұнда
# күнделікті жұмыс: шығуды жабу, бағаны түзету, жаңасын қосу.


def _departure_form_data(form):
    """Формадан келген мәндерді тазалап алады."""

    def number(name, fallback=0):
        try:
            return int(form.get(name) or fallback)
        except (TypeError, ValueError):
            return fallback

    def day(name):
        value = (form.get(name) or "").strip()

        if not value:
            return None

        try:
            return date.fromisoformat(value)
        except ValueError:
            return None

    start = day("start_date")
    days = number("days", 0)
    end = day("end_date")

    # Соңғы күн көрсетілмесе, өзіміз есептейміз: 3 күндік тур
    # 14-те басталса, 16-да бітеді.
    if start and not end and days > 0:
        end = start + timedelta(days=days - 1)

    tour_id = number("tour_id", 0) or None

    tour_code = ""

    if tour_id:
        tour = db.session.get(Tour, tour_id)

        if tour is not None:
            tour_code = (getattr(tour, "code", "") or "").strip()

            if not days:
                days = duration_days(getattr(tour, "duration", "")) or 0

    return {
        "tour_id": tour_id,
        "tour_code": tour_code,
        "start_date": start,
        "end_date": end,
        "days": days,
        "price_per_person": number("price_per_person", 0),
        "seats_total": number("seats_total", GROUP_SEATS_TOTAL),
        "seats_min": number("seats_min", GROUP_SEATS_MIN),
        "closed": "closed" in form,
        "active": "active" in form,
        "note": (form.get("note") or "").strip()[:300],
    }


def _departure_rows(items):
    """Әр шығуға есептелген мәндерді қосамыз — шаблонда оңай болсын."""

    rows = []

    for item in items:

        taken = departure_taken(item)
        total = int(getattr(item, "seats_total", 0) or 0)

        rows.append({
            "item": item,
            "taken": taken,
            "left": max(0, total - taken),
            "state": departure_state(item),
            "income": taken * int(getattr(item, "price_per_person", 0) or 0),
        })

    return rows


def tour_group_prices(tours):
    """
    Әр тур үшін алдағы шығулардың ортақ бағасы.

    Қайтарады: {tour_id: {"price": int, "count": int, "mixed": bool}}
    «mixed» — шығулардың бағасы әртүрлі (қолмен өзгертілген).
    Ең жиі кездесетін баға «ортақ» деп алынады.
    """

    result = {}

    if Departure is None:
        return result

    today = date.today()

    for tour in tours:

        items = Departure.query.filter(
            Departure.tour_id == tour.id,
            Departure.start_date >= today,
        ).all()

        counts = {}

        for item in items:
            price = int(getattr(item, "price_per_person", 0) or 0)
            counts[price] = counts.get(price, 0) + 1

        price = max(counts, key=counts.get) if counts else 0

        result[tour.id] = {
            "price": price,
            "count": len(items),
            "mixed": len(counts) > 1,
        }

    return result


@admin_bp.context_processor
def _departure_price_context():
    """Шығу формасына турдың ортақ бағасын беру (жаңа шығуда автотолтыру)."""
    return {"tour_group_prices": tour_group_prices}


@admin_bp.route("/departures")
@login_required
def departures_page():

    if Departure is None:
        abort(404)

    tours = Tour.query.order_by(Tour.sort_order, Tour.id).all()

    tour_id = (request.args.get("tour") or "").strip()
    show = (request.args.get("show") or "next").strip()

    query = Departure.query

    if tour_id.isdigit():
        query = query.filter(Departure.tour_id == int(tour_id))

    # Әдепкіде тек алдағылар — өткен шығулар тізімді бітеп тастамасын
    if show != "all":
        query = query.filter(Departure.start_date >= date.today())

    items = query.order_by(Departure.start_date).all()

    rows = _departure_rows(items)

    # Ай бойынша топтаймыз — 54 шығуды бір тізімде оқу қиын
    months = []

    for row in rows:

        start = row["item"].start_date
        key = (start.year, start.month) if start else (0, 0)

        if not months or months[-1]["key"] != key:
            months.append({
                "key": key,
                "title": "{} {}".format(
                    month_title(key[1], "ru"), key[0]
                ) if key[0] else "—",
                "rows": [],
            })

        months[-1]["rows"].append(row)

    # Әр айдың қорытындысы — жиналған күйде осылар көрінеді
    for month in months:

        month["count"] = len(month["rows"])
        month["taken"] = sum(r["taken"] for r in month["rows"])
        month["income"] = sum(r["income"] for r in month["rows"])

        month["count_word"] = ru_plural(
            month["count"], "выезд", "выезда", "выездов")

        month["taken_word"] = ru_plural(
            month["taken"], "человек", "человека", "человек")

        # Назар аударатын шығу бар ма: жабық, толған немесе өткен
        month["flag"] = any(
            r["state"] in ("closed", "full") for r in month["rows"])

        month["open"] = False

    # Ең жақын ай ашық тұрсын — бет мүлде бос көрінбесін
    if months:
        months[0]["open"] = True

    booked = sum(r["taken"] for r in rows)
    income = sum(r["income"] for r in rows)

    # Топтық шығуға келетін турлар — «тек топпен» ауыстырғышы үшін
    group_tours_list = [t for t in tours if tour_supports_group(t)]

    return render_template(
        "admin/departures.html",
        months=months,
        tours=tours,
        group_tours_list=group_tours_list,
        tour_prices=tour_group_prices(group_tours_list),
        has_group_only=hasattr(Tour, "group_only"),
        current_tour=tour_id,
        show=show,
        total=len(rows),
        booked=booked,
        income=income,
        seats_total=GROUP_SEATS_TOTAL,
    )


@admin_bp.route("/departures/<int:id>")
@login_required
def departure_page(id):
    """Бір шығудың беті: жолаушылар тізімі."""

    if Departure is None:
        abort(404)

    item = db.get_or_404(Departure, id)

    rows = departure_bookings(item)

    people = []

    kutilgen = 0
    tolengen = 0
    oryn = 0

    for row in rows:

        bas_tartqan = (getattr(row, "status", "") or "") == CANCELLED_STATUS

        seats = max(1, int(getattr(row, "seats", 0) or 0))
        soma = int(getattr(row, "total_price", 0) or 0)

        if not soma:
            soma = seats * int(getattr(item, "price_per_person", 0) or 0)

        paid = int(getattr(row, "paid", 0) or 0)

        if not bas_tartqan:
            oryn += seats
            kutilgen += soma
            tolengen += paid

        people.append({
            "row": row,
            "seats": seats,
            "total": soma,
            "paid": paid,
            "cancelled": bas_tartqan,
            "code": booking_code(row),
        })

    return render_template(
        "admin/departure_page.html",
        departure=item,
        people=people,
        taken=oryn,
        left=max(0, int(getattr(item, "seats_total", 0) or 0) - oryn),
        state=departure_state(item),
        expected=kutilgen,
        paid_total=tolengen,
        label=date_range_label(
            item.start_date, getattr(item, "end_date", None), "ru"
        ),
        statuses=BOOKING_STATUSES,
    )


@admin_bp.route("/departures/new", methods=["GET", "POST"])
@login_required
def new_departure():

    if Departure is None:
        abort(404)

    tours = [t for t in Tour.query.order_by(Tour.sort_order, Tour.id).all()
             if tour_supports_group(t)]

    if request.method == "POST":

        data = _departure_form_data(request.form)

        if not data["start_date"] or not data["tour_id"]:
            flash("Укажите тур и дату выезда.", "error")
            return render_template(
                "admin/departure_form.html",
                departure=None, tours=tours, form_data=request.form,
                seats_total=GROUP_SEATS_TOTAL, seats_min=GROUP_SEATS_MIN,
            )

        item = Departure(**data)

        db.session.add(item)
        db.session.commit()

        flash("Выезд добавлен.", "success")

        return redirect(url_for("admin.departures_page"))

    return render_template(
        "admin/departure_form.html",
        departure=None, tours=tours, form_data=None,
        seats_total=GROUP_SEATS_TOTAL, seats_min=GROUP_SEATS_MIN,
    )


@admin_bp.route("/departures/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit_departure(id):

    if Departure is None:
        abort(404)

    item = db.get_or_404(Departure, id)

    tours = [t for t in Tour.query.order_by(Tour.sort_order, Tour.id).all()
             if tour_supports_group(t)]

    if request.method == "POST":

        data = _departure_form_data(request.form)

        if not data["start_date"] or not data["tour_id"]:
            flash("Укажите тур и дату выезда.", "error")
            return render_template(
                "admin/departure_form.html",
                departure=item, tours=tours, form_data=request.form,
                seats_total=GROUP_SEATS_TOTAL, seats_min=GROUP_SEATS_MIN,
            )

        # Орын санын алынғаннан азайтып жіберуге болмайды
        taken = departure_taken(item)

        # 0 = шексіз, онда шектеудің мағынасы жоқ
        if data["seats_total"] > 0 and data["seats_total"] < taken:
            flash(
                "Уже забронировано {} мест — меньше ставить нельзя.".format(taken),
                "error",
            )
            return render_template(
                "admin/departure_form.html",
                departure=item, tours=tours, form_data=request.form,
                seats_total=GROUP_SEATS_TOTAL, seats_min=GROUP_SEATS_MIN,
            )

        for key, value in data.items():
            setattr(item, key, value)

        db.session.commit()

        flash("Выезд сохранён.", "success")

        return redirect(url_for("admin.departures_page"))

    return render_template(
        "admin/departure_form.html",
        departure=item, tours=tours, form_data=None,
        seats_total=GROUP_SEATS_TOTAL, seats_min=GROUP_SEATS_MIN,
    )


@admin_bp.post("/departures/<int:id>/toggle")
@login_required
def toggle_departure(id):
    """Шығуды жабу / қайта ашу — бір басумен."""

    if Departure is None:
        abort(404)

    item = db.get_or_404(Departure, id)

    item.closed = not bool(item.closed)

    db.session.commit()

    return redirect(request.referrer or url_for("admin.departures_page"))


@admin_bp.post("/tours/<int:id>/group-only")
@login_required
def toggle_group_only(id):
    """
    Турды «тек топпен сатылады» деп белгілеу.

    7 күндік тур сияқты: жеке турда ол тым қымбатқа түседі,
    сондықтан брондау бетінде тек «Топпен» режимінде көрінеді.
    """

    item = db.get_or_404(Tour, id)

    if not hasattr(Tour, "group_only"):
        flash("В базе нет колонки group_only — перезапустите сайт.", "error")
        return redirect(url_for("admin.departures_page"))

    item.group_only = not bool(item.group_only)

    db.session.commit()

    flash(
        "«{}» теперь {}.".format(
            item.title,
            "только в группе" if item.group_only else "и в частных турах",
        ),
        "success",
    )

    return redirect(request.referrer or url_for("admin.departures_page"))


@admin_bp.post("/tours/<int:id>/group-price")
@login_required
def set_group_price(id):
    """
    Турдың топтық бағасын бір жерден өзгерту.

    Алдағы БАРЛЫҚ шығуларға жаңа баға қойылады. Өткен шығулар мен
    бұрын жасалған өтінімдердің сомасы өзгермейді.
    """

    if Departure is None:
        abort(404)

    tour = db.get_or_404(Tour, id)

    raw = re.sub(r"\D", "", request.form.get("price_per_person") or "")

    if not raw:
        flash("Укажите цену цифрами.", "error")
        return redirect(request.referrer or url_for("admin.departures_page"))

    price = int(raw)

    if price <= 0 or price > 100000000:
        flash("Цена должна быть больше нуля.", "error")
        return redirect(request.referrer or url_for("admin.departures_page"))

    items = Departure.query.filter(
        Departure.tour_id == tour.id,
        Departure.start_date >= date.today(),
    ).all()

    for item in items:
        item.price_per_person = price

    db.session.commit()

    flash(
        "«{}»: цена {} ₸ с человека — применена к {} выездам.".format(
            tour.title, "{:,}".format(price).replace(",", " "), len(items)),
        "success",
    )

    return redirect(request.referrer or url_for("admin.departures_page"))


@admin_bp.post("/departures/<int:id>/delete")
@login_required
def delete_departure(id):

    if Departure is None:
        abort(404)

    item = db.get_or_404(Departure, id)

    # Өтінімі бар шығуды өшіруге болмайды — клиенттер жоғалады
    taken = departure_taken(item)

    if taken:
        flash(
            "Нельзя удалить: на этот выезд записано {} мест. "
            "Сначала закройте выезд или отмените заявки.".format(taken),
            "error",
        )
        return redirect(url_for("admin.departures_page"))

    db.session.delete(item)
    db.session.commit()

    flash("Выезд удалён.", "success")

    return redirect(url_for("admin.departures_page"))
