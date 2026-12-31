// Tinderblox Mini App: full 3D campfire in a small hand-written
// WebGL renderer (no library, solid colours).  Placement is
// drag-the-ghost on the horizontal plane; drag elsewhere orbits.
// The physics is simulated on the server at placement time and the
// keyframes in board.replays are played back identically on every
// screen (placer, opponents, spectators, TV).  Poll re-renders
// never replay an old id.  The canvas/context persist across
// renders; only the scene state is swapped.
(() => {
  const $ = id => document.getElementById(id);
  const panel = $('tinderblox');
  const tg = tgInit();
  const query = new URLSearchParams(location.search);
  const route = query.get('app') || tg.start || '';
  if (!route.startsWith('tinderblox')) return;
  panel.classList.remove('hidden');
  $('synced').classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  guideKey = 'tinderblox';
  $('rulebookBtn').title = 'Open Tinderblox rules';

  const TIB_HOW_TO_PLAY_URL = 'https://geekmom.com/2020/02/tinderblox/';
  const TIB_RULEBOOK_URL =
    'https://github.com/albertoxamin/boardgamebot/blob/main/assets/tinderblox/rulebook.pdf';
  const SIZES = {log: [2.4, 0.42, 0.42], red: [0.55, 0.55, 0.55],
                 yellow: [0.55, 0.55, 0.55]};
  const COLORS = {log: [0.50, 0.31, 0.16], red: [0.86, 0.17, 0.10],
                  yellow: [0.97, 0.69, 0.09]};
  const retry = {};
  let chat = route.slice('tinderblox'.length) || query.get('chat_id') ||
    tg.start.replace(/^tinderblox/, '');
  let board = null, timer = null, pending = false, generation = 0;
  let seenReplayId = null;      // null until first board (no stale replay)
  let replaying = false;
  let ghost = {x: 0, z: 0, yaw: 0, cardKey: ''};
  let scene = {board: null, bodies: [], ghostOn: false};

  function tibChatId() { return chat; }
  function tibApi(path, opts) { return window.apiJson(path, opts); }
  const auth = 'init_data=' + encodeURIComponent(tg.init);
  const getBoard = () => tibApi('/api/tinderblox/game?chat_id=' +
    encodeURIComponent(tibChatId()) + '&' + auth);
  const post = (path, body) => tibApi(path, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({...body, chat_id: chat, init_data: tg.init}),
  });

  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const rad = deg => deg * Math.PI / 180;
  const lerp = (a, b, f) => a + (b - a) * f;

  // ---- quaternion / matrix maths (x east, y up, z south) --------
  // Quaternions are [w, x, y, z]; matrices column-major for WebGL.
  function tibQMul(a, b) {
    return [a[0] * b[0] - a[1] * b[1] - a[2] * b[2] - a[3] * b[3],
            a[0] * b[1] + a[1] * b[0] + a[2] * b[3] - a[3] * b[2],
            a[0] * b[2] - a[1] * b[3] + a[2] * b[0] + a[3] * b[1],
            a[0] * b[3] + a[1] * b[2] - a[2] * b[1] + a[3] * b[0]];
  }
  const tibQYaw = deg => [Math.cos(rad(deg) / 2), 0,
                          Math.sin(rad(deg) / 2), 0];
  // Card piece orientation: q = qYaw(Y) * qPitch(Z) * qRoll(X).
  function tibQPiece(p) {
    const pitch = [Math.cos(rad(p.pitch || 0) / 2), 0, 0,
                   Math.sin(rad(p.pitch || 0) / 2)];
    const roll = [Math.cos(rad(p.roll || 0) / 2),
                  Math.sin(rad(p.roll || 0) / 2), 0, 0];
    return tibQMul(tibQYaw(p.yaw || 0), tibQMul(pitch, roll));
  }
  function tibQSlerp(a, b, f) {
    let dot = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3];
    let bb = b;
    if (dot < 0) { dot = -dot; bb = b.map(v => -v); }
    let q;
    if (dot > 0.9995) {
      q = a.map((v, i) => v + (bb[i] - v) * f);
    } else {
      const th = Math.acos(clamp(dot, -1, 1)), s = Math.sin(th);
      const wa = Math.sin((1 - f) * th) / s, wb = Math.sin(f * th) / s;
      q = a.map((v, i) => v * wa + bb[i] * wb);
    }
    const n = Math.hypot(...q) || 1;
    return q.map(v => v / n);
  }
  function tibRot(q) {   // rotation matrix rows r00..r22
    const [w, x, y, z] = q;
    return [1 - 2 * (y * y + z * z), 2 * (x * y - w * z),
            2 * (x * z + w * y),
            2 * (x * y + w * z), 1 - 2 * (x * x + z * z),
            2 * (y * z - w * x),
            2 * (x * z - w * y), 2 * (y * z + w * x),
            1 - 2 * (x * x + y * y)];
  }
  function tibModel(pos, quat, size) {
    const r = tibRot(quat), [sx, sy, sz] = size;
    return new Float32Array([
      r[0] * sx, r[3] * sx, r[6] * sx, 0,
      r[1] * sy, r[4] * sy, r[7] * sy, 0,
      r[2] * sz, r[5] * sz, r[8] * sz, 0,
      pos[0], pos[1], pos[2], 1]);
  }
  function tibNormalMat(quat) {
    const r = tibRot(quat);
    return new Float32Array([r[0], r[3], r[6], r[1], r[4], r[7],
                             r[2], r[5], r[8]]);
  }
  function tibMul(a, b) {   // a * b, column-major
    const o = new Float32Array(16);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
      o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] +
        a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
    }
    return o;
  }
  function tibPersp(fov, aspect, near, far) {
    const f = 1 / Math.tan(fov / 2), o = new Float32Array(16);
    o[0] = f / aspect; o[5] = f;
    o[10] = (far + near) / (near - far); o[11] = -1;
    o[14] = 2 * far * near / (near - far);
    return o;
  }
  const tibSub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const tibCross = (a, b) => [a[1] * b[2] - a[2] * b[1],
                              a[2] * b[0] - a[0] * b[2],
                              a[0] * b[1] - a[1] * b[0]];
  const tibNorm = a => {
    const n = Math.hypot(...a) || 1;
    return a.map(v => v / n);
  };
  function tibLookAt(eye, target) {
    const fwd = tibNorm(tibSub(target, eye));
    const right = tibNorm(tibCross(fwd, [0, 1, 0]));
    const up = tibCross(right, fwd);
    return new Float32Array([
      right[0], up[0], -fwd[0], 0,
      right[1], up[1], -fwd[1], 0,
      right[2], up[2], -fwd[2], 0,
      -(right[0] * eye[0] + right[1] * eye[1] + right[2] * eye[2]),
      -(up[0] * eye[0] + up[1] * eye[1] + up[2] * eye[2]),
      fwd[0] * eye[0] + fwd[1] * eye[1] + fwd[2] * eye[2], 1]);
  }
  // Half-extent of a rotated box along world axis `row` (0=x,1=y,2=z).
  function tibExtent(body, row) {
    const r = tibRot(body.quat), s = body.size;
    return (Math.abs(r[row * 3]) * s[0] +
            Math.abs(r[row * 3 + 1]) * s[1] +
            Math.abs(r[row * 3 + 2]) * s[2]) / 2;
  }
  function tibTowerTop(bodies) {
    let top = 0;
    bodies.forEach(b => {
      top = Math.max(top, b.pos[1] + tibExtent(b, 1));
    });
    return top;
  }
  function tibNormBody(b) {
    return {id: b.id, kind: b.kind, pos: b.pos.slice(),
            quat: (b.quat || [1, 0, 0, 0]).slice(),
            size: (b.size || SIZES[b.kind] || [0.55, 0.55, 0.55]).slice(),
            base: !!b.base, alpha: b.alpha === undefined ? 1 : b.alpha};
  }
  function tibDrop(b) {
    return b.drop || {y: tibTowerTop(scene.bodies) + 1.1,
                      x_range: [-2.8, 2.8], z_range: [-2.8, 2.8],
                      yaw_range: [-90, 90], card_half: 3.2, table_y: -0.4};
  }
  // Ghost arrangement as render bodies at the drop height.
  function tibGhostBodies(b, wobbleT) {
    const drop = tibDrop(b), c = Math.cos(rad(ghost.yaw));
    const s = Math.sin(rad(ghost.yaw));
    let jx = 0, jz = 0;
    if (b.card && b.card.switch && wobbleT !== undefined) {
      jx = Math.sin(wobbleT * 17) * 0.035;
      jz = Math.cos(wobbleT * 13) * 0.025;
    }
    return b.card.pieces.map(p => {
      const dx = p.dx || 0, dy = p.dy || 0, dz = p.dz || 0;
      return {kind: p.kind, base: false, alpha: 0.55,
              size: (SIZES[p.kind] || [0.55, 0.55, 0.55]).slice(),
              pos: [ghost.x + jx + dx * c + dz * s, drop.y + dy,
                    ghost.z + jz - dx * s + dz * c],
              quat: tibQMul(tibQYaw(ghost.yaw), tibQPiece(p))};
    });
  }

  // ---- WebGL renderer (solid colours, one shader) ----------------
  const TIB_FOV = 45;
  const cam = {az: 0.65, el: 0.52, zoom: 1, targetY: 0.7, dist: 11,
               init: false};
  const CAM_HOME = {az: 0.65, el: 0.52, zoom: 1};
  const TOP_VIEW = Math.PI / 2 - 0.001; // Keep the look-at basis nonzero.
  let canvas = null, hintEl = null, fallbackEl = null;
  let gl = null, glProg = null, glUni = {}, glBox = null, glDisc = null;
  let glFailed = false, loopStarted = false;
  let viewProj = null, eyePos = [0, 5, 10], ghostScreen = null;

  const VERT = `
    attribute vec3 aPos; attribute vec3 aNormal;
    uniform mat4 uMVP; uniform mat4 uModel; uniform mat3 uNormalMat;
    varying vec3 vLocal; varying vec3 vNormal; varying vec3 vWorld;
    void main() {
      vLocal = aPos;
      vNormal = normalize(uNormalMat * aNormal);
      vec4 world = uModel * vec4(aPos, 1.0);
      vWorld = world.xyz;
      gl_Position = uMVP * vec4(aPos, 1.0);
    }`;
  const FRAG = `
    precision mediump float;
    uniform vec3 uColor; uniform float uAlpha; uniform float uKind;
    uniform float uGhost;
    uniform float uTime;
    varying vec3 vLocal; varying vec3 vNormal; varying vec3 vWorld;
    void main() {
      vec3 base = uColor;
      float emissive = 0.0;
      if (uKind > 0.5 && uKind < 1.5) {
        // Log: lighter solid end caps.
        if (abs(vLocal.x) > 0.49) base = vec3(0.86, 0.67, 0.43);
      } else if (uKind > 1.5 && uKind < 2.5) {
        // Fire cube: warm emissive, brighter towards the top.
        emissive = 0.34 + 0.22 * (vLocal.y + 0.5) +
          0.05 * sin(uTime * 7.0 + vWorld.x * 5.0 + vWorld.z * 4.0);
      } else if (uKind > 2.5 && uKind < 3.5) {
        // Campfire card top: charred centre disc on solid sand.
        if (vNormal.y > 0.9) {
          float r = length(vLocal.xz) * 6.4;
          base = mix(vec3(0.24, 0.15, 0.09), base,
                     smoothstep(0.85, 1.35, r));
        }
      } else if (uKind > 4.5) {
        emissive = 1.0;   // glow / guide: unlit
      }
      if (uGhost > 0.5) {
        base = mix(base, vec3(1.0, 0.96, 0.88), 0.38);
        emissive += 0.22;
      }
      vec3 n = normalize(vNormal);
      vec3 lightDir = normalize(vec3(-0.45, 0.85, 0.55));
      float diffuse = max(dot(n, lightDir), 0.0);
      // Warm bounce from the campfire centre.
      vec3 toFire = vec3(0.0, 0.7, 0.0) - vWorld;
      float fire = clamp(1.5 / (1.0 + dot(toFire, toFire)), 0.0, 0.45) *
        max(dot(n, normalize(toFire)), 0.0);
      vec3 col = base * (0.42 + 0.72 * diffuse) +
        vec3(1.0, 0.45, 0.12) * fire * base +
        base * emissive;
      gl_FragColor = vec4(clamp(col, 0.0, 1.0), uAlpha);
    }`;
  // kind: 0 solid, 1 log, 2 fire cube, 3 card, 4 shadow, 5 unlit

  function tibBoxGeometry() {
    // Unit box centred on origin: 24 verts (pos+normal), 36 indices.
    const faces = [
      [[0.5, 0, 0], [1, 0, 0]], [[-0.5, 0, 0], [-1, 0, 0]],
      [[0, 0.5, 0], [0, 1, 0]], [[0, -0.5, 0], [0, -1, 0]],
      [[0, 0, 0.5], [0, 0, 1]], [[0, 0, -0.5], [0, 0, -1]]];
    const verts = [], idx = [];
    faces.forEach(([centre, n], fi) => {
      const axis = n.findIndex(v => v !== 0);
      const others = [0, 1, 2].filter(a => a !== axis);
      [[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]]
        .forEach(([u, v]) => {
          const p = centre.slice();
          p[others[0]] = u; p[others[1]] = v;
          verts.push(...p, ...n);
        });
      const b = fi * 4;
      // Winding: outward for positive faces, flipped for negative.
      if (n[axis] > 0) idx.push(b, b + 1, b + 2, b, b + 2, b + 3);
      else idx.push(b, b + 2, b + 1, b, b + 3, b + 2);
    });
    return {verts: new Float32Array(verts), idx: new Uint16Array(idx)};
  }
  function tibDiscGeometry() {
    // Flat disc in the XZ plane, radius 0.5, normal +y.
    const verts = [0, 0, 0, 0, 1, 0], idx = [], seg = 28;
    for (let i = 0; i <= seg; i++) {
      const a = i / seg * Math.PI * 2;
      verts.push(Math.cos(a) * 0.5, 0, Math.sin(a) * 0.5, 0, 1, 0);
      if (i < seg) idx.push(0, i + 2, i + 1);
    }
    return {verts: new Float32Array(verts), idx: new Uint16Array(idx)};
  }
  function tibUpload(geo) {
    const vb = gl.createBuffer(), ib = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vb);
    gl.bufferData(gl.ARRAY_BUFFER, geo.verts, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, geo.idx, gl.STATIC_DRAW);
    return {vb, ib, count: geo.idx.length};
  }
  function tibInitGl() {
    try {
      gl = canvas.getContext('webgl', {alpha: true, antialias: true}) ||
        canvas.getContext('experimental-webgl');
    } catch (e) { gl = null; }
    if (!gl) return false;
    const shader = (type, src) => {
      const sh = gl.createShader(type);
      gl.shaderSource(sh, src); gl.compileShader(sh);
      return gl.getShaderParameter(sh, gl.COMPILE_STATUS) ? sh : null;
    };
    const vs = shader(gl.VERTEX_SHADER, VERT);
    const fs = shader(gl.FRAGMENT_SHADER, FRAG);
    if (!vs || !fs) return false;
    glProg = gl.createProgram();
    gl.attachShader(glProg, vs); gl.attachShader(glProg, fs);
    gl.linkProgram(glProg);
    if (!gl.getProgramParameter(glProg, gl.LINK_STATUS)) return false;
    gl.useProgram(glProg);
    ['uMVP', 'uModel', 'uNormalMat', 'uColor', 'uAlpha', 'uKind',
     'uGhost', 'uTime'].forEach(name => {
      glUni[name] = gl.getUniformLocation(glProg, name);
    });
    glUni.aPos = gl.getAttribLocation(glProg, 'aPos');
    glUni.aNormal = gl.getAttribLocation(glProg, 'aNormal');
    glBox = tibUpload(tibBoxGeometry());
    glDisc = tibUpload(tibDiscGeometry());
    gl.enable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    return true;
  }
  // Telegram's native swipe recognizer sits outside the WebView. Set its
  // policy before a drag starts, not in response to the first pointer event.
  let swipesDisabledHere = false;
  function tibProtectCanvas(active) {
    if (active === swipesDisabledHere) return;
    const app = window.Telegram?.WebApp;
    try {
      if (active) {
        if (!app?.disableVerticalSwipes || app.isVerticalSwipesEnabled === false ||
            (app.isVersionAtLeast && !app.isVersionAtLeast('7.7'))) return;
        app.disableVerticalSwipes();
      } else {
        app?.enableVerticalSwipes?.();
      }
      swipesDisabledHere = active;
    } catch (_) { /* Older WebViews still have canvas touch handling. */ }
  }

  function tibEnsureMain() {
    if (canvas) return;
    const main = $('tibMain');
    main.innerHTML = '';
    canvas = document.createElement('canvas');
    canvas.id = 'tibCanvas';
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label',
      'Tinderblox campfire. Drag the ghost to aim, ' +
      'drag elsewhere to orbit the camera.');
    const tools = document.createElement('div');
    tools.id = 'tibTools';
    tools.innerHTML =
      '<button data-tib="top">Top view</button>' +
      '<button data-tib="center" id="tibCenter">Center piece</button>';
    hintEl = document.createElement('div');
    hintEl.id = 'tibHint';
    fallbackEl = document.createElement('div');
    fallbackEl.id = 'tibFallback';
    fallbackEl.className = 'hidden';
    main.append(canvas, tools, hintEl, fallbackEl);
    tibBindPointer();
    window.addEventListener('pagehide', () => tibProtectCanvas(false));
    window.addEventListener('pageshow', () => tibProtectCanvas(!!canvas.offsetWidth));
    canvas.addEventListener('webglcontextlost', e => {
      e.preventDefault();
      glFailed = true;
      tibShowFallback(scene.board);
    });
    canvas.addEventListener('webglcontextrestored', () => {
      glFailed = !tibInitGl();
      if (!glFailed && scene.board) tibSetScene(scene.board);
    });
    if (!tibInitGl()) {
      glFailed = true;
      return;
    }
    if (!loopStarted) {
      loopStarted = true;
      requestAnimationFrame(tibLoop);
    }
  }
  function tibShowFallback(b) {
    if (!fallbackEl) return;
    tibProtectCanvas(false);
    canvas.classList.add('hidden');
    hintEl.classList.add('hidden');
    fallbackEl.classList.remove('hidden');
    if (!b) {
      fallbackEl.textContent = '🔥 Tinderblox campfire';
      return;
    }
    const names = (b.players || []).map(p => p.name).join(', ');
    const actor = b.players && b.players[b.actor]
      ? b.players[b.actor].name : '';
    fallbackEl.textContent =
      `🔥 Tinderblox campfire — ${scene.bodies.length} pieces stacked` +
      (b.card ? ` · card: ${b.card.label}` : '') +
      (actor ? ` · ${actor} to place` : '') +
      (names ? ` · players: ${names}` : '') +
      ' (3D view unavailable on this device)';
  }
  function tibLoop(now) {
    requestAnimationFrame(tibLoop);
    if (glFailed || !scene.board || document.hidden ||
        panel.classList.contains('hidden') ||
        $('tibMain').style.display === 'none') return;
    tibDraw(now / 1000);
  }
  function tibDrawObject(obj, time) {
    const geo = obj.geom === 'disc' ? glDisc : glBox;
    gl.bindBuffer(gl.ARRAY_BUFFER, geo.vb);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, geo.ib);
    gl.enableVertexAttribArray(glUni.aPos);
    gl.enableVertexAttribArray(glUni.aNormal);
    gl.vertexAttribPointer(glUni.aPos, 3, gl.FLOAT, false, 24, 0);
    gl.vertexAttribPointer(glUni.aNormal, 3, gl.FLOAT, false, 24, 12);
    const model = tibModel(obj.pos, obj.quat, obj.size);
    gl.uniformMatrix4fv(glUni.uModel, false, model);
    gl.uniformMatrix4fv(glUni.uMVP, false, tibMul(viewProj, model));
    gl.uniformMatrix3fv(glUni.uNormalMat, false,
                        tibNormalMat(obj.quat));
    gl.uniform3fv(glUni.uColor, obj.color);
    gl.uniform1f(glUni.uAlpha, obj.alpha);
    gl.uniform1f(glUni.uKind, obj.kind);
    gl.uniform1f(glUni.uGhost, obj.ghost ? 1 : 0);
    gl.uniform1f(glUni.uTime, time);
    gl.depthMask(obj.alpha >= 1);
    gl.drawElements(gl.TRIANGLES, geo.count, gl.UNSIGNED_SHORT, 0);
  }
  function tibSceneObjects(time) {
    const b = scene.board, drop = tibDrop(b);
    const cardHalf = drop.card_half || 3.2;
    const tableY = drop.table_y === undefined ? -0.4 : drop.table_y;
    const ident = [1, 0, 0, 0], objs = [];
    const add = (pos, quat, size, color, kind, alpha, geom, ghost) =>
      objs.push({pos, quat, size, color, kind, alpha, geom, ghost});
    // Table + campfire card slab (top at y=0) + stone ring.
    add([0, tableY - 0.25, 0], ident, [13, 0.5, 13],
        [0.20, 0.13, 0.07], 0, 1);
    add([0, -0.2, 0], ident, [cardHalf * 2, 0.4, cardHalf * 2],
        [0.88, 0.78, 0.58], 3, 1);
    for (let i = 0; i < 18; i++) {
      const a = i / 18 * Math.PI * 2, r = cardHalf - 0.30;
      const grey = 0.46 + ((i * 37) % 5) * 0.045;
      add([Math.cos(a) * r, 0.10, Math.sin(a) * r],
          tibQYaw(-a * 180 / Math.PI + (i % 3 - 1) * 9),
          [0.52, 0.19, 0.37], [grey, grey * 0.97, grey * 0.90], 0, 1);
    }
    // Warm glow disc at the fire centre.
    add([0, 0.02, 0], ident, [2.3, 1, 2.3], [1.0, 0.42, 0.08], 5, 0.30,
        'disc');
    const top = tibTowerTop(scene.bodies);
    // Blob shadows on the card (or table, for pieces off the card).
    scene.bodies.forEach(body => {
      const onCard = Math.abs(body.pos[0]) <= cardHalf &&
        Math.abs(body.pos[2]) <= cardHalf;
      add([body.pos[0], (onCard ? 0.015 : tableY + 0.015), body.pos[2]],
          ident,
          [tibExtent(body, 0) * 2.3 + 0.15, 1,
           tibExtent(body, 2) * 2.3 + 0.15],
          [0, 0, 0], 4, 0.30 * body.alpha, 'disc');
    });
    scene.bodies.forEach(body => {
      const base = COLORS[body.kind] || [0.7, 0.7, 0.7];
      const dim = body.base ? 0.82 : 1;
      add(body.pos, body.quat, body.size,
          base.map(v => v * dim), body.kind === 'log' ? 1 : 2,
          body.alpha);
    });
    ghostScreen = null;
    if (scene.ghostOn && b.card) {
      const pieces = tibGhostBodies(b, time);
      const wobble = b.card.switch
        ? 0.40 + 0.18 * Math.sin(time * 10) : 0.50;
      // Project only the bottom pieces. Measure before yaw so rotating a
      // long log doesn't rotate its world-space bounding box a second time.
      const feet = pieces.map(p => p.pos[1] - tibExtent(p, 1));
      const bottom = Math.min(...feet);
      pieces.forEach((p, i) => {
        if (feet[i] > bottom + 0.001) return;
        const cardPiece = b.card.pieces[i];
        const flat = {size: p.size, quat: tibQPiece({...cardPiece, yaw: 0})};
        add([p.pos[0], top + 0.02, p.pos[2]],
            tibQYaw(ghost.yaw + (cardPiece.yaw || 0)),
            [2 * tibExtent(flat, 0), 0.01, 2 * tibExtent(flat, 2)],
            [1.0, 0.85, 0.45], 5, 0.32);
      });
      const guideH = Math.max(bottom - top, 0.1);
      add([ghost.x, top + guideH / 2, ghost.z], ident,
          [0.035, guideH, 0.035], [1, 1, 1], 5, 0.55);
      pieces.forEach(p => {
        add(p.pos, p.quat, p.size, COLORS[p.kind] || [0.7, 0.7, 0.7],
            p.kind === 'log' ? 1 : 2, wobble, undefined, true);
      });
      ghostScreen = tibProject([ghost.x, drop.y, ghost.z]);
    }
    return objs;
  }
  function tibProject(p) {
    if (!viewProj || !canvas) return null;
    const m = viewProj;
    const x = m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12];
    const y = m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13];
    const w = m[3] * p[0] + m[7] * p[1] + m[11] * p[2] + m[15];
    if (w <= 0) return null;
    const rect = canvas.getBoundingClientRect();
    return {x: rect.left + (x / w * 0.5 + 0.5) * rect.width,
            y: rect.top + (0.5 - y / w * 0.5) * rect.height,
            relX: (x / w * 0.5 + 0.5) * rect.width,
            relY: (0.5 - y / w * 0.5) * rect.height};
  }
  function tibDraw(time) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.round(canvas.clientWidth * dpr));
    const h = Math.max(1, Math.round(canvas.clientHeight * dpr));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w; canvas.height = h;
    }
    gl.viewport(0, 0, w, h);
    const aspect = w / h, fov = rad(TIB_FOV);
    // Auto-frame: fit the card width and the growing tower height.
    const b = scene.board, drop = tibDrop(b);
    let top = tibTowerTop(scene.bodies);
    if (scene.ghostOn && b.card) {
      tibGhostBodies(b).forEach(p => {
        top = Math.max(top, p.pos[1] + tibExtent(p, 1));
      });
    }
    const halfW = (drop.card_half || 3.2) + 0.2;
    const wantY = clamp(top * 0.44, 0.65, 6);
    const wantDist = clamp(Math.max(
      halfW / (Math.tan(fov / 2) * aspect),
      (top / 2 + 1.15) / Math.tan(fov / 2)), 8, 21);
    if (!cam.init) {
      cam.targetY = wantY; cam.dist = wantDist; cam.init = true;
    } else {
      cam.targetY = lerp(cam.targetY, wantY, 0.07);
      cam.dist = lerp(cam.dist, wantDist, 0.07);
    }
    const dist = cam.dist * cam.zoom;
    eyePos = [Math.sin(cam.az) * Math.cos(cam.el) * dist,
              cam.targetY + Math.sin(cam.el) * dist,
              Math.cos(cam.az) * Math.cos(cam.el) * dist];
    viewProj = tibMul(tibPersp(fov, aspect, 0.1, 80),
                      tibLookAt(eyePos, [0, cam.targetY, 0]));
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const objs = tibSceneObjects(time);
    objs.filter(o => o.alpha >= 1).forEach(o => tibDrawObject(o, time));
    objs.filter(o => o.alpha < 1)
      .sort((a, c) => {
        const da = tibSub(a.pos, eyePos), dc = tibSub(c.pos, eyePos);
        return (dc[0] ** 2 + dc[1] ** 2 + dc[2] ** 2) -
               (da[0] ** 2 + da[1] ** 2 + da[2] ** 2);
      })
      .forEach(o => tibDrawObject(o, time));
    gl.depthMask(true);
    // Test/debug hooks: camera + ghost state on the canvas dataset.
    const ds = canvas.dataset;
    ds.azimuth = cam.az.toFixed(3);
    ds.elevation = cam.el.toFixed(3);
    ds.zoom = cam.zoom.toFixed(3);
    ds.bodies = String(scene.bodies.length);
    if (scene.ghostOn) {
      ds.ghostX = ghost.x.toFixed(3);
      ds.ghostZ = ghost.z.toFixed(3);
      ds.ghostYaw = String(ghost.yaw);
      if (ghostScreen) {
        ds.ghostScreenX = String(Math.round(ghostScreen.relX));
        ds.ghostScreenY = String(Math.round(ghostScreen.relY));
      }
    } else {
      delete ds.ghostX; delete ds.ghostZ; delete ds.ghostYaw;
      delete ds.ghostScreenX; delete ds.ghostScreenY;
    }
  }
  function tibSetScene(b, frameBodies) {
    tibEnsureMain();
    scene = {board: b,
             bodies: (frameBodies || b.bodies || []).map(tibNormBody),
             ghostOn: !!(b.can_act && b.card && !frameBodies &&
                         !pending && !replaying)};
    if (glFailed) { tibShowFallback(b); return; }
    canvas.classList.remove('hidden');
    tibProtectCanvas(true);
    $('tibCenter').classList.toggle('hidden', !scene.ghostOn);
    fallbackEl.classList.add('hidden');
    hintEl.classList.remove('hidden');
    const hint = scene.ghostOn
      ? 'Drag ghost to aim · elsewhere to orbit · pinch to zoom'
      : 'Drag to orbit · pinch/scroll to zoom';
    if (hintEl.textContent !== hint) hintEl.textContent = hint;
    tibDraw(performance.now() / 1000);
  }

  // ---- pointer: drag ghost in plane / orbit / pinch zoom ---------
  function tibRayPlaneY(clientX, clientY, planeY) {
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const ndcX = ((clientX - rect.left) / rect.width) * 2 - 1;
    const ndcY = 1 - ((clientY - rect.top) / rect.height) * 2;
    const target = [0, cam.targetY, 0];
    const fwd = tibNorm(tibSub(target, eyePos));
    const right = tibNorm(tibCross(fwd, [0, 1, 0]));
    const up = tibCross(right, fwd);
    const tanH = Math.tan(rad(TIB_FOV) / 2), aspect = rect.width / rect.height;
    const dir = tibNorm([
      fwd[0] + right[0] * ndcX * tanH * aspect + up[0] * ndcY * tanH,
      fwd[1] + right[1] * ndcX * tanH * aspect + up[1] * ndcY * tanH,
      fwd[2] + right[2] * ndcX * tanH * aspect + up[2] * ndcY * tanH]);
    if (Math.abs(dir[1]) < 1e-6) return null;
    const t = (planeY - eyePos[1]) / dir[1];
    if (t < 0) return null;
    return [eyePos[0] + dir[0] * t, planeY, eyePos[2] + dir[2] * t];
  }
  function tibBindPointer() {
    const pointers = new Map();
    let mode = null, last = null, grabOff = [0, 0], pinchDist = 0;
    const canPlace = () => scene.ghostOn && board && board.can_act &&
      !pending && !replaying;
    canvas.addEventListener('touchmove', e => {
      if (e.cancelable) e.preventDefault();
    }, {passive: false});
    canvas.addEventListener('pointerdown', e => {
      if (pointers.size >= 2) return;
      canvas.setPointerCapture(e.pointerId);
      pointers.set(e.pointerId, {x: e.clientX, y: e.clientY});
      if (pointers.size === 2) {
        const [a, c] = [...pointers.values()];
        pinchDist = Math.hypot(a.x - c.x, a.y - c.y);
        mode = 'pinch';
        return;
      }
      last = {x: e.clientX, y: e.clientY};
      mode = 'orbit';
      if (canPlace() && ghostScreen) {
        const rect = canvas.getBoundingClientRect();
        const radius = Math.max(80, rect.width * 0.24);
        if (Math.hypot(e.clientX - ghostScreen.x,
                       e.clientY - ghostScreen.y) <= radius) {
          const hit = tibRayPlaneY(e.clientX, e.clientY,
                                   tibDrop(board).y);
          if (hit) {
            mode = 'ghost';
            grabOff = [ghost.x - hit[0], ghost.z - hit[2]];
          }
        }
      }
    });
    canvas.addEventListener('pointermove', e => {
      if (!pointers.has(e.pointerId)) return;
      pointers.set(e.pointerId, {x: e.clientX, y: e.clientY});
      if (mode === 'pinch' && pointers.size >= 2) {
        const [a, c] = [...pointers.values()];
        const d = Math.hypot(a.x - c.x, a.y - c.y);
        if (pinchDist > 0 && d > 0) {
          cam.zoom = clamp(cam.zoom * pinchDist / d, 0.55, 2.4);
        }
        pinchDist = d;
        return;
      }
      if (!last) return;
      const dx = e.clientX - last.x, dy = e.clientY - last.y;
      last = {x: e.clientX, y: e.clientY};
      if (mode === 'ghost' && canPlace()) {
        const hit = tibRayPlaneY(e.clientX, e.clientY, tibDrop(board).y);
        if (hit) {
          const drop = tibDrop(board);
          ghost.x = clamp(hit[0] + grabOff[0],
                          drop.x_range[0], drop.x_range[1]);
          ghost.z = clamp(hit[2] + grabOff[1],
                          drop.z_range[0], drop.z_range[1]);
        }
      } else if (mode === 'orbit') {
        cam.az = clamp(cam.az - dx * 0.0075, -2.4, 2.4);
        cam.el = clamp(cam.el - dy * 0.005, 0.15, TOP_VIEW);
      }
    });
    const end = e => {
      if (!pointers.delete(e.pointerId)) return;
      if (pointers.size === 1) {
        // Pinch ended: remaining finger continues as orbit, no jump.
        const [p] = [...pointers.values()];
        last = {x: p.x, y: p.y};
        mode = 'orbit';
      } else if (pointers.size === 0) {
        mode = null; last = null;
      }
    };
    canvas.addEventListener('pointerup', end);
    canvas.addEventListener('pointercancel', end);
    canvas.addEventListener('lostpointercapture', end);
    canvas.addEventListener('wheel', e => {
      e.preventDefault();
      cam.zoom = clamp(cam.zoom * Math.exp(e.deltaY * 0.001),
                       0.55, 2.4);
    }, {passive: false});
  }
  function tibResetCamera() {
    cam.az = CAM_HOME.az; cam.el = CAM_HOME.el; cam.zoom = CAM_HOME.zoom;
  }

  // ---- render ----------------------------------------------------
  function tibCardText(b) {
    if (!b.card) return '';
    const pieces = b.card.pieces.map(p =>
      p.kind === 'log' ? '🪵' : p.kind === 'red' ? '🟥' : '🟨').join(' ');
    return `${pieces} <b>${escapeHtml(b.card.label)}</b>` +
      (b.card.switch
        ? ' · 🖐 <b>switch hands</b> — tweezers shake on placement!'
        : '');
  }

  function tibRenderActions(b) {
    const el = $('tibActions');
    if (b.phase === 'lobby') { el.innerHTML = ''; return; }
    const reset = `<button data-tib="cam" aria-label="Reset camera" ` +
      `title="Reset camera">Reset<br>view</button>`;
    if (!b.can_act || pending || replaying) {
      el.innerHTML = reset;
      return;
    }
    el.innerHTML =
      `<button data-tib="rotl" aria-label="Rotate left">↺</button>` +
      `<button class="primary" data-tib="place" id="tibPlace">` +
      `Place (${ghost.yaw}°)</button>` +
      `<button data-tib="rotr" aria-label="Rotate right">↻</button>` +
      reset;
  }

  function tibRender(b) {
    const lobby = b.phase === 'lobby', end = b.phase === 'game_end';
    const full = b.players.length >= b.max_players;
    const show = (id, on) => $(id).classList.toggle('hidden', !on);
    show('tibJoin', lobby && !b.is_player && !full);
    show('tibNpc', lobby && !full);
    show('tibHard', lobby);
    $('tibHard').textContent =
      '⛺ Hard campfire side: ' + (b.hard ? 'on' : 'off');
    show('tibStart', lobby && b.is_player);
    show('tibRematch', end && !replaying);
    show('tibCover', lobby);
    show('tibHowTo', true);
    show('tibRulebook', true);
    $('tibPlayers').innerHTML = b.players.map((p, i) =>
      `<span class="tib-player${i === b.actor ? ' tib-actor' : ''}` +
      `${p.out ? ' tib-out' : ''}">${p.out ? '💥' : '🔥'} ` +
      `${escapeHtml(p.name)}${b.me === i ? ' (you)' : ''}` +
      `${i === b.actor ? ' ▶' : ''}</span>`).join('');
    $('tibLog').textContent = (b.log || []).slice().reverse().join('\n');
    if (lobby) {
      $('tibTurn').innerHTML =
        'Stack logs &amp; fire cubes on the campfire with tweezers. ' +
        'Knock anything off and you are out — last camper standing wins.' +
        seatLobby('tib', b, 2);
      // Keep the persistent canvas in the DOM, just hidden.
      tibProtectCanvas(false);
      $('tibMain').style.display = 'none';
      $('tibActions').innerHTML = '';
      return;
    }
    $('tibMain').style.display = '';
    // Reset the ghost when a new card reaches this player.
    const cardKey = b.card ? `${b.actor}:${b.deck_left}:${b.card.label}` : '';
    if (cardKey !== ghost.cardKey) {
      ghost = {x: 0, z: 0, yaw: 0, cardKey};
    }
    if (end) {
      const names = (b.winners || [])
        .map(i => escapeHtml(b.players[i].name)).join(', ');
      $('tibTurn').innerHTML =
        `🏆 <b>${names}</b> win${(b.winners || []).length > 1 ? '' : 's'} Tinderblox!`;
    } else if (!b.is_player) {
      $('tibTurn').innerHTML =
        '<p class="lobby-note">👁 Spectating — view only ' +
        '(join in Telegram to play)</p>' +
        `${escapeHtml(b.players[b.actor].name)} to place: ${tibCardText(b)}`;
    } else if (b.can_act) {
      $('tibTurn').innerHTML = tibCardText(b);
    } else {
      $('tibTurn').innerHTML =
        `${escapeHtml(b.players[b.actor].name)} to place: ${tibCardText(b)}` +
        ` · ${b.deck_left} cards left`;
    }
    tibSetScene(b);
    tibRenderActions(b);
  }

  // ---- physics replay playback -----------------------------------
  function tibFramePositions(replay, frameIndex) {
    const frames = replay.frames;
    const isLast = frameIndex === frames.length - 1;
    let ids = isLast && replay.survivor_ids
      ? replay.survivor_ids : replay.bodies.map(m => m.id);
    ids = ids.slice(0, frames[frameIndex][1].length);
    const pos = {};
    frames[frameIndex][1].forEach((p, i) => { pos[ids[i]] = p; });
    return pos;
  }

  function tibPlayReplay(b, replay) {
    return new Promise(resolve => {
      const frames = replay.frames || [];
      if (frames.length < 2) { resolve(); return; }
      replaying = true;
      panel.classList.add('replaying');
      tibRenderActions(b);
      const meta = {};
      replay.bodies.forEach(m => { meta[m.id] = m; });
      const simSeconds = frames[frames.length - 1][0];
      const duration = clamp(simSeconds * 1000, 650, 2800);
      const started = performance.now();
      const step = now => {
        const progress = clamp((now - started) / duration, 0, 1);
        const t = progress * simSeconds;
        let i = 0;
        while (i < frames.length - 2 && frames[i + 1][0] < t) i++;
        const [t0] = frames[i], [t1] = frames[i + 1];
        const f = t1 > t0 ? clamp((t - t0) / (t1 - t0), 0, 1) : 1;
        const from = tibFramePositions(replay, i);
        const to = tibFramePositions(replay, i + 1);
        const bodies = [];
        const ids = new Set([...Object.keys(from), ...Object.keys(to)]);
        ids.forEach(id => {
          const a = from[id], c = to[id];
          const m = meta[id] || {};
          const kind = m.kind || 'log';
          const size = (m.size || SIZES[kind] ||
                        [0.55, 0.55, 0.55]).slice();
          if (a && c) {
            bodies.push({id: Number(id), kind, size, base: !!m.base,
              pos: [lerp(a[0], c[0], f), lerp(a[1], c[1], f),
                    lerp(a[2], c[2], f)],
              quat: tibQSlerp(a.slice(3, 7), c.slice(3, 7), f),
              alpha: 1});
          } else if (a) {          // fallen: fade out to the supply
            bodies.push({id: Number(id), kind, size, base: !!m.base,
              pos: a.slice(0, 3), quat: a.slice(3, 7), alpha: 1 - f});
          } else {                 // appearing: fade in
            bodies.push({id: Number(id), kind, size, base: !!m.base,
              pos: c.slice(0, 3), quat: c.slice(3, 7), alpha: f});
          }
        });
        tibSetScene(b, bodies);
        if (progress < 1) {
          requestAnimationFrame(step);
        } else {
          replaying = false;
          panel.classList.remove('replaying');
          resolve();
        }
      };
      step(started);   // frame 0 now: no settled-state flash
    });
  }

  async function tibShowBoards(boards) {
    for (const b of boards) {
      board = b;
      const replays = (b.replays && b.replays.length)
        ? b.replays : (b.last_replay ? [b.last_replay] : []);
      if (seenReplayId === null) {
        // First board: do not replay stale history on load.
        seenReplayId = replays.reduce(
          (m, r) => Math.max(m, r.id || 0), 0);
        tibRender(b);
        continue;
      }
      tibRender(b);
      for (const replay of replays) {
        if ((replay.id || 0) > seenReplayId) {
          seenReplayId = replay.id;
          await tibPlayReplay(b, replay);
          tibRender(b);
        }
      }
    }
    schedule();
  }

  // ---- loading / moves -------------------------------------------
  function schedule(delay = 3000) {
    clearTimeout(timer);
    timer = setTimeout(load, delay);
  }

  async function load() {
    if (pending || replaying) { schedule(700); return; }
    const request = generation;
    if (!tg.id) {
      $('tibTurn').textContent = 'Open Tinderblox from the bot in Telegram.';
      return;
    }
    try {
      let result;
      if (!chat) {
        const mine = await tibApi('/api/tinderblox/mygames?' + auth)
          .catch(() => ({}));
        const pick = mine.games?.find(g => g.phase !== 'game_end') ||
          mine.games?.[0];
        chat = pick?.chat_id || tg.id;
        if (pick) result = {game: pick};
      }
      result = result || await getBoard();
      if (request !== generation) return;
      if (!board && !result.game && !result.error) {
        result = await post('/api/tinderblox/create', {});
      }
      if (result.error) {
        $('tibTurn').textContent = result.error +
          (result.retry ? ' Retrying…' : '');
        if (result.retry) schedule(window.retryMs(retry));
        return;
      }
      if (!result.game) throw new Error('Missing game');
      $('tibError').textContent = '';
      if (JSON.stringify(board) !== JSON.stringify(result.game)) {
        await tibShowBoards([result.game]);
      } else {
        schedule();
      }
      chat = result.game.chat_id;
    } catch (e) {
      if (request !== generation) return;
      $('tibError').textContent =
        'Tinderblox — caricamento… riprovo tra pochi secondi.';
      schedule(window.retryMs(retry));
    }
  }

  async function tibMove(action, extra) {
    if (pending || replaying) return;
    pending = true;
    generation++;
    clearTimeout(timer);
    if (board && board.phase !== 'lobby') tibSetScene(board);
    if (board) tibRenderActions(board);
    $('tibError').textContent = '';
    try {
      const r = await post('/api/tinderblox/move', {action, ...extra});
      if (!r.ok || !r.game) throw new Error(r.error || 'Move not confirmed');
      pending = false;
      const boards = (r.npc_replay && r.npc_replay.length)
        ? r.npc_replay : [r.game];
      if (boards[boards.length - 1] !== r.game &&
          JSON.stringify(boards[boards.length - 1]) !==
            JSON.stringify(r.game)) {
        boards.push(r.game);
      }
      await tibShowBoards(boards);
    } catch (e) {
      pending = false;
      // An unchanged poll won't re-render the controls hidden during POST.
      if (board) tibRender(board);
      $('tibError').textContent = e.message + ' — refreshing…';
      schedule(900);
    }
  }

  panel.addEventListener('click', e => {
    const button = e.target.closest('button[data-tib]');
    if (!button || !board) return;
    const action = button.dataset.tib;
    if (action === 'rotl' || action === 'rotr') {
      const range = tibDrop(board).yaw_range || [-90, 90];
      ghost.yaw = clamp(ghost.yaw + (action === 'rotl' ? 15 : -15),
                        range[0], range[1]);
      tibSetScene(board);
      tibRenderActions(board);
    } else if (action === 'cam') {
      tibResetCamera();
    } else if (action === 'top') {
      cam.az = 0; cam.el = TOP_VIEW; cam.zoom = 1;
    } else if (action === 'center' && scene.ghostOn) {
      ghost.x = ghost.z = 0;
    } else if (action === 'place') {
      tibMove('place', {x: Math.round(ghost.x * 1000) / 1000,
                        z: Math.round(ghost.z * 1000) / 1000,
                        yaw: ghost.yaw});
    }
  });
  const on = (id, fn) => {
    const el = $(id);
    if (el) el.addEventListener('click', fn);
  };
  const openLink = url => {
    if (window.Telegram?.WebApp?.openLink) {
      Telegram.WebApp.openLink(url);
    } else {
      window.open(url, '_blank');
    }
  };
  on('tibJoin', () => tibMove('join'));
  on('tibNpc', () => tibMove('npc'));
  on('tibHard', () => tibMove('hard'));
  on('tibStart', () => tibMove('start'));
  on('tibRematch', () => tibMove('rematch'));
  on('tibHowTo', () => openLink(TIB_HOW_TO_PLAY_URL));
  on('tibRulebook', () => openLink(TIB_RULEBOOK_URL));

  $('tibTurn').textContent = '🔥 Tinderblox — caricamento…';
  load();
})();
