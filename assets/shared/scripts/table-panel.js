// Compact seats until cards are dealt. Keep the engine's seat indices
// (targets and flight snapshots use them) even when showing my hand first.
window.renderTablePanel = function (prefix, b, renderSeat, actions, {
  replaying, min = 2, max = 4, startBlock = ''
}) {
  const el = suffix => document.getElementById(prefix + suffix);
  const lobby = b.phase === 'lobby';
  const count = b.players.length;
  const capacity = b.max_players || max;
  const full = count >= capacity;
  const solo = min === 1 && count === 1;
  const seated = b.is_player;
  el('Join').classList.toggle('hidden', !lobby || seated || full);
  el('Npc').classList.toggle('hidden', !lobby || !seated || full);
  el('Start').classList.toggle('hidden', !lobby || !seated);
  el('Start').disabled = count < min || !!startBlock;
  el('Start').textContent = solo ? 'Start solo' : 'Start game';
  el('Rematch').classList.toggle('hidden',
    b.phase !== 'game_end' || !seated || replaying);
  el('Turn').parentElement.querySelectorAll('[id$="HowTo"],[id*="Rulebook"]')
    .forEach(button => button.classList.remove('hidden'));

  if (lobby) {
    const note = !seated ? (full ? 'Table full' : 'Join to play')
      : startBlock || (count < min ? 'Invite a friend or add an NPC'
        : solo ? 'Play solo or add players' : 'Ready to start');
    actions = `<div class="table-ready"><b>${escapeHtml(note)}</b>` +
      `<span>${count} / ${capacity} seats</span></div>`;
    el('Players').innerHTML = b.players.map((p, i) =>
      `<div class="table-seat"><b>${escapeHtml(p.name)}</b>` +
      (seated && i === b.me ? '<span>You</span>' :
        p.npc ? '<span>NPC</span>' : '') + '</div>').join('');
  } else {
    const seats = b.players.map((p, i) => i);
    if (seated && b.me > 0) seats.unshift(...seats.splice(b.me, 1));
    el('Players').innerHTML = seats.map(i => renderSeat(b, b.players[i], i)).join('');
  }
  el('Actions').innerHTML = actions;
  el('Log').textContent = (b.log || b.events || []).join('\n');
};
