# -*- coding: utf-8 -*-
"""
МАРШРУТ АТАУЛАРЫ — ИТАЛИЯН, ФРАНЦУЗ, ПОЛЯК, ЖАПОН
=================================================

marshrut.py осы файлды оқып, TITLES сөздігіне қосады.
Реті TITLES-тегімен бірдей болуы керек.

Жер-су атаулары латын жазулы тілдерде өзгермейді (Aktau,
Bozzhyra) — тек сипаттайтын сөздер аударылады: шатқал, тау,
барқандар, панорама. Жапоншада бәрі катаканаға көшеді.
"""

TITLES_EXTRA = {

    "day1": [
        {"it": "Ybykty-Sai — Tuzbair",
         "fr": "Ybykty-Sai — Tuzbair",
         "pl": "Ybykty-Sai — Tuzbair",
         "ja": "ウビクティ・サイ — トゥズバイル"},
        {"it": "Torysh (valle delle sfere di pietra) — Tuzbair",
         "fr": "Torysh (vallée des boules de pierre) — Tuzbair",
         "pl": "Torysh (dolina kamiennych kul) — Tuzbair",
         "ja": "トルィシュ（石球の谷）— トゥズバイル"},
        {"it": "Karamsai • Shakpak-Ata • Torysh • Kokala • Sherkala • Airakty",
         "fr": "Karamsai • Shakpak-Ata • Torysh • Kokala • Sherkala • Airakty",
         "pl": "Karamsai • Shakpak-Ata • Torysh • Kokala • Sherkala • Airakty",
         "ja": "カラムサイ • シャクパク・アタ • トルィシュ • ココラ • "
               "シェルカラ • アイラクティ"},
        {"it": "Ybykty-Sai • Kyzylkup (Tiramisù) • Bozzhyra",
         "fr": "Ybykty-Sai • Kyzylkup (Tiramisu) • Bozzhyra",
         "pl": "Ybykty-Sai • Kyzylkup (Tiramisu) • Bozzhyra",
         "ja": "ウビクティ・サイ • クズルクプ（ティラミス）• ボズジラ"},
        {"it": "Kyzylkup (canyon Tiramisù) • monte Bokty • Bozzhyra",
         "fr": "Kyzylkup (canyon Tiramisu) • mont Bokty • Bozzhyra",
         "pl": "Kyzylkup (kanion Tiramisu) • góra Bokty • Bozzhyra",
         "ja": "クズルクプ（ティラミス渓谷）• ボクティ山 • ボズジラ"},
    ],

    "day2": [
        {"it": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • "
               "SHERKALA • AIRAKTY",
         "fr": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • "
               "SHERKALA • AIRAKTY",
         "pl": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • "
               "SHERKALA • AIRAKTY",
         "ja": "アクタウ • カラムサイ • シャクパク・アタ • トルィシュ • "
               "ココラ • シェルカラ • アイラクティ"},
        {"it": "BOZZHYRA (2 PUNTI PANORAMICI ALTI) • BOKTY • "
               "KYZYLKUP (TIRAMISÙ)",
         "fr": "BOZZHYRA (2 BELVÉDÈRES HAUTS) • BOKTY • KYZYLKUP (TIRAMISU)",
         "pl": "BOZZHYRA (2 GÓRNE PUNKTY) • BOKTY • KYZYLKUP (TIRAMISU)",
         "ja": "ボズジラ（上部展望2か所）• ボクティ • クズルクプ"
               "（ティラミス）"},
    ],

    "day3": [
        {"it": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • "
               "SHERKALA • AIRAKTY",
         "fr": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • "
               "SHERKALA • AIRAKTY",
         "pl": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • "
               "SHERKALA • AIRAKTY",
         "ja": "アクタウ • カラムサイ • シャクパク・アタ • トルィシュ • "
               "ココラ • シェルカラ • アイラクティ"},
        {"it": "AIRAKTY • BOZZHYRA",
         "fr": "AIRAKTY • BOZZHYRA",
         "pl": "AIRAKTY • BOZZHYRA",
         "ja": "アイラクティ • ボズジラ"},
        {"it": "PANORAMA DI BOZZHYRA • BOKTY • KYZYLKUP • AKTAU",
         "fr": "PANORAMA DE BOZZHYRA • BOKTY • KYZYLKUP • AKTAU",
         "pl": "PANORAMA BOZZHYRY • BOKTY • KYZYLKUP • AKTAU",
         "ja": "ボズジラ全景 • ボクティ • クズルクプ • アクタウ"},
    ],

    "day4": [
        {"it": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • "
               "SHERKALA • AIRAKTY",
         "fr": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • "
               "SHERKALA • AIRAKTY",
         "pl": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • "
               "SHERKALA • AIRAKTY",
         "ja": "アクタウ • カラムサイ • シャクパク・アタ • トルィシュ • "
               "ココラ • シェルカラ • アイラクティ"},
        {"it": "AIRAKTY • TUZBAIR • KARAMAN-ATA • YBYKTY-SAI",
         "fr": "AIRAKTY • TUZBAIR • KARAMAN-ATA • YBYKTY-SAI",
         "pl": "AIRAKTY • TUZBAIR • KARAMAN-ATA • YBYKTY-SAI",
         "ja": "アイラクティ • トゥズバイル • カラマン・アタ • "
               "ウビクティ・サイ"},
        {"it": "YBYKTY-SAI • BOZZHYRA (PANORAMI ALTO E BASSO) • KYZYLKUP",
         "fr": "YBYKTY-SAI • BOZZHYRA (PANORAMAS HAUT ET BAS) • KYZYLKUP",
         "pl": "YBYKTY-SAI • BOZZHYRA (PANORAMY GÓRNA I DOLNA) • KYZYLKUP",
         "ja": "ウビクティ・サイ • ボズジラ（上部・下部展望）• クズルクプ"},
        {"it": "KYZYLKUP • BOKTY • TUYESU (DUNE DI SABBIA) • AKTAU",
         "fr": "KYZYLKUP • BOKTY • TUYESU (DUNES DE SABLE) • AKTAU",
         "pl": "KYZYLKUP • BOKTY • TUYESU (WYDMY) • AKTAU",
         "ja": "クズルクプ • ボクティ • トゥイェス砂丘 • アクタウ"},
    ],

    "day5": [
        {"it": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • "
               "SHERKALA • AIRAKTY",
         "fr": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • "
               "SHERKALA • AIRAKTY",
         "pl": "AKTAU • KARAMSAI • SHAKPAK-ATA • TORYSH • KOKALA • "
               "SHERKALA • AIRAKTY",
         "ja": "アクタウ • カラムサイ • シャクパク・アタ • トルィシュ • "
               "ココラ • シェルカラ • アイラクティ"},
        {"it": "AIRAKTY • TUZBAYR • CAMPO YURTE KOGEZ",
         "fr": "AIRAKTY • TUZBAYR • CAMP DE YOURTES KOGEZ",
         "pl": "AIRAKTY • TUZBAYR • OBÓZ JURT KOGEZ",
         "ja": "アイラクティ • トゥズバイル • コゲス・ユルタ村"},
        {"it": "CAMPO YURTE KOGEZ • KARAMAN-ATA • YBYKTY-SAI • KYZYLKUP",
         "fr": "CAMP DE YOURTES KOGEZ • KARAMAN-ATA • YBYKTY-SAI • KYZYLKUP",
         "pl": "OBÓZ JURT KOGEZ • KARAMAN-ATA • YBYKTY-SAI • KYZYLKUP",
         "ja": "コゲス・ユルタ村 • カラマン・アタ • ウビクティ・サイ • "
               "クズルクプ"},
        {"it": "KYZYLKUP • BOKTY • BOZZHYRA (2 PANORAMI ALTI + PUNTO BASSO)",
         "fr": "KYZYLKUP • BOKTY • BOZZHYRA (2 PANORAMAS HAUTS + POINT BAS)",
         "pl": "KYZYLKUP • BOKTY • BOZZHYRA (2 PANORAMY GÓRNE + PUNKT DOLNY)",
         "ja": "クズルクプ • ボクティ • ボズジラ（上部展望2か所＋下部）"},
        {"it": "BOZZHYRA • TUYESU (DUNE DI SABBIA) • AKTAU",
         "fr": "BOZZHYRA • TUYESU (DUNES DE SABLE) • AKTAU",
         "pl": "BOZZHYRA • TUYESU (WYDMY) • AKTAU",
         "ja": "ボズジラ • トゥイェス砂丘 • アクタウ"},
    ],

    "day6": [
        {"it": "AKTAU • ZHYGYLGAN • KARAMSAI • SHAKPAK-ATA",
         "fr": "AKTAU • ZHYGYLGAN • KARAMSAI • SHAKPAK-ATA",
         "pl": "AKTAU • ZHYGYLGAN • KARAMSAI • SHAKPAK-ATA",
         "ja": "アクタウ • ジグルガン • カラムサイ • シャクパク・アタ"},
        {"it": "AKESPE • TORYSH • KOKALA • SHERKALA • AIRAKTY",
         "fr": "AKESPE • TORYSH • KOKALA • SHERKALA • AIRAKTY",
         "pl": "AKESPE • TORYSH • KOKALA • SHERKALA • AIRAKTY",
         "ja": "アケスペ • トルィシュ • ココラ • シェルカラ • アイラクティ"},
        {"it": "KARATAU BAYKISI • TUZBAIR",
         "fr": "KARATAU BAYKISI • TUZBAIR",
         "pl": "KARATAU BAYKISI • TUZBAIR",
         "ja": "カラタウ・バイキシ • トゥズバイル"},
        {"it": "SENEK (DUNE DI SABBIA) • BOKTY • KYZYLKUP",
         "fr": "SENEK (DUNES DE SABLE) • BOKTY • KYZYLKUP",
         "pl": "SENEK (WYDMY) • BOKTY • KYZYLKUP",
         "ja": "セネク砂丘 • ボクティ • クズルクプ"},
        {"it": "BOZZHYRA: PANORAMA MARZIANO • CRESTA DEL DRAGO • "
               "ZANNE DEL DRAGO",
         "fr": "BOZZHYRA : PANORAMA MARTIEN • CRÊTE DU DRAGON • "
               "CROCS DU DRAGON",
         "pl": "BOZZHYRA: PANORAMA MARSJAŃSKA • GRZBIET SMOKA • KŁY SMOKA",
         "ja": "ボズジラ：火星のパノラマ • 竜の背 • 竜の牙"},
        {"it": "YBYKTY-SAI • KARAMAN-ATA • AKTAU",
         "fr": "YBYKTY-SAI • KARAMAN-ATA • AKTAU",
         "pl": "YBYKTY-SAI • KARAMAN-ATA • AKTAU",
         "ja": "ウビクティ・サイ • カラマン・アタ • アクタウ"},
    ],
}


# Бір күндіктің екі ескертпесі
DESCRIPTIONS_EXTRA = {

    "day1": {
        2: {"it": "Con la pioggia non scendiamo nella parte bassa di "
                  "Tuzbair.",
            "fr": "Par temps de pluie, nous ne descendons pas dans la "
                  "partie basse de Tuzbair.",
            "pl": "Przy deszczu nie schodzimy na dół do Tuzbair.",
            "ja": "雨天時はトゥズバイルの底部までは降りません。"},
        5: {"it": "Con la pioggia non visitiamo il monte Bokty.",
            "fr": "Par temps de pluie, nous ne visitons pas le mont Bokty.",
            "pl": "Przy deszczu nie jedziemy na górę Bokty.",
            "ja": "雨天時はボクティ山には向かいません。"},
    },
}
