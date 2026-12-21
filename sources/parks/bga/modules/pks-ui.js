/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Parks implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * pks-ui.js
 *
 * Display functions
 */

PKS = Object.assign(PKS, {
  PLAYER_COLORS: ['', '72a951', 'f5be00', 'e77435', '00bec8', 'f2efe1'],

  addSounds: () => {
    PKS.addSound('steps');
    PKS.addSound('rollDie');
  },

  resizeBoard: () => {},

  _renderBoard: () => {
    const {
      seasons, tiles, canteens, parks = [], gear = [], parksRemaining = 60, gearRemaining = 34, campsites = [],
      campsiteSlots = [], volunteers = [],
    } = PKS.board;
    const addInfo = () => {
      if (!document.querySelector('.pks-board')) {
        setTimeout(addInfo, 500);
        return;
      }
      const infoEl = PKS.createInfoEl(1);
      volunteers.forEach((cardId) => {
        const { name, text } = PKS.getVolunteerData(cardId);
        PKS.createEl(['pks-volunteer'], `-volunteer${cardId}`, infoEl).innerHTML
            = PKS.translate(_('${card}: ${effect}').replace('${card}', `<b>${name}</b>`).replace('${effect}', text));
      });
      PKS.createEl(['pks-rscTitle'], '-bankTitle', infoEl).innerHTML = _('Resource bank');
      const rscEl = PKS.createEl(['pks-resources'], 'pks-bank', infoEl);
      [1, 2, 3, 4, 5].forEach((rscId) => {
        PKS.createEl([], `-rsc${rscId}`, rscEl).innerHTML = PKS.translate(`[RSC${rscId}]${PKS.board.rscSupply[rscId]}`);
      });
    };
    PKS.renderAutoma();
    addInfo();
    const outerEl = PKS.createEl(['pks-board-outer'], `pks-board`, `pks`);
    const boardEl = PKS.createEl(['pks-board'], '-inner', outerEl);
    if (PKS.numPlayers > 1) {
      const tooltipText = PKS.numPlayers > 2
          ? _('The player with the most Photos will receive [VP4] at the end of the game. The player with the next most will receive [VP2].')
          : _('The player with the most Photos will receive [VP3] at the end of the game.');
      PKS.setTooltip(PKS.createEl(['pks-photoBonus', `pks-photoBonus${PKS.numPlayers}`], `-photoBonus`, boardEl),
          _('Photo bonus'), tooltipText);
    }
    Object.entries(seasons).forEach(([season, { most, bonus }]) => {
      const n = PKS.SEASON_BONUSES[season].findIndex((s) => s.most === most);
      const bonusEl = PKS.createEl(['pks-seasonBonus', `pks-seasonBonus-s${season}`, `pks-seasonBonus-n${n}`], `-seasonBonus${season}`, boardEl);
      bonusEl.classList.toggle('pks-hidden', PKS.board.roundNum > +season && PKS.stateName !== 'gameEnd');
      PKS.setTooltip(
          bonusEl,
          _('${season} bonus').replace('${season}', PKS.getSeasonName(season)),
          `<p><b>${_('Most ${thing}:').replace('${thing}', PKS.getMostEffectDescription(most))}</b> ${PKS.getEffectDescription(bonus)}</p>`
          + (PKS.playerList.length === 1
              ? `<p class="pks-ps">${_('<b>Teddy target:</b> You must have ${n} to receive this bonus.').replace('${n}', +season + 2)}</p>`
              : ''));
    });

    const usedHikers = [];
    tiles.forEach((tile, idx) => {
      const { siteId, hikers = [], rsc = [], shutterbug = 0, tent = 0 } = tile;
      const site = PKS.SITES[siteId];
      const siteEl = PKS.createEl(['pks-site', `pks-site${idx}`], `pks-site${idx}`, boardEl);
      siteEl.classList.toggle('pks-site-trailEnd', idx >= 10);
      siteEl.querySelectorAll('.pks-icon').forEach((el) => el.classList.add('pks-slideMe'));
      if (idx > 0 && idx < 10) {
        PKS.createEl([], `-marker`, siteEl).className = `pks-site-marker pks-site-marker${siteId}`;
        PKS.setTooltip(siteEl, `[SITE${siteId}] ${_('Site')}`,
            `<p>${PKS.getEffectDescription(site.effect)}.</p>`
            + (site.effect.includes(110)
                ? `<p class="pks-ps"><b>${_('Heads up!')}</b> ${_('You can\'t undo a roll of the die.')}</p>` : ''));
      } else if (idx >= 10) {
        PKS.setTooltip(siteEl, _('Trail\'s End'),
            `<p>${PKS.getEffectDescription(site.effect)}.</p>`
            + `<p><b>${_('First visitor bonus:')}</b> ${PKS.getEffectDescription(site.bonus)}.</p>`);
      }
      hikers.forEach((playerId) => {
        const color = PKS.getPlayerColorIndex(playerId);
        const idx = usedHikers.filter((n) => n === playerId).length;
        const hikerEl = PKS.createEl(['pks-icon', 'pks-icon-hiker', `pks-icon-hiker${color}`],
            `pks-hiker${color}-${idx}`, siteEl);
        PKS.setTooltip(hikerEl, _('Hiker (${player})').replace('${player}', PKS.getPlayerName(playerId)));
        PKS.slideElementOver(hikerEl, siteEl, 10, 600, 0);
        usedHikers.push(playerId);
      });
      rsc.forEach((rscId, i) => {
        PKS.createEl(['pks-icon', 'pks-icon-rsc', `pks-icon-rsc${rscId}`], `-rsc${i}`, siteEl);
      });
      if ([5, 7, 9].includes(idx) && campsites.length) {
        const tentEl = PKS.createEl(['pks-icon', 'pks-icon-tent'], `pks-tent${idx}`, siteEl);
        if (tent) {
          PKS.slideElementOver(tentEl, siteEl, 10, 600, 0);
        }
        PKS.setTooltip(tentEl, _('Tent'),
            _('A Hiker who visits a Trail Site with a Tent can place the Tent on a vacant Campsite and use its effects instead of the Trail Site\'s.')
            + ' '
            // eslint-disable-next-line max-len
            + _('If you choose to perform a Campsite action, you do not gain any other benefits at that site, including Weather, Gear effects, and the Shutterbug.'));
      }
      if (shutterbug) {
        const bugEl = PKS.createEl(['pks-icon', 'pks-icon-bug'], 'pks-bug', siteEl);
        PKS.slideElementOver(bugEl, siteEl, 10, 600, 0);
        PKS.setTooltip(bugEl, '[BUG]' + _('Shutterbug'),
            _('A Hiker who visits this site will gain the Shutterbug Badge.') + ' '
            + _('If you take a Photo while you have the Shutterbug Badge, once per turn, you may spend an additional Resource to take a second Photo.'));
      }
    });

    if (campsites.length) {
      const campsiteId = campsites[campsites.length - 1];
      const campsite = PKS.CAMPSITES[campsiteId] || [{}, {}, {}, {}];
      const campsiteEl = PKS.createEl([], '-campsite', boardEl);
      campsiteEl.className = `pks-campsite pks-campsite${campsiteId}`;
      const tentsAvail = [5, 7, 9].filter((n) => !tiles[n].tent && boardEl.querySelector(`.pks-site${n} .pks-icon-tent`));
      campsite.forEach(({ effect, cost }, i) => {
        const slotEl = PKS.createEl(['pks-camp-slot', `pks-camp-slot${i}`], `-slot${i}`, campsiteEl);
        if (campsiteSlots[i] && !slotEl.querySelector('.pks-icon-tent')) {
          // Move a tentEl here
          const tentEl = boardEl.querySelector(`.pks-site${tentsAvail.pop()} .pks-icon-tent`);
          if (tentEl) {
            PKS.slideElementOver(tentEl, slotEl, 10, 600, 0);
          }
        }
        PKS.setTooltip(slotEl, _('Campsite'),
            (cost ? `<p><b>${_('Cost:')}</b> ${PKS.getEffectDescription(cost)}</p>` : '')
            + `<p>${PKS.getEffectDescription(effect)}</p>`);
      });
    }

    const canteensEl = PKS.createEl(['pks-board-canteens'], '-canteens', boardEl);
    canteens.filter(Boolean).forEach((c) => {
      const canteenEl = PKS.createEl(['pks-icon', 'pks-icon-canteen', `pks-icon-canteen${c}`], `pks-canteen${c}`, canteensEl);
      PKS.setCanteenTooltip(canteenEl, c);
      PKS.slideElementOver(canteenEl, canteensEl, 10, 600, 0);
    });

    boardEl.querySelectorAll('.pks-card, .pks-gear').forEach((el) => el.classList.add('pks-removeMe'));
    const parkDeckEl = PKS.createEl(['pks-parkDeck'], 'pks-parkDeck', boardEl);
    [0, 1, 2, 3, 4, 5, 6, 7, 8].forEach((n) => {
      const cardEl = PKS.createEl(['pks-card', 'pks-cardBack'], `-parkBack${n + 999}`, parkDeckEl, 1);
      cardEl.classList.remove('pks-removeMe');
      if (parksRemaining < 8 * n + 1) {
        cardEl.remove();
      }
    });
    parks.forEach((cardId, i) => {
      const slotEl = PKS.createEl(['pks-parkSlot', `pks-parkSlot${i}`], `pks-parkSlot${i}`, boardEl);
      PKS.getParkCardEl(cardId, null, slotEl);
    });
    PKS.setTooltip(parkDeckEl, _('Parks deck'), _('${n} cards remaining').replace('${n}', parksRemaining));

    const gearDeckEl = PKS.createEl(['pks-gearDeck'], 'pks-gearDeck', boardEl);
    [0, 1, 2, 3, 4].forEach((n) => {
      const cardEl = PKS.createEl(['pks-gear', 'pks-cardBack'], `-gearBack${n + 999}`, gearDeckEl, 1);
      cardEl.classList.remove('pks-removeMe');
      if (gearRemaining < 8 * n + 1) {
        cardEl.remove();
      }
    });
    gear.forEach((cardId, i) => {
      const slotEl = PKS.createEl(['pks-gearSlot', `pks-gearSlot${i}`], `pks-gearSlot${i}`, boardEl);
      PKS.getGearCardEl(cardId, null, slotEl);
    });
    PKS.setTooltip(gearDeckEl, _('Gear deck'),
        `<p>${_('${n} cards remaining').replace('${n}', gearRemaining)}</p>`
        + `<p>${_('You may buy the top card of the Gear deck for [RSC3x2].')}</p>`);

    PKS.scheduleRemoval();
  },

  renderAutoma: () => {
    const { automa } = PKS.board;
    if (!automa) {
      return;
    }
    automa.color = PKS.getAutomaColor();
    const name = PKS.getPlayerName(1337);
    let automaBlockEl = document.getElementById('overall_player_board_1337');
    if (!automaBlockEl) {
      PKS.automa = {};
      automaBlockEl = PKS.createEl(['player-board'], 'overall_player_board_1337', 'player_boards');
      automaBlockEl.id = 'overall_player_board_1337';
      automaBlockEl.classList.add('player-board');
      // eslint-disable-next-line max-len
      automaBlockEl.innerHTML = `<div class="player_board_inner"><div class="emblemwrap" id="avatarwrap_1337"><div class="avatar emblem"></div></div><div class="player-name"><a href="#" id="player_name_1337">${name}</a></div><div class="player_board_content"><div id="player_score_1337" class="pks-hidden"></div></div><div id="pks-automaCards"></div><div id="pks-automaDeck" class="pks-automaDeck"></div></div>`;
      document.querySelector(`#player_boards .player-board:first-child`).after(automaBlockEl);
    }

    if (PKS.board.firstPlayerId === 1337) {
      const firstEl = PKS.createEl(['pks-firstPlayer'], 'pks-firstPlayer', automaBlockEl);
      PKS.slideElementOver(firstEl, automaBlockEl, 0, 600, 0);
      PKS.setTooltip(firstEl, _('First Hiker'),
          _('This player moves first at the start of the season.')
          + ' ' + _('First Hiker is transferred to the first player to visit the topmost Trail End site each season.'));
    }

    if (PKS.board.shutterbugPlayerId === 1337) {
      const bugEl = PKS.createEl(['pks-badge'], 'pks-badge', automaBlockEl);
      PKS.slideElementOver(bugEl, automaBlockEl, 0, 600, 0);
      PKS.setTooltip(bugEl, _('Shutterbug Badge'),
          _('If you take a Photo while you have the Shutterbug Badge, once per turn, you may spend an additional Resource to take a second Photo.'));
    }
  },

  _renderPlayer: (playerId = PKS.playerId) => {
    const player = PKS.players[playerId];
    const playerBlockEl = document.getElementById('overall_player_board_' + playerId);
    if (!player || !playerBlockEl) {
      return;
    }
    if (!player.counters) {
      // First-run setup
      player.counters = {};
      player.counters.score = new ebg.counter();
      player.counters.score.create('player_score_' + playerId);
      player.counters.score.speed = 40;
    }
    player.counters.score.toValue(player.score);
    const color = PKS.getPlayerColorIndex(playerId);
    const containerEl = PKS.createEl(['pks-resources', 'pks-playerBoard', `pks-resources${color}`], `pks-resources${playerId}`, playerBlockEl);
    const backpackEl = PKS.createEl(['pks-backpack'], `-backpack`, containerEl);
    const canteenEl = PKS.createEl(['pks-canteen'], `-canteen`, containerEl);
    containerEl.querySelectorAll('.pks-icon, .pks-badge').forEach((el) => el.classList.add('pks-slideMe'));
    Object.entries(player.rsc).forEach(([rsc, qty]) => {
      if (+rsc < 1 || +rsc > PKS.RSC_WILD) {
        return;
      }
      for (let i = 0; i < qty; i++) {
        PKS.createEl(['pks-icon', 'pks-icon-rsc', `pks-icon-rsc${rsc}`], `-rsc${rsc}-${i}`, backpackEl);
      }
    });
    [0, 2, 4].forEach((rowId) => PKS.createEl(['pks-canteen-row', `pks-canteen-row${rowId}`], `-row${rowId}`, canteenEl));
    player.canteens.forEach((canteenId, i) => {
      const slotEl = PKS.createEl(['pks-canteen-slot', `pks-canteen-slot${i}`], `-canteen${i}`, canteenEl);
      if (canteenId) {
        const canteenEl = PKS.createEl(['pks-icon', 'pks-icon-canteen', `pks-icon-canteen${canteenId}`], `pks-canteen${canteenId}`, slotEl);
        PKS.slideElementOver(canteenEl, slotEl, 10, 600, 0);
        PKS.setCanteenTooltip(canteenEl, canteenId);
      }
    });
    player.canteenWater.forEach((canteenId, i) => {
      if (canteenId) {
        PKS.createEl(['pks-icon', 'pks-icon-rsc', `pks-icon-rsc4`, `pks-canteen-rsc${i}`], `-rsc${i}`, canteenEl);
      }
    });

    const junkEl = PKS.createEl(['pks-resources'], '-campfire', playerBlockEl);

    const campfireEl = PKS.createEl(['pks-icon', 'pks-icon-campfire'], '-icon', junkEl);
    campfireEl.classList.toggle('pks-icon-campfire-used', !player.campfire);
    PKS.setTooltip(campfireEl, _('Campfire'),
        _('If your campfire is lit, you may extinguish it to visit a Trail Site occupied by another Hiker (including your own).'));

    if (PKS.board.firstPlayerId === playerId) {
      const firstEl = PKS.createEl(['pks-firstPlayer'], 'pks-firstPlayer', junkEl);
      if (firstEl.parentElement !== junkEl) {
        PKS.slideElementOver(firstEl, () => campfireEl.after(firstEl), 0, 600, 0);
      }
      PKS.setTooltip(firstEl, _('First Hiker'),
          _('This player moves first at the start of the season.')
          + ' ' + _('First Hiker is transferred to the first player to visit the topmost Trail End site each season.'));
    }

    if (PKS.board.shutterbugPlayerId === playerId) {
      const bugEl = PKS.createEl(['pks-badge'], 'pks-badge', junkEl);
      if (bugEl.parentElement !== junkEl) {
        PKS.slideElementOver(bugEl, () => junkEl.append(bugEl), 0, 600, 0);
      }
      PKS.setTooltip(bugEl, _('Shutterbug Badge'),
          _('If you take a Photo while you have the Shutterbug Badge, once per turn, you may spend an additional Resource to take a second Photo.'));
    }

    playerBlockEl.querySelectorAll('.pks-passion').forEach((el) => el.classList.add('pks-slideMe'));
    const passions = Array.isArray(player.passion) ? player.passion : [player.passion];
    passions.forEach((passionId) => PKS.getPassionCardEl(passionId, null, playerBlockEl, player.persistentEffects));

    const photoTitleEl = PKS.createEl(['pks-rscTitle'], '-photoTitle', playerBlockEl);
    const photosEl = PKS.createEl(['pks-photos'], '-photos', playerBlockEl);
    photosEl.querySelectorAll('.pks-icon').forEach((el) => el.classList.add('pks-slideMe'));
    if (player.rsc[6] > 0) {
      photoTitleEl.innerText = _('Photos: ${n}').replace('${n}', player.rsc[6]);
      for (let i = 0; i < player.rsc[6]; ++i) {
        PKS.getPhotoEl(playerId, i, photosEl);
      }
    } else {
      photoTitleEl.remove();
      photosEl.remove();
    }

    const cardsOuterEl = PKS.createEl(['whiteblock'], `pks-inv${playerId}`, 'pks');
    const cardsTitleEl = PKS.createEl(['pks-containerTitle'], `pks-inv${playerId}-title`, cardsOuterEl);
    cardsTitleEl.innerHTML = (playerId === PKS.playerId)
        ? _('Your Parks and Gear')
        : _('${playerName}\'s Parks and Gear').replace('${playerName}', PKS.getPlayerName(playerId));
    cardsTitleEl.onclick = () => cardsTitleEl.classList.toggle('pks-closed');
    const cardsEl = PKS.createEl(['pks-cardContainer'], `-cards`, cardsOuterEl);
    cardsOuterEl.querySelectorAll('.pks-cardContainer > *:not(.pks-clone)').forEach((el) => el.classList.add('pks-removeMe'));
    let prevCardEl;
    const insertCard = (el) => el.previousSibling !== prevCardEl && (prevCardEl ? prevCardEl.after(el) : cardsEl.prepend(el));
    player.gear.forEach((cardId) => {
      const cardEl = PKS.getGearCardEl(cardId);
      if (cardEl.parentElement === cardsEl) {
        insertCard(cardEl);
      } else {
        PKS.slideElementOver(cardEl, insertCard, 10, 600);
      }
      prevCardEl = cardEl;
    });
    player.reserved.concat(player.visited).forEach((cardId, n, arr) => {
      const cardEl = PKS.getParkCardEl(cardId);
      cardEl.classList.toggle('pks-reserved', player.reserved.includes(cardId));
      cardEl.classList.toggle('pks-visited', player.visited.includes(cardId));
      cardEl.classList.toggle('pks-last', n === player.reserved.length - 1 || n === arr.length - 1);
      if (cardEl.parentElement === cardsEl) {
        insertCard(cardEl);
      } else {
        PKS.slideElementOver(cardEl, insertCard, 10, 600);
      }
      prevCardEl = cardEl;
    });
    cardsOuterEl.classList.toggle('pks-hidden',
        cardsOuterEl.querySelectorAll('.pks-cardContainer > *:not(.pks-clone):not(.pks-removeMe)').length === 0);

    PKS.scheduleRemoval();
  },

  getPhotoEl: (playerId, n, parentEl) => {
    // Generate a random photo (1..20) based on the seed
    let seed = Math.sin(playerId + PKS.table_id) * 10000;
    seed = seed - Math.floor(seed);
    for (let i = 0; i < n + PKS.players[playerId].photosSpent; ++i) {
      seed = Math.sin(seed) * 10000;
      seed = seed - Math.floor(seed);
    }
    const id = Math.floor(seed * 20) + 1;
    const el = PKS.createEl(['pks-icon', 'pks-icon-photo', `pks-icon-photo${id}`], `pks-photo${playerId}-${n}`, parentEl);
    el.classList.remove('pks-removeMe', 'pks-slideMe');
    return el;
  },

  getDieEl: (value, id = '-die', parentEl = undefined, prepend = 0) => {
    const dieEl = PKS.createEl(['pks-die-3d-wrapper'], id, parentEl, prepend);
    dieEl.classList.remove('pks-removeMe', 'pks-slideMe');
    if (dieEl.classList.contains(`pks-die-val${value}`)) {
      return dieEl;
    }
    const innerEl = PKS.createEl(['pks-die-3d'], `-inner`, dieEl);
    PKS.createEl(['pks-die-side', 'pks-die-block'], `-block`, innerEl);
    PKS.createEl(['pks-die-side', 'pks-die-block', 'pks-die-block2'], `-block2`, innerEl);
    PKS.createEl(['pks-die-side', 'pks-die-block', 'pks-die-block3'], `-block3`, innerEl);
    innerEl.style.animationDelay = (Math.floor(Math.pow(Math.random(), 2) * 50) / 100) + 's';
    [1, 2, 3, 4, 5, 6].forEach((n) => {
      dieEl.classList.toggle(`pks-die-val${n}`, n === +value);
      const sideEl = PKS.createEl(['pks-die-side', `pks-die-side${n}`], `-side${n}`, innerEl);
      const faceEl = PKS.createEl(['pks-die-face', `pks-die-face${n}`], `-inner`, sideEl);
      PKS.createEl(['pks-pips', `pks-pips${n}`], `-pips`, faceEl);
    });
    return dieEl;
  },

  /**
   * @param {number} value
   * @param {boolean|number} vanish
   */
  rollDie: (value, vanish = true) => {
    const diceEl = PKS.createEl(['pks-diceDish'], `pks-diceDish`, 'pks', 1);
    diceEl.classList.remove('pks-vanishing');
    diceEl.classList.add('pks-open');
    diceEl.innerHTML = '';
    const locEl = PKS.createEl(['pks-dieLocation'], `-loc`, diceEl);
    PKS.getDieEl(value, `pks-die`, locEl).classList.add('pks-die-rolling');
    if (PKS.renderTimeout.die) {
      clearTimeout(PKS.renderTimeout.die);
    }
    if (vanish) {
      PKS.renderTimeout.die = setTimeout(PKS.vanishDice, typeof vanish === 'number' ? vanish : 6000);
    }
    diceEl.scrollIntoView({ block: 'center' });
    setTimeout(() => PKS.playSound('rollDie'), 500);
  },

  vanishDice: () => {
    const diceEl = document.getElementById('pks-diceDish');
    if (!diceEl || diceEl.classList.contains('pks-vanishing')) {
      return;
    }
    diceEl.classList.add('pks-vanishing');
    setTimeout(() => {
      if (diceEl && diceEl.classList.contains('pks-vanishing')) {
        diceEl.remove();
      }
    }, 6000);
  },

  getAutomaColor: (n = 0) => PKS.PLAYER_COLORS.filter((c) => c
      && Object.values(PKS.players).every((p) => p.color !== c))[n],

  getPlayerColorIndex: (playerId) => PKS.PLAYER_COLORS.indexOf([1337, 1338].includes(+playerId)
      ? PKS.getAutomaColor(+playerId - 1337)
      : (PKS.players[playerId] || {}).color),

  getSeasonName: (n = PKS.board.roundNum) => ['', _('Spring'), _('Summer'), _('Fall')][n],
});
