/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Harvest implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * hrv-ui.js
 *
 * Display functions
 */

HRV = Object.assign(HRV, {
  boardSpaces: {
    11: { board: 'left', large: 1 },
    12: { board: 'left' },
    13: { board: 'left' },
    21: { board: 'center' },
    22: { board: 'center' },
    23: { board: 'center' },
    31: { board: 'right' },
    32: { board: 'right' },
    33: { board: 'right' },
    41: { board: 'center', large: 1 },
    42: { board: 'center' },
    51: { board: 'left', market: 1, large: -2 },
    52: { board: 'left', market: 1, large: 2 },
    53: { board: 'left', market: 1, large: 1 },
    54: { board: 'left', market: 2 },
    55: { board: 'left', market: 2 },
  },

  resizeBoard: () => {},

  renderBoard: () => {
    const boardEl = HRV.createEl(['hrv-board'], 'hrv-board', 'hrv');
    HRV.createEl(['hrv-board-left-inner'], '-inner', HRV.createEl(['hrv-board-left'], '-left', boardEl));
    HRV.createEl(['hrv-board-center-inner'], '-inner', HRV.createEl(['hrv-board-center'], '-center', boardEl));
    HRV.createEl(['hrv-board-right-inner'], '-inner', HRV.createEl(['hrv-board-right'], '-right', boardEl));
    HRV.createEl(['hrv-farmBoards'], '-farmBoards', 'hrv');
    Object.entries(HRV.boardSpaces).forEach(([spaceId, { board, large, market }]) => {
      const spaceEl = HRV.createEl(['hrv-space', `hrv-space${spaceId}`], `hrv-space${spaceId}`, `hrv-board-${board}`);
      spaceEl.querySelectorAll('.hrv-icon').forEach((el) => {
        el.classList.add('hrv-slideMe');
      });
      HRV.board.spaces[spaceId].filter((n) => n).forEach((playerId, i) => {
        HRV.createEl(['hrv-icon', 'hrv-icon-worker', `hrv-icon-worker${HRV.getPlayerColorIndex(playerId)}`],
            `-worker${playerId}-${i}`, spaceEl).classList.remove('hrv-slideMe');
      });
      if (large === 1) {
        spaceEl.classList.add('hrv-space-large');
      } else if (large) {
        const weirdMarket = [4, 14, 19].includes(HRV.board.marketLg);
        spaceEl.classList.toggle('hrv-space-large', large > 0 ? !weirdMarket : weirdMarket);
      }
      if (market === 1) {
        spaceEl.classList.add('hrv-space-market');
        HRV.setTooltip(spaceEl, HRV.getSpaceName(spaceId), HRV.actionsToText(HRV.FARMERMARKET[HRV.board.marketLg][spaceId % 10 - 1].effects));
      } else if (market === 2) {
        spaceEl.classList.add('hrv-space-market');
        if (HRV.board.marketSm && HRV.FARMERMARKET[HRV.board.marketSm]) {
          HRV.setTooltip(spaceEl, HRV.getSpaceName(spaceId), HRV.actionsToText(HRV.FARMERMARKET[HRV.board.marketSm][spaceId % 53 - 1].effects));
        } else {
          HRV.setTooltip(spaceEl, HRV.getSpaceName(spaceId), _('Without 4 players, this market is closed for business!'));
        }
      } else {
        HRV.setTooltip(spaceEl, HRV.getSpaceName(spaceId), HRV.actionsToText(HRV.SPACE[spaceId]));
      }
    });
    const marketSmEl = HRV.createEl([], '-marketSm', 'hrv-board-left', 1);
    marketSmEl.className = `hrv-market hrv-market-small hrv-market${HRV.board.marketSm}`;
    const marketLgEl = HRV.createEl([], '-marketLg', 'hrv-board-left', 1);
    marketLgEl.className = `hrv-market hrv-market-large hrv-market${HRV.board.marketLg}`;
    const tractorEl = HRV.createEl(['hrv-icon', 'hrv-icon-tractor'], '-tractor', 'hrv-board-center');
    tractorEl.style.left = `${100 * ((HRV.board.roundNum) * 30 - 6) / 666}%`;
    [1, 2, 3].forEach((cost) => {
      const rowEl = HRV.createEl(['hrv-buildingRow', `hrv-buildingRow${cost}`], `-row${cost}`, 'hrv-board-right');
      rowEl.innerHTML = '';
      HRV.board.bldgAvail[cost].forEach((bldgId) => {
        const bldgEl = HRV.createEl(['hrv-building', `hrv-building${bldgId}`], `hrv-bldg${bldgId}`, rowEl);
        HRV.setBldgTooltip(bldgId, bldgEl);
      });
    });
    HRV.scheduleRemoval();
    HRV.renderGairy();
  },

  renderPlayer: (
      playerId = HRV.playerId, tempPlacements = [], isTend = false, tradeType = 0, isFree = 0) => {
    const player = HRV.players[playerId];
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
      const scoreEl = playerBlockEl.querySelector(`.player_score`);
      HRV.createEl(['hrv-icon', 'hrv-icon-vp', `hrv-icon-vp${HRV.getPlayerColorIndex(playerId)}`], `hrv-vp${playerId}`, scoreEl, 1);
    }
    player.counters.score.toValue(player.score);
    const numTempSeeds = isTend ? [0, 0, 0, 0, 0] : [0, 1, 2, 3, 4].map((n) => tempPlacements.filter(({ seedId }) => seedId === n).length);
    const numTempFert = (isTend || isFree) ? 0 : HRV.getFertCost(tempPlacements, tradeType);
    const numTempWater = (isTend && !isFree) ? HRV.getWaterCost(tempPlacements, tradeType) : 0;
    if (numTempSeeds[tradeType] !== undefined) {
      numTempSeeds[tradeType]++;
    }

    const statusEl = HRV.createEl(['hrv-status'], `hrv-player${playerId}-status`, playerBlockEl);
    const statusCharEl = HRV.createEl([], '-char', statusEl);
    const statusSunriseEl = HRV.createEl([], '-sunrise', statusEl);
    if (player.character && !Array.isArray(player.character)) {
      HRV.setCharacterTooltip(player.character,
          HRV.createEl(['hrv-character', 'hrv-thumbnail', `hrv-character${player.character}`], `-thumb`, statusCharEl));
    }
    statusSunriseEl.innerHTML = '';
    if (player.sunrise) {
      HRV.getSunriseEl(player.sunrise, `-tile`, statusSunriseEl);
    }
    const resourceEl = HRV.createEl(['hrv-resources'], `hrv-player${playerId}-resources`, playerBlockEl);
    HRV.setTooltip(HRV.addResourceCounter(player, 'worker', resourceEl, player.character === HRV.CHAR_JAIME ? `/4` : `/3`,
            player.workers, `[WORKER${playerId}]`),
        `[WORKER${playerId}]` + _('Wheelbarrows'),
        _('Wheelbarrows are used as workers: placed on the board in order to perform actions.'));
    HRV.setTooltip(HRV.addResourceCounter(player, 'fert', resourceEl, `/9`, player.fert - numTempFert),
      '[FERT]' + _('Fertilizer'),
        `<p>${_('Fertilizer is used to plant Strawberries, Blueberry Bushes, and Pumpkins.')}</p>`
        + `<p>[SEED2] [FERT]</p>`
        + `<p>[SEED3] [FERT][FERT]</p>`
        + `<p>[SEED4] [FERT][FERT][FERT]</p>`
    );
    HRV.setTooltip(HRV.addResourceCounter(player, 'water', resourceEl, `/${player.maxWater}`, player.water - numTempWater),
      '[WATER]' + _('Water'),
        _('Water is used to tend crops. Upgrade your bucket to increase the maximum water you can hold, up to 9.'));
    HRV.setTooltip(HRV.addResourceCounter(player, 'coins', resourceEl),
      '[COIN]' + _('Coins'),
        _('Coins are spent to perform various worker actions. When you harvest crops, you gain 1 Coin per unique crop type harvested.'));
    const seedsEl = HRV.createEl(['hrv-resources'], `hrv-player${playerId}-seeds`, playerBlockEl);
    HRV.setTooltip(HRV.addResourceCounter(player, `seed1`, seedsEl, '', player.seeds[1] - numTempSeeds[1]),
        HRV.getSeedName(1),
        `<p>${_('Seeds are placed on your farm board to plant crops.')}</p>`
        + `<p><h4>${_('Crop size')}</h4><div><div class="hrv-dirt"></div><div class="hrv-dirt"></div><div class="hrv-dirt"></div></div></p>`);
    HRV.setTooltip(HRV.addResourceCounter(player, `seed2`, seedsEl, '', player.seeds[2] - numTempSeeds[2]),
        HRV.getSeedName(2),
        `<p>${_('Seeds are placed on your farm board to plant crops.')}</p>`
        + `<p><h4>${_('Crop size')}</h4><div><div class="hrv-dirt"></div></div></p>`);
    HRV.setTooltip(HRV.addResourceCounter(player, `seed3`, seedsEl, '', player.seeds[3] - numTempSeeds[3], '[BUSH]'),
        HRV.getSeedName(3),
        `<p>${_('Instead of seeds, you plant bushes on your board to prepare to grow Blueberries. Add Blueberries to bushes by tending them.')}</p>`
        + `<p><h4>${_('Crop size')}</h4><div><div class="hrv-dirt"></div><div class="hrv-dirt"></div></div></p>`);
    HRV.setTooltip(HRV.addResourceCounter(player, `seed4`, seedsEl, '', player.seeds[4] - numTempSeeds[4]),
        HRV.getSeedName(4),
        `<p>${_('Seeds are placed on your farm board to plant crops.')}</p>`
        + `<p><h4>${_('Crop size')}</h4>`
        + `<div><div class="hrv-dirt"></div><div class="hrv-dirt"></div></div><div><div class="hrv-dirt"></div></div></p>`);
    HRV.renderFarmBoard(playerId, `overall_player_board_${playerId}`, tempPlacements);
    HRV.renderFarmBoard(playerId, 'hrv-farmBoards', tempPlacements);
  },

  renderFarmBoard: (playerId = HRV.playerId, parentEl, tempPlacements) => {
    const character = HRV.players[playerId].character;
    const farmEl = HRV.createEl(['hrv-farmBoard', `hrv-farmBoard${HRV.getPlayerColorIndex(playerId)}`],
        `-board`, HRV.createEl(['hrv-farmBoard-outer'], `-farm${playerId}`, parentEl));
    farmEl.innerHTML = '';
    HRV.createEl(['hrv-icon', 'hrv-icon-fert'], '-fert', farmEl).dataset.val = HRV.players[playerId].fert;
    HRV.createEl(['hrv-icon', 'hrv-icon-water'], '-water', farmEl).dataset.val = HRV.players[playerId].water;
    HRV.createEl(['hrv-icon', 'hrv-icon-bucket'], '-bucket', farmEl).dataset.val = `${HRV.players[playerId].maxWater + 1}`;
    if (parentEl === `hrv-farmBoards`) {
      HRV.createEl(['hrv-playerName'], `-name`, farmEl).innerHTML = HRV.getPlayerName(playerId);
      if (character) {
        const thumbEl = HRV.createEl(['hrv-character', `hrv-character${character}`, 'hrv-thumbnail'],
            '-char', farmEl);
        HRV.createEl(['hrv-abilityName'], `-abil`, thumbEl).innerText = HRV.getCharacterAbilityName(character);
        HRV.setCharacterTooltip(character, thumbEl);
      }
    }
    for (let x = 0; x < 6; x++) {
      for (let y = 0; y < 6; y++) {
        const cellEl = HRV.createEl(['hrv-cell', `hrv-x${x}`, `hrv-y${y}`], `-cell${x}-${y}`, farmEl);
        const cell2El = HRV.createEl(['hrv-cell', 'hrv-selectCell', `hrv-x${x}`, `hrv-y${y}`], `-selectCell${x}-${y}`, farmEl);
        cellEl.dataset.x = `${x}`;
        cell2El.dataset.x = `${x}`;
        cellEl.dataset.y = `${y}`;
        cell2El.dataset.y = `${y}`;
      }
    }
    const { field = [], farmhouse } = HRV.players[playerId];
    field.forEach(({ shapeId, x, y }) => {
      const cellEl = HRV.createEl([], `-cell${x}-${y}`, farmEl);
      const bldgData = HRV.BUILDING[shapeId % 100] || {};
      switch (shapeId) {
        case -2:
          cellEl.classList.add('hrv-toxic');
          break;
        case -1:
          cellEl.remove();
          break;
        case 1:
          cellEl.classList.add('hrv-2x2', 'hrv-building', 'hrv-forest');
          break;
        case 10:
          cellEl.classList.add('hrv-1x3', 'hrv-rotate3');
          HRV.createEl(['hrv-icon', 'hrv-icon-crop1'], '-crop', cellEl);
          break;
        case 11:
          cellEl.classList.add('hrv-1x3');
          HRV.createEl(['hrv-icon', 'hrv-icon-crop1'], '-crop', cellEl);
          break;
        case 20:
          HRV.createEl(['hrv-icon', 'hrv-icon-crop2'], '-crop2', cellEl);
          break;
        case 30:
          cellEl.classList.add('hrv-2x1', 'hrv-icon', 'hrv-icon-bush');
          break;
        case 31:
          cellEl.classList.add('hrv-2x1', 'hrv-icon', 'hrv-icon-bush', 'hrv-rotate1');
          break;
        case 35:
          cellEl.classList.add('hrv-2x1', 'hrv-icon', 'hrv-icon-bush');
          HRV.createEl(['hrv-icon', 'hrv-icon-crop3'], '-crop', cellEl);
          break;
        case 36:
          cellEl.classList.add('hrv-2x1', 'hrv-icon', 'hrv-icon-bush', 'hrv-rotate1');
          HRV.createEl(['hrv-icon', 'hrv-icon-crop3'], '-crop', cellEl);
          break;
        case 40:
        case 41:
        case 42:
        case 43:
          cellEl.classList.add('hrv-2x2', `hrv-rotate${shapeId - 40}`);
          HRV.createEl(['hrv-icon', 'hrv-icon-crop4'], '-crop4', cellEl);
          break;
        default:
          cellEl.classList.add('hrv-2x2', 'hrv-building', `hrv-building${shapeId - 100}`);
          cellEl.dataset.building = `${shapeId - 100}`;
          bldgData && HRV.setBldgTooltip(shapeId, cellEl);
          break;
      }
    });
    tempPlacements.forEach(({ seedId, x, y, rot }) => {
      if (x < 0) {
        return;
      }
      const cellEl = HRV.createEl([], `-cell${x}-${y}`, farmEl);
      if (seedId === 3 && cellEl.classList.contains('hrv-icon-bush')) {
        HRV.createEl(['hrv-icon', 'hrv-icon-crop3'], '-crop', cellEl);
        return;
      }
      switch (seedId) {
        case 1:
          cellEl.classList.add('hrv-1x3');
          cellEl.classList.add(`hrv-rotate${rot ? 0 : 3}`);
          break;
        case 2:
          break;
        case 3:
          cellEl.classList.add('hrv-2x1', 'hrv-icon', 'hrv-icon-bush', `hrv-rotate${rot ? 1 : 0}`);
          return;
        case 4:
          cellEl.classList.add('hrv-2x2');
          cellEl.classList.add(`hrv-rotate${rot}`);
          break;
        default:
          cellEl.classList.add('hrv-2x2', 'hrv-building', `hrv-building${seedId - 100}`);
          break;
      }
      HRV.createEl(['hrv-icon', `hrv-icon-crop${seedId}`], `-crop${seedId}`, cellEl);
    });
    if (Array.isArray(farmhouse) || !farmhouse) {
      return;
    }
    HRV.getFarmhouseEl(farmhouse, '-farmhouse', farmEl, HRV.players[playerId].score >= 50);
  },

  renderGairy: () => {
    const name = HRV.getPlayerName(1337);
    if (HRV.board.automaSunrise < 0) {
      return;
    }
    let automaEl = document.getElementById('overall_player_board_1337');
    if (!automaEl) {
      automaEl = HRV.createEl(['player-board'], 'overall_player_board_1337', 'player_boards');
      automaEl.id = 'overall_player_board_1337';
      automaEl.classList.add('player-board');
      // eslint-disable-next-line max-len
      automaEl.innerHTML = `<div class="player_board_inner"><div class="emblemwrap" id="avatarwrap_1337"><div class="avatar emblem hrv-icon hrv-icon-gairy"></div></div><div class="player-name"><a href="#" id="player_name_1337">${name}</a></div><div class="player_board_content"><div id="player_score_1337" class="hrv-hidden"></div>`;
    }
    const statusEl = HRV.createEl(['hrv-status'], `hrv-player1337-status`, automaEl);
    HRV.setTooltip(HRV.createEl(['hrv-character', 'hrv-character0', 'hrv-thumbnail'], '-char', statusEl),
        HRV.getPlayerName(1337),
        `<p>`
        // eslint-disable-next-line max-len
        + _('On Gairy\'s turn, he will place a Wheelbarrow to block an action space. He\'s too busy to do any farming, but that won\'t stop him from getting in your way!')
        + `</p><p><div class="hrv-gairy"></div></p>`);
    const statusSunriseEl = HRV.createEl([], '-sunrise', statusEl);
    statusSunriseEl.innerHTML = '';
    if (HRV.board.automaSunrise) {
      HRV.getSunriseEl(HRV.board.automaSunrise, `-tile`, statusSunriseEl);
    }
  },

  addResourceCounter: (player, resourceType, resourceEl, max = '', value = player[resourceType] || 0, icon = `[${resourceType.toLocaleUpperCase()}]`) => {
    if (!player || !resourceEl) {
      return;
    }
    const slotEl = HRV.createEl(['hrv-resource-slot', `hrv-resource-slot-${resourceType}`], `-${resourceType}`, resourceEl);
    const iconEl = HRV.createEl(['hrv-resource-icon'], `-icon`, slotEl);
    const qtyEl = HRV.createEl(['hrv-resource-qty'], '-qty', slotEl);
    if (max) {
      const maxEl = HRV.createEl(['hrv-resource-max'], '-max', slotEl);
      maxEl.innerHTML = max;
    }
    if (!player.counters) {
      player.counters = {};
    }
    if (!player.counters[resourceType]) {
      player.counters[resourceType] = new ebg.counter();
      player.counters[resourceType].create(qtyEl.id);
      player.counters[resourceType].speed = 40;
      iconEl.innerHTML = HRV.translate(icon);
    }
    if (+player.counters[resourceType].getValue() !== value) {
      player.counters[resourceType].toValue(value);
    }
    return slotEl;
  },

  getDieEl: (value, id = '-die', parentEl = undefined, prepend = 0) => {
    const dieEl = HRV.createEl(['hrv-die-3d-wrapper'], id, parentEl, prepend);
    dieEl.classList.remove('hrv-removeMe');
    if (dieEl.classList.contains(`hrv-die-val${value}`)) {
      return dieEl;
    }
    const innerEl = HRV.createEl(['hrv-die-3d'], `-inner`, dieEl);
    HRV.createEl(['hrv-die-side', 'hrv-die-block'], `-block`, innerEl);
    HRV.createEl(['hrv-die-side', 'hrv-die-block', 'hrv-die-block2'], `-block2`, innerEl);
    HRV.createEl(['hrv-die-side', 'hrv-die-block', 'hrv-die-block3'], `-block3`, innerEl);
    innerEl.style.animationDelay = (Math.floor(Math.pow(Math.random(), 2) * 50) / 100) + 's';
    [1, 2, 3, 4, 5, 6].forEach((n) => {
      dieEl.classList.toggle(`hrv-die-val${n}`, n === +value);
      const sideEl = HRV.createEl(['hrv-die-side', `hrv-die-side${n}`], `-side${n}`, innerEl);
      const faceEl = HRV.createEl(['hrv-die-face', `hrv-die-face${n}`], `-inner`, sideEl);
      HRV.createEl(['hrv-icon', `hrv-icon-die${n}`], `-icon`, faceEl);
    });
    return dieEl;
  },

  rollDie: (value) => {
    const diceEl = HRV.createEl(['hrv-diceDish'], `hrv-diceDish`, 'hrv');
    diceEl.classList.remove('hrv-vanishing');
    diceEl.classList.add('hrv-open');
    diceEl.innerHTML = '';
    const locEl = HRV.createEl(['hrv-dieLocation'], '-loc', diceEl);
    HRV.getDieEl(value, '-die', locEl).classList.add('hrv-die-rolling');
    setTimeout(() => {
      diceEl.classList.add('hrv-vanishing');
      setTimeout(() => {
        if (diceEl && diceEl.classList.contains('hrv-vanishing')) {
          diceEl.remove();
        }
      }, 6000);
    }, 1000);
  },

  getSpaceName: (spaceId) => ({
    11: _('General Store'),
    12: _('General Store'),
    13: _('General Store'),
    21: _('The Fields'),
    22: _('The Fields'),
    23: _('The Fields'),
    31: _('Workshop'),
    32: _('Workshop'),
    33: _('Workshop'),
    41: _('Trading Post'),
    42: _('Trading Post'),
    51: _('Farmer\'s Market'),
    52: _('Farmer\'s Market'),
    53: _('Farmer\'s Market'),
    54: _('Farmer\'s Market'),
    55: _('Farmer\'s Market'),
  })[spaceId] || '???',

  getCropName: (cropId) => ({
    1: _('Wheat'),
    2: _('Strawberry'),
    3: _('Blueberry'),
    4: _('Pumpkin'),
  })[cropId] || '???',

  getSeedName: (seedId) => {
    if (seedId === 3) {
      return `[SEED3]` + _('Blueberry Bush');
    }
    return `[SEED${seedId}]` + _('${type} Seed').replace('${type}', HRV.getCropName(seedId));
  },

  getFarmhouseEl: (farmId, id, parentEl, isPrestige) => {
    const tileEl = HRV.createEl(['hrv-icon', 'hrv-icon-farmhouse', `hrv-icon-farmhouse${farmId}`], id, parentEl);
    const tileHTML = `<div class="hrv-icon hrv-icon-farmhouse hrv-icon-farmhouse${farmId}${isPrestige ? ' hrv-farmhouse-prestige' : ''}"></div>`;
    HRV.setTooltip(tileEl,
        _('Farmhouse Tile'),
        `<p>${_('Each round during Sunrise, you may perform the action depicted on your Farmhouse Tile.')}</p>`
        + `${tileHTML}<p>${HRV.actionsToText(HRV.FARMHOUSE[farmId])}</p>`
    );
    tileEl.classList.toggle('hrv-farmhouse-prestige', isPrestige);
    return tileEl;
  },

  getAutomaColor: () => ['f9acab', 'f8961a', 'ec403c', '197aae'].find((c) =>
      !HRV.playerList.find((pId) => HRV.players[pId].color === c)),

  getPlayerColorIndex: (playerId = HRV.playerId) => ['ec403c', '197aae', 'f9acab', 'f8961a'].indexOf(
      playerId === 1337 ? HRV.getAutomaColor() : (HRV.players[playerId] || {}).color) + 1,

  animateHarvest: (playerId = HRV.playerId) => {
    const { field = [], counters } = HRV.players[playerId];
    let score = HRV.players[playerId].score;
    let fert = HRV.players[playerId].fert;
    let coins = HRV.players[playerId].coins;
    const cropVp = [0, 1, 1, 4, 6];
    const cropsHarvested = [0, 0, 0, 0, 0];
    const playerFarm = `.hrv-farmBoard${HRV.getPlayerColorIndex(playerId)}`;
    let delay = 0;
    field.forEach(({ shapeId, x, y }) => {
      const cropType = Math.floor(shapeId / 10);
      if (cropType < 1 || cropType > 4 || cropType === 3 && shapeId % 10 < 5) {
        return;
      }
      cropsHarvested[cropType]++;
      document.querySelectorAll(`${playerFarm} .hrv-x${x}.hrv-y${y} .hrv-icon`).forEach((el, i) => {
        el.style.width = `${el.clientWidth}px`;
        el.style.height = `${el.clientHeight}px`;
        HRV.slideElementOver(el, 'hrv-offscreen', delay, 600, 1, i > 0 ? undefined : () => {
          score += cropVp[cropType];
          counters.score.toValue(score);
        });
      });
      delay += 500;
    });
    if (cropsHarvested[1]) {
      const fertIconEl = document.querySelector(`#hrv-player${playerId}-resources-fert-icon .hrv-icon`);
      delay += 1000;
      for (let i = 0; i < cropsHarvested[1]; ++i) {
        HRV.slideElementOver(HRV.createEl(['hrv-icon', 'hrv-icon-fert']), fertIconEl,
            delay, 600, 1, () => {
          fert++;
          counters.fert.toValue(fert);
        });
        delay += 200;
      }
    }
    const uniqueCropsHarvested = cropsHarvested.filter((n) => n).length;
    if (uniqueCropsHarvested) {
      const coinIconEl = document.querySelector(`#hrv-player${playerId}-resources-coins-icon .hrv-icon`);
      delay += 1000;
      for (let i = 0; i < uniqueCropsHarvested; ++i) {
        HRV.slideElementOver(HRV.createEl(['hrv-icon', 'hrv-icon-coin']), coinIconEl,
            delay, 600, 1, () => {
          coins++;
          counters.coins.toValue(coins);
        });
        delay += 200;
      }
    }
    return delay;
  },
});
