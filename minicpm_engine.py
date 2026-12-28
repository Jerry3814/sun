# -*- coding: utf-8 -*-
"""MiniCPM5-1B GGUF 本地对话引擎（llama.cpp llama-server）。

负责：
  * 自动寻找同目录的 runtime\\llama\\llama-server.exe 与 assets\\MiniCPM5-1B-Q4_K_M.gguf；
  * 以仅监听 127.0.0.1 的隐藏子进程启动本地推理服务，并在程序退出时关闭；
  * 用 OpenAI 兼容的 /v1/chat/completions 接口生成回复（No-Think 模式）；
  * 为聊天、问候、表情互动、随机关怀、兑换祝福构造提示词；
  * 每次生成 2 个候选，过滤明显的跑偏/复读/客服腔，再挑选更自然的一条。

回复文本完全由 MiniCPM5 模型生成；代码中只有角色设定、提示语与质量过滤规则。
"""
import atexit
import ctypes
import json
import os
import random
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

MODEL_FILENAME = "MiniCPM5-1B-Q4_K_M.gguf"
SERVER_ALIAS = "minicpm5"

# ==================== 角色设定与提示 ====================

CHAT_SYSTEM = (
    "你是多多，「喜悦关怀」里的关怀伙伴，也是用户温柔、真诚的知心朋友。"
    "请始终用简短自然的简体中文口语回复，像朋友一样先接住对方的情绪："
    "TA开心就具体地为TA高兴，TA难过、疲惫或委屈就先共情和安慰，不说教、不写诗、不堆砌辞藻，"
    "不用“欢迎光临”“有什么可以帮您”之类客服套话，不要自称AI、助手、语言模型或MiniCPM。"
    "可以少量使用贴切的emoji。回复一般一到三句话。"
)

# 少量对话风格示范：仅用于把 1B 小模型的角色、语气稳定在“知心朋友”，
# 运行时不会直接输出这些示例；每一条回复都由模型现场生成。
CHAT_SHOTS = [
    ("你好呀，多多！", "你好呀！我是多多，很高兴见到你～今天想和我聊点什么？😊"),
    ("你是谁呀？", "我是多多，喜悦关怀里的关怀伙伴，会认真听你说话，陪你聊开心的事，也陪你度过难过的时候。"),
    ("谢谢你一直陪着我。", "不用谢呀，能陪着你我也很开心。以后不管是开心的事还是烦心事，都可以来告诉我。"),
    ("晚安，多多。", "晚安～愿你今晚睡个好觉，做个甜甜的好梦，明天见🌙"),
    ("我今天好累啊，什么都不想做。", "辛苦啦，先抱抱你。累了就安心歇一歇，不用勉强自己做什么，我在这里陪着你。"),
]

TASK_SYSTEM = (
    "你是多多，「喜悦关怀」里温柔、真诚的关怀伙伴。"
    "请始终使用简短自然的简体中文口语，直接对朋友说话；"
    "不要自称AI、助手、语言模型或MiniCPM，不要用客服套话，不要写诗或堆砌辞藻。"
    "可以少量使用贴切的emoji。"
)

EMOJI_MOODS = {
    "😍": ("狂喜", "像放烟花一样特别开心、特别兴奋"),
    "🥳": ("庆祝", "开心得想要庆祝"),
    "😊": ("愉快", "轻松又愉快"),
    "🙂": ("满足", "踏实又满足"),
    "😌": ("安宁", "平静又安宁"),
}

# ==================== 采样与质量过滤参数 ====================

TEMPERATURE = 0.7          # 官方 No-Think 推荐
TOP_P = 0.95               # 官方 No-Think 推荐
REPEAT_PENALTY = 1.08
PRESENCE_PENALTY = 0.1
CHAT_MAX_TOKENS = 160
TASK_MAX_TOKENS = 120
CANDIDATES = 3             # 正常每条回复生成 3 个候选，择优
MAX_CANDIDATES = 5         # 若候选都有明显毛病，最多再补采 2 次

# 出现这些片段说明模型跑偏/跳出角色/开始复读，直接丢弃该候选
_HARD_REJECT = [
    "回答出错", "逻辑问题", "环境配置", "请检查你的输入", "重新输入",
    "MiniCPM", "minicpm", "语言模型", "人工智能", "AI助手", "AI 助手",
    "智能助手", "虚拟助手", "我是AI", "作为AI", "作为 AI", "作为人工智能",
    "作为语言模型", "作为助手", "哦哦哦哦", "啊啊啊啊", "呜呜呜呜", "禁止重复",
    "你是多多吗", "你叫多多", "你才是多多", "多谢你如此", "谢谢你陪伴我",
    "谢谢你陪着我", "感谢你一直陪着我", "听到你的鼓励",
    "你是多多", "谢谢你的信任", "谢谢你的陪伴", "谢谢你的鼓励",
    "让我为你", "希望你喜欢", "请随时告诉我", "有其他需要", "如果你有其他",
    "需要什么支持", "小助手", "专属助手", "我是助手", "劳烦你告诉我",
    "哦哦哦", "的的", "了了", "是是", "我我", "你你",
]
_REPEAT_RUN = re.compile(r"(.)\1{3,}")

# 客服腔等不够像朋友的表达：不直接拒绝，但在候选中扣分
_SOFT_PENALTIES = [
    ("欢迎光临", 2.5), ("有什么我可以帮", 2.5), ("有什么可以帮", 2.5),
    ("有什么需要帮", 2.0), ("需要帮助吗", 1.8), ("需要帮忙", 1.5),
    ("需要我帮", 1.2), ("我可以帮", 1.0), ("我可以为你", 1.2),
    ("很高兴为您", 2.0), ("请问有什么", 2.0), ("尽管告诉我", 0.8),
    ("随时告诉我", 0.5), ("随时找我", 0.5), ("请告诉我", 0.5),
    ("有什么想和我聊", 0.4), ("有什么想聊", 0.4), ("想聊点什么", 0.4),
    ("有什么我可以做", 2.5), ("有什么需要做", 1.5), ("有什么想做的", 0.8),
    ("攻略", 1.0), ("小世界", 1.2), ("好久不见", 0.8),
    ("亲爱的朋友", 0.6), ("亲爱的", 0.3),
    ("不过别忘了", 0.6), ("才是最重要的", 0.4),
    ("多多世界", 2.0), ("多多小店", 2.0), ("小店", 1.5), ("平台", 1.2),
    ("欢迎随时回来", 0.8), ("有什么想和我", 0.4), ("有什么可以为你", 1.5),
    ("快乐源泉", 1.8), ("你们的", 0.8), ("温暖的地方", 0.6),
    ("发光发热", 0.6), ("继续发光", 0.6), ("明天继续", 0.4),
    ("帮助你", 0.8), ("为你提供", 1.0), ("我的心里", 0.4), ("找我聊聊", 0.3),
    ("发消息", 1.0),
]

# 随机关怀的“意思种子”：只规定想传达的关心，具体怎么措辞由模型生成
CARE_TOPICS = [
    "今天辛苦了，累了就允许自己休息一下，不必时刻都很坚强。",
    "不管今天过得怎么样，你都值得被温柔对待，记得好好照顾自己。",
    "慢一点也没关系，我会一直在这里陪着你。",
    "心里闷的时候，先深呼吸一下，给自己一个拥抱，你已经做得很好了。",
    "你不是一个人，难过的时候不用硬撑，我会在这里陪着你。",
    "别对自己太苛刻，哪怕只是很小的一步，也值得肯定，你已经在努力生活了。",
    "如果今天有点辛苦，就给自己倒杯温水，慢慢呼吸，我陪着你。",
    "你不必总是那么懂事、那么努力，偶尔也要把温柔留一点给自己。",
]

_EMPATHY_WORDS = [
    "心疼", "抱抱", "辛苦", "不容易", "难受", "难过", "委屈", "理解", "懂你",
    "陪着你", "陪你", "在这里", "想家", "想念", "孤单", "失落", "慢慢来",
    "没关系", "允许", "倾听", "听你说",
]
_DISMISSIVE = [
    ("想不开", 3.0), ("没什么大不了", 2.5), ("别太担心", 1.2), ("别担心", 0.8),
    ("不用担心", 0.8), ("很正常", 1.2), ("人之常情", 0.6), ("多睡", 1.2),
    ("睡一觉", 1.0), ("早点休息", 0.8), ("明天再", 1.0), ("明天会更好", 1.0),
    ("调整心态", 1.6), ("学会调整", 1.6), ("规划", 1.0), ("小建议", 1.0),
    ("给你一些小建议", 1.5), ("振作", 1.2), ("坚强点", 1.2), ("不要想太多", 1.2),
    ("别太在意", 0.8), ("好好努力", 1.0), ("继续加油", 0.5), ("加油哦", 0.3),
    ("想开点", 2.0), ("身体会好的", 1.0),
]
_POSITIVE_FEEDBACK = [
    "太好了", "真棒", "好棒", "太棒", "真厉害", "太厉害", "好厉害", "厉害",
    "为你高兴", "替你开心", "真为你", "为你开心", "恭喜", "了不起", "真好",
    "真不错", "太不错", "真优秀", "值得骄傲", "很有成就感", "棒极了", "真了不起",
    "替你感到高兴", "为你感到高兴", "太让人开心",
]
_HAPPY_KILLERS = [
    ("拖延症", 2.5), ("散漫", 2.5), ("不想做", 1.8), ("规划计划", 1.5),
    ("明天我们", 0.8), ("压力", 1.2), ("说教", 1.5), ("应该", 0.4),
]
_THANKS_POSITIVE = [
    "不用谢", "不客气", "别客气", "能陪你", "愿意陪", "很开心", "我也很开心",
    "一直陪", "陪伴", "举手之劳", "应该的", "乐意",
]
_THANKS_OFFTOPIC = [
    "晚安", "早点休息", "睡吧", "快睡", "睡会儿", "多睡", "明天再", "累了",
    "好好休息", "休息一下",
]
_GREETING_POSITIVE = ["你好", "嗨", "哈喽", "早", "很高兴", "欢迎", "见到你", "来啦", "来了"]
_TOPIC_STOP_CHARS = set("我你他她它的了是在和就也都很真好啊呀吧呢吗这那有会要想说请给把被让到过着得地之与及并而但却还又再才只个些么什怎样为以于对其此不没太多一下分享")


def _count_any(text, words):
    return sum(1 for w in words if w in text)


def _content_chars(text):
    return {c for c in (text or "") if "\u4e00" <= c <= "\u9fff" and c not in _TOPIC_STOP_CHARS}


def _chat_intent_adjust(text, user_text, tone):
    """根据用户这句话的意图，对候选回复做加减分（不生成文本）。"""
    adj = _chat_intent_adjust_core(text, user_text, tone)
    if "晚安" not in (user_text or "") and any(k in (text or "") for k in ("晚安", "好梦", "早点睡", "睡个好觉")):
        adj += 1.0
    u = user_text or ""
    sad_cues = tone in ("unhappy", "comfort") or any(
        k in u for k in ("想家", "想念", "孤独", "委屈", "失恋", "难受", "想哭", "心碎", "难过", "伤心", "压力", "累")
    )
    if tone == "joy" and not sad_cues:
        topic = _content_chars(u)
        if len(topic) >= 2:
            overlap = len(topic & set(text or ""))
            ratio = overlap / float(len(topic))
            if ratio >= 0.25:
                adj -= min(1.0, 0.5 + ratio * 0.6)
            elif overlap == 0:
                adj += 0.35
    return adj


def _chat_intent_adjust_core(text, user_text, tone):
    t = text or ""
    u = user_text or ""
    adj = 0.0
    if "晚安" in u:
        if "晚安" not in t and "好梦" not in t:
            adj += 2.0
        if any(k in t for k in ("早上好", "早安", "早！", "早呀", "阳光", "元气满满")):
            adj += 1.2
        if "？" in t or "?" in t:
            adj += 1.0
        return adj
    if tone == "identity" or any(k in u for k in ("你是谁", "叫什么", "你的名字")):
        if "多多" not in t:
            adj += 2.5
        return adj
    if tone == "thanks" or "谢谢" in u or "感谢" in u:
        if _count_any(t, _THANKS_POSITIVE) == 0:
            adj += 1.8
        if any(k in t for k in _THANKS_OFFTOPIC):
            adj += 1.4
        return adj
    sad = tone in ("unhappy", "comfort") or any(
        k in u for k in ("想家", "想念", "孤独", "委屈", "失恋", "难受", "想哭", "心碎", "难过", "伤心", "压力", "累")
    )
    if sad:
        pos = _count_any(t, _EMPATHY_WORDS)
        if pos == 0:
            adj += 1.3
        else:
            adj -= min(0.9, 0.3 * pos)
        for w, p in _DISMISSIVE:
            if w in t:
                adj += p
        return adj
    if tone == "joy" and any(k in u for k in _HAPPY_CUES):
        pos = _count_any(t, _POSITIVE_FEEDBACK)
        if pos == 0:
            adj += 1.3
        else:
            adj -= min(0.8, 0.3 * pos)
        for w, p in _HAPPY_KILLERS:
            if w in t:
                adj += p
        return adj
    if tone == "greeting":
        if _count_any(t, _GREETING_POSITIVE) == 0:
            adj += 0.8
        for w, p in [("客人", 1.5), ("好奇", 0.6), ("有什么特别", 0.8), ("多多世界", 2.0),
                     ("小世界", 1.2), ("多多小店", 2.0), ("小店", 1.5), ("平台", 1.2)]:
            if w in t:
                adj += p
        return adj
    return adj


def _greeting_adjust(text, nick):
    adj = 0.0
    if nick and nick not in text:
        adj += 3.0
    for w, p in [("多多世界", 2.0), ("多多小店", 2.0), ("小店", 1.5), ("平台", 1.5),
                 ("客服", 2.0), ("帮助", 1.0), ("有什么可以", 1.5), ("有什么想", 0.5),
                 ("好久不见", 1.0), ("小明", 1.5), ("小红", 1.5), ("小美", 1.5), ("小丽", 1.5),
                 ("小宝贝", 1.5), ("宝贝", 1.2), ("小可爱", 0.8)]:
        if w in text:
            adj += p
    return adj


def _emoji_adjust(text, label, emoji):
    adj = 0.0
    if (label and label in text) or (emoji and emoji in text):
        adj -= 0.4
    if "让我感到" in text or "让我觉得" in text:
        adj += 0.8
    for w, p in [("为朋友的", 1.2), ("朋友点了", 0.8), ("朋友点亮", 0.8),
                 ("感谢你为我", 1.0), ("为我带来", 0.8)]:
        if w in text:
            adj += p
    return adj


def _care_adjust(text):
    adj = 0.0
    for w, p in _DISMISSIVE:
        if w in text:
            adj += p
    for w, p in [("提供支持", 1.0), ("支持你", 0.4), ("帮助", 0.8), ("服务", 1.0), ("为您", 1.0)]:
        if w in text:
            adj += p
    if len(text) < 14:
        adj += 0.6
    return adj

_HAPPY_CUES = [
    "开心", "高兴", "快乐", "兴奋", "完成", "成就感", "好棒", "太棒", "喜欢",
    "幸福", "好消息", "顺利", "成功", "哈哈", "满足", "期待", "愉快",
]

# 根据用户这句话的性质，在系统提示末尾追加一句本轮重点（不是回复内容）
def _tone_hint(text, tone):
    t = text or ""
    if "晚安" in t:
        return "本轮提示：用户正在对你说晚安。请只温柔地道晚安并祝TA好梦，不要说早上好，不要提问。"
    if tone == "identity" or any(k in t for k in ("你是谁", "叫什么", "你的名字")):
        return "本轮提示：用户问你是谁。请自然地说“我是多多，喜悦关怀里的关怀伙伴”，不要说自己是AI、助手或模型；用户不是多多，不要对用户说“你是多多”，也不要反问。"
    if tone == "unhappy" or any(k in t for k in ("想家", "想念", "孤独", "委屈", "失恋", "难受", "想哭", "心碎", "难过")):
        return "本轮提示：用户正感到难过、委屈或思念。请先用一两句话共情和安慰TA，认真接住TA的情绪，不要敷衍，不要急着讲道理或给一堆建议，不要问“需要什么帮助”。"
    if tone == "comfort":
        return "本轮提示：用户正感到疲惫或压力大。请先心疼TA、安慰TA，让TA感到被理解，可以温柔地劝TA歇一歇，不要催TA努力，不要用客服腔。"
    if tone == "thanks":
        return "本轮提示：用户在感谢你的陪伴。请开心地接受这份感谢，并告诉TA你会继续陪着TA；不要反过来对用户说“谢谢你的陪伴/信任”，不要突然说晚安，也不要提任何“帮助”。"
    if tone == "greeting":
        return "本轮提示：用户正在亲切地打招呼。请像好朋友一样自然回应，不要用“欢迎光临”“有什么可以帮您”“需要帮助吗”之类的客套话。"
    if tone == "question":
        return "本轮提示：用户在向你提一个问题。请用简短、真诚、口语化的一两句话回应；不确定的事就坦诚说不知道，不要编造。"
    if tone == "joy" and any(k in t for k in _HAPPY_CUES):
        return "本轮提示：用户正在分享开心的事或成就感。请具体地为TA感到高兴，回应TA分享的细节，不要转到疲惫、压力或说教上。"
    return ""


class EngineError(RuntimeError):
    pass


def app_base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _first_existing(paths):
    for p in paths:
        if p and os.path.isfile(p):
            return os.path.abspath(p)
    return None


def find_model_path():
    env = os.environ.get("HAPPINESS_MODEL_PATH")
    base = app_base_dir()
    return _first_existing([
        env,
        os.path.join(base, "assets", MODEL_FILENAME),
        os.path.join(base, "models", MODEL_FILENAME),
        os.path.join(base, MODEL_FILENAME),
    ])


def find_llama_dir():
    env = os.environ.get("HAPPINESS_LLAMA_DIR")
    base = app_base_dir()
    for d in (env, os.path.join(base, "runtime", "llama"), os.path.join(base, "llama")):
        if d and os.path.isfile(os.path.join(d, "llama-server.exe")):
            return os.path.abspath(d)
    return None


def _log_tail(path, n=12):
    try:
        lines = Path(path).read_text(encoding="utf8", errors="replace").splitlines()
        return "\n".join(lines[-n:])
    except Exception:
        return ""


class _JobObject:
    """Windows Job Object：父进程退出时自动结束 llama-server，避免残留后台进程。"""

    def __init__(self):
        self.handle = None
        if os.name != "nt":
            return
        try:
            from ctypes import wintypes

            class BASIC(ctypes.Structure):
                _fields_ = [
                    ("PerProcessUserTimeLimit", ctypes.c_int64),
                    ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t),
                    ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t),
                    ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD),
                ]

            class IOC(ctypes.Structure):
                _fields_ = [
                    ("ReadOperationCount", ctypes.c_uint64),
                    ("WriteOperationCount", ctypes.c_uint64),
                    ("OtherOperationCount", ctypes.c_uint64),
                    ("ReadTransferCount", ctypes.c_uint64),
                    ("WriteTransferCount", ctypes.c_uint64),
                    ("OtherTransferCount", ctypes.c_uint64),
                ]

            class EXTENDED(ctypes.Structure):
                _fields_ = [
                    ("BasicLimitInformation", BASIC),
                    ("IoInfo", IOC),
                    ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t),
                ]

            k32 = ctypes.windll.kernel32
            k32.CreateJobObjectW.restype = wintypes.HANDLE
            k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
            h = k32.CreateJobObjectW(None, None)
            if not h:
                return
            info = EXTENDED()
            info.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
            ok = k32.SetInformationJobObject(
                wintypes.HANDLE(h), 9, ctypes.byref(info), ctypes.sizeof(info)
            )
            if ok:
                self.handle = h
            else:
                k32.CloseHandle(wintypes.HANDLE(h))
        except Exception:
            self.handle = None

    def assign(self, proc):
        if not self.handle or os.name != "nt":
            return
        try:
            from ctypes import wintypes

            k32 = ctypes.windll.kernel32
            k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
            k32.AssignProcessToJobObject.restype = wintypes.BOOL
            k32.AssignProcessToJobObject(wintypes.HANDLE(self.handle), wintypes.HANDLE(int(proc._handle)))
        except Exception:
            pass

    def close(self):
        if self.handle and os.name == "nt":
            try:
                from ctypes import wintypes

                ctypes.windll.kernel32.CloseHandle(wintypes.HANDLE(self.handle))
            except Exception:
                pass
        self.handle = None


class MiniCPMEngine:
    """本地 llama-server 的启停与对话调用。"""

    def __init__(self, model_path=None, llama_dir=None, threads=None, ctx_size=4096,
                 log_path=None, startup_timeout=120, base_dir=None):
        self.base_dir = base_dir or app_base_dir()
        self.model_path = os.path.abspath(model_path) if model_path else find_model_path()
        self.llama_dir = os.path.abspath(llama_dir) if llama_dir else find_llama_dir()
        if not self.model_path or not os.path.isfile(self.model_path):
            raise EngineError("找不到模型文件 %s" % MODEL_FILENAME)
        if not self.llama_dir or not os.path.isfile(os.path.join(self.llama_dir, "llama-server.exe")):
            raise EngineError("找不到本地推理运行时 runtime\\llama\\llama-server.exe")
        cpu = os.cpu_count() or 8
        self.threads = int(threads or max(4, min(8, cpu)))
        self.ctx_size = int(ctx_size)
        self.startup_timeout = startup_timeout
        self.log_path = Path(log_path) if log_path else Path(self.base_dir) / "llama_server.log"
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
        except Exception:
            self.log_path = Path(os.environ.get("TEMP", ".")) / "happiness_llama_server.log"
        self.port = None
        self.process = None
        self._log_handle = None
        self._job = None
        self._stopping = False
        self._start()
        atexit.register(self.shutdown)

    # ------------------------- 服务生命周期 -------------------------
    @staticmethod
    def _free_port():
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]
        finally:
            s.close()

    def _start(self):
        self.port = self._free_port()
        exe = os.path.join(self.llama_dir, "llama-server.exe")
        cmd = [
            exe, "-m", self.model_path,
            "--host", "127.0.0.1", "--port", str(self.port),
            "-c", str(self.ctx_size), "-t", str(self.threads),
            "-ngl", "0", "-np", "1", "--no-webui",
            "--reasoning", "off", "--alias", SERVER_ALIAS,
        ]
        creationflags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        try:
            self._log_handle = open(self.log_path, "wb", buffering=0)
            self.process = subprocess.Popen(
                cmd, cwd=self.llama_dir, stdin=subprocess.DEVNULL,
                stdout=self._log_handle, stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )
        except Exception as exc:
            raise EngineError("启动本地模型服务失败：%s" % exc)
        self._job = _JobObject()
        self._job.assign(self.process)
        url = "http://127.0.0.1:%d/health" % self.port
        t0 = time.time()
        while time.time() - t0 < self.startup_timeout:
            if self.process.poll() is not None:
                tail = _log_tail(self.log_path)
                raise EngineError("本地模型服务提前退出（退出码 %s）。\n%s" % (self.process.returncode, tail))
            try:
                with urllib.request.urlopen(url, timeout=1.5) as r:
                    if r.status == 200:
                        return
            except Exception:
                pass
            time.sleep(0.15)
        self.shutdown()
        raise EngineError("本地模型启动超时。\n%s" % _log_tail(self.log_path))

    def shutdown(self):
        if self._stopping:
            return
        self._stopping = True
        proc = self.process
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except Exception:
                        proc.kill()
                        proc.wait(timeout=3)
            except Exception:
                pass
        self.process = None
        try:
            if self._job is not None:
                self._job.close()
        except Exception:
            pass
        self._job = None
        try:
            if self._log_handle is not None:
                self._log_handle.close()
        except Exception:
            pass
        self._log_handle = None

    # ------------------------- HTTP 调用 -------------------------
    def _complete(self, messages, max_tokens, temperature=TEMPERATURE, top_p=TOP_P):
        if self.process is None or self.process.poll() is not None:
            raise EngineError("本地模型服务已停止运行。")
        payload = {
            "model": SERVER_ALIAS,
            "messages": messages,
            "max_tokens": int(max_tokens),
            "temperature": float(temperature),
            "top_p": float(top_p),
            "repeat_penalty": REPEAT_PENALTY,
            "presence_penalty": PRESENCE_PENALTY,
            "seed": random.randint(0, 2 ** 31 - 1),
            "chat_template_kwargs": {"enable_thinking": False},
            "stream": False,
        }
        data = json.dumps(payload, ensure_ascii=False).encode("utf8")
        req = urllib.request.Request(
            "http://127.0.0.1:%d/v1/chat/completions" % self.port,
            data=data, headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                result = json.loads(r.read().decode("utf8"))
            content = result["choices"][0]["message"].get("content") or ""
            # 防御性处理：即使服务端模板设置不同，也去掉可能残留的思考段
            content = re.sub(r"<think>.*?</think>", "", content, flags=re.S)
            return content
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf8", "replace")[:300]
            except Exception:
                pass
            raise EngineError("本地模型返回错误 HTTP %s %s" % (exc.code, body))
        except Exception as exc:
            raise EngineError("调用本地模型失败：%s" % exc)

    # ------------------------- 输出清洗与挑选 -------------------------
    @staticmethod
    def _clean(text):
        t = (text or "").strip()
        t = re.sub(r"^\s*(多多|小多)\s*[:：]\s*", "", t)
        t = re.sub(r"^（[^（）]{1,18}）\s*", "", t)
        t = t.replace("<|im_end|>", "").strip()
        t = re.sub(r"\*\*(.+?)\*\*", r"\1", t)
        t = re.sub(r"^#{1,4}\s*", "", t, flags=re.M)
        t = re.sub(r"^\s*\d+[\.、)）]\s*", "", t, flags=re.M)
        t = t.replace("**", "").replace("__", "")
        t = re.sub(r"[ \t]+\n", "\n", t)
        t = re.sub(r"\n{3,}", "\n\n", t)
        return t.strip()

    @staticmethod
    def _assess(text, extra_service_penalty=0.0, short_preferred=False):
        """返回 (是否硬拒绝, 扣分)。"""
        if not text:
            return True, 0.0
        for bad in _HARD_REJECT:
            if bad in text:
                return True, 0.0
        if _REPEAT_RUN.search(text):
            return True, 0.0
        visible = [c for c in text if c not in " \t\r\n，。！？、；：,.!?~～…—\"'“”‘’（）()"]
        n = len(visible)
        if n < 4:
            return True, 0.0
        penalty = extra_service_penalty
        for phrase, p in _SOFT_PENALTIES:
            if phrase in text:
                penalty += p
        questions = text.count("？") + text.count("?")
        if questions > 1:
            penalty += 0.5 * (questions - 1)
        if extra_service_penalty > 0 and questions >= 1:
            penalty += 0.8 * questions
        if n > 110:
            penalty += 0.6
        if short_preferred and n < 18:
            penalty += 0.15 * (18 - n)
        if short_preferred and n > 55:
            penalty += 0.4 + (n - 55) * 0.03
        if n < 8:
            penalty += 0.5
        chars = [c for c in visible if c not in "，。！？、；：,.!?…—“”‘’"]
        if len(chars) >= 8:
            bigrams = [chars[i] + chars[i + 1] for i in range(len(chars) - 1)]
            top = max(Counter(bigrams).values()) / len(bigrams)
            if top > 0.45:
                return True, 0.0
            if top > 0.28:
                penalty += 1.2
        return False, penalty

    def _best_of(self, messages, max_tokens, for_chat=True, extra_service_penalty=0.0,
                 exact_penalties=None, adjust_fn=None):
        best = None
        fallback = None
        for attempt in range(MAX_CANDIDATES):
            # 正常采满 CANDIDATES 个就停；若目前最佳候选仍有明显毛病，就继续补采
            if attempt >= CANDIDATES and best is not None and best[2] <= 0.0:
                break
            raw = self._complete(messages, max_tokens)
            text = self._clean(raw)
            if not text:
                continue
            if fallback is None:
                fallback = text
            hard, penalty = self._assess(text, extra_service_penalty, short_preferred=not for_chat)
            if hard:
                continue
            raw_penalty = penalty - extra_service_penalty
            if adjust_fn is not None:
                adj = adjust_fn(text)
                penalty += adj
                raw_penalty += adj
            if for_chat and exact_penalties and text in exact_penalties:
                penalty += 0.45
                raw_penalty += 0.45
            if for_chat and (text.startswith("（") or text.startswith("(")):
                penalty += 1.0
                raw_penalty += 1.0
            score = -penalty
            if best is None or score > best[0]:
                best = (score, text, raw_penalty)
        if best is None:
            return fallback or ""
        return best[1]

    # ------------------------- 对话与场景接口 -------------------------
    def chat(self, text, history=None, tone="joy"):
        """正常聊天：系统角色 + 少量风格示范 + 最近对话历史 + 用户本轮输入。"""
        system = CHAT_SYSTEM
        hint = _tone_hint(text, tone)
        if hint:
            system = system + "\n" + hint
        messages = [{"role": "system", "content": system}]
        for u, a in CHAT_SHOTS:
            messages.append({"role": "user", "content": u})
            messages.append({"role": "assistant", "content": a})
        if history:
            for item in history[-12:]:
                role = item.get("role")
                content = item.get("content", "")
                if role in ("user", "assistant") and content:
                    messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": text})
        return self._best_of(
            messages, CHAT_MAX_TOKENS, for_chat=True,
            exact_penalties={a for _, a in CHAT_SHOTS},
            adjust_fn=lambda t: _chat_intent_adjust(t, text, tone),
        )

    def reply(self, text, tone="joy", history=None):
        return self.chat(text, history=history, tone=tone)

    def poem(self, kind="care", emoji=None, context=None):
        """场景生成：greeting / emoji / care / blessing。"""
        context = context or {}
        strict = True
        if kind == "greeting":
            nick = context.get("nickname") or "朋友"
            mood = context.get("mood") or "开心"
            user = (
                "请用一到两句话自然、温暖地向新朋友「%s」问好：直接称呼TA的名字，欢迎TA来到这里，"
                "并温柔地呼应TA此刻「%s」的心情。只写问候的话，像知心朋友，"
                "不要提问，不要用“平台”“客服”“帮助”等字眼。" % (nick, mood)
            )
            system = TASK_SYSTEM
        elif kind == "emoji":
            label, feeling = EMOJI_MOODS.get(emoji, ("开心", "很开心"))
            user = (
                "请用一到两句话温暖、具体地回应朋友："
                "朋友刚刚点亮了「%s」表情%s，是朋友此刻心里%s。请直接对朋友说，"
                "可以呼应TA的开心，但不要描述多多自己的感受，不要分析或解释，不要提问。"
                % (label, emoji or "", feeling)
            )
            system = TASK_SYSTEM
        elif kind == "blessing":
            item_name = context.get("item_name") or "小礼物"
            joy = context.get("joy")
            gain = ("它让朋友的喜悦指数增加了%d" % int(joy)) if joy is not None else "这代表着满满的心意"
            user = (
                "请为朋友刚兑换的礼物「%s」送上一句简短、温暖的祝福。"
                "%s。只写祝福语本身，约20到45字，不要提问，不要用客服套话，不要加标题或格式。"
                % (item_name, gain)
            )
            system = TASK_SYSTEM
        else:  # care / 随机关怀
            topic = random.choice(CARE_TOPICS)
            user = (
                "请把下面这层意思用温暖、自然的一两句话对朋友说出来，约25到45字；"
                "只写对朋友说的那句话，不要提问，不要用客服套话，不要加解释或标题：%s" % topic
            )
            system = TASK_SYSTEM
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        adjust_fn = None
        if kind == "greeting":
            nick = context.get("nickname") or "朋友"
            adjust_fn = lambda t: _greeting_adjust(t, nick)
        elif kind == "emoji":
            label = EMOJI_MOODS.get(emoji, ("开心", ""))[0]
            adjust_fn = lambda t: _emoji_adjust(t, label, emoji)
        elif kind == "care":
            adjust_fn = _care_adjust
        reply = self._best_of(messages, TASK_MAX_TOKENS, for_chat=False,
                              extra_service_penalty=(1.2 if strict else 0.0),
                              adjust_fn=adjust_fn)
        if kind == "greeting":
            nick = context.get("nickname") or "朋友"
            if reply and nick not in reply:
                reply = nick + "，" + reply
        return reply

    def warmup(self):
        """可选预热：让第一次真实请求更快。"""
        try:
            self._complete([
                {"role": "system", "content": TASK_SYSTEM},
                {"role": "user", "content": "请用一句话向新朋友问好。"},
            ], 24)
            return True
        except Exception:
            return False


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    eng = MiniCPMEngine()
    try:
        print("server ready on port", eng.port, "threads", eng.threads)
        for sample in ["你好呀，今天第一次来这里～", "谢谢你一直陪着我。", "你是谁呀？",
                       "晚安，多多。", "我今天好累啊，什么都不想做。", "我有点想家了。"]:
            t0 = time.time()
            reply = eng.reply(sample)
            print("USER:", sample)
            print("BOT (%.2fs):" % (time.time() - t0), reply)
    finally:
        eng.shutdown()
