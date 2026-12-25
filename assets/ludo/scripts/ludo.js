(() => {
  const $ = id => document.getElementById(id);
  const panel = $('ludo');
  const tg = tgInit();
  const query = new URLSearchParams(location.search);
  const route = query.get('app') || tg.start || '';
  if (!route.startsWith('ludo')) return;
  panel.classList.remove('hidden');
  $('synced').classList.add('hidden');
  document.body.classList.remove('f7-skeuo');
  guideKey = 'ludo';
  $('rulebookBtn').title = 'Open Ludo rules';

  const colors = {green:'#007437', yellow:'#ffcf20', blue:'#005ccd', red:'#cf2418'};
  const segment = [[5,8],[4,8],[3,8],[2,8],[1,8],[0,8],[0,7],
                   [0,6],[1,6],[2,6],[3,6],[4,6],[5,6]];
  const retry = {};
  let chat = route.slice(4) || query.get('chat_id') || tg.start.replace(/^ludo/, '');
  let board, drawn, timer, pending = false, generation = 0;

  // Rotate from green by the pawn's colour, not the occupied seat count.
  function cell(b, seat, pawn, distance) {
    let [x, y] = [2 + pawn % 2, 2 + Math.floor(pawn / 2)];
    let turns = ['green','yellow','blue','red'].indexOf(b.players[seat].color);
    if (distance === b.finish) {
      // Three along the base and one near the tip of the home triangle.
      [x, y] = pawn === 3 ? [6.4, 7] : [5.83, 6.4 + pawn * .6];
    } else if (distance >= b.finish - 5) {
      [x, y] = [6 + distance - b.finish, 7];
    } else if (distance >= 0) {
      const square = 8 + distance;
      turns = (turns + Math.floor(square / 13)) % 4;
      [x, y] = segment[square % 13];
    }
    for (let i = 0; i < turns; i++) [x, y] = [14 - y, x];
    return [x, y];
  }

  function pieces(b) {
    const groups = new Map();
    b.players.forEach((p, seat) => p.pawns.forEach((pos, pawn) => {
      const [x, y] = cell(b, seat, pawn, pos);
      const key = x + ',' + y;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push({x, y, seat, pawn, color:p.color});
    }));
    const html = [];
    groups.forEach(group => group.forEach(({x, y, seat, pawn, color}, i) => {
      const movable = b.can_act && b.actor === seat && b.moves.some(m => m.pawn === pawn);
      const tag = movable ? 'button' : 'span';
      const action = movable ? `data-lu="move" data-pawn="${pawn}"` : '';
      const home = b.players[seat].pawns[pawn] === b.finish;
      const stack = group.length > 1;
      const dx = stack ? (i % 2 - .5) * .51 : 0;
      const dy = group.length > 2 ? (Math.floor(i / 2) - .5) * .51 : 0;
      const style = `left:${(x + .5 + dx) * 100 / 15}%;top:${(y + .5 + dy) * 100 / 15}%;` +
        `--pawn:${colors[color]};width:${stack || home ? 3.4 : 5.8}%;font-size:${stack || home ? 2.2 : 3.5}cqw`;
      html.push(`<${tag} class="lu-pawn lu-${color}" style="${style}" data-piece="${seat}-${pawn}"
        aria-label="${movable ? 'Move ' : ''}${color} pawn ${pawn + 1}" ${action}>${pawn + 1}</${tag}>`);
    }));
    return html.join('');
  }

  function drawBoard(b) {
    const grid = $('luBoard');
    const prev = drawn;
    const same = prev && prev.phase !== 'lobby' && prev.players.length === b.players.length;
    const markup = pieces(b);
    const snaps = same ? FX.snap('#luBoard [data-piece]', 'data-piece') : {};
    const rows = b.players.map((p, i) => ({...p, i}));
    if (b.phase === 'game_end') {
      rows.sort((a, b) => a.place - b.place);
    }
    $('luPlayers').innerHTML = rows.map(p => {
      const fresh = same && p.home > prev.players[p.i].home;
      const details = b.phase === 'game_end' ? ` · ${p.active} out · ${p.distance} steps` : '';
      return `<div class="lu-seat ${p.i === b.actor ? 'lu-active' : ''}" style="--pawn:${colors[p.color]}">
        <strong>${p.place ? '#' + p.place + ' ' : ''}${escapeHtml(p.name)}${b.me === p.i ? ' (you)' : ''}
        <small>${p.color} · home${details}</small></strong>
        <b id="luHome${p.i}" class="${fresh ? 'lu-score' : ''}">${p.home}/4</b></div>`;
    }).join('');
    // Keep destinations hidden during an optimistic flight, even if
    // the server confirms the same positions before the landing.
    if (same && markup === pieces(prev)) return;
    grid.innerHTML = markup;
    if (same) b.players.forEach((p, seat) => p.pawns.forEach((pos, i) => {
      if (pos === prev.players[seat].pawns[i]) return;
      const key = seat + '-' + i;
      const target = grid.querySelector(`[data-piece="${key}"]`);
      FX.flyTo(target, snaps[key], 380);
    }));
  }

  function controls(b) {
    if (!b.can_act || pending) return '';
    if (b.phase === 'play_on') {
      return '<button class="primary" data-lu="continue" id="luContinue">Keep playing</button>' +
        '<button data-lu="end">End now</button>';
    }
    if (!b.die) return '<button class="primary" data-lu="roll" id="luRoll">Roll die</button>';
    return b.moves.map(m => {
      const label = m.captures.length ? 'Capture ' + m.captures.length :
        m.dest === 0 ? 'Enter' : m.dest === b.finish ? 'Home!' : (b.finish - m.dest) + ' left';
      return `<button class="primary" data-lu="move" data-pawn="${m.pawn}">
        #${m.pawn + 1}<small>${label}</small></button>`;
    }).join('');
  }

  function render(b) {
    const lobby = b.phase === 'lobby', end = b.phase === 'game_end';
    const full = b.players.length >= b.max_players;
    $('luJoin').classList.toggle('hidden', !lobby || b.is_player || full);
    $('luNpc').classList.toggle('hidden', !lobby || full);
    $('luStart').classList.toggle('hidden', !lobby || !b.is_player);
    $('luRematch').classList.toggle('hidden', !end);
    $('luActions').innerHTML = controls(b);
    $('luLog').textContent = (b.log || []).slice().reverse().join('\n');
    if (lobby) {
      $('luBoard').replaceChildren();
      $('luPlayers').replaceChildren();
      $('luTurn').innerHTML =
        '<img id="luBanner" alt="Ludo" src="/assets/ludo/images/banner.webp">' +
        'Race around all four arms, even with two players. Roll a six to enter and roll again.' +
        seatLobby('lu', b, 2);
    } else {
      const roll = b.last_roll;
      const face = roll ? roll.value : 0;
      const actor = b.players[b.actor];
      const winner = b.players.find(p => p.user_id === b.winner_id);
      const choosing = b.phase === 'play_on';
      const title = end || choosing ? escapeHtml(winner.name) + ' wins!' :
        b.can_act ? (b.die ? 'Tap a highlighted pawn' : 'Roll the die') :
        escapeHtml(actor.name) + (b.die ? ' is choosing a pawn' : ' to roll');
      const tip = choosing ? (b.can_act ? 'Play for the remaining places?' : 'Waiting for players to decide') :
        end ? 'Final standings' : pending ? 'Playing…' : b.die === 6 ? 'Enter or move six, then roll again' :
        b.die ? `Move ${face} · exact roll to finish` :
        roll ? escapeHtml(b.players[roll.seat].name) + ' rolled ' + face : 'Roll a six to leave the yard';
      const rolled = drawn && roll && (!drawn.last_roll || drawn.last_roll.seat !== roll.seat ||
        drawn.last_roll.value !== face || (!drawn.die && b.die));
      $('luTurn').innerHTML = `<div id="luPlay"><span role="img" aria-label="Die: ${face || 'not rolled'}"
        class="lu-die ${rolled ? 'lu-rolling' : ''}" style="background-position:${face * 100 / 6}% 0"></span>
        <div>${title}<small>${tip}</small></div></div>`;
      drawBoard(b);
    }
    drawn = b;
  }

  const auth = 'init_data=' + encodeURIComponent(tg.init);
  const getBoard = () => window.apiJson('/api/ludo/game?chat_id=' + encodeURIComponent(chat) + '&' + auth);
  const post = (path, body) => window.apiJson(path, {
    method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({...body, chat_id:chat, init_data:tg.init})
  });

  function schedule(delay = 3000) {
    clearTimeout(timer);
    timer = setTimeout(load, delay);
  }

  async function load() {
    if (pending) return;
    const request = generation;
    if (!tg.id) {
      $('luTurn').textContent = 'Open Ludo from the bot in Telegram.';
      return;
    }
    try {
      let result;
      if (!chat) {
        const mine = await window.apiJson('/api/ludo/mygames?' + auth).catch(() => ({}));
        const pick = mine.games?.find(g => g.phase !== 'game_end') || mine.games?.[0];
        chat = pick?.chat_id || tg.id;
        if (pick) result = {game:pick};
      }
      result = result || await getBoard();
      if (request !== generation) return;
      if (!board && !result.game && !result.error) result = await post('/api/ludo/create', {});
      if (result.error) {
        $('luTurn').textContent = result.error + (result.retry ? ' Retrying…' : '');
        $('luBoard').replaceChildren();
        $('luActions').replaceChildren();
        $('luPlayers').replaceChildren();
        $('luLog').textContent = '';
        panel.querySelectorAll('button[data-lu]').forEach(el => el.classList.add('hidden'));
        board = drawn = null;
        window.showFlip7Turn?.(null);
        if (result.retry) schedule(window.retryMs(retry));
        return;
      }
      if (!result.game) throw new Error('Missing game');
      $('luError').textContent = '';
      if (JSON.stringify(board) !== JSON.stringify(result.game)) render(result.game);
      board = result.game;
      chat = board.chat_id;
      schedule();
    } catch (e) {
      if (request !== generation) return;
      $('luError').textContent = 'Ludo — caricamento… riprovo tra pochi secondi.';
      schedule(window.retryMs(retry));
    }
  }

  function finish(b) {
    pending = false;
    panel.removeAttribute('aria-busy');
    board = b;
    render(b);
    schedule();
  }

  async function play(action, pawn) {
    if (pending || !board) return;
    pending = true;
    generation++;
    clearTimeout(timer);
    $('luError').textContent = '';
    if (action === 'roll') panel.setAttribute('aria-busy', 'true');
    try {
      const move = action === 'move' && board.moves.find(m => m.pawn === pawn);
      if (move && move.dest !== board.finish) {
        const preview = JSON.parse(JSON.stringify(board));
        preview.can_act = false;
        preview.players[board.me].pawns[pawn] = move.dest;
        move.captures.forEach(([seat, i]) => { preview.players[seat].pawns[i] = -1; });
        drawBoard(preview);
        drawn = preview;
      }
      const r = await post('/api/ludo/move', {action, pawn});
      panel.removeAttribute('aria-busy');
      if (!r.ok || !r.game) throw new Error(r.error || 'Move not confirmed');
      if (r.npc_replay?.length) {
        let frame;
        window.NPC_REPLAY.play(r.npc_replay, r.game, {
          onStart:() => panel.classList.add('replaying'),
          setBoard:b => { frame = b; },
          render:() => render(frame),
          onDone:() => {
            panel.classList.remove('replaying');
            pending = false;
            board = r.game;
            schedule();
          },
          maxTotalMs:5600
        });
      } else finish(r.game);
    } catch (e) {
      finish(board);
      $('luError').textContent = e.message + ' — refreshing…';
      schedule(900);
    }
  }

  panel.addEventListener('click', e => {
    const button = e.target.closest('button[data-lu]');
    if (button) play(button.dataset.lu, Number(button.dataset.pawn));
  });
  $('luTurn').textContent = 'Ludo — caricamento…';
  load();
})();
