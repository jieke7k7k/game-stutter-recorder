# -*- coding: utf-8 -*-
"""报告 HTML 新模板（v1.4.0 新增）。

纯渲染，不 import Qt、不碰 recorder（避免循环 import：调用方把结论句
main/note 传进来）。零外链、零外部字体。

版式（g 冻结任务单 + FlClash 形状）：
  Hero 结论卡（一句“最可能”+ 永不 100% 说明）+ Bento 指标卡
  （平均 FPS / 1% Low / 卡顿次数 / 最差一帧，大号等宽数字）；
  轻量 SVG 卡顿时间轴（悬停读数、点击卡顿点跳到证据卡并展开）；
  240ms 手风琴证据链（合起 = 时间 + 一句话判断 + 严重度徽章，
  展开 = 多维证据，缺失维度灰字标“这一维没采到”）；
  同游戏历史对比（对称条 + 琥珀色“仅供参考”条）；
  右上角主题切换（跟随系统 / 浅色 / 深色，localStorage 记忆，try/except 包住）。
"""
import html
import json
import math

# 与 ui/tokens.py 同一套色值（报告是纯 HTML，不能 import Qt，
# 但 tokens.py 是纯数据，复用它，不手抄第二份）。
from .tokens import LIGHT, DARK, SEMANTIC, badge_colors

_MISSING = "这一维没采到"


def _fmt(x, digits=1):
    if x is None:
        return None
    try:
        v = float(x)
    except Exception:
        return None
    if math.isnan(v):
        return None
    return f"{v:.{digits}f}"


def _mmss(seconds):
    try:
        s = float(seconds)
    except Exception:
        return "--:--"
    if math.isnan(s) or s < 0:
        return "--:--"
    return f"{int(s // 60):02d}:{int(s % 60):02d}"


def _severity(max_ft):
    """严重度（按峰值帧时间）：≥100ms 严重，≥50ms 明显，其余轻微。"""
    try:
        v = float(max_ft)
    except Exception:
        return "normal", "轻微"
    if v >= 100:
        return "severe", "严重"
    if v >= 50:
        return "warning", "明显"
    return "normal", "轻微"


def _badge(sev_key, label):
    c = badge_colors(SEMANTIC[sev_key])
    return (f'<span class="badge" style="background:{c["bg"]};'
            f'border:1px solid {c["border"]};color:{c["text"]}">{html.escape(label)}</span>')


def _ev_row(label, value_text):
    """证据一行：有值显示值，缺失显示灰色“这一维没采到”，不编数据。"""
    if value_text is None:
        return (f'<div class="ev-row"><span class="ev-k">{html.escape(label)}</span>'
                f'<span class="ev-missing">{_MISSING}</span></div>')
    return (f'<div class="ev-row"><span class="ev-k">{html.escape(label)}</span>'
            f'<span class="ev-v">{html.escape(value_text)}</span></div>')


def _css():
    def _vars(t):
        return ("--window:%s;--card:%s;--hover:%s;--border:%s;--text:%s;"
                "--secondary:%s;--faint:%s;--accent:%s;--on-accent:%s;"
                % (t["window"], t["card"], t["hover"], t["border"], t["text"],
                   t["secondary"], t["faint"], t["accent"], t["on_accent"]))

    return f"""<style>
:root{{{_vars(LIGHT)}}}
@media (prefers-color-scheme: dark){{:root{{{_vars(DARK)}}}}}
html[data-theme="light"]{{{_vars(LIGHT)}}}
html[data-theme="dark"]{{{_vars(DARK)}}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--window);color:var(--text);
font-family:"Segoe UI Variable","Microsoft YaHei UI","Microsoft YaHei","PingFang SC",system-ui,sans-serif;line-height:1.6}}
.wrap{{max-width:880px;margin:0 auto;padding:32px 20px 48px}}
h1{{font-size:24px;font-weight:600;margin:0 0 8px}}h2{{font-size:20px;font-weight:600;margin:32px 0 12px}}
.topbar{{display:flex;justify-content:space-between;align-items:flex-start;gap:16px}}
.theme-btn{{background:var(--card);color:var(--secondary);border:1px solid var(--border);
border-radius:999px;padding:8px 16px;font-size:13px;cursor:pointer;white-space:nowrap}}
.theme-btn:hover{{background:var(--hover);color:var(--text)}}
.muted{{color:var(--secondary);font-size:14px}}
.hero{{background:var(--card);border:1px solid var(--border);border-left:4px solid var(--accent);
border-radius:16px;padding:24px;margin-top:24px}}
.hero p.main{{font-size:19px;font-weight:600;margin:0 0 8px}}
.bento{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:16px}}
.bento .cell{{background:var(--card);border:1px solid var(--border);border-radius:16px;padding:20px}}
.bento .k{{font-size:13px;color:var(--secondary)}}
.bento .v{{font-size:32px;font-weight:700;font-variant-numeric:tabular-nums;letter-spacing:-0.02em;line-height:1.2}}
.bento .u{{font-size:13px;color:var(--secondary);margin-left:2px}}
.box{{background:var(--card);border:1px solid var(--border);border-radius:16px;padding:24px}}
table{{width:100%;border-collapse:collapse;font-size:14px}}
th{{text-align:left;color:var(--secondary);font-weight:500;padding:8px 8px 8px 0;border-bottom:1px solid var(--border)}}
td{{padding:10px 8px 10px 0;border-bottom:1px solid var(--border);vertical-align:top}}
td.num, th.num{{font-variant-numeric:tabular-nums}}
.badge{{display:inline-block;border-radius:6px;padding:2px 8px;font-size:12px;font-weight:600;white-space:nowrap}}
.tl-readout{{font-size:13px;color:var(--secondary);min-height:20px;margin-top:8px;font-variant-numeric:tabular-nums}}
.tl-svg{{width:100%;height:auto;display:block}}
.tl-svg .ev-marker{{cursor:pointer}}
.chart-legend{{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}}
.chart-btn{{display:inline-flex;align-items:center;gap:6px;background:var(--card);
border:1px solid var(--border);border-radius:999px;padding:4px 10px;font-size:12px;
color:var(--text);cursor:pointer;font:inherit}}
.chart-btn:hover{{background:var(--hover)}}
.chart-btn.off{{opacity:0.45}}
.chart-btn .dot{{width:8px;height:8px;border-radius:50%;flex:none}}
.chart-btn .cs{{color:var(--faint);font-size:11px}}
.chart-missing{{display:inline-flex;align-items:center;gap:6px;border:1px dashed var(--border);
border-radius:999px;padding:4px 10px;font-size:12px;color:var(--faint)}}
.chart-missing .dot{{width:8px;height:8px;border-radius:50%;flex:none}}
.chart-readout{{font-size:13px;color:var(--secondary);min-height:20px;margin-top:8px;font-variant-numeric:tabular-nums}}
.chart-svg{{width:100%;height:auto;display:block}}
.chart-svg .ev-marker{{cursor:pointer}}
.ev{{background:var(--card);border:1px solid var(--border);border-radius:16px;margin-bottom:12px;overflow:hidden}}
.ev-head{{width:100%;display:flex;align-items:center;gap:12px;background:none;border:none;
color:var(--text);font:inherit;text-align:left;padding:16px 20px;cursor:pointer}}
.ev-head:hover{{background:var(--hover)}}
.ev-time{{font-variant-numeric:tabular-nums;font-weight:600;white-space:nowrap}}
.ev-cause{{flex:1;min-width:0}}
.ev-body{{display:grid;grid-template-rows:0fr;transition:grid-template-rows 240ms cubic-bezier(0.22,1,0.36,1)}}
.ev.open .ev-body{{grid-template-rows:1fr}}
.ev-body-in{{overflow:hidden}}
.ev-grid{{display:grid;grid-template-columns:1fr 1fr;gap:4px 24px;padding:4px 20px 20px}}
.ev-row{{display:flex;justify-content:space-between;gap:12px;padding:6px 0;border-bottom:1px solid var(--border);font-size:14px}}
.ev-k{{color:var(--secondary)}}
.ev-v{{font-variant-numeric:tabular-nums;text-align:right}}
.ev-missing{{color:var(--faint);font-size:13px}}
.ev-why{{padding:0 20px 16px;color:var(--secondary);font-size:14px}}
.hist-bar{{display:flex;align-items:center;gap:12px;margin:10px 0;font-size:14px}}
.hist-bar .lbl{{width:90px;color:var(--secondary);flex:none}}
.hist-bar .track{{flex:1;height:10px;background:var(--hover);border-radius:999px;overflow:hidden}}
.hist-bar .fill{{height:100%;border-radius:999px}}
.hist-bar .val{{width:110px;text-align:right;font-variant-numeric:tabular-nums;flex:none}}
.warnbar{{background:rgba(245,158,11,0.12);border:1px solid rgba(245,158,11,0.25);
color:#F59E0B;border-radius:12px;padding:12px 16px;font-size:14px;margin-bottom:16px}}
@media (max-width:640px){{.bento{{grid-template-columns:repeat(2,1fr)}}.ev-grid{{grid-template-columns:1fr}}}}
</style>"""


def _top_event_card_index(events):
    """证据卡的渲染顺序（严重度倒序，前 20 个）与卡片 id 的下标映射。

    时间轴/曲线图的红点按它查卡片下标，避免“时间序点开严重度序卡片”
    的错位；不在前 20 的卡顿没有卡片，映射为 None，点红点不跳转。
    返回 (下标映射 {id(事件): 下标或 None}, 渲染用的 top_events 列表)。
    事件对象在同一轮分析里是同一批 dict，id 映射有效。
    """
    _top = sorted(events or [], key=lambda e: -(e.get("max_ft") or 0))[:20]
    _idx = {id(_e): _i for _i, _e in enumerate(_top)}
    return _idx, _top


def _timeline_section(analysis, frames):
    """SVG 时间轴。frames 为抽稀后的帧序列（≤600 点，{'ft','fps','t'?}）；
    有真实 t 时优先用它（v1.4.0 回审：先抽稀再累加会把时间轴压扁），
    没有时退回逐帧累加。没有 frames 时只画卡顿点（app_qt 旧入口、
    命令行分析走这支）。
    """
    events = analysis.get("events") or []
    _card_idx, _ = _top_event_card_index(events)
    points = []
    duration = 0.0
    if frames:
        t = 0.0
        for f in frames:
            try:
                ft = float(f.get("ft"))
            except Exception:
                continue
            if math.isnan(ft) or ft <= 0:
                continue
            _tv = f.get("t")
            try:
                _tv = float(_tv) if _tv is not None else None
            except Exception:
                _tv = None
            if _tv is None or math.isnan(_tv):
                _tv = t
            points.append([round(_tv, 2), round(ft, 1)])
            t = _tv + ft / 1000.0
        duration = t
    ev_markers = []
    for i, ev in enumerate(events):
        el = ev.get("approx_elapsed", 0.0) or 0.0
        ev_markers.append({"i": _card_idx.get(id(ev)), "t": round(float(el), 2),
                           "ft": round(float(ev.get("max_ft", 0) or 0), 1),
                           "cause": ev.get("cause", "")})
        duration = max(duration, float(el))
    if not points and not ev_markers:
        return ""
    data = json.dumps({"points": points, "events": ev_markers,
                       "duration": round(duration, 2)}, ensure_ascii=False)
    # 内嵌 JSON 里的 "</" 写成 "<\/"：含 "</script>" 的原因文本
    # 否则会提前闭合 script 块；JSON 里 \/ 就是 /，解析后原样回来。
    data = data.replace("</", "<\\/")
    return f"""<h2>卡顿时间轴</h2><div class="box">
<svg class="tl-svg" id="tl-svg" viewBox="0 0 600 140" role="img" aria-label="帧时间曲线"></svg>
<div class="tl-readout" id="tl-readout">把鼠标移到曲线上看那一刻的帧时间；点红点跳到那次卡顿的证据。</div>
<script type="application/json" id="tl-data">{data}</script></div>"""


def _timeline_js():
    return """<script>
(function(){
var el=document.getElementById('tl-data');if(!el)return;
var d=JSON.parse(el.textContent);
var svg=document.getElementById('tl-svg');if(!svg)return;
var W=600,H=140,PL=8,PR=8,PT=10,PB=22;
var dur=d.duration||1;
var maxFt=50; d.points.forEach(function(p){if(p[1]>maxFt)maxFt=p[1];});
d.events.forEach(function(e){if(e.ft>maxFt)maxFt=e.ft;});
maxFt=Math.ceil(maxFt*1.1/10)*10;
function X(t){return PL+(t/dur)*(W-PL-PR);}
function Y(ft){return PT+(1-ft/maxFt)*(H-PT-PB);}
var NS='http://www.w3.org/2000/svg';
function mk(tag,attrs){var n=document.createElementNS(NS,tag);for(var k in attrs)n.setAttribute(k,attrs[k]);return n;}
var thr=33.3;
svg.appendChild(mk('line',{x1:PL,x2:W-PR,y1:Y(thr),y2:Y(thr),stroke:'#F59E0B','stroke-width':1,'stroke-dasharray':'4 4',opacity:0.7}));
var tx=mk('text',{x:W-PR,y:Y(thr)-4,fill:'#F59E0B','font-size':10,'text-anchor':'end'});tx.textContent='卡顿线 33.3ms';svg.appendChild(tx);
if(d.points.length>1){
  var pts=d.points.map(function(p){return X(p[0]).toFixed(1)+','+Y(p[1]).toFixed(1);}).join(' ');
  svg.appendChild(mk('polyline',{points:pts,fill:'none',stroke:'#2563EB','stroke-width':1.5}));
}
var readout=document.getElementById('tl-readout');
d.events.forEach(function(e){
  var c=mk('circle',{cx:X(e.t),cy:Y(e.ft),r:5,fill:'#EF4444',stroke:'#fff','stroke-width':1.5,'class':'ev-marker'});
  c.addEventListener('click',function(){
    var card=document.getElementById('ev-'+e.i);
    if(card){card.classList.add('open');card.scrollIntoView({behavior:'smooth',block:'center'});}
  });
  svg.appendChild(c);
});
svg.addEventListener('mousemove',function(ev){
  var r=svg.getBoundingClientRect();
  var t=(ev.clientX-r.left)/r.width*(W-PL-PR)/ (W-PL-PR) *dur;
  var best=null,bd=1e9;
  d.points.forEach(function(p){var dd=Math.abs(p[0]-t);if(dd<bd){bd=dd;best=p;}});
  if(best){var fps=best[1]>0?(1000/best[1]).toFixed(0):'--';
    readout.textContent='约 '+best[0].toFixed(1)+' 秒 · 帧时间 '+best[1].toFixed(1)+' 毫秒 · 约 '+fps+' FPS';}
});
})();
</script>"""


# 曲线图系列定义：(中文名, 单位, 线色, 量程下限, 默认显示)。
# 量程 = max(下限, 本局观测峰值)；缺页量程下限 0，即按观测峰值。
# 只画真实采到的维度：某条线一个有效点都没有就不进 series，
# 调用方把它列进 missing，渲染层灰字标“这一维没采到”。
_CHART_DEFS = {
    "fps": ("FPS", "", "#2563EB", 240, True),
    "ft": ("帧时间", "毫秒", "#7C3AED", 100, True),
    "gpu_load": ("GPU 占用", "%", "#10B981", 100, True),
    "vram": ("显存占用", "%", "#F59E0B", 100, True),
    "mem": ("内存占用", "%", "#06B6D4", 100, True),
    "gpu_temp": ("GPU 温度", "℃", "#EF4444", 100, True),
    "cpu_perf": ("CPU 性能", "%", "#84CC16", 100, False),
    "gpu_clock": ("GPU 频率", "MHz", "#EC4899", 3000, False),
    "gpu_power": ("GPU 功耗", "W", "#F97316", 200, False),
    "disk_ms": ("磁盘延迟", "毫秒", "#A855F7", 50, False),
    "faults": ("缺页", "次/秒", "#64748B", 0, False),
}
_CHART_ORDER = ["fps", "ft", "gpu_load", "vram", "mem", "gpu_temp",
                "cpu_perf", "gpu_clock", "gpu_power", "disk_ms", "faults"]


def _chart_section(chart):
    """游戏++式多线曲线图。chart 来自 app_wizard._build_chart_series：
    {"series": [{"key","t","v"}], "missing": [key], "events": [{"i","t","ft"}],
     "duration": 秒, "temp_before": ℃|None, "temp_after": ℃|None}。
    chart 为 None 时不画本区（命令行/旧入口走这支）。
    """
    if not chart:
        return ""
    series = chart.get("series") or []
    missing = chart.get("missing") or []
    events = chart.get("events") or []
    if not series and not events:
        return ""
    present = {s["key"]: s for s in series}
    js_series = []
    legend = []
    for key in _CHART_ORDER:
        label, unit, color, base, visible = _CHART_DEFS[key]
        if key in present:
            s = present[key]
            vals = [v for v in s["v"] if v is not None]
            scale = max(base, max(vals)) if vals else base
            if scale <= 0:
                scale = 1
            js_series.append({"key": key, "label": label, "unit": unit,
                              "color": color, "scale": scale, "visible": visible,
                              "t": s["t"], "v": s["v"]})
            off = "" if visible else " off"
            legend.append(
                f'<button class="chart-btn{off}" type="button" data-key="{key}">'
                f'<span class="dot" style="background:{color}"></span>'
                f'{html.escape(label)}{(" " + html.escape(unit)) if unit else ""}'
                f'<span class="cs">0–{scale:g}</span></button>')
        elif key in missing:
            legend.append(
                f'<span class="chart-missing"><span class="dot" style="background:#9CA3AF"></span>'
                f'{html.escape(label)}{(" " + html.escape(unit)) if unit else ""} {_MISSING}</span>')
    temp_note = ""
    tb = chart.get("temp_before")
    ta = chart.get("temp_after")
    parts = []
    if tb is not None:
        parts.append(f"录前 {tb:g}℃")
    if ta is not None:
        parts.append(f"录后 {ta:g}℃")
    if parts:
        temp_note = (f'<p class="muted">CPU 温度（LHM 仅 CPU 一路）：{"、".join(parts)}'
                     f'（仅录前/录后快照，录制中未连续采样）。</p>')
    data = json.dumps({"series": js_series, "events": events,
                       "duration": chart.get("duration") or 0}, ensure_ascii=False)
    # 内嵌 JSON 里的 "</" 写成 "<\/"（同时间轴：防 "</script>" 提前闭合块）。
    data = data.replace("</", "<\\/")
    return f"""<h2>全程曲线</h2><div class="box">
<p class="muted">像游戏++那样，一眼看完整局的波动。点图例可以开关每条线。</p>
<div class="chart-legend">{"".join(legend)}</div>
<svg class="chart-svg" id="chart-svg" viewBox="0 0 600 260" role="img" aria-label="全程多线曲线图"></svg>
<div class="chart-readout" id="chart-readout">把鼠标移到曲线上看那一刻各维度的数值；点红点跳到那次卡顿的证据。</div>
{temp_note}
<p class="muted">各条线按自身量程画（图例里写了每条线的量程），悬停看真实数值。帧与传感器时钟近似对齐（±几秒）。</p>
<script type="application/json" id="chart-data">{data}</script></div>"""


def _chart_js():
    return """<script>
(function(){
var el=document.getElementById('chart-data');if(!el)return;
var d=JSON.parse(el.textContent);
var svg=document.getElementById('chart-svg');if(!svg)return;
var W=600,H=260,PL=8,PR=8,PT=14,PB=22;
var dur=d.duration||1;
function X(t){return PL+(t/dur)*(W-PL-PR);}
function Y(v,scale){var s=scale||1;var r=v/s;if(r<0)r=0;if(r>1)r=1;return PT+(1-r)*(H-PT-PB);}
var NS='http://www.w3.org/2000/svg';
function mk(tag,attrs){var n=document.createElementNS(NS,tag);for(var k in attrs)n.setAttribute(k,attrs[k]);return n;}
[0,0.5,1].forEach(function(f){
  var y=PT+f*(H-PT-PB);
  svg.appendChild(mk('line',{x1:PL,x2:W-PR,y1:y,y2:y,stroke:'#888','stroke-width':1,opacity:0.25}));
});
var lines={};
d.series.forEach(function(s){
  var pts=[];
  for(var i=0;i<s.t.length;i++){
    var v=s.v[i];
    if(v===null||v===undefined)continue;
    pts.push(X(s.t[i]).toFixed(1)+','+Y(v,s.scale).toFixed(1));
  }
  if(pts.length<1)return;
  var pl=mk('polyline',{points:pts.join(' '),fill:'none',stroke:s.color,'stroke-width':1.5});
  if(!s.visible)pl.style.display='none';
  svg.appendChild(pl);lines[s.key]=pl;
});
var readout=document.getElementById('chart-readout');
var cursor=mk('line',{x1:0,x2:0,y1:PT,y2:H-PB,stroke:'#EF4444','stroke-width':1,opacity:0.35});
cursor.style.display='none';svg.appendChild(cursor);
d.events.forEach(function(e){
  var c=mk('circle',{cx:X(e.t),cy:PT+4,r:4.5,fill:'#EF4444',stroke:'#fff','stroke-width':1.5,'class':'ev-marker'});
  c.addEventListener('click',function(){
    var card=document.getElementById('ev-'+e.i);
    if(card){card.classList.add('open');card.scrollIntoView({behavior:'smooth',block:'center'});}
  });
  svg.appendChild(c);
});
document.querySelectorAll('.chart-btn').forEach(function(b){
  b.addEventListener('click',function(){
    var k=b.getAttribute('data-key');var pl=lines[k];if(!pl)return;
    var hidden=pl.style.display==='none';
    pl.style.display=hidden?'':'none';
    b.classList.toggle('off',!hidden);
  });
});
function fmtVal(s,v){
  if(v===null||v===undefined)return null;
  if(s.key==='fps'||s.key==='gpu_clock'||s.key==='faults')return String(Math.round(v));
  return v.toFixed(1);
}
svg.addEventListener('mousemove',function(ev){
  var r=svg.getBoundingClientRect();
  var t=(ev.clientX-r.left)/r.width*dur;
  cursor.setAttribute('x1',X(t));cursor.setAttribute('x2',X(t));
  cursor.style.display='';
  var parts=['约 '+t.toFixed(1)+' 秒'];
  d.series.forEach(function(s){
    var pl=lines[s.key];if(!pl||pl.style.display==='none')return;
    var best=null,bd=1e9;
    for(var i=0;i<s.t.length;i++){
      var dd=Math.abs(s.t[i]-t);if(dd<bd){bd=dd;best=s.v[i];}
    }
    if(best===null||best===undefined)return;
    parts.push(s.label+' '+fmtVal(s,best)+(s.unit||''));
  });
  readout.textContent=parts.join(' · ');
});
svg.addEventListener('mouseleave',function(){cursor.style.display='none';});
})();
</script>"""


def _theme_js():
    return """<script>
(function(){
var btn=document.getElementById('theme-btn');if(!btn)return;
function apply(mode){
  try{
    if(mode==='system'){document.documentElement.removeAttribute('data-theme');}
    else{document.documentElement.setAttribute('data-theme',mode);}
    localStorage.setItem('gsr-theme',mode);
  }catch(e){}
  btn.textContent=mode==='dark'?'浅色':(mode==='light'?'跟随系统':'深色');
}
var saved='system';
try{saved=localStorage.getItem('gsr-theme')||'system';}catch(e){}
if(saved!=='system'&&saved!=='light'&&saved!=='dark')saved='system';
apply(saved);
btn.addEventListener('click',function(){
  var cur='system';
  try{cur=localStorage.getItem('gsr-theme')||'system';}catch(e){}
  apply(cur==='system'?'dark':(cur==='dark'?'light':'system'));
});
})();
</script>"""


def render_report_html(game_name, started_iso, version, analysis, main, note,
                       frames=None, previous=None, chart=None):
    """渲染完整报告 HTML。analysis 来自 recorder.analyze_frames()；
    frames 为抽稀后的帧序列（可选）；previous 为上次同游戏摘要（可选，
    来自 history.last_same_game），有它才画历史对比区；
    chart 为曲线图数据（可选，来自 app_wizard._build_chart_series），
    有它才画全程曲线区。
    """
    events = analysis.get("events") or []
    _, top_events = _top_event_card_index(events)

    cause_rows = "".join(
        f"<tr><td>{html.escape(c)}</td><td class='num'>{n} 次</td>"
        f"<td style='color:var(--secondary)'>{html.escape(analysis.get('cause_whys', {}).get(c, ''))}</td></tr>"
        for c, n in sorted(analysis.get("cause_counts", {}).items(), key=lambda kv: -kv[1])
    ) or "<tr><td colspan='3'>没有检测到卡顿。</td></tr>"

    ev_cards = ""
    for i, ev in enumerate(top_events):
        sev_key, sev_label = _severity(ev.get("max_ft", 0))
        peak = ev.get("peak") or {}
        ed = ev.get("evidence") or {}
        rows = []
        rows.append(_ev_row("帧时间峰值", (_fmt(ev.get("max_ft")) + " 毫秒") if _fmt(ev.get("max_ft")) else None))
        rows.append(_ev_row("当时 FPS", _fmt(peak.get("fps"), 0)))
        rows.append(_ev_row("内存占用", (_fmt(ed.get("mem")) + "%") if _fmt(ed.get("mem")) else None))
        rows.append(_ev_row("GPU 温度", (_fmt(ed.get("gpu_temp")) + "℃") if _fmt(ed.get("gpu_temp")) else None))
        rows.append(_ev_row("GPU 占用", (_fmt(ed.get("gpu_load")) + "%") if _fmt(ed.get("gpu_load")) else None))
        rows.append(_ev_row("GPU 频率", (_fmt(ed.get("gpu_clock"), 0) + " MHz") if _fmt(ed.get("gpu_clock"), 0) else None))
        rows.append(_ev_row("显存占用", (_fmt(ed.get("vram_pct")) + "%") if _fmt(ed.get("vram_pct")) else None))
        rows.append(_ev_row("DPC 占比", (_fmt(ed.get("pdh_dpc")) + "%") if _fmt(ed.get("pdh_dpc")) else None))
        rows.append(_ev_row("磁盘延迟", (_fmt((ed.get("pdh_disk_sec_max") or 0) * 1000) + " 毫秒") if _fmt(ed.get("pdh_disk_sec_max")) else None))
        rows.append(_ev_row("缺页峰值", (_fmt(ed.get("pdh_faults_max"), 0) + " 次/秒") if _fmt(ed.get("pdh_faults_max"), 0) else None))
        why = ev.get("why") or ""
        ev_cards += (
            f'<div class="ev" id="ev-{i}">'
            f'<button class="ev-head" type="button" onclick="this.parentElement.classList.toggle(\'open\')">'
            f'<span class="ev-time">{_mmss(ev.get("approx_elapsed", 0))}</span>'
            f'<span class="ev-cause">{html.escape(ev.get("cause", ""))}</span>'
            f'{_badge(sev_key, sev_label)}</button>'
            f'<div class="ev-body"><div class="ev-body-in">'
            + (f'<div class="ev-why">{html.escape(why)}</div>' if why else "")
            + f'<div class="ev-grid">{"".join(rows)}</div>'
            f'</div></div></div>')
    if not ev_cards:
        ev_cards = "<p class='muted'>没有检测到卡顿。</p>"

    blind = analysis.get("blind_spots") or []
    blind_section = ""
    if blind:
        _items = "".join(f"<li>{html.escape(s)}</li>" for s in blind)
        blind_section = (f"<h2>本次未采到（盲区，不代表正常）</h2>"
                         f"<div class='box'><ul>{_items}</ul></div>")

    hist_section = ""
    if previous:
        def _bar(label, cur, prev, unit, better_high=True):
            try:
                c = float(cur)
                p = float(prev)
            except Exception:
                return ""
            if math.isnan(c) or math.isnan(p):
                return ""
            mx = max(c, p, 1e-9)
            cw = max(2.0, c / mx * 100)
            pw = max(2.0, p / mx * 100)
            color = "#2563EB" if (c >= p) == better_high else "#F59E0B"
            return (f'<div class="hist-bar"><span class="lbl">{html.escape(label)}</span>'
                    f'<div class="track"><div class="fill" style="width:{cw:.0f}%;background:{color}"></div></div>'
                    f'<span class="val">本局 {c:g}{unit}</span></div>'
                    f'<div class="hist-bar"><span class="lbl"></span>'
                    f'<div class="track"><div class="fill" style="width:{pw:.0f}%;background:var(--faint)"></div></div>'
                    f'<span class="val">上次 {p:g}{unit}</span></div>')

        bars = ""
        bars += _bar("卡顿次数", len(events), previous.get("stutter_count"), " 次", better_high=False)
        bars += _bar("平均 FPS", analysis.get("avg_fps"), previous.get("avg_fps"), "", better_high=True)
        bars += _bar("1% Low", analysis.get("low1"), previous.get("low1"), "", better_high=True)
        if bars:
            comp = analysis.get("history_comparison") or ""
            hist_section = (f"<h2>和上次同游戏对比</h2><div class='box'>"
                            f"<div class='warnbar'>画质/分辨率若改过，仅供参考。</div>"
                            + (f"<p>{html.escape(comp)}</p>" if comp else "")
                            + bars + "</div>")

    page = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>游戏卡顿诊断报告</title>
{_css()}</head><body><div class="wrap">
<div class="topbar"><div><h1>游戏卡顿诊断报告</h1>
<p class="muted">游戏：{html.escape(game_name)}　开始时间：{html.escape(started_iso)}　记录程序版本：{html.escape(str(version))}</p></div>
<button class="theme-btn" id="theme-btn" type="button">深色</button></div>
<div class="hero"><p class="main">{html.escape(main)}</p><p class="muted">{html.escape(note)}</p>
<p class="muted">这只是最可能的原因，不是百分之百——数据不够时，结论也可能错。</p></div>
<div class="bento">
<div class="cell"><div class="k">平均 FPS</div><div class="v">{_fmt(analysis.get('avg_fps')) or '—'}</div></div>
<div class="cell"><div class="k">1% Low FPS</div><div class="v">{_fmt(analysis.get('low1')) or '—'}</div></div>
<div class="cell"><div class="k">卡顿次数</div><div class="v">{len(events)}<span class="u"> 次</span></div></div>
<div class="cell"><div class="k">最差一帧</div><div class="v">{_fmt(analysis.get('max_ft')) or '—'}<span class="u"> 毫秒</span></div></div>
</div>
<p class="muted">总帧数 {analysis.get('frame_count')} · 内存占用平均 {_fmt(analysis.get('mem_mean')) or '—'}%</p>
{_timeline_section(analysis, frames)}
{_chart_section(chart)}
{blind_section}
<h2>各种可能原因各占多少</h2><div class="box"><table>
<tr><th>可能原因</th><th class="num">卡顿次数</th><th>说明</th></tr>{cause_rows}</table>
<p class="muted">一次卡顿只算一个最可能的原因，排第一的不等于唯一原因，几个原因叠在一起也很常见。传感器和帧数据的对齐是近似的（±几秒），因为它们是两个独立采集。</p></div>
<h2>每次卡顿的证据</h2>
{ev_cards}
{hist_section}
<p class="muted">本报告由游戏卡顿记录程序自动生成，数据只存在你的电脑上，没有上传。</p>
</div>
{_timeline_js()}
{_chart_js()}
{_theme_js()}
</body></html>
"""
    return page
