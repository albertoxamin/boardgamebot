/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Lodge implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * ldg-ui.js
 *
 * Display functions
 */

LDG = Object.assign(LDG, {

  setupTabs: () => {
    const containerEl = LDG.createEl([], 'ldg-tabContainer', 'ldg');
    const tabContentEl = LDG.createEl([], 'ldg-tabContents', containerEl, 1);
    const tabsEl = LDG.createEl([], 'ldg-tabs', containerEl, 1);
    [
      ['all', _('View all')],
      ['market', _('Display')],
    ].concat(LDG.playerListReordered.map((id) => [`player${id}`, LDG.getPlayerName(id, true)])).forEach(([tab, tabTitle]) => {
      const tabEl = LDG.createEl(['ldg-tab'], `ldg-tab-${tab}`, tabsEl);
      tabEl.innerHTML = tabTitle;
      tabEl.addEventListener('click', () => LDG.handleTabClick(`ldg-tab-${tab}`, true));
      if (tab !== 'all') {
        LDG.createEl(['ldg-tabContent', 'ldg-tabTitle'], `ldg-tabContent-${tab}-title`, tabContentEl).innerHTML = tabTitle;
        LDG.createEl(['ldg-tabContent'], `ldg-tabContent-${tab}`, tabContentEl);
      }
    });

    if (localStorage.getItem('ldg-tab') === 'ldg-tab-all') {
      LDG.handleTabClick('ldg-tab-all');
    } else if (localStorage.getItem('ldg-tab') && LDG.players[LDG.playerId]) {
      LDG.handleTabClick(`ldg-tab-player${LDG.playerId}`, true);
    } else {
      LDG.handleTabClick('ldg-tab-all');
    }

    document.addEventListener('click', (event) => {
      if (event.target.closest('.ldg-unselectable')) {
        LDG.warn(_('You don\'t have anywhere you can place this.'));
      }
    });
  },

  resizeBoard: () => {
    LDG.playerList.forEach((id) => LDG.renderPlayer(id));
  },

  _renderBoard: () => {
    const supplyEl = LDG.createEl(['ldg-supply'], 'ldg-supply', 'ldg-tabContent-market');
    supplyEl.querySelectorAll('.ldg-tile, .ldg-guest').forEach((el) => el.classList.add('ldg-slideMe'));
    const colLeftEl = LDG.createEl(['ldg-rooms-column'], '-colLeft', supplyEl);
    LDG.createEl(['ldg-guest-count'], 'ldg-room-count', colLeftEl).innerText = _('Rooms remaining in bag: ${n}').replace('${n}', LDG.board.roomBag || '??');
    const roomsEl = LDG.createEl(['ldg-rooms'], 'ldg-rooms', colLeftEl);
    LDG.createEl(['ldg-lift', 'ldg-ski-lift'], '-lift', roomsEl);
    [1, 2, 3, 4].forEach((floor) => {
      const floorEl = LDG.createEl(['ldg-floor', `ldg-floor${floor}`], `ldg-floor${floor}`, roomsEl);
      [0, 1, 2, 3].forEach((slot) => {
        const slotEl = LDG.createEl(['ldg-slot'], `-slot${slot}`, floorEl);
        const roomId = LDG.getRoomAt(floor, slot);
        if (roomId) {
          LDG.getTileEl(roomId, slotEl, (floor - 1) * 200 + slot * 20);
        }
      });
    });
    const colRightEl = LDG.createEl(['ldg-supply-column'], '-colRight', supplyEl);
    LDG.createEl(['ldg-guest-count'], 'ldg-guest-count', colRightEl).innerText = _('Guests remaining in bag: ${n}').replace('${n}', LDG.board.guestBag);
    const guestsEl = LDG.createEl(['ldg-guests'], 'ldg-guests', colRightEl);
    LDG.board.guests.forEach((guestId, index) => LDG.getGuestEl(guestId, guestsEl, index * 100));
    const amenitiesEl = LDG.createEl(['ldg-amenities'], 'ldg-amenities', colRightEl);
    LDG.board.amenities.forEach((amenityId, index) => {
      LDG.getTileEl(amenityId, amenitiesEl, index * 100);
    });
    LDG.scheduleRemoval();
  },

  _renderPlayer: (playerId = LDG.playerId) => {
    const player = LDG.getPlayer(playerId);
    const playerBlockEl = document.getElementById('overall_player_board_' + playerId);
    if (!player || !playerBlockEl) {
      return;
    }
    const blockContentEl = playerBlockEl.querySelector('.player_panel_content');
    if (!player.counters) {
      // First-run setup
      player.counters = {};
      player.counters.score = new ebg.counter();
      player.counters.score.create('player_score_' + playerId);
      player.counters.score.speed = 40;
    }
    player.counters.score.toValue(player.score);
    const tokensEl = LDG.createEl(['ldg-resources'], `ldg-player${playerId}-tokens`, blockContentEl);

    LDG.setTooltip(LDG.addResourceCounter(player, 'refreshTokens', tokensEl, '', player.refreshTokens, 'refresh'),
        _('Refresh Tokens'),
        _('Refresh tokens can be spent to clear all rooms from a chosen floor of the display, triggering a refresh.'));

    const playerGuests = LDG.arraySum(Object.values(player.guests).map((floorGuests) => Object.values(floorGuests).length));
    LDG.setTooltip(LDG.addResourceCounter(player, 'guests', tokensEl, '/12',
            playerGuests, 'guest'),
        _('Guests in hotel'),
        _('Each of these is worth 2 points. The end of the game is triggered when any player\'s hotel has at least 12 guests.'));
    if (LDG.board.startPlayerId === playerId) {
      LDG.setTooltip(LDG.createEl(['ldg-icon', 'ldg-icon-startPlayer'], `ldg-startPlayer`, tokensEl), _('Start player'));
    }
    if (playerGuests >= 12) {
      LDG.addLastTurnBanner();
    }

    // Lodge display
    const lodgeContainerEl = LDG.createEl(['ldg-lodge-container'], `ldg-player${playerId}-lodgeContainer`, `ldg-tabContent-player${playerId}`);
    const lodgeEl = LDG.createEl(['ldg-lodge'], `ldg-player${playerId}-lodge`, lodgeContainerEl);
    const anchorEl = LDG.createEl(['ldg-lodge-anchor'], `-anchor`, lodgeEl);
    LDG.createEl(['ldg-lift', 'ldg-elevator-lift'], `-elevator`, anchorEl);
    lodgeEl.querySelectorAll('.ldg-slot').forEach((el) => el.classList.add('ldg-removeMe'));

    const tileSize = 192;
    const minX = (-1) * (tileSize + 5);
    let maxX = 0;
    const createSlot = (floorEl, x, floor) => {
      const slotEl = LDG.createEl(['ldg-slot'], `-slot${x}`, floorEl);
      if (x < 0) {
        slotEl.style.right = `${-(x + 1) * (tileSize + 5) + 5}px`;
      } else {
        slotEl.style.left = `${(x - 1) * (tileSize + 5) + 151}px`;
      }
      slotEl.setAttribute('data-x', x);
      slotEl.setAttribute('data-floor', floor);
      return slotEl;
    };

    [1, 2, 3, 4].forEach((floor) => {
      const floorEl = LDG.createEl(['ldg-floor', `ldg-floor${floor}`], `-floor${floor}`, anchorEl);
      let x = 1;
      while (LDG.getRoomAt(1, x, playerId)) {
        const slotEl = createSlot(floorEl, x, floor);
        const roomId = LDG.getRoomAt(floor, x, playerId);
        slotEl.classList.toggle('ldg-slot-occupied', !!roomId);
        slotEl.classList.toggle('ldg-slot-buildable',
          x > 0 && !roomId && (LDG.getRoomAt(floor - 1, x, playerId) || floor === 1 && LDG.getRoomAt(1, x - 1, playerId)));
        if (roomId) {
          const roomEl = LDG.getTileEl(roomId, slotEl);
          const guestId = LDG.getGuestAt(floor, x, playerId);
          if (guestId) {
            LDG.getGuestEl(guestId, roomEl);
          }
        }
        x++;
      }
      if (floor === 1) {
        // On the bottom floor, add an empty slot on the end
        maxX = x * (tileSize + 5) + 146;
        const slotEl = createSlot(floorEl, x, floor);
        slotEl.classList.remove('ldg-slot-occupied');
        slotEl.classList.add('ldg-slot-buildable');
        const valetSlotEl = createSlot(floorEl, -1, floor);
        valetSlotEl.classList.remove('ldg-slot-occupied');
        const valetTileEl = LDG.getTileEl(LDG.playerList.indexOf(playerId) + 2, valetSlotEl);
        const valetGuestId = LDG.getGuestAt(1, -1, playerId);
        if (valetGuestId) {
          LDG.getGuestEl(valetGuestId, valetTileEl);
        }
      }
    });

    const zoomLevel = localStorage.getItem('ldg-boardSize') || 'small';
    const resizeEl = LDG.createEl(['ldg-resize', `ldg-size-${zoomLevel}`], '-resize', lodgeContainerEl);
    const resizeSmallEl = LDG.createEl(['fa', 'fa-search-minus'], '-small', resizeEl);
    const resizeBigEl = LDG.createEl(['fa', 'fa-search-plus'], '-big', resizeEl);
    const eyeEl = LDG.createEl(['fa', 'fa-eye'], '-eye', resizeEl);
    resizeSmallEl.onclick = () => {
      resizeEl.classList.remove('ldg-size-big');
      resizeEl.classList.add('ldg-size-small');
      localStorage.setItem('ldg-boardSize', 'small');
      LDG.resizeBoard();
    };
    resizeBigEl.onclick = () => {
      resizeEl.classList.remove('ldg-size-small');
      resizeEl.classList.add('ldg-size-big');
      localStorage.setItem('ldg-boardSize', 'big');
      LDG.resizeBoard();
    };
    eyeEl.onclick = () => document.getElementById('ldg').classList.toggle('ldg-hideGuests');
    LDG.setTooltip(eyeEl, _('Toggle guest visibility'));

    const lodgeHeight = 783 * (tileSize / 192);
    const lodgeWidth = maxX - minX;
    const containerWidth = document.getElementById('ldg-tabContents').clientWidth - 10;
    lodgeEl.style.width = `${lodgeWidth}px`;
    anchorEl.style.left = `${-minX}px`;

    let boardScale = containerWidth / lodgeWidth;
    boardScale = Math.min(boardScale, (containerWidth - 25) / lodgeWidth);
    boardScale = Math.min(boardScale, Math.min(window.innerHeight * .75 - 25, containerWidth * .75 - 25) / lodgeHeight);
    boardScale = Math.max(boardScale, 0.4);
    boardScale = Math.min(boardScale, 0.8);

    if (zoomLevel === 'big') {
      boardScale = 0.8;
    } else {
      boardScale = Math.min(boardScale, 0.6);
    }
    lodgeEl.style.width = `${lodgeWidth * boardScale}px`;
    lodgeEl.style.height = `${lodgeHeight * boardScale}px`;
    lodgeEl.style.transform = `scale(${boardScale})`;
    lodgeContainerEl.style.height = `${lodgeHeight * boardScale + 10}px`;

    LDG.scheduleRemoval();
  },

  getColorName: (colorId) => `<span class="ldg-color ldg-color${colorId}">${
    [_('Valet'), _('Purple'), _('Yellow'), _('Green'), _('Blue'), _('Red')][colorId]
  }</span>`,

  getGuestEl: (guestId, parentEl, delay = 0) => {
    const colors = LDG.getGuestColors(guestId).join('');
    const isAlt = ![43, 52, 15, 23, 12, 35, 24, 31, 41, 54].includes(Math.floor(guestId / 10));
    const floor = guestId % 10;
    const guestEl = LDG.createEl(
        ['ldg-guest', `ldg-guest-color${colors}`, `ldg-guest-floor${floor}`, isAlt ? 'ldg-guest-alt' : ''],
        `ldg-guest${guestId}`, 'ldg-offscreen');
    const c1 = LDG.getColorName(Math.floor(guestId / 100));
    const c2 = LDG.getColorName(Math.floor((guestId % 100) / 10));
    LDG.setTooltip(guestEl,
        _('Guest (${c1}/${c2}, ${floor}F)').replace('${c1}', c1).replace('${c2}', c2).replace('${floor}', floor),
        // eslint-disable-next-line max-len
        `<p>${_('This guest\'s colors are ${c1} and ${c2}. You may place this guest only in a vacant room of one of these colors adjacent to a vacant room of the other color.').replace('${c1}', c1).replace('${c2}', c2)}</p>`
        // eslint-disable-next-line max-len
        + `<p>${_('This guest prefers <b>floor ${f}</b>. At the end of the game, gain <b>${f} points</b> if the guest is on floor ${f}.').replace(/\$\{f}/g, floor)}</p>`
    );
    LDG.slideElementOver(guestEl, parentEl, delay, 500);
    return guestEl;
  },

  getTileType: (tileId) => Math.floor(tileId / 100),

  getTileEl: (tileId, parentEl, delay = 0) => {
    const color = LDG.getTileType(tileId);
    const isRoom = color === 0 || LDG.ALL_COLORS.includes(color);
    const tileEl = LDG.createEl(['ldg-tile', isRoom ? '' : 'ldg-flipped',
          isRoom ? 'ldg-tile-room' : 'ldg-tile-amenity',
          isRoom ? `ldg-tile-type${color}` : `ldg-tile-amenity${tileId % 100}`],
        `ldg-tile${tileId}`, 'ldg-offscreen');
    LDG.createEl(['ldg-tile-face', 'ldg-tile-front'], '-front', tileEl);
    LDG.createEl(['ldg-tile-face', 'ldg-tile-back'], '-back', tileEl);
    if (isRoom) {
      LDG.setTooltip(tileEl, _('${color} room').replace('${color}', LDG.getColorName(color)),
          color === 0 ? _('If there is no guest in this room at the end of your turn, take a guest from the display and place it here.') : '');
    } else {
      LDG.setTooltip(tileEl, _(LDG.AMENITIES[tileId].name),
          `<p>${_('Bonus: ${bonus} VP').replace('${bonus}', LDG.AMENITIES[tileId].vp)}</p>`
          + `<p>${_('Requirement: ${req}').replace('${req}', _(LDG.AMENITIES[tileId].desc))}</p>`
      );
    }
    LDG.slideElementOver(tileEl, parentEl, delay, 500, false, () => {
      if (!tileEl || !tileEl.classList.contains('ldg-flipped')) {
        return;
      }
      tileEl.classList.remove('ldg-flipped');
      if (!LDG.showAnimations()) {
        return;
      }
      tileEl.classList.add('ldg-flipping');
      setTimeout(() => tileEl && tileEl.classList.remove('ldg-flipping'), 400);
    });
    return tileEl;
  },

  getRoomAt: (floor, slot, playerId = 0) => {
    if (![1, 2, 3, 4].includes(floor) || playerId && !LDG.players[playerId]) {
      return 0;
    }
    if (!playerId) {
      return LDG.board.rooms[floor][slot] || 0;
    }
    if (slot === 0) {
      // Elevator
      return 0;
    }
    if (floor === 1 && slot === -1) {
      // Valet
      return LDG.playerList.indexOf(playerId) + 1;
    }
    return LDG.players[playerId].lodge[floor][slot] || 0;
  },

  getGuestAt: (floor, slot, playerId = LDG.playerId) => {
    if (![1, 2, 3, 4].includes(floor) || !LDG.players[playerId]) {
      return 0;
    }
    if (floor === 1 && slot === -1) {
      // Valet
      return LDG.players[playerId].valetGuest || 0;
    }
    return LDG.players[playerId].guests[floor][slot] || 0;
  }
});
