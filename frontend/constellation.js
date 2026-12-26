/* The constellation: the archive graph (GET /api/graph.json) in three dimensions.
   Data mapping follows the webgl-state-machine-architect skill: weight sets size and mass, directionality sets the
   particles that flow along edges, and threat_level above 7 (from the esoteric-truth-decoder skill) adds a red aura
   and a tremor. Optional sound: a 432 Hz drone whose level drives the glow, plus a low binaural beat when any node
   has a threat level above 7. Sound is off until you switch it on. */
(function (root) {
  const DARK = {
    documented: "#57B69C", established: "#57B69C", plausible_contested: "#ADC56F", speculative: "#E3BD56",
    unsupported: "#D98C52", contradicted: "#E2633F", fabricated_provenance: "#B5584A", untestable: "#A9AFC6", ungraded: "#7F86A3",
  };
  const GOLD = "#D9B45A", GOLD_BRIGHT = "#EBCB7C", INK = "#EEE6D2", THREAT = "#FF3B30";
  let THREE = null;
  let live = null, seq = 0;

  const mulberry = (seed) => () => { seed |= 0; seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };

  async function loadThree() {
    if (!THREE) THREE = await import(root.TD_THREE_URL || "./vendor/three/three.module.min.js");
    return THREE;
  }

  /* ---------- layout: a small 3D force simulation, seeded so the shape is stable ---------- */
  function layout(nodes, edges) {
    const rnd = mulberry(7);
    const n = nodes.length, idx = new Map(nodes.map((d, i) => [d.id, i]));
    const P = nodes.map(() => { const u = rnd() * 2 - 1, th = rnd() * Math.PI * 2, r = 60 * Math.cbrt(rnd());
      return [r * Math.sqrt(1 - u * u) * Math.cos(th), r * Math.sqrt(1 - u * u) * Math.sin(th), r * u]; });
    const V = nodes.map(() => [0, 0, 0]);
    const M = nodes.map((d) => 0.6 + d.weight * 0.25);
    const links = edges.map((e) => [idx.get(e.source), idx.get(e.target), e]).filter(([a, b]) => a != null && b != null);
    for (let it = 0; it < 320; it++) {
      const F = nodes.map(() => [0, 0, 0]);
      const cool = 1 - it / 360;
      for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
        const dx = P[i][0] - P[j][0], dy = P[i][1] - P[j][1], dz = P[i][2] - P[j][2];
        const d2 = Math.max(dx * dx + dy * dy + dz * dz, 4), d = Math.sqrt(d2);
        const f = (900 * Math.sqrt(M[i] * M[j])) / d2;
        F[i][0] += (f * dx) / d; F[i][1] += (f * dy) / d; F[i][2] += (f * dz) / d;
        F[j][0] -= (f * dx) / d; F[j][1] -= (f * dy) / d; F[j][2] -= (f * dz) / d;
      }
      for (const [a, b, e] of links) {
        const dx = P[b][0] - P[a][0], dy = P[b][1] - P[a][1], dz = P[b][2] - P[a][2];
        const d = Math.max(Math.hypot(dx, dy, dz), 0.1);
        const rest = e.rel === "DECODED_AS" ? 26 : e.kind === "symbol" ? 12 : 18 + (nodes[a].weight + nodes[b].weight) * 0.8;
        const f = 0.06 * (d - rest) * (0.5 + e.weight / 10);
        F[a][0] += (f * dx) / d; F[a][1] += (f * dy) / d; F[a][2] += (f * dz) / d;
        F[b][0] -= (f * dx) / d; F[b][1] -= (f * dy) / d; F[b][2] -= (f * dz) / d;
      }
      for (let i = 0; i < n; i++) {
        for (let k = 0; k < 3; k++) {
          F[i][k] -= 0.02 * P[i][k] * M[i];
          V[i][k] = (V[i][k] + F[i][k] / M[i]) * 0.82;
          P[i][k] += Math.max(-6, Math.min(6, V[i][k])) * cool;
        }
      }
    }
    return P;
  }

  /* ---------- textures drawn on canvas ---------- */
  function texture(kind) {
    const c = document.createElement("canvas");
    c.width = c.height = 128;
    const g = c.getContext("2d"), m = 64;
    const glow = g.createRadialGradient(m, m, 0, m, m, m);
    if (kind === "aura") {
      glow.addColorStop(0, "rgba(255,255,255,0.0)"); glow.addColorStop(0.35, "rgba(255,255,255,0.55)"); glow.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = glow; g.fillRect(0, 0, 128, 128);
    } else {
      glow.addColorStop(0, "rgba(255,255,255,0.9)"); glow.addColorStop(0.18, "rgba(255,255,255,0.55)"); glow.addColorStop(0.45, "rgba(255,255,255,0.12)"); glow.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = glow; g.fillRect(0, 0, 128, 128);
      g.fillStyle = "#fff"; g.strokeStyle = "#fff";
      if (kind === "disc") { g.beginPath(); g.arc(m, m, 20, 0, Math.PI * 2); g.fill(); }
      if (kind === "ring") { g.lineWidth = 7; g.beginPath(); g.arc(m, m, 19, 0, Math.PI * 2); g.stroke(); }
      if (kind === "diamond") { g.beginPath(); g.moveTo(m, m - 26); g.lineTo(m + 20, m); g.lineTo(m, m + 26); g.lineTo(m - 20, m); g.closePath(); g.fill(); }
      if (kind === "star") {
        g.beginPath();
        for (let i = 0; i < 8; i++) { const r = i % 2 ? 7 : 24, a = (i * Math.PI) / 4 - Math.PI / 2; g.lineTo(m + r * Math.cos(a), m + r * Math.sin(a)); }
        g.closePath(); g.fill();
      }
      if (kind === "dot") { g.beginPath(); g.arc(m, m, 10, 0, Math.PI * 2); g.fill(); }
    }
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    return t;
  }

  /* ---------- sound ---------- */
  function startSound(hasThreat) {
    const Ctx = root.AudioContext || root.webkitAudioContext;
    if (!Ctx) return null;
    const ctx = new Ctx();
    const master = ctx.createGain(); master.gain.value = 0.0;
    const analyser = ctx.createAnalyser(); analyser.fftSize = 256;
    master.connect(analyser); analyser.connect(ctx.destination);
    const drone = ctx.createOscillator(); drone.type = "sine"; drone.frequency.value = 432;
    const swell = ctx.createGain(); swell.gain.value = 0.5;
    const lfo = ctx.createOscillator(); lfo.frequency.value = 0.18;
    const lfoDepth = ctx.createGain(); lfoDepth.gain.value = 0.45;
    lfo.connect(lfoDepth); lfoDepth.connect(swell.gain);
    drone.connect(swell); swell.connect(master);
    const nodes = [drone, lfo];
    if (hasThreat) {  // a slow 3 Hz binaural beat, low and quiet
      const merger = ctx.createChannelMerger(2), bg = ctx.createGain(); bg.gain.value = 0.6;
      [[108, 0], [111, 1]].forEach(([f, ch]) => { const o = ctx.createOscillator(); o.frequency.value = f; o.connect(merger, 0, ch); nodes.push(o); });
      merger.connect(bg); bg.connect(master);
    }
    nodes.forEach((o) => o.start());
    master.gain.linearRampToValueAtTime(0.05, ctx.currentTime + 1.5);
    const buf = new Uint8Array(analyser.fftSize);
    return {
      level() { analyser.getByteTimeDomainData(buf); let s = 0; for (const v of buf) s += ((v - 128) / 128) ** 2; return Math.sqrt(s / buf.length) / 0.05; },
      stop() { try { master.gain.linearRampToValueAtTime(0, ctx.currentTime + 0.3); setTimeout(() => ctx.close(), 400); } catch (_) { ctx.close(); } },
    };
  }

  /* ---------- the scene ---------- */
  async function mount(el, graph, opts = {}) {
    destroy();
    const mine = seq;
    await loadThree();
    if (mine !== seq || !el.isConnected) return null;  // you left, or drew it again, while it loaded
    const probe = document.createElement("canvas");
    if (!(probe.getContext("webgl2") || probe.getContext("webgl"))) throw new Error("This browser can't draw WebGL graphics.");
    const show = opts.show || { claim: true, anomaly: true, symbol: true };
    const nodes = graph.nodes.filter((d) => show[d.kind] !== false && d.kind !== "source");
    const ids = new Set(nodes.map((d) => d.id));
    const edges = graph.edges.filter((e) => ids.has(e.source) && ids.has(e.target));
    edges.forEach((e) => { e.kind = nodes.find((d) => d.id === e.source)?.kind; });
    const P = layout(nodes, edges);
    const idx = new Map(nodes.map((d, i) => [d.id, i]));

    const w = el.clientWidth, h = el.clientHeight;
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(root.devicePixelRatio || 1, 2));
    renderer.setSize(w, h);
    el.appendChild(renderer.domElement);
    renderer.domElement.setAttribute("aria-hidden", "true");
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(50, w / h, 1, 4000);
    const radius = Math.max(60, ...P.map((p) => Math.hypot(...p))) + 20;
    let dist = radius * 1.85;
    camera.position.set(0, 0, dist);
    const world = new THREE.Group();
    scene.add(world);

    const tex = { disc: texture("disc"), ring: texture("ring"), diamond: texture("diamond"), star: texture("star"), aura: texture("aura"), dot: texture("dot") };

    // A faint shell of background stars.
    const rnd = mulberry(11), bgPos = [];
    for (let i = 0; i < 700; i++) { const u = rnd() * 2 - 1, t = rnd() * Math.PI * 2, r = radius * 6;
      bgPos.push(r * Math.sqrt(1 - u * u) * Math.cos(t), r * Math.sqrt(1 - u * u) * Math.sin(t), r * u); }
    const bgGeo = new THREE.BufferGeometry(); bgGeo.setAttribute("position", new THREE.Float32BufferAttribute(bgPos, 3));
    const bg = new THREE.Points(bgGeo, new THREE.PointsMaterial({ color: INK, size: 2.2, sizeAttenuation: false, transparent: true, opacity: 0.35, depthWrite: false }));
    scene.add(bg);

    const sprites = [], auras = [];
    nodes.forEach((d, i) => {
      const color = d.kind === "anomaly" ? GOLD_BRIGHT : d.kind === "symbol" ? "#C9D2F0" : DARK[d.grade || "ungraded"];
      const map = d.kind === "anomaly" ? tex.diamond : d.kind === "symbol" ? tex.star : d.stance === "orthodox" ? tex.ring : tex.disc;
      const s = new THREE.Sprite(new THREE.SpriteMaterial({ map, color, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
      const size = (d.kind === "symbol" ? 7 : 10) + d.weight * 2.1;
      s.scale.set(size, size, 1);
      s.position.set(...P[i]);
      s.userData = { node: d, base: size, home: P[i].slice() };
      world.add(s);
      sprites.push(s);
      if ((d.threat_level ?? 0) > 7) {
        const a = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex.aura, color: THREAT, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.8 }));
        a.position.copy(s.position);
        a.userData = { base: size * 2.6, owner: s };
        world.add(a);
        auras.push(a);
      }
    });

    // Edges: gold for dependencies, silver dashes for rival accounts, teal for anomalies, pale for decoded symbols.
    const groups = { DEPENDS_ON: [], RIVAL_OF: [], BEARS_ON: [], other: [] };
    edges.forEach((e) => { (groups[e.rel] || groups.other).push(e); });
    const lineMat = {
      DEPENDS_ON: new THREE.LineBasicMaterial({ color: GOLD, transparent: true, opacity: 0.55 }),
      RIVAL_OF: new THREE.LineDashedMaterial({ color: "#C9D2F0", dashSize: 2.5, gapSize: 2.5, transparent: true, opacity: 0.6 }),
      BEARS_ON: new THREE.LineBasicMaterial({ color: "#57B69C", transparent: true, opacity: 0.35 }),
      other: new THREE.LineBasicMaterial({ color: "#C9D2F0", transparent: true, opacity: 0.25 }),
    };
    Object.entries(groups).forEach(([rel, list]) => {
      if (!list.length) return;
      const pos = [];
      list.forEach((e) => { pos.push(...P[idx.get(e.source)], ...P[idx.get(e.target)]); });
      const geo = new THREE.BufferGeometry(); geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
      const lines = new THREE.LineSegments(geo, lineMat[rel]);
      if (rel === "RIVAL_OF") lines.computeLineDistances();
      world.add(lines);
    });

    // Particles flow along directed edges.
    const flows = [];
    edges.forEach((e, k) => {
      const dir = e.directionality;
      if (dir === "forward" || dir === "both") flows.push([e, 1, (k * 0.37) % 1]);
      if (dir === "backward" || dir === "both") flows.push([e, -1, (k * 0.61) % 1]);
    });
    const flowGeo = new THREE.BufferGeometry();
    const flowPos = new Float32Array(flows.length * 3);
    flowGeo.setAttribute("position", new THREE.BufferAttribute(flowPos, 3));
    const flowPts = new THREE.Points(flowGeo, new THREE.PointsMaterial({ color: GOLD_BRIGHT, size: 4.5, map: tex.dot, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
    world.add(flowPts);

    /* interaction */
    const ray = new THREE.Raycaster();
    const ptr = new THREE.Vector2();
    let yaw = 0.4, pitch = 0.15, dragging = null, moved = 0, hovered = null, auto = !opts.reduced, pinch = null;
    const pointers = new Map();
    const canvas = renderer.domElement;
    const pick = (ev) => {
      const r = canvas.getBoundingClientRect();
      ptr.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
      ray.setFromCamera(ptr, camera);
      const hit = ray.intersectObjects(sprites, false)[0];
      return hit ? hit.object : null;
    };
    const onDown = (ev) => { pointers.set(ev.pointerId, [ev.clientX, ev.clientY]); canvas.setPointerCapture(ev.pointerId);
      if (pointers.size === 2) { const [a, b] = [...pointers.values()]; pinch = [Math.hypot(a[0] - b[0], a[1] - b[1]), dist]; }
      dragging = [ev.clientX, ev.clientY]; moved = 0; auto = false; };
    const onMove = (ev) => {
      if (pointers.has(ev.pointerId)) pointers.set(ev.pointerId, [ev.clientX, ev.clientY]);
      if (pinch && pointers.size === 2) { const [a, b] = [...pointers.values()]; dist = Math.min(radius * 6, Math.max(radius * 0.6, pinch[1] * pinch[0] / Math.max(10, Math.hypot(a[0] - b[0], a[1] - b[1])))); return; }
      if (dragging) {
        const dx = ev.clientX - dragging[0], dy = ev.clientY - dragging[1];
        moved += Math.abs(dx) + Math.abs(dy);
        yaw += dx * 0.006; pitch = Math.max(-1.3, Math.min(1.3, pitch + dy * 0.006));
        dragging = [ev.clientX, ev.clientY];
      }
      const s = pick(ev);
      if (s !== hovered) { hovered = s; canvas.style.cursor = s ? "pointer" : "grab"; }
      opts.onHover?.(s ? s.userData.node : null, ev.clientX, ev.clientY);
    };
    const onUp = (ev) => {
      pointers.delete(ev.pointerId);
      if (pointers.size < 2) pinch = null;
      if (dragging && moved < 6) { const s = pick(ev); if (s) opts.onSelect?.(s.userData.node); }
      dragging = null;
    };
    const onWheel = (ev) => { ev.preventDefault(); dist = Math.min(radius * 6, Math.max(radius * 0.6, dist * (1 + Math.sign(ev.deltaY) * 0.1))); };
    const onLeave = () => { opts.onHover?.(null); };
    canvas.addEventListener("pointerdown", onDown);
    canvas.addEventListener("pointermove", onMove);
    canvas.addEventListener("pointerup", onUp);
    canvas.addEventListener("pointercancel", (ev) => { pointers.delete(ev.pointerId); if (pointers.size < 2) pinch = null; dragging = null; });
    canvas.addEventListener("pointerleave", onLeave);
    canvas.addEventListener("wheel", onWheel, { passive: false });
    canvas.style.cursor = "grab";
    canvas.style.touchAction = "pan-y";

    if (opts.focus && idx.has(opts.focus)) {
      const p = P[idx.get(opts.focus)];
      yaw = -Math.atan2(p[0], p[2]); pitch = Math.atan2(p[1], Math.hypot(p[0], p[2])) * 0.8; dist = radius * 1.6;
      sprites[idx.get(opts.focus)].userData.focus = true;
    }

    const ro = new ResizeObserver(() => {
      const W = el.clientWidth, H = el.clientHeight;
      if (!W || !H) return;
      renderer.setSize(W, H); camera.aspect = W / H; camera.updateProjectionMatrix();
    });
    ro.observe(el);

    const state = { sound: null, paused: !!opts.reduced, raf: 0 };
    const clock = new THREE.Clock();
    const frame = () => {
      state.raf = requestAnimationFrame(frame);
      const t = clock.getElapsedTime();
      if (!state.paused && auto) yaw += 0.0012;
      world.rotation.set(pitch, yaw, 0);
      camera.position.set(0, 0, camera.position.z + (dist - camera.position.z) * 0.12);
      camera.lookAt(0, 0, 0);
      const level = state.sound ? Math.min(1.5, state.sound.level()) : state.paused ? 0.5 : 0.5 + 0.5 * Math.sin(t * 1.1);
      for (const s of sprites) {
        const d = s.userData;
        const k = d.focus ? 1.5 + 0.15 * Math.sin(t * 3) : s === hovered ? 1.35 : 1;
        s.scale.setScalar(d.base * k * (1 + 0.06 * level));
        if ((d.node.threat_level ?? 0) > 7 && !state.paused) {  // a tremor for high threat levels
          s.position.set(d.home[0] + (Math.random() - 0.5) * 0.8, d.home[1] + (Math.random() - 0.5) * 0.8, d.home[2] + (Math.random() - 0.5) * 0.8);
        }
      }
      for (const a of auras) {
        a.position.copy(a.userData.owner.position);
        a.scale.setScalar(a.userData.base * (1 + (state.paused ? 0 : 0.25 * Math.sin(t * 4))) * (1 + 0.2 * level));
      }
      if (!state.paused) {
        flows.forEach(([e, dir, off], i) => {
          const a = P[idx.get(e.source)], b = P[idx.get(e.target)];
          let u = (t * 0.22 * (0.6 + e.weight / 10) + off) % 1;
          if (dir < 0) u = 1 - u;
          flowPos[i * 3] = a[0] + (b[0] - a[0]) * u; flowPos[i * 3 + 1] = a[1] + (b[1] - a[1]) * u; flowPos[i * 3 + 2] = a[2] + (b[2] - a[2]) * u;
        });
        flowGeo.attributes.position.needsUpdate = true;
      }
      bg.rotation.y = yaw * 0.3;
      renderer.render(scene, camera);
    };
    frame();

    live = {
      turn(d) { yaw += d; auto = false; },
      zoom(k) { dist = Math.min(radius * 6, Math.max(radius * 0.6, dist * k)); },
      setPaused(p) { state.paused = p; if (p) auto = false; },
      setSound(on) {
        if (on && !state.sound) state.sound = startSound(nodes.some((d) => (d.threat_level ?? 0) > 7));
        if (!on && state.sound) { state.sound.stop(); state.sound = null; }
        return !!state.sound;
      },
      destroy() {
        cancelAnimationFrame(state.raf);
        state.sound?.stop();
        ro.disconnect();
        renderer.dispose();
        scene.traverse((o) => { o.geometry?.dispose?.(); o.material?.dispose?.(); });
        Object.values(tex).forEach((t) => t.dispose());
        canvas.remove();
      },
    };
    return live;
  }

  function destroy() {
    seq++;
    if (live) { try { live.destroy(); } catch (_) { /* already gone */ } live = null; }
  }

  root.TDConstellation = { mount, destroy, layout };
})(typeof window !== "undefined" ? window : globalThis);
