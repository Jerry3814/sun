"""Pure-NumPy port of daughter.py (the "Daughter" poetry model).

Same maths, same sampling procedure as daughter.py, but only needs numpy,
which is already available in the Anaconda environment on this machine.

    from daughter_numpy import Daughter
    m = Daughter.load(".")
    print(m.generate("~今夜的月", 80, temperature=0.85, seed=0))
"""
import json
import os
import struct

import numpy as np

_DTYPES = {"F32": "<f4", "F64": "<f8", "F16": "<f2"}


def load_safetensors(path):
    """Read a .safetensors file into a dict of float64 numpy arrays."""
    with open(path, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        header = json.loads(f.read(n).decode("utf8"))
        blob = f.read()
    out = {}
    for name, info in header.items():
        if name == "__metadata__":
            continue
        start, end = info["data_offsets"]
        raw = np.frombuffer(
            blob, dtype=_DTYPES[info["dtype"]], count=(end - start) // np.dtype(_DTYPES[info["dtype"]]).itemsize,
            offset=start,
        )
        out[name] = raw.reshape(info["shape"]).astype(np.float64)
    return out


def _rms_norm(x):
    return x / np.sqrt((x * x).mean(-1, keepdims=True) + 1e-6)


def _softmax(x, axis=-1):
    m = np.max(x, axis=axis, keepdims=True)
    e = np.exp(x - m)
    return e / e.sum(axis=axis, keepdims=True)


class Daughter:
    def __init__(self, weights, config, dtype=np.float64):
        self.W = {k: np.asarray(v, dtype=dtype) for k, v in weights.items()}
        self.c, self.vocab = config["config"], config["vocab"]
        self.id = {ch: i for i, ch in enumerate(self.vocab)}
        W = self.W
        # every character: its own vector plus a projection of a fixed descriptor
        self.embed = (W["input.word"] + W["input.meaning"] @ W["descriptors"]).T
        self.unembed = (W["output.word"] + W["output.meaning"] @ W["descriptors"]).T

    @classmethod
    def load(cls, folder=".", dtype=np.float64):
        with open(os.path.join(folder, "config.json"), encoding="utf8") as f:
            config = json.load(f)
        weights = load_safetensors(os.path.join(folder, "model.safetensors"))
        return cls(weights, config, dtype)

    def encode(self, text):
        return [self.id.get(ch, 1) for ch in text]          # 1 = unknown character

    def decode(self, ids):
        return "".join(self.vocab[i] for i in ids)

    def _scores(self, x, name, index):
        """Attention scores. The first half of a key comes from the character before."""
        W, T, half = self.W, x.shape[1], self.c["width"] // 2
        q = x @ W[name + ".q"].T
        k = x @ W[name + ".k"].T
        before = np.zeros_like(k)
        before[:, 1:, :half] = k[:, :-1, :half]
        k = np.concatenate([before[:, :, :half], k[:, :, half:]], axis=-1)
        s = q @ k.transpose(0, 2, 1) / np.sqrt(self.c["width"]) + W["position.%d" % index][:T, :T][None]
        future = np.triu(np.ones((T, T), dtype=bool), 1)
        return np.where(future[None], -np.inf, s)

    def forward(self, ids, cache=None):
        """ids [batch, time <= 128] -> log-probabilities of the next character [batch, time, 384]."""
        W, c = self.W, self.c
        ids = np.asarray(ids)
        if ids.ndim == 1:
            ids = ids[None]
        T = ids.shape[1]
        assert T <= c["period"], "at most 128 characters"
        x = self.embed[ids]
        for l in range(c["layers"]):
            h, add = _rms_norm(x), 0
            for i in range(c["heads"]):
                n = "layers.%d.heads.%d" % (l, i)
                a = _softmax(self._scores(h, n, i), axis=-1)
                add = add + a @ (h @ W[n + ".v"].T) @ W[n + ".o"].T
                if cache is not None:
                    cache[n] = a
            x = x + add
            act = np.maximum(_rms_norm(x) @ W["layers.%d.first" % l].T, 0)
            if cache is not None:
                cache["layers.%d.mlp" % l] = act
            x = x + act @ W["layers.%d.second" % l].T
        x = _rms_norm(x)
        logits = x @ self.unembed.T + W["bias"][:T]
        both = _softmax(np.concatenate([logits, self._scores(x, "pointer", c["heads"])], axis=-1), -1)
        V = len(self.vocab)
        p, copy = both[..., :V], both[..., V:]
        copied = np.zeros_like(p)
        for b in range(ids.shape[0]):
            for t in range(T):
                np.add.at(copied[b, t], ids[b], copy[b, t])
        if cache is not None:
            cache["copy"] = copy
        return np.log(p + copied)

    def next_probs(self, window, temperature=0.85):
        """Probability distribution of the next character for one context window."""
        lp = self.forward(np.array([window]))[0, -1].copy()
        lp[1] = -np.inf                                    # never write the unknown character
        scaled = lp / temperature
        scaled -= np.max(scaled)
        p = np.exp(scaled)
        return p / p.sum()

    def generate(self, text="~", n=80, temperature=0.85, seed=None):
        g = np.random.default_rng(seed)
        ids, window = self.encode(text), []
        for i in ids[:-1]:
            window = self._push(window, i)
        nxt = ids[-1]
        for _ in range(n):
            window = self._push(window, nxt)
            p = self.next_probs(window, temperature)
            nxt = int(g.choice(len(p), p=p))
            ids.append(nxt)
        return self.decode(ids)

    def _push(self, window, i):
        """When 128 characters are full, the sampler keeps the last 64 and goes on."""
        return (window[-(self.c["period"] // 2):] if len(window) == self.c["period"] else window) + [i]


if __name__ == "__main__":
    import sys
    import time

    sys.stdout.reconfigure(encoding="utf-8")
    m = Daughter.load(os.path.dirname(os.path.abspath(__file__)))
    for prompt in ["~今夜的月", "~", "~春風花月"]:
        t0 = time.time()
        print(prompt, "=>")
        print(m.generate(prompt, 80, temperature=0.85, seed=0))
        print("  (%.2fs)" % (time.time() - t0))
