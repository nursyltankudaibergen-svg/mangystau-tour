#!/usr/bin/env bash
#
# ============================================================
#  MANGYSTAU TOUR — СЕРВЕРДІ БАПТАУ
# ============================================================
#
#  Қалай іске қосу (серверде, ubuntu пайдаланушысымен):
#
#      sudo bash baptau.sh
#
#  Домен сервердің IP-іне бағытталған соң, SSL сертификатын алу:
#
#      sudo bash baptau.sh ssl
#
#  Кейін кодты жаңарту (GitHub-қа push жасаған сайын):
#
#      sudo bash baptau.sh zhanart
#
#  Скрипт қайта-қайта жүргізуге болады: бар нәрсені қайта
#  орнатпайды, жоғын ғана қосады.
#
# ============================================================

set -euo pipefail

# ------------------------------------------------------------
#  БАПТАУЛАР
# ------------------------------------------------------------

ATAU="mangystau"
DOMEN="mangystautour.kz"
REPO="https://github.com/nursyltankudaibergen-svg/mangystau-tour.git"

QOLDANUSHY="ubuntu"
BUMA="/home/${QOLDANUSHY}/mangystau-tour"
PORT="8000"

# Gunicorn жұмысшылары: 2 ядро × 1 + 1
ZHUMYSSHY="3"


# ------------------------------------------------------------
#  КӨМЕКШІЛЕР
# ------------------------------------------------------------

SARY="\033[33m"; ZHASYL="\033[32m"; QYZYL="\033[31m"; BOS="\033[0m"

taqyryp() {
    echo
    echo -e "${SARY}=== $* ===${BOS}"
}

zharaydy() { echo -e "  ${ZHASYL}✓${BOS} $*"; }
qate()     { echo -e "  ${QYZYL}✗${BOS} $*"; }

root_pa() {
    if [ "$(id -u)" -ne 0 ]; then
        qate "sudo арқылы жүргізіңіз:  sudo bash baptau.sh"
        exit 1
    fi
}


# ------------------------------------------------------------
#  1. ЖҮЙЕЛІК ПАКЕТТЕР
# ------------------------------------------------------------

paketter() {
    taqyryp "Жүйелік пакеттер"

    export DEBIAN_FRONTEND=noninteractive

    apt-get update -qq
    apt-get install -y -qq \
        python3 python3-venv python3-pip \
        git nginx ufw curl ca-certificates

    zharaydy "python3, git, nginx орнатылды"
}


# ------------------------------------------------------------
#  2. КОД
# ------------------------------------------------------------

kod() {
    taqyryp "Код"

    if [ -d "${BUMA}/.git" ]; then
        sudo -u "${QOLDANUSHY}" git -C "${BUMA}" pull --ff-only
        zharaydy "GitHub-тан жаңартылды"
    else
        sudo -u "${QOLDANUSHY}" git clone "${REPO}" "${BUMA}"
        zharaydy "GitHub-тан көшірілді: ${BUMA}"
    fi

    # nginx статикалық файлдарға кіре алуы үшін
    chmod 755 "/home/${QOLDANUSHY}"
}


# ------------------------------------------------------------
#  3. PYTHON ОРТАСЫ
# ------------------------------------------------------------

orta() {
    taqyryp "Python ортасы"

    if [ ! -d "${BUMA}/.venv" ]; then
        sudo -u "${QOLDANUSHY}" python3 -m venv "${BUMA}/.venv"
        zharaydy "виртуалды орта жасалды"
    fi

    sudo -u "${QOLDANUSHY}" "${BUMA}/.venv/bin/pip" install -q --upgrade pip wheel

    if [ -f "${BUMA}/requirements.txt" ]; then
        sudo -u "${QOLDANUSHY}" "${BUMA}/.venv/bin/pip" install -q -r "${BUMA}/requirements.txt"
        zharaydy "requirements.txt орнатылды"
    fi

    # Серверде міндетті екеуі — тізімде болмаса да
    sudo -u "${QOLDANUSHY}" "${BUMA}/.venv/bin/pip" install -q \
        gunicorn python-dotenv psycopg2-binary

    zharaydy "gunicorn, python-dotenv, psycopg2 орнатылды"
}


# ------------------------------------------------------------
#  4. .env ТЕКСЕРУ
# ------------------------------------------------------------

kilt() {
    taqyryp "Құпия кілттер (.env)"

    if [ -s "${BUMA}/.env" ]; then
        zharaydy ".env орнында"
        return 0
    fi

    echo
    qate ".env файлы жоқ — онсыз база мен Telegram жұмыс істемейді."
    echo
    echo "  Оны ӨЗ КОМПЬЮТЕРІҢІЗДЕН жіберіңіз. Жаңа PowerShell терезесінде:"
    echo
    echo "      cd C:\\Users\\sulta\\Downloads\\Mangystau-Tour-Flask-Admin\\Mangystau-Tour-Flask-Admin"
    echo "      scp .env ${QOLDANUSHY}@\$(hostname -I | awk '{print \$1}'):${BUMA}/.env"
    echo
    echo "  Сосын осы скриптті қайта жүргізіңіз:"
    echo
    echo "      sudo bash baptau.sh"
    echo
    exit 1
}


# ------------------------------------------------------------
#  5. WSGI КІРУ НҮКТЕСІ
# ------------------------------------------------------------
#  Gunicorn run.py-ды емес, осыны шақырады. Себебі .env файлы
#  міндетті түрде оқылуы керек, ал ол run.py ішінде болуы мүмкін.

wsgi() {
    taqyryp "WSGI"

    cat > "${BUMA}/wsgi.py" <<'PYTHON'
# -*- coding: utf-8 -*-
"""Gunicorn осы файлды шақырады.

.env-ті ең алдымен оқимыз: DATABASE_URL, CLOUDINARY_URL және
Telegram кілттері қолданба құрылғанға дейін орнында болуы керек.
"""

import os

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

from app import create_app  # noqa: E402

app = create_app()
PYTHON

    chown "${QOLDANUSHY}:${QOLDANUSHY}" "${BUMA}/wsgi.py"
    zharaydy "wsgi.py жазылды"
}


# ------------------------------------------------------------
#  6. SYSTEMD ҚЫЗМЕТІ
# ------------------------------------------------------------

qyzmet() {
    taqyryp "Қызмет (systemd)"

    cat > "/etc/systemd/system/${ATAU}.service" <<SERVICE
[Unit]
Description=Mangystau Tour (Flask + gunicorn)
After=network.target

[Service]
User=${QOLDANUSHY}
Group=${QOLDANUSHY}
WorkingDirectory=${BUMA}
Environment=PYTHONUNBUFFERED=1
ExecStart=${BUMA}/.venv/bin/gunicorn \\
    --workers ${ZHUMYSSHY} \\
    --bind 127.0.0.1:${PORT} \\
    --timeout 120 \\
    --access-logfile - \\
    --error-logfile - \\
    wsgi:app
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
SERVICE

    systemctl daemon-reload
    systemctl enable --now "${ATAU}"
    systemctl restart "${ATAU}"

    sleep 3

    if systemctl is-active --quiet "${ATAU}"; then
        zharaydy "қызмет жұмыс істеп тұр (127.0.0.1:${PORT})"
    else
        qate "қызмет іске қосылмады. Себебі:"
        echo
        journalctl -u "${ATAU}" -n 30 --no-pager
        exit 1
    fi
}


# ------------------------------------------------------------
#  7. NGINX
# ------------------------------------------------------------

web() {
    taqyryp "Nginx"

    cat > "/etc/nginx/sites-available/${ATAU}" <<NGINX
server {
    listen 80;
    listen [::]:80;

    server_name ${DOMEN} www.${DOMEN};

    # Админкадан сурет пен видео жүктеледі
    client_max_body_size 200m;

    # Статиканы nginx өзі береді — Python-ға жүк түспейді
    location /static/ {
        alias ${BUMA}/app/static/;
        access_log off;
        expires 7d;
    }

    location / {
        proxy_pass http://127.0.0.1:${PORT};

        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;

        proxy_read_timeout 120s;
        proxy_send_timeout 120s;
    }
}
NGINX

    ln -sf "/etc/nginx/sites-available/${ATAU}" "/etc/nginx/sites-enabled/${ATAU}"
    rm -f /etc/nginx/sites-enabled/default

    nginx -t
    systemctl reload nginx

    zharaydy "nginx бапталды"
}


# ------------------------------------------------------------
#  8. ЭКРАН (ufw)
# ------------------------------------------------------------

ot() {
    taqyryp "Желі экраны"

    ufw allow OpenSSH >/dev/null
    ufw allow 'Nginx Full' >/dev/null
    ufw --force enable >/dev/null

    zharaydy "22, 80, 443 ашық — қалғаны жабық"
}


# ------------------------------------------------------------
#  9. SSL
# ------------------------------------------------------------

ssl() {
    root_pa
    taqyryp "SSL сертификаты"

    local ip
    ip="$(curl -4 -s --max-time 10 https://api.ipify.org || true)"

    local dns
    dns="$(getent ahostsv4 "${DOMEN}" | head -1 | awk '{print $1}' || true)"

    echo "  Сервердің IP : ${ip:-белгісіз}"
    echo "  Домен көрсетіп тұр: ${dns:-әлі ешқайда}"

    if [ -n "${ip}" ] && [ -n "${dns}" ] && [ "${ip}" != "${dns}" ]; then
        echo
        qate "Домен әлі осы серверге бағытталмаған."
        echo "    DNS жаңаруы бірнеше сағат алуы мүмкін — кейінірек қайталаңыз:"
        echo "        sudo bash baptau.sh ssl"
        exit 1
    fi

    apt-get install -y -qq certbot python3-certbot-nginx

    certbot --nginx \
        -d "${DOMEN}" -d "www.${DOMEN}" \
        --non-interactive --agree-tos --redirect \
        --register-unsafely-without-email

    systemctl reload nginx

    zharaydy "https://${DOMEN} дайын"
    echo "  Сертификат өзі жаңарып тұрады (certbot.timer)."
}


# ------------------------------------------------------------
#  ЖАҢАРТУ
# ------------------------------------------------------------

zhanart() {
    root_pa
    taqyryp "Жаңарту"

    sudo -u "${QOLDANUSHY}" git -C "${BUMA}" pull --ff-only

    sudo -u "${QOLDANUSHY}" "${BUMA}/.venv/bin/pip" install -q -r "${BUMA}/requirements.txt"

    systemctl restart "${ATAU}"
    sleep 2

    if systemctl is-active --quiet "${ATAU}"; then
        zharaydy "жаңартылды әрі қайта қосылды"
    else
        qate "қайта қосылмады:"
        journalctl -u "${ATAU}" -n 30 --no-pager
        exit 1
    fi
}


# ------------------------------------------------------------
#  БӘРІ
# ------------------------------------------------------------

barlygy() {
    root_pa

    echo
    echo "============================================================"
    echo "  MANGYSTAU TOUR — СЕРВЕРДІ БАПТАУ"
    echo "============================================================"

    paketter
    kod
    orta
    kilt
    wsgi
    qyzmet
    web
    ot

    local ip
    ip="$(curl -4 -s --max-time 10 https://api.ipify.org || echo '')"

    echo
    echo "============================================================"
    echo "  ДАЙЫН"
    echo "============================================================"
    echo
    echo "  Сайт қазір ашылады:   http://${ip:-46.247.40.145}"
    echo
    echo "  Келесі екі қадам:"
    echo
    echo "    1. Доменді осы IP-ге бағыттаңыз (ps.kz → DNS → A жазбасы)"
    echo "    2. DNS жаңарған соң SSL алыңыз:"
    echo
    echo "           sudo bash baptau.sh ssl"
    echo
    echo "  Пайдалы командалар:"
    echo
    echo "    sudo systemctl status ${ATAU}      — күйі"
    echo "    sudo journalctl -u ${ATAU} -f      — журналы"
    echo "    sudo bash baptau.sh zhanart        — кодты жаңарту"
    echo
}


case "${1:-barlygy}" in
    ssl)      ssl ;;
    zhanart)  zhanart ;;
    *)        barlygy ;;
esac