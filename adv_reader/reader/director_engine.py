from __future__ import annotations


EXPRESSION_KEYWORDS = {
    "smile": ("笑", "愉快", "轻松", "安心", "温和"),
    "thinking": ("想", "思考", "疑惑", "沉默", "犹豫"),
    "serious": ("问题", "失败", "必须", "危险", "紧张"),
    "surprised": ("突然", "意外", "惊讶", "没想到"),
}


def expression_for_text(text: str) -> str:
    for expression, keywords in EXPRESSION_KEYWORDS.items():
        if any(keyword in text for keyword in keywords):
            return expression
    return "normal"


def normalize_position(position: str | None) -> str:
    return position if position in {"left", "center", "right"} else "center"
