"""Built-in mobile-friendly LAN Web Manager for 晴历 (http://<ip>:8765)."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict
from urllib.parse import parse_qs, urlparse

from .config import add_event, delete_event, load_events
from .weather import search_cities

HTML_PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>晴历 · 管理</title>
<style>
  :root{--bg:#0b1020;--card:#151d34;--line:#263252;--txt:#f1f5f9;--sub:#94a3b8;--acc:#3b82f6;--ok:#22c55e;--bad:#ef4444;}
  *{box-sizing:border-box}
  body{margin:0 auto;padding:16px;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Noto Sans CJK SC",sans-serif;background:var(--bg);color:var(--txt);max-width:520px}
  h1{font-size:20px;margin:4px 0 12px;display:flex;align-items:center;justify-content:space-between}
  h1 span{font-size:12px;color:var(--sub);font-weight:400}
  .card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px;margin-bottom:14px}
  .card h2{font-size:14px;margin:0 0 10px;color:#cbd5e1}
  .row{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px;align-items:center}
  input,select,button{font-size:14px;border-radius:10px;border:1px solid var(--line);background:#0f162a;color:var(--txt);padding:8px 10px}
  input,select{flex:1;min-width:96px}
  button{background:var(--acc);border:none;color:#fff;font-weight:600;cursor:pointer;white-space:nowrap}
  button.sec{background:#25314f}
  button.bad{background:var(--bad);padding:5px 10px;font-size:12px}
  button.ok{background:var(--ok)}
  .pill{display:inline-flex;align-items:center;gap:6px;padding:6px 10px;border-radius:999px;background:#1e2947;font-size:13px;cursor:pointer;border:1px solid transparent}
  .pill.active{border-color:var(--acc);background:#1d3560}
  .item{display:flex;align-items:center;justify-content:space-between;padding:8px 0;border-bottom:1px solid #1e2845;font-size:14px}
  .item:last-child{border-bottom:none}
  .sub{font-size:12px;color:var(--sub)}
  .msg{font-size:12px;color:#7dd3fc;min-height:16px;margin-top:4px}
</style>
</head>
<body>
  <h1>晴历 <span id="status">加载中...</span></h1>

  <div class="card">
    <h2>快速控制</h2>
    <div class="row" id="pages"></div>
    <div class="row">
      <button class="ok" onclick="pomo('toggle')">🍅 番茄钟 开始/暂停</button>
      <button class="sec" onclick="pomo('reset')">重置</button>
      <button class="sec" onclick="refreshWeather()">刷新天气</button>
    </div>
    <div class="row">
      <span class="sub">背光亮度</span>
      <input type="range" id="br" min="5" max="100" value="75" onchange="setBright(this.value)">
      <span id="brv" class="sub">75%</span>
    </div>
    <div class="msg" id="msg"></div>
  </div>

  <div class="card">
    <h2>个性化设置 / Settings</h2>
    <div class="sub" style="margin-bottom:6px">语言 / Language</div>
    <div class="row" id="langs"></div>
    <div class="sub" style="margin-bottom:6px">主题配色</div>
    <div class="row" id="themes"></div>
    <div class="row">
      <span class="sub">专注(分)</span>
      <input id="pwork" type="number" min="1" max="120" style="max-width:76px">
      <span class="sub">休息(分)</span>
      <input id="pbrk" type="number" min="1" max="60" style="max-width:76px">
      <button class="sec" onclick="savePomo()">保存</button>
    </div>
    <div class="row">
      <input id="quote" placeholder="自定义每日一言（留空用内置轮播）">
      <button class="sec" onclick="saveQuote()">保存</button>
    </div>
    <div class="row">
      <label class="sub" style="display:flex;align-items:center;gap:6px;cursor:pointer">
        <input id="nighton" type="checkbox" style="flex:0;min-width:auto" onchange="saveNight()">
        夜间自动护眼（23:00–07:00 降亮度至15%）
      </label>
    </div>
  </div>

  <div class="card">
    <h2>城市管理</h2>
    <div class="row" id="cities"></div>
    <div class="row">
      <button class="ok" onclick="autoGeo()">📍 IP自动定位</button>
    </div>
    <div class="row">
      <input id="cityq" placeholder="输入城市名（如 宿迁 / 杭州）">
      <button onclick="searchCity()">搜索</button>
    </div>
    <div id="cityres"></div>
  </div>

  <div class="card">
    <h2>倒数日 / 日程</h2>
    <div class="row">
      <input id="evtitle" placeholder="标题，如 生日">
      <input id="evdate" type="date">
    </div>
    <div class="row">
      <select id="evrep">
        <option value="none">不重复</option>
        <option value="monthly">每月重复</option>
        <option value="yearly">每年重复</option>
      </select>
      <select id="evcol">
        <option value="#5AC8FA">天蓝</option>
        <option value="#FF6B6B">珊瑚红</option>
        <option value="#FF9F43">琥珀橙</option>
        <option value="#2ECC71">翡翠绿</option>
        <option value="#A78BFA">薰衣草紫</option>
      </select>
      <button onclick="addEv()">添加</button>
    </div>
    <div id="evlist"></div>
  </div>

<script>
const PAGE_LABELS = ['1天气','2预报','3日历','4黄历','5日程','6时钟'];
const THEME_LIST = [['ocean','海洋蓝'],['midnight','极夜黑'],['amber','琥珀金'],['forest','护眼绿']];
function toast(t){ document.getElementById('msg').textContent = t; setTimeout(()=>{document.getElementById('msg').textContent=''}, 2500); }
async function api(path, opts){
  const r = await fetch(path, opts);
  return r.json();
}
async function load(){
  const s = await api('/api/state');
  document.getElementById('status').textContent = `${s.city_name} · ${s.time}`;
  document.getElementById('br').value = s.brightness;
  document.getElementById('brv').textContent = s.brightness + '%';
  document.getElementById('pwork').value = s.pomodoro_work_min || 25;
  document.getElementById('pbrk').value = s.pomodoro_break_min || 5;
  document.getElementById('quote').value = s.custom_quote || '';
  document.getElementById('nighton').checked = !!s.night_mode_enabled;
  document.getElementById('pages').innerHTML = PAGE_LABELS.map((n,i)=>`<span class="pill ${i===s.page?'active':''}" onclick="setPage(${i})">${n}</span>`).join('');
  document.getElementById('themes').innerHTML = THEME_LIST.map(([k,n])=>`<span class="pill ${k===s.theme?'active':''}" onclick="setTheme('${k}')">${n}</span>`).join('');
  document.getElementById('langs').innerHTML = [['zh','中文'],['en','English']].map(([k,n])=>`<span class="pill ${k===s.lang?'active':''}" onclick="setLang('${k}')">${n}</span>`).join('');
  document.getElementById('cities').innerHTML = s.cities.map((c,i)=>`<span class="pill ${i===s.city_index?'active':''}" onclick="selectCity(${i})">${c.name}${s.cities.length>1?` <a style="color:#94a3b8;text-decoration:none" onclick="event.stopPropagation();delCity(${i})">×</a>`:''}</span>`).join('');
  document.getElementById('evlist').innerHTML = s.events.map(e=>`<div class="item"><div><strong style="color:${e.color||'inherit'}">●</strong> ${e.title}<div class="sub">${e.date} ${e.repeat==='yearly'?'· 每年':e.repeat==='monthly'?'· 每月':''}</div></div><button class="bad" onclick="delEv('${e.id}')">删除</button></div>`).join('') || '<div class="sub">暂无日程</div>';
}
async function setPage(i){ await api('/api/page',{method:'POST',body:JSON.stringify({page:i})}); load(); }
async function setTheme(t){ await api('/api/settings',{method:'POST',body:JSON.stringify({theme:t})}); toast('已切换主题'); load(); }
async function setLang(l){ await api('/api/settings',{method:'POST',body:JSON.stringify({lang:l})}); toast(l==='en'?'Switched to English':'已切换为中文'); load(); }
async function savePomo(){
  const w = parseInt(document.getElementById('pwork').value)||25;
  const b = parseInt(document.getElementById('pbrk').value)||5;
  await api('/api/settings',{method:'POST',body:JSON.stringify({pomodoro_work_min:w,pomodoro_break_min:b})});
  toast('番茄钟时长已保存'); load();
}
async function saveQuote(){
  const q = document.getElementById('quote').value.trim();
  await api('/api/settings',{method:'POST',body:JSON.stringify({custom_quote:q})});
  toast('每日一言已更新');
}
async function saveNight(){
  const on = document.getElementById('nighton').checked;
  await api('/api/settings',{method:'POST',body:JSON.stringify({night_mode_enabled:on})});
  toast(on ? '已开启夜间护眼' : '已关闭夜间护眼');
}
async function selectCity(i){ await api('/api/city/select',{method:'POST',body:JSON.stringify({index:i})}); toast('已切换城市'); load(); }
async function autoGeo(){ await api('/api/city/auto_geo',{method:'POST'}); toast('正在后台通过 IP 定位...'); setTimeout(load, 4000); }
async function delCity(i){ await api('/api/city/delete',{method:'POST',body:JSON.stringify({index:i})}); load(); }
async function refreshWeather(){ await api('/api/weather/refresh',{method:'POST'}); toast('正在刷新天气...'); }
async function pomo(action){ await api('/api/pomodoro',{method:'POST',body:JSON.stringify({action})}); toast('番茄钟已更新'); load(); }
async function setBright(v){ document.getElementById('brv').textContent=v+'%'; await api('/api/brightness',{method:'POST',body:JSON.stringify({value:parseInt(v)})}); }
async function searchCity(){
  const q = document.getElementById('cityq').value.trim();
  if(!q) return;
  const res = await api('/api/city/search?q='+encodeURIComponent(q));
  document.getElementById('cityres').innerHTML = (res.results||[]).map(c=>`<div class="item"><div>${c.name} <span class="sub">${c.region}</span></div><button class="sec" onclick='addCity(${JSON.stringify(c)})'>添加</button></div>`).join('') || '<div class="sub">未找到城市</div>';
}
async function addCity(c){
  await api('/api/city/add',{method:'POST',body:JSON.stringify(c)});
  document.getElementById('cityres').innerHTML='';
  document.getElementById('cityq').value='';
  toast('已添加并切换至 '+c.name); load();
}
async function addEv(){
  const title = document.getElementById('evtitle').value.trim();
  const date = document.getElementById('evdate').value;
  const repeat = document.getElementById('evrep').value;
  const color = document.getElementById('evcol').value;
  if(!title||!date){ toast('请填写标题和日期'); return; }
  await api('/api/events',{method:'POST',body:JSON.stringify({title,date,repeat,color})});
  document.getElementById('evtitle').value='';
  toast('已添加日程'); load();
}
async function delEv(id){ await api('/api/events/delete',{method:'POST',body:JSON.stringify({id})}); load(); }
load();
</script>
</body>
</html>
"""


class WebServerThread:
    def __init__(
        self,
        port: int,
        get_state: Callable[[], Dict[str, Any]],
        dispatch: Callable[[str, Dict[str, Any]], Dict[str, Any]],
    ) -> None:
        self.port = port
        self.get_state = get_state
        self.dispatch = dispatch
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        get_state = self.get_state
        dispatch = self.dispatch

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: Any) -> None:
                return

            def _send_json(self, obj: Any, code: int = 200) -> None:
                body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _read_json(self) -> Dict[str, Any]:
                ln = int(self.headers.get("Content-Length", "0") or 0)
                if ln <= 0:
                    return {}
                try:
                    return json.loads(self.rfile.read(ln).decode("utf-8"))
                except Exception:
                    return {}

            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                if parsed.path in ("/", "/index.html"):
                    body = HTML_PAGE.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if parsed.path == "/api/state":
                    self._send_json(get_state())
                    return
                if parsed.path == "/api/events":
                    self._send_json({"events": load_events()})
                    return
                if parsed.path == "/api/city/search":
                    qs = parse_qs(parsed.query)
                    q = (qs.get("q") or [""])[0]
                    self._send_json({"results": search_cities(q)})
                    return
                self._send_json({"error": "not found"}, 404)

            def do_POST(self) -> None:
                parsed = urlparse(self.path)
                body = self._read_json()
                if parsed.path == "/api/events":
                    ev = add_event(
                        str(body.get("title", "")),
                        str(body.get("date", "")),
                        str(body.get("repeat", "none")),
                        str(body.get("color", "#5AC8FA")),
                    )
                    dispatch("reload_events", {})
                    self._send_json({"ok": True, "event": ev})
                    return
                if parsed.path == "/api/events/delete":
                    ok = delete_event(str(body.get("id", "")))
                    dispatch("reload_events", {})
                    self._send_json({"ok": ok})
                    return
                res = dispatch(parsed.path, body)
                self._send_json(res)

        try:
            self._server = ThreadingHTTPServer(("0.0.0.0", self.port), Handler)
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()
        except Exception:
            self._server = None

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.server_close()
            except Exception:
                pass
            self._server = None
