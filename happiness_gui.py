# -*- coding: utf-8 -*-
"""喜悦关怀 · 成就版 —— PyQt5 原生桌面版（MiniCPM5-1B 本地对话模型）。

所有机器人回复（聊天、问候、表情互动、随机关怀、兑换祝福）都由本地
MiniCPM5-1B-Q4_K_M.gguf 通过 llama.cpp 在后台线程实时生成；
代码里不保存任何固定回复话术。

运行（源码）：
    python happiness_gui.py
"""
import copy
import json
import os
import queue
import random
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

from PyQt5.QtCore import Qt, QEasingCurve, QPoint, QPropertyAnimation, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QApplication, QComboBox, QDialog, QFrame, QGraphicsOpacityEffect, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar, QPushButton,
    QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from minicpm_engine import MiniCPMEngine, EngineError
from voice_input import SpeechService, transcribe_wav

APP_TITLE = "喜悦关怀 · 成就版"
APP_VERSION = "1.2.0"
THINKING_TEXT = "多多正在想怎么回你……"
VOICE_PLACEHOLDER = "正在聆听，请说话…（再点一次可停止）"
DEFAULT_PLACEHOLDER = "说点什么开心的事吧～"

# ==================== 界面配置数据（只是商品/徽章/按钮定义，不是回复话术） ====================

BADGE_DEFS = [
    ("first_share", "初次分享", "🌱", "发送第一条消息"),
    ("chatty",      "话匣子",   "💬", "发送10条消息"),
    ("chatty50",    "话匣子大师", "🗣️", "发送50条消息"),
    ("joy_high",    "喜悦达人", "🌟", "喜悦指数达到90"),
    ("joy_full",    "喜悦满格", "🏆", "喜悦指数达到100"),
    ("streak3",     "连续喜悦", "🔥", "连续互动3次"),
    ("streak7",     "热情如火", "⚡", "连续互动7次"),
    ("coin50",      "金币小富翁", "🪙", "持有50金币"),
    ("voice_first", "初次发声", "🎤", "用语音输入发送1条消息"),
    ("voice_master", "语音达人", "🎙️", "用语音输入发送10条消息"),
    ("emoji_first", "心情表达", "😊", "完成1次表情互动"),
    ("emoji_all",   "表情全才", "🌈", "使用过全部5种表情"),
    ("care_first",  "暖心初遇", "🎁", "使用1次随机关怀"),
    ("care_lover",  "暖心常客", "💝", "使用5次随机关怀"),
    ("shop_first",  "初次兑换", "🛍️", "在商店兑换第1件礼物"),
    ("collector",   "礼物收藏家", "🎒", "拥有5种不同的礼物"),
    ("night_owl",   "深夜陪伴", "🌙", "在22点至次日5点间发送消息"),
    ("early_bird",  "早安问候", "🌅", "在5点至8点间发送消息"),
]

SHOP_ITEMS = [
    {"id": "sunbeam",  "name": "一缕阳光", "icon": "☀️", "price": 10,  "joy": 5,  "desc": "让喜悦指数 +5，像晒到暖阳一样舒服。"},
    {"id": "tea",      "name": "一杯热茶", "icon": "🍵", "price": 15,  "joy": 8,  "desc": "让喜悦指数 +8，慢下来享受片刻安宁。"},
    {"id": "flower",   "name": "一束小花", "icon": "💐", "price": 25,  "joy": 12, "desc": "让喜悦指数 +12，把美好捧在手心。"},
    {"id": "music",    "name": "一首好歌", "icon": "🎵", "price": 30,  "joy": 15, "desc": "让喜悦指数 +15，跟着旋律轻轻摇摆。"},
    {"id": "cake",     "name": "一块蛋糕", "icon": "🍰", "price": 40,  "joy": 20, "desc": "让喜悦指数 +20，甜到心里去。"},
    {"id": "rainbow",  "name": "一道彩虹", "icon": "🌈", "price": 60,  "joy": 30, "desc": "让喜悦指数 +30，把好心情染成七彩色。"},
    {"id": "star",     "name": "一颗幸运星", "icon": "🌟", "price": 80, "joy": 40, "desc": "让喜悦指数 +40，愿好运一直跟着你。"},
    {"id": "firework", "name": "一场小烟花", "icon": "🎆", "price": 100, "joy": 55, "desc": "让喜悦指数 +55，为今天放一场专属庆祝。"},
]

EMOJIS = [
    ("😍", "狂喜", 95),
    ("🥳", "庆祝", 85),
    ("😊", "愉快", 78),
    ("🙂", "满足", 65),
    ("😌", "安宁", 50),
]

# 情绪/意图关键词：只决定喜悦指数变化与回退时的作诗主题，不会直接作为回复文案。
UNHAPPY_KEYWORDS = [
    "不开心", "不高兴", "难过", "伤心", "郁闷", "沮丧", "失落", "心情不好", "心情差",
    "很丧", "丧气", "低落", "消沉", "糟糕", "不舒服", "心里难受", "想哭", "崩溃", "绝望", "委屈",
    "哭", "流泪", "失恋", "分手", "心碎",
]
NEGATIVE_KEYWORDS = ["累", "烦", "压力", "焦虑", "疲惫", "难受", "孤独", "失眠"]
THANKS_KEYWORDS = ["谢谢", "感谢", "多谢", "辛苦了", "你真好"]
QUESTION_KEYWORDS = ["?", "？", "吗", "呢", "怎么", "为什么", "如何", "能不能", "可不可以", "是不是"]
GREETING_KEYWORDS = [
    "你好", "您好", "嗨", "哈喽", "hello", "hi", "早上好", "中午好", "下午好",
    "晚上好", "早安", "晚安", "在吗", "在不在",
]
IDENTITY_KEYWORDS = [
    "你是谁", "你叫什么", "你叫啥", "你的名字", "名字是什么", "你是什么", "你是ai",
    "你是人工智能", "你是机器人", "你是智能", "你是程序", "什么系统", "什么软件",
    "什么程序", "介绍一下你", "自我介绍", "你是干嘛的", "你是做什么的", "你谁啊",
    "谁开发的你", "谁做的你", "who are you", "your name", "你是真人吗", "你是人吗",
]

DEFAULT_STATE = {
    "nickname": "朋友", "mood": "开心", "source": "其他",
    "joy": 78, "coins": 0, "streak": 0, "last_time": 0, "message_count": 0,
    "badges": [], "purchases": {},
    "voice_count": 0, "emoji_count": 0, "emoji_used": [], "care_count": 0,
    "night_messages": 0, "early_messages": 0,
}


def judge(text):
    """轻量意图/情绪判断：返回 (tone, joy_delta)。"""
    t = (text or "").strip().lower()
    if any(k in t for k in IDENTITY_KEYWORDS):
        return "identity", 0
    if any(k in t for k in GREETING_KEYWORDS):
        return "greeting", 0
    if any(k in t for k in UNHAPPY_KEYWORDS):
        return "unhappy", -random.randint(3, 8)
    if any(k in t for k in NEGATIVE_KEYWORDS):
        return "comfort", -random.randint(1, 4)
    if any(k in t for k in THANKS_KEYWORDS):
        return "thanks", 0
    if any(k in t for k in QUESTION_KEYWORDS):
        return "question", 0
    return "joy", 0


# ==================== 路径与状态文件 ====================

def app_base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def find_asset_dir():
    """模型文件所在目录：安装版在 exe 旁的 assets\\，源码运行在本目录。"""
    env = os.environ.get("HAPPINESS_ASSET_DIR")
    if env and os.path.isfile(os.path.join(env, "model.safetensors")):
        return env
    base = app_base_dir()
    cand = os.path.join(base, "assets")
    if os.path.isfile(os.path.join(cand, "model.safetensors")):
        return cand
    return base


def find_icon_path():
    for d in (app_base_dir(), find_asset_dir()):
        p = os.path.join(d, "happiness.ico")
        if os.path.isfile(p):
            return p
    return None


def user_state_path():
    env = os.environ.get("HAPPINESS_STATE_DIR")
    if env:
        d = Path(env)
    else:
        root = os.environ.get("APPDATA") or str(Path.home())
        d = Path(root) / "Happiness"
    d.mkdir(parents=True, exist_ok=True)
    return d / "state.json"


def load_state(path):
    s = copy.deepcopy(DEFAULT_STATE)
    try:
        data = json.loads(Path(path).read_text(encoding="utf8"))
        if isinstance(data, dict):
            for k in list(s.keys()):
                if k in data and data[k] is not None:
                    s[k] = data[k]
    except Exception:
        pass
    if not isinstance(s["badges"], list):
        s["badges"] = []
    if not isinstance(s["purchases"], dict):
        s["purchases"] = {}
    if not isinstance(s["emoji_used"], list):
        s["emoji_used"] = []
    for k in ("joy", "coins", "streak", "last_time", "message_count",
              "voice_count", "emoji_count", "care_count", "night_messages", "early_messages"):
        try:
            s[k] = int(s[k])
        except Exception:
            s[k] = DEFAULT_STATE[k]
    s["joy"] = max(20, min(100, s["joy"]))
    if not isinstance(s["nickname"], str) or not s["nickname"].strip():
        s["nickname"] = "朋友"
    return s


def badge_progress(state, badge_id):
    """返回 (当前进度, 目标值)，用于判定徽章与成就面板展示。"""
    s = state or {}
    msg = int(s.get("message_count", 0) or 0)
    joy = int(s.get("joy", 0) or 0)
    streak = int(s.get("streak", 0) or 0)
    coins = int(s.get("coins", 0) or 0)
    voice = int(s.get("voice_count", 0) or 0)
    emoji_count = int(s.get("emoji_count", 0) or 0)
    care = int(s.get("care_count", 0) or 0)
    night = int(s.get("night_messages", 0) or 0)
    early = int(s.get("early_messages", 0) or 0)
    purchases = s.get("purchases") if isinstance(s.get("purchases"), dict) else {}
    total_purchases = sum(max(0, int(v)) for v in purchases.values() if isinstance(v, (int, float)))
    distinct = sum(1 for v in purchases.values() if isinstance(v, (int, float)) and v > 0)
    used = s.get("emoji_used") if isinstance(s.get("emoji_used"), list) else []
    valid_emoji = {e[0] for e in EMOJIS}
    emoji_kinds = len(set(str(x) for x in used) & valid_emoji)
    table = {
        "first_share": (msg, 1),
        "chatty": (msg, 10),
        "chatty50": (msg, 50),
        "joy_high": (joy, 90),
        "joy_full": (joy, 100),
        "streak3": (streak, 3),
        "streak7": (streak, 7),
        "coin50": (coins, 50),
        "voice_first": (voice, 1),
        "voice_master": (voice, 10),
        "emoji_first": (emoji_count, 1),
        "emoji_all": (emoji_kinds, 5),
        "care_first": (care, 1),
        "care_lover": (care, 5),
        "shop_first": (total_purchases, 1),
        "collector": (distinct, 5),
        "night_owl": (night, 1),
        "early_bird": (early, 1),
    }
    return table.get(badge_id, (0, 1))


def badge_condition(state, badge_id):
    cur, target = badge_progress(state, badge_id)
    return cur >= target


def write_error_log(message):
    try:
        d = user_state_path().parent
        with open(d / "error.log", "a", encoding="utf8") as f:
            f.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), message))
    except Exception:
        pass


def _excepthook(exc_type, exc_value, exc_tb):
    write_error_log("".join(traceback.format_exception(exc_type, exc_value, exc_tb)))
    sys.__excepthook__(exc_type, exc_value, exc_tb)


# ==================== 样式表 ====================

APP_STYLE = """
QWidget { font-family: "Microsoft YaHei UI","Microsoft YaHei","Segoe UI","Segoe UI Emoji"; font-size: 14px; color: #5A3E1A; }
QMainWindow, QWidget#central { background: #FFF9E6; }
QLabel#brand { font-size: 22px; font-weight: 800; color: #FF9A3C; }
QLabel#greeting { font-size: 13px; color: #B87C2E; }
QPushButton#navButton { border: none; border-radius: 10px; padding: 10px 18px; font-size: 14px; font-weight: 700; min-height: 24px; }
QPushButton#navButton[active="true"] { background: #FFB347; color: #FFFFFF; }
QPushButton#navButton[active="false"] { background: #FFF2E0; color: #E07C1F; }
QPushButton#navButton[active="false"]:hover { background: #FFE7C2; }
QFrame#statsCard { background: #FFF6E5; border-radius: 14px; }
QLabel#statLabel { font-size: 13px; font-weight: 700; color: #C26D1A; }
QProgressBar#joyBar { border: none; border-radius: 8px; background: #F0E2C8; min-height: 16px; max-height: 16px; }
QProgressBar#joyBar::chunk { border-radius: 8px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FFC178, stop:1 #FF9A3C); }
QLabel#scoreLabel { font-size: 19px; font-weight: 800; color: #D35400; }
QLabel#chipLabel { font-size: 14px; font-weight: 700; color: #C26D1A; }
QPushButton#emojiButton { background: #FFFFFF; border: 1px solid #FFE0B0; border-radius: 14px; }
QPushButton#emojiButton:hover { background: #FFFBF0; border: 1px solid #FFB347; }
QPushButton#emojiButton:pressed { background: #FFEFD2; }
QPushButton#emojiButton:disabled { background: #F7EFE2; border: 1px solid #F0E2C8; }
QLabel#emojiIcon { font-size: 24px; background: transparent; }
QLabel#emojiText { font-size: 13px; color: #B26B1A; font-weight: 600; background: transparent; }
QFrame#chatCard { background: #FFFBF0; border: 1px solid #FFECCB; border-radius: 14px; }
QScrollArea#chatScroll { background: transparent; border: none; }
QWidget#chatContainer { background: #FFFBF0; border-radius: 12px; }
QFrame#botBubble { background: #FFF2E0; border-radius: 14px; border-bottom-left-radius: 4px; }
QFrame#userBubble { background: #FFB347; border-radius: 14px; border-bottom-right-radius: 4px; }
QLabel#botWho { font-size: 11px; color: #A9783C; background: transparent; }
QLabel#userWho { font-size: 11px; color: #FFF3D9; background: transparent; }
QLabel#botText { font-size: 15px; color: #6A4A1E; background: transparent; }
QLabel#userText { font-size: 15px; color: #FFFFFF; background: transparent; }
QLineEdit#msgInput { border: 1px solid #FFE0B0; background: #FFFFFF; border-radius: 12px; padding: 12px 14px; font-size: 15px; color: #4F2E0E; }
QLineEdit#msgInput:focus { border: 2px solid #FFB347; padding: 11px 13px; }
QPushButton#sendButton { border: none; background: #FFB347; color: #FFFFFF; font-weight: 800; font-size: 15px; border-radius: 12px; padding: 0 22px; min-height: 46px; }
QPushButton#sendButton:hover { background: #FFA42E; }
QPushButton#sendButton:pressed { background: #F08C12; }
QPushButton#sendButton:disabled { background: #F5DDB8; color: #FFFDF7; }
QPushButton#careButton { border: none; background: #FFF2E0; color: #E07C1F; border-radius: 12px; padding: 10px 16px; font-size: 14px; font-weight: 700; min-height: 24px; }
QPushButton#careButton:hover { background: #FFE7C2; }
QPushButton#careButton:disabled { color: #D8B98F; background: #FBF1E2; }
QLabel#badge { font-size: 12px; padding: 5px 9px; border-radius: 10px; background: #EFE5D8; color: #B9A88F; }
QLabel#badge[earned="true"] { background: #FFF6E5; color: #A55D1A; border: 1px solid #FFD9A0; }
QLabel#sectionTitle { font-size: 19px; font-weight: 800; color: #C26D1A; }
QLabel#shopCoin { font-size: 16px; font-weight: 800; color: #D35400; }
QLabel#shopTip { font-size: 13px; color: #A67C4A; }
QFrame#itemCard { background: #FFFFFF; border: 1px solid #FFE0B0; border-radius: 14px; }
QLabel#itemIcon { font-size: 32px; background: transparent; }
QLabel#itemName { font-size: 15px; font-weight: 800; color: #C26D1A; background: transparent; }
QLabel#itemDesc { font-size: 12px; color: #A67C4A; background: transparent; }
QLabel#priceLabel { font-size: 14px; font-weight: 800; color: #D35400; background: transparent; }
QLabel#ownedLabel { font-size: 11px; color: #B9A88F; background: transparent; }
QPushButton#buyButton { border: none; background: #FFB347; color: #FFFFFF; font-weight: 700; font-size: 13px; border-radius: 10px; padding: 8px 16px; min-height: 24px; }
QPushButton#buyButton:hover { background: #FFA42E; }
QPushButton#buyButton:disabled { background: #E8DCC8; color: #B9A88F; }
QScrollArea#shopScroll { background: transparent; border: none; }
QWidget#shopContainer { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #EFD5A6; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QLabel#toast { background: #3F2C0F; color: #FFE9C4; font-size: 14px; font-weight: 700; padding: 10px 19px; border-radius: 19px; }
QDialog#welcomeDialog { background: #FFFAF0; }
QLabel#dialogTitle { font-size: 22px; font-weight: 800; color: #C26D1A; }
QLabel#dialogSub { font-size: 13px; color: #A67C4A; }
QLabel#formLabel { font-size: 13px; font-weight: 700; color: #B26B1A; }
QLineEdit#dlgInput, QComboBox#dlgCombo { border: 1px solid #FFE0B0; border-radius: 10px; padding: 10px; font-size: 15px; background: #FFFFFF; color: #4F2E0E; min-height: 22px; }
QComboBox#dlgCombo QAbstractItemView { background: #FFFFFF; color: #4F2E0E; selection-background-color: #FFE7C2; selection-color: #8A4B0F; border: 1px solid #FFE0B0; outline: 0; }
QPushButton#startButton { border: none; background: #FFB347; color: #FFFFFF; font-weight: 800; font-size: 16px; border-radius: 12px; padding: 13px; min-height: 24px; }
QPushButton#startButton:hover { background: #FFA42E; }
QPushButton#voiceButton { border: 1px solid #FFD9A0; background: #FFF6E5; color: #C26D1A; font-weight: 700; font-size: 14px; border-radius: 12px; padding: 0 14px; min-height: 46px; }
QPushButton#voiceButton:hover { background: #FFEBCB; border: 1px solid #FFB347; }
QPushButton#voiceButton:pressed { background: #FFE2B5; }
QPushButton#voiceButton[recording="true"] { background: #FF8A65; border: 1px solid #FF8A65; color: #FFFFFF; }
QPushButton#voiceButton[recording="true"]:hover { background: #FF7A52; }
QPushButton#voiceButton:disabled { background: #F7EFE2; border: 1px solid #F0E2C8; color: #C9B89E; }
QPushButton#achieveButton { border: 1px solid #FFD9A0; background: #FFF6E5; color: #B86212; border-radius: 12px; padding: 10px 16px; font-size: 14px; font-weight: 700; min-height: 24px; }
QPushButton#achieveButton:hover { background: #FFEBCB; border: 1px solid #FFB347; }
QPushButton#achieveButton:pressed { background: #FFE2B5; }
QDialog#achievementDialog { background: #FFFAF0; }
QLabel#achieveTitle { font-size: 22px; font-weight: 800; color: #C26D1A; background: transparent; }
QLabel#achieveSub { font-size: 13px; color: #A67C4A; background: transparent; }
QScrollArea#achieveScroll { background: transparent; border: none; }
QWidget#achieveContainer { background: transparent; }
QFrame#badgeCard { background: #FFFFFF; border: 1px solid #EFE5D8; border-radius: 14px; }
QFrame#badgeCard[earned="true"] { background: #FFF6E5; border: 1px solid #FFD9A0; }
QLabel#badgeCardIcon { font-size: 30px; background: transparent; }
QLabel#badgeCardName { font-size: 15px; font-weight: 800; color: #9B8266; background: transparent; }
QLabel#badgeCardName[earned="true"] { color: #A55D1A; }
QLabel#badgeCardDesc { font-size: 12px; color: #A67C4A; background: transparent; }
QLabel#badgeCardProgress { font-size: 11px; font-weight: 700; color: #B9A88F; background: transparent; }
QLabel#badgeCardProgress[earned="true"] { color: #D35400; }
"""


# ==================== 模型后台线程 ====================

class ModelWorker(QThread):
    """串行地在后台调用本地模型，保证界面线程不卡顿。"""
    generated = pyqtSignal(object)
    failed = pyqtSignal(object)

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.jobs = queue.Queue()

    def submit(self, job):
        self.jobs.put(job)

    def stop(self):
        self.jobs.put(None)

    def run(self):
        while True:
            job = self.jobs.get()
            if job is None:
                break
            try:
                if job["kind"] == "reply":
                    text = self.engine.reply(*job["args"])
                else:
                    text = self.engine.poem(*job["args"])
                if not text or not str(text).strip():
                    raise EngineError("模型没有返回内容")
                self.generated.emit({"id": job["id"], "text": text})
            except Exception:
                self.failed.emit({"id": job["id"], "error": traceback.format_exc()})


# ==================== 自定义控件 ====================

class EmojiButton(QPushButton):
    def __init__(self, emoji, label, parent=None):
        super().__init__(parent)
        self.setObjectName("emojiButton")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(68)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 6, 4, 6)
        lay.setSpacing(1)
        self._icon_label = QLabel(emoji, self)
        self._icon_label.setObjectName("emojiIcon")
        self._icon_label.setAlignment(Qt.AlignCenter)
        self._icon_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._text_label = QLabel(label, self)
        self._text_label.setObjectName("emojiText")
        self._text_label.setAlignment(Qt.AlignCenter)
        self._text_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addWidget(self._icon_label)
        lay.addWidget(self._text_label)

    def setEnabled(self, enabled):
        super().setEnabled(enabled)
        color = "" if enabled else "color:#C9B89E;"
        self._icon_label.setStyleSheet(color)
        self._text_label.setStyleSheet(color)


class Toast(QLabel):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAlignment(Qt.AlignCenter)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, msg, duration=2200):
        self.setText(msg)
        self.adjustSize()
        parent = self.parentWidget()
        if parent is not None:
            x = max(10, (parent.width() - self.width()) // 2)
            y = max(10, parent.height() - self.height() - 26)
            self.move(x, y)
        self.show()
        self.raise_()
        self._timer.start(duration)


class WelcomeDialog(QDialog):
    def __init__(self, parent=None, state=None):
        super().__init__(parent)
        self.setObjectName("welcomeDialog")
        self.setWindowTitle("欢迎来到喜悦关怀")
        self.setModal(True)
        self.setFixedWidth(440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(30, 26, 30, 26)
        lay.setSpacing(6)
        title = QLabel("👋 欢迎来到喜悦关怀")
        title.setObjectName("dialogTitle")
        title.setAlignment(Qt.AlignCenter)
        sub = QLabel("填一点信息，让关怀更贴心")
        sub.setObjectName("dialogSub")
        sub.setAlignment(Qt.AlignCenter)
        lay.addWidget(title)
        lay.addWidget(sub)
        lay.addSpacing(8)

        lay.addWidget(self._form_label("你的昵称"))
        self.nick_edit = QLineEdit()
        self.nick_edit.setObjectName("dlgInput")
        self.nick_edit.setPlaceholderText("怎么称呼你")
        self.nick_edit.setMaxLength(20)
        lay.addWidget(self.nick_edit)
        lay.addSpacing(4)

        lay.addWidget(self._form_label("此刻心情"))
        self.mood_combo = QComboBox()
        self.mood_combo.setObjectName("dlgCombo")
        self.mood_combo.addItems(["开心", "平静", "期待", "感恩", "有点累"])
        lay.addWidget(self.mood_combo)
        lay.addSpacing(4)

        lay.addWidget(self._form_label("你从哪里来"))
        self.source_combo = QComboBox()
        self.source_combo.setObjectName("dlgCombo")
        self.source_combo.addItems(["朋友分享", "社交媒体", "自己搜索", "其他"])
        lay.addWidget(self.source_combo)
        lay.addSpacing(12)

        self.start_btn = QPushButton("开始喜悦之旅 ✨")
        self.start_btn.setObjectName("startButton")
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.clicked.connect(self.accept)
        self.start_btn.setDefault(True)
        lay.addWidget(self.start_btn)

        if state:
            if state.get("nickname") and state.get("nickname") != "朋友":
                self.nick_edit.setText(state["nickname"])
            for combo, key in ((self.mood_combo, "mood"), (self.source_combo, "source")):
                idx = combo.findText(state.get(key, ""))
                if idx >= 0:
                    combo.setCurrentIndex(idx)

    @staticmethod
    def _form_label(text):
        lab = QLabel(text)
        lab.setObjectName("formLabel")
        return lab

    def values(self):
        return self.nick_edit.text().strip() or "朋友", self.mood_combo.currentText(), self.source_combo.currentText()


class AchievementDialog(QDialog):
    """成就徽章面板：展示全部徽章的解锁状态与当前进度。"""

    def __init__(self, parent=None, state=None):
        super().__init__(parent)
        state = state or {}
        self.setObjectName("achievementDialog")
        self.setWindowTitle("我的成就徽章")
        self.setModal(True)
        self.resize(860, 680)
        self.setMinimumSize(760, 560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(6)
        owned = state.get("badges") if isinstance(state.get("badges"), list) else []
        valid_ids = {b[0] for b in BADGE_DEFS}
        earned_count = len(set(str(x) for x in owned) & valid_ids)
        title = QLabel("🏅 我的成就徽章")
        title.setObjectName("achieveTitle")
        title.setAlignment(Qt.AlignCenter)
        sub = QLabel("已解锁 %d / %d 枚 · 聊天、语音输入、表情互动、随机关怀和商店兑换都能解锁新徽章"
                     % (earned_count, len(BADGE_DEFS)))
        sub.setObjectName("achieveSub")
        sub.setAlignment(Qt.AlignCenter)
        sub.setWordWrap(True)
        lay.addWidget(title)
        lay.addWidget(sub)
        lay.addSpacing(4)

        scroll = QScrollArea()
        scroll.setObjectName("achieveScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        container = QWidget()
        container.setObjectName("achieveContainer")
        grid = QGridLayout(container)
        grid.setContentsMargins(4, 4, 10, 8)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        for idx, (bid, name, icon, desc) in enumerate(BADGE_DEFS):
            cur, target = badge_progress(state, bid)
            earned = bid in owned or cur >= target
            card = QFrame()
            card.setObjectName("badgeCard")
            card.setProperty("earned", "true" if earned else "false")
            h = QHBoxLayout(card)
            h.setContentsMargins(14, 11, 14, 11)
            h.setSpacing(12)
            icon_label = QLabel(icon)
            icon_label.setObjectName("badgeCardIcon")
            icon_label.setProperty("earned", "true" if earned else "false")
            icon_label.setFixedWidth(46)
            icon_label.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
            icon_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            info = QVBoxLayout()
            info.setSpacing(2)
            name_label = QLabel(name)
            name_label.setObjectName("badgeCardName")
            name_label.setProperty("earned", "true" if earned else "false")
            desc_label = QLabel(desc)
            desc_label.setObjectName("badgeCardDesc")
            desc_label.setWordWrap(True)
            progress_text = "✅ 已获得" if earned else ("进度：%d / %d" % (min(cur, target), target))
            progress_label = QLabel(progress_text)
            progress_label.setObjectName("badgeCardProgress")
            progress_label.setProperty("earned", "true" if earned else "false")
            info.addWidget(name_label)
            info.addWidget(desc_label)
            info.addWidget(progress_label)
            h.addWidget(icon_label, 0, Qt.AlignTop)
            h.addLayout(info, 1)
            card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            grid.addWidget(card, idx // 2, idx % 2, Qt.AlignTop)
        scroll.setWidget(container)
        lay.addWidget(scroll, 1)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        close_btn = QPushButton("关闭")
        close_btn.setObjectName("startButton")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setMinimumWidth(140)
        close_btn.clicked.connect(self.accept)
        bottom.addWidget(close_btn)
        bottom.addStretch(1)
        lay.addLayout(bottom)


class CelebrationOverlay(QWidget):
    """购买成功后的全屏庆祝：礼物图标、名称、增益与模型生成的祝福。"""
    def __init__(self, parent, item):
        super().__init__(parent)
        self._item = item
        self._closing = False
        self._anims = []
        self.setObjectName("celebrationOverlay")
        self.setCursor(Qt.PointingHandCursor)
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(30, 24, 30, 24)
        lay.addStretch(1)
        center = QWidget(self)
        center.setMaximumWidth(660)
        cl = QVBoxLayout(center)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(6)
        cl.setAlignment(Qt.AlignHCenter)
        big = QLabel(item["icon"])
        big.setAlignment(Qt.AlignCenter)
        big.setStyleSheet("font-size: 104px; background: transparent;")
        cl.addWidget(big)
        nm = QLabel(item["name"])
        nm.setAlignment(Qt.AlignCenter)
        nm.setStyleSheet("font-size: 30px; font-weight: 800; color: #FFD966; background: transparent;")
        cl.addWidget(nm)
        gain = QLabel("喜悦指数 +%d" % item["joy"])
        gain.setAlignment(Qt.AlignCenter)
        gain.setStyleSheet("font-size: 20px; font-weight: 800; color: #FFB347; background: transparent;")
        cl.addWidget(gain)
        self.enc_label = QLabel("正在为你写一句祝福……")
        self.enc_label.setAlignment(Qt.AlignCenter)
        self.enc_label.setWordWrap(True)
        self.enc_label.setStyleSheet("font-size: 17px; color: #FFF3DB; background: transparent;")
        cl.addWidget(self.enc_label)
        lay.addWidget(center, 0, Qt.AlignHCenter)
        lay.addStretch(1)
        self._auto_timer = QTimer(self)
        self._auto_timer.setSingleShot(True)
        self._auto_timer.timeout.connect(self.close_overlay)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(43, 29, 10, 240))
        p.end()

    def start(self):
        self._fade_in = QPropertyAnimation(self._effect, b"opacity", self)
        self._fade_in.setDuration(350)
        self._fade_in.setStartValue(0.0)
        self._fade_in.setEndValue(1.0)
        self._fade_in.start()
        parts = ["✨", "🌟", "🎉", "💛", "🌸", "☀️", "🎊", "🪙", "💫", "🎈", "🍀", "🧡"]
        for _ in range(34):
            lab = QLabel(random.choice(parts), self)
            lab.setStyleSheet("background: transparent; font-size: %dpx;" % random.randint(16, 34))
            lab.adjustSize()
            x = random.randint(0, max(1, self.width() - lab.width()))
            y = random.randint(-260, -20)
            lab.move(x, y)
            lab.show()
            anim = QPropertyAnimation(lab, b"pos", self)
            anim.setDuration(random.randint(2700, 6000))
            anim.setStartValue(QPoint(x, y))
            anim.setEndValue(QPoint(x + random.randint(-50, 50), self.height() + 40))
            anim.setEasingCurve(QEasingCurve.Linear)
            anim.start()
            self._anims.append(anim)
        self._auto_timer.start(6500)

    def set_blessing(self, text):
        if not self._closing:
            self.enc_label.setText(text)

    def mousePressEvent(self, event):
        self.close_overlay()

    def close_overlay(self):
        if self._closing:
            return
        self._closing = True
        self._auto_timer.stop()
        self._fade_out = QPropertyAnimation(self._effect, b"opacity", self)
        self._fade_out.setDuration(380)
        self._fade_out.setStartValue(self._effect.opacity())
        self._fade_out.setEndValue(0.0)
        self._fade_out.finished.connect(self._finish_close)
        self._fade_out.start()

    def _finish_close(self):
        self.hide()
        self.deleteLater()


# ==================== 主窗口 ====================

class JoyCareWindow(QMainWindow):
    def __init__(self, reply_engine, state_path, speech_service=None):
        super().__init__()
        self.reply_engine = reply_engine
        self.speech_service = speech_service
        self.state_path = Path(state_path)
        self.had_saved_state = self.state_path.exists()
        self.state = load_state(self.state_path)
        self.tasks = {}
        self.next_task_id = 1
        self.chat_busy = False
        self.messages = []          # 供自检/测试读取的聊天记录
        self.history = []           # 发给模型的最近对话上下文（user / assistant）
        self.overlay = None
        self.voice_recording = False
        self.voice_recorder = None
        self.voice_draft = False
        self._voice_base_text = ""
        self._voice_prev_draft = False
        self._voice_stopping = False
        self.shop_buttons = {}
        self.current_page = "chat"

        self.setWindowTitle(APP_TITLE)
        self.resize(1080, 800)
        self.setMinimumSize(920, 700)
        icon_path = find_icon_path()
        if icon_path:
            self.setWindowIcon(QIcon(icon_path))
        self._build_ui()
        self._apply_state_to_ui()
        self.toast = Toast(self)

        self.worker = ModelWorker(reply_engine, self)
        self.worker.generated.connect(self._on_generated)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()
        self._refresh_chat_controls()

    # ------------------------- 界面搭建 -------------------------
    def _build_ui(self):
        central = QWidget(self)
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 14, 18, 18)
        root.setSpacing(10)

        header = QWidget()
        hl = QHBoxLayout(header)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(10)
        self.brand_label = QLabel("☀️ 喜悦关怀 · 成就版")
        self.brand_label.setObjectName("brand")
        self.greeting_label = QLabel("")
        self.greeting_label.setObjectName("greeting")
        self.greeting_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.nav_chat = QPushButton("💬 聊天")
        self.nav_shop = QPushButton("🛒 商店")
        for b in (self.nav_chat, self.nav_shop):
            b.setObjectName("navButton")
            b.setCursor(Qt.PointingHandCursor)
            b.setProperty("active", "false")
        self.nav_chat.clicked.connect(lambda: self.show_page("chat"))
        self.nav_shop.clicked.connect(lambda: self.show_page("shop"))
        hl.addWidget(self.brand_label)
        hl.addWidget(self.greeting_label)
        hl.addWidget(self.nav_chat)
        hl.addWidget(self.nav_shop)
        root.addWidget(header)

        stats = QFrame()
        stats.setObjectName("statsCard")
        sl = QHBoxLayout(stats)
        sl.setContentsMargins(16, 12, 16, 12)
        sl.setSpacing(14)
        self.joy_caption = QLabel("😄 喜悦指数")
        self.joy_caption.setObjectName("statLabel")
        self.joy_bar = QProgressBar()
        self.joy_bar.setObjectName("joyBar")
        self.joy_bar.setRange(0, 100)
        self.joy_bar.setTextVisible(False)
        self.joy_bar.setFixedHeight(16)
        self.joy_bar.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.score_label = QLabel("78")
        self.score_label.setObjectName("scoreLabel")
        self.score_label.setMinimumWidth(38)
        self.score_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.coin_chip = QLabel("🪙 0 金币")
        self.coin_chip.setObjectName("chipLabel")
        self.badge_chip = QLabel("🏅 0 徽章")
        self.badge_chip.setObjectName("chipLabel")
        sl.addWidget(self.joy_caption)
        sl.addWidget(self.joy_bar, 1)
        sl.addWidget(self.score_label)
        sl.addSpacing(6)
        sl.addWidget(self.coin_chip)
        sl.addWidget(self.badge_chip)
        root.addWidget(stats)

        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.chat_page = self._build_chat_page()
        self.shop_page = self._build_shop_page()
        self.stack.addWidget(self.chat_page)
        self.stack.addWidget(self.shop_page)
        root.addWidget(self.stack, 1)

    def _build_chat_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 4, 0, 0)
        v.setSpacing(10)

        emoji_row = QHBoxLayout()
        emoji_row.setSpacing(8)
        self.emoji_buttons = {}
        for emoji, label, val in EMOJIS:
            btn = EmojiButton(emoji, label)
            btn.clicked.connect(lambda checked=False, e=emoji, value=val: self.on_emoji(e, value))
            self.emoji_buttons[emoji] = btn
            emoji_row.addWidget(btn)
        v.addLayout(emoji_row)

        card = QFrame()
        card.setObjectName("chatCard")
        cv = QVBoxLayout(card)
        cv.setContentsMargins(2, 2, 2, 2)
        self.chat_scroll = QScrollArea()
        self.chat_scroll.setObjectName("chatScroll")
        self.chat_scroll.setWidgetResizable(True)
        self.chat_scroll.setFrameShape(QFrame.NoFrame)
        self.chat_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.chat_container = QWidget()
        self.chat_container.setObjectName("chatContainer")
        self.chat_layout = QVBoxLayout(self.chat_container)
        self.chat_layout.setContentsMargins(12, 12, 12, 12)
        self.chat_layout.setSpacing(10)
        self.chat_layout.addStretch(1)
        self.chat_scroll.setWidget(self.chat_container)
        cv.addWidget(self.chat_scroll)
        v.addWidget(card, 1)

        input_row = QHBoxLayout()
        input_row.setSpacing(8)
        self.msg_input = QLineEdit()
        self.msg_input.setObjectName("msgInput")
        self.msg_input.setPlaceholderText(DEFAULT_PLACEHOLDER)
        self.msg_input.returnPressed.connect(self.send_message)
        self.voice_btn = QPushButton("🎤 语音输入")
        self.voice_btn.setObjectName("voiceButton")
        self.voice_btn.setCursor(Qt.PointingHandCursor)
        self.voice_btn.setMinimumWidth(112)
        self.voice_btn.setProperty("recording", "false")
        if self.speech_service is not None and self.speech_service.available:
            self.voice_btn.setToolTip("点击开始语音输入（本地离线识别），说话停顿后自动结束")
        else:
            err = getattr(self.speech_service, "error", "") if self.speech_service is not None else "语音服务未初始化"
            self.voice_btn.setToolTip("语音输入不可用：%s" % (err or "未知原因"))
        self.voice_btn.clicked.connect(self.toggle_voice)
        self.send_btn = QPushButton("发送 ✨")
        self.send_btn.setObjectName("sendButton")
        self.send_btn.setCursor(Qt.PointingHandCursor)
        self.send_btn.setMinimumWidth(118)
        self.send_btn.clicked.connect(self.send_message)
        input_row.addWidget(self.msg_input, 1)
        input_row.addWidget(self.voice_btn)
        input_row.addWidget(self.send_btn)
        v.addLayout(input_row)

        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        self.care_btn = QPushButton("🎁 随机关怀")
        self.care_btn.setObjectName("careButton")
        self.care_btn.setCursor(Qt.PointingHandCursor)
        self.care_btn.clicked.connect(self.surprise)
        bottom.addWidget(self.care_btn)
        bottom.addSpacing(6)
        self.achieve_btn = QPushButton("🏅 成就徽章")
        self.achieve_btn.setObjectName("achieveButton")
        self.achieve_btn.setCursor(Qt.PointingHandCursor)
        self.achieve_btn.clicked.connect(self.show_achievements)
        bottom.addWidget(self.achieve_btn)
        bottom.addStretch(1)
        v.addLayout(bottom)
        return page

    def _build_shop_page(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 4, 0, 0)
        v.setSpacing(8)
        head = QHBoxLayout()
        title = QLabel("🛒 喜悦商店")
        title.setObjectName("sectionTitle")
        self.shop_coin = QLabel("🪙 0 金币")
        self.shop_coin.setObjectName("shopCoin")
        head.addWidget(title)
        head.addStretch(1)
        head.addWidget(self.shop_coin)
        v.addLayout(head)
        tip = QLabel("用金币兑换能提升喜悦指数的小礼物吧～ 购买成功后会有一场专属庆祝特效！")
        tip.setObjectName("shopTip")
        v.addWidget(tip)
        self.shop_scroll = QScrollArea()
        self.shop_scroll.setObjectName("shopScroll")
        self.shop_scroll.setWidgetResizable(True)
        self.shop_scroll.setFrameShape(QFrame.NoFrame)
        self.shop_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.shop_container = QWidget()
        self.shop_container.setObjectName("shopContainer")
        self.shop_grid = QGridLayout(self.shop_container)
        self.shop_grid.setContentsMargins(2, 4, 10, 8)
        self.shop_grid.setSpacing(12)
        self.shop_grid.setColumnStretch(0, 1)
        self.shop_grid.setColumnStretch(1, 1)
        self.shop_scroll.setWidget(self.shop_container)
        v.addWidget(self.shop_scroll, 1)
        return page

    def _apply_state_to_ui(self):
        self.update_header()
        self.update_meter()
        self.update_coins()
        self.render_badges()
        self.render_shop()
        self._set_nav_active("chat")

    @staticmethod
    def _repolish(widget):
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    def _set_nav_active(self, page):
        self.nav_chat.setProperty("active", "true" if page == "chat" else "false")
        self.nav_shop.setProperty("active", "true" if page == "shop" else "false")
        self._repolish(self.nav_chat)
        self._repolish(self.nav_shop)

    def show_page(self, name):
        if name != "chat" and self.voice_recording:
            self._stop_voice()
        self.current_page = name
        self.stack.setCurrentIndex(0 if name == "chat" else 1)
        self._set_nav_active(name)
        if name == "shop":
            self.render_shop()

    # ------------------------- 状态显示 -------------------------
    def update_header(self):
        s = self.state
        self.greeting_label.setText("%s · 心情：%s · 来自%s" % (s["nickname"], s["mood"], s["source"]))

    def update_meter(self):
        self.state["joy"] = max(20, min(100, int(self.state["joy"])))
        self.joy_bar.setValue(int(self.state["joy"]))
        self.score_label.setText(str(self.state["joy"]))

    def update_coins(self):
        text = "🪙 %d 金币" % self.state["coins"]
        self.coin_chip.setText(text)
        self.shop_coin.setText(text)

    def render_badges(self):
        valid_ids = {b[0] for b in BADGE_DEFS}
        earned_count = len(set(str(x) for x in self.state.get("badges", [])) & valid_ids)
        total = len(BADGE_DEFS)
        self.badge_chip.setText("🏅 %d/%d 徽章" % (earned_count, total))
        if hasattr(self, "achieve_btn"):
            self.achieve_btn.setText("🏅 成就徽章 %d/%d" % (earned_count, total))

    def show_achievements(self):
        dlg = AchievementDialog(self, self.state)
        dlg.exec_()

    def render_shop(self):
        while self.shop_grid.count():
            item = self.shop_grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self.shop_buttons = {}
        for idx, it in enumerate(SHOP_ITEMS):
            card = QFrame()
            card.setObjectName("itemCard")
            h = QHBoxLayout(card)
            h.setContentsMargins(14, 14, 14, 14)
            h.setSpacing(12)
            icon = QLabel(it["icon"])
            icon.setObjectName("itemIcon")
            icon.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
            icon.setFixedWidth(46)
            icon.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            info = QVBoxLayout()
            info.setSpacing(3)
            name = QLabel(it["name"])
            name.setObjectName("itemName")
            desc = QLabel(it["desc"])
            desc.setObjectName("itemDesc")
            desc.setWordWrap(True)
            buy_row = QHBoxLayout()
            buy_row.setSpacing(10)
            price = QLabel("🪙 %d" % it["price"])
            price.setObjectName("priceLabel")
            can = self.state["coins"] >= it["price"]
            btn = QPushButton("兑换祝福" if can else "金币不足")
            btn.setObjectName("buyButton")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setEnabled(can)
            btn.clicked.connect(lambda checked=False, iid=it["id"]: self.buy_item(iid))
            self.shop_buttons[it["id"]] = btn
            owned = QLabel("已拥有 × %d" % int(self.state["purchases"].get(it["id"], 0)))
            owned.setObjectName("ownedLabel")
            buy_row.addWidget(price)
            buy_row.addWidget(btn)
            buy_row.addWidget(owned)
            buy_row.addStretch(1)
            info.addWidget(name)
            info.addWidget(desc)
            info.addLayout(buy_row)
            h.addWidget(icon, 0, Qt.AlignTop)
            h.addLayout(info, 1)
            card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.shop_grid.addWidget(card, idx // 2, idx % 2, Qt.AlignTop)

    # ------------------------- 持久化与奖励 -------------------------
    def save_state(self):
        try:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf8")
            os.replace(str(tmp), str(self.state_path))
        except Exception:
            write_error_log("保存状态失败\n" + traceback.format_exc())

    def reward_coins(self, n, reason=""):
        self.state["coins"] += n
        self.update_coins()
        self.save_state()
        if reason:
            self.toast.show_message("🪙 +%d 金币 · %s" % (n, reason))

    def badge_check(self, badge_id):
        return badge_condition(self.state, badge_id)

    def check_badges(self):
        newly = []
        for bid, name, icon, _desc in BADGE_DEFS:
            if bid not in self.state["badges"] and self.badge_check(bid):
                self.state["badges"].append(bid)
                newly.append((name, icon))
        if newly:
            self.render_badges()
            self.save_state()
            for i, (name, icon) in enumerate(newly):
                QTimer.singleShot(i * 650, lambda n=name, ic=icon: self.toast.show_message("🏅 解锁徽章：%s %s" % (ic, n)))

    # ------------------------- 聊天气泡 -------------------------
    def _scroll_to_bottom(self):
        bar = self.chat_scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def add_message(self, text, is_self=False, icon=None, typing=False):
        icon = icon or ("😊" if is_self else "🤗")
        who = "%s %s" % (icon, self.state["nickname"] if is_self else "关怀伙伴")
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        bubble = QFrame()
        bubble.setObjectName("userBubble" if is_self else "botBubble")
        bubble.setMaximumWidth(660)
        bubble.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        bl = QVBoxLayout(bubble)
        bl.setContentsMargins(12, 8, 12, 9)
        bl.setSpacing(2)
        who_label = QLabel(who)
        who_label.setObjectName("userWho" if is_self else "botWho")
        bl.addWidget(who_label)
        body = QLabel(text)
        body.setObjectName("userText" if is_self else "botText")
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        if typing:
            body.setStyleSheet("color: #B08A5A;")
        body.ensurePolished()
        natural = body.fontMetrics().horizontalAdvance(text)
        body.setFixedWidth(int(min(620, max(44, natural + 6))))
        bl.addWidget(body)
        if is_self:
            h.addStretch(1)
            h.addWidget(bubble)
        else:
            h.addWidget(bubble)
            h.addStretch(1)
        self.chat_layout.insertWidget(self.chat_layout.count() - 1, row)
        if not typing:
            self.messages.append({"self": bool(is_self), "icon": icon, "text": text})
        QTimer.singleShot(0, self._scroll_to_bottom)
        return row

    def _remove_row(self, row):
        if row is not None:
            try:
                self.chat_layout.removeWidget(row)
                row.setParent(None)
                row.deleteLater()
            except RuntimeError:
                pass

    def _set_chat_busy(self, busy):
        self.chat_busy = bool(busy)
        self._refresh_chat_controls()

    def _refresh_chat_controls(self):
        idle = not self.chat_busy and not self.voice_recording
        self.send_btn.setEnabled(idle)
        self.care_btn.setEnabled(idle)
        for btn in self.emoji_buttons.values():
            btn.setEnabled(idle)
        voice_available = bool(self.speech_service is not None and self.speech_service.available)
        if self.voice_recording:
            self.voice_btn.setEnabled(not self._voice_stopping)
        else:
            self.voice_btn.setEnabled(not self.chat_busy and voice_available)

    # ------------------------- 离线语音输入 -------------------------
    def _set_voice_button_state(self, recording, stopping=False):
        self.voice_btn.setProperty("recording", "true" if recording else "false")
        if recording:
            self.voice_btn.setText("⏳ 识别中" if stopping else "⏹ 停止录音")
        else:
            self.voice_btn.setText("🎤 语音输入")
        self._repolish(self.voice_btn)

    @staticmethod
    def _join_voice_text(base, recognized):
        base = (base or "").strip()
        recognized = (recognized or "").strip()
        if base and recognized:
            return base + " " + recognized
        return base or recognized

    def toggle_voice(self):
        if self.voice_recording:
            self._stop_voice()
        else:
            self._start_voice()

    def _start_voice(self):
        if self.chat_busy or self.voice_recording:
            return
        if self.speech_service is None or not self.speech_service.available:
            err = getattr(self.speech_service, "error", "") if self.speech_service is not None else ""
            self.toast.show_message("🎤 " + (err or "语音输入暂时不可用"))
            return
        try:
            rec = self.speech_service.create_recorder(self)
        except Exception as exc:
            self.toast.show_message("🎤 无法启动语音输入：%s" % exc)
            return
        self._voice_base_text = self.msg_input.text().strip()
        self._voice_prev_draft = self.voice_draft
        self._voice_stopping = False
        self.voice_recorder = rec
        self.voice_recording = True
        rec.partial.connect(self._on_voice_partial)
        rec.recognized.connect(self._on_voice_recognized)
        rec.failed.connect(self._on_voice_failed)
        rec.finished.connect(self._on_voice_finished)
        self.msg_input.setPlaceholderText(VOICE_PLACEHOLDER)
        self._set_voice_button_state(True)
        self._refresh_chat_controls()
        rec.start()

    def _stop_voice(self):
        if not self.voice_recording or self._voice_stopping:
            return
        self._voice_stopping = True
        self._set_voice_button_state(True, stopping=True)
        self._refresh_chat_controls()
        if self.voice_recorder is not None:
            self.voice_recorder.request_stop()

    def _on_voice_partial(self, text):
        if not self.voice_recording:
            return
        display = self._join_voice_text(self._voice_base_text, text)
        self.msg_input.setText(display)
        self.msg_input.setCursorPosition(len(display))

    def _on_voice_recognized(self, text):
        if not self.voice_recording:
            return
        display = self._join_voice_text(self._voice_base_text, text)
        self.msg_input.setText(display)
        self.msg_input.setCursorPosition(len(display))
        if (text or "").strip():
            self.voice_draft = True

    def _on_voice_failed(self, message):
        if not self.voice_recording:
            return
        self.msg_input.setText(self._voice_base_text)
        self.voice_draft = self._voice_prev_draft
        self.toast.show_message("🎤 " + message)

    def _on_voice_finished(self):
        self.voice_recorder = None
        self.voice_recording = False
        self._voice_stopping = False
        self.msg_input.setPlaceholderText(DEFAULT_PLACEHOLDER)
        self._set_voice_button_state(False)
        self._refresh_chat_controls()
        self.msg_input.setFocus()

    # ------------------------- 与模型线程交互 -------------------------
    def _submit(self, task):
        tid = self.next_task_id
        self.next_task_id += 1
        task["id"] = tid
        self.tasks[tid] = task
        if task["job"] == "reply":
            job = {"id": tid, "kind": "reply",
                   "args": (task["text"], task["tone"], list(task.get("history") or []))}
        else:
            job = {"id": tid, "kind": "poem", "args": tuple(task["args"])}
        self.worker.submit(job)
        return tid

    def _start_poem(self, context, args):
        if self.chat_busy:
            return False
        self._set_chat_busy(True)
        typing = self.add_message(THINKING_TEXT, False, "✍️", typing=True)
        self._submit({"job": "poem", "context": context, "args": args, "typing": typing})
        return True

    def _append_history(self, role, content):
        if not content:
            return
        self.history.append({"role": role, "content": content})
        self.history = self.history[-12:]

    def _on_generated(self, result):
        task = self.tasks.pop(result["id"], None)
        if task is None:
            return
        text = result["text"]
        ctx = task["context"]
        if ctx == "blessing":
            overlay = task.get("overlay")
            if overlay is not None:
                try:
                    overlay.set_blessing(text)
                except RuntimeError:
                    pass
            return
        self._remove_row(task.get("typing"))
        if ctx == "reply":
            self.state["joy"] += task["joy"]
            self.update_meter()
            self.add_message(text, False, "🤗")
            self.reward_coins(2, "分享心情")
            self.check_badges()
        elif ctx == "emoji":
            self.add_message(text, False, "🌟")
            self.save_state()
        elif ctx == "care":
            self.add_message(text, False, "🎁")
            self.reward_coins(1, "随机关怀")
            self.check_badges()
        elif ctx == "greeting":
            self.add_message(text, False, "🌸")
            self._append_history("assistant", text)
            self.save_state()
        if ctx == "reply":
            self._append_history("assistant", text)
        self._set_chat_busy(False)

    def _on_failed(self, result):
        task = self.tasks.pop(result["id"], None)
        write_error_log("模型生成失败：\n" + result.get("error", ""))
        if task is None:
            return
        ctx = task["context"]
        if ctx == "blessing":
            overlay = task.get("overlay")
            if overlay is not None:
                try:
                    overlay.set_blessing("（模型暂时没有回应）")
                except RuntimeError:
                    pass
            return
        self._remove_row(task.get("typing"))
        if ctx == "reply" and self.history and self.history[-1].get("role") == "user":
            self.history.pop()
        self.add_message("（模型暂时没有回应，请再试一次。）", False, "🍃")
        self._set_chat_busy(False)

    # ------------------------- 用户操作 -------------------------
    def touch_streak(self):
        now = int(time.time() * 1000)
        if now - int(self.state.get("last_time", 0)) < 30000:
            self.state["streak"] += 1
        else:
            self.state["streak"] = 1
        self.state["last_time"] = now

    def begin_session(self, nick, mood, source, first_run=False):
        self.state["nickname"] = nick or "朋友"
        self.state["mood"] = mood
        self.state["source"] = source
        if first_run:
            self.state["streak"] = 0
            self.state["last_time"] = 0
        self.history = []
        self.update_header()
        self.save_state()
        context = {"nickname": self.state["nickname"], "mood": self.state["mood"], "source": self.state["source"]}
        self._start_poem("greeting", ("greeting", None, context))

    def run_welcome(self):
        """首次启动弹出欢迎框；之后直接进入并生成开场问候。"""
        if self.had_saved_state:
            self.begin_session(self.state["nickname"], self.state["mood"], self.state["source"], first_run=False)
            return
        dlg = WelcomeDialog(self, self.state)
        if dlg.exec_() == QDialog.Accepted:
            nick, mood, source = dlg.values()
            self.begin_session(nick, mood, source, first_run=True)
        else:
            self.close()

    def send_message(self):
        if self.chat_busy or self.voice_recording:
            return
        text = self.msg_input.text().strip()
        if not text:
            return
        self.msg_input.clear()
        self.state["message_count"] += 1
        hour = time.localtime().tm_hour
        if hour >= 22 or hour < 5:
            self.state["night_messages"] = int(self.state.get("night_messages", 0)) + 1
        if 5 <= hour < 8:
            self.state["early_messages"] = int(self.state.get("early_messages", 0)) + 1
        if self.voice_draft:
            self.state["voice_count"] = int(self.state.get("voice_count", 0)) + 1
        self.voice_draft = False
        self.touch_streak()
        self.add_message(text, True, "😊")
        tone, joy = judge(text)
        history = list(self.history)
        self._append_history("user", text)
        self._set_chat_busy(True)
        typing = self.add_message(THINKING_TEXT, False, "✍️", typing=True)
        self._submit({"job": "reply", "context": "reply", "text": text, "tone": tone,
                      "joy": joy, "history": history, "typing": typing})

    def on_emoji(self, emoji, val):
        if self.chat_busy or self.voice_recording:
            return
        self.touch_streak()
        self.state["joy"] = val
        used = self.state.get("emoji_used")
        if not isinstance(used, list):
            used = []
        if emoji not in used:
            used.append(emoji)
        self.state["emoji_used"] = used
        self.state["emoji_count"] = int(self.state.get("emoji_count", 0)) + 1
        self.update_meter()
        self.save_state()
        self.add_message(emoji, True, "😊")
        self.reward_coins(1, "表情互动")
        self.check_badges()
        self._start_poem("emoji", ("emoji", emoji))

    def surprise(self):
        if self.chat_busy or self.voice_recording:
            return
        self.touch_streak()
        self.state["care_count"] = int(self.state.get("care_count", 0)) + 1
        self.save_state()
        self._start_poem("care", ("care",))

    def buy_item(self, item_id):
        it = None
        for x in SHOP_ITEMS:
            if x["id"] == item_id:
                it = x
                break
        if it is None:
            return
        if self.state["coins"] < it["price"]:
            self.toast.show_message("金币还差一点点，多聊几句攒一攒吧～")
            return
        self.state["coins"] -= it["price"]
        self.state["purchases"][it["id"]] = int(self.state["purchases"].get(it["id"], 0)) + 1
        self.state["joy"] += it["joy"]
        self.update_meter()
        self.update_coins()
        self.save_state()
        self.render_shop()
        self.show_celebration(it)
        self.check_badges()

    def _clear_overlay(self, ref):
        if self.overlay is ref:
            self.overlay = None

    def show_celebration(self, item):
        if self.overlay is not None:
            try:
                self.overlay.close_overlay()
            except RuntimeError:
                self.overlay = None
        overlay = CelebrationOverlay(self, item)
        self.overlay = overlay
        overlay.destroyed.connect(lambda *_: self._clear_overlay(overlay))
        overlay.setGeometry(self.rect())
        overlay.show()
        overlay.raise_()
        overlay.start()
        context = {"item_name": item["name"], "joy": item["joy"]}
        self._submit({"job": "poem", "context": "blessing",
                      "args": ("blessing", None, context), "overlay": overlay})

    # ------------------------- 窗口事件 -------------------------
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.overlay is not None:
            try:
                self.overlay.setGeometry(self.rect())
            except RuntimeError:
                self.overlay = None

    def closeEvent(self, event):
        try:
            if self.voice_recorder is not None:
                self.voice_recorder.request_stop()
                self.voice_recorder.wait(4000)
        except Exception:
            pass
        try:
            self.worker.stop()
            self.worker.wait(12000)
        except Exception:
            pass
        try:
            self.reply_engine.shutdown()
        except Exception:
            pass
        event.accept()


# ==================== 程序入口 ====================

def run_self_test(engine, output_path, speech_service=None):
    """构建校验用：不显示欢迎框，实际走一遍 问候→聊天→兑换祝福，把结果写入 JSON。"""
    state_dir = tempfile.mkdtemp(prefix="happiness_selftest_")
    state_path = os.path.join(state_dir, "state.json")
    win = JoyCareWindow(engine, state_path, speech_service)
    report = {"ok": False, "frozen": bool(getattr(sys, "frozen", False)),
              "executable": sys.executable, "app_version": APP_VERSION,
              "model": "MiniCPM5-1B-Q4_K_M.gguf",
              "model_path": getattr(engine, "model_path", ""),
              "llama_dir": getattr(engine, "llama_dir", ""),
              "threads": getattr(engine, "threads", None),
              "voice_available": bool(speech_service is not None and speech_service.available),
              "voice_error": getattr(speech_service, "error", "") if speech_service is not None else "not created",
              "voice_device": getattr(speech_service, "device_name", "") if speech_service is not None else "",
              "voice_model_dir": getattr(speech_service, "model_dir", "") if speech_service is not None else "",
              "voice_model_load_seconds": round(getattr(speech_service, "model_load_seconds", 0.0), 3) if speech_service is not None else None,
              "badge_total": len(BADGE_DEFS)}
    ctx = {"step": 0, "t0": time.time(), "done": False, "timer": None}

    def finish(ok, error=""):
        if ctx["done"]:
            return
        ctx["done"] = True
        report["ok"] = ok
        if error:
            report["error"] = error
        report["elapsed_seconds"] = round(time.time() - ctx["t0"], 2)
        try:
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            Path(output_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
        except Exception:
            pass
        try:
            win.close()
            win.worker.wait(5000)
        except Exception:
            pass
        shutil.rmtree(state_dir, ignore_errors=True)
        QApplication.instance().exit(0 if ok else 1)

    def tick():
        if ctx["done"]:
            return
        try:
            if time.time() - ctx["t0"] > 60:
                finish(False, "self-test timeout")
                return
            step = ctx["step"]
            if step == 0:
                win.begin_session("自检小诗", "期待", "自己搜索", first_run=True)
                ctx["step"] = 1
            elif step == 1 and not win.chat_busy and len(win.messages) == 1:
                greeting = win.messages[0]
                assert greeting["self"] is False and len(greeting["text"]) >= 6
                if speech_service is not None and speech_service.available:
                    assert win.voice_btn.isEnabled()
                report["greeting"] = greeting["text"]
                report["greeting_seconds"] = round(time.time() - ctx["t0"], 2)
                ctx["t_reply"] = time.time()
                win.msg_input.setText("今晚的月亮真美")
                win.send_btn.click()
                ctx["step"] = 2
            elif step == 2 and not win.chat_busy and len(win.messages) == 3:
                reply = win.messages[-1]
                assert reply["self"] is False and len(reply["text"]) >= 6
                assert win.state["coins"] == 2 and "first_share" in win.state["badges"]
                report["reply"] = reply["text"]
                report["reply_seconds"] = round(time.time() - ctx["t_reply"], 2)
                report["state_after_chat"] = {k: win.state[k] for k in ("coins", "joy", "streak", "message_count")}
                report["state_after_chat"]["badges"] = list(win.state["badges"])
                win.state["coins"] = 100
                win.update_coins()
                win.save_state()
                win.render_shop()
                win.nav_shop.click()
                win.shop_buttons["sunbeam"].click()
                ctx["t_bless"] = time.time()
                ctx["step"] = 3
            elif step == 3 and win.overlay is not None and "正在为你" not in win.overlay.enc_label.text():
                blessing = win.overlay.enc_label.text()
                assert len(blessing) >= 5
                assert win.state["purchases"].get("sunbeam") == 1 and win.state["coins"] == 90
                report["blessing"] = blessing
                report["blessing_seconds"] = round(time.time() - ctx["t_bless"], 2)
                report["state_after_purchase"] = {k: win.state[k] for k in ("coins", "joy")}
                report["state_after_purchase"]["purchases"] = dict(win.state["purchases"])
                report["state_after_purchase"]["badges"] = list(win.state["badges"])
                finish(True)
        except Exception:
            finish(False, traceback.format_exc())

    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(60)
    ctx["timer"] = timer
    QTimer.singleShot(100, tick)
    return QApplication.instance().exec_()


def main():
    sys.excepthook = _excepthook
    argv = list(sys.argv)
    self_test_output = None
    if "--self-test" in argv:
        idx = argv.index("--self-test")
        self_test_output = argv[idx + 1] if idx + 1 < len(argv) else os.path.join(tempfile.gettempdir(), "happiness_selftest.json")
        del argv[idx:idx + 2]
    if hasattr(Qt, "AA_EnableHighDpiScaling"):
        QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    if hasattr(Qt, "AA_UseHighDpiPixmaps"):
        QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(argv)
    app.setApplicationName("Happiness")
    app.setOrganizationName("Happiness")
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLE)
    app.setFont(QFont("Microsoft YaHei UI", 10))
    try:
        speech_service = SpeechService(base_dir=app_base_dir())
    except Exception as exc:
        speech_service = None
        write_error_log("语音服务初始化失败：" + traceback.format_exc())
    voice_test_wav = os.environ.get("HAPPINESS_VOICE_TEST_WAV")
    if voice_test_wav:
        voice_out = os.environ.get("HAPPINESS_VOICE_TEST_OUTPUT") or os.path.join(tempfile.gettempdir(), "happiness_voice_test.json")
        report = {"available": bool(speech_service is not None and speech_service.available),
                  "device": getattr(speech_service, "device_name", "") if speech_service is not None else "",
                  "model_dir": getattr(speech_service, "model_dir", "") if speech_service is not None else "",
                  "wav": voice_test_wav, "text": ""}
        try:
            if speech_service is None or not speech_service.available:
                raise RuntimeError(getattr(speech_service, "error", "voice unavailable") or "voice unavailable")
            report["text"] = transcribe_wav(speech_service, voice_test_wav)
            report["ok"] = bool(report["text"])
        except Exception as exc:
            report["ok"] = False
            report["error"] = str(exc)
        try:
            Path(voice_out).parent.mkdir(parents=True, exist_ok=True)
            Path(voice_out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
        except Exception:
            pass
        sys.exit(0 if report.get("ok") else 1)
    try:
        if self_test_output:
            log_dir = Path(tempfile.gettempdir())
        else:
            log_dir = user_state_path().parent
        engine = MiniCPMEngine(base_dir=app_base_dir(), log_path=log_dir / "llama_server.log")
    except Exception as exc:
        if self_test_output:
            try:
                Path(self_test_output).write_text(
                    json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), encoding="utf8")
            except Exception:
                pass
        else:
            QMessageBox.critical(None, "喜悦关怀 · 启动失败",
                                 "无法启动本地 MiniCPM5 模型：\n%s" % exc)
        sys.exit(1)
    if self_test_output:
        sys.exit(run_self_test(engine, self_test_output, speech_service))
    state_path = user_state_path()
    win = JoyCareWindow(engine, state_path, speech_service)
    win.show()
    QTimer.singleShot(180, win.run_welcome)
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
