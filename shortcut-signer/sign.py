#!/usr/bin/env python3
"""iOS Shortcut Signer - via HubSign API (RoutineHub)"""
import plistlib, json, sys, os
from urllib.request import Request, urlopen

HUBSIGN_URL = "https://hubsign.routinehub.services/sign"
HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": "cherri/1.0",
    "Origin": "https://routinehub.co",
    "Referer": "https://routinehub.co/",
}

def build_shortcut(name, actions, icon_color=4282601983, icon_glyph=61440):
    """Build a shortcut plist from a list of action dicts"""
    return {
        "WFWorkflowClientVersion": "3107.0.8.2",
        "WFWorkflowClientRelease": "22.1",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowTypes": ["NCWidget", "WatchKit"],
        "WFWorkflowIcon": {
            "WFWorkflowIconStartColor": icon_color,
            "WFWorkflowIconGlyphNumber": icon_glyph,
        },
        "WFWorkflowImportQuestions": [],
        "WFWorkflowInputContentItemClasses": ["WFAppStoreAppContentItem"],
        "WFWorkflowActions": actions,
    }

def sign(shortcut_plist, name="Untitled"):
    """Sign a shortcut plist via HubSign, returns signed binary"""
    xml = plistlib.dumps(shortcut_plist, fmt=plistlib.FMT_XML).decode()
    payload = json.dumps({"shortcutName": name, "shortcut": xml}).encode()
    req = Request(HUBSIGN_URL, data=payload, headers=HEADERS, method="POST")
    with urlopen(req, timeout=30) as resp:
        data = resp.read()
    if data[:4] != b"AEA1":
        raise ValueError(f"Invalid signature magic: {data[:4].hex()}")
    return data

def sign_file(input_path, output_path=None, name=None):
    """Sign a .shortcut plist file (bplist or XML)"""
    with open(input_path, "rb") as f:
        plist_data = f.read()

    if plist_data[:6] == b"bplist":
        sc = plistlib.loads(plist_data)
    elif plist_data[:5] == b"<?xml":
        sc = plistlib.loads(plist_data)
    else:
        raise ValueError(f"Unknown plist format: {plist_data[:10]}")

    shortcut_name = name or os.path.splitext(os.path.basename(input_path))[0]
    signed = sign(sc, shortcut_name)

    out = output_path or input_path.replace(".shortcut", ".signed.shortcut")
    with open(out, "wb") as f:
        f.write(signed)
    return out, len(signed)

# --- Pre-built action templates ---
ACTIONS = {
    "open_url": lambda url: {
        "WFWorkflowActionIdentifier": "is.workflow.actions.openurl",
        "WFWorkflowActionParameters": {"WFInput": url, "Show-WFInput": True},
    },
    "clipboard_set": lambda text: {
        "WFWorkflowActionIdentifier": "is.workflow.actions.setclipboard",
        "WFWorkflowActionParameters": {"WFText": text},
    },
    "clipboard_get": {
        "WFWorkflowActionIdentifier": "is.workflow.actions.getclipboard",
        "WFWorkflowActionParameters": {},
    },
    "notification": lambda title, body: {
        "WFWorkflowActionIdentifier": "is.workflow.actions.notification",
        "WFWorkflowActionParameters": {
            "WFNotificationActionTitle": title,
            "WFNotificationActionBody": body,
        },
    },
    "get_text": lambda text: {
        "WFWorkflowActionIdentifier": "is.workflow.actions.gettext",
        "WFWorkflowActionParameters": {"WFTextActionText": text},
    },
    "comment": lambda text: {
        "WFWorkflowActionIdentifier": "is.workflow.actions.comment",
        "WFWorkflowActionParameters": {"WFCommentActionText": text},
    },
}

# --- One-command builders ---
def make_dispatcher_shortcut(dispatcher_url):
    """Build the universal dispatcher shortcut"""
    actions = [
        ACTIONS["comment"](u"Minis 万能触发 - 复制文字后运行"),
        ACTIONS["clipboard_get"],
        ACTIONS["notification"](u"Minis 智能处理", u"正在分析剪贴板内容..."),
        ACTIONS["open_url"](dispatcher_url),
    ]
    return build_shortcut(u"万能触发", actions)

def make_wechat_test():
    """Build the WeChat test shortcut"""
    actions = [
        ACTIONS["clipboard_set"](u"你好\n\n打开微信后粘贴发送"),
        ACTIONS["notification"](u"消息已准备", u"打开微信→文件传输助手→粘贴发送"),
        ACTIONS["open_url"]("weixin://"),
    ]
    return build_shortcut(u"微信测试", actions)

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="iOS Shortcut Signer")
    ap.add_argument("input", nargs="?", help="Input .shortcut file (bplist)")
    ap.add_argument("-o", "--output", help="Output file")
    ap.add_argument("-n", "--name", help="Shortcut name")
    ap.add_argument("--wechat-test", action="store_true", help="Generate WeChat test shortcut")
    ap.add_argument("--dispatcher", help="Generate dispatcher shortcut with given URL")
    args = ap.parse_args()

    if args.wechat_test:
        sc = make_wechat_test()

        out_path = args.output or "微信测试.signed.shortcut"
        with open(out_path, "wb") as f:
            f.write(sign(sc, "微信测试"))
        print(f"OK: {out_path} ({os.path.getsize(out_path)}B)")

    elif args.dispatcher:
        sc = make_dispatcher_shortcut(args.dispatcher)
        out_path = args.output or "万能触发.signed.shortcut"
        with open(out_path, "wb") as f:
            f.write(sign(sc, "万能触发"))
        print(f"OK: {out_path} ({os.path.getsize(out_path)}B)")

    elif args.input:
        out, size = sign_file(args.input, args.output, args.name)
        print(f"OK: {out} ({size}B)")

    else:
        print("Usage: sign.py <input.shortcut> [-o output] [-n name]")
        print("       sign.py --wechat-test [-o output]")
        print("       sign.py --dispatcher URL [-o output]")

# Alias for cleaner import: sign.sign_shortcut()
sign_shortcut = sign
