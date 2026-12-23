# -*- coding: utf-8 -*-
"""
САЙТТЫ ТЕЗДЕТУ

1) once()   — бір бет ашылғанда базадан бір нәрсені екі рет сұрамаймыз.
              Сервер мен Neon базасы алыс: әр сұраныс ~0.1 секунд.
2) cached() — дайын бет файлға сақталады (instance/page_cache), келесі
              клиентке базасыз бірден беріледі. Бәріне ортақ, себебі
              бұл беттерде жеке дерек жоқ (басты бет, тур, орын).

Админкада бірдеңе сақталса, өшірілсе немесе бронь түссе — сақталған
беттер өздігінен тазаланады (clear), сондықтан өзгеріс бірден көрінеді.
Қолмен тазалау: instance/page_cache бумасын өшір немесе сайтты қайта қос.
"""

import hashlib
import os
import time
import uuid
from datetime import date

from flask import current_app, g, has_request_context, request

TTL = 6 * 60 * 60        # 6 сағат: базаны админкасыз өзгерткен жағдайға
MAX_FILES = 600          # дискі толып кетпесін


def once(key, load):
    """Тек GET сұранысында жадта ұстайды: сақтау кезінде ескі дерек қалмайды."""

    if not has_request_context() or request.method != "GET":
        return load()

    box = g.setdefault("_once", {})

    if key not in box:
        box[key] = load()

    return box[key]


def _folder():
    return os.path.join(current_app.instance_path, "page_cache")


def _stamp():
    try:
        with open(os.path.join(_folder(), "stamp"), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def clear():
    """Барлық сақталған бетті ескіртеді. Қате болса, сайт тоқтамайды."""

    try:
        folder = _folder()
        os.makedirs(folder, exist_ok=True)

        temp = os.path.join(folder, uuid.uuid4().hex + ".tmp")
        with open(temp, "w", encoding="utf-8") as f:
            f.write(uuid.uuid4().hex)
        os.replace(temp, os.path.join(folder, "stamp"))

        for name in os.listdir(folder):
            if name.endswith(".html"):
                try:
                    os.remove(os.path.join(folder, name))
                except OSError:
                    pass
    except OSError as error:
        print("page_cache.clear:", error)


def cached(base, build):
    """
    build() — HTML мәтінін қайтаратын функция.
    base    — сайттың мекенжайы (canonical сілтемелер соған тәуелді).
    """

    token = current_app.jinja_env.globals.get("csrf_token")

    # ?package=..., ?route=... — бөлек нұсқа, сақтамаймыз.
    # Формада жеке CSRF кілті пайда болса да ортақ бетке түспеуі керек.
    if (request.method != "GET" or request.query_string
            or (token and token())):
        return build()

    # белгі бетті жасамас БҰРЫН оқылады: осы арада админкада өзгеріс
    # болса, ескі бет жаңа белгімен сақталып қалмайды
    stamp = _stamp()

    if not stamp:
        return build()

    raw = "|".join([base, request.path, date.today().isoformat(), stamp])
    path = os.path.join(
        _folder(), hashlib.sha256(raw.encode("utf-8")).hexdigest() + ".html"
    )

    try:
        if time.time() - os.path.getmtime(path) < TTL:
            with open(path, encoding="utf-8", newline="") as f:
                return f.read()
    except OSError:
        pass

    html = build()

    try:
        if len(os.listdir(_folder())) < MAX_FILES:
            temp = path + "." + uuid.uuid4().hex + ".tmp"
            with open(temp, "w", encoding="utf-8", newline="") as f:
                f.write(html)
            os.replace(temp, path)
    except OSError as error:
        print("page_cache.save:", error)

    return html
