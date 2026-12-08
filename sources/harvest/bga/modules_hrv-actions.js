/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Harvest implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * hrv-actions.js
 *
 * Action handlers
 */

HRV = Object.assign(HRV, {
  initTurnPrompt: () => {
    HRV.addActionButtons();
  },

  addActionButtons: () => {
    const { thisTurn } = HRV.board;
    if (thisTurn.placeWorker) {
      HRV.highlightActionSpaces();
      HRV.addResponsiveButton(_('Place ${worker}').replace('${worker}', `[WORKER${HRV.playerId}]`),
          () => HRV.activateSpace((data) => HRV.performAction('actionPlaceWorker', data)),
          () => HRV.getSelectionId(),
          'blue',
          'PlaceWorker',
          _('Choose an action space'));
    }
    Object.entries(thisTurn).forEach(([action, val]) => {
      val && HRV.addButtonForAction(action);
    });
    if (!thisTurn.placeWorker) {
      HRV.addResponsiveButton(_('End turn'),
          () => HRV.performAction('actionEndTurn'),
          () => !thisTurn.preventEndTurn,
          'red',
          'EndTurn',
          _('Perform an action before ending your turn'));
    }
  },

  addButtonForAction: (action, tradeType = 0) => {
    if (action >= 100) {
      const buttons = HRV.actionToButtons(action);
      HRV.addButton(buttons.map(([label]) => label).join(' / '), () => {
        HRV.setTitleBar(_('Choose an action'));
        buttons.forEach(([label, id, cost]) => {
          HRV.addResponsiveButton(label,
              () => HRV.processAction(id, action, cost, tradeType),
              () => HRV.canAfford(cost),
              'blue',
              id,
              _('Insufficient resources'));
        });
        HRV.addCancelButton();
      });
      return;
    }
    HRV.actionToButtons(action).forEach(([label, id, cost = 0, workshopAction]) => {
      if (workshopAction && HRV.board.thisTurn.workshopActionsTaken.includes(workshopAction)) {
        return;
      }
      if (document.getElementById(`hrv-button${id}`)) {
        return;
      }
      let error = _('Insufficient resources');
      if (id === 'Harvest') {
        error = _('You have nothing to harvest');
      } else if (id === 'Clear' && HRV.canAfford(cost)) {
        error = _('You have no forests left to clear');
      } else if (id === 'Bucket' && HRV.player.maxWater >= 9) {
        error = _('Your bucket capacity is at its maximum');
      }
      HRV.addResponsiveButton(label,
          () => HRV.processAction(id, action, cost, tradeType),
          () => HRV.canAfford(cost) && HRV.canPerform(id, action, cost),
          'blue',
          id,
          error
      );
    });
  },

  canPerform: (actionSpecifier, actionId, cost = 0) => {
    const actionType = actionSpecifier.replace(/\d/g, '');
    const isFree = [52, 59, 60].includes(+actionId);
    switch (actionType) {
      case 'Build':
        if (isFree || HRV.player.character === HRV.CHAR_FLOYD) {
          return HRV.board.bldgAvail.some((row) => row.length);
        }
        return HRV.board.bldgAvail.some((row, idx) => row.length && HRV.canAfford(cost + idx));
      case 'Tend':
        return HRV.canTendAny([], isFree);
      case 'Plant':
        return HRV.canPlantAny([], isFree);
      case 'Harvest':
        return HRV.player.field.some(({ shapeId }) => [10, 11, 20, 35, 36, 40, 41, 42, 43].includes(shapeId));
      case 'Clear':
        return HRV.player.field.some(({ shapeId }) => shapeId === 1);
      case 'Upgrade':
        return [1, 2, 3].some((n) => HRV.player.seeds[n] > 0);
      case 'Bucket':
        return HRV.player.maxWater < 9;
    }
    return true;
  },

  processAction: (actionSpecifier, actionId, cost, tradeType = 0) => {
    const actionType = actionSpecifier.replace(/\d/g, '');
    const actionSubtype = actionSpecifier.replace(/\D/g, '');
    const isFree = [52, 59, 60].includes(+actionId);
    HRV.cleanUp();
    switch (actionType) {
      case 'Gain':
        if (actionSubtype) {
          HRV.payCost(cost, (foxPay) => HRV.performAction('actionGain', { gainType: actionSubtype, foxPay }));
        } else {
          HRV.initSeedPrompt((gainType) => HRV.payCost(cost,
              (foxPay) => HRV.performAction('actionGain', { gainType, foxPay })));
          HRV.addCancelButton();
        }
        break;
      case 'Build':
        HRV.initBuildPrompt(isFree);
        break;
      case 'Tend':
        HRV.initTendPrompt(isFree, tradeType);
        break;
      case 'Plant':
        HRV.initPlantPrompt(isFree, tradeType);
        break;
      case 'Clear':
        HRV.initClearPrompt(cost, tradeType);
        break;
      case 'Bucket':
        HRV.payCost(cost, (foxPay) => HRV.performAction('actionBucketInc', { foxPay }));
        break;
      case 'Upgrade':
        HRV.initUpgradePrompt((seed) => HRV.payCost(cost,
            (foxPay) => HRV.performAction('actionUpgrade', { seed, foxPay, tradeType })),
            tradeType);
        break;
      case 'Space':
        HRV.setTitleBar(_('Choose a space'));
        HRV.addConfirmButton(() => HRV.activateSpace((data) => HRV.performAction('actionSpace', data)));
        HRV.addCancelButton();
        if (actionSubtype) {
          HRV.highlightActionSpaces(true, [12, 22, 32, 42]);
        } else {
          HRV.highlightActionSpaces(true,
              Object.entries(HRV.board.spaces).filter(([, ids]) => ids.includes(HRV.playerId)).map(([id]) => +id));
        }
        break;
      case 'ChooseOne':
        HRV.payCost(cost, (foxPay) => HRV.performAction('actionChooseOne', { index: actionSubtype, foxPay }));
        break;
      case 'Bldg':
        HRV.initWindmillPrompt();
        break;
      case 'Trade':
        HRV.initTradePrompt(actionSubtype);
        break;
      case 'Harvest':
        HRV.performAction('actionHarvest', { tradeType });
    }
  },

  initTradePrompt: (tradeType) => {
    if (!tradeType) {
      HRV.initSeedPrompt((seedId) => HRV.initTradePrompt(seedId), true, '', [], tradeType);
      HRV.addCancelButton();
      return;
    }
    HRV.renderPlayer(HRV.playerId, [], false, tradeType);
    HRV.setTitleBar(_('Choose a Trading Post action'));
    [61, 55, 51].forEach((action) => HRV.addButtonForAction(action, tradeType));
    HRV.addCancelButton();
  },

  initWindmillPrompt: () => {
    HRV.setTitleBar(_('Select a Building to reactivate'));
    HRV.player.field.forEach(({ shapeId }) => {
      if (shapeId > 100 && HRV.BUILDING[shapeId - 100] && HRV.BUILDING[shapeId - 100].effects.length) {
        HRV.selectable(`.hrv-building.hrv-building${shapeId - 100}`);
      }
    });
    HRV.addConfirmButton(() => {
      const selectedEl = document.querySelector('.hrv-selected');
      if (!selectedEl) {
        return;
      }
      const buildingId = selectedEl.dataset.building;
      HRV.performAction('actionBldg', { buildingId });
    });
    HRV.addCancelButton();
  },

  canTendAny: (tempSeeds = [], isFree) => {
    // Prioritize Blueberries
    return [2, 1, 3, 4].find((seedId) => {
      if (!isFree && HRV.getWaterCost([...tempSeeds, { seedId, x: 0, y: 0, rot: 0 }]) > HRV.player.water) {
        return false;
      }
      for (let x = 0; x < 6; ++x) {
        for (let y = 0; y < 6; ++y) {
          for (let rot = 0; rot < 4; ++rot) {
            if (HRV.isPlacementLegal([...tempSeeds, { seedId, x, y, rot }], true)) {
              return true;
            }
          }
        }
      }
    });
  },

  canPlantAny: (tempSeeds = [], isFree) => {
    return [1, 2, 3, 4].find((seedId) => {
      if (!isFree && HRV.getFertCost([...tempSeeds, { seedId, x: 0, y: 0, rot: 0 }]) > HRV.player.fert
          || tempSeeds.filter(({ seedId: ss }) => ss === seedId).length >= HRV.player.seeds[seedId]) {
        return false;
      }
      for (let x = 0; x < 6; ++x) {
        for (let y = 0; y < 6; ++y) {
          for (let rot = 0; rot < 4; ++rot) {
            if (HRV.isPlacementLegal([...tempSeeds, { seedId, x, y, rot }])) {
              return true;
            }
          }
        }
      }
    });
  },

  initTendPrompt: (isFree, tradeType, seeds = [], x = [], y = [], rotations = []) => {
    HRV.cleanUp();
    const getTempSeeds = (seedId = -1, sx = -1, sy = -1, sRot = -1) => {
      const tempSeeds = seeds.map((seedId, i) => ({ seedId, x: x[i], y: y[i], rot: rotations[i] }));
      if (seedId >= 0 && sx >= 0 && sy >= 0) {
        tempSeeds.push({ seedId, x: sx, y: sy, rot: sRot });
      }
      return tempSeeds;
    };
    HRV.renderPlayer(HRV.playerId, getTempSeeds(), true, tradeType, isFree);
    HRV.initSeedPrompt((seedId) => {
      const cb = (seeds, x, y, rotations) => {
        if (isFree && seeds.length) {
          if (seeds.length === 1 && seedId === 2) {
            // Special case: you can tend a second Strawberry
            const n = seeds.length - 1;
            const tempSeeds = getTempSeeds(seeds[n], x[n], y[n], rotations[n]);
            const tendableCrop = HRV.canTendAny(tempSeeds, true);
            if (tendableCrop === 2) {
              HRV.initPlaceCropPrompt(cb, tradeType, seedId, seeds, x, y, rotations, true, isFree);
              return;
            }
          }
          HRV.performAction('actionTend', { seeds, x, y, rotations, tradeType });
          return;
        }
        HRV.initTendPrompt(isFree, tradeType, seeds, x, y, rotations);
      };
      HRV.initPlaceCropPrompt(cb, tradeType, seedId, seeds, x, y, rotations, true, isFree);
    }, true, isFree ? 'tend' : 'water', getTempSeeds(), tradeType);
    if (seeds.length) {
      HRV.addButton(
          _('Finish tending'),
          () => {
            const doIt = () => HRV.performAction('actionTend', { seeds, x, y, rotations, tradeType });
            const tendableCrop = HRV.canTendAny(getTempSeeds());
            if (tendableCrop) {
              if (tendableCrop === 2 && seeds.filter((s) => s === 2).length % 2) {
                HRV.confirmationDialog(
                    _('Tending another Strawberry costs no Water. Do you want to finish tending without planting another Strawberry?'),
                    doIt);
                return;
              }
              HRV.confirmationDialog(
                  _('You can still tend a ${crop}. Are you sure you\'re finished tending?').replace('${crop}',
                      HRV.translate(`[SEED${tendableCrop}]`) + HRV.getCropName(tendableCrop)),
                  doIt);
              return;
            }
            doIt();
          },
          'red', 'TendFinish');
      HRV.addResponsiveButton(_('Undo last action'),
          () => {
            seeds.pop();
            x.pop();
            y.pop();
            rotations.pop();
            HRV.renderPlayer(HRV.playerId, getTempSeeds(), true, tradeType, isFree);
            HRV.initTendPrompt(isFree, tradeType, seeds, x, y, rotations);
          },
          () => seeds.length,
          'gray', 'TendUndo');
    }
    HRV.addCancelButton();
  },

  initBuildPrompt: (isFree) => {
    const { character = 0 } = HRV.player;
    [1, 2, 3].forEach((i) => {
      if (isFree || HRV.canAfford(i) || character === HRV.CHAR_FLOYD) {
        HRV.selectable(`.hrv-buildingRow${i} .hrv-building`);
      }
    });
    HRV.setTitleBar(_('Select a Building'));
    HRV.selectCallback = () => {
      const buildingId = HRV.getSelectionId();
      if (!buildingId) {
        return;
      }
      const cost = (isFree || character === HRV.CHAR_FLOYD) ? 0 : HRV.board.bldgAvail.findIndex((row) => row.includes(buildingId));
      let x = -1, y = -1;
      HRV.lockIn();
      HRV.cleanUp();
      HRV.setTitleBar(_('Choose where to place ${bldg}'), { bldg: _(HRV.BUILDING[buildingId].name) });
      const highlight = () => {
        for (let fx = 0; fx < 5; ++fx) {
          for (let fy = 0; fy < 5; ++fy) {
            if (HRV.isPlacementLegal([{ seedId: 0, x: fx, y: fy, rot: 0 }], false, true)) {
              if (fx !== x || fy !== y) {
                HRV.selectable(`.hrv-farmBoard${HRV.getPlayerColorIndex()} .hrv-selectCell.hrv-x${fx}.hrv-y${fy}`);
              }
            }
          }
        }
      };
      highlight();
      HRV.selectCallback = (targetEl, selected) => {
        if (!selected) {
          x = -1;
          y = -1;
          HRV.renderPlayer();
          highlight();
          return;
        }
        x = +targetEl.dataset.x;
        y = +targetEl.dataset.y;
        HRV.renderPlayer(HRV.playerId, [{ seedId: buildingId + 100, x, y, rot: 0 }]);
        highlight();
      };
      HRV.addResponsiveButton(_('Confirm'),
          () => HRV.payCost(cost, (foxPay) => HRV.performAction('actionBuild', { foxPay, buildingId, x, y })),
          () => x >= 0 && y >= 0,
          'blue',
          'Build',
          _('Choose a space'));
      HRV.addCancelButton();
    };
    HRV.addCancelButton();
  },

  initPlantPrompt: (isFree, tradeType, seeds = [], x = [], y = [], rotations = []) => {
    HRV.cleanUp();
    const getTempSeeds = (seedId, nx, ny, nRot) => {
      const tempSeeds = seeds.map((seedId, i) => ({ seedId, x: x[i], y: y[i], rot: rotations[i] }));
      if (nx >= 0 && ny >= 0 && seedId >= 0) {
        tempSeeds.push({ seedId, x: nx, y: ny, rot: nRot });
      }
      return tempSeeds;
    };
    HRV.renderPlayer(HRV.playerId, getTempSeeds(), false, tradeType, isFree);
    HRV.initSeedPrompt((seedId) => {
      const cb = (seeds, x, y, rotations) => {
        if (isFree && seeds.length) {
          HRV.performAction('actionPlant', { seeds, x, y, rotations, tradeType });
          return;
        }
        HRV.initPlantPrompt(isFree, tradeType, seeds, x, y, rotations);
      };
      HRV.initPlaceCropPrompt(cb, tradeType, seedId, seeds, x, y, rotations, false, isFree);
    }, true, isFree ? '' : 'fert', getTempSeeds(), tradeType);
    if (seeds.length) {
      HRV.addButton(
          _('Finish planting'),
          () => {
            // Warn if the player can still plant
            const doIt = () => HRV.performAction('actionPlant', { seeds, x, y, rotations, tradeType });
            const tempSeeds = getTempSeeds();
            if ([1, 2, 3, 4].includes(tradeType)) {
              tempSeeds.push({ seedId: tradeType, x: -9, y: -9, rot: 0 });
            }
            const plantableCrop = HRV.canPlantAny(tempSeeds);
            if (plantableCrop) {
              HRV.confirmationDialog(
                  _('You can still plant a ${crop}. Are you sure you\'re finished planting?').replace('${crop}',
                      HRV.translate(HRV.getSeedName(plantableCrop))),
                  doIt);
              return;
            }
            doIt();
          },
          'red', 'PlantFinish');
      HRV.addResponsiveButton(_('Undo last action'),
          () => {
            seeds.pop();
            x.pop();
            y.pop();
            rotations.pop();
            HRV.renderPlayer(HRV.playerId, getTempSeeds(), false, tradeType, isFree);
            HRV.initPlantPrompt(isFree, tradeType, seeds, x, y, rotations);
          },
          () => seeds.length,
          'gray', 'PlantUndo');
    }
    HRV.addCancelButton();
  },

  initPlaceCropPrompt: (
      cb, tradeType, seedId, seeds = [], x = [], y = [], rotations = [], isTend = false, isFree = false) => {
    // noinspection JSMismatchedCollectionQueryUpdate
    let newX = -1, newY = -1, newRot = 0, validRots = [];
    const getTempSeeds = (seedId, nx, ny, nRot) => {
      const tempSeeds = seeds.map((seedId, i) => ({ seedId, x: x[i], y: y[i], rot: rotations[i] }));
      if (nx >= 0) {
        tempSeeds.push({ seedId, x: nx, y: ny, rot: nRot });
      }
      return tempSeeds;
    };
    if (isTend && seedId === 3) {
      HRV.setTitleBar(_('Choose a Blueberry Bush to tend'));
    } else {
      HRV.setTitleBar(_('Choose where to plant your ${seed}').replace('${seed}', HRV.getSeedName(seedId)));
    }
    if (seedId !== 2 && (!isTend || seedId !== 3)) {
      HRV.createEl(['hrv-subtitle'], '-subtitle',
          'pagemaintitletext').innerText = _('Select the space containing the top left corner of your crop.');
      HRV.addResponsiveButton(_('Rotate'),
          () => {
            newRot = validRots[(validRots.indexOf(newRot) + 1) % validRots.length];
            HRV.renderPlayer(HRV.playerId, getTempSeeds(seedId, newX, newY, newRot), isTend, tradeType);
            highlight();
          },
          () => validRots.length > 1,
          'gray', 'PlaceCropRotate');
    }
    const highlight = () => {
      for (let fx = 0; fx < 6; ++fx) {
        for (let fy = 0; fy < 6; ++fy) {
          if ([0, 1, 2, 3].some((r) => HRV.isPlacementLegal(getTempSeeds(seedId, fx, fy, r), isTend))) {
            if (newX !== fx || newY !== fy) {
              HRV.selectable(`.hrv-farmBoard${HRV.getPlayerColorIndex()} .hrv-selectCell.hrv-x${fx}.hrv-y${fy}`);
            }
          }
        }
      }
    };
    HRV.addResponsiveButton(_('Confirm'),
        () => cb([...seeds, seedId], [...x, newX], [...y, newY], [...rotations, newRot]),
        () => newX >= 0 && HRV.isPlacementLegal(getTempSeeds(seedId, newX, newY, newRot), isTend),
        'blue', 'PlaceCropConfirm', _('Choose a space'));
    HRV.addButton(_('Return to seed selection'),
        () => cb(seeds, x, y, rotations),
        'gray', 'PlaceCropUndo');
    HRV.addCancelButton();
    highlight();
    HRV.selectCallback = (targetEl, selected) => {
      if (!selected) {
        newX = -1;
        newY = -1;
        HRV.renderPlayer(HRV.playerId, getTempSeeds(seedId, newX, newY, newRot), isTend, tradeType, isFree);
        highlight();
        return;
      }
      newX = +targetEl.dataset.x;
      newY = +targetEl.dataset.y;
      validRots = [0];
      if (seedId === 1) {
        validRots = [1, 0];
      } else if (seedId === 3) {
        validRots = [0, 1];
      } else if (seedId === 4) {
        validRots = [0, 1, 2, 3];
      }
      validRots = validRots.filter((r) => HRV.isPlacementLegal(getTempSeeds(seedId, newX, newY, r), isTend));
      newRot = validRots[0];
      HRV.renderPlayer(HRV.playerId, getTempSeeds(seedId, newX, newY, newRot), isTend, tradeType, isFree);
      highlight();
    };
  },

  getOccupiedSpaces: ({ seedId, x, y, rot }) => {
    switch (seedId) {
      case 1:
        if (rot) {
          return [[x, y], [x, y + 1], [x, y + 2]];
        }
        return [[x, y], [x + 1, y], [x + 2, y]];
      case 2:
        return [[x, y]];
      case 3:
        if (rot) {
          return [[x, y], [x, y + 1]];
        }
        return [[x, y], [x + 1, y]];
      case 4:
        if (rot === 0) {
          return [[x, y], [x, y + 1], [x + 1, y + 1]];
        } else if (rot === 1) {
          return [[x, y], [x + 1, y], [x, y + 1]];
        } else if (rot === 2) {
          return [[x, y], [x + 1, y], [x + 1, y + 1]];
        } else {
          return [[x, y + 1], [x + 1, y], [x + 1, y + 1]];
        }
    }
    return [[x, y], [x + 1, y], [x, y + 1], [x + 1, y + 1]];
  },

  getPlotContents: (x, y, tempPlacements = []) => {
    const fieldMap = [
      [0, 0, 0, 0, -1, -1],
      [0, 0, 0, 0, -1, -1],
      [0, 0, 0, 0, 0, 0],
      [0, 0, 0, 0, 0, 0],
      [0, 0, 0, 0, 0, 0],
      [0, 0, 0, 0, 0, 0]];
    const { field = [] } = HRV.player;
    if (fieldMap[x] === undefined || fieldMap[x][y] === undefined) {
      return 0;
    }
    field.forEach(({ x: fx, y: fy, shapeId }) => {
      if (shapeId === 1) {
        fieldMap[fx][fy] = fieldMap[fx + 1][fy] = fieldMap[fx][fy + 1] = fieldMap[fx + 1][fy + 1] = 1;
      } else {
        HRV.getOccupiedSpaces({ seedId: Math.floor(shapeId / 10), x: fx, y: fy, rot: shapeId % 5 }).forEach(([sx, sy]) => {
          fieldMap[sx][sy] = shapeId;
        });
      }
    });
    const tempSeed = tempPlacements.find((seed) => HRV.getOccupiedSpaces(seed).some(([sx, sy]) => sx === x && sy === y));
    if (tempSeed) {
      // Blueberry: If we have a temp seed atop a bush, return the filled bush
      if (tempSeed.seedId === 3 && fieldMap[x][y] === 30 + tempSeed.rot) {
        return fieldMap[x][y] + 5;
      }
      return tempSeed.seedId * 10 + tempSeed.rot;
    }
    return fieldMap[x][y];
  },

  isPlotEmpty: (x, y, tempPlacements = []) => HRV.getPlotContents(x, y, tempPlacements) === 0,

  isPlacementLegal: (tempPlacements, isTend, isBuild) => {
    const { field = [] } = HRV.player;
    const goodSeeds = [];
    if (!tempPlacements.length) {
      return false;
    }
    return tempPlacements.every((seed) => {
      // Tend Blueberry: Ensure the space contains a bush
      if (isTend && seed.seedId === 3) {
        // Is there a bush exactly on this space?
        let isGoodSeed = field.some(({ x, y, shapeId }) => shapeId === 30 + seed.rot && x === seed.x && y === seed.y);
        // Is it still vacant?
        isGoodSeed &= HRV.getPlotContents(seed.x, seed.y, goodSeeds) === 30 + seed.rot;
        goodSeeds.push(seed); // If it's not actually good, we abort anyway
        return isGoodSeed;
      }
      // Ensure the space is vacant
      const seedSpaces = HRV.getOccupiedSpaces(seed);
      if (isBuild) {
        if (seedSpaces.some(([x, y]) => x < 0 || y < 0 || x > 5 || y > 5
            || HRV.getPlotContents(x, y, goodSeeds) === 1
            || HRV.getPlotContents(x, y, goodSeeds) < 0
            || HRV.getPlotContents(x, y, goodSeeds) >= 100)) {
          return false;
        }
      } else if (seedSpaces.some(([x, y]) => x < 0 || y < 0 || x > 5 || y > 5 || !HRV.isPlotEmpty(x, y, goodSeeds))) {
        return false;
      }
      // Tend: Ensure that a same crop is adjacent
      if (isTend && !seedSpaces.some(([x, y]) => {
        return [[x - 1, y], [x + 1, y], [x, y - 1], [x, y + 1]].some(([x2, y2]) =>
            Math.floor(HRV.getPlotContents(x2, y2, goodSeeds) / 10) === seed.seedId);
      })) {
        return false;
      }
      goodSeeds.push(seed);
      return true;
    });
  },

  initClearPrompt: (cost, tradeType) => {
    HRV.setTitleBar(_('Choose a space to clear'));
    HRV.selectable(`.hrv-farmBoard${HRV.getPlayerColorIndex()} .hrv-forest`);
    HRV.addConfirmButton(() => {
      const selectedEl = document.querySelector('.hrv-selected');
      if (!selectedEl) {
        return;
      }
      const x = +selectedEl.dataset.x;
      const y = +selectedEl.dataset.y;
      HRV.payCost(cost, (foxPay) => HRV.performAction('actionClear', { foxPay, tradeType, x, y }));
    });
    HRV.addCancelButton();
  },

  initUpgradePrompt: (cb, tradeType) => {
    const { seeds = [] } = HRV.player;
    HRV.setTitleBar(_('Select a Seed'));
    [1, 2, 3].forEach((i) => {
      HRV.addResponsiveButton(
          _('Upgrade ${seed1} to ${seed2}').replace('${seed1}', HRV.getSeedName(i)).replace('${seed2}', HRV.getSeedName(i + 1)),
          () => cb(i),
          () => +tradeType === i ? seeds[i] > 1 : seeds[i] > 0,
          'blue',
          `Upgrade${i}`);
    });
    HRV.addCancelButton();
  },

  getFertCost: (seeds, tradeType = 0) => {
    if (tradeType === 10) {
      return 2 + HRV.getFertCost(seeds);
    }
    if (Array.isArray(seeds)) {
      return seeds.reduce((acc, seed) => acc + HRV.getFertCost(seed), 0);
    } else if (typeof seeds === 'number') {
      if (HRV.player.character === HRV.CHAR_PENNY) {
        return [0, 0, 0, 1, 2][seeds] || 0;
      }
      return [0, 0, 1, 2, 3][seeds] || 0;
    } else {
      return HRV.getFertCost(seeds.seedId);
    }
  },

  getWaterCost: (seeds, tradeType = 0) => {
    if (tradeType === 11) {
      return 3 + HRV.getWaterCost(seeds);
    }
    if (Array.isArray(seeds)) {
      return Math.ceil(seeds.reduce((acc, seed) => acc + HRV.getWaterCost(seed), 0));
    } else if (typeof seeds === 'number') {
      return [0, 1, 0.5, 2, 3][seeds] || 0;
    } else {
      return HRV.getWaterCost(seeds.seedId);
    }
  },

  initSeedPrompt: (cb, ownedOnly = false, checkCost = '', tempSeeds = [], tradeType = 0) => {
    const { seeds = [], fert = 0, water = 0, field = [] } = HRV.player;
    const numTempSeeds = [0, 1, 2, 3, 4].map((n) => tempSeeds.filter(({ seedId }) => seedId === n).length);
    if (numTempSeeds[tradeType] !== undefined) {
      numTempSeeds[tradeType]++;
    }
    HRV.setTitleBar(_('Select a Seed'));
    if (checkCost === 'water') {
      HRV.setTitleBar(_('Select a Crop'));
    }
    [1, 2, 3, 4].forEach((seedId) => {
      let active = true;
      if (ownedOnly) {
        if (checkCost === 'water' || checkCost === 'tend') {
          // Tend: Check if the player has the crop on the field
          if (seedId === 3) {
            // Blueberry: Check for an empty bush
            active &= field.some(({ shapeId, x, y }) =>
                [30, 31].includes(shapeId) && !tempSeeds.some(({ x: tx, y: ty }) => tx === x && ty === y));
          } else {
            active &= field.some(({ shapeId }) => Math.floor(shapeId / 10) === seedId);
          }
        } else {
          // Check if the player has remaining seeds
          active &= seeds[seedId] - numTempSeeds[seedId] > 0;
        }
      }
      if (checkCost === 'fert') {
        active &= fert >= HRV.getFertCost([...tempSeeds, seedId], tradeType);
      }
      if (checkCost === 'water') {
        active &= water >= HRV.getWaterCost([...tempSeeds, seedId], tradeType);
      }
      HRV.addResponsiveButton(checkCost === 'water' ? `[SEED${seedId}]${HRV.getCropName(seedId)}` : HRV.getSeedName(seedId),
          () => cb(seedId),
          () => active,
          'blue',
          `Seed${seedId}`,
          _('Insufficient resources'));
    });
  },

  activateSpace: (cb, force) => {
    const spaceId = HRV.getSelectionId();
    if (!spaceId) {
      return;
    }
    if ([31, 32, 33].includes(spaceId) && HRV.board.thisTurn[81] > 0 && !force) {
      HRV.confirmationDialog(_('If you use this space now, you will forfeit your remaining Workshop actions. Are you sure you want to do this?'),
          () => HRV.activateSpace(cb, true));
    }
    HRV.payCost(HRV.getSpaceCost(spaceId), (foxPay) => cb({ spaceId, foxPay }));
  },

  payCost: (coinCost, cb) => {
    const { character = 0, fert = 0, coins = 0, water = 0 } = HRV.player;
    let foxPay = [];
    if (character !== HRV.CHAR_RIVER || fert + water <= 0 || typeof coinCost !== 'number' || coinCost <= 0) {
      cb();
      return;
    }
    HRV.setTitleBar('${you} may spend [WATER]/[FERT] in place of [COIN]');
    HRV.lockIn();
    HRV.cleanUp();
    const waterEl = HRV.createEl(['hrv-inline'], 'hrv-foxWater', 'generalactions');
    const fertEl = HRV.createEl(['hrv-inline'], 'hrv-foxFert', 'generalactions');
    const payEl = HRV.addResponsiveButton(_('Pay ${cost}').replace('${cost}', `[COIN${coinCost}]`),
        () => cb(foxPay),
        () => foxPay.length + coins >= coinCost,
        'blue',
        'FoxPay',
        _('Insufficient resources'));
    const updateButtons = () => {
      const foxCoins = coinCost - foxPay.length;
      const foxFert = foxPay.filter((f) => f === 10).length;
      const foxWater = foxPay.filter((f) => f === 11).length;
      const costStr = [];
      if (foxCoins) {
        costStr.push(`[COIN${foxCoins}]`);
      }
      if (foxFert) {
        costStr.push(`[FERT${foxFert}]`);
      }
      if (foxWater) {
        costStr.push(`[WATER${foxWater}]`);
      }
      waterCountEl.innerHTML = HRV.translate(`[WATER${foxPay.filter((f) => f === 11).length}]`);
      fertCountEl.innerHTML = HRV.translate(`[FERT${foxPay.filter((f) => f === 10).length}]`);
      payEl.innerHTML = HRV.translate(_('Pay ${cost}').replace('${cost}', costStr.join(' ')));
      HRV.updateResponsiveButtons();
    };

    const waterCountEl = HRV.createEl(['hrv-inline'], '-count', waterEl);
    const waterMinusEl = HRV.addResponsiveButton('-',
        () => {
          foxPay = foxPay.filter((_, i) => i !== foxPay.indexOf(11));
          updateButtons();
        },
        () => foxPay.includes(11), 'blue', 'FoxWaterMinus');
    waterEl.prepend(waterMinusEl);
    waterCountEl.innerHTML = HRV.translate(`[WATER${foxPay.filter((f) => f === 11).length}]`);
    const waterPlusEl = HRV.addResponsiveButton('+',
        () => {
          foxPay.push(11);
          updateButtons();
        },
        () => foxPay.filter((f) => f === 11).length < water && foxPay.length < coinCost, 'blue', 'FoxWaterPlus');
    waterEl.append(waterPlusEl);

    const fertCountEl = HRV.createEl(['hrv-inline'], '-count', fertEl);
    const fertMinusEl = HRV.addResponsiveButton('-',
        () => {
          foxPay = foxPay.filter((_, i) => i !== foxPay.indexOf(10));
          updateButtons();
        },
        () => foxPay.includes(10), 'blue', 'FoxFertMinus');
    fertEl.prepend(fertMinusEl);
    fertCountEl.innerHTML = HRV.translate(`[FERT${foxPay.filter((f) => f === 10).length}]`);
    const fertPlusEl = HRV.addResponsiveButton('+',
        () => {
          foxPay.push(10);
          updateButtons();
        },
        () => foxPay.filter((f) => f === 10).length < fert && foxPay.length < coinCost, 'blue', 'FoxFertPlus');
    fertEl.append(fertPlusEl);

    HRV.addCancelButton();
  },

  getSpaceCost: (spaceId) => {
    if (!HRV.boardSpaces[spaceId]) {
      return 0;
    }
    if (HRV.boardSpaces[spaceId].market === 1 && HRV.FARMERMARKET[HRV.board.marketLg]) {
      return HRV.FARMERMARKET[HRV.board.marketLg][spaceId - 51].cost;
    } else if (HRV.boardSpaces[spaceId].market === 2 && HRV.FARMERMARKET[HRV.board.marketSm]) {
      return HRV.FARMERMARKET[HRV.board.marketSm][spaceId - 54].cost;
    } else if (+spaceId === 23) {
      return HRV.board.roundNum;
    }
    return 0;
  },

  highlightActionSpaces: (allowClosed = false, spaceIds = undefined) => {
    Object.keys(HRV.boardSpaces).forEach((spaceId) => {
      if (spaceIds && !spaceIds.includes(+spaceId)) {
        return;
      }
      const cost = HRV.getSpaceCost(spaceId);
      if (!HRV.canAfford(cost) || !HRV.isSpaceOpen(+spaceId) && !allowClosed) {
        return;
      }
      document.getElementById(`hrv-space${spaceId}`).classList.add('hrv-selectable');
    });
  },

  canAfford: (cost) => {
    const { coins = 0, character = 0, fert = 0, water = 0 } = HRV.player;
    if (cost === undefined) {
      return true;
    } else if (typeof cost === 'function') {
      return cost();
    }
    return coins >= cost || character === HRV.CHAR_RIVER && coins + fert + water >= cost;
  },

  isSpaceOpen: (spaceId) => {
    if (HRV.boardSpaces[spaceId] && HRV.boardSpaces[spaceId].market === 2 && HRV.board.marketSm === 0) {
      return false;
    }
    return HRV.board.spaces[spaceId].filter((n) => n === 0).length;
  },

  initSetupPrompt: () => {
    const { character, farmhouse } = HRV.player;
    const containerEl = HRV.createEl(['hrv-setup', 'hrv-cleanMe', 'whiteblock'], 'hrv-setup', 'hrv', 1);
    const selectChar = (charId) => {
      HRV.setTitleBar(_('Select your Farmhouse Tile'));
      if (Array.isArray(farmhouse)) {
        farmhouse.forEach((farmId) => {
          HRV.addButton(`[FARMHOUSE${farmId}]`,
              () => HRV.performAction('actionSetupChoose', { charId, farmhouse: farmId }),
              'blue', `Tile${farmId}`);
        });
      }
      HRV.addCancelButton();
    };
    if (HRV.current_player_is_active) {
      HRV.setTitleBar(_('Select your Character'));
    }
    if (Array.isArray(character)) {
      character.forEach((charId) => {
        HRV.getCharEl(charId, `-char${charId}`, containerEl);
        if (!HRV.current_player_is_active) {
          return;
        }
        HRV.setCharacterTooltip(charId,
            HRV.addButton(HRV.getCharacterName(charId, true),
                () => selectChar(charId), 'blue', `Char${charId}`));
      });
    } else if (HRV.current_player_is_active) {
      selectChar(character);
    }
    if (Array.isArray(farmhouse)) {
      const farmsEl = HRV.createEl(['hrv-col'], '-farms', containerEl);
      farmhouse.forEach((farmId) => HRV.getFarmhouseEl(farmId, `-farmhouse${farmId}`, farmsEl));
    }
  },

  initDraftPrompt: () => {
    const { character = [], farmhouse = [] } = HRV.board.draft;
    const containerEl = HRV.createEl(['hrv-setup', 'hrv-cleanMe', 'whiteblock'], 'hrv-setup', 'hrv', 1);
    character.forEach((charId) => HRV.getCharEl(charId, `-char${charId}`, containerEl));
    if (farmhouse.length) {
      const farmsEl = HRV.createEl(['hrv-col'], '-farms', containerEl);
      farmhouse.forEach((farmId) => HRV.getFarmhouseEl(farmId, `-farmhouse${farmId}`, farmsEl));
    }
    if (!HRV.current_player_is_active) {
      return;
    }
    HRV.setTitleBar(_('Select a Character or Farmhouse Tile'));
    if (HRV.player.farmhouse !== 0) {
      HRV.setTitleBar(_('Select a Character'));
    } else {
      HRV.selectable('#hrv-setup .hrv-icon-farmhouse');
    }
    if (HRV.player.character !== 0) {
      HRV.setTitleBar(_('Select a Farmhouse Tile'));
    } else {
      HRV.selectable('#hrv-setup .hrv-character');
    }
    HRV.addConfirmButton(() => {
      const selected = HRV.getSelectionId();
      if (!selected) {
        return;
      }
      const selectedEl = document.querySelector('.hrv-selected');
      if (selectedEl.classList.contains('hrv-character')) {
        HRV.performAction('actionSetupDraft', { charId: selected });
      } else {
        HRV.performAction('actionSetupDraft', { farmhouse: selected });
      }
    });
  },

  initSunrisePrompt: () => {
    const containerEl = HRV.createEl(['hrv-setup', 'hrv-cleanMe', 'whiteblock'], 'hrv-setup', 'hrv', 1);
    HRV.board.sunriseAvail.forEach((tileId) => {
      HRV.getSunriseEl(tileId, `-sunrise${tileId}`, containerEl);
    });
    if (!HRV.current_player_is_active) {
      return;
    }
    HRV.selectable('.hrv-setup .hrv-sunrise');
    HRV.addConfirmButton(() => HRV.performAction('actionChooseSunrise', { sunriseId: HRV.getSelectionId() }));
  },
});
