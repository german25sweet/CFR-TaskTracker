"""Единые правила для реестра, карточки и базы."""
import re
from datetime import date, datetime

PPP, SED = "ППП", "СЭД"
DEC, ACT, MEMO = 101, 102, 14
SLOTS = {
    "decision_word": ("Решение", "Word"), "decision_pdf": ("Решение", "PDF"),
    "request_word": ("Запрос документов", "Word"), "request_pdf": ("Запрос документов", "PDF"),
    "act_word": ("Акт проверки", "Word"), "act_pdf": ("Акт проверки", "PDF"),
    "sed_in": ("Задание СЭД", ""), "sed_out": ("Итоговая записка", ""),
}
WAIT, RECEIVED, EXTRA = "waiting", "received", "extra"
RECEIPTS = {WAIT: "Ожидаются", RECEIVED: "Получены", EXTRA: "Ждём доп. док."}
NAMES = {
    1: "Решение составлено", 2: "Решение зарегистрировано в журнале",
    3: "Решение передано руководителю", DEC: "Подпись решения получена",
    4: "Письмо-запрос составлено", 5: "Запрос зарегистрирован в СЭД",
    6: "Подписанный запрос выгружен из СЭД", 7: "Решение и запрос направлены организации",
    8: "Акт документальной проверки составлен", 9: "Акт зарегистрирован в журнале",
    10: "Акт передан руководителю", ACT: "ЭП руководителя на акте получена",
    11: "Акт подписан исполнителем", 12: "Подписанный акт направлен организации",
    13: "Подписанный акт загружен в ЭВДГ", MEMO: "Итоговая служебная записка направлена",
}
NEED = {1: (), 2: (1,), 3: (2,), DEC: (3,), 4: (), 5: (DEC, 4), 6: (5,), 7: (6,),
        8: (7,), 9: (8,), 10: (9,), ACT: (10,), 11: (9,), 12: (ACT, 11), 13: (ACT, 11)}
REG_ERROR = "Введите 12 цифр регистрационного номера страхователя"
FIELDS = ("source", "name", "snils", "org", "reg", "start", "end", "due", "phone", "note")
STAGES = ("Подготовка решения", "Ждём подпись решения", "Подготовка запроса",
          "Запрос в СЭД", "Отправка запроса", "Ждём документы", "Подготовка акта",
          "Акт на подписи", "Осталась отправка акта", "Осталась ЭВДГ", "Доп. этапы", "Служебная записка", "Завершено")
DOC_STATES = ("Не указаны", "Не поступили", "Частично", "Получены", RECEIPTS[WAIT], RECEIPTS[EXTRA])


def identifier(text, reg=True):
    pattern = r"(?:[0-9]{12}|[0-9]{3}-[0-9]{3}-[0-9]{6})" if reg else (
        r"(?:[0-9]{11}|[0-9]{3}-[0-9]{3}-[0-9]{3} [0-9]{2})")
    if not re.fullmatch(pattern, text.strip()):
        raise ValueError(REG_ERROR if reg else "Введите 11 цифр СНИЛС")
    return re.sub("[- ]", "", text.strip())


def format_id(s, reg=True):
    cuts = [(3, "-"), (6, "-")] + ([] if reg else [(9, " ")])
    return "".join((dict(cuts).get(i, "") + c) for i, c in enumerate(s))


def iso(s):
    if not re.fullmatch(r"[0-9]{2}\.[0-9]{2}\.[0-9]{4}", s):
        raise ValueError("Введите дату в формате ДД.ММ.ГГГГ")
    try:
        return datetime.strptime(s, "%d.%m.%Y").date().isoformat()
    except ValueError:
        raise ValueError("Укажите существующую календарную дату")


def display(s):
    return ".".join(reversed(s[:10].split("-"))) if s else ""


def validate(data):
    t = {k: data.get(k, "").strip() for k in FIELDS}
    if t["source"] not in (PPP, SED):
        raise ValueError("Выберите источник задания")
    if not t["name"]:
        raise ValueError("Укажите ФИО гражданина")
    t["snils"] = identifier(t["snils"], False)
    t["reg"] = identifier(t["reg"])
    for k in ("start", "end", "due"):
        date.fromisoformat(t[k])
    if t["start"] > t["end"]:
        raise ValueError("Начало периода не может быть позже окончания")
    return t


def base_total(t):
    return 13 if t["source"] == PPP else 12


THEMES = ("Светлая", "Тёмная", "Шалфей и медь")


def routes(value, *, stored=False):
    if not isinstance(value, dict) or set(value) != {PPP, SED}:
        raise ValueError("Проверьте маршруты ППП и СЭД")
    result = {}
    for source, items in value.items():
        if not isinstance(items, list) or len(items) > 12:
            raise ValueError("Укажите до 12 дополнительных этапов для каждого источника")
        seen = {s.casefold() for i, s in NAMES.items() if i != MEMO or (not stored and source == SED)}
        result[source] = []
        for item in items:
            if not isinstance(item, str) or not 1 <= len(item.strip()) <= 64 or not item.isprintable():
                raise ValueError("Название этапа должно содержать от 1 до 64 печатных знаков")
            if item.strip().casefold() in seen:
                raise ValueError("В маршруте " + source + " повторяется название этапа")
            seen.add(item.strip().casefold())
            result[source].append(item.strip())
    return result


def extras(t):
    return dict(enumerate(t.get("routes", {}).get(t["source"], ()), 1001))


def name(t, step):
    return NAMES[step] if step in NAMES else extras(t)[step]


def numbered(t):
    steps = list(range(1, base_total(t) + 1))
    if t["source"] == SED and not t.get("legacy_sed"):
        steps.append(MEMO)
    return steps


def total(t):
    return len(numbered(t)) + len(extras(t))


def progress(t):
    return sum(i in t["marks"] for i in (*numbered(t), *extras(t)))


def graph(t):
    deps = {i: needs for i, needs in NEED.items() if i not in (12, 13)}
    for i in extras(t):
        deps[i] = (ACT, 11) if i == 1001 else (i-1,)
    for i in range(12, base_total(t) + 1):
        deps[i] = (*NEED[i], *extras(t))
    if MEMO in numbered(t):
        deps[MEMO] = (12,)
    return deps


def missing(t, step):
    deps = graph(t)
    if step not in deps:
        raise ValueError("Действие недоступно для этого задания")
    return [i for i in deps[step] if i not in t["marks"]]


def done(t):
    return all(i in t["marks"] for i in graph(t))


def cascade(t, step):
    affected = {step}
    order = graph(t)
    for i, deps in order.items():  # Родители в графе всегда описаны до потомков.
        if i in t["marks"] and affected.intersection(deps):
            affected.add(i)
    return [i for i in order if i in affected]


def documents(t):
    count, received = t["docs"], t["received"]
    state = 0 if not count else 1 if not received else 3 if received == count else 2
    return RECEIPTS.get(t.get("receipt"), DOC_STATES[state]), f"{received}/{count}"


def receipt_due(t):
    return t.get({WAIT: "initial_due", EXTRA: "extra_due"}.get(t.get("receipt"), ""), "")


def receipt_hint(t):
    deadline = receipt_due(t)
    if deadline:
        return ("Просрочено " if deadline < date.today().isoformat() else "До ") + display(deadline)
    if t.get("receipt"):
        return "От страхователя" if t["receipt"] == RECEIVED else "Срок не указан"
    return documents(t)[1].replace("/", " из ") if t["docs"] else "Статус на «Этапах»"


def stage(t):
    m = t["marks"]
    if 1 not in m:
        return STAGES[0], "Составить решение" if m else "Новое задание"
    if 3 not in m:
        return STAGES[0], "Регистрация" if 2 not in m else "Передать на подпись"
    if DEC not in m:
        return STAGES[1], "Ждём руководителя"
    if 4 not in m:
        return STAGES[2], "Составить письмо"
    if 6 not in m:
        return STAGES[3], "Ждём подпись" if 5 in m else "Регистрация"
    if 7 not in m:
        return STAGES[4], "Направить документы"
    if 8 not in m:
        if documents(t)[0] != DOC_STATES[3]:
            return STAGES[5], "Запрос направлен"
        return STAGES[6], "Документы получены"
    if 9 not in m:
        return STAGES[6], "Зарегистрировать акт"
    if ACT not in m or 11 not in m:
        return STAGES[7], ("Передать акт" if 10 not in m else "Ждём ЭП" if ACT not in m else "Подписать акт")
    for step, title in extras(t).items():
        if step not in m:
            return STAGES[10], title
    if 12 not in m:
        return STAGES[8], "Обе подписи есть"
    if not done(t) and t["source"] == SED:
        return STAGES[11], "Направить записку"
    if not done(t):
        return STAGES[9], "Акт уже направлен"
    return STAGES[-1], "Выполнено"


def days(t, today=None):
    if done(t):
        return None
    return (date.fromisoformat(t["due"]) - (today or date.today())).days


def next_step(t):
    return next((step for step, required in graph(t).items()
                 if step not in t["marks"] and all(i in t["marks"] for i in required)), None)


EN = "`qwertyuiop[]asdfghjkl;'zxcvbnm,."
RU = "ёйцукенгшщзхъфывапролджэячсмитьбю"
LAYOUT = str.maketrans(EN + RU, RU + EN)
SEPARATORS = re.compile(r"[\s\-‐‑‒–—―−\u00ad\u200b]+")


def matches(t, query):
    q = query.casefold().strip()
    for pattern in (q, q.translate(LAYOUT)):
        if any(pattern in t[k].casefold() for k in ("name", "org")):
            return True
    digits = SEPARATORS.sub("", q)
    return bool(digits and (digits in t["reg"] or digits in t["snils"]))
