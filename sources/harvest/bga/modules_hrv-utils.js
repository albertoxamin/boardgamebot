// noinspection JSUnusedGlobalSymbols,DuplicatedCode

/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Harvest implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * hrv-utils.js
 *
 * Utility functions
 */

HRV = Object.assign(HRV, {

  buttonIndex: 0,
  logIndex: 0,
  removalTimeout: null,
  removalTimestamp: 0,
  buttonQueue: [],

  arraySum: (array) => array.reduce((a, b) => a + b, 0),

  getMoveNumber: () => {
    const moveIds = Object.values(HRV.log_to_move_id || []);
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
<ul class="hrv-bullet-list">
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
      HRV.openDialog(`${HRV.game_name_displayed} is in alpha`, body, 'hrv-alphaDialog');
    };

    const moveNumber = HRV.getMoveNumber();

    if (!HRV.players[HRV.playerId] || moveNumber > Object.keys(HRV.players).length * 3 || !HRV.gameisalpha) {
      // Don't show the dialog for spectators or after the first round of moves
      return;
    }

    showDialog();
  },

  scheduleRemoval: (delay = 0) => {
    const removeElements = () => {
      document.querySelectorAll('.hrv-removeMe,.hrv-slideMe').forEach(el => {
        if (el.dataset.removeto) {
          HRV.slideElementOver(el, el.dataset.removeto, 0, 500, 1);
        } else if (el.classList.contains('hrv-card') || el.classList.contains('hrv-slideMe')) {
          HRV.slideElementOver(el, 'hrv-offscreen', 0, 500, 1);
        } else {
          el.remove();
        }
      });
      HRV.removalTimeout = null;
    };
    const newTimestamp = +(new Date()) + delay;
    if (HRV.removalTimeout) {
      if (newTimestamp < HRV.removalTimestamp) {
        return;
      }
      clearTimeout(HRV.removalTimeout);
    }
    HRV.removalTimestamp = newTimestamp;
    HRV.removalTimeout = setTimeout(removeElements, delay + 50);
  },

  moveElementTo: (el, newParent = undefined, delay = 0, duration = 750) => {
    if (typeof el === 'string') {
      return HRV.moveElementTo(document.getElementById(el));
    } else if (typeof newParent === 'string') {
      return HRV.moveElementTo(el, document.getElementById(newParent));
    }
    el.classList.remove('hrv-removeMe');
    if (el.parentElement === newParent) {
      return;
    }
    if (el.parentElement && el.parentElement.id !== 'hrv-hidden') {
      HRV.slideElementOver(el, newParent, delay, duration);
      return delay + 100;
    } else {
      newParent.append(el);
    }
  },

  capitalize: (str) => str.charAt(0).toLocaleUpperCase() + str.substring(1),

  error: (msg, params) => {
    gameui.showMessage(HRV.translate(dojo.string.substitute(msg, params)), 'error');
  },

  warn: (msg, params) => {
    gameui.showMessage(HRV.translate(dojo.string.substitute(msg, params)), 'warning');
  },

  slideElementFrom: (el, fromParent, toParent, delay = 100, duration = 750, remove = 0, cb = null) => {
    if (!el || !fromParent || !toParent) {
      return;
    } else if (typeof el === 'string') {
      return HRV.slideElementFrom(document.getElementById(el), fromParent, toParent, delay, duration, remove, cb);
    } else if (typeof fromParent === 'string') {
      return HRV.slideElementFrom(el, document.getElementById(fromParent), toParent, delay, duration, remove, cb);
    } else if (typeof toParent === 'string') {
      return HRV.slideElementFrom(el, fromParent, document.getElementById(toParent), delay, duration, remove, cb);
    }

    const cb2 = (el) => {
      el && (el.style.position = 'relative');
      cb && cb(el);
    };

    if (HRV.instantaneousMode) {
      duration = 0;
      delay = 0;
    }

    setTimeout(() => {
      const overEl = document.getElementById('hrv-overlay');
      overEl.append(el);
      el.style.position = 'absolute';
      el.style.left = '0';
      el.style.top = '0';

      const fromRect = HRV.getBoundingClientRectIgnoreZoom(fromParent);
      const elRect = HRV.getBoundingClientRectIgnoreZoom(el);

      const fromCenter = [fromRect.x + fromRect.width / 2, fromRect.y + fromRect.height / 2];
      const elCenter = [elRect.x + elRect.width / 2, elRect.y + elRect.height / 2];

      el.style.left = (fromCenter[0] - elCenter[0]) + 'px';
      el.style.top = (fromCenter[1] - elCenter[1]) + 'px';
      HRV.slideElementOver(el, toParent, 0, duration, remove, cb2);
    }, delay);
  },

  slideElementOver: (el, newParent, delay = 100, duration = 750, remove = 0, cb = null) => {
    const addToNewParent = (el) => typeof newParent === 'function' ? newParent(el) : newParent.append(el);
    if (!el || !newParent) {
      return;
    } else if (typeof el === 'string') {
      return HRV.slideElementOver(document.getElementById(el), newParent, delay, duration, remove, cb);
    } else if (typeof newParent === 'string') {
      return HRV.slideElementOver(el, document.getElementById(newParent), delay, duration, remove, cb);
    } else if (!el.parentElement) {
      addToNewParent(el);
      return;
    } else if (el.parentElement === newParent) {
      return;
    }
    el.classList.remove('hrv-removeMe', 'hrv-slideMe');

    if (typeof newParent !== 'function' && newParent.offsetParent === null && newParent.id !== 'hrv-offscreen' || HRV.instantaneousMode) {
      // Parent is invisible
      duration = 0;
      delay = 0;
      if (remove) {
        el.remove();
        cb && cb();
        return;
      }
    }

    const projectElement = (el) => {
      const overEl = document.getElementById('hrv-overlay');
      let parentEl = el.parentElement;
      const elRect = HRV.getBoundingClientRectIgnoreZoom(el);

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

      const cloneRect = HRV.getBoundingClientRectIgnoreZoom(cloneEl);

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
    srcCloneEl.classList.add('hrv-clone');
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

  playSound: (sound) => {
    if (!HRV.instantaneousMode) {
      window.playSound(sound);
    }
  },

  addResponsiveButton: (text, action, activeCb, color = null, id = null, errorMessage = null) => {
    const subMethod = (e) => {
      if (!activeCb()) {
        if (errorMessage) {
          if (typeof errorMessage === 'function') {
            HRV.error(errorMessage());
          } else {
            HRV.error(errorMessage);
          }
        }
        return;
      }
      action(e);
    };
    const buttonEl = HRV.addButton(text, subMethod, activeCb() ? color : 'disabled', id);
    HRV.buttonQueue.push([buttonEl, activeCb, color]);
    return buttonEl;
  },

  addButton: (text, method, color = null, id = null, parentEl = null) => {
    const callback = (typeof method === 'function') ? method : HRV[method];
    if (!id) {
      id = HRV.buttonIndex++;
    }
    if (document.getElementById(`hrv-button${id}`)) {
      document.getElementById(`hrv-button${id}`).remove();
    }
    const el = document.createElement('a');
    el.id = `hrv-button${id}`;
    el.setAttribute('onclick', 'return false');
    el.innerHTML = HRV.translate(text);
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
    params.you = `<span style="font-weight:bold;color:#${HRV.player.color}">${__('lang_mainsite', 'You')}</span>`;
    document.getElementById('pagemaintitletext').innerHTML = HRV.translate(dojo.string.substitute(msg, params));
    document.getElementById('generalactions').innerHTML = '';
    HRV.buttonQueue = [];
  },

  createInfoEl: (prepend = 0, id = 'hrv-info') =>
      HRV.createEl(['hrv-info', 'player-board', 'current-player-board'], id, 'player_boards', prepend),

  createEl: (classList, id = undefined, parentEl = 'hrv-offscreen', prepend = 0) => {
    if (typeof parentEl === 'string') {
      parentEl = document.getElementById(parentEl);
    }
    if (id && id.indexOf('-') === 0 && parentEl) {
      id = parentEl.id + id;
    }
    if (id && document.getElementById(id)) {
      const el = document.getElementById(id);
      el.classList.remove('hrv-removeMe');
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

  createCardBlock: (id, title = '', cardIds = [], parentEl = 'hrv', prepend = 0, classNames = ['hrv-closable']) => {
    const cardsOuterEl = HRV.createEl(classNames.concat(['whiteblock']), `hrv-${id}-outer`, parentEl, prepend);
    if (title) {
      const titleEl = HRV.createEl(['hrv-containerTitle'], `hrv-${id}-title`, cardsOuterEl);
      titleEl.innerHTML = title + ` (${cardIds.length})`;
      titleEl.onclick = () => titleEl.classList.toggle('hrv-closed');
    }
    if (cardIds.length) {
      cardsOuterEl.style.display = '';
      setTimeout(() => cardsOuterEl.style.display = '', 100);
    } else {
      setTimeout(() => cardsOuterEl.style.display = 'none', 100);
    }
    const cardsEl = HRV.createEl(['hrv-cardContainer'], `hrv-${id}`, cardsOuterEl);
    cardsEl.querySelectorAll('.hrv-card:not(.hrv-clone)').forEach((el) => el.classList.add('hrv-removeMe'));
    let prevCardEl;
    cardIds.filter(Boolean).forEach((cardId) => {
      const cardEl = HRV.getCardEl(cardId);
      const insertCard = (el) => prevCardEl ? prevCardEl.after(el) : cardsEl.prepend(el);
      if (cardEl.parentElement === cardsEl) {
        insertCard(cardEl);
      } else {
        HRV.slideElementOver(cardEl, insertCard, 10, 600);
      }
      prevCardEl = cardEl;
    });
    HRV.scheduleRemoval(10);
    return cardsEl;
  },

  format_string_recursive: function (log, args) {
    if (log === null) {
      console.error('format_string_recursive called with a null string with args:', args);
      return 'null_tr_string';
    }
    let formattedString = '';
    if (log) {
      const clientTranslatedString = HRV.clienttranslate_string(log);
      if (clientTranslatedString === null) {
        this.showMessage('Missing translation for `' + log + '`', 'error');
        console.error('Missing translation for `' + log + '`', 'error');
        return '';
      }
      const { i18n = [] } = (args || {});
      (i18n || []).forEach(key => args[key] = HRV.clienttranslate_string(args[key]));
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
    return HRV.translate(formattedString, HRV.logIndex++);
  },

  openDialog: (title, content, id = 'dialog') => {
    const dialog = new ebg.popindialog();
    dialog.create('hrv-' + id);
    dialog.setTitle(title);
    dialog.setContent(content);
    dialog.show();
  },

  updatePlayer: (playerId, player = null) => {
    if (!HRV.players[playerId] || !player) {
      // This is a bad player ID; don't update
      return;
    }
    player && Object.entries(player).forEach(([key, value]) => {
      if (key === 'score' && value < 0) {
        return;
      }
      if (key !== 'hand' || HRV.playerId !== +playerId || !(player.hand && player.hand.indexOf(0) >= 0)) {
        HRV.players[playerId][key] = value;
      }
    });
    HRV.renderPlayer(+playerId);
  },

  displayScoreSheet: (rows = [{ scores: [] }], title = _('Final scores'), titleParams = {}, rowDelay = 0, showWinner = false) => {

    const { playerList } = HRV;
    // if (playerList.length === 1) {
    //   playerList = [playerList[0], 1337];
    // }
    let content = `<table class="hrv-scoreSheet"><thead><tr><td></td><td>${playerList.map(HRV.getPlayerName).join('</td><td>')}</td></tr></thead><tbody>`;
    rows.forEach((row) => {
      const { label, args: params = {}, hidden = false, highlight = false } = row;
      const cssClasses = highlight ? ['hrv-highlight'] : [];
      const i18nLabel = HRV.format_string_recursive(label, params);
      if (!label || hidden) {
        return;
      }
      if (label.match(/total/i)) {
        cssClasses.push('hrv-total');
      }
      if (rowDelay) {
        cssClasses.push('hrv-delayed');
      }
      content += `<tr class="${cssClasses.join(' ')}"><td>${HRV.translate(i18nLabel)}</td>`;
      playerList.forEach(playerId => {
        content += `<td>${row.scores[playerId]}</td>`;
      });
      content += `</tr>`;
    });
    content += `</tbody></table><div id="hrv-scoreSheet-footer" class="hrv-delayed"></div>`;
    const i18nTitle = HRV.format_string_recursive(title, titleParams);
    HRV.openDialog(HRV.translate(i18nTitle), content, 'scoreSheet');
    let delay = rowDelay;
    document.querySelectorAll('.hrv-delayed').forEach((el) => {
      setTimeout(() => el && el.classList.remove('hrv-delayed'), delay);
      delay += rowDelay;
    });
    if (showWinner) {
      const totals = rows[rows.length - 1].scores;
      const winningScore = Object.values(totals).reduce((a, b) => +a > +b ? +a : +b, -1);
      const winningPlayerIds = Object.entries(totals).filter(([, score]) => +score === +winningScore).map(([playerId]) => +playerId);
      setTimeout(() => {
        const scoreEl = document.getElementById('hrv-scoreSheet-footer');
        if (!scoreEl) {
          return;
        }
        if (winningPlayerIds.length !== 1) {
          scoreEl.innerHTML = _('The game ends in a tie!');
        } else {
          const winnerName = HRV.getPlayerName(winningPlayerIds[0]);
          scoreEl.innerHTML = _('${player} wins!').replace('${player}', winnerName);
        }
      }, delay);
    }
    return delay;
  },

  setupPreferences: function () {
    // Extract the ID and value from the UI control
    const handleChangePreference = (e) => {
      const match = e.target.id.match(/(preference_control_|hrv-pref-)(\d+)$/);
      if (!match) {
        if (e.target.id.match(/preference_control_/)) {
          HRV.resizeBoard();
        }
        return;
      }
      const prefId = +match[2];
      const prefEl = document.getElementById('hrv-pref-' + prefId);
      document.documentElement.classList.remove(`hrv-pref${prefId}-${HRV.preferences[prefId]}`);
      document.documentElement.classList.add(`hrv-pref${prefId}-${e.target.value}`);
      HRV.preferences[prefId] = +e.target.value;
      document.getElementById('preference_control_' + prefId).selectedIndex = e.target.selectedIndex;
      prefEl && (prefEl.selectedIndex = e.target.selectedIndex);
      if (!e.target.id.match(/^preference_control/)) {
        document.getElementById('preference_control_' + prefId).dispatchEvent(new Event('change'));
      }
      HRV.resizeBoard();
    };

    const createUserPreference = (prefEl, prefId) => {
      const labelEl = document.createElement('label');
      labelEl.setAttribute('for', 'hrv-pref-' + prefId);
      labelEl.innerText = prefEl.parentElement.parentElement.querySelector('.row-label').innerText;
      const optionsEl = document.createElement('select');
      optionsEl.id = 'hrv-pref-' + prefId;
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

    const playerPrefEl = document.getElementById('hrv-options');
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
        if ((target || {}).id !== 'hrv-options' || (newFocus || {}).id === 'hrv-options') {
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
  },

  getPlayerName: (playerId) => {
    if (playerId === 1337) {
      return `<b style="color:#${HRV.getAutomaColor()}">${_('Mayor Gairy')}</b>`;
    }
    const player = HRV.players[playerId];
    return player ? `<b style="color:#${player.color}">${player.name}</b>` : '???';
  },

  cleanUp: (resetAction = false) => {
    ['preselected', 'selected', 'selectable', 'unselectable', 'selecting'].forEach(className => {
      document.querySelectorAll('.hrv-' + className).forEach(el => el.classList.remove('hrv-' + className));
    });
    document.querySelectorAll('.hrv-cleanMe').forEach(el => el.remove());
    HRV.selectionMode = 'single';
    HRV.selectCallback = null;
    if (resetAction) {
      document.querySelectorAll('.hrv-lockedIn').forEach(el => el.classList.remove('hrv-lockedIn'));
      HRV.currentAction = {};
    }
  },

  addConfirmButton: (action, text = undefined, enabled = false, id = '') => {
    const cb = () => {
      const el = document.getElementById(id || 'hrv-button-confirm');
      if (el.classList.contains('bgabutton_disabled')) {
        return;
      }
      action();
    };
    gameui.addActionButton(id || `hrv-button-confirm`, HRV.translate(text || _('Confirm')), cb, null, null, 'blue');
    const el = document.getElementById(id || `hrv-button-confirm`);
    if (!el) {
      return;
    }
    if (!enabled) {
      el.classList.remove('bgabutton_blue');
      el.classList.add('bgabutton_disabled');
    }
    return el;
  },

  addCancelButton: (action = HRV.resetTitleBar) => HRV.addButton(_('Cancel'), action, 'red', `hrv-button-cancel`),

  updateConfirmButton: (enable = true, id = 'hrv-button-confirm') => {
    const buttonEl = document.getElementById(id);
    if (!buttonEl) {
      return;
    }
    if (document.querySelector('.hrv-selected') && enable) {
      HRV.enableConfirmButton(true, buttonEl);
    } else {
      HRV.enableConfirmButton(false, buttonEl);
    }
  },

  enableConfirmButton: (enable = true, id = document.getElementById('hrv-button-confirm')) => {
    const buttonEl = (typeof id === 'string') ? document.getElementById(id) : id;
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
    const scoreEl = HRV.createEl(['hrv-scoreText'], '', 'hrv-overlay');
    scoreEl.innerText = scoreText;
    scoreEl.style.color = '#' + color;
    if (color === 'ffffff' || color === 'ffff00' || color === '32c6bf') {
      scoreEl.style.textShadow = '0 0 3px #000, 0 0 2px #000';
    }
    const overlayRect = HRV.getBoundingClientRectIgnoreZoom('hrv-overlay');
    const elRect = HRV.getBoundingClientRectIgnoreZoom(el);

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
    const targetEl = e.target.closest('.hrv-selectable');
    const cardId = targetEl && targetEl.getAttribute('data-cardId');
    let selected = true;
    if (!targetEl || !targetEl.classList.contains('hrv-selectable')) {
      const selectEl = e.target.closest('.hrv-selectAll');
      if (selectEl) {
        if (document.querySelector('.hrv-selectable:not(.hrv-selected)')) {
          document.querySelectorAll('.hrv-selectable').forEach(el => el.classList.add('hrv-selected'));
        } else {
          document.querySelectorAll('.hrv-selected').forEach(el => el.classList.remove('hrv-selected'));
        }
        if (HRV.selectCallback) {
          HRV.selectCallback(targetEl, selected);
        } else {
          HRV.updateConfirmButton();
        }
        return;
      }
    } else if (targetEl.classList.contains('hrv-selected')) {
      targetEl.classList.remove('hrv-selected');
      if (cardId) {
        document.querySelectorAll(`[data-cardId="${cardId}"]`).forEach(el => el.classList.remove('hrv-selected'));
      }
      HRV.updateConfirmButton();
      selected = false;
    } else if (HRV.selectionMode === 'single') {
      document.querySelectorAll('.hrv-selected').forEach(el => el.classList.remove('hrv-selected'));
      targetEl.classList.add('hrv-selected');
      if (cardId) {
        document.querySelectorAll(`[data-cardId="${cardId}"]`).forEach(el => el.classList.add('hrv-selected'));
      }
    } else {
      targetEl.classList.add('hrv-selected');
      if (cardId) {
        document.querySelectorAll(`[data-cardId="${cardId}"]`).forEach(el => el.classList.add('hrv-selected'));
      }
    }
    if (targetEl) {
      if (HRV.selectCallback) {
        HRV.selectCallback(targetEl, selected);
      } else {
        HRV.updateConfirmButton();
      }
    }
    HRV.updateResponsiveButtons();
  },

  handleTabClick: (tab) => {
    const hrvEl = document.getElementById('hrv');
    const oldTabEl = document.querySelector('.hrv-tab-selected');
    const tabEl = document.getElementById(tab);
    if (!tabEl) {
      return;
    }
    if (tabEl.id === 'hrv-tab-all') {
      document.querySelectorAll('.hrv-tabContent').forEach(el => el.classList.remove('hrv-hidden'));
    } else {
      const activeTabContentEl = document.getElementById(tabEl.id.replace('tab', 'tabContent'));
      if (!activeTabContentEl) {
        return;
      }
      document.querySelectorAll('.hrv-tabContent').forEach(el => el.classList.add('hrv-hidden'));
      activeTabContentEl.classList.remove('hrv-hidden');
    }
    oldTabEl && oldTabEl.classList.remove('hrv-tab-selected');
    tabEl.classList.add('hrv-tab-selected');
    hrvEl.classList.add(tabEl.id);
    localStorage.setItem('hrv-tab', tabEl.id);
  },

  updateResponsiveButtons: () => {
    HRV.buttonQueue.forEach(([el, cb, color]) => {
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
      selector.forEach((s) => document.querySelectorAll(s).forEach((el) => el.classList.add('hrv-selectable')));
    } else {
      document.querySelectorAll(selector).forEach((el) => el.classList.add('hrv-selectable'));
    }
    HRV.selectionMode = multipleSelect ? 'multiple' : 'single';
  },

  lockIn: (selector = '.hrv-selected', noClean) => {
    document.querySelectorAll(selector).forEach((el) => {
      el.classList.add('hrv-lockedIn');
      el.classList.remove('hrv-selected');
    });
    if (!noClean) {
      HRV.cleanUp();
    }
  },

  resetTitleBar: (resetAction = true) => {
    HRV.buttonQueue = [];
    HRV.cleanUp(resetAction);
    HRV.titleBar && HRV.setTitleBar(HRV.titleBar);
    resetAction && (HRV.currentAction.updateActionButtonsCb = null);
    HRV.renderPlayer();
    HRV.resizeBoard();
    HRV.onUpdateActionButtons(HRV.stateName, HRV.actionButtonArgs);
  },

  getPlayerAvatarUrl: (playerId, size = 32) => { // size = 32 | 50 | 92 | 184
    const avatarEl = document.getElementById('avatar_' + playerId);
    if (avatarEl) {
      return avatarEl.getAttribute('src').replace('_32.', `_${size}.`);
    }
    return `https://x.boardgamearena.net/data/data/avatar/default_${size}.jpg`;
  },

  mockPlayer: (playerId) => {
    HRV.playerId = +(playerId || HRV.getActivePlayerId() || HRV.getActivePlayers()[0]);
    HRV.player_id = HRV.playerId;
    HRV.player = HRV.players[HRV.playerId];
    HRV.current_player_is_active = 1;
    HRV.resetTitleBar();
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

    // Add zombie buttons
    if (window.location.hostname === 'studio.boardgamearena.com') {
      const containerEl = HRV.createEl([], 'hrv-zombieButtons', document.documentElement);
      [1, 3, 5].forEach((n) => {
        const buttonEl = HRV.createEl(['bgabutton', 'bgabutton_blue'], `-${n}`, containerEl);
        buttonEl.innerText = `zombie(${n})`;
        buttonEl.onclick = () => {
          // Current location is {host}/{x}/{game}/?{...queryParams}
          // Send a GET request to {host}/{x}/{game}/{game}/debug_zombie.html?numCycles={n}&{...queryParams}&noerrortracking=true
          const queryParams = new URLSearchParams(window.location.search);
          queryParams.set('numCycles', n);
          queryParams.set('noerrortracking', 'true');
          const path = window.location.pathname.split('/').slice(1, 3).join('/') + '/' + window.location.pathname.split('/')[2];
          const url = `${window.location.origin}/${path}/debug_zombie.html?${queryParams.toString()}`;
          dojo.xhrGet({
            url,
            headers: { 'X-Request-Token': bgaConfig.requestToken },
            handleAs: 'json',
            load: (response) => {
              if (response && response.error) {
                HRV.error(response.error);
              }
            },
            error: (error) => console.log('Error while loading: ', error),
          });
        };
      });
    }
  },

  setTooltip: (id, title, body = '') => {
    if (body) {
      if (!body.includes('<')) {
        body = `<p>${body}</p>`;
      }
      HRV.addTooltip(id.id || id, `<h3>${HRV.translate(title)}</h3>${HRV.translate(body)}`, '');
      return;
    }
    HRV.addTooltip(id.id || id, HRV.translate(title), '');
  },

  repeatStr: (str, n) => {
    let result = '';
    for (let i = 0; i < n; ++i) {
      result += str;
    }
    return HRV.translate(result);
  },

  getPlayerEmblem: (playerId, id, parentEl, prepend) => {
    const emblemEl = HRV.createEl(['hrv-playerEmblem'], `${id}-player${playerId}`, parentEl, prepend);
    const color = (playerId === 1337) ? HRV.getAutomaColor() : HRV.players[playerId].color;
    emblemEl.style.borderColor = HRV.adjustLuminance(color, -5);
    emblemEl.style.backgroundColor = HRV.adjustLuminance(color, 5);
    if (playerId === 1337) {
      emblemEl.classList.add('hrv-playerEmblem-automa');
    } else {
      emblemEl.style.backgroundImage = `url(${HRV.getPlayerAvatarUrl(playerId)})`;
    }
    emblemEl.classList.remove('hrv-removeMe');
    return emblemEl;
  },

  applyPlayerAvatar: (playerId, parentEl) => {
    const avatarEl = HRV.createEl(['hrv-playerAvatar'], `-avatar`, parentEl);
    const color = (playerId === 1337) ? HRV.getAutomaColor() : HRV.players[playerId].color;
    avatarEl.style.borderColor = HRV.adjustLuminance(color, -5);
    avatarEl.style.backgroundColor = HRV.adjustLuminance(color, 5);
    if (playerId === 1337) {
      avatarEl.classList.add('hrv-playerEmblem-automa');
    } else {
      avatarEl.style.backgroundImage = `url(${HRV.getPlayerAvatarUrl(playerId)})`;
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
      const qtyStr = (qty !== '') ? `<span class="hrv-icon-qty${qty < 0 ? ' hrv-icon-qty-negative' : ''}">${qty}</span>` : '';
      const qtyClass = (qty !== '') ? ` hrv-icon-hasQty` : '';
      if (subtypeStr) {
        return `<nobr><span class="hrv-icon hrv-icon-${typeStr} hrv-icon-${typeStr}${subtypeStr}${qtyClass}"></span>${qtyStr}</nobr>`;
      }
      return `<nobr><span class="hrv-icon hrv-icon-${typeStr}${qtyClass}"></span>${qtyStr}</nobr>`;
    };

    return (msg || '')
      .replace(/\[BLDG(\d+)]/g, (_m, cardId) => HRV.getTooltipCardTitle(cardId, logId))
      .replace(/\[CHAR(\d+)]/g, (_m, charId) => HRV.getCharacterName(charId))
      .replace(/\[SPACE(\d+)]/g, (_m, spaceId) => HRV.getSpaceName(spaceId))
      .replace(/\[(WORKER|VP)(\d+)x?(\d*)]/g, (_m, type, pId, qty) => icon(type, HRV.getPlayerColorIndex(pId), qty))
      .replace(/\[(SEED|CROP)(\d?)x?(\d*)]/g, (_m, type, subtype, qty) => icon(type, subtype, qty))
      .replace(/\[(VP|COINS?|WATER|MAXWATER|FERT)([+-]?\d*)]/g, (_m, type, qty) => icon(type, '', qty))
      .replace(/\[(BUSH|FARMHOUSE|WORKER)([_\dA-Z]*)]/g, (_m, type, subtype) => icon(type, subtype));
  },

  getSelectedCardIds: (sourceEl) => {
    if (typeof sourceEl === 'string') {
      sourceEl = document.getElementById(sourceEl);
      if (!sourceEl) {
        return [];
      }
    }
    if (!sourceEl) {
      sourceEl = document;
    }
    const cardIds = [];
    sourceEl.querySelectorAll('.hrv-card.hrv-selected').forEach(el =>
        cardIds.includes(+el.id.replace(/\D/g, '')) || cardIds.push(+el.id.replace(/\D/g, '')));
    return cardIds;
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
    const selectedEl = sourceEl.querySelector('.hrv-selected');
    return selectedEl ? +selectedEl.id.replace(/^.*?(\d*)$/g, '$1') : 0;
  },

  performAction: (action, data = {}, checkAction = action, lock = true) => {
    if (checkAction !== false && !HRV.checkAction(checkAction)) {
      return;
    }
    if (window.g_archive_mode && !(window.g_gamelogs && window.g_gamelogs[gameui.next_archive_index])) {
      return;
    }
    data.lock = lock ? true : undefined;
    const moveNbrEl = document.getElementById('move_nbr');
    data.metaMoveId = moveNbrEl && +moveNbrEl.innerText && !isNaN(+moveNbrEl.innerText) ? +moveNbrEl.innerText : -1;
    data.metaMoveId = Math.max(data.metaMoveId, HRV.metaMoveId + 1) || 0;
    Object.keys(data).forEach(key => Array.isArray(data[key]) && (data[key] = data[key].join(';')));
    HRV.ajaxcall('/harvest/harvest/' + action + '.html', data, HRV, () => {}, () => {});
  },
});
