(function catanApp() {
  'use strict';
  const panel = document.getElementById('catan');
  const query = new URLSearchParams(location.search);
  const tg = tgInit();
  const route = query.get('app') || tg.start || '';
  if (!route.startsWith('catan')) return;
  document.title = 'Catan';
  panel.classList.remove('hidden');
  document.getElementById('synced').classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  guideKey = 'catan';
  const styles = document.createElement('link');
  styles.rel = 'stylesheet';
  styles.href = '/assets/catan/catan.css?v=1';
  document.head.appendChild(styles);

  const turn = document.getElementById('catTurn');
  const error = document.getElementById('catError');
  const table = document.getElementById('catTable');
  const resources = ['lumber', 'brick', 'wool', 'grain', 'ore'];
  const colors = ['#ee4046', '#48adff', '#ffae39', '#fff'];
  const development = {
    knight: [1, 1, 'Knight', 'Move robber'],
    point: [3, 1, 'Victory point', '+1 VP'],
    roads: [2, 1, 'Road building', '2 free roads'],
    plenty: [0, 1, 'Year of plenty', 'Take 2 cards'],
    monopoly: [1, 2, 'Monopoly', 'Claim one type']
  };
  const labels = {
    road: 'Road', settle: 'Settlement', city: 'City', buy: 'Development',
    bank: 'Bank', offer: 'Trade', end: 'End turn', roll: 'Roll dice',
    accept: 'Accept', decline: 'Decline', withdraw: 'Withdraw', robber: 'Robber'
  };
  const cost = {road: [0,1], settle: [0,1,2,3], city: [3,3,4,4,4], buy: [2,3,4]};
  const retry = {};
  let board, mode = '', selected = '', signature = '', busy = false, replay = false;
  let timer, request = 0, lastRendered;

  function escape(s) {
    return String(s).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
  }

  function button(label, data, disabled = false, cls = '') {
    return `<button type="button" class="${cls}" ${data} ${disabled ? 'disabled' : ''}>${label}</button>`;
  }

  function action(id, label = labels[id], cls = '') {
    return button(label, `data-move="${id}"`, false, cls);
  }

  function icon(col, row = 0) {
    return `<i class="cat-icon" style="background-position:${100*col/7}% ${100*row/7}%"></i>`;
  }

  function seats(b) {
    return `<div class="cat-seats">${b.players.map((p, i) => `
      <div data-seat="${i}" class="cat-seat ${i === b.actor ? 'active' : ''}" style="--piece:${colors[i]}">
        <strong>${escape(p.name)}${i === b.me ? ' · you' : ''}</strong>
        ${b.phase === 'lobby' ? '' : `<b>${p.points} VP</b>
          <div>${icon(0,2)}${p.resources} ${icon(1,2)}${p.development}
          ${icon(b.army === i ? 4 : 2,2)}${p.knights} ${icon(b.longest === i ? 5 : 3,2)}${p.length}</div>`}
      </div>`).join('')}</div>`;
  }

  function lobby(b) {
    const n = b.players.length;
    return `<div class="cat-lobby">
      <div class="cat-banner"><img src="/assets/catan/images/title.webp" alt="Catan"></div>
      <h2>Settle the island</h2>
      <p>Trade, build and connect your settlements. First to 10 points wins.</p>
      ${seats(b)}
      <p>${n}/4 seats · ${n < 3 ? `Need ${3-n} more to start` : n === 4 ? 'Table full' : 'Ready to start'}</p>
      <div class="cat-row">
        ${!window.__TV && !b.is_player && n < 4 ? button('Join Catan', 'id="catJoin" data-lobby="join"') : ''}
        ${b.is_player && n < 4 ? button('Add NPC', 'id="catNpc" data-lobby="join_npc"') : ''}
        ${b.is_player ? button('Start game', 'id="catStart" data-lobby="start"', n < 3, 'gold') : ''}
      </div>
      <a id="catHowTo" href="https://www.youtube.com/watch?v=oiQ6SgBzfqY" target="_blank" rel="noopener">Watch how to play ↗</a>
    </div>`;
  }

  function island(b, options) {
    const xy = ([x,y]) => [310+50*x, 285+50*y/Math.sqrt(3)];
    const vertices = b.vertices.map(xy);
    const sheets = {
      land: ['/assets/catan/images/sixth-terrains.webp', 8, 4],
      token: ['/assets/catan/images/sixth-numbers.webp', 10, 1],
      port: ['/assets/catan/images/sixth-harbors.webp', 7, 1],
      piece: ['/assets/catan/images/sixth-icons.webp', 8, 8]
    };
    function sprite(key, col, row, x, y, w, h = w) {
      return `<svg x="${x-w/2}" y="${y-h/2}" width="${w}" height="${h}"
        viewBox="${col*100} ${row*100} 100 100" overflow="hidden" preserveAspectRatio="none">
        <use href="#cat-${key}"/></svg>`;
    }
    function piece(i, type, x, y, size) {
      const [col,row] = [[0,3],[3,4],[3,3],[0,4]][i];
      return sprite('piece', col+type, row, x, y, size);
    }
    const midpoint = e => {
      const [[x,y],[u,v]] = b.edges[e].map(i => vertices[i]);
      return [(x+u)/2, (y+v)/2, Math.atan2(v-y,u-x)*180/Math.PI];
    };
    let out = `<svg id="catIsland" viewBox="0 0 620 570" aria-label="Catan island">
      <defs>${Object.entries(sheets).map(([key,[path,w,h]]) =>
        `<image id="cat-${key}" href="${path}" width="${w*100}" height="${h*100}" preserveAspectRatio="none"/>`
      ).join('')}</defs>`;
    b.centers.forEach((center, h) => {
      const [x,y] = xy(center);
      const kind = b.terrain[h], n = b.numbers[h];
      const col = ['sea','desert','lumber','brick','wool','ore','grain'].indexOf(kind);
      out += `<g><title>${kind} ${n || ''}</title>` + sprite('land', col, n ? h%4 : 0, x, y, 101, 117);
      if (n) {
        if (n === b.dice[0]+b.dice[1] && h !== b.robber)
          out += `<circle cx="${x}" cy="${y}" r="25" fill="#fff" stroke="#ffd043" stroke-width="5"/>`;
        out += sprite('token', n < 7 ? n-2 : n-3, 0, x, y, 39);
      }
      if (b.robber === h)
        out += `<image data-piece="robber:${h}" href="/assets/catan/images/robber.webp" x="${x-6}" y="${y-28}" width="32" height="52"/>`;
      out += '</g>';
    });
    b.port_edges.forEach((e,i) => {
      const [x,y] = midpoint(e);
      const h = b.ports[i];
      const col = ['wool','grain','brick','lumber','ore','any'].indexOf(h);
      const d = Math.hypot(x-310,y-285);
      const u = x+37*(x-310)/d, v = y+37*(y-285)/d;
      out += `<g><title>${h} ${col === 5 ? 3 : 2}:1</title>`;
      for (const end of b.edges[e]) {
        const [a,c] = vertices[end];
        out += `<path d="M${a} ${c} L${u} ${v}" stroke="#f6d48d" stroke-width="5"/>`;
      }
      out += sprite('port',col,0,u,v,56) + '</g>';
    });
    b.roads.forEach((owner,e) => {
      if (owner === null) return;
      const [x,y,angle] = midpoint(e);
      out += `<g data-piece="road:${e}" data-owner="${owner}">
        <g transform="translate(${x} ${y}) rotate(${angle-12})">${piece(owner,0,0,0,54)}</g></g>`;
    });
    b.buildings.forEach((owner,v) => {
      if (owner === null) return;
      const [x,y] = vertices[v];
      const city = b.cities.includes(v);
      out += `<g data-piece="${city ? 'city' : 'settle'}:${v}" data-owner="${owner}" class="cat-building">
        <title>${escape(b.players[owner].name)} · ${city ? 'City' : 'Settlement'}</title>
        ${piece(owner,city ? 2 : 1,x,y,city ? 46 : 36)}</g>`;
    });
    for (const id of options) {
      const [kind,num] = id.split(':');
      if (kind !== mode || !['road','settle','city','robber'].includes(kind)) continue;
      const [x,y] = kind === 'road' ? midpoint(num) : kind === 'robber' ? xy(b.centers[num]) : vertices[num];
      const name = kind === 'robber' ? `${b.terrain[num]} ${b.numbers[num] || ''}` : `${labels[kind]} ${Number(num)+1}`;
      out += `<g role="button" tabindex="0" data-place="${id}" aria-label="${name}"
        transform="translate(${x} ${y})" class="cat-target ${kind} ${selected === id ? 'chosen' : ''}">
        <circle r="${kind === 'robber' ? 42 : 27}" fill="transparent"/>
        <circle class="cat-dot" r="${kind === 'robber' ? 30 : kind === 'city' ? 21 : 11}"/></g>`;
    }
    return out + '</svg>';
  }

  function hand(b, options) {
    if (!b.hand) return '';
    const cards = resources.map((r,i) =>
      `<div><span class="cat-card" style="background-position:${[2,1,4,0,3][i]*25}% 0"><b>${b.hand[r]}</b></span>${r}</div>`
    ).join('');
    const dev = [...b.cards,...b.bought].map((card,i) => {
      const [col,row,title,desc] = development[card];
      const fresh = i >= b.cards.length && card !== 'point';
      const enabled = !fresh && options.some(a => a.split(':')[0] === card);
      return button(`<b>${title}</b><span>${fresh ? 'Next turn' : desc}</span>`,
        `data-mode="${card}" style="background-position:${col*25}% ${row*100/3}%"`, !enabled, 'cat-dev');
    }).join('');
    return `<div class="cat-hand">${cards}</div>${dev ? `<div class="cat-row">${dev}</div>` : ''}`;
  }

  function bundle(b, name, title) {
    return `<fieldset><legend>${title}</legend>${resources.map((r,i) => {
      const max = name === 'give' ? b.hand[r] : 19;
      return `<label>${icon(i)}${r}<select name="${name}-${r}" ${!max ? 'disabled' : ''}>
        ${Array.from({length:max+1}, (_,n) => `<option>${n}</option>`).join('')}</select></label>`;
    }).join('')}</fieldset>`;
  }

  function controls(b, options) {
    const has = k => options.some(a => a.split(':')[0] === k);
    const back = button('Back','data-mode=""');
    if (b.offer) {
      const list = obj => Object.entries(obj).map(([r,n]) => `${n} ${r}`).join(' + ');
      return `<p>${escape(b.players[b.turn].name)} offers ${list(b.offer.give)} to
        ${escape(b.players[b.offer.to].name)} for ${list(b.offer.want)}.</p>
        <div class="cat-row">${b.me === b.turn ? action('withdraw') : ''}
        ${options.map(id => action(id)).join('')}</div>`;
    }
    if (!b.can_act || replay) return '';
    if (mode === 'discard' || mode === 'offer') {
      const discard = mode === 'discard';
      const target = Math.floor(b.players[b.me].resources/2);
      return `<form id="catTrade">${discard ? '' : `<label>Trade with <select name="to">
        ${b.players.map((p,i) => i === b.me ? '' : `<option value="${i}">${escape(p.name)}</option>`).join('')}
        </select></label>`}
        ${bundle(b,'give',discard ? `Discard ${target}` : 'Give')}
        ${discard ? '' : bundle(b,'want','Request')}
        <div class="cat-row">${discard ? '' : back}<button type="submit" class="gold">
        ${discard ? 'Discard' : 'Send offer'}</button></div></form>`;
    }
    if (['settle','city','road','robber'].includes(mode)) {
      return `<div class="cat-row">${b.phase === 'play' ? back : ''}
        ${button(selected ? 'Confirm ' + labels[mode].toLowerCase() : 'Select a highlighted spot',
          `data-move="${selected}"`,!selected,'gold')}</div>`;
    }
    if (mode) {
      return `<div class="cat-row">${back}${options.filter(id => id.split(':')[0] === mode).map(id => {
        const [kind,a,c] = id.split(':');
        if (kind === 'bank') return action(id,`${b.rates[a]} ${a} → ${c}`);
        if (kind === 'plenty') return action(id,`${a} + ${c}`);
        if (kind === 'monopoly') return action(id,`Claim ${a}`);
        return action(id, `Play ${development[kind][2]}`, 'gold');
      }).join('')}</div>`;
    }
    if (b.phase === 'steal')
      return `<div class="cat-row">${options.map(id => action(id,escape(b.players[id.split(':')[1]].name))).join('')}</div>`;
    if (has('roll')) return `<div class="cat-row">${action('roll',labels.roll,'gold')}</div>`;
    return `<div class="cat-row">${['road','settle','city','buy'].map(k =>
      button(`${labels[k]}<small>${cost[k].map(i => icon(i)).join('')}</small>`,
        k === 'buy' ? 'data-move="buy"' : `data-mode="${k}"`, !has(k))).join('')}</div>
      <div class="cat-row">${['bank','offer'].map(k => button(labels[k],`data-mode="${k}"`,!has(k))).join('')}
      ${action('end',labels.end,'gold')}</div>`;
  }

  function animateChanges(before, seats, previous) {
    // Keep the pieces inside the SVG: their artwork references its local sprite definitions.
    const scale = document.getElementById('catIsland').getScreenCTM()?.a;
    if (!scale) return;
    for (const el of table.querySelectorAll('[data-piece]')) {
      if (before[el.dataset.piece]) continue;
      const from = el.dataset.owner == null ? Object.entries(before).find(([k]) =>
        k.startsWith('robber:'))?.[1] : seats[el.dataset.owner];
      if (!from) continue;
      const to = el.getBoundingClientRect();
      const dx = (from.rect.x + from.rect.width/2 - to.x - to.width/2) / scale;
      const dy = (from.rect.y + from.rect.height/2 - to.y - to.height/2) / scale;
      el.animate([{transform:`translate(${dx}px,${dy}px)`}, {transform:'translate(0,0)'}],
        {duration:430, easing:'cubic-bezier(.25,.8,.25,1)'});
    }
    for (const el of table.querySelectorAll('.cat-seat b')) {
      const i = el.parentElement.dataset.seat;
      if (previous.players[i].points === board.players[i].points) continue;
      el.animate([{transform:'scale(1.4)',color:'white'}, {transform:'scale(1)'}], 500);
    }
  }

  function render() {
    const b = board;
    const previous = lastRendered;
    lastRendered = b;
    const dice = (b.dice || []).map((n,i) =>
      `<i aria-label="${n}" class="cat-die" style="background-position:${n*100/6}% ${i*50}%"></i>`).join('');
    const who = b.actor == null ? '' : `${b.can_act ? 'You' : escape(b.players[b.actor].name)} · `;
    turn.innerHTML = dice + (b.phase === 'game_end' ? `${escape(b.players[b.winner].name)} wins!` :
      who + (b.prompt || 'Gather 3–4 players'));
    if (b.phase === 'lobby') {
      table.innerHTML = lobby(b);
      return;
    }
    const options = b.options.map(o => o.id);
    const again = b.phase === 'game_end' ? button('Rematch','id="catRematch" data-lobby="rematch"',false,'gold') : '';
    const animate = previous?.buildings && previous.revision < b.revision && !FX.reduced();
    const before = animate && FX.snap('#catIsland [data-piece]', 'data-piece');
    const seatsBefore = animate && FX.snap('#catan [data-seat]', 'data-seat');
    table.innerHTML = `<div class="cat-layout">
      <div class="cat-map">${island(b,options)}</div>
      <div class="cat-panel">
        ${!b.is_player && !window.__TV ? '<p class="lobby-note">Spectating · view only</p>' : ''}
        ${controls(b,options)}${again}${hand(b,options)}${seats(b)}
        <div class="cat-stock">Bank ${resources.map((r,i) => `${icon(i)}${b.bank[r]}`).join(' ')} ${icon(1,2)}${b.deck_count}</div>
        <div class="cat-log">${b.log.slice(-4).reverse().map(e => `<div>${escape(e)}</div>`).join('')}</div>
      </div></div>`;
    if (animate) animateChanges(before, seatsBefore, previous);
  }

  function setBoard(b) {
    board = b;
    mode = b.can_act && ({setup:'settle', setup_road:'road', roads:'road',
                           robber:'robber', discard:'discard'})[b.phase] || '';
    selected = '';
  }

  function show(b) {
    const sig = JSON.stringify(b);
    if (signature === sig) return;
    setBoard(b);
    render();
    signature = sig;
  }

  function post(url, body) {
    return window.apiJson(url, {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({...body,init_data:tg.init})});
  }

  async function move(action, extra) {
    if (busy || replay) return;
    busy = true;
    request++;
    error.textContent = '';
    try {
      const result = await post('/api/catan/move', {chat_id:board.chat_id,revision:board.revision,action,...extra});
      if (result.error) error.textContent = result.error;
      if (result.npc_replay && result.game) {
        signature = '';
        window.NPC_REPLAY.play(result.npc_replay,result.game,{
          setBoard, render, maxTotalMs:5000,
          onStart:() => { replay = true; },
          onDone:() => {
            replay = false;
            signature = JSON.stringify(result.game);
            window.showFlip7Turn?.(result.game);
          }
        });
      } else if (result.game) show(result.game);
    } catch (_) {
      error.textContent = 'Move not confirmed. Checking the board…';
    } finally {
      busy = false;
      schedule(2000);
    }
  }

  panel.addEventListener('click', e => {
    const el = e.target.closest('[data-place],button');
    if (!el || busy || replay || el.disabled) return;
    const data = el.dataset;
    if (data.lobby) move(data.lobby);
    else if (data.move) move('act',{choice:data.move});
    else if (data.place || 'mode' in data) {
      selected = data.place || '';
      if ('mode' in data) mode = data.mode;
      render();
      if (data.mode && ['city','road','settle'].includes(data.mode))
        document.getElementById('catIsland').scrollIntoView({block:'center'});
    }
  });
  panel.addEventListener('keydown', e => {
    if (e.target.matches('[data-place]') && ['Enter',' '].includes(e.key)) {
      e.preventDefault();
      e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}));
    }
  });
  panel.addEventListener('submit', e => {
    e.preventDefault();
    const data = new FormData(e.target);
    const counts = key => Object.fromEntries(resources.map(r =>
      [r,Number(data.get(key+'-'+r))]).filter(([,n]) => n > 0));
    move('act',{choice:mode,to:Number(data.get('to')),give:counts('give'),want:counts('want')});
  });

  function schedule(delay) {
    clearTimeout(timer);
    timer = setTimeout(load,delay);
  }

  async function load() {
    if (!tg.id) {
      turn.textContent = 'Open Catan from Telegram with /catan.';
      return;
    }
    if (busy || replay) return schedule(1500);
    const seq = ++request;
    if (!board) turn.textContent = 'Catan — caricamento…';
    const auth = 'init_data='+encodeURIComponent(tg.init);
    const chat = board?.chat_id || route.slice(5) || query.get('chat_id');
    try {
      let next;
      if (!chat) {
        const mine = await window.apiJson('/api/catan/mygames?'+auth).catch(() => ({}));
        next = mine.games?.find(g => g.phase !== 'game_end') || mine.games?.[0];
      }
      if (!next && (chat || tg.chat_instance)) {
        const id = chat || tg.chat_instance;
        const result = await window.apiJson('/api/catan/game?chat_id='+encodeURIComponent(id)+'&'+auth);
        next = result.game;
        if (!next && !board && !result.error)
          next = (await post('/api/catan/create',{chat_id:id})).game;
      }
      if (seq !== request) return;
      if (!next) {
        if (!chat && !tg.chat_instance) {
          turn.textContent = 'Send /catan in a chat to start.';
          return;
        }
        throw new Error();
      }
      show(next);
      schedule(2500);
    } catch (_) {
      if (seq !== request) return;
      if (!board) turn.textContent = 'Catan — caricamento… riprovo tra pochi secondi.';
      schedule(window.retryMs(retry));
    }
  }
  load();
})();
