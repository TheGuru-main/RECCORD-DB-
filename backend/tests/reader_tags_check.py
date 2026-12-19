"""Reader tags check. Standard library only: runs in Termux with python3.

Run from the repo root: python3 backend/tests/reader_tags_check.py
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("reader_tags", ROOT / "backend/app/core/reader_tags.py")
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)

checks = {
    "naira amount": "amount" in rt.tag_text("Total ₦1,500"),
    "dollar amount": "amount" in rt.tag_text("Price $12.50"),
    "cedi amount": "amount" in rt.tag_text("GH₵ 40"),
    "shilling code amount": "amount" in rt.tag_text("KSh 1,200"),
    "CFA amount": "amount" in rt.tag_text("FCFA 2 500"),
    "yen and rupee": "amount" in rt.tag_text("¥ 900 and ₹ 300"),
    "currency code after the number": "amount" in rt.tag_text("20 EUR"),
    "currency word": "amount" in rt.tag_text("5000 naira"),
    "numeric date": "date" in rt.tag_text("Expires 12/03/2026"),
    "written English date": "date" in rt.tag_text("Served 14 February 2026"),
    "French written date": "date" in rt.tag_text("le 14 février 2026"),
    "German written date": "date" in rt.tag_text("3 März 2026"),
    "Portuguese written date": "date" in rt.tag_text("1 de março de 2026"),
    "Russian written date": "date" in rt.tag_text("5 января 2026"),
    "percent": rt.tag_text("All 20% off")["percent"] == ["20%"],
    "quantity": "measure" in rt.tag_text("Bag of rice 50kg"),
    "abbreviation Dr": "abbrev" in rt.tag_text("Dr Musa"),
    "abbreviation French Tél": "abbrev" in rt.tag_text("Tél. 0123"),
    "abbreviation Turkish Cad": "abbrev" in rt.tag_text("Atatürk Cad. 12"),
    "abbreviation is not a word inside a word": "abbrev" not in rt.tag_text("Stroll"),
    "email": rt.tag_text("mail info@shop.ng")["email"] == ["info@shop.ng"],
    "link": "link" in rt.tag_text("see https://example.com/menu"),
    "phone with ten or more digits": "phone" in rt.tag_text("Call +2348012345678"),
    "short numbers are not phones": "phone" not in rt.tag_text("Table 7"),
    "product code": "code" in rt.tag_text("Item SKU-1234 stock"),
    "barcode": "barcode" in rt.tag_text("Scan 5012345678900"),
    "plain words give no tags": rt.tag_text("Fresh bread today") == {},
    "empty text gives no tags": rt.tag_text("") == {},
    "duplicates are removed": rt.tag_text("20% and 20%")["percent"] == ["20%"],
    "labels exist for every class": all(k in rt.LABELS for k, _ in rt.PATTERNS),
}
for k, v in checks.items():
    print("PASS" if v else "FAIL", k)
print("ALL PASS" if all(checks.values()) else "SOME FAIL")
sys.exit(0 if all(checks.values()) else 1)
