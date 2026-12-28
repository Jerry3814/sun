"""用 Daughter 诗词模型（model.safetensors）生成聊天回复。

原来的 Flask 应用用「关键词 + 随机语录模板」回复；这里把回复文本的生成
完全交给模型：

  * 用户的话如果每个字都能在模型词表里找到（简体自动转成词表里的繁体），
    就直接把用户的话当作诗头 "~用户的话"，让模型接着往下吟；
  * 否则按情绪/场景从词表内挑选一个主题词（如 "~花兒"、"~月兒"、"~暖"）
    作为诗头，让模型即兴作一首小诗；
  * 每次采样若干候选，按「用字丰富度 / 重复度」挑出最好的一首，
    再把繁体输出转回简体、按完整句子截到合适的长度。
"""
import os
import random
import re
import secrets
from collections import Counter

import numpy as np

from daughter_numpy import Daughter

# ---------------------------------------------------------------------------
# 繁简映射（模型词表是繁体/异体字；界面是简体）
# 每项两个字符：前 = 简体，后 = 繁体/异体；只影响文字形式，不影响模型权重。
# ---------------------------------------------------------------------------
_PAIRS = """
爱愛 来來 听聽 儿兒 梦夢 吗嗎 声聲 时時 见見 岁歲 记記 问問 谁誰
说說 给給 风風 么麼 轻輕 开開 这這 过過 归歸 会會 点點 们們 长長 唤喚
着著 愿願 为為 没沒 与與 样樣 乐樂 闻聞 间間 远遠 叶葉 头頭 几幾 个個
发髮 买買 识識 丝絲 写寫 欢歡 后後 红紅 两兩 尽盡 万萬 无無 犹猶 离離
云雲 亲親 寻尋 从從 灯燈 总總 处處 别別 随隨 戏戲 余餘 恋戀 当當 学學
迟遲 让讓 萤螢 飞飛 边邊 于於 猫貓 满滿 谢謝 忆憶 卖賣 许許 尘塵 诗詩
经經 将將 旧舊 泪淚 响響 页頁 华華 汉漢 蓝藍 铃鈴 够夠 树樹 价價 烟煙
换換 诉訴 复復 带帶 怀懷 黄黃 桥橋 盏盞 门門 终終 绣繡 轮輪 觉覺 双雙
话話 纸紙 债債 里裡 兴興 还還 难難 对對 错錯 变變 现現 脸臉 伤傷 关關
""".split()

_S2T = {}
for _tok in _PAIRS:
    if len(_tok) == 2 and _tok[0] != _tok[1]:
        _S2T[_tok[0]] = _tok[1]

_T2S = {t: s for s, t in _S2T.items() if len(s) == 1 and len(t) == 1}
_T2S.update({"裏": "里", "裡": "里", "妳": "你"})

# 各场景/情绪的备用诗头（只能使用模型词表里的字）
_SEEDS = {
    "identity": ["~你是誰", "~我的名字", "~你問我"],
    "greeting": ["~你好", "~你來了", "~今天好", "~見你"],
    "unhappy": ["~心", "~暖", "~月兒", "~夢", "~雨", "~星", "~夜"],
    "comfort": ["~心", "~暖", "~月兒", "~夢", "~雪", "~燈", "~風"],
    "thanks": ["~謝謝你", "~你真好"],
    "question": ["~為什麼", "~如何", "~月兒", "~花兒", "~夢"],
    "joy": ["~花兒", "~花", "~月", "~春風", "~春", "~歌", "~笑", "~星",
            "~雪", "~夢", "~今天好", "~我喜歡你", "~想你"],
    "care": ["~花兒", "~月", "~春風", "~星", "~暖", "~夢", "~雪", "~雨", "~歌"],
    "blessing": ["~花兒", "~春風", "~星", "~暖", "~歌", "~月兒", "~笑"],
    "emoji:😍": ["~我喜歡你", "~愛你", "~心", "~夢"],
    "emoji:🥳": ["~春", "~花", "~歌", "~笑", "~春風"],
    "emoji:😊": ["~花兒", "~今天好", "~笑", "~月兒"],
    "emoji:🙂": ["~月", "~夢", "~星", "~夜"],
    "emoji:😌": ["~月兒", "~雪", "~夜", "~夢", "~風"],
}

_TEMPERATURE = 0.9        # 采样温度（和 daughter.py 的默认 0.85 接近，稍高一点更少重复）
_GEN_TOKENS = 90          # 每次最多生成的新字数（之后会按句子裁剪）
_CANDIDATES = 4           # 每次生成候选数量，自动挑最好的一个
_MIN_LEN = 18             # 回复最少保留的字数
_MAX_LEN = 58             # 回复最多保留的字数
_PUNCT = "，。？！、；："
# 采样时的轻度重复惩罚：只作用于已经写出来的字，标点不罚。
_PRESENCE_PENALTY = 1.10
_FREQUENCY_PENALTY = 1.10
_NO_PENALTY = set("，。？！、；：~＊\n ")


class DaughterReply:
    def __init__(self, model):
        self.model = model
        self.vocab_chars = {ch for ch in model.vocab if ch not in "~＊\n "}
        # 启动时自检：所有备用诗头都必须是模型认识的字
        for group, seeds in _SEEDS.items():
            for seed in seeds:
                assert seed.startswith("~") and len(seed) > 1, seed
                bad = [ch for ch in seed[1:] if ch not in self.vocab_chars]
                assert not bad, "seed %r has unknown chars %r" % (seed, bad)
        assert "＊" not in self.vocab_chars

    @classmethod
    def load(cls, folder="."):
        return cls(Daughter.load(folder))

    # ------------------------- 对外接口 -------------------------
    def reply(self, text="", tone="joy"):
        """根据用户的话生成一条回复（模型输出，已转简体、裁成完整句子）。"""
        prompt = self._prompt_from_text(text)
        if prompt is None:
            prompt = self._seed(tone)
        return self._best_of(prompt)

    def poem(self, kind="care", emoji=None):
        """生成场景诗句：kind = care / blessing / greeting / emoji。"""
        if kind == "emoji":
            seeds = _SEEDS.get("emoji:%s" % emoji) or _SEEDS["joy"]
        else:
            seeds = _SEEDS.get(kind) or _SEEDS["care"]
        return self._best_of(random.choice(seeds))

    # ------------------------- 提示词 -------------------------
    def _seed(self, tone):
        return random.choice(_SEEDS.get(tone, _SEEDS["joy"]))

    def _prompt_from_text(self, text, limit=10):
        """把用户的话转成模型能读的诗头；有词表外的汉字则返回 None。"""
        out = []
        for ch in text or "":
            if ch.isspace():
                continue
            if ch in "，。？！":
                out.append(ch)
                continue
            mapped = _S2T.get(ch)
            if mapped is None and ch in self.vocab_chars:
                mapped = ch
            if mapped in self.vocab_chars:
                out.append(mapped)
                continue
            # 汉字不认识 -> 放弃原话，改用主题词；标点/表情/英文等忽略
            if "\u4e00" <= ch <= "\u9fff":
                return None
        s = "".join(out).strip("，。？！")
        if not s:
            return None
        s = s[:limit].strip("，。？！")
        return ("~" + s) if s else None

    # ------------------------- 生成与挑选 -------------------------
    def _sample(self, prompt, seed):
        """按 daughter.py 的方式逐字采样，额外加一点重复惩罚让诗句更干净。"""
        rng = np.random.default_rng(seed)
        ids, window = self.model.encode(prompt), []
        for i in ids[:-1]:
            window = self.model._push(window, i)
        nxt = ids[-1]
        generated = []
        for _ in range(_GEN_TOKENS):
            window = self.model._push(window, nxt)
            p = self.model.next_probs(window, _TEMPERATURE)
            for tok, count in Counter(generated).items():
                if self.model.vocab[tok] not in _NO_PENALTY:
                    p[tok] /= (_FREQUENCY_PENALTY ** count) * _PRESENCE_PENALTY
            p /= p.sum()
            nxt = int(rng.choice(len(p), p=p))
            generated.append(nxt)
        return self.model.decode(ids + generated)

    def _best_of(self, prompt):
        best = None
        for _ in range(_CANDIDATES):
            raw = self._sample(prompt, secrets.randbits(63))
            text = self._trim(self._format(raw))
            score = self._score(text)
            if best is None or score > best[0]:
                best = (score, text)
        return best[1]

    @staticmethod
    def _format(raw):
        """模型原始输出 -> 简体、单行、干净的文本。"""
        t = raw[1:] if raw.startswith("~") else raw
        t = t.replace("~", "").replace("＊", "")
        t = re.sub(r"\s+", "", t)
        t = "".join(_T2S.get(ch, ch) for ch in t)
        t = re.sub(r"([。！？])\1+", r"\1", t)
        t = re.sub(r"[，、]+([。！？])", r"\1", t)
        t = re.sub(r"([。！？])[，、]+", r"\1", t)
        return t

    @staticmethod
    def _trim(text):
        """在预算内尽量以完整句子结束。"""
        if len(text) <= _MAX_LEN and text[-1:] in "。！？":
            return text
        limit = min(len(text), _MAX_LEN)
        end = None
        for i in range(limit - 1, _MIN_LEN - 1, -1):
            if text[i] in "。！？":
                end = i + 1
                break
        if end is None:
            for i in range(limit - 1, -1, -1):
                if text[i] in "。！？":
                    end = i + 1
                    break
        if end is None:
            end = limit
            t = text[:end].rstrip("，、；：") + "。"
        else:
            t = text[:end]
        return t

    @staticmethod
    def _score(text):
        """用字越丰富、重复片段越少，分数越高。"""
        chars = [c for c in text if c not in _PUNCT]
        n = len(chars)
        if n == 0:
            return -1e9
        uniq = len(set(chars)) / n
        bigrams = [chars[i] + chars[i + 1] for i in range(n - 1)]
        max_bg = max(Counter(bigrams).values()) / len(bigrams) if bigrams else 1.0
        max_ch = max(Counter(chars).values()) / n
        score = uniq - 1.5 * max_bg - 0.25 * max_ch
        if n < 14:
            score -= 0.5
        return score


if __name__ == "__main__":
    import sys
    import time

    sys.stdout.reconfigure(encoding="utf-8")
    rep = DaughterReply.load(os.path.dirname(os.path.abspath(__file__)))
    print("=== 用户原话可映射（续写） ===")
    for sample in ["你好", "今天很开心", "我想你了", "我爱你", "你是谁", "你叫什么名字",
                   "谢谢你", "为什么会这样", "今晚的月亮真美", "我流泪了", "再见",
                   "我喜欢春天", "我心里很难过"]:
        t0 = time.time()
        print("%-14s -> %s  (%.2fs)" % (sample, rep.reply(sample, "joy"), time.time() - t0))
    print("\n=== 词表外/情绪回退 ===")
    for tone, sample in [("unhappy", "我好累啊"), ("comfort", "最近压力好大"),
                         ("greeting", "晚安"), ("thanks", "太感谢了"),
                         ("identity", "who are you"), ("joy", "讲个笑话吧")]:
        t0 = time.time()
        print("%-8s %-10s -> %s  (%.2fs)" % (tone, sample, rep.reply(sample, tone), time.time() - t0))
    print("\n=== 表情 / 关怀 / 问候 ===")
    for emoji in ["😍", "🥳", "😊", "🙂", "😌"]:
        print(emoji, "->", rep.poem("emoji", emoji))
    for kind in ["care", "greeting"]:
        print(kind, "->", rep.poem(kind))
