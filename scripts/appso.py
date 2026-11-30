"""Rendering vocabulary for appso-v2. All styling travels with the fragment."""
from html import escape
import re
from urllib.parse import urlsplit

VERSION = "<!-- TEMPLATE_VERSION: appso-v2 -->"
NEUTRAL = "background-color:rgba(127,127,127,0.08);border-radius:14px;"
CARD = NEUTRAL + "margin:26px 0;padding:14px;"
PHOTO = "display:block;height:auto;border-radius:14px;margin:0 auto;"
STYLES = {
    "root": ("div", "font-family:'PingFangSC-Light', 'PingFang SC', -apple-system, BlinkMacSystemFont, sans-serif;"
             "font-size:15px;line-height:27px;color:#222222;padding:0 14px;overflow-wrap:break-word;"),
    "paragraph": ("p", "margin:26px 0;font-size:15px;line-height:27px;"),
    "heading": ("h2", "margin:40px 0 18px;font-size:20px;line-height:29px;font-weight:600;"),
    "figure": ("section", "margin:30px 0;"),
    "photo": ("img", PHOTO + "width:100%;"),
    "illustration": ("img", PHOTO + "width:80%;"),
    "caption": ("p", "margin:8px 0 0;font-size:12px;color:#888888;text-align:left;"),
    "image_slot": ("section", "margin:26px 0;padding:18px 16px;border:1px dashed rgba(127,127,127,0.45);"
                   "background-color:rgba(127,127,127,0.05);border-radius:14px;text-align:left;"),
    "card": ("section", CARD),
    "tip": ("section", CARD + "border-left:3px solid #E86A24;"),
    "choice": ("section", CARD + "border:1px solid #E86A24;"),
    "codeblock": ("pre", CARD + "white-space:pre-wrap;overflow-wrap:anywhere;font-size:14px;line-height:22px;"),
    "source": ("section", "margin:26px 0;text-align:left;"),
    "name": ("p", "margin:0;text-align:left;"),
    "address": ("p", "margin:4px 0 0;text-align:left;overflow-wrap:anywhere;word-break:break-all;"),
    "byline": ("p", "margin:16px 0;font-size:12px;text-align:left;"),
    "list": ("ul", "margin:26px 0;padding-left:22px;"),
    "ordered": ("ol", "margin:26px 0;padding-left:22px;"),
    "item": ("li", "margin:6px 0;"),
    "strong": ("strong", ""),
    "code": ("code", ""),
}


def web_url(value):
    """Require a complete HTTP(S) address; the renderer never fetches it."""
    if not isinstance(value, str) or re.search(r"""[\s<>"\\\x00-\x1f]""", value):
        raise ValueError("网址需要完整的 HTTP(S) 地址，空格请编码。")
    parts = urlsplit(value)
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname or parts.username is not None:
        raise ValueError("只接受不带登录信息的 HTTP(S) 网址。")
    _ = parts.port  # Validate port syntax and range.
    return value


def element(role, content="", **attrs):
    tag, style = STYLES[role]
    if style:
        attrs = {"style": style, **attrs}
    attributes = "".join(f' {key}="{escape(value, quote=True)}"' for key, value in attrs.items())
    start = f"<{tag}{attributes}>"
    return start if tag == "img" else f"{start}{content}</{tag}>"
