// 場面5「Lighthouse」（2026-12-14・So：05 に Lighthouse・元の人の塔はなくす・絵も灯台らしく）
// 暗い海に岩と灯台。灯が点り、光の帯がゆっくり回って海の粒と遠くの小さな灯（シグナル）を照らす
// → 回転がゆるみ、本線の朱い線の向きで止まり、光が朱を帯びて線へつながる（＝ともに進む方向を見極める）
//
// 使い方は sc5.js（人の塔）と同じ：
//   const sc5 = await createScene5({ THREE, scene, center, quality, renderer, lineDir, linePoint });
//   毎フレーム const v = sc5.update(t, dt, p)  … p＝場面の進み 0〜1。戻り値 v＝{ lookY, camHeight }（center からの高さ）
//       0〜0.14 暗い海と灯台の影／0.14〜0.24 灯が点る／0.24〜0.78 光が回る／0.78〜0.94 線の向きでゆっくり止まる／0.9〜1 朱の光が線へ
//   毎フレーム sc5.audio(SND.out(), level)／sc5.setCamera(camera)（互換・何もしない）／sc5.dispose()
//   大きさ：center を海面の中心として、岩の半径約3.4・灯台の高さ約9.4。カメラ約17の距離で収まる（人の塔と同じ）
export async function createScene5({ THREE, scene, center, quality = 'pc', renderer = null, lineDir = null, linePoint = null, lineCurve = null }) {
  const SP = quality === 'sp';
  const TAU = Math.PI * 2;
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
  const lerp = (a, b, t) => a + (b - a) * t;
  let seed = 7317;
  const rnd = () => { seed |= 0; seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const rr = (a, b) => a + (b - a) * rnd();
  const SIG = new THREE.Color().setRGB(1, 0.36, 0.13);
  const WARM = new THREE.Color(0xfff1d6);
  const geos = [], mats = [];
  const G = (g) => (geos.push(g), g), M = (m) => (mats.push(m), m);

  let envTex = null;
  if (renderer) {
    const { RoomEnvironment } = await import('three/addons/environments/RoomEnvironment.js');
    const pm = new THREE.PMREMGenerator(renderer); envTex = pm.fromScene(new RoomEnvironment(), 0.04).texture; pm.dispose();
  }

  const group = new THREE.Group(); group.position.copy(center); scene.add(group);
  const SC = SP ? 0.5 : 0.6;                       // 人の塔と同じカメラで灯台と海が収まる大きさ（灯の高さ≒注視点）
  group.scale.setScalar(SC); group.position.x += SP ? 1.7 : 2.6; group.position.z -= 1.5;   // 本線の朱い線が塔の手前を横切らないよう右奥へ
  // 線の向き（水平に倒した角度）。光はここで止まる
  const ld = (lineDir ? lineDir.clone() : new THREE.Vector3(0, 0, -1)); ld.y = 0; if (ld.lengthSq() < 1e-6) ld.set(0, 0, -1); ld.normalize();
  // 止まる向き＝塔から本線（朱い線）の一番近い点へ。最後に光が線に届き、灯がその間に一列に並ぶ
  const toLine = linePoint ? new THREE.Vector3(linePoint.x - (group.position.x - center.x), 0, linePoint.z - (group.position.z - center.z)) : null;
  const aimAng = toLine && toLine.lengthSq() > 1 ? Math.atan2(toLine.x, toLine.z) : Math.atan2(ld.x, ld.z);
  const lineDist = toLine ? toLine.length() / SC : 20;

  // ---------- 岩 ----------
  const ROCK_TOP = 1.15;
  {
    const g = G(new THREE.IcosahedronGeometry(1, SP ? 3 : 4));
    const p = g.attributes.position, v = new THREE.Vector3();
    for (let i = 0; i < p.count; i++) {
      v.fromBufferAttribute(p, i);
      const n = Math.sin(v.x * 3.1 + 1.3) * Math.sin(v.z * 2.7 + 0.4) * 0.16 + Math.sin(v.x * 7.3 + v.z * 5.1) * 0.05 + Math.sin(v.y * 9 + v.x * 4) * 0.03;
      v.multiplyScalar(1 + n);
      v.set(v.x * 3.4, v.y > 0 ? v.y * 1.2 : v.y * 1.6, v.z * 3.1);
      if (v.y > ROCK_TOP - 0.05) v.y = ROCK_TOP - 0.05 + (v.y - ROCK_TOP) * 0.25;   // 頂は平らに（灯台の足場）
      p.setXYZ(i, v.x, v.y, v.z);
    }
    g.computeVertexNormals();
    const m = M(new THREE.MeshStandardMaterial({ color: 0x1b1f27, roughness: 0.96, metalness: 0, flatShading: true, envMap: envTex, envMapIntensity: 0.12 }));
    const rock = new THREE.Mesh(g, m); rock.position.y = -0.2; group.add(rock);
  }

  // ---------- 灯台 ----------
  const TOWER_H = 6.6, LAMP_Y = ROCK_TOP + TOWER_H + 0.62;
  // 本線の朱い線は灯台の手前で止まり、短い朱の線で灯につながる（12/14 So）。出口＝線の続き（遠い光）の向き
  let lineU = null, exitAng = aimAng, exitTilt = 0, link = null;
  if (lineCurve) {
    const lamp = group.position.clone().add(new THREE.Vector3(0, LAMP_Y * SC, 0)); let bu = 0, bd = 1e9; const q = new THREE.Vector3();
    for (let i = 0; i <= 3000; i++) { lineCurve.getPointAt(i / 3000, q); const d = q.distanceToSquared(lamp); if (d < bd) { bd = d; bu = i / 3000; } }
    lineU = bu; link = lineCurve.getPointAt(bu).sub(group.position).divideScalar(SC);   // 灯から見た線の端（group の中の座標）
    const ahead = lineCurve.getPointAt(1).sub(lamp); exitAng = Math.atan2(ahead.x, ahead.z); exitTilt = -Math.atan2(ahead.y, Math.hypot(ahead.x, ahead.z));   // 出口＝奥の光
  }
  const white = M(new THREE.MeshPhysicalMaterial({ color: 0xdfe3ea, roughness: 0.78, metalness: 0, sheen: 0.6, sheenColor: new THREE.Color(0xc3d2f2), sheenRoughness: 0.5, envMap: envTex, envMapIntensity: 0.3 }));
  const dark = M(new THREE.MeshStandardMaterial({ color: 0x14171d, roughness: 0.55, metalness: 0.3, envMap: envTex, envMapIntensity: 0.4 }));
  {
    // 塔：裾が広がる、細い円錐台（ろくろ）
    const pts = [];
    for (let i = 0; i <= 24; i++) { const y = i / 24 * TOWER_H; const r = lerp(1.02, 0.62, Math.pow(i / 24, 0.9)) + (i === 0 ? 0.08 : 0); pts.push(new THREE.Vector2(r, y)); }
    const tower = new THREE.Mesh(G(new THREE.LatheGeometry(pts, SP ? 40 : 72)), white); tower.position.y = ROCK_TOP; group.add(tower);
    // 細い黒の輪郭（帯）：3本
    [0.04, 0.5, 0.97].forEach((k) => {
      const y = k * TOWER_H, r = lerp(1.02, 0.62, Math.pow(k, 0.9)) + 0.012;
      const band = new THREE.Mesh(G(new THREE.TorusGeometry(r, 0.022, 6, SP ? 48 : 96)), dark); band.rotation.x = Math.PI / 2; band.position.y = ROCK_TOP + y; group.add(band);
    });
    // 小窓（縦に3つ）
    for (let i = 0; i < 3; i++) {
      const y = TOWER_H * (0.25 + i * 0.24), r = lerp(1.02, 0.62, Math.pow(y / TOWER_H, 0.9));
      const w = new THREE.Mesh(G(new THREE.PlaneGeometry(0.16, 0.3)), dark); w.position.set(0, ROCK_TOP + y, r + 0.005); group.add(w);
    }
    // 回廊（張り出した床＋手すり）
    const gal = new THREE.Mesh(G(new THREE.CylinderGeometry(0.98, 0.9, 0.12, SP ? 32 : 64)), dark); gal.position.y = ROCK_TOP + TOWER_H + 0.06; group.add(gal);
    const rail = new THREE.Mesh(G(new THREE.TorusGeometry(0.95, 0.014, 5, SP ? 40 : 80)), dark); rail.rotation.x = Math.PI / 2; rail.position.y = ROCK_TOP + TOWER_H + 0.44; group.add(rail);
    const postG = G(new THREE.CylinderGeometry(0.012, 0.012, 0.38, 4));
    for (let i = 0; i < (SP ? 16 : 28); i++) { const a = i / (SP ? 16 : 28) * TAU; const pp = new THREE.Mesh(postG, dark); pp.position.set(Math.sin(a) * 0.95, ROCK_TOP + TOWER_H + 0.25, Math.cos(a) * 0.95); group.add(pp); }
    // 灯室の柱と屋根
    const frameG = G(new THREE.CylinderGeometry(0.018, 0.018, 0.86, 4));
    for (let i = 0; i < 8; i++) { const a = i / 8 * TAU; const f = new THREE.Mesh(frameG, dark); f.position.set(Math.sin(a) * 0.55, LAMP_Y, Math.cos(a) * 0.55); group.add(f); }
    const roof = new THREE.Mesh(G(new THREE.ConeGeometry(0.72, 0.62, SP ? 24 : 48)), dark); roof.position.y = LAMP_Y + 0.74; group.add(roof);
    const knob = new THREE.Mesh(G(new THREE.SphereGeometry(0.07, 12, 8)), dark); knob.position.y = LAMP_Y + 1.1; group.add(knob);
  }
  // 灯室のガラス（点ると内側が光る）
  const glassM = M(new THREE.MeshBasicMaterial({ color: WARM, transparent: true, opacity: 0.04, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide }));
  const glass = new THREE.Mesh(G(new THREE.CylinderGeometry(0.54, 0.54, 0.84, SP ? 24 : 48, 1, true)), glassM); glass.position.y = LAMP_Y; group.add(glass);

  // ---------- 灯（にじむ光） ----------
  const glowTex = (() => {
    const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d');
    const gr = x.createRadialGradient(64, 64, 0, 64, 64, 64); gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.18, 'rgba(255,255,255,.55)'); gr.addColorStop(0.5, 'rgba(255,255,255,.12)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
    x.fillStyle = gr; x.fillRect(0, 0, 128, 128); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
  })();
  const mkGlow = (s, col) => { const m = M(new THREE.SpriteMaterial({ map: glowTex, color: col, transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending })); const sp = new THREE.Sprite(m); sp.scale.setScalar(s); return sp; };
  const lampCore = mkGlow(1.3, WARM); lampCore.position.y = LAMP_Y; group.add(lampCore);
  const lampHalo = mkGlow(6.5, WARM); lampHalo.position.y = LAMP_Y; group.add(lampHalo);
  const lampL = new THREE.PointLight(0xffe7c4, 0, 14, 1.6); lampL.position.y = LAMP_Y; group.add(lampL);

  // ---------- 光の帯（2本・反対向き） ----------
  const BEAM_L = SP ? 26 : 34;
  const beamU = { uA: { value: 0 }, uCol: { value: WARM.clone() }, uL: { value: BEAM_L } };
  const beamM = M(new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, uniforms: beamU,
    vertexShader: 'varying vec3 vP;void main(){vP=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: 'uniform float uA,uL;uniform vec3 uCol;varying vec3 vP;void main(){float z=clamp(vP.z/uL,0.,1.);float r=length(vP.xy);float w=.05+z*(1.-.0);float rad=mix(.06,1.,z)*2.4;float edge=1.-smoothstep(rad*.25,rad,r);float fall=pow(1.-z,1.1)*(1.-exp(-z*30.));float core=exp(-pow(r/(rad*.35),2.));gl_FragColor=vec4(uCol*(edge*.7+core*.6)*fall*uA*.9,1.);}'
  }));
  const beamRig = new THREE.Group(); beamRig.position.y = LAMP_Y; group.add(beamRig);
  const coneG = G(new THREE.CylinderGeometry(2.4, 0.06, BEAM_L, SP ? 20 : 36, 1, true)); coneG.rotateX(Math.PI / 2); coneG.translate(0, 0, BEAM_L / 2);
  const beamA = new THREE.Mesh(coneG, beamM), beamB = new THREE.Mesh(coneG, beamM); beamB.rotation.y = Math.PI;
  beamA.rotation.x = 0.045; beamB.rotation.x = 0.045;   // 少しだけ海面へ向ける
  beamA.frustumCulled = beamB.frustumCulled = false;
  beamRig.add(beamA, beamB);

  // ---------- 朱の光（最後に線の向きへ伸びる） ----------
  const rayU = { uG: { value: 0 }, uA: { value: 0 } };
  const rayLen = 46 / SC;
  const ray = new THREE.Mesh(G(new THREE.PlaneGeometry(rayLen, 0.16, 1, 1).translate(rayLen / 2, 0, 0)), M(new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, uniforms: rayU,
    vertexShader: 'varying vec2 vU;void main(){vU=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: 'uniform float uG,uA;varying vec2 vU;void main(){float on=smoothstep(uG,uG-.03,vU.x);float head=exp(-pow((vU.x-uG)*40.,2.))*2.5;gl_FragColor=vec4(vec3(1.,.36,.13)*(on*(1.-vU.x*.4)+head*step(.001,uG))*uA,1.);}'
  })));
  ray.rotation.y = -Math.PI / 2 + aimAng; ray.position.y = LAMP_Y; ray.frustumCulled = false; group.add(ray);
  // 線の端→灯をつなぐ朱の短い線
  const linkU = { uA: { value: 0 }, uT: { value: 0 } };
  if (link) {
    const a0 = new THREE.Vector3(0, LAMP_Y, 0), cv = new THREE.QuadraticBezierCurve3(link.clone(), new THREE.Vector3((link.x) * 0.5, LAMP_Y + 0.6, link.z * 0.5), a0);
    const lm = new THREE.Mesh(G(new THREE.TubeGeometry(cv, 48, 0.05, 6, false)), M(new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: linkU,
      vertexShader: 'varying vec2 vU;void main(){vU=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
      fragmentShader: 'uniform float uA,uT;varying vec2 vU;void main(){float p=pow(max(0.,sin(vU.x*40.-uT*5.)),16.);gl_FragColor=vec4(vec3(1.,.32,.11)*(1.6+p*2.)*uA,1.);}' })));
    lm.frustumCulled = false; group.add(lm);
  }


  // ---------- 海（粒の面）：光が当たった所だけ明るくなる ----------
  const seaU = { uT: { value: 0 }, uAng: { value: 0 }, uOn: { value: 0 }, uWarm: { value: 0 }, uR: { value: SP ? 30 : 42 } };
  {
    const N = SP ? 5200 : 12000, pos = new Float32Array(N * 3), rnds = new Float32Array(N);
    for (let i = 0; i < N; i++) { const r = Math.sqrt(rr(0.02, 1)) * seaU.uR.value, a = rr(0, TAU); pos[i * 3] = Math.sin(a) * r; pos[i * 3 + 1] = 0; pos[i * 3 + 2] = Math.cos(a) * r; rnds[i] = rnd(); }
    const g = G(new THREE.BufferGeometry()); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('aR', new THREE.BufferAttribute(rnds, 1));
    const m = M(new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: seaU,
      vertexShader: `uniform float uT,uAng,uOn,uR;attribute float aR;varying float vB;varying float vF;
        void main(){vec3 p=position;float r=length(p.xz);
          p.y=sin(p.x*.32+uT*.7)*.16+sin(p.z*.27-uT*.55+aR*2.)*.14+sin((p.x+p.z)*.9+uT*1.6)*.04-0.15;
          float a=atan(p.x,p.z);float d=abs(atan(sin(a-uAng),cos(a-uAng)));float d2=abs(atan(sin(a-uAng-3.14159),cos(a-uAng-3.14159)));
          float wid=mix(.34,.07,clamp(r/uR,0.,1.));float hit=max(exp(-pow(d/wid,2.)),exp(-pow(d2/wid,2.)))*smoothstep(1.2,4.,r);
          vB=.04+hit*uOn*(1.-r/uR*.55)*(.45+.55*aR)*.8;vF=1.-smoothstep(uR*.6,uR,r);
          vec4 mv=modelViewMatrix*vec4(p,1.);gl_PointSize=min(4.5,(1.+hit*uOn*1.1)*(70./-mv.z));gl_Position=projectionMatrix*mv;}`,
      fragmentShader: `uniform float uWarm;varying float vB;varying float vF;void main(){vec2 c=gl_PointCoord-.5;float d=length(c);if(d>.5)discard;
          vec3 col=mix(vec3(.62,.72,.92),vec3(1.,.93,.8),clamp(vB*2.,0.,1.));gl_FragColor=vec4(col*vB*vF*(1.-d*2.),1.);}`
    }));
    const sea = new THREE.Points(g, m); sea.frustumCulled = false; group.add(sea);
  }

  // ---------- 遠くの小さな灯（シグナル）：光が通ると一瞬強く光る ----------
  const sigs = [];
  for (let i = 0; i < (SP ? 7 : 11); i++) {
    const a = rr(0, TAU), r = rr(9, SP ? 22 : 30);
    const s = mkGlow(rr(0.5, 0.9), new THREE.Color(0xdfe8ff)); s.position.set(Math.sin(a) * r, 0.1, Math.cos(a) * r); group.add(s);
    sigs.push({ s, a, r, lit: 0, last: -9, ph: rr(0, TAU), home: s.position.clone(), base: s.scale.x });
  }

  // ---------- 光（塔を見せる弱い縁取り） ----------
  const rimA = new THREE.SpotLight(0x8792a6, 140, 44, 0.8, 0.8, 1.4); rimA.position.set(-10, 13, -12); rimA.target.position.set(0, 4, 0); group.add(rimA, rimA.target);
  const rimB = new THREE.SpotLight(0x5c6578, 60, 40, 0.8, 0.8, 1.4); rimB.position.set(12, 6, -6); rimB.target.position.set(0, 4, 0); group.add(rimB, rimB.target);
  const fill = new THREE.PointLight(0x39404c, 6, 28, 1.6); fill.position.set(0, 7, 13); group.add(fill);

  // ---------- 動き ----------
  const st = { p: 0, ex: 0, ang: exitAng + Math.PI * 0.6, spd: 0, lit: 0, aim: 0, evs: [] };
  const view = { lookY: 5, camHeight: 3 };
  let lastIgn = false, lastAim = false;
  function update(t, dt, p, ex = 0) {
    st.p = p; st.ex = ex;
    seaU.uT.value = t;
    linkU.uT.value = t; linkU.uA.value = sstep(0.12, 0.3, p);   // 着いた時は線が灯につながっている
    // 灯が点る（少し瞬いてから）
    const ign = sstep(0.14, 0.24, p);
    const flick = ign > 0 && ign < 1 ? (0.55 + 0.45 * Math.sin(t * 37) * Math.sin(t * 13.3)) : 1;
    st.lit = ign * flick;
    if (!lastIgn && p > 0.15) st.evs.push('ignite'); lastIgn = p > 0.15;
    // 回転：0.24〜0.78 は一定、0.78〜0.94 で線の向きへ減速して止まる
    // 着いている間は光が回り続ける。スクロールする（ex）と出口の向きへ回って止まる
    const run = sstep(0.2, 0.3, p) * (1 - sstep(0.0, 0.08, ex));
    const aim = sstep(0.0, 0.12, ex);
    if (aim <= 0.001) {
      st.ang += dt * 0.62 * run;
    } else {
      let d = exitAng - st.ang; d = Math.atan2(Math.sin(d), Math.cos(d));
      if (d < 0 && aim < 0.5) d += TAU;   // 逆回りしない
      st.ang += d * Math.min(1, dt * (0.7 + aim * 2.2));
    }
    if (!lastAim && ex > 0.22) st.evs.push('align'); lastAim = ex > 0.22;
    beamRig.rotation.y = st.ang;
    const warmK = sstep(0.1, 0.35, ex);
    // 出口を照らす：止まった光の帯が強く・長く伸び、奥の光まで届く
    const reach = sstep(0.15, 0.8, ex);
    beamU.uCol.value.copy(WARM).lerp(SIG, warmK * 0.3);
    beamU.uA.value = sstep(0.2, 0.3, p) * (1 + reach * 0.9);
    beamA.scale.set(1 + reach * 0.5, 1 + reach * 0.5, 1 + reach * 5);
    beamA.rotation.x = lerp(0.045, exitTilt, aim);
    beamB.visible = warmK < 0.98; beamB.scale.setScalar(1 - warmK * 0.9);
    beamB.material = beamM;
    lampCore.material.opacity = st.lit; lampCore.material.color.copy(WARM).lerp(SIG, warmK * 0.6);
    const flash = sstep(0.16, 0.26, ex) * (1 - sstep(0.3, 0.7, ex));   // 向きがそろった瞬間に一度強く光る
    lampHalo.material.opacity = st.lit * (0.38 + flash * 0.5) + warmK * 0.12; lampHalo.material.color.copy(lampCore.material.color);
    lampHalo.scale.setScalar(6.5 * (1 + flash * 1.6 + warmK * 0.25));
    lampL.intensity = st.lit * 18;
    glassM.opacity = 0.04 + st.lit * 0.22;
    seaU.uAng.value = st.ang; seaU.uOn.value = sstep(0.22, 0.32, p);
    // 遠くの灯
    sigs.forEach((g, i) => {
      let d = g.a - st.ang; d = Math.abs(Math.atan2(Math.sin(d), Math.cos(d)));
      const d2 = Math.abs(Math.PI - d);
      const hit = Math.max(Math.exp(-Math.pow(d / 0.1, 2)), beamB.visible ? Math.exp(-Math.pow(d2 / 0.1, 2)) : 0) * seaU.uOn.value;
      if (hit > 0.6 && t - g.last > 1.2) { g.last = t; st.evs.push('ping:' + i); }
      g.lit = Math.max(g.lit * Math.exp(-dt * 1.6), hit);
      g.s.material.opacity = (0.12 + 0.1 * Math.sin(t * 1.3 + g.ph)) + g.lit * 0.9;
      g.s.position.y = 0.1 + Math.sin(t * 0.8 + g.ph) * 0.08;
      // 締めくくり：散らばっていた灯が朱に変わり、光の向き（本線）に沿って一列にそろう＝シグナルが見つかる
      const f = 0;
      if (f > 0) {
        const d = 3 + (i + 1) * (SP ? 2.2 : 2.8);
        g.s.position.x = lerp(g.home.x, Math.sin(exitAng) * d, f); g.s.position.z = lerp(g.home.z, Math.cos(exitAng) * d, f);
        g.s.material.color.setRGB(0.87, 0.91, 1).lerp(SIG, f);
        g.s.material.opacity = lerp(g.s.material.opacity, 0.85 + 0.15 * Math.sin(t * 2.4 - i * 0.6), f);
        g.s.scale.setScalar(g.base * (1 + f * 0.6));
      } else { g.s.position.x = g.home.x; g.s.position.z = g.home.z; g.s.material.color.setRGB(0.87, 0.91, 1); g.s.scale.setScalar(g.base); }
    });
    // 朱の光が線へ伸びる
    const rg = sstep(0.18, 0.75, ex);   // 出口へ朱の光が伸びる
    rayU.uG.value = rg * 1.02; rayU.uA.value = 0;
    ray.rotation.y = -Math.PI / 2 + st.ang;
    // カメラ：灯が回る間は少し引いて上から海を見せ、最後は灯の高さへ
    const up = sstep(0.24, 0.5, p);
    view.lookY = 5 - up * 1.2 + sstep(0.05, 0.9, ex) * 6;   // 照らす時は視線を上げて出口を画面に入れる
    view.camHeight = 3 + up * 3.2;
    return view;
  }
  function setCamera() { /* 互換のため */ }

  // ---------- 音（WebAudio だけ）：波・点灯・回転のうなり・灯の音・最後の和音 ----------
  const au = { built: false };
  const mtof = (m) => 440 * Math.pow(2, (m - 69) / 12);
  function env(g, t, a, pk, d) { g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(pk, t + a); g.gain.exponentialRampToValueAtTime(0.0001, t + a + d); }
  function tone(t, f, type, pk, a, d, to) { const { ctx } = au; const x = ctx.createOscillator(); x.type = type; x.frequency.value = f; const g = ctx.createGain(); x.connect(g); g.connect(to || au.master); env(g, t, a, pk, d); x.start(t); x.stop(t + a + d + 0.05); }
  function buildAudio(o) {
    const { ctx } = o; au.ctx = ctx; au.o = o;
    au.master = ctx.createGain(); au.master.gain.value = 0; au.master.connect(o.sfx);
    const sv = ctx.createGain(); sv.gain.value = 0.6; au.master.connect(sv); sv.connect(o.verb);
    // 波：低いノイズが寄せては返す
    { const s = ctx.createBufferSource(); s.buffer = o.nbuf; s.loop = true; const f = ctx.createBiquadFilter(); f.type = 'lowpass'; f.frequency.value = 420; f.Q.value = 0.6; const g = ctx.createGain(); g.gain.value = 0; s.connect(f); f.connect(g); g.connect(au.master); s.start(); au.wave = { g, f }; }
    // 回転のうなり（光が回っている間だけ）
    { const x = ctx.createOscillator(); x.type = 'sine'; x.frequency.value = 55; const g = ctx.createGain(); g.gain.value = 0; x.connect(g); g.connect(au.master); x.start(); au.hum = { x, g }; }
    // 最後の和音
    au.chord = [62, 69, 74, 78].map((m) => { const x = ctx.createOscillator(); x.type = 'triangle'; x.frequency.value = mtof(m); const g = ctx.createGain(); g.gain.value = 0; x.connect(g); g.connect(au.master); x.start(); return { x, g }; });
    au.built = true;
  }
  const PING = [81, 83, 86, 88, 90, 93];
  function audio(out, level = 1) {
    if (!out) { if (au.built) au.master.gain.setTargetAtTime(0, au.ctx.currentTime, 0.1); st.evs.length = 0; return; }
    if (!au.built) buildAudio(out);
    const t = au.ctx.currentTime, p = st.p;
    au.master.gain.setTargetAtTime(level, t, 0.2);
    const sw = 0.5 + 0.5 * Math.sin(t * 0.55) * Math.sin(t * 0.23 + 1);
    au.wave.g.gain.setTargetAtTime(0.05 + 0.07 * sw, t, 0.4); au.wave.f.frequency.setTargetAtTime(300 + 420 * sw, t, 0.4);
    const run = sstep(0.24, 0.32, p) * (1 - sstep(0.0, 0.1, st.ex));
    au.hum.g.gain.setTargetAtTime(0.025 * run, t, 0.4); au.hum.x.frequency.setTargetAtTime(55 + Math.sin(st.ang) * 3, t, 0.2);
    st.evs.forEach((e) => {
      if (e === 'ignite') { tone(t, mtof(57), 'sine', 0.06, 0.4, 2.6); tone(t + 0.05, mtof(69), 'sine', 0.035, 0.6, 3); tone(t + 0.12, mtof(76), 'sine', 0.02, 0.8, 3.2); }
      else if (e === 'align') { /* 和音は下で上げる */ }
      else if (e.startsWith('ping:')) { const i = +e.slice(5); tone(t, mtof(PING[i % PING.length]), 'sine', 0.035, 0.005, 1.8); tone(t, mtof(PING[i % PING.length] + 12), 'sine', 0.008, 0.005, 0.9); }
    });
    st.evs.length = 0;
    const k = sstep(0.15, 0.4, st.ex);
    au.chord.forEach((v, i) => v.g.gain.setTargetAtTime(0.02 * k * (i === 0 ? 1.3 : 1), t, 0.8));
  }
  function dispose() {
    scene.remove(group); geos.forEach((g) => g.dispose()); mats.forEach((m) => m.dispose()); glowTex.dispose(); if (envTex) envTex.dispose();
    if (au.built) { au.master.gain.setTargetAtTime(0, au.ctx.currentTime, 0.05); setTimeout(() => { try { au.hum.x.stop(); au.chord.forEach((v) => v.x.stop()); au.master.disconnect(); } catch (e) { /* 止まっている */ } }, 300); }
  }
  update(0, 0, 0);
  return { group, update, audio, dispose, setCamera, lineU, size: { radius: 3.4, height: LAMP_Y + 1.1 } };
}
