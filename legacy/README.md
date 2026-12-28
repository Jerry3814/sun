# legacy —— 旧版 Flask 网页原型与 Daughter 诗词模型

这个目录保留了项目早期的实现，仅供历史参考与学习，**当前桌面版（根目录的 `happiness_gui.py`）不会用到这里的任何代码**。

## 文件

| 文件 | 说明 |
| --- | --- |
| `flask_web_app.py` | 旧版 Flask 网页原型（原名 `deepseek_python_20261228_84f9d6.py`） |
| `daughter.py` | Daughter 诗词模型的 PyTorch 实现（需要 `torch` + `safetensors`） |
| `daughter_numpy.py` | 同一数学过程的纯 NumPy 实现（只需要 `numpy`） |
| `daughter_reply.py` | 用 Daughter 生成聊天/诗句回复的策略：续写、主题回退、多候选择优、繁转简、按句裁剪 |
| `config.json` | Daughter 模型配置（2 层、宽度 128、2 头、词表 384） |
| `model.safetensors` | Daughter 模型权重（约 2.5 MB，字符级小模型） |

## 运行旧版网页原型

需要 `flask` 与 `numpy`：

```powershell
pip install -r requirements-legacy.txt
python legacy\flask_web_app.py
```

然后浏览器打开 <http://127.0.0.1:5000>。

与当前桌面版的区别：

- 只有 5 枚徽章，没有成就面板；
- 没有语音输入，没有 MiniCPM5 对话引擎；
- 回复来自 Daughter 诗词小模型（`model.safetensors`），不是 MiniCPM5；
- 状态保存在浏览器 `localStorage`（key 为 `joy_state_shop_v1`），而不是 `%APPDATA%\Happiness`；
- 页面与脚本内嵌在单个 Python 文件里。

## 直接体验两个 Daughter 实现

```powershell
python legacy\daughter_numpy.py
python legacy\daughter_reply.py
```

`daughter.py` 的接口与 `daughter_numpy.py` 相同，但需要额外安装 `torch` 与 `safetensors`：

```powershell
pip install torch safetensors
```

## Daughter 模型简介

- 字符级 Transformer：`width=128`、`layers=2`、`heads=2`、`period=128`（超过 128 字时保留最后 64 字滑动窗口）、`vocab=384`（以繁体/异体字为主）。
- 每个字符的向量 = 自身词向量 + 对固定语义描述的投影；输出端有对应的 unembedding。
- 注意力带相对位置偏置；key 的前一半来自前一个字符，形成“看前文”的位置信息。
- 输出端把“词表分布”和“复制指针分布”通过 softmax 合并，因此可以复制输入中出现过的字符。
- 生成时按温度采样，并在 `daughter_reply.py` 里加入了重复惩罚、候选评分与繁简转换。
