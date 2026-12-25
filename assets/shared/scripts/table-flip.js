// A cosmetic, ten-second reaction. The live panel keeps polling behind the
// dialog; nothing from the board (especially a private hand) is copied.
(function () {
  const duration = 10000;
  const trigger = document.getElementById('flipTable');
  const error = document.getElementById('flipError');
  const scene = document.getElementById('flipScene');
  const stage = document.getElementById('flipStage');
  const canvas = scene.querySelector('canvas');
  const back = document.getElementById('flipBack');
  const countdown = back.querySelector('span');
  let chatId, lastFlip, frame, timer;
  let busy = false;

  function piece(parent, cls) {
    const el = document.createElement('div');
    el.className = cls;
    parent.appendChild(el);
    return el;
  }

  // Local XY is the playing surface, +Z points up from the felt.
  function box(parent, cls, w, h, d) {
    const solid = piece(parent, cls);
    const faces = [[w,h,d,'rotateY(0deg)'], [w,h,d,'rotateY(180deg)'],
                   [d,h,w,'rotateY(90deg)'], [d,h,w,'rotateY(-90deg)'],
                   [w,d,h,'rotateX(90deg)'], [w,d,h,'rotateX(-90deg)']];
    faces.forEach(([width, height, depth, rotation], i) => {
      const face = piece(solid, 'face');
      Object.assign(face.style, {
        width: width+'px', height: height+'px', left: -width/2+'px', top: -height/2+'px',
        transform: rotation+' translateZ('+depth/2+'px)'
      });
      if (cls === 'top' && !i) face.classList.add('felt');
      if (cls === 'die') {
        face.textContent = '⚀⚅⚁⚄⚂⚃'[i];
      }
    });
    return solid;
  }

  function buildScene(animate) {
    const table = piece(stage, 'table-model');
    box(table, 'top', 256, 166, 18);
    for (const x of [-108, 108]) for (const y of [-64, 64]) {
      const leg = box(table, 'leg', 20, 20, 104);
      leg.style.transform = 'translate3d('+x+'px,'+y+'px,-61px)';
    }
    // Lift, tumble through the blasts, then land back under the pieces.
    const poses = [
      [0,-40,54,0,-12], [.06,-33,58,0,-15], [.12,-52,198,24,16],
      [.27,4,360,54,35], [.41,28,520,8,65], [.57,-10,710,-28,145],
      [.71,32,864,16,253], [.87,-46,1128,0,344], [.9,-28,1140,0,350],
      [.94,-40,1134,0,348], [1,-40,1134,0,348]
    ];
    animate(table, poses.map(([offset,y,rx,ry,rz]) => ({
      offset, transform: `translateY(${y}px) rotateX(${rx}deg) rotateY(${ry}deg) rotateZ(${rz}deg)`
    })));

    for (let i = 0; i < 10; i++) {
      const die = i === 2 || i === 7;
      const obj = die ? box(stage, 'die', 32, 32, 32) : piece(stage, 'playing-card');
      if (!die) obj.textContent = '♥♣♦♠'[i % 4];
      const angle = i * Math.PI / 5;
      const home = 'translateY(-40px) rotateX(54deg) rotateZ(-12deg) ' +
        `translate3d(${88*Math.cos(angle)}px,${43*Math.sin(angle)}px,${die ? 26 : 11+i/4}px) rotateZ(${i*37}deg)`;
      function fly(offset, a, z) {
        const x = Math.cos(a)*142, y = Math.sin(a)*190;
        return {offset, transform: `translate3d(${x}px,${y}px,${z}px) rotateX(${i*42+offset*680}deg) rotateY(${offset*720}deg) rotateZ(${i*38+offset*800}deg)`};
      }
      animate(obj, [{offset:0, transform:home}, {offset:.06, transform:home},
        fly(.19,angle,80), fly(.38,angle+1,150), fly(.57,angle+2.1,-95),
        fly(.73,angle+3.3,120), fly(.85,angle+4,50),
        {offset:.94, transform:home}, {offset:1, transform:home}]);
    }
  }

  // Time-based particles let late polls join a blast in progress.
  function blast(ctx, x, y, age) {
    if (age < 0 || age > 2.4) return;
    const p = age/2.4, radius = 165*Math.sqrt(p);
    ctx.save();
    ctx.translate(x, y);
    ctx.globalAlpha = 1-p;
    ctx.strokeStyle = '#ffbd59';
    ctx.lineWidth = 6*(1-p);
    ctx.beginPath();
    ctx.arc(0, 0, radius*1.65, 0, Math.PI*2);
    ctx.stroke();
    for (let i = 0; i < 60; i++) {
      const a = i*2.4, r = radius*(1.1+(i%9)*.18);
      ctx.save();
      ctx.rotate(a);
      ctx.fillStyle = i%2 ? '#ff8234' : '#fff0a3';
      ctx.fillRect(r, 0, (1-p)*(6+i%6*5), 1+i%3);
      ctx.restore();
    }
    for (let i = 16; i >= 0; i--) {
      const a = i*2.4+p, r = radius*(i%5)*.23;
      const size = 8+radius*(.37+.07*(i%4));
      const glow = ctx.createRadialGradient(0,0,0,0,0,size);
      glow.addColorStop(0, '#fff8af');
      glow.addColorStop(.42, '#ffae24');
      glow.addColorStop(.72, '#ff4c0bde');
      glow.addColorStop(.8, '#ca1c09bc');
      glow.addColorStop(1, '#f3271400');
      ctx.save();
      ctx.translate(r*Math.cos(a), r*Math.sin(a)-100*p*p);
      ctx.fillStyle = glow;
      ctx.fillRect(-size,-size,size*2,size*2);
      ctx.restore();
    }
    ctx.restore();
  }

  function finish() {
    clearTimeout(timer);
    cancelAnimationFrame(frame);
    scene.getAnimations().forEach(animation => animation.cancel());
    scene.close();
    stage.replaceChildren();
    canvas.width = 0;
  }

  function play(flip) {
    if (!flip || flip.id === lastFlip || flip.elapsed_ms >= duration) return;
    if (scene.open) finish();
    lastFlip = flip.id;
    const guide = document.getElementById('guideOverlay');
    if (guide.open) document.getElementById('guideClose').click();
    scene.querySelector('#flipTitle span').textContent = flip.name;
    scene.showModal();
    timer = setTimeout(finish, duration - flip.elapsed_ms);
    const start = performance.now() - flip.elapsed_ms;
    const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
    function animate(el, frames) {
      if (reduced || !el.animate) {
        el.style.transform = frames[0].transform;
      } else {
        el.animate(frames, {duration, delay:-flip.elapsed_ms, fill:'both'});
      }
    }
    buildScene(animate);
    animate(scene, [{opacity:0}, {opacity:1,offset:.04}, {opacity:1,offset:.95}, {opacity:0}]);
    const ctx = canvas.getContext('2d');
    function draw(now) {
      const elapsed = now-start;
      if (elapsed >= duration) return finish();
      const seconds = String(Math.ceil((duration-elapsed)/1000));
      if (countdown.textContent !== seconds) countdown.textContent = seconds;
      const w = scene.clientWidth, h = scene.clientHeight;
      const scale = Math.min(w/375,h/620,2.2);
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
        stage.style.transform = `scale(${scale}) perspective(700px)`;
      }
      if (ctx && !reduced) {
        ctx.setTransform(scale,0,0,scale,w/2,h/2);
        ctx.clearRect(-w/scale/2,-h/scale/2,w/scale,h/scale);
        const t = elapsed/1000;
        blast(ctx,0,60,t-.55);
        blast(ctx,-100,-66,t-2);
        blast(ctx,100,52,t-3.6);
        blast(ctx,0,-40,t-5.2);
        blast(ctx,90,-50,t-6.7);
        blast(ctx,-85,80,t-7.3);
      }
      frame = requestAnimationFrame(draw);
    }
    draw(performance.now());
  }

  back.addEventListener('click', finish);
  scene.addEventListener('cancel', e => { e.preventDefault(); finish(); });
  trigger.addEventListener('click', async () => {
    if (busy) return;
    busy = trigger.disabled = true;
    error.textContent = '';
    try {
      const tv = window.__TV;
      const auth = tv ? {room:tv.room, token:tv.token} : {chat_id:chatId, init_data:Telegram.WebApp.initData};
      const r = await window.apiJson('/api/table-flip', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({...auth, key:guideKey})
      });
      if (!r.ok) error.textContent = r.error;
      else if (!scene.open) error.textContent = 'The table is still settling. Try again in a moment.';
    } catch (e) {
      error.textContent = 'Could not flip the table. Try again.';
    } finally {
      busy = trigger.disabled = false;
    }
  });

  const api = window.apiJson;
  window.apiJson = async function (path, opts, ms) {
    const r = await api(path, opts, ms);
    if (!r) return r;
    const b = r.game;
    if (b && b.players && b.phase && !path.endsWith('/demo')) {
      chatId = b.chat_id;
      trigger.classList.toggle('hidden', !b.is_player);
    } else if (!b && /\/game(?:\?|$)/.test(path)) {
      chatId = undefined;
      trigger.classList.add('hidden');
      error.textContent = '';
    }
    if (r.table_flip) play(r.table_flip);
    return r;
  };
})();
