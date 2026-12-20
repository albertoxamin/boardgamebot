// Shared NPC replay ticks (Yahtzee prototype 50ce78c, lifted here when
// Popcorn and Artichokes adopted it). The server already played the
// NPC turn; the move response carries board snapshots taken after
// each NPC action (npc_replay, last frame == game). This steps
// through them at TICK_MS a frame so the turn reads as a turn, not a
// jump cut. A tap anywhere skips to the final state.
//
// Per-game hooks: setBoard(board) stores the frame to render,
// render() draws it, onStart/onDone bracket the replay (the game
// sets its replaying flag there: input locked, poll suppressed,
// title names the NPC). No frames -> the game never calls play and
// behaves exactly as before. Wrapped in an IIFE with no top-level
// functions: game scripts share one page and must not collide
// (FB-0184).
window.NPC_REPLAY = (function () {
  var TICK_MS = 700; // NPC replay tick pacing
  function play(frames, finalBoard, hooks) {
    var i = 0, timer = null, done = false;
    function finish() {
      if (done) return;
      done = true;
      if (timer) clearInterval(timer);
      timer = null;
      document.removeEventListener('click', skip, true);
      hooks.setBoard(finalBoard);
      if (hooks.onDone) hooks.onDone();
      hooks.render();
    }
    function skip(e) {
      // The skipping tap must not also land on the board underneath
      // (a card, a button) once the final state renders.
      e.stopPropagation();
      e.preventDefault();
      finish();
    }
    if (hooks.onStart) hooks.onStart();
    document.addEventListener('click', skip, true);
    hooks.setBoard(frames[0]);
    hooks.render();
    timer = setInterval(function () {
      i++;
      if (i >= frames.length) { finish(); return; }
      hooks.setBoard(frames[i]);
      hooks.render();
    }, TICK_MS);
    return finish;
  }
  return { TICK_MS: TICK_MS, play: play };
})();
