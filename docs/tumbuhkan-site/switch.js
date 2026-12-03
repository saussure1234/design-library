/* 色の組み合わせと名前の切り替え（Tumbuhkan サービスページ候補・共通）。
   色＝5つの変数を差し替える：--brand（信頼の濃い色）--brand-ink（その上の文字）--tint（淡い地）--pop（明るい差し色）--on-pop（その上の文字）
        （古い --accent も --brand と同じにする）
   名前＝ class="brandword" の中身だけ Tumbuh / Tumbuhkan に切り替える（見出しの「Tumbuhkan tokomu.」は動詞なので印を付けない）。
        製品名は <span class="brandword">Tumbuhkan</span><span class="prodword"> Chat</span> のように組む（Tumbuh の時は空白を詰めて TumbuhChat）。
   ?p=<組み合わせ>&n=tumbuh|tumbuhkan でも指定できる。選んだ物はこのブラウザに覚える。 */
(function () {
  var P = [
    ['hutan', '深い森×ライム', { brand: '#14532D', 'brand-ink': '#FFFFFF', tint: '#ECF4EE', pop: '#B8E62E', 'on-pop': '#14532D' }],
    ['nila', '藍×ターメリック', { brand: '#1F3A5F', 'brand-ink': '#FFFFFF', tint: '#EDF2F8', pop: '#F2AE02', 'on-pop': '#16161D' }],
    ['wine', 'えんじ×生成り', { brand: '#6B1E2E', 'brand-ink': '#FFFFFF', tint: '#F7F0E8', pop: '#E9B872', 'on-pop': '#3A0F18' }],
    ['teal', '深いティール×コーラル', { brand: '#0F4C4A', 'brand-ink': '#FFFFFF', tint: '#EAF4F2', pop: '#FF7A5C', 'on-pop': '#1A1A1A' }],
    ['navy', '濃紺×ミント', { brand: '#0B2545', 'brand-ink': '#FFFFFF', tint: '#EEF2F7', pop: '#3DDC97', 'on-pop': '#0B2545' }],
    ['ink', '墨（白黒）', { brand: '#16161D', 'brand-ink': '#FFFFFF', tint: '#F4F4F5', pop: '#16161D', 'on-pop': '#FFFFFF' }]
  ];
  var q = new URLSearchParams(location.search);
  function get(k, d) { try { return q.get(k) || localStorage.getItem('tbx-' + k) || d; } catch (e) { return q.get(k) || d; } }
  function set(k, v) { try { localStorage.setItem('tbx-' + k, v); } catch (e) {} }
  var cur = get('p', 'hutan'), name = get('n', 'tumbuh'), box;
  function applyP(id) {
    var p = P.find(function (x) { return x[0] === id; }) || P[0];
    var r = document.documentElement.style;
    Object.keys(p[2]).forEach(function (k) { r.setProperty('--' + k, p[2][k]); });
    r.setProperty('--accent', p[2].brand);
    cur = p[0]; set('p', cur); paint();
  }
  function applyN(v) {
    name = v; set('n', v);
    document.querySelectorAll('.brandword').forEach(function (e) { e.textContent = v === 'tumbuh' ? 'Tumbuh' : 'Tumbuhkan'; });
    document.querySelectorAll('.prodword').forEach(function (e) {
      if (!e.dataset.w) e.dataset.w = e.textContent.trim();
      e.textContent = v === 'tumbuh' ? e.dataset.w : ' ' + e.dataset.w;
    });
    paint();
  }
  function paint() {
    if (!box) return;
    box.querySelectorAll('[data-p]').forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.p === cur); });
    box.querySelectorAll('[data-n]').forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.n === name); });
  }
  function ui() {
    var css = document.createElement('style');
    css.textContent = '.tb-switch{position:fixed;z-index:2147483000;left:50%;transform:translateX(-50%);bottom:max(12px,env(safe-area-inset-bottom));display:flex;gap:8px;align-items:center;background:#fff;border:1px solid #ddd;border-radius:999px;padding:6px 10px;box-shadow:0 6px 24px rgba(0,0,0,.14);font:600 12px/1 system-ui,sans-serif;color:#16161d;max-width:calc(100vw - 24px);overflow-x:auto}' +
      '.tb-switch button{all:unset;cursor:pointer;box-sizing:border-box}.tb-switch .tb-sw{width:26px;height:26px;border-radius:50%;flex:none;position:relative;overflow:hidden;box-shadow:inset 0 0 0 1px rgba(0,0,0,.15)}.tb-sw i{position:absolute;right:0;bottom:0;width:50%;height:50%}.tb-switch .tb-sw[aria-pressed=true]{outline:2px solid #16161d;outline-offset:2px}' +
      '.tb-switch .tb-n{padding:7px 10px;border-radius:999px;white-space:nowrap}.tb-switch .tb-n[aria-pressed=true]{background:#16161d;color:#fff}.tb-sep{width:1px;height:18px;background:#ddd;flex:none}';
    document.head.appendChild(css);
    box = document.createElement('div'); box.className = 'tb-switch'; box.setAttribute('role', 'group'); box.setAttribute('aria-label', 'color and name');
    P.forEach(function (p) { var b = document.createElement('button'); b.className = 'tb-sw'; b.dataset.p = p[0]; b.title = p[1]; b.style.background = p[2].brand; var i = document.createElement('i'); i.style.background = p[2].pop; b.appendChild(i); b.onclick = function () { applyP(p[0]); }; box.appendChild(b); });
    var sep = document.createElement('span'); sep.className = 'tb-sep'; box.appendChild(sep);
    [['tumbuh', 'Tumbuh'], ['tumbuhkan', 'Tumbuhkan']].forEach(function (x) { var b = document.createElement('button'); b.className = 'tb-n'; b.dataset.n = x[0]; b.textContent = x[1]; b.onclick = function () { applyN(x[0]); }; box.appendChild(b); });
    if (!/[?&]shot=1/.test(location.search)) document.body.appendChild(box);
  }
  function start() { ui(); applyP(cur); applyN(name); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
