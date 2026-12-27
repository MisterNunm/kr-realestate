"""시군구 codes that changed in 2026.

실거래가 uses today's codes, while other files may still use the old ones. Codes
in one group are treated as the same place, and the 동 name tells them apart.
"""

GROUPS = {
    "41590": ("41590", "41591", "41593", "41595", "41597"),  # 화성
    "28110": ("28110", "28140", "28125", "28155"),  # 중구, 동구 -> 제물포구, 영종구
    "28260": ("28260", "28275", "28290"),  # 서구 -> 서해구, 검단구
}
_GROUP = {code: group for group, codes in GROUPS.items() for code in codes}
OLD = {"41590", "28110", "28140", "28260"}  # replaced in 2026
SIDO = ("11", "28", "41")


def group(code):
    return _GROUP.get(code, code)
