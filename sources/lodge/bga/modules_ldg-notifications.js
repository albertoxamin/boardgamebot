/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Lodge implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * ldg-notifications.js
 *
 * Notification handlers
 */

LDG = Object.assign(LDG, {

  setupNotifications: () => {
    [
      'notifyDebug', 'notifyUpdate', 'notifyScoreSheet', 'notifyPrivate', 'notifySetOptions', 'notifyUndo',
    ].forEach(notification => dojo.subscribe(notification, LDG, notification));
    [
      ['notifyUpdate'],
    ].forEach(([notification, delay]) => LDG.notifqueue.setSynchronous(notification, delay));
  },

  // Begin boilerplate notifications

  notifyDebug: ({ args }) => {
    console.log('notifyDebug()');
    console.dir(args);
  },

  notifyPrivate: ({ args: { player } }) => {
    LDG.updatePlayer(LDG.playerId, player);
    LDG.renderPlayer(LDG.playerId, true);
    LDG.resetTitleBar();
  },

  notifyScoreSheet: ({ args: scoreSheet }) => {
    const { rows, title, titleParams } = scoreSheet;
    LDG.scoreSheet = scoreSheet;
    const delay = LDG.displayScoreSheet(rows, title, titleParams, 1000, true);
    let timer = setTimeout(() => {
      timer = null;
      LDG.notifqueue.setSynchronousDuration(0);
    }, delay);
    setTimeout(() => {
      const closeEl = document.getElementById('popin_ssn-scoreSheet_close');
      if (!closeEl) {
        return;
      }
      closeEl.addEventListener('click', () => {
        if (timer) {
          clearTimeout(timer);
          LDG.notifqueue.setSynchronousDuration(0);
        }
      });
    }, 50);
  },

  notifySetOptions: ({ args: { options } }) => {
    LDG.player.options = options;
    LDG.renderPlayer(LDG.playerId, true);
    LDG.renderBoard(true);
  },

  notifyUndo: ({ args: { undoAvail } }) => {
    LDG.board.undoAvail = undoAvail;
    LDG.resetTitleBar();
  },

  notifyUpdate: ({ args: { players, board, activePlayerId } }) => {
    if (board) {
      LDG.board = board;
    }
    if (LDG.stateName === 'stateSetupFaction') {
      players && players[activePlayerId] && LDG.updatePlayer(+activePlayerId, players[activePlayerId]);
    } else {
      players && Object.keys(players).forEach(playerId => LDG.updatePlayer(+playerId, players[playerId]));
    }
    if (!activePlayerId || +activePlayerId === LDG.playerId || LDG.stateName === 'stateSetupFaction') {
      LDG.resetTitleBar();
    }
    LDG.renderBoard(true);
    if (!LDG.showAnimations()) {
      LDG.notifqueue.setSynchronousDuration(0);
      return;
    }
    const checkFinished = () => {
      if (document.querySelector('.ldg-animating')) {
        setTimeout(checkFinished, 100);
        return;
      }
      LDG.notifqueue.setSynchronousDuration(0);
    };
    setTimeout(checkFinished, 400);
  },

  // End boilerplate notifications
});
