# -*- coding: utf-8 -*-
"""
喜悦关怀 · 成就版  —— 旧版 Flask 网页原型（Daughter 诗词模型回复版）
运行:  python flask_web_app.py   （需安装 flask 与 numpy）
然后浏览器打开 http://127.0.0.1:5000
回复文本由同目录的 model.safetensors + config.json 实时生成：
推理引擎见 daughter_numpy.py，回复生成策略见 daughter_reply.py。

注意：这是 v1.0/v1.1 时代的网页原型，已被根目录的 PyQt5 桌面版取代，
仅作为历史版本与研究 Daughter 诗词模型的参考保留。
"""

import os
import random
from flask import Flask, render_template_string, jsonify, request
from daughter_reply import DaughterReply

app = Flask(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPLY = DaughterReply.load(BASE_DIR)   # 启动时加载 model.safetensors

# ==================== 后端配置数据 ====================

BADGE_DEFS = [
    ("first_share", "初次分享", "🌱", "发送第一条消息"),
    ("chatty",      "话匣子",   "💬", "发送10条消息"),
    ("joy_high",    "喜悦达人", "🌟", "喜悦指数达90"),
    ("streak3",     "连续喜悦", "🔥", "连续互动3次"),
    ("coin50",      "金币小富翁", "🪙", "累计50金币"),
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

PURCHASE_ENCOURAGEMENTS = {
    "sunbeam":  "☀️ 一缕阳光已送到你心里，愿你今天被温柔照亮～",
    "tea":      "🍵 热茶袅袅，愿你慢下来，享受此刻的安宁。",
    "flower":   "💐 花会开，你也会越来越好。愿美好常伴你左右。",
    "music":    "🎵 好歌响起，愿你的心情跟着旋律一起轻盈起来。",
    "cake":     "🍰 甜的不只是蛋糕，还有此刻的你。记得犒劳自己哦～",
    "rainbow":  "🌈 彩虹出现了！愿你的好心情像七色光一样灿烂。",
    "star":     "🌟 幸运星落进你口袋啦，愿好运一直跟着你走。",
    "firework": "🎆 烟花绽放！这一场是专门为你放的，你值得所有的庆祝。",
}

EMOJIS = [
    ("😍", "狂喜", 95),
    ("🥳", "庆祝", 85),
    ("😊", "愉快", 78),
    ("🙂", "满足", 65),
    ("😌", "安宁", 50),
]

# ==================== 回复生成：Daughter 诗词模型 ====================
# 回复文本不再来自固定话术，全部由 model.safetensors 实时生成。
# 这里只保留轻量的情绪/意图判断：决定喜悦指数变化、以及原话无法喂给模型时的作诗主题。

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


# ==================== 路由 ====================

@app.route("/")
def index():
    return render_template_string(HTML_TEMPLATE)


@app.route("/api/config")
def api_config():
    """前端启动时拉取徽章、商店、表情等配置（回复文案已全部改为模型生成）"""
    return jsonify({
        "badges": [{"id": b[0], "name": b[1], "icon": b[2], "desc": b[3]} for b in BADGE_DEFS],
        "shop": SHOP_ITEMS,
        "encouragements": PURCHASE_ENCOURAGEMENTS,
        "emojis": [{"emoji": e[0], "label": e[1], "val": e[2]} for e in EMOJIS],
        "model": "Daughter · model.safetensors",
    })


@app.route("/api/reply", methods=["POST"])
def api_reply():
    """模型回复：用户的话能作为诗头就直接续写，否则按情绪选主题词即兴作诗。"""
    data = request.get_json(silent=True) or {}
    text = str(data.get("text", ""))
    tone, joy = judge(text)
    try:
        reply = REPLY.reply(text, tone)
    except Exception:
        app.logger.exception("Daughter reply failed")
        return jsonify({"error": "model_error"}), 500
    return jsonify({"reply": reply, "follow": None, "joy": joy, "tone": tone})


@app.route("/api/poem", methods=["POST"])
def api_poem():
    """表情互动、随机关怀、开场问候使用的小诗。"""
    data = request.get_json(silent=True) or {}
    kind = data.get("kind", "care")
    if kind not in ("emoji", "care", "greeting"):
        kind = "care"
    emoji = str(data.get("emoji", ""))
    try:
        reply = REPLY.poem(kind, emoji)
    except Exception:
        app.logger.exception("Daughter poem failed")
        return jsonify({"error": "model_error"}), 500
    return jsonify({"reply": reply})

# ==================== 前端页面 ====================

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>喜悦关怀 · 成就版</title>
<style>
  *{box-sizing:border-box;margin:0;padding:0}
  body{font-family:"PingFang SC","Microsoft YaHei","Segoe UI",sans-serif;background:#fff9e6;color:#5a3e1a;min-height:100vh}
  .wrap{max-width:900px;margin:0 auto;padding:14px 14px 40px}
  header.top{display:flex;flex-wrap:wrap;align-items:center;gap:10px;padding:10px 0}
  .brand{font-size:22px;font-weight:800;color:#ff9a3c}
  .greet{font-size:13px;color:#b87c2e;flex:1;min-width:120px}
  .nav{display:flex;gap:8px}
  .nav button{border:none;border-radius:10px;padding:9px 16px;font-size:14px;font-weight:700;cursor:pointer;min-height:44px;transition:.15s}
  .nav .active{background:#ffb347;color:#fff}
  .nav .idle{background:#fff2e0;color:#e07c1f}
  .stats{display:flex;flex-wrap:wrap;align-items:center;gap:14px;background:#fff6e5;border-radius:14px;padding:12px 16px;margin:6px 0 12px;box-shadow:0 2px 8px rgba(180,120,40,.08)}
  .meterwrap{display:flex;align-items:center;gap:8px;flex:1;min-width:200px}
  .meterwrap .lbl{font-size:13px;font-weight:700;color:#c26d1a}
  .bar{flex:1;height:14px;background:#f0e2c8;border-radius:8px;overflow:hidden;min-width:120px}
  .bar>i{display:block;height:100%;background:linear-gradient(90deg,#ffc178,#ff9a3c);border-radius:8px;transition:width .35s}
  .score{font-size:18px;font-weight:800;color:#d35400;min-width:34px;text-align:right}
  .chip{font-size:14px;font-weight:700;color:#c26d1a}
  .page{display:none}
  .page.show{display:block}
  .emojis{display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 12px}
  .emojis button{flex:1;min-width:64px;background:#fff;border:1px solid #ffe0b0;border-radius:12px;padding:10px 4px;font-size:14px;color:#b26b1a;cursor:pointer;min-height:60px;line-height:1.4}
  .emojis button .e{display:block;font-size:24px}
  .emojis button:active{transform:scale(.96)}
  .chatlog{background:#fffbf0;border:1px solid #ffeccb;border-radius:14px;padding:12px;height:340px;overflow-y:auto;display:flex;flex-direction:column;gap:10px}
  .msg{max-width:85%;padding:9px 13px;border-radius:14px;font-size:15px;line-height:1.5;word-break:break-word}
  .msg .who{display:block;font-size:11px;opacity:.7;margin-bottom:2px}
  .msg.bot{align-self:flex-start;background:#fff2e0;color:#6a4a1e;border-bottom-left-radius:4px}
  .msg.me{align-self:flex-end;background:#ffb347;color:#fff;border-bottom-right-radius:4px}
  .inputbar{display:flex;gap:8px;margin-top:12px}
  .inputbar input{flex:1;border:1px solid #ffe0b0;background:#fff;border-radius:12px;padding:12px 14px;font-size:15px;min-width:0;color:#4f2e0e}
  .inputbar input:focus{outline:2px solid #ffb347}
  .sendbtn{border:none;background:#ffb347;color:#fff;font-weight:800;font-size:15px;border-radius:12px;padding:0 20px;cursor:pointer;min-height:46px}
  .rowbtns{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;align-items:center}
  .care{border:none;background:#fff2e0;color:#e07c1f;border-radius:12px;padding:10px 16px;font-size:14px;font-weight:700;cursor:pointer;min-height:44px}
  .badges{display:flex;flex-wrap:wrap;gap:6px}
  .badge{font-size:12px;padding:4px 9px;border-radius:10px;background:#efe5d8;color:#b9a88f}
  .badge.earned{background:#fff6e5;color:#a55d1a;border:1px solid #ffd9a0}
  .shophead{display:flex;justify-content:space-between;align-items:center;margin:4px 0 2px}
  .shophead h2{font-size:18px;color:#c26d1a}
  .shophead .sc{font-size:16px;font-weight:800;color:#d35400}
  .shoptip{font-size:13px;color:#a67c4a;margin:2px 0 12px}
  .shoplist{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px}
  .item{background:#fff;border:1px solid #ffe0b0;border-radius:14px;padding:14px;display:flex;gap:12px;align-items:flex-start}
  .item .ico{font-size:30px;line-height:1}
  .item .info{flex:1;min-width:0}
  .item .nm{font-size:15px;font-weight:800;color:#c26d1a}
  .item .ds{font-size:12px;color:#a67c4a;margin-top:3px;line-height:1.4}
  .item .buy{margin-top:8px;display:flex;align-items:center;gap:10px;flex-wrap:wrap}
  .price{font-size:14px;font-weight:800;color:#d35400}
  .owned{font-size:11px;color:#b9a88f}
  .buybtn{border:none;background:#ffb347;color:#fff;font-weight:700;font-size:13px;border-radius:10px;padding:8px 16px;cursor:pointer;min-height:40px}
  .buybtn:disabled{background:#e8dcc8;color:#b9a88f;cursor:not-allowed}
  .toast{position:fixed;left:50%;bottom:22px;transform:translateX(-50%) translateY(20px);background:#3f2c0f;color:#ffe9c4;font-size:14px;font-weight:700;padding:10px 18px;border-radius:24px;opacity:0;pointer-events:none;transition:.25s;max-width:90vw;text-align:center;z-index:50}
  .toast.on{opacity:1;transform:translateX(-50%) translateY(0)}
  .overlay{position:fixed;inset:0;background:rgba(60,40,10,.35);display:flex;align-items:center;justify-content:center;padding:18px;z-index:100}
  .dialog{background:#fffaf0;border-radius:18px;padding:22px;width:100%;max-width:360px;box-shadow:0 10px 40px rgba(80,50,10,.3)}
  .dialog h3{font-size:18px;color:#c26d1a;text-align:center}
  .dialog p{font-size:13px;color:#a67c4a;text-align:center;margin:4px 0 14px}
  .dialog label{display:block;font-size:13px;font-weight:700;color:#b26b1a;margin:12px 0 4px}
  .dialog input,.dialog select{width:100%;border:1px solid #ffe0b0;border-radius:10px;padding:10px;font-size:15px;background:#fff;color:#4f2e0e}
  .dialog .start{width:100%;margin-top:18px;border:none;background:#ffb347;color:#fff;font-weight:800;font-size:16px;border-radius:12px;padding:13px;cursor:pointer}
  /* ===== 购买全屏特效 ===== */
  .fx{position:fixed;inset:0;background:rgba(43,29,10,.92);display:flex;align-items:center;justify-content:center;z-index:200;opacity:0;transition:opacity .35s ease;overflow:hidden}
  .fx.on{opacity:1}
  .fx .center{text-align:center;padding:0 24px;transform:scale(.6);opacity:0}
  .fx.on .center{animation:fxPop .6s cubic-bezier(.175,.885,.32,1.275) forwards}
  @keyframes fxPop{to{transform:scale(1);opacity:1}}
  .fx .big{font-size:clamp(88px,22vw,130px);line-height:1.25;text-shadow:0 10px 30px rgba(0,0,0,.4)}
  .fx .nm{font-size:clamp(24px,5vw,30px);font-weight:800;color:#ffd966;margin:14px 0 6px}
  .fx .gain{font-size:clamp(17px,3.6vw,20px);font-weight:800;color:#ffb347;margin-bottom:18px}
  .fx .enc{font-size:clamp(14px,3vw,17px);color:#fff3db;max-width:640px;line-height:1.7;margin:0 auto}
  .fx .p{position:absolute;top:-40px;animation:fxFall linear forwards;will-change:transform}
  @keyframes fxFall{to{transform:translateY(115vh) rotate(360deg)}}
  @media (prefers-reduced-motion:reduce){.fx .center{animation:none;transform:none;opacity:1}.fx .p{display:none}}
  @media(max-width:520px){.chatlog{height:46vh}.shoplist{grid-template-columns:1fr}.brand{font-size:20px}}
</style>
</head>
<body>
<div class="wrap">
  <header class="top">
    <div class="brand">☀️ 喜悦关怀 · 成就版</div>
    <div class="greet" id="greet"></div>
    <div class="nav">
      <button id="navChat" class="active" onclick="showPage('chat')">💬 聊天</button>
      <button id="navShop" class="idle" onclick="showPage('shop')">🛒 商店</button>
    </div>
  </header>

  <div class="stats">
    <div class="meterwrap">
      <span class="lbl">😄 喜悦指数</span>
      <div class="bar"><i id="meterFill"></i></div>
      <span class="score" id="score">78</span>
    </div>
    <span class="chip" id="coinChip">🪙 0 金币</span>
    <span class="chip" id="badgeChip">🏅 0 徽章</span>
  </div>

  <section class="page show" id="pageChat">
    <div class="emojis" id="emojis"></div>
    <div class="chatlog" id="chatlog"></div>
    <div class="inputbar">
      <input id="msgInput" type="text" placeholder="说点什么开心的事吧～" onkeydown="if(event.key==='Enter')sendMessage()">
      <button class="sendbtn" onclick="sendMessage()">发送 ✨</button>
    </div>
    <div class="rowbtns">
      <button class="care" onclick="surprise()">🎁 随机关怀</button>
      <div class="badges" id="badges"></div>
    </div>
  </section>

  <section class="page" id="pageShop">
    <div class="shophead"><h2>🛒 喜悦商店</h2><span class="sc" id="shopCoin">🪙 0 金币</span></div>
    <div class="shoptip">用金币兑换能提升喜悦指数的小礼物吧～ 购买成功后会有一场专属庆祝特效！</div>
    <div class="shoplist" id="shoplist"></div>
  </section>
</div>

<div class="toast" id="toast"></div>

<div class="overlay" id="overlay">
  <div class="dialog">
    <h3>👋 欢迎来到喜悦关怀</h3>
    <p>填一点信息，让关怀更贴心</p>
    <label>你的昵称</label>
    <input id="dNick" type="text" placeholder="怎么称呼你">
    <label>此刻心情</label>
    <select id="dMood"><option>开心</option><option>平静</option><option>期待</option><option>感恩</option><option>有点累</option></select>
    <label>你从哪里来</label>
    <select id="dSource"><option>朋友分享</option><option>社交媒体</option><option>自己搜索</option><option>其他</option></select>
    <button class="start" onclick="startJourney()">开始喜悦之旅 ✨</button>
  </div>
</div>

<script>
var STATE_KEY='joy_state_shop_v1';
var STREAK_WINDOW=30000;
var CFG=null;   // 由后端 /api/config 填充

var state=null;

function defaultState(){return {nickname:'朋友',mood:'开心',source:'其他',joy:78,coins:0,streak:0,last_time:0,message_count:0,badges:[],purchases:{}};}
function loadState(){
  try{var raw=localStorage.getItem(STATE_KEY);if(raw){var d=JSON.parse(raw);var s=defaultState();for(var k in d){if(k in s)s[k]=d[k];}return s;}}catch(e){}
  return defaultState();
}
function saveState(){try{localStorage.setItem(STATE_KEY,JSON.stringify(state));}catch(e){}}
function pick(a){return a[Math.floor(Math.random()*a.length)];}

function toast(msg){
  var t=document.getElementById('toast');t.textContent=msg;t.classList.add('on');
  clearTimeout(t._timer);t._timer=setTimeout(function(){t.classList.remove('on');},2000);
}
function refreshHeader(){var s=state;document.getElementById('greet').textContent=s.nickname+' · 心情：'+s.mood+' · 来自'+s.source;}
function updateMeter(){
  state.joy=Math.max(20,Math.min(100,state.joy));
  document.getElementById('meterFill').style.width=state.joy+'%';
  document.getElementById('score').textContent=state.joy;
}
function updateCoins(){
  document.getElementById('coinChip').textContent='🪙 '+state.coins+' 金币';
  document.getElementById('shopCoin').textContent='🪙 '+state.coins+' 金币';
}
function rewardCoins(n,reason){state.coins+=n;updateCoins();saveState();if(reason)toast('🪙 +'+n+' 金币 · '+reason);}

function renderBadges(){
  document.getElementById('badgeChip').textContent='🏅 '+state.badges.length+' 徽章';
  var box=document.getElementById('badges');box.innerHTML='';
  CFG.badges.forEach(function(b){
    var d=document.createElement('span');
    d.className='badge'+(state.badges.indexOf(b.id)>=0?' earned':'');
    d.textContent=b.icon+b.name;box.appendChild(d);
  });
}
function badgeCheck(b){
  switch(b.id){
    case 'first_share': return state.message_count>=1;
    case 'chatty':      return state.message_count>=10;
    case 'joy_high':    return state.joy>=90;
    case 'streak3':     return state.streak>=3;
    case 'coin50':      return state.coins>=50;
  }
  return false;
}
function checkBadges(){
  var newly=[];
  CFG.badges.forEach(function(b){
    if(state.badges.indexOf(b.id)<0&&badgeCheck(b)){state.badges.push(b.id);newly.push([b.name,b.icon]);}
  });
  if(newly.length){renderBadges();saveState();
    newly.forEach(function(x,i){setTimeout(function(){toast('🏅 解锁徽章：'+x[1]+' '+x[0]);},i*600);});
  }
}

function addMessage(text,isSelf,emoji){
  var log=document.getElementById('chatlog');
  var m=document.createElement('div');m.className='msg '+(isSelf?'me':'bot');
  var who=document.createElement('span');who.className='who';
  who.textContent=(emoji||(isSelf?'😊':'🤗'))+' '+(isSelf?state.nickname:'关怀伙伴');
  m.appendChild(who);
  var body=document.createElement('span');body.textContent=text;m.appendChild(body);
  log.appendChild(m);log.scrollTop=log.scrollHeight;
  return m;
}
function seedMessages(){
  addMessage('欢迎来到喜悦关怀！每一份快乐都被珍视。',false,'🤗');
  addMessage('我是这里的关怀伙伴，陪你聊开心的事、攒金币换小礼物～ 现在去商店买礼物，还有全屏专属庆祝特效哦！',false,'🌟');
}

function touchStreak(){var now=Date.now();if(now-state.last_time<STREAK_WINDOW)state.streak++;else state.streak=1;state.last_time=now;}

function onEmoji(emoji,val){
  if(!CFG)return;
  touchStreak();
  state.joy=val;updateMeter();saveState();
  addMessage(emoji,false,'😊');
  fetchPoem({kind:'emoji',emoji:emoji},function(rep){addMessage(rep,false,'🌟');});
  rewardCoins(1,'表情互动');
  checkBadges();
}

function sendMessage(){
  var inp=document.getElementById('msgInput');var text=inp.value.trim();
  if(!text)return;
  if(!CFG){toast('还在准备中，请稍等一下～');return;}
  inp.value='';
  state.message_count++;
  touchStreak();
  addMessage(text,true,'😊');
  var pending=addTyping();
  fetch('/api/reply',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:text})})
    .then(function(r){return r.json();})
    .then(function(d){
      dropNode(pending);
      if(!d||!d.reply)throw new Error('empty reply');
      state.joy+=d.joy;updateMeter();
      addMessage(d.reply,false,'🤗');
      if(d.follow)addMessage(d.follow,false,'💭');
      rewardCoins(2,'分享心情');
      checkBadges();
    })
    .catch(function(){
      dropNode(pending);
      addMessage('风儿走神了，再对我说一次好吗？',false,'🍃');
    });
}

function addTyping(){
  var log=document.getElementById('chatlog');
  var m=document.createElement('div');m.className='msg bot';
  var who=document.createElement('span');who.className='who';who.textContent='✍️ 关怀伙伴';
  var body=document.createElement('span');body.textContent='正在为你酝酿一首小诗……';
  m.appendChild(who);m.appendChild(body);log.appendChild(m);log.scrollTop=log.scrollHeight;
  return m;
}
function dropNode(n){if(n&&n.parentNode)n.parentNode.removeChild(n);}

function fetchPoem(payload,onReply){
  var pending=addTyping();
  fetch('/api/poem',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
    .then(function(r){return r.json();})
    .then(function(d){
      dropNode(pending);
      if(!d||!d.reply)throw new Error('empty poem');
      onReply(d.reply);
    })
    .catch(function(){
      dropNode(pending);
      addMessage('风儿走神了，再叫我一次好吗？',false,'🍃');
    });
}

function surprise(){
  if(!CFG)return;
  fetchPoem({kind:'care'},function(rep){
    addMessage(rep,false,'🎁');
    rewardCoins(1,'随机关怀');
    checkBadges();
  });
}

function showPage(name){
  var chat=(name==='chat');
  document.getElementById('pageChat').classList.toggle('show',chat);
  document.getElementById('pageShop').classList.toggle('show',!chat);
  document.getElementById('navChat').className=chat?'active':'idle';
  document.getElementById('navShop').className=chat?'idle':'active';
  if(!chat&&CFG)renderShop();
}

function renderEmojis(){
  var box=document.getElementById('emojis');box.innerHTML='';
  CFG.emojis.forEach(function(e){
    var b=document.createElement('button');
    var ic=document.createElement('span');ic.className='e';ic.textContent=e.emoji;
    b.appendChild(ic);b.appendChild(document.createTextNode(e.label));
    b.onclick=function(){onEmoji(e.emoji,e.val);};
    box.appendChild(b);
  });
}

function renderShop(){
  var box=document.getElementById('shoplist');box.innerHTML='';
  CFG.shop.forEach(function(it){
    var owned=state.purchases[it.id]||0;
    var card=document.createElement('div');card.className='item';
    var ico=document.createElement('div');ico.className='ico';ico.textContent=it.icon;card.appendChild(ico);
    var info=document.createElement('div');info.className='info';
    var nm=document.createElement('div');nm.className='nm';nm.textContent=it.name;info.appendChild(nm);
    var ds=document.createElement('div');ds.className='ds';ds.textContent=it.desc;info.appendChild(ds);
    var buy=document.createElement('div');buy.className='buy';
    var price=document.createElement('span');price.className='price';price.textContent='🪙 '+it.price;buy.appendChild(price);
    var btn=document.createElement('button');btn.className='buybtn';
    var can=state.coins>=it.price;
    btn.textContent=can?'兑换祝福':'金币不足';
    btn.disabled=!can;
    btn.onclick=function(){buyItem(it.id);};
    buy.appendChild(btn);
    var own=document.createElement('span');own.className='owned';own.textContent='已拥有 × '+owned;buy.appendChild(own);
    info.appendChild(buy);card.appendChild(info);box.appendChild(card);
  });
  document.getElementById('shopCoin').textContent='🪙 '+state.coins+' 金币';
}

function buyItem(id){
  var it=null;CFG.shop.forEach(function(x){if(x.id===id)it=x;});
  if(!it)return;
  if(state.coins<it.price){toast('金币还差一点点，多聊几句攒一攒吧～');return;}
  state.coins-=it.price;
  state.purchases[it.id]=(state.purchases[it.id]||0)+1;
  state.joy+=it.joy;
  updateMeter();updateCoins();saveState();
  checkBadges();
  renderShop();
  celebrate(it);
}

function celebrate(it){
  var fx=document.createElement('div');fx.className='fx';
  var center=document.createElement('div');center.className='center';
  var big=document.createElement('div');big.className='big';big.textContent=it.icon;center.appendChild(big);
  var nm=document.createElement('div');nm.className='nm';nm.textContent=it.name;center.appendChild(nm);
  var gain=document.createElement('div');gain.className='gain';gain.textContent='喜悦指数 +'+it.joy;center.appendChild(gain);
  var enc=document.createElement('div');enc.className='enc';enc.textContent=(CFG.encouragements&&CFG.encouragements[it.id])||'';center.appendChild(enc);
  fx.appendChild(center);
  var parts=['✨','🌟','🎉','💛','🌸','☀️','🎊','🪙','💫','🎈'];
  for(var i=0;i<30;i++){
    var p=document.createElement('span');p.className='p';p.textContent=pick(parts);
    p.style.left=(Math.random()*100)+'%';
    p.style.fontSize=(16+Math.random()*22)+'px';
    p.style.animationDuration=(2.2+Math.random()*2.4)+'s';
    p.style.animationDelay=(Math.random()*0.8)+'s';
    fx.appendChild(p);
  }
  document.body.appendChild(fx);
  requestAnimationFrame(function(){requestAnimationFrame(function(){fx.classList.add('on');});});
  var closed=false;
  function close(){
    if(closed)return;
    closed=true;fx.classList.remove('on');
    setTimeout(function(){dropNode(fx);},450);
  }
  fx.addEventListener('click',close);
  setTimeout(close,4800);
}

function startJourney(){
  if(!CFG){toast('还在准备中，请稍等一下～');return;}
  var nick=document.getElementById('dNick').value.trim();
  state.nickname=nick||state.nickname||'朋友';
  state.mood=document.getElementById('dMood').value;
  state.source=document.getElementById('dSource').value;
  state.streak=0;state.last_time=0;
  saveState();refreshHeader();
  document.getElementById('overlay').style.display='none';
  fetchPoem({kind:'greeting'},function(rep){
    addMessage(rep,false,'🌸');
  });
}

function boot(){
  state=loadState();
  refreshHeader();updateMeter();updateCoins();
  seedMessages();
  var dn=document.getElementById('dNick');
  if(state.nickname&&state.nickname!=='朋友')dn.value=state.nickname;
  var dm=document.getElementById('dMood');if(state.mood)dm.value=state.mood;
  var ds=document.getElementById('dSource');if(state.source)ds.value=state.source;
  fetch('/api/config')
    .then(function(r){return r.json();})
    .then(function(cfg){
      CFG=cfg;
      renderEmojis();renderBadges();renderShop();
    })
    .catch(function(){
      addMessage('配置文件加载失败了，请刷新页面再试一次～',false,'🍃');
    });
}

window.addEventListener('DOMContentLoaded',boot);
</script>
</body>
</html>"""

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
