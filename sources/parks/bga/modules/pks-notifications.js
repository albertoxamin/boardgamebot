/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Parks implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * pks-notifications.js
 *
 * Notification handlers
 */

PKS = Object.assign(PKS, {

  setupNotifications: () => {
    [
      'notifyDebug', 'notifyUpdate', 'notifyScoreSheet', 'notifyPrivate', 'notifySetOptions', 'notifyUndo',
      'notifyRoll', 'notifyMove', 'notifyRscGain',
    ].forEach(notification => dojo.subscribe(notification, PKS, notification));
    [
      ['notifyMove'],
      ['notifyRscGain'],
      ['notifyUpdate', 400],
      ['notifyRoll', 3000],
    ].forEach(([notification, delay]) => PKS.notifqueue.setSynchronous(notification, delay));
  },

  notifyRoll: ({ args: { val } }) => {
    if (PKS.instantaneousMode) {
      return;
    }
    PKS.rollDie(val);
  },

  notifyMove: ({ args: { fromIdx, toIdx, playerId } }) => {
    const fromEl = document.getElementById(`pks-site${fromIdx}`);
    const toEl = document.getElementById(`pks-site${toIdx}`);
    if (!fromEl || !toEl) {
      PKS.notifqueue.setSynchronousDuration(0);
      return;
    }
    const hiker1El = document.querySelector(`#pks-hiker${PKS.getPlayerColorIndex(playerId)}-0`);
    const hiker2El = document.querySelector(`#pks-hiker${PKS.getPlayerColorIndex(playerId)}-1`);
    let hikerEl = fromEl.querySelector(`#pks-hiker${PKS.getPlayerColorIndex(playerId)}-1`);
    if (!hikerEl) {
      hikerEl = fromEl.querySelector(`#pks-hiker${PKS.getPlayerColorIndex(playerId)}-0`);
      if (!hikerEl) {
        PKS.notifqueue.setSynchronousDuration(0);
        return;
      }
    }
    if (hikerEl === hiker1El && hiker2El && +(hiker2El.parentElement.id.replace(/\D/g, '')) < toIdx) {
      hiker1El.id = `pks-hiker${PKS.getPlayerColorIndex(playerId)}-1`;
      hiker2El.id = `pks-hiker${PKS.getPlayerColorIndex(playerId)}-0`;
    }
    PKS.cleanUp();
    if (PKS.instantaneousMode || hikerEl.parentElement === toEl) {
      PKS.notifqueue.setSynchronousDuration(0);
      return;
    }
    hikerEl.style.transform = 'scale(1.2)';
    PKS.playSound('steps');
    PKS.slideElementOver(hikerEl, `pks-site${toIdx}`, 150, 600, 0, () => hikerEl.style.transform = '');
    PKS.notifqueue.setSynchronousDuration(800);
  },

  notifyRscGain: ({ args: { playerId, rsc = {}, isGain } }) => {
    let delay = 0;
    const backpackId = `pks-resources${playerId}-backpack`;
    const backpackEl = document.getElementById(backpackId);
    if (PKS.instantaneousMode || !backpackEl) {
      PKS.notifqueue.setSynchronousDuration(0);
      return;
    }
    const rscIdx = [0, 1, 2, 3, 4, 5].map((rscId) => backpackEl.querySelectorAll(`.pks-icon-rsc${rscId}`).length);
    Object.entries(rsc).forEach(([rscId, qty]) => {
      if (!qty || +rscId < 1 || +rscId > PKS.RSC_WILD) {
        return;
      }
      for (let i = 0; i < Math.abs(+qty); ++i) {
        if (isGain) {
          PKS.slideElementOver(PKS.createEl(['pks-icon', 'pks-icon-rsc', `pks-icon-rsc${rscId}`], `${backpackId}-rsc${rscId}-${rscIdx[rscId]}`),
              backpackEl, delay, 600);
          rscIdx[rscId]++;
          PKS.players[playerId].rsc[rscId]++;
        } else {
          rscIdx[rscId]--;
          PKS.players[playerId].rsc[rscId]--;
          PKS.slideElementOver(`${backpackId}-rsc${rscId}-${rscIdx[rscId]}`, 'pks-offscreen', delay, 600, 1);
        }
        delay += 150;
      }
      delay += 500;
    });
    PKS.notifqueue.setSynchronousDuration(delay);
  },

  // Begin boilerplate notifications

  notifyDebug: ({ args }) => {
    console.log('notifyDebug()');
    console.dir(args);
  },

  notifyPrivate: ({ args: { player } }) => {
    PKS.updatePlayer(PKS.playerId, player);
    PKS.renderPlayer(PKS.playerId, true);
    PKS.resetTitleBar();
  },

  notifyScoreSheet: ({ args: scoreSheet }) => {
    const { rows, title, titleParams } = scoreSheet;
    PKS.scoreSheet = scoreSheet;
    const delay = PKS.displayScoreSheet(rows, title, titleParams, 1000, true);
    let timer = setTimeout(() => {
      timer = null;
      PKS.notifqueue.setSynchronousDuration(0);
    }, delay);
    setTimeout(() => {
      const closeEl = document.getElementById('popin_pks-scoreSheet_close');
      if (!closeEl) {
        return;
      }
      closeEl.addEventListener('click', () => {
        if (timer) {
          clearTimeout(timer);
          PKS.notifqueue.setSynchronousDuration(0);
        }
      });
    }, 50);
  },

  notifySetOptions: ({ args: { options } }) => {
    PKS.player.options = options;
    PKS.renderPlayer(PKS.playerId, true);
    PKS.renderBoard(true);
  },

  notifyUndo: ({ args: { undoAvail } }) => {
    PKS.board.thisTurn.undoAvail = undoAvail;
    PKS.resetTitleBar();
  },

  notifyUpdate: ({ args: { players, board, activePlayerId } }) => {
    if (board) {
      PKS.board = board;
    }
    if (PKS.stateName === 'stateSetupChoose') {
      players && players[activePlayerId] && PKS.updatePlayer(+activePlayerId, players[activePlayerId]);
    } else {
      players && Object.keys(players).forEach(playerId => PKS.updatePlayer(+playerId, players[playerId]));
    }
    if (!activePlayerId || +activePlayerId === PKS.playerId) {
      PKS.resetTitleBar();
    }
    PKS.renderBoard(true);
  },

  // End boilerplate notifications
});
