/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Harvest implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * hrv-notifications.js
 *
 * Notification handlers
 */

HRV = Object.assign(HRV, {

  setupNotifications: () => {
    [
      'notifyDebug', 'notifyUpdate', 'notifyScoreSheet', 'notifyPrivate', 'notifySetOptions', 'notifyUndo',
      'notifyRoll', 'notifyHarvest'
    ].forEach(notification => dojo.subscribe(notification, HRV, notification));
    [
      ['notifyDebug', 100],
      ['notifyRoll', 800],
      ['notifyUpdate', 800],
    ].forEach(([notification, delay]) => HRV.notifqueue.setSynchronous(notification, delay));
    dojo.subscribe('loadBug', HRV, ({ args: { urls } }) => {
      const fetchNextUrl = () => {
        HRV.ajaxcall(urls.shift(), { lock: true, }, HRV, () => {
              if (urls.length > 1) {
                fetchNextUrl();
                return;
              }
              // except the last one, clearing php cache
              dojo.xhrGet({
                url: urls.shift(),
                headers: { 'X-Request-Token': bgaConfig.requestToken },
                load: () => window.location.reload(),
                handleAs: 'text',
                error: (error) => console.log('Error while loading: ', error),
              });
            },
            (error) => console.log('=> Error', error));
      };
      fetchNextUrl();
    });
  },

  notifyRoll: ({ args: { val } }) => {
    HRV.rollDie(val);
  },

  notifyHarvest: ({ args, args: { activePlayerId } }) => {
    if (HRV.players[activePlayerId] && !HRV.instantaneousMode) {
      const delay = HRV.animateHarvest(activePlayerId);
      setTimeout(() => HRV.notifyUpdate({ args }), delay + 300);
      HRV.notifqueue.setSynchronousDuration(delay + 300);
    } else {
      HRV.notifqueue.setSynchronousDuration(0);
    }
  },

  // Begin boilerplate notifications

  notifyDebug: ({ args }) => {
    console.log('notifyDebug()');
    console.dir(args);
  },

  notifyPrivate: ({ args: { player } }) => {
    HRV.updatePlayer(HRV.playerId, player);
    HRV.renderPlayer();
    HRV.resetTitleBar();
  },

  notifyScoreSheet: ({ args: scoreSheet }) => {
    const { rows, title, titleParams } = scoreSheet;
    HRV.scoreSheet = scoreSheet;
    const delay = HRV.displayScoreSheet(rows, title, titleParams, 1000, true);
    let timer = setTimeout(() => {
      timer = null;
      HRV.notifqueue.setSynchronousDuration(0);
    }, delay);
    setTimeout(() => {
      const closeEl = document.getElementById('popin_hrv-scoreSheet_close');
      if (!closeEl) {
        return;
      }
      closeEl.addEventListener('click', () => {
        if (timer) {
          clearTimeout(timer);
          HRV.notifqueue.setSynchronousDuration(0);
        }
      });
    }, 50);
  },

  notifySetOptions: ({ args: { options } }) => {
    HRV.player.options = options;
    HRV.renderPlayer();
    HRV.renderBoard();
  },

  notifyUndo: ({ args: { undoAvail } }) => {
    HRV.board.thisTurn.undoAvail = undoAvail;
    HRV.resetTitleBar();
  },

  notifyUpdate: ({ args: { players, board, activePlayerId } }) => {
    if (board) {
      HRV.board = board;
      HRV.renderBoard();
    }
    if (HRV.stateName === 'stateSetupChoose') {
      players && players[activePlayerId] && HRV.updatePlayer(+activePlayerId, players[activePlayerId]);
    } else {
      players && Object.keys(players).forEach(playerId => HRV.updatePlayer(+playerId, players[playerId]));
    }
    if (!activePlayerId || +activePlayerId === HRV.playerId) {
      HRV.resetTitleBar();
    }
    if (!HRV.instantaneousMode) {
      setTimeout(HRV.renderBoard, 100);
    }
  },

  // End boilerplate notifications
});
