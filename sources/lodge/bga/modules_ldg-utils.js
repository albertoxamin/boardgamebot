// noinspection JSUnusedGlobalSymbols,DuplicatedCode

/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Lodge implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * ldg-utils.js
 *
 * Utility functions
 */

LDG = Object.assign(LDG, {

  buttonIndex: 0,
  logIndex: 0,
  removalTimeout: null,
  removalTimestamp: 0,
  buttonQueue: [],

  arraySum: (array) => array.reduce((a, b) => a + b, 0),

  getMoveNumber: () => {
    const moveIds = Object.values(LDG.log_to_move_id || []);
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
<ul class="ldg-bullet-list">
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
      LDG.openDialog(`${LDG.game_name_displayed} is in alpha`, body, 'ldg-alphaDialog');
    };

    const moveNumber = LDG.getMoveNumber();

    if (!LDG.players[LDG.playerId] || moveNumber > Object.keys(LDG.players).length * 3 || !LDG.gameisalpha || window.g_gamelogs) {
      // Don't show the dialog for spectators or after the first round of moves
      return;
    }

    showDialog();
  },

  isNonEnglish: () => _('$locale') !== 'en',

  forceRenders: () => {
    if (LDG.renderTimeout.board) {
      LDG.renderBoard();
    }
    LDG.playerList.forEach((playerId) => LDG.renderTimeout[playerId] && LDG._renderPlayer(playerId));
    if (LDG.renderTimeout.automa) {
      LDG.renderAutoma();
    }
  },

  renderBoard: (delay = false) => {
    if (LDG.renderTimeout.board) {
      clearTimeout(LDG.renderTimeout.board);
      LDG.renderTimeout.board = 0;
    }
    if (!delay) {
      LDG._renderBoard();
      return;
    }
    LDG.renderTimeout.board = setTimeout(() => LDG._renderBoard(), 20);
  },

  renderPlayer: (playerId = LDG.playerId, delay = false) => {
    if (playerId === true) {
      delay = true;
      playerId = LDG.playerId;
    }
    const player = LDG.players[playerId];
    const playerBlockEl = LDG.bga.playerPanels.getElement(playerId);
    if (!player || !playerBlockEl) {
      return;
    }
    if (LDG.renderTimeout[playerId]) {
      clearTimeout(LDG.renderTimeout[playerId]);
      LDG.renderTimeout[playerId] = 0;
    }
    if (!delay) {
      LDG._renderPlayer(playerId);
      return;
    }
    LDG.renderTimeout[playerId] = setTimeout(() => LDG._renderPlayer(playerId), 20);
  },

  scheduleRemoval: (delay = 100) => {
    const removeElements = () => {
      document.querySelectorAll('.ldg-removeMe,.ldg-slideMe').forEach((el) => {
        if (el.dataset.removeto) {
          LDG.slideElementOver(el, el.dataset.removeto, 0, 500, 1);
        } else if (el.classList.contains('ldg-slideMe')) {
          LDG.slideElementOver(el, 'ldg-offscreen', 0, 500, 1);
        } else {
          el.remove();
        }
      });
      LDG.removalTimeout = null;
    };
    const newTimestamp = +(new Date()) + delay;
    if (LDG.removalTimeout) {
      if (newTimestamp < LDG.removalTimestamp) {
        return;
      }
      clearTimeout(LDG.removalTimeout);
    }
    LDG.removalTimestamp = newTimestamp;
    LDG.removalTimeout = setTimeout(removeElements, delay + 50);
  },

  capitalize: (str) => str.charAt(0).toLocaleUpperCase() + str.substring(1),

  error: (msg, params) => {
    TBP.showMessage(LDG.translate(dojo.string.substitute(msg, params)), 'error');
  },

  warn: (msg, params) => {
    TBP.showMessage(LDG.translate(dojo.string.substitute(msg, params)), 'warning');
  },

  showAnimations: () => document.getElementById('ldg')
      && !document.getElementById('ldg').classList.contains('ldg-initializing') && !LDG.instantaneousMode,

  slideElementFrom: (el, fromParent, toParent, delay = 100, duration = 750, remove = 0, cb = null) => {
    if (!el || !fromParent || !toParent) {
      return;
    } else if (typeof el === 'string') {
      return LDG.slideElementFrom(document.getElementById(el), fromParent, toParent, delay, duration, remove, cb);
    } else if (typeof fromParent === 'string') {
      return LDG.slideElementFrom(el, document.getElementById(fromParent), toParent, delay, duration, remove, cb);
    } else if (typeof toParent === 'string') {
      return LDG.slideElementFrom(el, fromParent, document.getElementById(toParent), delay, duration, remove, cb);
    }

    const cb2 = (el) => {
      el && (el.style.position = 'relative');
      cb && cb(el);
    };

    if (!LDG.showAnimations()) {
      duration = 0;
      delay = 0;
    }

    setTimeout(() => {
      const overEl = document.getElementById('ldg-overlay');
      overEl.append(el);
      el.style.position = 'absolute';
      el.style.left = '0';
      el.style.top = '0';

      const fromRect = LDG.getBoundingClientRectIgnoreZoom(fromParent);
      const elRect = LDG.getBoundingClientRectIgnoreZoom(el);

      const fromCenter = [fromRect.x + fromRect.width / 2, fromRect.y + fromRect.height / 2];
      const elCenter = [elRect.x + elRect.width / 2, elRect.y + elRect.height / 2];

      el.style.left = (fromCenter[0] - elCenter[0]) + 'px';
      el.style.top = (fromCenter[1] - elCenter[1]) + 'px';
      LDG.slideElementOver(el, toParent, 0, duration, remove, cb2);
    }, delay);
  },

  /**
   * @param el {HTMLElement}
   * @param replace {boolean}
   * @returns {HTMLElement}
   * @private
   */
  _projectElement: (el, replace = false) => {
    const overEl = document.getElementById('ldg-overlay');
    let parentEl = el.parentElement;
    const elRect = LDG.getBoundingClientRectIgnoreZoom(el);
    const srcW = getComputedStyle(el).width;
    const srcH = getComputedStyle(el).height;

    const centerY = elRect.y + elRect.height / 2;
    const centerX = elRect.x + elRect.width / 2;

    const shadowEl = el.cloneNode(true);
    shadowEl.id = '';

    let fullMatrix = window.getComputedStyle(el).transform;
    if (fullMatrix === 'none') {
      fullMatrix = '';
    }
    while (parentEl !== overEl.parentElement && parentEl !== null) {
      const matrix = window.getComputedStyle(parentEl).transform;

      if (matrix && matrix !== 'none' && !parentEl.closest('.ldg-flipped')) {
        fullMatrix += ' ' + matrix;
      }
      parentEl = parentEl.parentElement;
    }

    overEl.appendChild(shadowEl);
    shadowEl.style.position = 'absolute';
    shadowEl.style.transformOrigin = 'center';
    shadowEl.style.transform = fullMatrix;
    shadowEl.style.top = '0';
    shadowEl.style.left = '0';
    shadowEl.style.width = srcW;
    shadowEl.style.height = srcH;

    const cloneRect = LDG.getBoundingClientRectIgnoreZoom(shadowEl);

    // centerX/Y is where the center point must be
    // I need to calculate the offset from top and left
    // Therefore I remove half of the dimensions + the existing offset
    const offsetY = centerY - cloneRect.height / 2 - cloneRect.y;
    const offsetX = centerX - cloneRect.width / 2 - cloneRect.x;

    shadowEl.remove();

    if (replace) {
      overEl.appendChild(el);
      el.style.transitionProperty = 'none';
      el.style.position = 'absolute';
      el.style.transformOrigin = 'center';
      el.style.transform = fullMatrix;
      el.style.left = offsetX + 'px';
      el.style.top = offsetY + 'px';
      el.style.width = srcW;
      el.style.height = srcH;
      return el;
    } else {
      const cloneEl = el.cloneNode(true);
      overEl.appendChild(cloneEl);
      cloneEl.style.position = 'absolute';
      cloneEl.style.transformOrigin = 'center';
      cloneEl.style.transform = fullMatrix;
      cloneEl.style.left = offsetX + 'px';
      cloneEl.style.top = offsetY + 'px';
      cloneEl.style.width = srcW;
      cloneEl.style.height = srcH;
      cloneEl.id = '';
      return cloneEl;
    }
  },

  popElementUp: (el, duration = 300) => {
    if (typeof el === 'string') {
      el = document.getElementById(el);
    }
    if (!LDG.showAnimations() || el.classList.contains('ldg-animating') || el.classList.contains('ldg-poppedUp')) {
      // We're not animating right now OR this element is already animating OR this element is already popped up
      return;
    }
    el.classList.add('ldg-animating', 'ldg-poppedUp');

    LDG._projectElement(el, true);
    el.style.transitionProperty = 'all';
    el.style.transitionDuration = duration + 'ms';
    el.style.transitionTimingFunction = 'ease-out';

    // Move it up by 80% of height
    setTimeout(() => {
      const rect = LDG.getBoundingClientRectIgnoreZoom(el);
      el.style.top = (parseFloat(el.style.top) - rect.height * 0.8) + 'px';
    }, 10);

    setTimeout(() => {
      el.classList.remove('ldg-animating');
      el.style.removeProperty('transition-property');
      el.style.removeProperty('transition-duration');
      el.style.removeProperty('transition-timing-function');
    }, duration + 20);

    return el;
  },

  /**
   * @param el {HTMLElement|string}
   * @param newParent {HTMLElement|string|function}
   * @param delay {number}
   * @param duration {number}
   * @param remove {number|boolean}
   * @param cb {function?}
   * @return {boolean} True if animation occurred
   */
  slideElementOver: (el, newParent, delay = 100, duration = 750, remove = 0, cb = null) => {
    const addToNewParent = (el) => typeof newParent === 'function' ? newParent(el) : newParent.append(el);
    if (!el || !newParent) {
      return false;
    } else if (typeof el === 'string') {
      return LDG.slideElementOver(document.getElementById(el), newParent, delay, duration, remove, cb);
    } else if (typeof newParent === 'string') {
      return LDG.slideElementOver(el, document.getElementById(newParent), delay, duration, remove, cb);
    } else if (el.parentElement === newParent || el.classList.contains('ldg-clone')) {
      return false;
    } else if (!el.parentElement) {
      addToNewParent(el);
      return false;
    } else if (typeof newParent === 'function') {
      // Check to see if it's already in the correct spot: call the function with a dummy element and see if the element is a sibling
      const dummyEl = document.createElement('div');
      newParent(dummyEl);
      if (dummyEl.previousElementSibling === el || dummyEl.nextElementSibling === el) {
        dummyEl.remove();
        return false;
      }
      dummyEl.remove();
    }
    el.classList.remove('ldg-removeMe', 'ldg-slideMe', 'ldg-poppedUp', 'ldg-cleaningUp');

    if (
        typeof newParent !== 'function' && newParent.offsetParent === null && newParent.id !== 'ldg-offscreen'
        || !LDG.showAnimations()
        || el.classList.contains('ldg-animating')) {
      // Parent is invisible OR we're not animating right now OR this element is already animating
      if (remove) {
        el.remove();
      } else {
        addToNewParent(el);
      }
      cb && cb(el);
      return false;
    }

    el.classList.add('ldg-animating');
    // Create a copy at the source position
    const srcPlaceholderEl = el.cloneNode(true);
    srcPlaceholderEl.id = `${el.id}-srcClone`;
    srcPlaceholderEl.classList.add('ldg-clone');
    el.parentElement.replaceChild(srcPlaceholderEl, el);
    addToNewParent(el);

    // Create a copy for animation
    const animEl = LDG._projectElement(srcPlaceholderEl);
    animEl.id = `${el.id}-animClone`;
    animEl.classList.add('ldg-clone');
    const zIndex = window.getComputedStyle(animEl).zIndex;
    if (zIndex === 'auto' || +zIndex < 10) {
      animEl.style.zIndex = '10';
    }
    el.style.transitionProperty = 'none';
    el.style.opacity = '0';
    el.style.left = '';
    el.style.top = '';


    const animCb = () => {
      // Create a temporary element projected at the destination position to determine the final position
      const projectedDestEl = LDG._projectElement(el);
      projectedDestEl.id = `${el.id}-dest`;
      const destX = projectedDestEl.style.left;
      const destY = projectedDestEl.style.top;
      const destW = getComputedStyle(projectedDestEl).width;
      const destH = getComputedStyle(projectedDestEl).height;
      const destTransform = projectedDestEl.style.transform;
      projectedDestEl.remove();

      srcPlaceholderEl.style.transitionProperty = 'none';
      srcPlaceholderEl.style.opacity = '0';
      animEl.style.transitionProperty = 'all';
      animEl.style.transitionDuration = duration + 'ms';
      animEl.style.transitionTimingFunction = 'ease-out';
      animEl.style.left = destX;
      animEl.style.top = destY;
      animEl.style.width = destW;
      animEl.style.height = destH;
      animEl.style.transform = destTransform;

      setTimeout(() => {
        srcPlaceholderEl.remove();
        if (remove) {
          el.remove();
        } else {
          el.style.removeProperty('opacity');
        }
        setTimeout(() => {
          animEl.remove();
          if (!remove) {
            el.classList.remove('ldg-animating');
            el.style.removeProperty('transition-property');
          }
        }, 10);
        cb && cb(el);
      }, duration);
    };

    setTimeout(animCb, delay || 10);
    return true;
  },

  addSound: (sound) => {
    if (document.getElementById(`audiosrc_ssn-${sound}`)) {
      return;
    }
    document.getElementById('ldg').insertAdjacentHTML('afterend',
        `<audio id="audiosrc_ssn-${sound}" src="${g_gamethemeurl}img/${sound}.mp3" preload="none"></audio>`
        + `<audio id="audiosrc_o_ssn-${sound}" src="${g_gamethemeurl}img/${sound}.ogg" preload="none"></audio>`);
  },

  playSound: (sound) => {
    if (LDG.showAnimations()) {
      window.playSound(`ldg-${sound}`);
    }
  },

  addResourceCounter: (player, resourceType, resourceEl, max = '', value = player[resourceType] || 0, icon = resourceType) => {
    if (!player || !resourceEl) {
      return;
    }
    if (Array.isArray(value)) {
      value = value.length;
    }
    const slotEl = LDG.createEl(['ldg-resource-slot', `ldg-resource-slot-${resourceType}`], `-${resourceType}`, resourceEl);
    LDG.createEl(['ldg-resource-icon', 'ldg-icon', `ldg-icon-${icon}`, 'ldg-icon-hasQty'], `-icon`, slotEl);
    const qtyEl = LDG.createEl(['ldg-icon-qty'], '-qty', slotEl);
    if (max) {
      const maxEl = LDG.createEl(['ldg-resource-max'], '-max', slotEl);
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
    const buttonEl = LDG.addButton(text, subMethod, isActive() ? color : 'disabled', id);
    if (errorMessage && !isActive()) {
      if (typeof errorMessage === 'function') {
        LDG.setTooltip(buttonEl, errorMessage());
      } else {
        LDG.setTooltip(buttonEl, errorMessage);
      }
    } else {
      LDG.removeTooltip(buttonEl);
    }
    LDG.buttonQueue.push([buttonEl, isActive, color, errorMessage]);
    return buttonEl;
  },

  addButton: (text, method, color = null, id = null, parentEl = null) => {
    const callback = (typeof method === 'function') ? method : LDG[method];
    if (!id) {
      id = LDG.buttonIndex++;
    }
    if (document.getElementById(`ldg-button${id}`)) {
      document.getElementById(`ldg-button${id}`).remove();
    }
    const el = document.createElement('a');
    el.id = `ldg-button${id}`;
    el.setAttribute('onclick', 'return false');
    el.innerHTML = LDG.translate(text);
    el.classList.add('action-button', 'bgabutton', 'bgabutton_blue');
    if (color && color !== 'blue') {
      el.classList.remove('bgabutton_blue');
      el.classList.add('bgabutton_' + color);
    }
    setTimeout(() => el && (el.onclick = callback), 300);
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

  addUndoButton: () => {
    if (LDG.board.undoAvail > 0 || (LDG.player || {}).undoAvail > 0) {
      LDG.addButton(_('Undo'), () => LDG.performAction('actionUndo', {}, false, false), 'red', 'Undo');
    }
  },

  getTitleBar: () => document.getElementById('pagemaintitletext').innerHTML,

  setTitleBar: (msg, params = {}) => {
    params.you = `<span style="font-weight:bold;color:#${LDG.player.color}">${__('lang_mainsite', 'You')}</span>`;
    document.getElementById('pagemaintitletext').innerHTML = LDG.translate(dojo.string.substitute(msg, params));
    document.getElementById('generalactions').innerHTML = '';
    LDG.buttonQueue = [];
  },

  createInfoEl: (prepend = 0, id = 'ldg-info') =>
      LDG.createEl(['ldg-info', 'player-board', 'current-player-board'], id, 'player_boards', prepend),

  /**
   * @param {string[]} classList
   * @param {string|HTMLElement} id
   * @param {string|HTMLElement} parentEl
   * @param {number|boolean} prepend
   */
  createEl: (classList, id = undefined, parentEl = 'ldg-offscreen', prepend = 0) => {
    if (typeof parentEl === 'string') {
      parentEl = document.getElementById(parentEl);
    }
    if (id && id.indexOf('-') === 0 && parentEl) {
      id = parentEl.id + id;
    }
    if (id && document.getElementById(id)) {
      const el = document.getElementById(id);
      el.classList.remove('ldg-removeMe', 'ldg-slideMe', 'ldg-cleaningUp');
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

  /**
   * @param {object} options
   * @param {string|HTMLElement?} options.parentEl
   * @param {string?} options.id
   * @param {number?} options.min
   * @param {number?} options.max
   * @param {number?} options.step
   * @param {number?} options.value
   * @param {boolean?} options.wrap
   * @param {function?} options.labelCb
   */
  addRangeWidget: ({
    parentEl = 'generalactions',
    id = 'Range', min = 0,
    max = -1,
    step = 1,
    value = min,
    wrap = false,
    labelCb = (x) => x
  }) => {
    let qty = value;
    const updateQty = (q) => {
      qty = q;
      if (qty < min) {
        qty = wrap ? max : min;
      }
      if (qty >= max && max >= min) {
        qty = wrap ? min : max;
      }
      document.getElementById(`ldg-buttonPrev${id}`).classList.toggle('bgabutton_disabled', qty <= min && !wrap);
      document.getElementById(`ldg-buttonPrev${id}`).classList.toggle('bgabutton_gray', qty > min || wrap);
      document.getElementById(`ldg-buttonNext${id}`).classList.toggle('bgabutton_disabled', qty >= max && !wrap);
      document.getElementById(`ldg-buttonNext${id}`).classList.toggle('bgabutton_gray', qty < max || wrap);
      document.getElementById(`ldg-rangeWidget${id}`).innerHTML = LDG.translate(labelCb(qty));
    };
    LDG.addButton('&lt;', () => updateQty(qty - step), 'gray', `Prev${id}`, parentEl);
    LDG.createEl(['ldg-rangeWidget'], `ldg-rangeWidget${id}`, parentEl);
    LDG.addButton('&gt;', () => updateQty(qty + step), 'gray', `Next${id}`, parentEl);
    updateQty(qty);
    return { get: () => qty, set: (v) => updateQty(v) };
  },

  showCardListPopup: (title, cardIds, header = '') => {
    LDG.openDialog(title,
        header
        + `<div class="ldg-cardList">`
        + cardIds.map((cardId, i) => {
          const cardEl = LDG.getCardEl(cardId, `ldg-cardList${i}`);
          const html = cardEl.outerHTML;
          cardEl.remove();
          return html;
        }).join('')
        + `</div>`,
        'ldg-card-dialog');
  },

  createCardBlock: (id, title = '', cardIds = [], parentEl = 'ldg', prepend = 0, classNames = ['ldg-closable']) => {
    const cardsOuterEl = LDG.createEl(classNames.concat(['whiteblock']), `ldg-${id}-outer`, parentEl, prepend);
    if (title) {
      const titleEl = LDG.createEl(['ldg-containerTitle'], `ldg-${id}-title`, cardsOuterEl);
      if (!title.includes('(')) {
        titleEl.innerHTML = title + ` (${cardIds.length})`;
      }
    }
    if (cardIds.length || classNames.includes('ldg-forceShow')) {
      cardsOuterEl.style.display = '';
      setTimeout(() => cardsOuterEl.style.display = '', 100);
    } else {
      setTimeout(() => cardsOuterEl.style.display = 'none', 100);
    }
    const cardsEl = LDG.createEl(['ldg-cardContainer'], `ldg-${id}`, cardsOuterEl);
    cardsEl.querySelectorAll('.ldg-card:not(.ldg-clone)').forEach((el) => el.classList.add('ldg-slideMe'));
    let prevCardEl;
    const insertCard = (el) => {
      if (el.previousSibling === prevCardEl) {
        return;
      }
      if (prevCardEl) {
        prevCardEl.after(el);
      } else if (el.parentElement !== cardsEl || el.previousSibling) {
        cardsEl.prepend(el);
      }
    };
    cardIds.filter(Boolean).forEach((cardId) => {
      const cardEl = LDG.getCardEl(cardId);
      if (cardEl.parentElement === cardsEl) {
        insertCard(cardEl);
      } else {
        LDG.slideElementOver(cardEl, insertCard, 10, 600);
      }
      prevCardEl = cardEl;
    });
    LDG.scheduleRemoval(50);
    return cardsEl;
  },

  format_string_recursive: function (log, args) {
    if (log === null) {
      console.error('format_string_recursive called with a null string with args:', args);
      return 'null_tr_string';
    }
    let formattedString = '';
    if (log) {
      const clientTranslatedString = LDG.clienttranslate_string(log);
      if (clientTranslatedString === null) {
        this.showMessage('Missing translation for `' + log + '`', 'error');
        console.error('Missing translation for `' + log + '`', 'error');
        return '';
      }
      const { i18n = [] } = (args || {});
      (i18n || []).forEach(key => args[key] = LDG.clienttranslate_string(args[key]));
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
        console.warn('Bad substitution', log, args);
        formattedString = clientTranslatedString;
      }
    }
    return LDG.translate(formattedString, LDG.logIndex++);
  },

  openDialog: (title, content, id = 'dialog') => {
    const dialog = new ebg.popindialog();
    dialog.create('ldg-' + id);
    dialog.setTitle(title);
    dialog.setContent(content);
    dialog.show();
  },

  updatePlayer: (playerId, player = null) => {
    const sanitizedArrays = ['hand'];
    if (!LDG.players[playerId] || !player) {
      // This is a bad player ID; don't update
      return;
    }
    player && Object.entries(player).forEach(([key, value]) => {
      if (!sanitizedArrays.includes(key) || LDG.playerId !== +playerId || Array.isArray(player[key]) && player[key].some(Number)) {
        LDG.players[playerId][key] = value;
      }
    });
    LDG.renderPlayer(+playerId, true);
  },

  displayScoreSheet: (rows = [{ scores: [] }], title = _('Final scores'), titleParams = {}, rowDelay = 0, showWinner = false) => {

    const { playerList } = LDG;
    // if (playerList.length === 1) {
    //   playerList = [playerList[0], 1337];
    // }
    let content = `<table class="ldg-scoreSheet"><thead><tr><td></td><td>${
      playerList.map((id) => LDG.getPlayerName(id, true)).join('</td><td>')
    }</td></tr></thead><tbody>`;
    rows.forEach((row) => {
      const { label, args: params = {}, hidden = false, highlight = false } = row;
      const cssClasses = highlight ? ['ldg-highlight'] : [];
      const i18nLabel = LDG.format_string_recursive(label, params);
      if (!label || hidden) {
        return;
      }
      if (label.match(/total/i)) {
        cssClasses.push('ldg-total');
      }
      if (rowDelay) {
        cssClasses.push('ldg-delayed');
      }
      content += `<tr class="${cssClasses.join(' ')}"><td>${LDG.translate(i18nLabel)}</td>`;
      playerList.forEach(playerId => {
        content += `<td>${row.scores[playerId]}</td>`;
      });
      content += `</tr>`;
    });
    content += `</tbody></table><div id="ldg-scoreSheet-footer" class="ldg-delayed"></div>`;
    const i18nTitle = title ? LDG.format_string_recursive(title, titleParams || {}) : _('Final scores');
    LDG.openDialog(LDG.translate(i18nTitle), content, 'scoreSheet');
    let delay = rowDelay;
    document.querySelectorAll('.ldg-delayed').forEach((el) => {
      setTimeout(() => el && el.classList.remove('ldg-delayed'), delay);
      delay += rowDelay;
    });
    if (showWinner) {
      const totals = rows[rows.length - 1].scores;
      const winningScore = Object.values(totals).reduce((a, b) => +a > +b ? +a : +b, -1);
      const winningPlayerIds = Object.entries(totals).filter(([, score]) => +score === +winningScore).map(([playerId]) => +playerId);
      setTimeout(() => {
        const scoreEl = document.getElementById('ldg-scoreSheet-footer');
        if (!scoreEl || LDG.playerList.length === 1) {
          return;
        }
        if (winningPlayerIds.length !== 1) {
          const lastWinner = LDG.playerList.findLast((id) => winningPlayerIds.includes(id));
          const winnerName = LDG.getPlayerName(lastWinner, false);
          scoreEl.innerHTML = _('${player} wins! (Tie goes to players later in turn order.)').replace('${player}', winnerName);
        } else {
          const winnerName = LDG.getPlayerName(winningPlayerIds[0], false);
          scoreEl.innerHTML = _('${player} wins!').replace('${player}', winnerName);
        }
      }, delay);
    }
    return delay;
  },

  setupPreferences: function () {
    // Add zombie buttons
    if (window.location.hostname === 'studio.boardgamearena.com') {
      const containerEl = LDG.createEl([], 'ldg-zombieButtons', document.documentElement);
      [1, 3, 5].forEach((n) => {
        const buttonEl = LDG.createEl(['bgabutton', 'bgabutton_blue'], `-${n}`, containerEl);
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
                LDG.error(response.error);
              }
            },
            error: (error) => console.log('Error while loading: ', error),
          });
        };
      });
    }
  },

  getPlayer: (playerId = LDG.playerList[0]) => playerId === 1337 ? LDG.board.automa : LDG.players[playerId],

  getPlayerName: (playerId, addEmblem = false) => {
    /*
    const emblemEl = LDG.createEl(['ldg-playerEmblem'], `${id}-player${playerId}`, parentEl, prepend);
    const color = (playerId === 1337) ? LDG.getAutomaColor() : LDG.players[playerId].color;
    emblemEl.style.borderColor = LDG.adjustLuminance(color, -5);
    emblemEl.style.backgroundColor = LDG.adjustLuminance(color, 5);
    if (playerId === 1337) {
      emblemEl.classList.add('ldg-playerEmblem-automa');
    } else {
      emblemEl.style.backgroundImage = `url(${LDG.getPlayerAvatarUrl(playerId)})`;
    }
    emblemEl.classList.remove('ldg-removeMe');
    return emblemEl;
     */
    if (playerId === 1337) {
      const emblemHtml = addEmblem
          ? `<div class="ldg-playerEmblem ldg-playerEmblem-automa" style="border-color:${
        LDG.adjustLuminance(LDG.getAutomaColor(), -5)};background-color:${LDG.adjustLuminance(LDG.getAutomaColor(), 5)}"></div> `
          : '';
      return `<b style="color:#${LDG.getAutomaColor()}">${emblemHtml}${_('CPU')}</b>`;
    }
    const player = LDG.players[playerId];
    if (!player) {
      return '';
    }
    const emblemHtml = addEmblem
        ? `<div class="ldg-playerEmblem" style="border-color:${LDG.adjustLuminance(player.color, -5)};background-color:${
      LDG.adjustLuminance(player.color, 5)};background-image:url(${LDG.getPlayerAvatarUrl(playerId)})"></div> `
        : '';
    return `<b style="color:#${player.color}">${emblemHtml}${player.name}</b>`;
  },

  getSelectionState: () => {
    const selectionState = {};
    ['new', 'selected', 'selectable', 'unusable', 'unselectable', 'selecting', 'flipping', 'transformed'].forEach((className) => {
      selectionState[className] = [];
      document.querySelectorAll(`.${className}`).forEach((el) => selectionState[className].push(el.id));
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
    LDG.selectCallbacks.push(cb);
  },

  cleanUp: (resetAction = false) => {
    Object.keys(LDG.getSelectionState()).forEach(className => {
      document.querySelectorAll('.ldg-' + className).forEach((el) => el.classList.remove('ldg-' + className));
    });
    LDG.selectionMode = 'single';
    LDG.selectCallbacks = [];
    if (resetAction) {
      document.querySelectorAll('.ldg-cleanMe').forEach((el) => {
        el.classList.add('ldg-cleaningUp');
        setTimeout(() => {
          if (el && el.classList.contains('ldg-cleaningUp')) {
            el.remove();
          }
        }, 300);
      });
      document.querySelectorAll('.ldg-lockedIn').forEach((el) => el.classList.remove('ldg-lockedIn'));
      LDG.renderBoard();
    }
  },

  addConfirmButton: (action, text = undefined, enabled = false, id = '') => {
    const cb = () => {
      const el = document.getElementById(id || 'ldg-button-confirm');
      if (el.classList.contains('bgabutton_disabled')) {
        return;
      }
      action();
    };
    TBP.addActionButton(id || `ldg-button-confirm`, LDG.translate(text || _('Confirm')), cb, null, null, 'blue');
    const el = document.getElementById(id || `ldg-button-confirm`);
    if (!el) {
      return;
    }
    el.classList.add('ldg-confirmButton');
    if (!enabled) {
      el.classList.remove('bgabutton_blue');
      el.classList.add('bgabutton_disabled');
    }
    return el;
  },

  addCancelButton: (action = LDG.resetTitleBar) => LDG.addButton(_('Cancel'), action, 'red', `ldg-button-cancel`),

  updateConfirmButtons: () => {
    const enable = !!document.querySelector('.ldg-selected');
    document.querySelectorAll('.ldg-confirmButton').forEach((el) => {
      el.classList.toggle('bgabutton_disabled', !enable);
      el.classList.toggle('bgabutton_blue', enable);
    });
  },

  showScore: (id, color, vp, duration = 2500) => {
    const el = (typeof id === 'string') ? document.getElementById(id) : id;
    if (!el) {
      return;
    }
    const scoreText = typeof vp === 'string' ? vp : (vp >= 0) ? `+${vp}` : `${vp}`;
    const scoreEl = LDG.createEl(['ldg-scoreText'], '', 'ldg-overlay');
    scoreEl.innerText = scoreText;
    scoreEl.style.color = '#' + color;
    if (['ffffff', 'ffff00', '32c6bf', 'ffcf01'].includes(color)) {
      scoreEl.style.textShadow = '0 0 3px #000, 0 0 2px #000';
    }
    const overlayRect = LDG.getBoundingClientRectIgnoreZoom('ldg-overlay');
    const elRect = LDG.getBoundingClientRectIgnoreZoom(el);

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
    const closableToggleEl = e.target.closest('.ldg-closable .ldg-containerTitle:not(.ldg-toggled)');
    if (closableToggleEl) {
      closableToggleEl.classList.add('ldg-toggled');
      setTimeout(() => closableToggleEl.classList.toggle('ldg-closed'), 10);
      setTimeout(() => closableToggleEl.classList.remove('ldg-toggled'), 350);
      return;
    }
    const targetEl = e.target.closest('.ldg-selectable');
    const cardId = targetEl && targetEl.getAttribute('data-cardId');
    let selected = true;
    if (!targetEl || !targetEl.classList.contains('ldg-selectable')) {
      const selectEl = e.target.closest('.ldg-selectAll');
      if (selectEl) {
        if (document.querySelector('.ldg-selectable:not(.ldg-selected)')) {
          document.querySelectorAll('.ldg-selectable').forEach((el) => el.classList.add('ldg-selected'));
        } else {
          document.querySelectorAll('.ldg-selected').forEach((el) => el.classList.remove('ldg-selected'));
        }
        if (LDG.selectCallbacks.length) {
          LDG.selectCallbacks.forEach((cb) => cb(targetEl, selected));
        } else {
          LDG.updateConfirmButtons();
        }
        return;
      }
    } else if (targetEl.classList.contains('ldg-selected')) {
      targetEl.classList.remove('ldg-selected');
      if (cardId) {
        document.querySelectorAll(`[data-cardId="${cardId}"]`).forEach((el) => el.classList.remove('ldg-selected'));
      }
      LDG.updateConfirmButtons();
      selected = false;
    } else if (LDG.selectionMode === 'single') {
      document.querySelectorAll('.ldg-selected').forEach((el) => el.classList.remove('ldg-selected'));
      targetEl.classList.add('ldg-selected');
      if (cardId) {
        document.querySelectorAll(`[data-cardId="${cardId}"]`).forEach((el) => el.classList.add('ldg-selected'));
      }
    } else {
      targetEl.classList.add('ldg-selected');
      if (cardId) {
        document.querySelectorAll(`[data-cardId="${cardId}"]`).forEach((el) => el.classList.add('ldg-selected'));
      }
      if (typeof LDG.selectionMode === 'number' && LDG.getSelectedIds().length > LDG.selectionMode) {
        const unselectEl = Array.from(document.querySelectorAll('.ldg-selected')).find((el) => el !== targetEl);
        unselectEl && unselectEl.classList.remove('ldg-selected');
        const unselectCardId = unselectEl && unselectEl.getAttribute('data-cardId');
        if (unselectCardId) {
          document.querySelectorAll(`[data-cardId="${unselectCardId}"]`).forEach((el) => el.classList.remove('ldg-selected'));
        }
      }
    }
    if (targetEl) {
      if (LDG.selectCallbacks.length) {
        LDG.selectCallbacks.forEach((cb) => cb(targetEl, selected));
      } else {
        LDG.updateConfirmButtons();
      }
    }
    LDG.updateResponsiveButtons();
  },

  handleTabClick: (tab, force = false) => {
    const ssnEl = document.getElementById('ldg');
    const oldTabEl = document.querySelector('.ldg-tab-selected');
    const tabEl = document.getElementById(tab);
    if (!tabEl || oldTabEl && oldTabEl.id === 'ldg-tab-all' && !force) {
      return;
    }
    if (tabEl.id === 'ldg-tab-all') {
      document.querySelectorAll('.ldg-tabContent').forEach((el) => el.classList.remove('ldg-hidden'));
    } else {
      const tabContent = tabEl.id.replace('tab', 'tabContent');
      const activeTabContentEls = document.querySelectorAll(`.${tabContent}, #${tabContent}`);
      if (!activeTabContentEls.length) {
        return;
      }
      document.querySelectorAll('.ldg-tabContent').forEach((el) => el.classList.add('ldg-hidden'));
      activeTabContentEls.forEach((el) => el.classList.remove('ldg-hidden'));
    }
    oldTabEl && oldTabEl.classList.remove('ldg-tab-selected');
    tabEl.classList.add('ldg-tab-selected');
    ssnEl.classList.add(tabEl.id);
    localStorage.setItem('ldg-tab', tabEl.id);
  },

  updateResponsiveButtons: () => {
    LDG.buttonQueue.forEach(([buttonEl, isActive, color, errorMessage]) => {
      if (isActive()) {
        buttonEl.classList.add('bgabutton_' + color);
        buttonEl.classList.remove('bgabutton_disabled');
      } else {
        buttonEl.classList.remove('bgabutton_' + color);
        buttonEl.classList.add('bgabutton_disabled');
      }
      if (errorMessage && !isActive()) {
        if (typeof errorMessage === 'function') {
          LDG.setTooltip(buttonEl, errorMessage());
        } else {
          LDG.setTooltip(buttonEl, errorMessage);
        }
      } else {
        LDG.removeTooltip(buttonEl);
      }
    });
  },

  selectable: (selector, multipleSelect) => {
    const makeSelectable = (el) => {
      if (el.classList.contains('ldg-card') && el.querySelector('.ldg-card-face')) {
        if (el.classList.contains('ldg-flipped')) {
          el.querySelector('.ldg-card-face:nth-child(2)').classList.add('ldg-selectable');
        } else {
          el.querySelector('.ldg-card-face:nth-child(1)').classList.add('ldg-selectable');
        }
        return;
      }
      el.classList.add('ldg-selectable');
    };
    if (Array.isArray(selector)) {
      selector.forEach((s) => document.querySelectorAll(s).forEach(makeSelectable));
    } else {
      document.querySelectorAll(selector).forEach(makeSelectable);
    }
    LDG.selectionMode = typeof multipleSelect === 'number'
        ? (multipleSelect > 1 ? multipleSelect : 'single')
        : (multipleSelect ? 'multiple' : 'single');
  },

  lockIn: (selector = '.ldg-selected', noClean) => {
    document.querySelectorAll(selector).forEach((el) => {
      el.classList.add('ldg-lockedIn');
      el.classList.remove('ldg-selected');
    });
    if (!noClean) {
      LDG.cleanUp();
    }
  },

  resetTitleBar: (resetAction = true) => {
    LDG.buttonQueue = [];
    LDG.cleanUp(resetAction);
    LDG.removeActionButtons();
    LDG.updatePageTitle();
    LDG._renderPlayer();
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
    TBP.playerId = +(playerId || TBP.getActivePlayerId() || TBP.getActivePlayers()[0]);
    TBP.player_id = TBP.playerId;
    TBP.player = TBP.players[TBP.playerId];
    TBP.current_player_is_active = 1;
    TBP.isSpectator = 0;
    TBP.resetTitleBar();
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

  setTooltip: (id, title, body = '', delay = undefined) => {
    if (body) {
      if (!body.startsWith('<p>')) {
        body = `<p>${body}</p>`;
      }
      LDG.addTooltip(id.id || id, `<h3>${LDG.translate(title)}</h3>${LDG.translate(body)}`, '');
      return;
    }
    LDG.addTooltip(id.id || id, LDG.translate(title), '', delay);
  },

  repeatStr: (str, n) => {
    let result = '';
    for (let i = 0; i < n; ++i) {
      result += str;
    }
    return LDG.translate(result);
  },

  repeatArr: (item, n) => {
    const result = [];
    for (let i = 0; i < n; ++i) {
      result.push(item);
    }
    return result;
  },

  getPlayerEmblem: (playerId, id, parentEl, prepend) => {
    const emblemEl = LDG.createEl(['ldg-playerEmblem'], `${id}-player${playerId}`, parentEl, prepend);
    const color = (playerId === 1337) ? LDG.getAutomaColor() : LDG.players[playerId].color;
    emblemEl.style.borderColor = LDG.adjustLuminance(color, -5);
    emblemEl.style.backgroundColor = LDG.adjustLuminance(color, 5);
    if (playerId === 1337) {
      emblemEl.classList.add('ldg-playerEmblem-automa');
    } else {
      emblemEl.style.backgroundImage = `url(${LDG.getPlayerAvatarUrl(playerId)})`;
    }
    emblemEl.classList.remove('ldg-removeMe');
    return emblemEl;
  },

  applyPlayerAvatar: (playerId, parentEl) => {
    const avatarEl = LDG.createEl(['ldg-playerAvatar'], `-avatar`, parentEl);
    const color = (playerId === 1337) ? LDG.getAutomaColor() : LDG.players[playerId].color;
    avatarEl.style.borderColor = LDG.adjustLuminance(color, -5);
    avatarEl.style.backgroundColor = LDG.adjustLuminance(color, 5);
    if (playerId === 1337) {
      avatarEl.classList.add('ldg-playerEmblem-automa');
    } else {
      avatarEl.style.backgroundImage = `url(${LDG.getPlayerAvatarUrl(playerId)})`;
    }
  },

  addSubtitleMessage: (text) => LDG.createEl(['ldg-cleanMe'], 'ldg-subtitle-message', 'page-title').innerHTML = LDG.translate(text),

  scrollIntoView: (el) => {
    if (LDG.instantaneousMode) {
      return;
    }
    if (typeof el === 'string') {
      el = document.getElementById(el) || document.querySelector(el);
    }
    if (!el) {
      return;
    }
    if (el.closest('.ldg-tabContent')) {
      LDG.handleTabClick(el.closest('.ldg-tabContent').id.replace('ldg-tabContent-', 'ldg-tab-'));
    }
    el.scrollIntoView({ block: 'center' });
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

  translate: (msg, _logId) => {
    // const icon = (type, subtype = '', qty = '') => {
    //   const typeStr = type.toLocaleLowerCase();
    //   const subtypeStr = `${subtype}`.toLocaleLowerCase().replace(/_/g, '-');
    //   const qtyStr = (qty !== '') ? `<span class="ldg-icon-qty${qty < 0 ? ' ldg-icon-qty-negative' : ''}">${qty}</span>` : '';
    //   const qtyClass = (qty !== '') ? ` ldg-icon-hasQty` : '';
    //   if (subtypeStr) {
    //     return `<span class="ldg-icon ldg-icon-${typeStr} ldg-icon-${typeStr}${subtypeStr}${qtyClass}">${qtyStr}</span>`;
    //   }
    //   return `<span class="ldg-icon ldg-icon-${typeStr}${qtyClass}">${qtyStr}</span>`;
    // };

    return (msg || '').replace(/\[ROOM(\d+)]/g, (_m, tileId) => {
      if (LDG.AMENITIES[+tileId]) {
        return _(LDG.AMENITIES[+tileId].name);
      }
      return _('${color} room').replace('${color}', LDG.getColorName(LDG.getTileType(+tileId)));
    }).replace(/\[GUEST(\d+)]/g, (_m, guestId) => {
      const c1 = LDG.getColorName(Math.floor(guestId / 100));
      const c2 = LDG.getColorName(Math.floor((guestId % 100) / 10));
      const floor = guestId % 10;
      return _('Guest (${c1}/${c2}, ${floor}F)').replace('${c1}', c1).replace('${c2}', c2).replace('${floor}', floor);
    });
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
    sourceEl.querySelectorAll(`.ldg-selected${selector}`).forEach((el) => {
      const id = +el.dataset.id || +el.id.replace(/.*?(\d+)(\D*)$/, '$1') || 0;
      if (id && !ids.includes(id)) {
        ids.push(+el.id.replace(/.*?(\d+)(\D*)$/, '$1'));
      }
    });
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
    const selectedEl = sourceEl.querySelector('.ldg-selected');
    if (!selectedEl) {
      return 0;
    }
    if (selectedEl.dataset.id) {
      return +selectedEl.dataset.id;
    }
    return +selectedEl.id.replace(/^.*?(\d+)(\D*)$/g, '$1') || 0;
  },

  performAction: (action, data = {}, checkAction = action, lock = true) => {
    if (window.g_archive_mode && !(window.g_gamelogs && window.g_gamelogs[gameui.next_archive_index])) {
      return;
    }
    Object.keys(data).forEach(key => Array.isArray(data[key]) && (data[key] = data[key].join(';')));
    return LDG.bgaPerformAction(action, data, { checkAction, lock });
  },
});
