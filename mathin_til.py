# -*- coding: utf-8 -*-
"""
ТУР МӘТІНІ — ҚАЛҒАН БЕС ТІЛ
===========================

mathin.py бұл файлды оқып, өз сөздіктеріне қосады. Бөлек тұрғаны
mathin.py тым ұзарып кетпеуі үшін.

Құрылымы әр тілде бірдей:
    head         — «Күндер бойынша бағдарлама» тақырыбы
    head_routes  — бір күндік турда «Таңдауға берілетін бағыттар»
    anchor       — «Бағаға не кіреді?» тақырыбы (қыстыру нүктесі)
    meeting      — «Тур қалай басталады?» бөлімі
    common       — барлық турға ортақ бөлімдер
    intro        — әр турдың кіріспесі
    days         — күндер бойынша бағдарлама
    desc         — қысқа сипаттама (meta description)
    extra        — турға тән қосымша бөлім
"""

TIL = {}


# ===========================================================================
#  ITALIANO
# ===========================================================================

TIL["it"] = {

    "head": "## Giorno per giorno",
    "head_routes": "## Itinerari a scelta",
    "anchor": "## Cosa è incluso?",

    "meeting": """## Come inizia il tour?

### 08:30 — aeroporto di Aktau
Ti accogliamo all'aeroporto internazionale di Aktau e ti portiamo al
punto di partenza della spedizione.

### 09:00 — hotel di Aktau
Gli ospiti alloggiati negli hotel di Aktau vengono presi direttamente
in hotel.

### Preparativi prima di partire
Quando il gruppo è al completo facciamo gli ultimi preparativi e
partiamo verso il deserto.""",

    "common": """## Cosa è incluso?

- Fuoristrada 4×4 attrezzato con autista-guida
- Notti in tenda: tende, materassini e sacchi a pelo sono nostri
- Tre pasti al giorno sul campo e acqua potabile
- Prelievo in hotel ad Aktau o in aeroporto e rientro
- Ingressi e tasse ambientali lungo l'itinerario

## Cosa non è incluso?

- Volo o treno per Aktau e ritorno
- Hotel ad Aktau prima e dopo il tour
- Spese personali

## Cosa portare?

- Scarpe chiuse e comode: intorno ci sono pietra e sabbia
- Giacca calda o pile: nel deserto fa 10–15 °C meno che ad Aktau
- Crema solare, cappello e occhiali da sole
- Contanti in tenge: lungo l'itinerario non ci sono negozi né bancomat
- Power bank: non c'è elettricità e quasi nessun segnale
- I tuoi farmaci, se ne prendi
- Macchina fotografica o telefono carico: qui c'è molto da fotografare

## Quando conviene venire nel Mangystau?

I tour partono tutto l'anno. Primavera e autunno sono i periodi più
comodi: giornate tiepide senza caldo eccessivo. D'estate partiamo
presto, così la parte lunga di strada si fa prima delle ore più calde.
D'inverno il deserto è silenzioso e vuoto e l'aria è limpida: è la
stagione migliore per fotografare, basta vestirsi più pesanti.

## Dove si dorme?

In un campo tende in mezzo alla steppa. Tende, materassini e sacchi a
pelo sono nostri, li montiamo e smontiamo noi. Cuciniamo sul posto:
tre pasti caldi al giorno. Lungo l'itinerario non ci sono docce né
elettricità, quindi conviene portare salviette umidificate e un power
bank.

## Quante persone viaggiano su un veicolo?

Fino a tre ospiti per fuoristrada. Se siete di più aggiungiamo un
secondo veicolo con il suo autista-guida: così ognuno mantiene il
posto al finestrino e lo spazio per i bagagli.

## Serve preparazione fisica?

No. La maggior parte del tempo si è in auto e nelle soste si fanno
brevi passeggiate su terreno pianeggiante. Nel programma non ci sono
salite lunghe. Il tour è adatto a famiglie con bambini e a ospiti
più anziani.

## C'è campo lungo l'itinerario?

Quasi mai. Il segnale compare solo vicino ai villaggi e nel deserto
non c'è internet. Avvisa prima i tuoi che sarai irraggiungibile. La
guida ha un collegamento satellitare per le emergenze.""",

    "intro": {
        "day1": "Un tour in jeep di un giorno nel Mangystau da Aktau è il "
                "modo più semplice per vedere la regione se hai un solo "
                "giorno libero. Si parte la mattina con un fuoristrada "
                "attrezzato e si rientra ad Aktau la sera. Non serve "
                "dormire nel deserto.\n\n"
                "L'itinerario lo scegli tu: cinque varianti, dai canyon e "
                "dalla distesa salata di Tuzbair alle rocce di Bozzhyra. "
                "Ognuna si percorre in una giornata.",

        "day2": "Un tour in jeep di due giorni nel Mangystau da Aktau è una "
                "breve spedizione da weekend con una notte in tenda. In due "
                "giorni vedi l'essenziale: la valle delle sfere di pietra di "
                "Torysh, il monte Sherkala, la Valle dei Castelli di Airakty "
                "e i panorami di Bozzhyra.\n\n"
                "È adatto a chi è arrivato ad Aktau per pochi giorni e vuole "
                "il deserto senza allungare il viaggio di una settimana.",

        "day3": "Il tour in jeep di tre giorni nel Mangystau da Aktau è il "
                "nostro itinerario più richiesto. Tre giorni, due notti in "
                "tenda e un giro completo dei luoghi principali della "
                "regione: Torysh, Sherkala, la Valle dei Castelli di "
                "Airakty, Bozzhyra e Kyzylkup.\n\n"
                "Tre giorni bastano per vedere Bozzhyra dall'alto e dal "
                "basso, e con luci diverse: all'alba e al tramonto le rocce "
                "sembrano tutt'altro posto.",

        "day4": "Il tour in jeep di quattro giorni nel Mangystau da Aktau va "
                "oltre l'itinerario classico. A Torysh, Sherkala e Bozzhyra "
                "si aggiungono la distesa salata bianca di Tuzbair con il "
                "suo arco di pietra, la moschea sotterranea di Karaman-Ata "
                "e le dune di Tuyesu.\n\n"
                "Quattro giorni non sono più una corsa: a ogni tappa c'è "
                "tempo per camminare e fotografare, non solo per scendere "
                "dall'auto.",

        "day5": "Il tour in jeep di cinque giorni nel Mangystau da Aktau è "
                "per chi vuole la regione intera e non una selezione. Cinque "
                "giorni, quattro notti, il nord e il sud della penisola: da "
                "Torysh e Sherkala a Bozzhyra, alle dune di Tuyesu e alla "
                "depressione di Karagiye.\n\n"
                "Nel programma c'è anche una fattoria di cammelli con "
                "prodotti locali: il Mangystau dove si vive e si lavora, "
                "quello che i visitatori di solito non vedono.",

        "day6": "Il grand tour di sei giorni nel Mangystau da Aktau è il "
                "programma più completo che organizziamo. Sei giorni nel "
                "deserto, cinque notti e luoghi che i tour brevi non "
                "raggiungono: la frana di Zhygylgan, Akespe, la gola di "
                "Karatau Baykisi, le dune di Senek.\n\n"
                "Una giornata intera è dedicata alla sola Bozzhyra: il "
                "panorama marziano, la Cresta del Drago e le Zanne, con "
                "alba e tramonto sulle rocce.",

        "day7": "La spedizione in jeep di sette giorni nel Mangystau da "
                "Aktau è il nostro itinerario più lungo. Sette giorni, sei "
                "notti in tenda e posti che in un fine settimana non si "
                "raggiungono: la depressione di Karynzharyk, la zona di "
                "Onere, le dune di Senek e una giornata intera a "
                "Bozzhyra.\n\n"
                "Una settimana dà quello che un tour breve non può dare: a "
                "Karatau Baykisi e a Tuzbayr arriviamo due volte, in giorni "
                "diversi e con luce diversa. Lo stesso posto non sembra più "
                "lo stesso.",
    },

    "days": {
        "day1": [
            ("Ybykty-Sai — Tuzbair",
             "Il canyon di Ybykty-Sai, poi la distesa salata bianca di "
             "Tuzbair con le sue falesie calcaree e l'arco di pietra."),
            ("Torysh — Tuzbair",
             "La valle delle sfere di pietra di Torysh, poi Tuzbair. Con la "
             "pioggia la discesa verso la distesa salata è chiusa e "
             "cambiamo itinerario sul posto."),
            ("Karamsai — Shakpak-Ata — Torysh — Kokala — Sherkala — Airakty",
             "La variante più ricca: il canyon di Karamsai, la moschea "
             "sotterranea di Shakpak-Ata scavata in una falesia di gesso "
             "sopra il Caspio, Torysh, Kokala, il monte Sherkala e la Valle "
             "dei Castelli di Airakty."),
            ("Ybykty-Sai — Kyzylkup — Bozzhyra",
             "Dal canyon di Ybykty-Sai alle colline a strisce di Kyzylkup e "
             "poi alle rocce di Bozzhyra."),
            ("Kyzylkup — Bokty — Bozzhyra",
             "Kyzylkup, il monte Bokty e Bozzhyra in un giorno. Con la "
             "pioggia il monte Bokty non si visita."),
        ],
        "day2": [
            ("Giorno 1. Aktau — Karamsai — Shakpak-Ata — Torysh — Sherkala — Airakty",
             "Ti veniamo a prendere in hotel ad Aktau o in aeroporto. Prima "
             "tappa il canyon di Karamsai, poi la moschea sotterranea di "
             "Shakpak-Ata scavata nella falesia sopra il Caspio. Si prosegue "
             "per la valle di Torysh con le sue migliaia di sfere di pietra, "
             "una sosta a Kokala e il monte Sherkala. Campo nella Valle dei "
             "Castelli di Airakty."),
            ("Giorno 2. Bozzhyra — Bokty — Kyzylkup — Aktau",
             "Al mattino raggiungiamo Bozzhyra per i punti panoramici "
             "principali e le rocce bianche. Poi il monte Bokty, una "
             "piramide a strisce in mezzo alla steppa, e Kyzylkup con i suoi "
             "strati rossi e bianchi. Rientro ad Aktau in serata."),
        ],
        "day3": [
            ("Giorno 1. Aktau — Karamsai — Shakpak-Ata — Torysh — Sherkala — Airakty",
             "Incontro in hotel o in aeroporto ad Aktau. Il canyon di "
             "Karamsai, la moschea sotterranea di Shakpak-Ata, la valle "
             "delle sfere di pietra di Torysh, una sosta a Kokala e il monte "
             "Sherkala. La giornata finisce nella Valle dei Castelli di "
             "Airakty, dove montiamo il campo."),
            ("Giorno 2. Airakty — Bozzhyra",
             "Breve passeggiata mattutina e panorami su Airakty. Dopo "
             "colazione si va a Bozzhyra: il panorama marziano, la Cresta "
             "del Drago e la parte bassa della valle. Pranzo sul campo tra "
             "le rocce e notte in tenda."),
            ("Giorno 3. Bozzhyra — Bokty — Kyzylkup — Aktau",
             "Dopo colazione proseguiamo lungo il panorama di Bozzhyra e i "
             "suoi punti di osservazione, poi il monte Bokty e gli strati "
             "colorati di Kyzylkup. Dopo pranzo, strada verso Aktau."),
        ],
        "day4": [
            ("Giorno 1. Aktau — Karamsai — Shakpak-Ata — Torysh — Sherkala — Airakty",
             "Incontro con l'autista-guida in hotel o all'aeroporto di "
             "Aktau. Il canyon di Karamsai e la moschea sotterranea di "
             "Shakpak-Ata, poi la valle delle sfere di Torysh e Kokala. Nel "
             "pomeriggio il monte Sherkala e la Valle dei Castelli di "
             "Airakty."),
            ("Giorno 2. Airakty — Tuzbair — Karaman-Ata — Ybykty-Sai",
             "Panorama mattutino su Airakty, poi la distesa salata di "
             "Tuzbair con le sue pianure bianche e l'arco di pietra. Si "
             "prosegue per la necropoli e la moschea sotterranea di "
             "Karaman-Ata, sera nel canyon di Ybykty-Sai sotto le stelle."),
            ("Giorno 3. Ybykty-Sai — Bozzhyra — Kyzylkup",
             "Da Ybykty-Sai verso Bozzhyra: il panorama marziano, la Cresta "
             "del Drago e la valle bassa. La giornata si chiude nella zona "
             "di Kyzylkup, che chiamano il tiramisù del Mangystau."),
            ("Giorno 4. Kyzylkup — Bokty — Tuyesu — Aktau",
             "Mattina a Kyzylkup, poi il monte Bokty con i suoi panorami e "
             "le dune di Tuyesu per una breve passeggiata e qualche foto. "
             "Dopo pranzo rientro ad Aktau."),
        ],
        "day5": [
            ("Giorno 1. Aktau — Karamsai — Shakpak-Ata — Torysh — Sherkala — Airakty",
             "Incontro ad Aktau. Il canyon di Karamsai, la moschea "
             "sotterranea di Shakpak-Ata, la valle delle sfere di Torysh, "
             "Kokala e il monte Sherkala. Cena e notte nella Valle dei "
             "Castelli di Airakty."),
            ("Giorno 2. Airakty — Tuzbair",
             "Passeggiata mattutina ad Airakty, poi la distesa salata di "
             "Tuzbair con le pianure bianche e l'arco di pietra. Cena e "
             "notte al campo."),
            ("Giorno 3. Karaman-Ata — Ybykty-Sai — Kyzylkup",
             "La necropoli e la moschea sotterranea di Karaman-Ata, poi il "
             "canyon di Ybykty-Sai con le sue pareti porose. La giornata "
             "finisce tra le colline rosse e bianche di Kyzylkup."),
            ("Giorno 4. Kyzylkup — Bokty — Bozzhyra",
             "Mattina a Kyzylkup, poi il monte Bokty e la strada verso "
             "Bozzhyra: panorama marziano e Cresta del Drago. Campo sotto "
             "le rocce."),
            ("Giorno 5. Bozzhyra — Tuyesu — Karagiye — Aktau",
             "Si parte dal punto panoramico sulle Zanne di Bozzhyra, poi le "
             "dune di Tuyesu e una fattoria di cammelli con prodotti "
             "locali. Sulla via del ritorno sosta alla depressione di "
             "Karagiye e rientro ad Aktau."),
        ],
        "day6": [
            ("Giorno 1. Aktau — Zhygylgan — Karamsai — Shakpak-Ata",
             "Incontro ad Aktau, poi la voragine di Zhygylgan, la Terra "
             "Caduta, la gola di Karamsai e la moschea sotterranea di "
             "Shakpak-Ata. Notte al campo."),
            ("Giorno 2. Akespe — Torysh — Kokala — Sherkala — Airakty",
             "Dopo colazione si va verso Akespe, poi la valle di Torysh con "
             "le sue sfere di pietra giganti. Attraverso Kokala fino al "
             "monte Sherkala e alla Valle dei Castelli di Airakty."),
            ("Giorno 3. Karatau Baykisi — Tuzbair",
             "La gola di Karatau Baykisi, con una passeggiata e qualche foto "
             "tra le formazioni rocciose, poi la distesa salata di Tuzbair e "
             "le sue pianure bianche incorniciate da falesie calcaree."),
            ("Giorno 4. Senek — Bokty — Kyzylkup",
             "Le dune di Senek, poi il monte Bokty, la piramide a strisce "
             "che si alza sulla steppa, e infine Kyzylkup con i suoi strati "
             "geologici rossi e bianchi."),
            ("Giorno 5. Una giornata intera a Bozzhyra",
             "Tutto il giorno a Bozzhyra: il panorama marziano, la Cresta "
             "del Drago e il punto panoramico sulle Zanne, sopra le falesie. "
             "Campo tende vicino alle rocce: le albe migliori "
             "dell'itinerario sono qui."),
            ("Giorno 6. Ybykty-Sai — Karaman-Ata — Aktau",
             "Il canyon di Ybykty-Sai, poi la moschea sotterranea e la "
             "necropoli di Karaman-Ata con le ultime soste fotografiche "
             "della spedizione, e la strada di rientro ad Aktau."),
        ],
        "day7": [
            ("Giorno 1. Aktau — Akespe — Torysh — Kokala — Sherkala — Airakty",
             "Ti veniamo a prendere in hotel o all'aeroporto di Aktau. La "
             "costa di Akespe, poi la valle di Torysh per una passeggiata "
             "tra le concrezioni sferiche lasciate dall'antico oceano "
             "Tetide. Attraverso Kokala fino al monte Sherkala e notte "
             "nella Valle dei Castelli di Airakty."),
            ("Giorno 2. Onere — Karynzharyk",
             "Dopo colazione si parte per la zona di Onere, passeggiata tra "
             "le formazioni rocciose. Poi la depressione di Karynzharyk: "
             "una conca enorme di falesie di gesso e pendii colorati. "
             "Passeggiate, fotografia e notte a Karynzharyk."),
            ("Giorno 3. Karatau Baykisi — Tuzbayr",
             "La gola di Karatau Baykisi con passeggiata e foto, poi la "
             "distesa salata di Tuzbayr: una pianura bianca incorniciata da "
             "falesie calcaree. Panorami dall'alto e discesa nella parte "
             "bassa. Notte a Tuzbayr."),
            ("Giorno 4. Dune di Senek — Bokty — Kyzylkup",
             "Passeggiata e fotografia tra le dune di sabbia di Senek. Poi "
             "il monte Bokty, la piramide a strisce raffigurata sulla "
             "banconota da 1000 tenge, e la zona di Kyzylkup con le sue "
             "colline a strati rossi e bianchi. Notte a Kyzylkup."),
            ("Giorno 5. Bozzhyra: panorama marziano — Cresta del Drago — Zanne",
             "Una giornata intera a Bozzhyra. Panorami alto, medio e basso: "
             "il panorama marziano, la Cresta del Drago e la terrazza sulle "
             "Zanne del Drago, sopra falesie di cento metri. Campo sotto le "
             "rocce: le albe più belle dell'itinerario."),
            ("Giorno 6. Karatau Baykisi — Tuzbayr",
             "Torniamo alla gola di Karatau Baykisi e a Tuzbayr per vederli "
             "con un'altra luce: più tempo per camminare, l'arco di pietra e "
             "le foto tra le falesie bianche. Notte a Tuzbayr."),
            ("Giorno 7. Ybykty-Sai — Karaman-Ata — Aktau",
             "Le ultime tappe dell'itinerario: il canyon di Ybykty-Sai, poi "
             "la moschea sotterranea e la necropoli di Karaman-Ata. "
             "Passeggiate e fotografia, dopo pranzo strada verso Aktau con "
             "arrivo in serata."),
        ],
    },

    "desc": {
        "day1": "Tour in jeep di un giorno nel Mangystau da Aktau: cinque "
                "itinerari a scelta — Bozzhyra, Tuzbair, Torysh, Kyzylkup. "
                "Partenza al mattino, rientro in serata.",
        "day2": "Tour in jeep di due giorni nel Mangystau da Aktau: Torysh, "
                "Sherkala, la Valle dei Castelli di Airakty e Bozzhyra. Una "
                "notte in tenda, pasti e attrezzatura inclusi.",
        "day3": "Tour in jeep di tre giorni nel Mangystau da Aktau: Torysh, "
                "Sherkala, Airakty, Bozzhyra dall'alto e dal basso, "
                "Kyzylkup. Due notti in tenda, pasti inclusi.",
        "day4": "Tour in jeep di quattro giorni nel Mangystau da Aktau: "
                "Tuzbair, Karaman-Ata, Bozzhyra, Kyzylkup e le dune di "
                "Tuyesu. Tre notti in tenda, pasti inclusi.",
        "day5": "Tour in jeep di cinque giorni nel Mangystau da Aktau: "
                "l'intera penisola da Torysh a Bozzhyra, le dune di Tuyesu "
                "e la depressione di Karagiye. Quattro notti in tenda.",
        "day6": "Grand tour di sei giorni nel Mangystau da Aktau: Zhygylgan, "
                "Akespe, Tuzbair e una giornata intera a Bozzhyra. Cinque "
                "notti in tenda, pasti e attrezzatura inclusi.",
        "day7": "Spedizione in jeep di sette giorni nel Mangystau da Aktau: "
                "Karynzharyk, Onere, le dune di Senek e una giornata intera "
                "a Bozzhyra. Sei notti in tenda, pasti inclusi.",
    },

    "extra": {
        "day7": """## Cosa si può aggiungere a pagamento?

- Notte in hotel o in yurta al posto della tenda
- Guida di lingua inglese
- Riprese con drone
- Doccia e servizi igienici al campo""",
    },
}


# ===========================================================================
#  中文
# ===========================================================================

TIL["zh"] = {

    "head": "## 每日行程",
    "head_routes": "## 可选线路",
    "anchor": "## 费用包含什么？",

    "meeting": """## 行程如何开始？

### 08:30 — 阿克套机场
我们在阿克套国际机场迎接您，并送您前往探险出发点。

### 09:00 — 阿克套市区酒店
住在阿克套酒店的客人，我们直接到酒店接。

### 出发前的准备
人员到齐后做最后准备，随即向沙漠出发。""",

    "common": """## 费用包含什么？

- 配备齐全的四驱越野车及司机兼向导
- 帐篷住宿：帐篷、防潮垫与睡袋均由我们提供
- 每日三餐（野外烹制）与饮用水
- 阿克套酒店或机场接送，行程结束后送回
- 沿途门票与生态保护费

## 费用不包含什么？

- 往返阿克套的机票或火车票
- 行程前后在阿克套的住宿
- 个人消费

## 需要带什么？

- 包头的舒适鞋子，沿途多为碎石与沙地
- 保暖外套或抓绒衣：沙漠比阿克套低 10–15 °C
- 防晒霜、帽子与墨镜
- 坚戈现金：沿途没有商店和取款机
- 充电宝：野外没有电源，信号也极弱
- 常服药品，如有需要请自备
- 相机或充满电的手机，可拍的景色很多

## 什么季节适合来曼吉斯套？

全年均可成行。春秋最为舒适，白天温暖而不炎热。夏季我们清晨出发，
把长途路段安排在正午高温之前。冬季的沙漠安静空旷、空气通透，是最
适合拍摄的季节，只需多穿一些。

## 晚上住在哪里？

住在草原中的帐篷营地。帐篷、防潮垫与睡袋由我们提供并负责搭建收拾。
三餐在营地现做。沿途没有淋浴和电源，建议携带湿巾与充电宝。

## 一辆车坐几个人？

每辆四驱车最多三位客人。人数更多时我们会增加一辆车并配备各自的
司机兼向导，这样每人都能靠窗，行李也放得下。

## 需要体力基础吗？

不需要。大部分时间在车上，每个景点只是在平地短距离步行，行程中
没有长距离爬升。家庭带小孩或年长客人都适合参加。

## 路上有手机信号吗？

几乎没有。只有靠近村庄时才有信号，沙漠里没有网络。请提前告知家人
您将暂时失联。向导配有卫星通讯设备以应对紧急情况。""",

    "intro": {
        "day1": "从阿克套出发的曼吉斯套一日越野之旅，是您只有一天空闲时最"
                "简单的选择。清晨乘四驱越野车出发，傍晚返回阿克套，不必在"
                "沙漠过夜。\n\n"
                "线路由您选择：共五条，从峡谷、图兹拜尔盐沼到博兹吉拉的"
                "悬崖，每一条都能在一天内走完。",
        "day2": "从阿克套出发的曼吉斯套两日越野之旅，是一次周末短途探险，"
                "在帐篷中住一晚。两天即可看到精华：托雷什石球谷、舍尔卡拉"
                "山、艾拉克特城堡谷与博兹吉拉全景。\n\n"
                "适合只在阿克套停留数日、又想进沙漠看看的旅客。",
        "day3": "从阿克套出发的曼吉斯套三日越野之旅是我们最受欢迎的线路。"
                "三天两夜帐篷住宿，完整走访本地区的主要景点：托雷什、"
                "舍尔卡拉、艾拉克特城堡谷、博兹吉拉与克兹尔库普。\n\n"
                "三天足以从上方与下方、在不同光线下看博兹吉拉——日出与"
                "日落时的岩壁判若两地。",
        "day4": "从阿克套出发的曼吉斯套四日越野之旅走得比常规线路更远。"
                "在托雷什、舍尔卡拉与博兹吉拉之外，还加入了带天然石拱的"
                "图兹拜尔白色盐沼、卡拉曼阿塔地下清真寺与图耶苏沙丘。\n\n"
                "四天不再匆忙：每个景点都有时间步行与拍摄，而不只是下车"
                "看一眼。",
        "day5": "从阿克套出发的曼吉斯套五日越野之旅，适合想完整而非挑选式"
                "游览本地区的旅客。五天四夜，走遍半岛南北：从托雷什、"
                "舍尔卡拉到博兹吉拉、图耶苏沙丘与卡拉吉耶洼地。\n\n"
                "行程中还包括一处骆驼农场与当地特产——这是游客通常看不到"
                "的、人们真实生活劳作的曼吉斯套。",
        "day6": "从阿克套出发的曼吉斯套六日豪华之旅是我们最完整的行程。"
                "沙漠中六天五夜，前往短途行程无法抵达的地方：日格尔甘塌陷"
                "地、阿克斯佩、卡拉套拜基西峡谷与谢涅克沙丘。\n\n"
                "其中整整一天只留给博兹吉拉：火星全景、龙脊与龙牙，岩壁上"
                "的日出与日落。",
        "day7": "从阿克套出发的曼吉斯套七日越野探险是我们最长的线路。"
                "七天六夜帐篷住宿，前往周末行程无法抵达之处：卡伦扎雷克"
                "洼地、奥内雷、谢涅克沙丘，以及在博兹吉拉的整整一天。\n\n"
                "一周能给你短途行程给不了的东西：卡拉套拜基西与图兹拜尔"
                "我们会在不同的日子、不同的光线下造访两次，同一个地方会"
                "完全不同。",
    },

    "days": {
        "day1": [
            ("伊贝克提赛 — 图兹拜尔",
             "伊贝克提赛峡谷，随后前往带石灰岩崖与天然石拱的图兹拜尔白色"
             "盐沼。"),
            ("托雷什 — 图兹拜尔",
             "托雷什石球谷，之后前往图兹拜尔。雨天不下到盐沼底部，会就地"
             "调整线路。"),
            ("卡拉姆赛 — 沙克帕克阿塔 — 托雷什 — 科卡拉 — 舍尔卡拉 — 艾拉克特",
             "内容最丰富的一条：卡拉姆赛峡谷、里海之上白垩崖中开凿的"
             "沙克帕克阿塔地下清真寺、托雷什、科卡拉、舍尔卡拉山与"
             "艾拉克特城堡谷。"),
            ("伊贝克提赛 — 克兹尔库普 — 博兹吉拉",
             "由伊贝克提赛峡谷前往克兹尔库普的条纹山丘，再到博兹吉拉"
             "岩壁。"),
            ("克兹尔库普 — 博克特 — 博兹吉拉",
             "一天之内走完克兹尔库普、博克特山与博兹吉拉。雨天不前往"
             "博克特山。"),
        ],
        "day2": [
            ("第 1 天：阿克套 — 卡拉姆赛 — 沙克帕克阿塔 — 托雷什 — 舍尔卡拉 — 艾拉克特",
             "我们到阿克套的酒店或机场接您。首站卡拉姆赛峡谷，随后是里海"
             "之上白垩崖中的沙克帕克阿塔地下清真寺。继续前往遍布数千颗"
             "圆形石球的托雷什谷，在科卡拉短暂停留，再到舍尔卡拉山。"
             "夜宿艾拉克特城堡谷。"),
            ("第 2 天：博兹吉拉 — 博克特 — 克兹尔库普 — 阿克套",
             "上午前往博兹吉拉的主要观景点与白色岩壁。之后是草原中的"
             "条纹金字塔博克特山，以及红白分层的克兹尔库普。傍晚返回"
             "阿克套。"),
        ],
        "day3": [
            ("第 1 天：阿克套 — 卡拉姆赛 — 沙克帕克阿塔 — 托雷什 — 舍尔卡拉 — 艾拉克特",
             "在阿克套的酒店或机场集合。卡拉姆赛峡谷、沙克帕克阿塔地下"
             "清真寺、巨型石球遍布的托雷什谷、科卡拉停留与舍尔卡拉山。"
             "当天在艾拉克特城堡谷扎营。"),
            ("第 2 天：艾拉克特 — 博兹吉拉",
             "清晨在艾拉克特短距离漫步并欣赏全景。早餐后前往博兹吉拉："
             "火星全景、龙脊与谷地下部。在岩壁间野餐午饭，夜宿营地。"),
            ("第 3 天：博兹吉拉 — 博克特 — 克兹尔库普 — 阿克套",
             "早餐后继续沿博兹吉拉全景与各观景点游览，之后前往博克特山"
             "与克兹尔库普的彩色岩层。午餐后返回阿克套。"),
        ],
        "day4": [
            ("第 1 天：阿克套 — 卡拉姆赛 — 沙克帕克阿塔 — 托雷什 — 舍尔卡拉 — 艾拉克特",
             "在阿克套酒店或机场与司机兼向导会合。卡拉姆赛峡谷与"
             "沙克帕克阿塔地下清真寺，之后是托雷什石球谷与科卡拉。"
             "午后前往舍尔卡拉山与艾拉克特城堡谷。"),
            ("第 2 天：艾拉克特 — 图兹拜尔 — 卡拉曼阿塔 — 伊贝克提赛",
             "清晨在艾拉克特观景，之后前往带白色平原与天然石拱的图兹拜尔"
             "盐沼。继续前往卡拉曼阿塔墓地与地下清真寺，傍晚在伊贝克提赛"
             "峡谷露天扎营。"),
            ("第 3 天：伊贝克提赛 — 博兹吉拉 — 克兹尔库普",
             "由伊贝克提赛前往博兹吉拉：火星全景、龙脊与谷地下部。当天"
             "在被称为曼吉斯套提拉米苏的克兹尔库普结束。"),
            ("第 4 天：克兹尔库普 — 博克特 — 图耶苏 — 阿克套",
             "上午游览克兹尔库普，之后是视野开阔的博克特山与图耶苏沙丘，"
             "短暂漫步与拍摄。午餐后返回阿克套。"),
        ],
        "day5": [
            ("第 1 天：阿克套 — 卡拉姆赛 — 沙克帕克阿塔 — 托雷什 — 舍尔卡拉 — 艾拉克特",
             "在阿克套集合。卡拉姆赛峡谷、沙克帕克阿塔地下清真寺、托雷什"
             "石球谷、科卡拉与舍尔卡拉山。在艾拉克特城堡谷晚餐并过夜。"),
            ("第 2 天：艾拉克特 — 图兹拜尔",
             "清晨在艾拉克特漫步，之后前往带白色平原与天然石拱的图兹拜尔"
             "盐沼。营地晚餐并过夜。"),
            ("第 3 天：卡拉曼阿塔 — 伊贝克提赛 — 克兹尔库普",
             "卡拉曼阿塔墓地与地下清真寺，之后是岩壁多孔的伊贝克提赛"
             "峡谷。当天在克兹尔库普的红白山丘间结束。"),
            ("第 4 天：克兹尔库普 — 博克特 — 博兹吉拉",
             "上午游览克兹尔库普，之后前往博克特山，再驶向博兹吉拉："
             "火星全景与龙脊。在岩壁下扎营。"),
            ("第 5 天：博兹吉拉 — 图耶苏 — 卡拉吉耶 — 阿克套",
             "从博兹吉拉龙牙观景台开始，之后是图耶苏沙丘与供应当地特产的"
             "骆驼农场。返程途中在卡拉吉耶洼地停留，随后返回阿克套。"),
        ],
        "day6": [
            ("第 1 天：阿克套 — 日格尔甘 — 卡拉姆赛 — 沙克帕克阿塔",
             "在阿克套集合，之后前往被称为「坠落之地」的日格尔甘塌陷地、"
             "卡拉姆赛峡谷与沙克帕克阿塔地下清真寺。夜宿营地。"),
            ("第 2 天：阿克斯佩 — 托雷什 — 科卡拉 — 舍尔卡拉 — 艾拉克特",
             "早餐后前往阿克斯佩方向，之后是巨型石球遍布的托雷什谷。经"
             "科卡拉前往舍尔卡拉山与艾拉克特城堡谷。"),
            ("第 3 天：卡拉套拜基西 — 图兹拜尔",
             "在卡拉套拜基西峡谷的岩层间漫步拍摄，之后前往图兹拜尔盐沼，"
             "石灰岩崖环抱着它的白色平原。"),
            ("第 4 天：谢涅克 — 博克特 — 克兹尔库普",
             "谢涅克沙丘，之后是高耸于草原之上的条纹金字塔博克特山，"
             "最后是拥有红白地质层的克兹尔库普。"),
            ("第 5 天：在博兹吉拉的一整天",
             "整日停留博兹吉拉：火星全景、龙脊与悬崖之上的龙牙观景台。"
             "在岩壁旁的帐篷营地过夜——整条线路最美的日出就在这里。"),
            ("第 6 天：伊贝克提赛 — 卡拉曼阿塔 — 阿克套",
             "伊贝克提赛峡谷，之后是卡拉曼阿塔地下清真寺与墓地，这是本次"
             "探险最后的拍摄点，随后返回阿克套。"),
        ],
        "day7": [
            ("第 1 天：阿克套 — 阿克斯佩 — 托雷什 — 科卡拉 — 舍尔卡拉 — 艾拉克特",
             "我们到阿克套的酒店或机场接您。阿克斯佩海岸，之后在托雷什谷"
             "漫步，这里遍布古特提斯洋留下的球状结核。经科卡拉前往"
             "舍尔卡拉山，夜宿艾拉克特城堡谷。"),
            ("第 2 天：奥内雷 — 卡伦扎雷克",
             "早餐后前往奥内雷，在岩层间漫步。之后是卡伦扎雷克洼地：由"
             "白垩悬崖与彩色坡地构成的巨大盆地。步行、拍摄，夜宿"
             "卡伦扎雷克。"),
            ("第 3 天：卡拉套拜基西 — 图兹拜尔",
             "在卡拉套拜基西峡谷漫步拍摄，之后前往图兹拜尔盐沼：石灰岩崖"
             "环抱的白色平原。先看全景，再下到底部。夜宿图兹拜尔。"),
            ("第 4 天：谢涅克沙丘 — 博克特 — 克兹尔库普",
             "在谢涅克沙丘漫步拍摄。之后是 1000 坚戈纸币上的条纹金字塔"
             "博克特山，以及拥有红白分层山丘的克兹尔库普。夜宿"
             "克兹尔库普。"),
            ("第 5 天：博兹吉拉：火星全景 — 龙脊 — 龙牙",
             "在博兹吉拉停留一整天。上、中、下三处全景：火星全景、龙脊，"
             "以及百米悬崖之上的龙牙观景台。在岩壁下扎营——整条线路最美"
             "的日出就在这里。"),
            ("第 6 天：卡拉套拜基西 — 图兹拜尔",
             "再次前往卡拉套拜基西峡谷与图兹拜尔，在不同光线下重新欣赏："
             "更多步行时间、天然石拱与白色悬崖间的拍摄。夜宿图兹拜尔。"),
            ("第 7 天：伊贝克提赛 — 卡拉曼阿塔 — 阿克套",
             "线路最后的几站：伊贝克提赛峡谷，之后是卡拉曼阿塔地下清真寺"
             "与墓地。漫步与拍摄，午餐后返回阿克套，傍晚抵达。"),
        ],
    },

    "desc": {
        "day1": "阿克套出发的曼吉斯套一日越野之旅：五条线路任选——博兹吉拉、"
                "图兹拜尔、托雷什、克兹尔库普。清晨出发，傍晚返回。",
        "day2": "阿克套出发的曼吉斯套两日越野之旅：托雷什、舍尔卡拉、"
                "艾拉克特城堡谷与博兹吉拉。帐篷住宿一晚，含餐食与装备。",
        "day3": "阿克套出发的曼吉斯套三日越野之旅：托雷什、舍尔卡拉、"
                "艾拉克特，从上下两侧看博兹吉拉，以及克兹尔库普。帐篷两晚，"
                "含餐食。",
        "day4": "阿克套出发的曼吉斯套四日越野之旅：图兹拜尔、卡拉曼阿塔、"
                "博兹吉拉、克兹尔库普与图耶苏沙丘。帐篷三晚，含餐食。",
        "day5": "阿克套出发的曼吉斯套五日越野之旅：从托雷什到博兹吉拉走遍"
                "半岛，另含图耶苏沙丘与卡拉吉耶洼地。帐篷四晚。",
        "day6": "阿克套出发的曼吉斯套六日豪华之旅：日格尔甘、阿克斯佩、"
                "图兹拜尔，并在博兹吉拉停留整日。帐篷五晚，含餐食与装备。",
        "day7": "阿克套出发的曼吉斯套七日越野探险：卡伦扎雷克、奥内雷、"
                "谢涅克沙丘，并在博兹吉拉停留整日。帐篷六晚，含餐食。",
    },

    "extra": {
        "day7": """## 可另行付费添加的服务？

- 以酒店或毡房住宿替代帐篷
- 英语向导
- 无人机航拍
- 营地淋浴与卫生间""",
    },
}
