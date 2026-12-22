"""Default OCR dictionary, built from the alphabet index.

Each distinct character appears once. Its index is the alphabet index it was first placed at, so no
letter is duplicated for languages that share it (Latin letters used by several languages keep one entry).
Uppercase forms are case variants of the same index. Multi-character tokens (digraphs such as ch, gb)
are not dictionary entries; they are sequences of their characters. Digits and common punctuation map to
their own indices, with punctuation and space on OTHER.
"""

from __future__ import annotations

import importlib.util
import unicodedata
from pathlib import Path

_BOARDS = Path(__file__).with_name("boards.py")
_spec = importlib.util.spec_from_file_location("_boards_for_dictionary", _BOARDS)
b = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(b)

FACE_SYMBOLS = {"+": 1025, "−": 1026, "±": 1027, "∓": 1028, "×": 1029, "÷": 1030, "⋅": 1031, "·": 1032, "∘": 1033, "√": 1034, "∛": 1035, "∜": 1036, "∑": 1037, "∏": 1038, "∐": 1039, "∫": 1040, "∬": 1041, "∭": 1042, "∮": 1043, "∂": 1044, "∇": 1045, "∞": 1046, "≠": 1047, "≡": 1048, "≈": 1049, "≃": 1050, "≅": 1051, "≔": 1052, "≕": 1053, "<": 1054, ">": 1055, "≤": 1056, "≥": 1057, "≪": 1058, "≫": 1059, "∝": 1060, "∠": 1061, "∡": 1062, "⊥": 1063, "∥": 1064, "∦": 1065, "∣": 1066, "∤": 1067, "→": 1068, "←": 1069, "↔": 1070, "↑": 1071, "↓": 1072, "↦": 1073, "⟶": 1074, "⟵": 1075, "∈": 1076, "∉": 1077, "∋": 1078, "∌": 1079, "⊂": 1080, "⊃": 1081, "⊆": 1082, "⊇": 1083, "∪": 1084, "∩": 1085, "∖": 1086, "∅": 1087, "¬": 1088, "∧": 1089, "∨": 1090, "⊻": 1091, "⊼": 1092, "⊽": 1093, "∀": 1094, "∃": 1095, "∄": 1096, "⇒": 1097, "⇔": 1098, "⇐": 1099, "⊢": 1100, "⊨": 1101, "⊤": 1102, ";;&": 1103, ";&": 1104, ";;": 1105, ";": 1106, "&&": 1107, "||": 1108, "|&": 1109, ">>>": 1110, ">>": 1111, "<<<": 1112, "<<": 1113, ">&": 1114, "&>": 1115, "&>>": 1116, "<&": 1117, "<>": 1118, ">|": 1119, "$(": 1120, "${": 1121, "$((": 1122, "))=": 1123, "===": 1124, "!==": 1125, "==": 1126, "!=": 1127, "<=": 1128, ">=": 1129, "=>": 1130, "->": 1131, "<-": 1132, "::": 1133, "?.": 1134, "??=": 1135, "??": 1136, "&&=": 1137, "||=": 1138, "**=": 1139, "//=": 1140, "<<=": 1141, ">>=": 1142, ">>>=": 1143, "+=": 1144, "-=": 1145, "*=": 1146, "/=": 1147, "%=": 1148, "&=": 1149, "|=": 1150, "^=": 1151, "++": 1152, "--": 1153, "**": 1154, "//": 1155, "...": 1156, "..": 1157, "|>": 1158, "<|": 1159, ":=": 1160, "=": 1161, "-": 1162, "*": 1163, "/": 1164, "%": 1165, "^": 1166, "?": 1167, ":": 1168, ".": 1169, "@": 1170, "!": 1171, "#": 1172, "~": 1173, "`": 1174, "\\": 1175, "$": 1176, "&": 1177, "|": 1178, "(": 1179, ")": 1180, "[": 1181, "]": 1182, "{": 1183, "}": 1184, ",": 1185, "'": 1186, "\"": 1187, "<!--": 1188, "-->": 1189, "/*": 1190, "*/": 1191, "///": 1192, "##": 1193, "###": 1194, "__": 1195, "</": 1196, "/>": 1197, "\\d": 1198, "\\D": 1199, "\\w": 1200, "\\W": 1201, "\\s": 1202, "\\S": 1203, "\\b": 1204, "\\B": 1205, "\\A": 1206, "\\Z": 1207, "\\G": 1208, "(?:": 1209, "(?=": 1210, "(?!": 1211, "(?<=": 1212, "(?<!": 1213, "(?P<": 1214, "(?#": 1215, "!!": 1216, "?:": 1217, "<=>": 1218, "∴": 1219, "∵": 1220, "∼": 1221, "⊕": 1222, "⊗": 1223, "⊙": 1224, "⊞": 1225, "⊟": 1226, "⊠": 1227, "⊡": 1228, "∔": 1229, "∸": 1230, "∹": 1231, "∺": 1232, "∻": 1233, "∽": 1234, "∾": 1235, "≀": 1236, "≁": 1237, "≂": 1238, "≄": 1239, "≆": 1240, "≇": 1241, "≉": 1242, "≊": 1243, "≋": 1244, "≌": 1245, "≍": 1246, "≎": 1247, "≏": 1248, "≐": 1249, "≑": 1250, "≒": 1251, "≓": 1252, "≖": 1253, "≗": 1254, "≘": 1255, "≙": 1256, "≚": 1257, "≛": 1258, "≜": 1259, "≝": 1260, "≞": 1261, "≟": 1262, "⊣": 1263, "⊩": 1264, "⊪": 1265, "⊫": 1266, "⊬": 1267, "⊭": 1268, "⊮": 1269, "⊯": 1270, "⊰": 1271, "⊱": 1272, "⊲": 1273, "⊳": 1274, "⊴": 1275, "⊵": 1276, "⊶": 1277, "⊷": 1278, "⊸": 1279, "⊹": 1280, "⊺": 1281, "⋀": 1282, "⋁": 1283, "⋂": 1284, "⋃": 1285, "⋄": 1286, "⋆": 1287, "⋇": 1288, "⋈": 1289, "⋉": 1290, "⋊": 1291, "⋋": 1292, "⋌": 1293, "⋍": 1294, "⋎": 1295, "⋏": 1296, "⋐": 1297, "⋑": 1298, "⋒": 1299, "⋓": 1300, "⋔": 1301, "⋕": 1302, "⋖": 1303, "⋗": 1304, "⋘": 1305, "⋙": 1306, "⋚": 1307, "⋛": 1308, "⋜": 1309, "⋝": 1310, "⋞": 1311, "⋟": 1312, "⋠": 1313, "⋡": 1314, "⋢": 1315, "⋣": 1316, "⋤": 1317, "⋥": 1318, "⋦": 1319, "⋧": 1320, "⋨": 1321, "⋩": 1322, "⋪": 1323, "⋫": 1324, "⋬": 1325, "⋭": 1326, "⋮": 1327, "⋯": 1328, "⋰": 1329, "⋱": 1330}

PUNCTUATION = ".,;:!?()[]{}\"'-/&%@#$*+=<>"


def _n(ch: str) -> str:
    return unicodedata.normalize("NFC", ch)


def build() -> list:
    """Returns [(character, index)] sorted by index, one entry per character."""
    entries: dict = {}

    def add(ch: str, idx: int) -> None:
        ch = _n(ch)
        if len(ch) != 1:
            return
        if ch not in entries:
            entries[ch] = idx
        low = ch.lower()
        if low != ch and low not in entries:
            entries[low] = idx
        up = ch.upper()
        if up != ch and len(up) == 1 and up not in entries:
            entries[up] = idx

    for code, spec in b.BOARDS:
        for i, tok in enumerate(spec.split()):
            if len(tok) == 1:
                add(tok, b.BOARD_OFFSETS[code] + i)
    for lang, pairs in b.EXT_INDEX.items():
        for tok, idx in pairs:
            if len(tok) == 1:
                add(tok, idx)
    for d in range(10):
        entries[str(d)] = b.DIGIT_BASE + d
    for ch in PUNCTUATION:
        entries.setdefault(ch, b.OTHER_INDEX)
    next_class = max(i for _, i in entries.items()) + 1
    for key in sorted(FACE_SYMBOLS, key=lambda k: int(FACE_SYMBOLS[k])):
        ch = unicodedata.normalize("NFC", str(key))
        if len(ch) == 1 and ch not in entries:
            entries[ch] = next_class
            next_class += 1
    entries.setdefault(" ", b.OTHER_INDEX)

    return sorted(entries.items(), key=lambda kv: (kv[1], kv[0]))


def keys_text(items=None) -> str:
    items = items if items is not None else build()
    return "\n".join(ch for ch, _ in items) + "\n"


def charmap(items=None) -> dict:
    items = items if items is not None else build()
    return {ch: idx for ch, idx in items}
