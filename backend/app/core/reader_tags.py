"""Data classes for text read from images. Pure logic.

Classes: currency amounts, dates (numeric and written in the alphabet-board languages),
percentages, quantities, abbreviations, emails, links, phones, barcodes and product codes.
A value is kept once, in order of appearance. Phone-like runs need at least ten digits.
"""

from __future__ import annotations

import re

CURRENCY_SYMBOLS = ["₦", "$", "€", "£", "¥", "₹", "₩", "₽", "₺", "₴", "₵", "₡", "₱", "₫", "₪", "₸", "₮", "₨",
                    "R$", "KSh", "GH₵", "FCFA", "CFA", "Fr", "Rs", "₲", "₭", "฿", "₼", "₾", "₿"]
CURRENCY_CODES = ["NGN", "USD", "EUR", "GBP", "GHS", "KES", "ZAR", "XOF", "XAF", "CNY", "JPY", "INR", "CAD",
                  "AUD", "CHF", "SEK", "NOK", "DKK", "PLN", "TRY", "RUB", "BRL", "MXN", "ZMW", "UGX", "TZS",
                  "EGP", "MAD", "AED", "SAR", "KRW", "ILS", "THB", "VND", "IDR", "MYR", "PHP", "SGD", "HKD"]
CURRENCY_WORDS = ["naira", "kobo", "cedi", "pesewa", "shilling", "dollar", "euro", "pound", "franc", "rand",
                  "dirham", "rupee", "yen", "yuan", "real", "reais", "rouble", "ruble", "lira"]

MONTHS = {
    "en": ["january", "february", "march", "april", "may", "june", "july", "august", "september",
           "october", "november", "december"],
    "fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
           "octobre", "novembre", "décembre"],
    "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
           "octubre", "noviembre", "diciembre"],
    "pt": ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
           "outubro", "novembro", "dezembro"],
    "de": ["januar", "februar", "märz", "april", "mai", "juni", "juli", "august", "september",
           "oktober", "november", "dezember"],
    "it": ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
           "ottobre", "novembre", "dicembre"],
    "nl": ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september",
           "oktober", "november", "december"],
    "tr": ["ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül",
           "ekim", "kasım", "aralık"],
    "sw": ["januari", "februari", "machi", "aprili", "mei", "juni", "julai", "agosti", "septemba",
           "oktoba", "novemba", "desemba"],
    "ru": ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября",
           "октября", "ноября", "декабря"],
    "el": ["ιανουαρίου", "φεβρουαρίου", "μαρτίου", "απριλίου", "μαΐου", "ιουνίου", "ιουλίου", "αυγούστου",
           "σεπτεμβρίου", "οκτωβρίου", "νοεμβρίου", "δεκεμβρίου"],
}

ABBREVIATIONS = {
    "en": ["Dr", "Mr", "Mrs", "Ms", "Prof", "No", "Qty", "Ltd", "Inc", "Co", "St", "Rd", "Ave", "Tel",
           "Fax", "Approx", "Dept", "Est", "Max", "Min", "Pkg", "Doz"],
    "fr": ["M", "Mme", "Mlle", "Tél", "Réf", "Qté", "Ste", "Av", "Bd", "Cie", "Fr", "Éts"],
    "es": ["Sr", "Sra", "Srta", "Dra", "Tel", "Cant", "Av", "Ud", "Uds", "Dpto"],
    "pt": ["Sr", "Sra", "Tel", "Qtd", "Av", "Rua", "Ltda", "Cx", "Un", "Dr"],
    "de": ["Hr", "Fr", "Str", "Nr", "Tel", "Stk", "Ust", "Dr", "Co"],
    "it": ["Sig", "Sig.ra", "Dott", "Via", "Tel", "Qtà", "Pz", "Spett"],
    "nl": ["Dhr", "Mevr", "Tel", "Str", "Nr", "Btw"],
    "tr": ["Bay", "Bayan", "Tel", "Cad", "Sok", "Mah", "Ltd", "Şti", "Adet"],
    "sw": ["Bw", "Bi", "Dkt", "Mh", "Sh", "Tsh"],
    "ru": ["ул", "д", "тел", "кол-во", "руб", "г"],
    "el": ["Τηλ", "κ", "Οδ"],
    "ha": ["Hon", "Dr"],
    "yo": ["Dr", "Mr", "Mrs"],
    "ig": ["Dr", "Mr", "Mrs"],
}

LABELS = {
    "amount": "Amount", "date": "Date", "percent": "Percent", "measure": "Quantity",
    "abbrev": "Abbreviation", "email": "Email", "link": "Link", "phone": "Phone",
    "barcode": "Barcode", "code": "Code",
}


def _alt(items: list) -> str:
    return "|".join(re.escape(x) for x in sorted(set(items), key=len, reverse=True))


_CUR = _alt(CURRENCY_SYMBOLS + CURRENCY_CODES)
_MONTH = _alt([m for months in MONTHS.values() for m in months])
_ABBR = _alt([a for lst in ABBREVIATIONS.values() for a in lst])

PATTERNS = [
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("link", re.compile(r"(?:https?://|www\.)\S+", re.I)),
    ("date", re.compile(
        r"\b\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}\b"
        r"|\b\d{4}-\d{2}-\d{2}\b"
        r"|\b\d{1,2}\s+(?:de\s+)?(?:" + _MONTH + r")\.?,?\s+(?:de\s+)?\d{2,4}\b", re.I)),
    ("amount", re.compile(
        r"(?:" + _CUR + r")\.?\s?\d[\d,.\s]*\d|(?:" + _CUR + r")\.?\s?\d"
        r"|\b\d[\d,.]*\s?(?:" + _CUR + r")\b"
        r"|\b\d[\d,.]*\s?(?:" + _alt(CURRENCY_WORDS) + r")s?\b", re.I)),
    ("percent", re.compile(r"\b\d+(?:[.,]\d+)?\s?%")),
    ("measure", re.compile(
        r"\b\d+(?:[.,]\d+)?\s?(?:kg|g|mg|t|l|ml|cl|cm|mm|m|km|cups?|bags?|pcs|pieces|units|tins?|bottles?|"
        r"sacks?|cartons?|packs?|dozens?|tsh|pkg|kgs|litres?|liters?)\b", re.I)),
    ("abbrev", re.compile(r"(?<![\w])(?:" + _ABBR + r")\.?(?![\w])")),
    ("phone", re.compile(r"\+?\d[\d\s\-]{8,16}\d")),
    ("barcode", re.compile(r"\b\d{8,14}\b")),
    ("code", re.compile(r"\b[A-Z]{2,}[\-_]?\d{2,}[A-Z0-9\-]*\b")),
]


def _keep(kind: str, value: str) -> bool:
    if kind == "phone":
        return sum(ch.isdigit() for ch in value) >= 10
    if kind == "abbrev":
        return len(value.rstrip(".")) >= 2
    return True


def tag_text(text: str) -> dict:
    """Returns {class: [values]} for every class that matched. Empty classes are left out."""
    out: dict = {}
    for kind, pattern in PATTERNS:
        seen: list = []
        for m in pattern.finditer(text or ""):
            value = m.group(0).strip()
            if value and _keep(kind, value) and value not in seen:
                seen.append(value)
        if seen:
            out[kind] = seen
    return out


_MONEY_RE = re.compile(r"(?:₦|\$|€|£|¥|GHS|KSh|FCFA|CFA|NGN|USD|EUR|GBP)?\s*([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{1,2})?|[0-9]+(?:\.[0-9]{1,2})?)")
_QTY_PRE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*[xX*]\s+(.+)$")
_QTY_SUF = re.compile(r"^(.+?)\s+[xX*]\s*(\d+(?:\.\d+)?)\s*$")
_SUMMARY = {
    "subtotal": ("subtotal", "sub total", "sub-total", "net amount"),
    "tax": ("vat", "tax", "service charge", "gst", "levy"),
    "discount": ("discount", "less", "promo", "rebate"),
    "grand_total": ("grand total", "total", "amount due", "balance due", "amount paid", "cash paid", "pos paid"),
}


def _money(token: str):
    m = _MONEY_RE.search(token or "")
    if not m:
        return None
    try:
        return round(float(m.group(1).replace(",", "")), 2)
    except ValueError:
        return None


def parse_receipt_slip(text: str) -> dict:
    """Structured items from a receipt or checkout slip. math_verified: subtotal + tax - discount matches the total."""
    raw = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    tags = tag_text(text)
    merchant = raw[0][:120] if raw else ""
    items, totals = [], {}
    for idx, line in enumerate(raw):
        low = line.lower()
        summary = next((k for k, aliases in _SUMMARY.items() if any(a in low for a in aliases)), None)
        amounts = [a for a in (_money(m.group(0)) for m in _MONEY_RE.finditer(line)) if a is not None]
        if summary and amounts:
            totals[summary] = amounts[-1]
            continue
        if idx == 0 or not amounts:
            continue
        line_total = amounts[-1]
        desc = _MONEY_RE.sub("", line).strip(" -:.\t")
        if len(desc) < 2:
            continue
        qty = 1.0
        pre, suf = _QTY_PRE.match(desc), _QTY_SUF.match(desc)
        if pre:
            qty, desc = float(pre.group(1)), pre.group(2).strip()
        elif suf:
            desc, qty = suf.group(1).strip(), float(suf.group(2))
        unit = round(line_total / qty, 2) if qty > 0 else line_total
        if len(amounts) >= 2 and qty > 1:
            unit = amounts[-2]
        items.append({"desc": desc[:120], "qty": qty, "unit_price": unit, "total": line_total})
    computed = round(sum(i["total"] for i in items), 2)
    subtotal = totals.get("subtotal", computed)
    tax = totals.get("tax", 0.0)
    discount = totals.get("discount", 0.0)
    expected = round(subtotal + tax - discount, 2)
    grand = totals.get("grand_total", expected)
    return {
        "merchant": merchant,
        "date": tags["date"][0] if tags.get("date") else None,
        "items": items,
        "subtotal": subtotal,
        "tax": tax,
        "discount": discount,
        "grand_total": grand,
        "math_verified": bool(items) and abs(grand - expected) <= 1.0,
        "tags": tags,
    }

