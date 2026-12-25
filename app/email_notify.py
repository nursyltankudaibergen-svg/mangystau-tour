# -*- coding: utf-8 -*-
"""
КЛИЕНТКЕ EMAIL: чат жауабы және бронь туралы хаттар.

БРОНЬ: өтінім түскенде бірден; статус «Подтверждена» немесе «Отменена»
болғанда 1 минуттан соң (қателесіп бассаң, қайтарып үлгересің).

ЧАТ: жауап жазсаң, клиенттің поштасына барады.

Қашан жіберіледі:
  Жауап жазылғаннан кейін 1 минут күтеміз. Клиент чатты ашып, оны
  оқып қойса — хат ЖІБЕРІЛМЕЙДІ. Қатарынан бірнеше хабар жазсаң,
  бәрі БІР хатта барады.

БАПТАУ (сервердегі .env файлында):

    MAIL_USER=адрес@gmail.com
    MAIL_PASSWORD=қолданба паролі (Gmail → "Пароли приложений")

  Gmail емес болса, қосымша:
    MAIL_HOST=smtp.mail.ru
    MAIL_PORT=465

  Өз доменіңнен жіберсең (логин мен адрес бөлек болса):
    MAIL_FROM=info@mangystautour.kz
    MAIL_REPLY_TO=жауап келетін адрес

Бапталмаса, модуль үнсіз тұрады, бот та email сұрамайды.
Пароль ешқайда жазылмайды: логта да, админкада да көрінбейді.
"""

import logging
import re
import smtplib
import ssl
import threading
import time
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from html import escape

log = logging.getLogger(__name__)

DELAY = 60          # секунд: клиент чатта отырса, өзі оқып үлгереді
TIMEOUT = 15

EMAIL_RE = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9._%+\-]{0,63}@(?:[A-Za-z0-9\-]{1,63}\.)+[A-Za-z]{2,24}"
)

TEXTS = {
    "en": ("New reply from Mangystau Tour", "Hello", "We replied to your message on our website:", "Open the chat",
           "You received this email because you left your address in the chat on mangystautour.kz."),
    "ru": ("Новый ответ от Mangystau Tour", "Здравствуйте", "Мы ответили на ваше сообщение на сайте:", "Открыть чат",
           "Вы получили это письмо, потому что оставили адрес в чате на mangystautour.kz."),
    "kz": ("Mangystau Tour сізге жауап берді", "Сәлеметсіз бе", "Сайттағы хабарыңызға жауап бердік:", "Чатты ашу",
           "Бұл хат сізге келді, себебі mangystautour.kz чатында поштаңызды қалдырдыңыз."),
    "it": ("Nuova risposta da Mangystau Tour", "Buongiorno", "Abbiamo risposto al tuo messaggio sul sito:", "Apri la chat",
           "Ricevi questa email perché hai lasciato il tuo indirizzo nella chat di mangystautour.kz."),
    "fr": ("Nouvelle réponse de Mangystau Tour", "Bonjour", "Nous avons répondu à votre message sur le site :", "Ouvrir le chat",
           "Vous recevez cet e-mail car vous avez laissé votre adresse dans le chat de mangystautour.kz."),
    "pl": ("Nowa odpowiedź od Mangystau Tour", "Dzień dobry", "Odpowiedzieliśmy na Twoją wiadomość na stronie:", "Otwórz czat",
           "Otrzymujesz tę wiadomość, ponieważ podano ten adres na czacie mangystautour.kz."),
    "ja": ("Mangystau Tour からの返信", "こんにちは", "サイトでいただいたメッセージに返信しました。", "チャットを開く",
           "このメールは、mangystautour.kz のチャットでアドレスをご入力いただいたためお送りしています。"),
    "zh": ("Mangystau Tour 已回复您", "您好", "我们已回复您在网站上的留言：", "打开聊天",
           "您收到此邮件，是因为您在 mangystautour.kz 的聊天中留下了邮箱。"),
}


def _value(name):
    from .telegram_notify import _value as read      # .env оқитын ортақ функция
    return read(name)


def is_enabled():
    return bool(_value("MAIL_USER") and _value("MAIL_PASSWORD"))


def sender():
    """Клиент көретін адрес."""
    return _value("MAIL_FROM") or _value("MAIL_USER")


def inbox():
    """Сынақ хат баратын адрес — өз поштаң."""
    return _value("MAIL_REPLY_TO") or sender()


class BadSettings(Exception):
    """.env ішіндегі мән дұрыс емес. Мәтіні менеджерге көрсетіледі."""


def find_email(text):
    """Мәтін ішіндегі email. Жоқ болса — бос жол."""
    found = EMAIL_RE.search(str(text or "")) if "@" in str(text or "") else None
    return found.group(0)[:160] if found else ""


def build(language, name, texts, link):
    """(тақырып, жай мәтін, html)"""
    subject, hello, intro, button, footer = TEXTS.get(language) or TEXTS["en"]
    name = " ".join(str(name or "").split())[:60]
    hello = "{}, {}!".format(hello, name) if name else hello + "!"

    plain = "\n\n".join(
        [hello, intro] + list(texts) + [button + ": " + link, "—\n" + footer]
    )

    blocks = "".join(
        '<div style="margin:0 0 10px;padding:14px 16px;border-radius:10px;'
        'background:#f4f5f7;white-space:pre-wrap">{}</div>'.format(escape(t))
        for t in texts
    )
    html = (
        '<div style="max-width:560px;margin:0 auto;padding:24px 18px;'
        'font:16px/1.55 Arial,sans-serif;color:#15181c">'
        '<p style="margin:0 0 20px;font-weight:bold;color:#e65100">Mangystau Tour</p>'
        '<p style="margin:0 0 6px">{hello}</p><p style="margin:0 0 16px">{intro}</p>'
        '{blocks}'
        '<p style="margin:22px 0 28px"><a href="{link}" style="display:inline-block;'
        'padding:13px 24px;border-radius:9px;background:#e65100;color:#ffffff;'
        'text-decoration:none;font-weight:bold">{button}</a></p>'
        '<p style="margin:0;font-size:12px;color:#7b828c">{footer}</p></div>'
    ).format(hello=escape(hello), intro=escape(intro), blocks=blocks,
             link=escape(link, quote=True), button=escape(button),
             footer=escape(footer))

    return subject, plain, html


def _connect(host, port):
    context = ssl.create_default_context()

    if port == 465:
        return smtplib.SMTP_SSL(host, port, timeout=TIMEOUT, context=context)

    server = smtplib.SMTP(host, port, timeout=TIMEOUT)
    try:
        server.starttls(context=context)      # шифрсыз пароль жібермейміз
    except Exception:
        server.close()
        raise
    return server


def send(to, subject, plain, html):
    """Хатты жібереді. Болмаса — қате (exception)."""
    user, password = _value("MAIL_USER"), _value("MAIL_PASSWORD")
    host = _value("MAIL_HOST") or "smtp.gmail.com"
    port = _value("MAIL_PORT")

    if "gmail" in host:
        # Google 4-4-4-4 қылып көрсетеді. Көшіргенде көрінбейтін ерекше
        # бос орын да түседі — бәрін алып тастаймыз.
        password = re.sub(r"[\s\u00a0\u2000-\u200f\u2060\ufeff]+", "", password)

    if not password.isascii() or not user.isascii():
        raise BadSettings(
            "в MAIL_USER или MAIL_PASSWORD есть русские буквы или лишние "
            "символы, наберите их заново английскими"
        )

    message = EmailMessage()
    message["Subject"] = subject
    # MAIL_FROM — логиннен бөлек адрес (өз доменіңнен жібергенде)
    address = _value("MAIL_FROM") or user
    message["From"] = formataddr(("Mangystau Tour", address))
    if _value("MAIL_REPLY_TO"):
        message["Reply-To"] = _value("MAIL_REPLY_TO")
    message["Auto-Submitted"] = "auto-generated"
    message["To"] = to
    message["Message-ID"] = make_msgid(domain=address.split("@")[-1])
    message.set_content(plain)
    message.add_alternative(html, subtype="html")

    server = None

    # Кей хостинг бір портты жабады — екіншісін байқап көреміз
    for number in ([int(port)] if port.isdigit() else [465, 587]):
        try:
            server = _connect(host, number)
            break
        except (OSError, smtplib.SMTPException) as error:
            last = error

    if server is None:
        raise last

    try:
        server.login(user, password)
        server.send_message(message)
    finally:
        try:
            server.quit()
        except Exception:
            pass


def explain(error):
    """Қатені менеджерге түсінікті тілде (админка орысша)."""
    if isinstance(error, BadSettings):
        return str(error)
    if isinstance(error, smtplib.SMTPAuthenticationError):
        return "почта не приняла логин или пароль приложения"
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        return "адрес клиента не принят, проверьте email"
    # SMTPException — OSError-дың түрі, сондықтан алдымен соны ажыратамыз
    if (isinstance(error, (smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected))
            or (isinstance(error, OSError)
                and not isinstance(error, smtplib.SMTPException))):
        return "нет связи с почтовым сервером (возможно, хостинг закрыл порты 465 и 587)"

    # Белгісіз қате: түрі мен кодын көрсетеміз, құпия дерек жоқ
    code = getattr(error, "smtp_code", "")
    return "письмо не отправлено ({}{})".format(
        type(error).__name__, " {}".format(code) if code else ""
    )


def notify_client(app, thread_id, message_id, link):
    """Менеджер жауап жазғанда шақырылады. Фонда күтіп, жібереді."""
    if not is_enabled():
        return

    threading.Thread(
        target=_job, args=(app, thread_id, message_id, link), daemon=True
    ).start()


def _job(app, thread_id, message_id, link):
    time.sleep(DELAY)

    with app.app_context():
        from . import db
        try:
            _deliver(db, thread_id, message_id, link)
        except Exception:
            db.session.rollback()
            log.exception("Email: чат жауабы жіберілмеді")
        finally:
            db.session.remove()


def _deliver(db, thread_id, message_id, link):
    from .models import ChatMessage, ChatThread

    thread = db.session.get(ChatThread, thread_id)

    # Клиент оқып қойды немесе поштасы жоқ
    if thread is None or not thread.email or not (thread.unread_client or 0):
        return

    before = thread.emailed_id or 0

    # Соңғы оқылмаған жауаптар ғана: бұрын жіберілгені қайталанбайды
    rows = (
        ChatMessage.query
        .filter_by(thread_id=thread_id, sender="admin")
        .order_by(ChatMessage.id.desc())
        .limit(min(thread.unread_client or 1, 20))
        .all()
    )
    rows = [r for r in reversed(rows) if r.id > before]

    # Кейін тағы жауап жазылды — соның өз күтуі бәрін бірге жібереді
    if not rows or rows[-1].id != message_id:
        return

    # Екі процесс бір хатты екі рет жібермесін
    taken = (
        ChatThread.query
        .filter(ChatThread.id == thread_id,
                db.func.coalesce(ChatThread.emailed_id, 0) == before)
        .update({"emailed_id": message_id}, synchronize_session=False)
    )
    db.session.commit()

    if not taken:
        return

    to = thread.email
    subject, plain, html = build(
        thread.language, thread.name, [r.text or "" for r in rows], link
    )

    try:
        send(to, subject, plain, html)
        note = "ok|" + datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception as error:
        log.warning("Email жіберілмеді: %s", type(error).__name__)
        note = "error|" + explain(error)
        # келесі жауаппен бірге қайта жіберіледі
        ChatThread.query.filter_by(id=thread_id, emailed_id=message_id).update(
            {"emailed_id": before}, synchronize_session=False
        )

    ChatThread.query.filter_by(id=thread_id).update(
        {"email_note": note[:200]}, synchronize_session=False
    )
    db.session.commit()


# =========================================================
# БРОНЬ ХАТТАРЫ
# =========================================================

# оқиға → тіл → (тақырып, мәтін)
BOOKING = {
    "new": {
        "en": ("We received your request", "Thank you! We received your booking request. Our manager will contact you soon to confirm the details."),
        "ru": ("Мы получили вашу заявку", "Спасибо! Мы получили вашу заявку. Менеджер скоро свяжется с вами, чтобы уточнить детали."),
        "kz": ("Өтініміңізді алдық", "Рақмет! Өтініміңізді алдық. Менеджер жақын арада хабарласып, мән-жайын нақтылайды."),
        "it": ("Abbiamo ricevuto la tua richiesta", "Grazie! Abbiamo ricevuto la tua richiesta di prenotazione. Ti contatteremo presto per confermare i dettagli."),
        "fr": ("Nous avons reçu votre demande", "Merci ! Nous avons bien reçu votre demande de réservation. Nous vous contacterons bientôt pour confirmer les détails."),
        "pl": ("Otrzymaliśmy Twoje zgłoszenie", "Dziękujemy! Otrzymaliśmy Twoje zgłoszenie. Wkrótce skontaktujemy się, aby potwierdzić szczegóły."),
        "ja": ("お申し込みを受け付けました", "ありがとうございます。ご予約のお申し込みを受け付けました。担当者より詳細確認のご連絡をいたします。"),
        "zh": ("我们已收到您的预订申请", "谢谢！我们已收到您的预订申请，客服会尽快与您联系确认细节。"),
    },
    "confirmed": {
        "en": ("Your booking is confirmed", "Good news: your booking is confirmed. We look forward to seeing you!"),
        "ru": ("Ваша бронь подтверждена", "Хорошие новости: ваша бронь подтверждена. Ждём вас!"),
        "kz": ("Броніңіз расталды", "Қуанышты хабар: броніңіз расталды. Сізді күтеміз!"),
        "it": ("La tua prenotazione è confermata", "Buone notizie: la tua prenotazione è confermata. Ti aspettiamo!"),
        "fr": ("Votre réservation est confirmée", "Bonne nouvelle : votre réservation est confirmée. Nous vous attendons !"),
        "pl": ("Twoja rezerwacja jest potwierdzona", "Dobra wiadomość: Twoja rezerwacja jest potwierdzona. Czekamy na Ciebie!"),
        "ja": ("ご予約が確定しました", "ご予約が確定しました。お会いできるのを楽しみにしております。"),
        "zh": ("您的预订已确认", "好消息：您的预订已确认。期待与您见面！"),
    },
    "cancelled": {
        "en": ("Your booking is cancelled", "Your booking has been cancelled. If this is a mistake, contact us and we will help."),
        "ru": ("Ваша бронь отменена", "Ваша бронь отменена. Если это ошибка, свяжитесь с нами, мы поможем."),
        "kz": ("Броніңіз тоқтатылды", "Броніңіз тоқтатылды. Бұл қателік болса, бізге хабарласыңыз, көмектесеміз."),
        "it": ("La tua prenotazione è annullata", "La tua prenotazione è stata annullata. Se si tratta di un errore, contattaci e ti aiuteremo."),
        "fr": ("Votre réservation est annulée", "Votre réservation a été annulée. S'il s'agit d'une erreur, contactez-nous, nous vous aiderons."),
        "pl": ("Twoja rezerwacja jest anulowana", "Twoja rezerwacja została anulowana. Jeśli to pomyłka, skontaktuj się z nami, pomożemy."),
        "ja": ("ご予約がキャンセルされました", "ご予約はキャンセルされました。お間違いの場合は、ご連絡いただければ対応いたします。"),
        "zh": ("您的预订已取消", "您的预订已取消。如有误，请联系我们，我们会协助处理。"),
    },
}

BOOKING_WORDS = {
    "en": ("Open booking", "You received this email because this address was used for a booking on mangystautour.kz. If it was not you, ignore it."),
    "ru": ("Открыть бронь", "Вы получили это письмо, потому что этот адрес указан в заявке на mangystautour.kz. Если это были не вы, просто проигнорируйте его."),
    "kz": ("Броньды ашу", "Бұл адрес mangystautour.kz сайтындағы өтінімде көрсетілген. Сіз болмасаңыз, хатқа мән бермеңіз."),
    "it": ("Apri la prenotazione", "Ricevi questa email perché l'indirizzo è stato usato per una prenotazione su mangystautour.kz. Se non sei stato tu, ignorala."),
    "fr": ("Ouvrir la réservation", "Vous recevez cet e-mail car cette adresse a été utilisée pour une réservation sur mangystautour.kz. Si ce n'était pas vous, ignorez-le."),
    "pl": ("Otwórz rezerwację", "Otrzymujesz tę wiadomość, ponieważ podano ten adres w rezerwacji na mangystautour.kz. Jeśli to nie Ty, zignoruj ją."),
    "ja": ("予約を開く", "このメールは mangystautour.kz のご予約で入力されたアドレスにお送りしています。お心当たりがない場合は破棄してください。"),
    "zh": ("查看预订", "您收到此邮件，是因为 mangystautour.kz 的预订中填写了此邮箱。如非本人操作，请忽略。"),
}


def valid(address):
    address = str(address or "").strip()
    return bool(EMAIL_RE.fullmatch(address)) and len(address) <= 160


def _safe_name(name):
    """Бөтен біреу атының орнына жарнама сілтемесін жазса — қоспаймыз."""
    name = " ".join(str(name or "").split())[:60]
    return "" if re.search(r"https?:|www\.|[/@<>]|\.[a-z]{2,}", name, re.I) else name


def build_booking(event, language, name, rows, link, whatsapp=""):
    """rows — [(атауы, мәні), ...] клиенттің тілінде."""
    language = language if language in BOOKING_WORDS else "en"
    title, text = BOOKING[event][language]
    button, footer = BOOKING_WORDS[language]
    name = _safe_name(name)
    hello = TEXTS[language][1]
    hello = "{}, {}!".format(hello, name) if name else hello + "!"
    rows = [(str(a), str(b)) for a, b in rows if b]
    digits = re.sub(r"\D", "", str(whatsapp or ""))

    plain = [hello, text, "\n".join("{}: {}".format(a, b) for a, b in rows),
             "{}: {}".format(button, link)]
    if digits:
        plain.append("WhatsApp: +" + digits)
    plain = "\n\n".join(plain + ["—\n" + footer])

    table = "".join(
        '<tr><td style="padding:9px 14px 9px 0;color:#7b828c;vertical-align:top;'
        'border-bottom:1px solid #e8eaed">{}</td><td style="padding:9px 0;'
        'font-weight:bold;border-bottom:1px solid #e8eaed">{}</td></tr>'
        .format(escape(a), escape(b)) for a, b in rows
    )
    html = (
        '<div style="max-width:560px;margin:0 auto;padding:24px 18px;'
        'font:16px/1.55 Arial,sans-serif;color:#15181c">'
        '<p style="margin:0 0 20px;font-weight:bold;color:#e65100">Mangystau Tour</p>'
        '<p style="margin:0 0 14px;font-size:22px;font-weight:bold;line-height:1.3">{title}</p>'
        '<p style="margin:0 0 6px">{hello}</p><p style="margin:0 0 16px">{text}</p>'
        '<table style="width:100%;border-collapse:collapse;font-size:15px">{table}</table>'
        '<p style="margin:24px 0 18px"><a href="{link}" style="display:inline-block;'
        'padding:13px 24px;border-radius:9px;background:#e65100;color:#ffffff;'
        'text-decoration:none;font-weight:bold">{button}</a></p>{wa}'
        '<p style="margin:22px 0 0;font-size:12px;color:#7b828c">{footer}</p></div>'
    ).format(
        title=escape(title), hello=escape(hello), text=escape(text), table=table,
        link=escape(link, quote=True), button=escape(button), footer=escape(footer),
        # wa.me сілтемесін қоймаймыз: қысқа сілтемелер спам белгісі
        wa='<p style="margin:0">WhatsApp: +{}</p>'.format(digits) if digits else "",
    )
    return title + " · Mangystau Tour", plain, html


def notify_booking(app, booking_id, event, status, letter, delay=None):
    """
    letter — build_booking() нәтижесі.
    status — жіберер сәтте бронь осы статуста тұруы керек.
    """
    if not is_enabled():
        return

    threading.Thread(
        target=_booking_job, daemon=True,
        args=(app, booking_id, event, status, letter,
              DELAY if delay is None else delay),
    ).start()


def _booking_job(app, booking_id, event, status, letter, delay):
    time.sleep(delay)

    with app.app_context():
        from . import db
        try:
            _deliver_booking(db, booking_id, event, status, letter)
        except Exception:
            db.session.rollback()
            log.exception("Email: бронь хаты жіберілмеді")
        finally:
            db.session.remove()


def _deliver_booking(db, booking_id, event, status, letter):
    from .models import Booking

    item = db.session.get(Booking, booking_id)

    if item is None or not valid(item.email):
        return

    before, to = item.mailed_status or "", item.email.strip()

    if event != "new":
        # Осы арада статус қайта ауысты немесе бұл хат кетіп қойған
        if (item.status or "") != status or before == event:
            return

        taken = (
            Booking.query
            .filter(Booking.id == booking_id,
                    db.func.coalesce(Booking.mailed_status, "") == before)
            .update({"mailed_status": event}, synchronize_session=False)
        )
        db.session.commit()

        if not taken:
            return
    else:
        db.session.rollback()      # хат кетіп жатқанда базаны ұстап тұрмаймыз

    values = {}

    try:
        send(to, *letter)
        note = "ok|" + datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception as error:
        log.warning("Бронь хаты кетпеді: %s", type(error).__name__)
        note = "error|" + explain(error)
        if event != "new":
            values["mailed_status"] = before      # статус қайта басылса, қайталанады

    values["mail_note"] = (event + "|" + note)[:240]
    Booking.query.filter_by(id=booking_id).update(values, synchronize_session=False)
    db.session.commit()
