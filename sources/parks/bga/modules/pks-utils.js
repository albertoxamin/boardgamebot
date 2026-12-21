// noinspection JSUnusedGlobalSymbols,DuplicatedCode

/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Parks implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * pks-utils.js
 *
 * Utility functions
 */

PKS = Object.assign(PKS, {

  buttonIndex: 0,
  logIndex: 0,
  removalTimeout: null,
  removalTimestamp: 0,
  buttonQueue: [],

  arraySum: (array) => array.reduce((a, b) => a + b, 0),

  getMoveNumber: () => {
    const moveIds = Object.values(PKS.log_to_move_id || []);
    if (moveIds.length === 0) {
      return 0;
    }
    return moveIds[moveIds.length - 1];
  },

  showAlphaDialog: () => {
    const showDialog = () => {
      const body = `
<p>
  Thank you for participating in the alpha testing group to help identify remaining bugs and improve the game.
  If you find something strange, please do the following:
</p>
<ul class="pks-bullet-list">
  <li>
    Ask other players at your table for their opinions, especially if you are unfamiliar with the rules.
    For rules violations, please double-check the rulebook to ensure that it’s really a rules problem.
  </li>
  <li>
    If possible, try to pinpoint the exact sequence of actions to create the problem.
    If you restart the sequence or refresh your browser, which sequence of buttons/clicks are required to produce the problem?
  </li>
  <li>
    Take screenshots of the situation to help explain the problem and upload them to an image hosting service. (You can use
    <a href="https://imgpile.com">imgpile</a> without creating an account.)
  </li>
  <li>
    <b>ALWAYS</b> report the <b>move number</b> in your bug report. It can be found at the top left of the window near the game progression.
    (On mobile, you may need to rotate to landscape in order to see the move number.)
  </li>
  <li>
    <b>ALWAYS</b> report the <b>exact error message</b> if one is given.
  </li>
  <li>
    Before filing a new bug report, check if another bug report might be related to yours.
    Reports with multiple votes are prioritized and easier to resolve than multiple scattered reports.
  </li>
</ul>`;
      PKS.openDialog(`${PKS.game_name_displayed} is in alpha`, body, 'pks-alphaDialog');
    };

    const moveNumber = PKS.getMoveNumber();

    if (!PKS.players[PKS.playerId] || moveNumber > Object.keys(PKS.players).length * 3 || !PKS.gameisalpha || window.g_gamelogs) {
      // Don't show the dialog for spectators or after the first round of moves
      return;
    }

    showDialog();
  },

  forceRenders: () => {
    if (PKS.renderTimeout.board) {
      PKS.renderBoard();
    }
    PKS.playerList.forEach((playerId) => PKS.renderTimeout[playerId] && PKS._renderPlayer(playerId));
    if (PKS.renderTimeout.automa) {
      PKS.renderAutoma();
    }
  },

  renderBoard: (delay = false) => {
    if (PKS.renderTimeout.board) {
      clearTimeout(PKS.renderTimeout.board);
      PKS.renderTimeout.board = 0;
    }
    if (!delay) {
      PKS._renderBoard();
      return;
    }
    PKS.renderTimeout.board = setTimeout(() => PKS._renderBoard(), 20);
  },

  renderPlayer: (playerId = PKS.playerId, delay = false) => {
    if (playerId === true) {
      delay = true;
      playerId = PKS.playerId;
    }
    const player = PKS.players[playerId];
    const playerBlockEl = document.getElementById('overall_player_board_' + playerId);
    if (!player || !playerBlockEl) {
      return;
    }
    if (PKS.renderTimeout[playerId]) {
      clearTimeout(PKS.renderTimeout[playerId]);
      PKS.renderTimeout[playerId] = 0;
    }
    if (!delay) {
      PKS._renderPlayer(playerId);
      return;
    }
    PKS.renderTimeout[playerId] = setTimeout(() => PKS._renderPlayer(playerId), 20);
  },

  scheduleRemoval: (delay = 0) => {
    const removeElements = () => {
      document.querySelectorAll('.pks-removeMe,.pks-slideMe').forEach(el => {
        if (el.dataset.removeto) {
          PKS.slideElementOver(el, el.dataset.removeto, 0, 500, 1);
        } else if (el.classList.contains('pks-card') || el.classList.contains('pks-slideMe')) {
          PKS.slideElementOver(el, 'pks-offscreen', 0, 500, 1);
        } else {
          el.remove();
        }
      });
      PKS.removalTimeout = null;
    };
    const newTimestamp = +(new Date()) + delay;
    if (PKS.removalTimeout) {
      if (newTimestamp < PKS.removalTimestamp) {
        return;
      }
      clearTimeout(PKS.removalTimeout);
    }
    PKS.removalTimestamp = newTimestamp;
    PKS.removalTimeout = setTimeout(removeElements, delay + 50);
  },

  capitalize: (str) => str.charAt(0).toLocaleUpperCase() + str.substring(1),

  error: (msg, params) => {
    gameui.showMessage(PKS.translate(dojo.string.substitute(msg, params)), 'error');
  },

  warn: (msg, params) => {
    gameui.showMessage(PKS.translate(dojo.string.substitute(msg, params)), 'warning');
  },

  showAnimations: () => PKS.setupComplete && !PKS.instantaneousMode,

  slideElementFrom: (el, fromParent, toParent, delay = 100, duration = 750, remove = 0, cb = null) => {
    if (!el || !fromParent || !toParent) {
      return;
    } else if (typeof el === 'string') {
      return PKS.slideElementFrom(document.getElementById(el), fromParent, toParent, delay, duration, remove, cb);
    } else if (typeof fromParent === 'string') {
      return PKS.slideElementFrom(el, document.getElementById(fromParent), toParent, delay, duration, remove, cb);
    } else if (typeof toParent === 'string') {
      return PKS.slideElementFrom(el, fromParent, document.getElementById(toParent), delay, duration, remove, cb);
    }

    const cb2 = (el) => {
      el && (el.style.position = 'relative');
      cb && cb(el);
    };

    if (!PKS.showAnimations()) {
      duration = 0;
      delay = 0;
    }

    setTimeout(() => {
      const overEl = document.getElementById('pks-overlay');
      overEl.append(el);
      el.style.position = 'absolute';
      el.style.left = '0';
      el.style.top = '0';

      const fromRect = PKS.getBoundingClientRectIgnoreZoom(fromParent);
      const elRect = PKS.getBoundingClientRectIgnoreZoom(el);

      const fromCenter = [fromRect.x + fromRect.width / 2, fromRect.y + fromRect.height / 2];
      const elCenter = [elRect.x + elRect.width / 2, elRect.y + elRect.height / 2];

      el.style.left = (fromCenter[0] - elCenter[0]) + 'px';
      el.style.top = (fromCenter[1] - elCenter[1]) + 'px';
      PKS.slideElementOver(el, toParent, 0, duration, remove, cb2);
    }, delay);
  },

  slideElementOver: (el, newParent, delay = 100, duration = 750, remove = 0, cb = null) => {
    const addToNewParent = (el) => typeof newParent === 'function' ? newParent(el) : newParent.append(el);
    if (!el || !newParent) {
      return;
    } else if (typeof el === 'string') {
      return PKS.slideElementOver(document.getElementById(el), newParent, delay, duration, remove, cb);
    } else if (typeof newParent === 'string') {
      return PKS.slideElementOver(el, document.getElementById(newParent), delay, duration, remove, cb);
    } else if (!el.parentElement) {
      addToNewParent(el);
      return;
    } else if (el.parentElement === newParent) {
      return;
    }
    el.classList.remove('pks-removeMe', 'pks-slideMe');

    if (typeof newParent !== 'function' && newParent.offsetParent === null && newParent.id !== 'pks-offscreen' || !PKS.showAnimations()) {
      // Parent is invisible or we're not animating right now
      if (remove) {
        el.remove();
        cb && cb();
        return;
      }
      addToNewParent(el);
      cb && cb();
      return;
    }

    const projectElement = (el) => {
      const overEl = document.getElementById('pks-overlay');
      let parentEl = el.parentElement;
      const elRect = PKS.getBoundingClientRectIgnoreZoom(el);

      const centerY = elRect.y + elRect.height / 2;
      const centerX = elRect.x + elRect.width / 2;

      let cloneEl = el.cloneNode(true);
      cloneEl.id = '';

      let fullMatrix = window.getComputedStyle(el).transform;
      if (fullMatrix === 'none') {
        fullMatrix = '';
      }
      while (parentEl !== overEl.parentElement && parentEl !== null) {
        const matrix = window.getComputedStyle(parentEl).transform;

        if (matrix && matrix !== 'none') {
          fullMatrix += ' ' + matrix;
        }
        parentEl = parentEl.parentElement;
      }

      // Doing this now means I can use getBoundingClientRect
      overEl.appendChild(cloneEl);
      cloneEl.style.position = 'absolute';
      cloneEl.style.transformOrigin = 'center';
      cloneEl.style.transform = fullMatrix;
      cloneEl.style.top = '';
      cloneEl.style.left = '';

      const cloneRect = PKS.getBoundingClientRectIgnoreZoom(cloneEl);

      // centerX/Y is where the center point must be
      // I need to calculate the offset from top and left
      // Therefore I remove half of the dimensions + the existing offset
      const offsetY = centerY - cloneRect.height / 2 - cloneRect.y;
      const offsetX = centerX - cloneRect.width / 2 - cloneRect.x;

      cloneEl.remove();

      cloneEl = el.cloneNode(true);
      overEl.appendChild(cloneEl);
      cloneEl.id = '';
      cloneEl.style.position = 'absolute';
      cloneEl.style.transformOrigin = 'center';
      cloneEl.style.transform = fullMatrix;
      cloneEl.style.left = offsetX + 'px';
      cloneEl.style.top = offsetY + 'px';

      return cloneEl;
    };

    const cloneEl = projectElement(el);
    const zIndex = window.getComputedStyle(cloneEl).zIndex;
    if (zIndex === 'auto' || +zIndex < 10) {
      cloneEl.style.zIndex = '10';
    }
    el.style.opacity = '0';
    el.style.left = '';
    el.style.top = '';

    const srcCloneEl = el.cloneNode(true);
    srcCloneEl.id = '';
    srcCloneEl.classList.add('pks-clone');
    el.parentElement.replaceChild(srcCloneEl, el);
    addToNewParent(el);

    const animCb = () => {
      const destEl = projectElement(el);
      const destX = destEl.style.left;
      const destY = destEl.style.top;
      const destW = getComputedStyle(destEl).width;
      const destH = getComputedStyle(destEl).height;
      const destTransform = destEl.style.transform;
      destEl.remove();

      cloneEl.style.transitionProperty = 'all';
      cloneEl.style.transitionDuration = duration + 'ms';
      cloneEl.style.transitionTimingFunction = 'ease-out';
      cloneEl.style.left = destX;
      cloneEl.style.top = destY;
      cloneEl.style.width = destW;
      cloneEl.style.height = destH;
      cloneEl.style.transform = destTransform;

      setTimeout(() => {
        srcCloneEl.remove();
        if (remove) {
          el.remove();
        } else {
          el.style.removeProperty('opacity');
        }
        cloneEl.remove();
        cb && cb(el);
      }, duration);
    };
    if (delay > 0) {
      setTimeout(animCb, delay);
    } else {
      animCb();
    }
  },

  addSound: (sound) => {
    if (document.getElementById(`audiosrc_pks-${sound}`)) {
      return;
    }
    document.getElementById('pks').insertAdjacentHTML('afterend',
        `<audio id="audiosrc_pks-${sound}" src="${g_gamethemeurl}img/${sound}.mp3" preload="none"></audio>`
        + `<audio id="audiosrc_o_pks-${sound}" src="${g_gamethemeurl}img/${sound}.ogg" preload="none"></audio>`);
  },

  playSound: (sound) => {
    if (PKS.showAnimations()) {
      window.playSound(`pks-${sound}`);
    }
  },

  addResourceCounter: (player, resourceType, resourceEl, max = '', value = player[resourceType] || 0, icon = resourceType) => {
    if (!player || !resourceEl) {
      return;
    }
    if (Array.isArray(value)) {
      value = value.length;
    }
    const slotEl = PKS.createEl(['pks-resource-slot', `pks-resource-slot-${resourceType}`], `-${resourceType}`, resourceEl);
    const iconEl = PKS.createEl(
        ['pks-resource-icon', 'pks-icon', `pks-icon-${icon}`, 'pks-icon-hasQty'], `-icon`, slotEl);
    const qtyEl = PKS.createEl(['pks-icon-qty'], '-qty', iconEl);
    if (max) {
      const maxEl = PKS.createEl(['pks-resource-max'], '-max', slotEl);
      maxEl.innerHTML = max;
    }
    if (!player.counters) {
      player.counters = {};
    }
    if (!player.counters[resourceType]) {
      player.counters[resourceType] = new ebg.counter();
      player.counters[resourceType].create(qtyEl.id);
      player.counters[resourceType].speed = 40;
    }
    if (+player.counters[resourceType].getValue() !== value) {
      player.counters[resourceType].toValue(value);
    }
    return slotEl;
  },

  addResponsiveButton: (text, action, activeCb, color = null, id = null, errorMessage = null) => {
    const isActive = () => typeof activeCb === 'function' ? activeCb() : activeCb === true;
    const subMethod = (e) => {
      if (!isActive()) {
        return;
      }
      action(e);
    };
    const buttonEl = PKS.addButton(text, subMethod, isActive() ? color : 'disabled', id);
    if (errorMessage && !isActive()) {
      if (typeof errorMessage === 'function') {
        PKS.setTooltip(buttonEl, errorMessage());
      } else {
        PKS.setTooltip(buttonEl, errorMessage);
      }
    }
    PKS.buttonQueue.push([buttonEl, isActive, color]);
    return buttonEl;
  },

  addButton: (text, method, color = null, id = null, parentEl = null) => {
    const callback = (typeof method === 'function') ? method : PKS[method];
    if (!id) {
      id = PKS.buttonIndex++;
    }
    if (document.getElementById(`pks-button${id}`)) {
      document.getElementById(`pks-button${id}`).remove();
    }
    const el = document.createElement('a');
    el.id = `pks-button${id}`;
    el.setAttribute('onclick', 'return false');
    el.innerHTML = PKS.translate(text);
    el.classList.add('action-button', 'bgabutton', 'bgabutton_blue');
    if (color && color !== 'blue') {
      el.classList.remove('bgabutton_blue');
      el.classList.add('bgabutton_' + color);
    }
    setTimeout(() => el.onclick = callback, 200);
    if (typeof parentEl === 'string') {
      parentEl = document.getElementById(`#${parentEl}`);
    }
    if (parentEl) {
      parentEl.append(el);
    } else {
      document.getElementById('generalactions').append(el);
    }
    return el;
  },

  getTitleBar: () => document.getElementById('pagemaintitletext').innerHTML,

  setTitleBar: (msg, params = {}) => {
    params.you = `<span style="font-weight:bold;color:#${PKS.player.color}">${__('lang_mainsite', 'You')}</span>`;
    document.getElementById('pagemaintitletext').innerHTML = PKS.translate(dojo.string.substitute(msg, params));
    document.getElementById('generalactions').innerHTML = '';
    PKS.buttonQueue = [];
  },

  createInfoEl: (prepend = 0, id = 'pks-info') =>
      PKS.createEl(['pks-info', 'player-board', 'current-player-board'], id, 'player_boards', prepend),

  /**
   * @param {string[]} classList
   * @param {string|HTMLElement} id
   * @param {string|HTMLElement} parentEl
   * @param {number|boolean} prepend
   */
  createEl: (classList, id = undefined, parentEl = 'pks-offscreen', prepend = 0) => {
    if (typeof parentEl === 'string') {
      parentEl = document.getElementById(parentEl);
    }
    if (id && id.indexOf('-') === 0 && parentEl) {
      id = parentEl.id + id;
    }
    if (id && document.getElementById(id)) {
      const el = document.getElementById(id);
      el.classList.remove('pks-removeMe', 'pks-slideMe');
      return el;
    }
    const el = document.createElement('div');
    el.classList.add(...classList.filter(n => n));
    if (id) {
      el.id = id;
    }
    if (parentEl) {
      if (prepend) {
        parentEl.prepend(el);
      } else {
        parentEl.append(el);
      }
    }
    return el;
  },

  createCardBlock: (id, title = '', cardIds = [], parentEl = 'pks', prepend = 0, classNames = ['pks-closable']) => {
    const cardsOuterEl = PKS.createEl(classNames.concat(['whiteblock']), `pks-${id}-outer`, parentEl, prepend);
    if (title) {
      const titleEl = PKS.createEl(['pks-containerTitle'], `pks-${id}-title`, cardsOuterEl);
      titleEl.innerHTML = title + ` (${cardIds.length})`;
      titleEl.onclick = () => titleEl.classList.toggle('pks-closed');
    }
    if (cardIds.length) {
      cardsOuterEl.style.display = '';
      setTimeout(() => cardsOuterEl.style.display = '', 100);
    } else {
      setTimeout(() => cardsOuterEl.style.display = 'none', 100);
    }
    const cardsEl = PKS.createEl(['pks-cardContainer'], `pks-${id}`, cardsOuterEl);
    cardsEl.querySelectorAll('.pks-card:not(.pks-clone)').forEach((el) => el.classList.add('pks-removeMe'));
    let prevCardEl;
    const insertCard = (el) => el.previousSibling !== prevCardEl && (prevCardEl ? prevCardEl.after(el) : cardsEl.prepend(el));
    cardIds.filter(Boolean).forEach((cardId) => {
      const cardEl = PKS.getCardEl(cardId);
      if (cardEl.parentElement === cardsEl) {
        insertCard(cardEl);
      } else {
        PKS.slideElementOver(cardEl, insertCard, 10, 600);
      }
      prevCardEl = cardEl;
    });
    PKS.scheduleRemoval(10);
    return cardsEl;
  },

  format_string_recursive: function (log, args) {
    if (log === null) {
      console.error('format_string_recursive called with a null string with args:', args);
      return 'null_tr_string';
    }
    let formattedString = '';
    if (log) {
      const clientTranslatedString = PKS.clienttranslate_string(log);
      if (clientTranslatedString === null) {
        this.showMessage('Missing translation for `' + log + '`', 'error');
        console.error('Missing translation for `' + log + '`', 'error');
        return '';
      }
      const { i18n = [] } = (args || {});
      (i18n || []).forEach(key => args[key] = PKS.clienttranslate_string(args[key]));
      Object.keys(args).forEach(key => {
        if (key !== 'i18n' && typeof args[key] === 'object') {
          if (args[key] !== null) {
            if (args[key].log && args[key].args) {
              args[key] = this.format_string_recursive(args[key].log, args[key].args);
            }
          }
        }
      });
      try {
        formattedString = dojo.string.substitute(clientTranslatedString, args);
      } catch (e) {
        this.prevent_error_rentry = this.prevent_error_rentry || 0;
        this.prevent_error_rentry++;
        if (this.prevent_error_rentry >= 10) {
          console.error('Preventing error reentry => ABORTING');
        }
        this.prevent_error_rentry--;
        console.log('Bad substitution', log, args);
        formattedString = clientTranslatedString;
      }
    }
    return PKS.translate(formattedString, PKS.logIndex++);
  },

  openDialog: (title, content, id = 'dialog') => {
    const dialog = new ebg.popindialog();
    dialog.create('pks-' + id);
    dialog.setTitle(title);
    dialog.setContent(content);
    dialog.show();
  },

  updatePlayer: (playerId, player = null) => {
    const sanitizedArrays = ['monuments'];
    if (!PKS.players[playerId] || !player) {
      // This is a bad player ID; don't update
      return;
    }
    player && Object.entries(player).forEach(([key, value]) => {
      if (!sanitizedArrays.includes(key) || PKS.playerId !== +playerId || Array.isArray(player[key]) && player[key].some(Number)) {
        PKS.players[playerId][key] = value;
      }
    });
    PKS.renderPlayer(+playerId, true);
  },

  displayScoreSheet: (rows = [{ scores: [] }], title = _('Final scores'), titleParams = {}, rowDelay = 0, showWinner = false) => {

    const { playerList } = PKS;
    // if (playerList.length === 1) {
    //   playerList = [playerList[0], 1337];
    // }
    let content = `<table class="pks-scoreSheet"><thead><tr><td></td><td>${playerList.map(PKS.getPlayerName).join('</td><td>')}</td></tr></thead><tbody>`;
    rows.forEach((row) => {
      const { label, args: params = {}, hidden = false, highlight = false } = row;
      const cssClasses = highlight ? ['pks-highlight'] : [];
      const i18nLabel = PKS.format_string_recursive(label, params);
      if (!label || hidden) {
        return;
      }
      if (label.match(/total/i)) {
        cssClasses.push('pks-total');
      }
      if (rowDelay) {
        cssClasses.push('pks-delayed');
      }
      content += `<tr class="${cssClasses.join(' ')}"><td>${PKS.translate(i18nLabel)}</td>`;
      playerList.forEach(playerId => {
        content += `<td>${row.scores[playerId]}</td>`;
      });
      content += `</tr>`;
    });
    content += `</tbody></table><div id="pks-scoreSheet-footer" class="pks-delayed"></div>`;
    const i18nTitle = title ? PKS.format_string_recursive(title, titleParams || {}) : _('Final scores');
    PKS.openDialog(PKS.translate(i18nTitle), content, 'scoreSheet');
    let delay = rowDelay;
    document.querySelectorAll('.pks-delayed').forEach((el) => {
      setTimeout(() => el && el.classList.remove('pks-delayed'), delay);
      delay += rowDelay;
    });
    if (showWinner) {
      const totals = rows[rows.length - 1].scores;
      const winningScore = Object.values(totals).reduce((a, b) => +a > +b ? +a : +b, -1);
      const winningPlayerIds = Object.entries(totals).filter(([, score]) => +score === +winningScore).map(([playerId]) => +playerId);
      setTimeout(() => {
        const scoreEl = document.getElementById('pks-scoreSheet-footer');
        if (!scoreEl || PKS.playerList.length === 1) {
          return;
        }
        if (winningPlayerIds.length !== 1) {
          scoreEl.innerHTML = _('The game ends in a tie!');
        } else {
          const winnerName = PKS.getPlayerName(winningPlayerIds[0]);
          scoreEl.innerHTML = _('${player} wins!').replace('${player}', winnerName);
        }
      }, delay);
    }
    return delay;
  },

  setupPreferences: function () {
    // Extract the ID and value from the UI control
    const handleChangePreference = (e) => {
      const match = e.target.id.match(/(preference_control_|pks-pref-)(\d+)$/);
      if (!match) {
        if (e.target.id.match(/preference_control_/)) {
          PKS.resizeBoard();
        }
        return;
      }
      const prefId = +match[2];
      const prefEl = document.getElementById('pks-pref-' + prefId);
      document.documentElement.classList.remove(`pks-pref${prefId}-${PKS.preferences[prefId]}`);
      document.documentElement.classList.add(`pks-pref${prefId}-${e.target.value}`);
      PKS.preferences[prefId] = +e.target.value;
      document.getElementById('preference_control_' + prefId).selectedIndex = e.target.selectedIndex;
      prefEl && (prefEl.selectedIndex = e.target.selectedIndex);
      if (!e.target.id.match(/^preference_control/)) {
        document.getElementById('preference_control_' + prefId).dispatchEvent(new Event('change'));
      }
      PKS.resizeBoard();
    };

    const createUserPreference = (prefEl, prefId) => {
      const labelEl = document.createElement('label');
      labelEl.setAttribute('for', 'pks-pref-' + prefId);
      labelEl.innerText = prefEl.parentElement.parentElement.querySelector('.row-label').innerText;
      const optionsEl = document.createElement('select');
      optionsEl.id = 'pks-pref-' + prefId;
      prefEl.querySelectorAll('option').forEach(el => {
        const optionEl = document.createElement('option');
        optionEl.innerText = el.innerText;
        optionEl.setAttribute('value', el.getAttribute('value'));
        optionsEl.append(optionEl);
      });
      prefsEl.append(labelEl);
      prefsEl.append(optionsEl);
    };

    // Call onPreferenceChange() when any value changes
    document.addEventListener('change', handleChangePreference);

    const playerPrefEl = document.getElementById('pks-options');
    playerPrefEl && playerPrefEl.setAttribute('tabindex', '0');

    const showPrefsEl = document.createElement('div');
    showPrefsEl.classList.add('--showPrefs');
    showPrefsEl.innerText = _('[Show preferences]');

    const prefsEl = document.createElement('div');
    prefsEl.style.display = 'none';
    let tempHeight;
    showPrefsEl.onclick = () => {
      showPrefsEl.style.display = 'none';
      prefsEl.style.display = '';
      tempHeight = playerPrefEl.style.height;
      playerPrefEl.style.height = 'auto';
      prefsEl.querySelector('select').focus();
    };
    document.addEventListener('focusout', (e) => {
      setTimeout(() => {
        const target = e.target.closest('.player-board');
        const newFocus = document.activeElement.closest('.player-board');
        if ((target || {}).id !== 'pks-options' || (newFocus || {}).id === 'pks-options') {
          return;
        }
        showPrefsEl.style.display = '';
        prefsEl.style.display = 'none';
        playerPrefEl && (playerPrefEl.style.height = tempHeight);
      }, 100);
    });

    playerPrefEl && playerPrefEl.append(showPrefsEl);
    playerPrefEl && playerPrefEl.append(prefsEl);

    // Initialize preferences
    document.querySelectorAll('#ingame_menu_content .preference_control').forEach(el => {
      const match = el.id.match(/^preference_control_(\d+)$/);
      if (!match) {
        return;
      }
      createUserPreference(el, match[1]);
      handleChangePreference({ target: el });
    });

    // Add zombie buttons
    if (window.location.hostname === 'studio.boardgamearena.com') {
      const containerEl = PKS.createEl([], 'pks-zombieButtons', document.documentElement);
      [1, 3, 5].forEach((n) => {
        const buttonEl = PKS.createEl(['bgabutton', 'bgabutton_blue'], `-${n}`, containerEl);
        buttonEl.innerText = `zombie(${n})`;
        buttonEl.onclick = () => {
          const chat = Object.values(PKS.chatbarWindows)[0];
          chat.input.input_div.value = `zombie(${n})`;
          chat.input.sendMessage();
        };
      });
    }
  },

  getPlayerName: (playerId) => {
    if (playerId === 1337) {
      return `<b style="color:#${PKS.getAutomaColor()}">${_('Teddy')}</b>`;
    }
    if (playerId === 1338) {
      return `<b style="color:#${PKS.getAutomaColor(1)}">${_('Teddy (B)')}</b>`;
    }
    const player = PKS.players[playerId];
    return player ? `<b style="color:#${player.color}">${player.name}</b>` : '???';
  },

  getSelectionState: () => {
    const selectionState = {};
    ['preselected', 'selected', 'selectable', 'unusable', 'unselectable', 'selecting', 'discarding'].forEach((className) => {
      selectionState[className] = [];
      document.querySelectorAll(`.${className}`).forEach(el => selectionState[className].push(el.id));
    });
    return selectionState;
  },

  applySelectionState: (selectionState) => {
    Object.entries(selectionState).forEach(([className, ids]) => {
      ids.forEach((id) => {
        const el = document.getElementById(id);
        if (el) {
          el.classList.add(className);
        }
      });
    });
  },

  addSelectCallback: (cb) => {
    PKS.selectCallbacks.push(cb);
  },

  cleanUp: (resetAction = false) => {
    Object.keys(PKS.getSelectionState()).forEach(className => {
      document.querySelectorAll('.pks-' + className).forEach(el => el.classList.remove('pks-' + className));
    });
    document.querySelectorAll('.pks-cleanMe').forEach(el => el.remove());
    PKS.selectionMode = 'single';
    PKS.selectCallbacks = [];
    if (resetAction) {
      document.querySelectorAll('.pks-lockedIn').forEach(el => el.classList.remove('pks-lockedIn'));
      PKS.currentAction = {};
    }
  },

  addConfirmButton: (action, text = undefined, enabled = false, id = '') => {
    const cb = () => {
      const el = document.getElementById(id || 'pks-button-confirm');
      if (el.classList.contains('bgabutton_disabled')) {
        return;
      }
      action();
    };
    gameui.addActionButton(id || `pks-button-confirm`, PKS.translate(text || _('Confirm')), cb, null, null, 'blue');
    const el = document.getElementById(id || `pks-button-confirm`);
    if (!el) {
      return;
    }
    if (!enabled) {
      el.classList.remove('bgabutton_blue');
      el.classList.add('bgabutton_disabled');
    }
    return el;
  },

  addCancelButton: (action = PKS.resetTitleBar) => PKS.addButton(_('Cancel'), action, 'gray', `pks-button-cancel`),

  updateConfirmButton: (enable = true, id = 'pks-button-confirm') => {
    const buttonEl = document.getElementById(id);
    if (!buttonEl) {
      return;
    }
    if (document.querySelector('.pks-selected') && enable) {
      PKS.enableConfirmButton(true, buttonEl);
    } else {
      PKS.enableConfirmButton(false, buttonEl);
    }
  },

  enableConfirmButton: (enable = true, id = document.getElementById('pks-button-confirm')) => {
    const buttonEl = (typeof id === 'string') ? document.getElementById(`${id}`) : id;
    if (!buttonEl) {
      return;
    }
    if (enable) {
      buttonEl.classList.remove('bgabutton_disabled');
      buttonEl.classList.add('bgabutton_blue');
    } else {
      buttonEl.classList.add('bgabutton_disabled');
      buttonEl.classList.remove('bgabutton_blue');
    }
  },

  showScore: (id, color, vp, duration = 2500) => {
    const el = (typeof id === 'string') ? document.getElementById(id) : id;
    const scoreText = (vp >= 0) ? `+${vp}` : `${vp}`;
    const scoreEl = PKS.createEl(['pks-scoreText'], '', 'pks-overlay');
    scoreEl.innerText = scoreText;
    scoreEl.style.color = '#' + color;
    if (color === 'ffffff' || color === 'ffff00' || color === '32c6bf') {
      scoreEl.style.textShadow = '0 0 3px #000, 0 0 2px #000';
    }
    const overlayRect = PKS.getBoundingClientRectIgnoreZoom('pks-overlay');
    const elRect = PKS.getBoundingClientRectIgnoreZoom(el);

    const centerY = elRect.y + elRect.height / 2 - overlayRect.y;
    const centerX = elRect.x + elRect.width / 2 - overlayRect.x;
    scoreEl.style.left = `${(centerX - 100)}px`;
    scoreEl.style.top = `${(centerY - 25)}px`;

    setTimeout(() => {
      scoreEl.style.opacity = '0';
      setTimeout(() => scoreEl.remove(), 750);
    }, duration);
    return scoreEl;
  },

  handleSelectClick: (e) => {
    const targetEl = e.target.closest('.pks-selectable');
    const cardId = targetEl && targetEl.getAttribute('data-cardId');
    let selected = true;
    if (!targetEl || !targetEl.classList.contains('pks-selectable')) {
      const selectEl = e.target.closest('.pks-selectAll');
      if (selectEl) {
        if (document.querySelector('.pks-selectable:not(.pks-selected)')) {
          document.querySelectorAll('.pks-selectable').forEach(el => el.classList.add('pks-selected'));
        } else {
          document.querySelectorAll('.pks-selected').forEach(el => el.classList.remove('pks-selected'));
        }
        if (PKS.selectCallbacks.length) {
          PKS.selectCallbacks.forEach((cb) => cb(targetEl, selected));
        } else {
          PKS.updateConfirmButton();
        }
        return;
      }
    } else if (targetEl.classList.contains('pks-selected')) {
      targetEl.classList.remove('pks-selected');
      if (cardId) {
        document.querySelectorAll(`[data-cardId="${cardId}"]`).forEach(el => el.classList.remove('pks-selected'));
      }
      PKS.updateConfirmButton();
      selected = false;
    } else if (PKS.selectionMode === 'single') {
      document.querySelectorAll('.pks-selected').forEach(el => el.classList.remove('pks-selected'));
      targetEl.classList.add('pks-selected');
      if (cardId) {
        document.querySelectorAll(`[data-cardId="${cardId}"]`).forEach(el => el.classList.add('pks-selected'));
      }
    } else {
      targetEl.classList.add('pks-selected');
      if (cardId) {
        document.querySelectorAll(`[data-cardId="${cardId}"]`).forEach(el => el.classList.add('pks-selected'));
      }
    }
    if (targetEl) {
      if (PKS.selectCallbacks.length) {
        PKS.selectCallbacks.forEach((cb) => cb(targetEl, selected));
      } else {
        PKS.updateConfirmButton();
      }
    }
    PKS.updateResponsiveButtons();
  },

  handleTabClick: (tab, force = false) => {
    const pksEl = document.getElementById('pks');
    const oldTabEl = document.querySelector('.pks-tab-selected');
    const tabEl = document.getElementById(tab);
    if (!tabEl || oldTabEl && oldTabEl.id === 'pks-tab-all' && !force) {
      return;
    }
    if (tabEl.id === 'pks-tab-all') {
      document.querySelectorAll('.pks-tabContent').forEach(el => el.classList.remove('pks-hidden'));
    } else {
      const activeTabContentEl = document.getElementById(tabEl.id.replace('tab', 'tabContent'));
      if (!activeTabContentEl) {
        return;
      }
      document.querySelectorAll('.pks-tabContent').forEach(el => el.classList.add('pks-hidden'));
      activeTabContentEl.classList.remove('pks-hidden');
    }
    oldTabEl && oldTabEl.classList.remove('pks-tab-selected');
    tabEl.classList.add('pks-tab-selected');
    pksEl.classList.add(tabEl.id);
    localStorage.setItem('pks-tab', tabEl.id);
  },

  updateResponsiveButtons: () => {
    PKS.buttonQueue.forEach(([el, cb, color]) => {
      if (cb()) {
        el.classList.add('bgabutton_' + color);
        el.classList.remove('bgabutton_disabled');
      } else {
        el.classList.remove('bgabutton_' + color);
        el.classList.add('bgabutton_disabled');
      }
    });
  },

  selectable: (selector, multipleSelect) => {
    if (Array.isArray(selector)) {
      selector.forEach((s) => document.querySelectorAll(s).forEach((el) => el.classList.add('pks-selectable')));
    } else {
      document.querySelectorAll(selector).forEach((el) => el.classList.add('pks-selectable'));
    }
    PKS.selectionMode = multipleSelect ? 'multiple' : 'single';
  },

  lockIn: (selector = '.pks-selected', noClean) => {
    document.querySelectorAll(selector).forEach((el) => {
      el.classList.add('pks-lockedIn');
      el.classList.remove('pks-selected');
    });
    if (!noClean) {
      PKS.cleanUp();
    }
  },

  resetTitleBar: (resetAction = true) => {
    PKS.buttonQueue = [];
    PKS.cleanUp(resetAction);
    PKS.removeActionButtons();
    PKS.updatePageTitle();
    PKS._renderPlayer();
  },

  /**
   * @param {number} playerId
   * @param {32 | 50 | 92 | 184} size
   */
  getPlayerAvatarUrl: (playerId, size = 32) => {
    const avatarEl = document.getElementById('avatar_' + playerId);
    if (avatarEl) {
      return avatarEl.getAttribute('src').replace('_32.', `_${size}.`);
    }
    return `https://x.boardgamearena.net/data/data/avatar/default_${size}.jpg`;
  },

  mockPlayer: (playerId) => {
    gameui.playerId = +(playerId || gameui.getActivePlayerId() || gameui.getActivePlayers()[0]);
    gameui.player_id = gameui.playerId;
    gameui.player = gameui.players[gameui.playerId];
    gameui.current_player_is_active = 1;
    gameui.resetTitleBar();
  },

  onShowGameHelp: function () {
    if (!document.getElementById('mediawiki_gamehelp_content')) {
      return;
    }
    TBP.createEl(['loading_icon'], 'wiki-loader', 'mediawiki_gamehelp_content');
    const req = new XMLHttpRequest();
    req.onreadystatechange = () => {
      if (req.readyState === XMLHttpRequest.DONE && req.status === 200) {
        const { data: { content } } = JSON.parse(req.responseText);
        document.getElementById('mediawiki_gamehelp_content').innerHTML = TBP.translate(content);
      }
    };
    req.open('GET',
        `/gamepanel/gamepanel/getWikiHelp.html?gamename=${TBP.game_name}&table=${TBP.table_id}&noerrortracking=true`
        + `&section=help&dojo.preventCache=${new Date().getTime()}`);
    req.setRequestHeader('X-Request-Token', bgaConfig.requestToken);
    req.send();
  },

  addPlayerOption: (id, label, options) => {
    const player = PKS.player;
    const playerId = PKS.playerId;
    const playerBlockEl = document.getElementById('overall_player_board_' + playerId);
    if (!player || !playerBlockEl) {
      return;
    }
    const labelEl = document.createElement('label');
    labelEl.classList.add('pks-optionLabel');
    labelEl.innerText = label;
    const selectEl = document.createElement('select');
    selectEl.id = 'pks-option-' + id;
    selectEl.classList.add('pks-option');
    playerBlockEl.append(labelEl);
    playerBlockEl.append(selectEl);
    options.forEach((label, key) => {
      const optionEl = document.createElement('option');
      optionEl.value = '' + key;
      optionEl.innerText = label;
      selectEl.append(optionEl);
    });
    selectEl.selectedIndex = player.options[id];
  },

  setTooltip: (id, title, body = '') => {
    if (body) {
      if (!body.startsWith('<p>')) {
        body = `<p>${body}</p>`;
      }
      PKS.addTooltip(id.id || id, `<h3>${PKS.translate(title)}</h3>${PKS.translate(body)}`, '');
      return;
    }
    PKS.addTooltip(id.id || id, PKS.translate(title), '');
  },

  repeatStr: (str, n) => {
    let result = '';
    for (let i = 0; i < n; ++i) {
      result += str;
    }
    return PKS.translate(result);
  },

  repeatArr: (item, n) => {
    const result = [];
    for (let i = 0; i < n; ++i) {
      result.push(item);
    }
    return result;
  },

  getPlayerEmblem: (playerId, id, parentEl, prepend) => {
    const emblemEl = PKS.createEl(['pks-playerEmblem'], `${id}-player${playerId}`, parentEl, prepend);
    const color = (playerId === 1337) ? PKS.getAutomaColor() : PKS.players[playerId].color;
    emblemEl.style.borderColor = PKS.adjustLuminance(color, -5);
    emblemEl.style.backgroundColor = PKS.adjustLuminance(color, 5);
    if (playerId === 1337) {
      emblemEl.classList.add('pks-playerEmblem-automa');
    } else {
      emblemEl.style.backgroundImage = `url(${PKS.getPlayerAvatarUrl(playerId)})`;
    }
    emblemEl.classList.remove('pks-removeMe');
    return emblemEl;
  },

  applyPlayerAvatar: (playerId, parentEl) => {
    const avatarEl = PKS.createEl(['pks-playerAvatar'], `-avatar`, parentEl);
    const color = (playerId === 1337) ? PKS.getAutomaColor() : PKS.players[playerId].color;
    avatarEl.style.borderColor = PKS.adjustLuminance(color, -5);
    avatarEl.style.backgroundColor = PKS.adjustLuminance(color, 5);
    if (playerId === 1337) {
      avatarEl.classList.add('pks-playerEmblem-automa');
    } else {
      avatarEl.style.backgroundImage = `url(${PKS.getPlayerAvatarUrl(playerId)})`;
    }
  },

  addSubtitleMessage: (text) =>
      PKS.createEl(['pks-cleanMe'], 'pks-subtitle-message', 'page-title').innerHTML = PKS.translate(text),

  scrollIntoView: (el) => {
    if (typeof el === 'string') {
      el = document.getElementById(el);
    }
    if (!el) {
      return;
    }
    if (PKS.showAnimations()) {
      el.scrollIntoView({ block: 'center' });
    }
  },

  adjustLuminance: (colorHex, delta) => {
    const colorHexToArray = (color) => {
      const cleanedColor = color.replace('#', '');
      return [
        parseInt(cleanedColor.substring(0, 2), 16),
        parseInt(cleanedColor.substring(2, 4), 16),
        parseInt(cleanedColor.substring(4, 6), 16),
        parseInt(cleanedColor.substring(6, 8), 16),
      ];
    };

    const valueToHex = (c) => Math.min(255, c).toString(16).padStart(2, '0');

    const colorArrayToHex = ([r, g, b, a]) =>
        `#${valueToHex(r)}${valueToHex(g)}${valueToHex(b)}${a ? valueToHex(a) : ''}`;

    const rgbToHsl = ([rIn, gIn, bIn, aIn]) => {
      const r = rIn / 255;
      const g = gIn / 255;
      const b = bIn / 255;
      const min = Math.min(r, g, b);
      const max = Math.max(r, g, b);

      let h = NaN;
      let s = 0;
      const l = (max + min) / 2;

      if (max !== min) {
        s = l < 0.5 ? (max - min) / (max + min) : (max - min) / (2 - max - min);

        if (r === max) {
          h = (g - b) / (max - min);
        } else if (g === max) {
          h = 2 + (b - r) / (max - min);
        } else {
          h = 4 + (r - g) / (max - min);
        }

        h *= 60;
        while (h < 0) {
          h += 360;
        }
      }

      return [h, s, l, aIn];
    };

    const hslToRgb = ([h, s, l, a]) => {
      if (s === 0) {
        return [Math.round(l * 255), Math.round(l * 255), Math.round(l * 255)];
      }
      const hDeg = h / 360;
      const t3 = [hDeg + 1 / 3, hDeg, hDeg - 1 / 3];
      const t2 = l < 0.5 ? l * (1 + s) : l + s - l * s;
      const t1 = 2 * l - t2;
      return [
        ...(t3.map((val) => {
          while (val < 0) {
            val++;
          }
          while (val > 1) {
            val--;
          }
          if (6 * val < 1) {
            return Math.round(255 * (t1 + (t2 - t1) * 6 * val));
          } else if (2 * val < 1) {
            return Math.round(t2 * 255);
          } else if (3 * val < 2) {
            return Math.round(255 * (t1 + (t2 - t1) * (2 / 3 - val) * 6));
          }
          return Math.round(t1 * 255);
        })),
        a,
      ];
    };

    const rgb = colorHexToArray(colorHex);
    const hsl = rgbToHsl(rgb);
    hsl[2] += delta / 100;
    hsl[2] = Math.max(0, Math.min(1, hsl[2]));
    return colorArrayToHex(hslToRgb(hsl));
  },

  translate: (msg, logId) => {
    const icon = (type, subtype = '', qty = '') => {
      const typeStr = type.toLocaleLowerCase();
      const subtypeStr = `${subtype}`.toLocaleLowerCase().replace(/_/g, '-');
      const qtyStr = (qty !== '') ? `<span class="pks-icon-qty${qty < 0 ? ' pks-icon-qty-negative' : ''}">${qty}</span>` : '';
      const qtyClass = (qty !== '') ? ` pks-icon-hasQty` : '';
      if (subtypeStr) {
        return `<span class="pks-icon pks-icon-${typeStr} pks-icon-${typeStr}${subtypeStr}${qtyClass}">${qtyStr}</span>`;
      }
      return `<span class="pks-icon pks-icon-${typeStr}${qtyClass}">${qtyStr}</span>`;
    };

    return (msg || '')
      .replace(/\[PARK(\d+)]/g, (_m, cardId) => PKS.getTooltipParkTitle(cardId, logId))
      .replace(/\[GEAR(\d+)]/g, (_m, cardId) => PKS.getTooltipGearTitle(cardId, logId))
      .replace(/\[SITE0]/g, _('Trailhead'))
      .replace(/\[SITE10]/g, _('Trail\'s End ${icon}').replace('${icon}', '[SITE9]'))
      .replace(/\[SITE11]/g, _('Trail\'s End ${icon}').replace('${icon}', '[RSC6]'))
      .replace(/\[SITE12]/g, _('Trail\'s End ${icon}').replace('${icon}', '[SITE8]'))
      .replace(/\[SITE(\d+)]/g, (_m, id) => `<span class="pks-site-marker pks-site-marker${id}"></span>`)
      .replace(/\[DIE(\d*)]/g, (_m, val) => val ? `<span class="pks-pips pks-pips${val}"></span>` : icon('DIE'))
      .replace(/\[VP(\d+)?]/g, (_m, qty) => icon('RSC', '7', qty))
      .replace(/\[ANY([12])]/g, (_m, subtype) => icon('ANY', subtype))
      .replace(/\[(ANY|ARROW|CAMPFIRE|BUG)(\d*)]/g, (_m, type, qty) => icon(type, '', qty))
      .replace(/\[RSC7(x(\d+))?]/g, (_m, _, qty) => icon('RSC', '7', qty))
      .replace(/\[(RSC|CANTEEN|HIKER|TENT)(\d+)?(x(\d+))?]/g,
          (_m, type, subtype, _, qty = '1') => PKS.repeatStr(icon(type, subtype, ''), +qty));
  },

  getSelectedIds: (sourceEl = undefined, selector = '') => {
    if (typeof sourceEl === 'string') {
      sourceEl = document.getElementById(sourceEl);
      if (!sourceEl) {
        return [];
      }
    }
    if (!sourceEl) {
      sourceEl = document;
    }
    const ids = [];
    sourceEl.querySelectorAll(`.pks-selected${selector}`).forEach(el =>
        ids.includes(+el.id.replace(/.*?(\d+)$/, '$1')) || ids.push(+el.id.replace(/.*?(\d+)$/, '$1')));
    return ids;
  },

  getSelectionId: (sourceEl) => {
    if (typeof sourceEl === 'string') {
      sourceEl = document.getElementById(sourceEl);
      if (!sourceEl) {
        return 0;
      }
    }
    if (!sourceEl) {
      sourceEl = document;
    }
    const selectedEl = sourceEl.querySelector('.pks-selected');
    return selectedEl ? +selectedEl.id.replace(/^.*?(\d*)$/g, '$1') : 0;
  },

  performAction: (action, data = {}, checkAction = action, lock = true) => {
    if (window.g_archive_mode && !(window.g_gamelogs && window.g_gamelogs[gameui.next_archive_index])) {
      return;
    }
    const moveNbrEl = document.getElementById('move_nbr');
    data.metaMoveId = moveNbrEl && +moveNbrEl.innerText && !isNaN(+moveNbrEl.innerText) ? +moveNbrEl.innerText : -1;
    data.metaMoveId = Math.max(data.metaMoveId, PKS.metaMoveId + 1) || 0;
    Object.keys(data).forEach(key => Array.isArray(data[key]) && (data[key] = data[key].join(';')));
    return PKS.bgaPerformAction(action, data, { checkAction, lock });
  },
});
