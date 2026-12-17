from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta

from app.services.voice_task_matcher import normalize

_WEEKDAYS: dict[str, int] = {
    "الاثنين": 0, "الاتنين": 0, "اثنين": 0, "monday": 0, "mon": 0,
    "الثلاثاء": 1, "التلاتا": 1, "ثلاثاء": 1, "tuesday": 1, "tue": 1,
    "الاربعاء": 2, "اربعاء": 2, "wednesday": 2, "wed": 2,
    "الخميس": 3, "خميس": 3, "thursday": 3, "thu": 3,
    "الجمعه": 4, "جمعه": 4, "friday": 4, "fri": 4,
    "السبت": 5, "سبت": 5, "saturday": 5, "sat": 5,
    "الاحد": 6, "احد": 6, "sunday": 6, "sun": 6,
}

_MONTHS: dict[str, int] = {
    "يناير": 1, "كانون الثاني": 1, "january": 1, "jan": 1,
    "فبراير": 2, "شباط": 2, "february": 2, "feb": 2,
    "مارس": 3, "اذار": 3, "march": 3, "mar": 3,
    "ابريل": 4, "نيسان": 4, "april": 4, "apr": 4,
    "مايو": 5, "ايار": 5, "may": 5,
    "يونيو": 6, "حزيران": 6, "june": 6, "jun": 6,
    "يوليو": 7, "تموز": 7, "july": 7, "jul": 7,
    "اغسطس": 8, "اب": 8, "august": 8, "aug": 8,
    "سبتمبر": 9, "ايلول": 9, "september": 9, "sep": 9, "sept": 9,
    "اكتوبر": 10, "تشرين الاول": 10, "october": 10, "oct": 10,
    "نوفمبر": 11, "تشرين الثاني": 11, "november": 11, "nov": 11,
    "ديسمبر": 12, "كانون الاول": 12, "december": 12, "dec": 12,
}

_COUNTS: dict[str, int] = {
    "يوم": 1, "يومين": 2, "اسبوع": 1, "اسبوعين": 2, "شهر": 1, "شهرين": 2,
    "واحد": 1, "اثنين": 2, "تلاته": 3, "ثلاثه": 3, "اربعه": 4, "خمسه": 5,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
}


@dataclass(frozen=True)
class SpokenDate:
    value: date | None
    spoken: str
    options: tuple[date, ...] = ()

    @property
    def is_resolved(self) -> bool:
        return self.value is not None

    @property
    def is_ambiguous(self) -> bool:
        return self.value is None and bool(self.options)


def _next_weekday(today: date, weekday: int, *, allow_today: bool = False) -> date:
    ahead = (weekday - today.weekday()) % 7
    if ahead == 0 and not allow_today:
        ahead = 7
    return today + timedelta(days=ahead)


def _end_of_month(today: date) -> date:
    return today.replace(day=monthrange(today.year, today.month)[1])


def _add_months(today: date, months: int) -> date:
    month = today.month - 1 + months
    year = today.year + month // 12
    month = month % 12 + 1
    return date(year, month, min(today.day, monthrange(year, month)[1]))


def resolve_spoken_date(spoken: str | None, *, today: date | None = None) -> SpokenDate | None:
    if not spoken:
        return None
    today = today or date.today()
    text = normalize(spoken)
    if not text:
        return None

    explicit = _explicit_date(spoken, today) or _explicit_date(text, today)
    if explicit is not None:
        return SpokenDate(explicit, spoken.strip())

    for words, offset in (
        (("اليوم", "today"), 0),
        (("بكرا", "بكره", "غدا", "tomorrow"), 1),
        (("بعد بكرا", "بعد بكره", "بعد غد", "day after tomorrow"), 2),
    ):
        if any(word in text for word in words):
            resolved = today + timedelta(days=offset)
            if offset == 2 or not any(
                later in text for later in ("بعد بكرا", "بعد بكره", "بعد غد")
            ):
                return SpokenDate(resolved, spoken.strip())

    counted = _counted_offset(text, today)
    if counted is not None:
        return SpokenDate(counted, spoken.strip())

    weekday = _named_weekday(text)
    if weekday is not None:
        explicitly_next = any(
            word in text for word in ("الجاي", "الجايه", "القادم", "القادمه", "next")
        )
        if explicitly_next:
            return SpokenDate(_next_weekday(today, weekday), spoken.strip())
        upcoming = _next_weekday(today, weekday, allow_today=True)
        if upcoming == today:
            return SpokenDate(
                None, spoken.strip(), options=(today, today + timedelta(days=7))
            )
        return SpokenDate(upcoming, spoken.strip())

    if any(word in text for word in ("نهايه الاسبوع", "اخر الاسبوع", "end of the week", "weekend")):
        return SpokenDate(_next_weekday(today, 3, allow_today=True), spoken.strip())
    if any(word in text for word in ("الاسبوع الجاي", "الاسبوع القادم", "next week")):
        return SpokenDate(_next_weekday(today, 6), spoken.strip())
    if any(word in text for word in ("نهايه الشهر", "اخر الشهر", "end of the month")):
        return SpokenDate(_end_of_month(today), spoken.strip())
    if any(word in text for word in ("الشهر الجاي", "الشهر القادم", "next month")):
        return SpokenDate(_add_months(today, 1), spoken.strip())

    return None


def _named_weekday(text: str) -> int | None:
    for word, weekday in _WEEKDAYS.items():
        if re.search(rf"(?:^|\s|ال|ب|ل){re.escape(word)}(?:\s|$)", text):
            return weekday
    return None


def _counted_offset(text: str, today: date) -> date | None:
    if not any(word in text for word in ("بعد", "خلال", "in ", "within")):
        return None
    number = None
    found = re.search(r"\b(\d{1,3})\b", text)
    if found:
        number = int(found.group(1))
    if number is None:
        for word, count in _COUNTS.items():
            if re.search(rf"(?:^|\s){re.escape(word)}(?:\s|$)", text):
                number = count
                break
    if any(word in text for word in ("اسبوع", "اسابيع", "week")):
        unit_days = 7
        number = number if number is not None else (2 if "اسبوعين" in text else 1)
    elif any(word in text for word in ("شهر", "اشهر", "شهور", "month")):
        unit_days = 30
        number = number if number is not None else (2 if "شهرين" in text else 1)
    elif any(word in text for word in ("يوم", "ايام", "day")):
        unit_days = 1
        number = number if number is not None else (2 if "يومين" in text else 1)
    else:
        return None
    if number is None:
        return None
    if unit_days == 30:
        return _add_months(today, number)
    return today + timedelta(days=number * unit_days)


def _explicit_date(text: str, today: date) -> date | None:
    iso = re.search(r"\b(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})\b", text)
    if iso:
        try:
            return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        except ValueError:
            return None

    for name, month in _MONTHS.items():
        if name not in text:
            continue
        day = re.search(rf"\b(\d{{1,2}})\b(?=[^\d]*{re.escape(name)})", text) or re.search(
            rf"{re.escape(name)}[^\d]*(\d{{1,2}})\b", text
        )
        if not day:
            continue
        year = today.year
        found = re.search(r"\b(20\d{2})\b", text)
        if found:
            year = int(found.group(1))
        try:
            resolved = date(year, month, int(day.group(1)))
        except ValueError:
            return None
        if not found and resolved < today - timedelta(days=180):
            resolved = resolved.replace(year=year + 1)
        return resolved

    day_of_month = re.search(r"(?:يوم|day)\s+(\d{1,2})\b", text)
    if day_of_month:
        number = int(day_of_month.group(1))
        if 1 <= number <= 31:
            for candidate_month in (today, _add_months(today, 1)):
                length = monthrange(candidate_month.year, candidate_month.month)[1]
                if number <= length:
                    resolved = date(candidate_month.year, candidate_month.month, number)
                    if resolved >= today:
                        return resolved
            return None

    numeric = re.search(r"\b(\d{1,2})[/](\d{1,2})(?:[/](\d{2,4}))?\b", text)
    if numeric:
        day, month = int(numeric.group(1)), int(numeric.group(2))
        year = today.year
        if numeric.group(3):
            year = int(numeric.group(3))
            year += 2000 if year < 100 else 0
        try:
            return date(year, month, day)
        except ValueError:
            return None
    return None


_WEEKDAY_NAMES_AR = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")
_MONTH_NAMES_AR = (
    "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
    "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
)


def describe_date(value: date, *, language: str = "en") -> str:
    if language.startswith("ar"):
        return (
            f"{_WEEKDAY_NAMES_AR[value.weekday()]} "
            f"{value.day} {_MONTH_NAMES_AR[value.month - 1]}"
        )
    return value.strftime("%A %d %B").replace(" 0", " ")
