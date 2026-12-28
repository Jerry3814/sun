# -*- coding: utf-8 -*-
"""离线语音输入：sounddevice 采集麦克风 + Vosk 中文小模型实时识别。

设计：
  * SpeechService 在程序启动时加载一次 Vosk 模型并挑选默认输入设备；
  * 每次点击语音按钮创建一个 VoiceRecorder 后台线程，边录边识别；
  * partial 信号发送实时识别的文字，recognized 发送最终整句，failed 发送错误/没听清提示；
  * 说话停顿约 1.1 秒自动结束，也可以再次点击按钮手动停止；
  * 完全离线，不需要联网，也不会上传音频。
"""
import json
import os
import queue
import re
import sys
import threading
import time
from PyQt5.QtCore import QThread, pyqtSignal

MODEL_DIR_NAME = "vosk-model-small-cn-0.22"
SAMPLE_RATE = 16000
BLOCK_SIZE = 1600                 # 0.1 秒一帧
END_SILENCE_SECONDS = 1.1         # 说话后停顿多久自动结束
NO_SPEECH_TIMEOUT = 8.0           # 一直没听到说话就自动结束
MAX_RECORD_SECONDS = 30.0         # 单次最长录音


def app_base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def find_voice_model_dir(base_dir=None):
    base = base_dir or app_base_dir()
    env = os.environ.get("HAPPINESS_VOSK_MODEL")
    candidates = [
        env,
        os.path.join(base, "assets", MODEL_DIR_NAME),
        os.path.join(base, MODEL_DIR_NAME),
    ]
    for d in candidates:
        if d and os.path.isfile(os.path.join(d, "conf", "model.conf")):
            return os.path.abspath(d)
    return None


def clean_transcript(text):
    """去掉 Vosk 中文输出中词与词之间的空格。"""
    t = " ".join((text or "").split())
    if not t:
        return ""
    t = re.sub(r"(?<=[\u4e00-\u9fff])\s+", "", t)
    t = re.sub(r"\s+(?=[\u4e00-\u9fff])", "", t)
    return t.strip()


class SpeechService:
    """持有 Vosk 模型与输入设备信息；初始化失败也不会让主程序崩溃。"""

    def __init__(self, base_dir=None, model_dir=None):
        self.available = False
        self.error = ""
        self.model = None
        self.model_dir = None
        self.device_index = None
        self.device_name = ""
        self.model_load_seconds = 0.0
        self._sd = None
        try:
            import sounddevice as sd
            import vosk
        except Exception as exc:
            self.error = "语音组件不可用：%s" % exc
            return
        self._sd = sd
        self.model_dir = model_dir or find_voice_model_dir(base_dir)
        if not self.model_dir:
            self.error = "找不到离线语音识别模型"
            return
        try:
            vosk.SetLogLevel(-1)
            t0 = time.time()
            self.model = vosk.Model(self.model_dir)
            self.model_load_seconds = time.time() - t0
        except Exception as exc:
            self.error = "语音识别模型加载失败：%s" % exc
            self.model = None
            return
        try:
            self.device_index, self.device_name = self._pick_input_device(sd)
        except Exception as exc:
            self.error = "未检测到可用麦克风：%s" % exc
            return
        self.available = True

    @staticmethod
    def _pick_input_device(sd):
        devices = sd.query_devices()
        default = sd.default.device
        try:
            default_in = default[0]
        except Exception:
            default_in = default
        if isinstance(default_in, int) and default_in >= 0:
            d = sd.query_devices(default_in)
            if d.get("max_input_channels", 0) > 0:
                return default_in, d.get("name", "")
        for idx, d in enumerate(devices):
            if d.get("max_input_channels", 0) > 0:
                return idx, d.get("name", "")
        raise RuntimeError("没有找到输入设备")

    def create_recorder(self, parent=None):
        if not self.available:
            raise RuntimeError(self.error or "语音输入不可用")
        return VoiceRecorder(self, parent)


class VoiceRecorder(QThread):
    partial = pyqtSignal(str)       # 实时识别到的文字（会不断更新）
    recognized = pyqtSignal(str)    # 最终识别结果
    failed = pyqtSignal(str)        # 没听清 / 麦克风错误

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service
        self._stop_event = threading.Event()
        self.last_partial = ""

    def request_stop(self):
        self._stop_event.set()

    def run(self):
        try:
            import sounddevice as sd
            from vosk import KaldiRecognizer
        except Exception as exc:
            self.failed.emit("语音组件不可用：%s" % exc)
            return
        segments = []
        last_partial = ""
        speech_started = False
        silence = 0.0
        elapsed = 0.0
        final_text = ""
        try:
            recognizer = KaldiRecognizer(self.service.model, SAMPLE_RATE)
            recognizer.SetWords(False)
            audio_q = queue.Queue()

            def callback(indata, frames, time_info, status):
                audio_q.put(bytes(indata))

            with sd.RawInputStream(
                samplerate=SAMPLE_RATE, blocksize=BLOCK_SIZE,
                device=self.service.device_index, dtype="int16", channels=1,
                callback=callback,
            ):
                while not self._stop_event.is_set():
                    try:
                        data = audio_q.get(timeout=0.1)
                    except queue.Empty:
                        continue
                    block_s = (len(data) // 2) / float(SAMPLE_RATE)
                    elapsed += block_s
                    if recognizer.AcceptWaveform(data):
                        txt = clean_transcript(json.loads(recognizer.Result()).get("text", ""))
                        if txt:
                            segments.append(txt)
                            speech_started = True
                        last_partial = ""
                        silence = 0.0
                        combined = clean_transcript("".join(segments))
                        if combined:
                            self.last_partial = combined
                            self.partial.emit(combined)
                    else:
                        partial = clean_transcript(json.loads(recognizer.PartialResult()).get("partial", ""))
                        if partial:
                            speech_started = True
                            if partial != last_partial:
                                last_partial = partial
                                silence = 0.0
                                combined = clean_transcript("".join(segments) + partial)
                                self.last_partial = combined
                                self.partial.emit(combined)
                            else:
                                silence += block_s
                        elif speech_started:
                            silence += block_s
                    if speech_started and silence >= END_SILENCE_SECONDS:
                        break
                    if not speech_started and elapsed >= NO_SPEECH_TIMEOUT:
                        break
                    if elapsed >= MAX_RECORD_SECONDS:
                        break
            final_text = clean_transcript(json.loads(recognizer.FinalResult()).get("text", ""))
            combined = clean_transcript("".join(segments) + final_text)
            if not combined:
                combined = clean_transcript("".join(segments) + last_partial)
            if combined:
                self.last_partial = combined
                self.recognized.emit(combined)
            else:
                self.failed.emit("没有听清，请靠近麦克风再试一次。")
        except Exception as exc:
            self.failed.emit("麦克风不可用：%s" % exc)


def transcribe_wav(service, wav_path):
    """自检/测试用：把 16k 单声道 16bit WAV 交给 Vosk，返回识别文字。"""
    import wave
    from vosk import KaldiRecognizer

    wf = wave.open(wav_path, "rb")
    try:
        if wf.getnchannels() != 1 or wf.getsampwidth() != 2 or wf.getframerate() != SAMPLE_RATE:
            raise ValueError("仅支持 16kHz 单声道 16bit WAV")
        rec = KaldiRecognizer(service.model, SAMPLE_RATE)
        rec.SetWords(False)
        parts = []
        while True:
            data = wf.readframes(4000)
            if not data:
                break
            if rec.AcceptWaveform(data):
                txt = clean_transcript(json.loads(rec.Result()).get("text", ""))
                if txt:
                    parts.append(txt)
        final = clean_transcript(json.loads(rec.FinalResult()).get("text", ""))
        if final:
            parts.append(final)
        return clean_transcript("".join(parts))
    finally:
        wf.close()
