/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Parks implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * pks-actions.js
 *
 * Action handlers
 */

PKS = Object.assign(PKS, {
  RSC_WILD: 5,
  RSC_ANY: 0,

  initSetupPrompt: () => {
    if (!Array.isArray(PKS.player.passion)) {
      return;
    }
    PKS.setTitleBar(_('Choose a Passion card to keep'));
    PKS.player.passion.forEach((keepId) => PKS.addButton(PKS.getPassionTitle(keepId),
        () => PKS.performAction('actionSetupChoosePassion', { keepId }), 'blue', `Passion${keepId}`));
    PKS.addWarningMessage(_('Check your player panel for details on your Passion cards.'));
  },

  initSoloPrompt: () => {
    const { isFrontRanger = 0, mainCard = 0, otherCard } = PKS.board.automa;
    const color1 = PKS.getPlayerColorIndex(1337);
    const color2 = PKS.getPlayerColorIndex(1338);
    const teddyEl = PKS.createEl(['whiteblock', 'pks-cleanMe'], 'pks-teddy', 'pks', 1);
    PKS.createEl(['pks-teddy', 'pks-cardBack'], '-back', teddyEl).classList.toggle('pks-teddy0', !isFrontRanger);
    const mainEl = PKS.createEl(['pks-teddy', `pks-teddy${mainCard}`], '-main', teddyEl);
    const otherEl = PKS.createEl(['pks-teddy', `pks-teddy${otherCard}`], '-other', teddyEl);
    PKS.setTooltip(mainEl, _('Ranger Teddy'), PKS.getTeddyTooltip(mainCard));
    PKS.setTooltip(otherEl, _('Ranger Teddy'), PKS.getTeddyTooltip(otherCard));
    mainEl.innerHTML = `<div class="pks-teddyOrder">1</div>`;
    otherEl.innerHTML = `<div class="pks-teddyOrder">2</div>`;
    PKS.setTitleBar(_('Choose which Hiker to move first'));
    PKS.addButton(`[HIKER${color1}]`, () => PKS.performAction('actionAutomaCard', { mainCardId: 1337 }), 'blue', 'Solo1');
    PKS.addButton(`[HIKER${color2}]`, () => PKS.performAction('actionAutomaCard', { mainCardId: 1338 }), 'blue', 'Solo2');
  },

  initTurnPrompt: () => {
    const rscTotal = PKS.arraySum([1, 2, 3, 4, 5].map((r) => PKS.player.rsc[r]));
    const actions = {
      201: { prompt: PKS.initMovePrompt },
      202: { prompt: PKS.initGearPrompt, enabled: PKS.canBuyGear(999) || PKS.board.gear.some(PKS.canBuyGear) },
      203: {
        prompt: PKS.initCanteenPrompt,
        enabled: PKS.player.canteens.some((canteenId) => canteenId === 0),
        error: _('You cannot hold any more Canteens'),
      },
      211: { // 1 => wild
        prompt: () => PKS.initPayPrompt(1, (payRsc) => PKS.performAction('actionWildPhoto', { actionId: 211, payRsc })),
        enabled: rscTotal >= 1 && (PKS.player.rsc[5] === 0 || !PKS.board.volunteers.includes(2)),
        error: rscTotal >= 1
            ? _('You are under the effects of Wildlife Conservation and already have [RSC5] in your Backpack')
            : _('Insufficient resources'),
        noAuto: 1,
      },
      212: { // 1 => Photo
        prompt: () => PKS.initPayPrompt(1, (payRsc) => PKS.performAction('actionWildPhoto', { actionId: 212, payRsc })),
        enabled: rscTotal >= 1 && (PKS.board.shutterbugPlayerId === PKS.playerId || !PKS.board.volunteers.includes(5)),
        error: rscTotal >= 1
            ? _('You are under the effects of Environmental Studies and do not have the Shutterbug')
            : _('Insufficient resources'),
        noAuto: 1,
      },
      214: { // 2 => 2 wild
        prompt: () => PKS.initPayPrompt(2, ([payRsc, payRsc2]) =>
            PKS.performAction('actionWildPhoto', { actionId: 214, payRsc, payRsc2 })),
        enabled: rscTotal >= 2 && (PKS.player.rsc[5] === 0 || !PKS.board.volunteers.includes(2)),
        error: rscTotal >= 2
            ? _('You are under the effects of Wildlife Conservation and already have [RSC5] in your Backpack')
            : _('Insufficient resources'),
        noAuto: 1,
      },
      215: { // Canteen / 1 => Photo (Canteen)
        prompt: () => PKS.initCanteenPrompt(215, []),
        label: PKS.getEffectDescription(203),
        enabled: PKS.player.canteens.some((canteenId) => canteenId === 0),
        error: _('You cannot hold any more Canteens'),
      },
      '215b': { // Canteen / 1 => Photo (Photo)
        prompt: () => PKS.initPayPrompt(1, (payRsc) => PKS.performAction('actionWildPhoto', { actionId: 215, payRsc })),
        label: '[ANY1] [ARROW] ' + PKS.getEffectDescription(106),
        enabled: rscTotal >= 1 && (PKS.board.shutterbugPlayerId === PKS.playerId || !PKS.board.volunteers.includes(5)),
        error: rscTotal >= 1
            ? _('You are under the effects of Environmental Studies and do not have the Shutterbug')
            : _('Insufficient resources')
      },
      220: {
        prompt: PKS.initVisitPrompt,
        enabled: PKS.board.parks.concat(PKS.player.reserved).some((p) => PKS.canVisitPark(p)),
        error: PKS.getVisitError(),
      },
      221: {
        prompt: PKS.initVisitPrompt,
        label: PKS.getEffectDescription(220),
        enabled: PKS.board.parks.concat(PKS.player.reserved).some((p) => PKS.canVisitPark(p)),
        error: PKS.getVisitError(),
      },
      '221b': { prompt: PKS.initReservePrompt, label: PKS.getEffectDescription(222) },
      222: { prompt: PKS.initReservePrompt },
      230: { prompt: PKS.initPassionPrompt },
      240: { prompt: PKS.initChoosePrompt },
      241: { prompt: PKS.initChoosePrompt },
      242: { prompt: () => PKS.initPayPrompt(2,
            ([gainRsc, gainRsc2]) => PKS.performAction('actionGainRsc', { actionId: 242, gainRsc, gainRsc2 }),
            false, _('Choose two resources to gain'), [_('Gain'), _('Gain ${cost}')], 1, 1) },
      251: { prompt: () => PKS.performAction('actionWildPhoto', { actionId: 251, payRsc: 1 }), enabled: PKS.player.rsc[1] > 0 },
      252: { prompt: () => PKS.performAction('actionWildPhoto', { actionId: 252, payRsc: 2 }), enabled: PKS.player.rsc[2] > 0 },
      253: { prompt: () => PKS.performAction('actionWildPhoto', { actionId: 253, payRsc: 3 }), enabled: PKS.player.rsc[3] > 0 },
      254: { prompt: () => PKS.performAction('actionWildPhoto', { actionId: 254, payRsc: 4 }), enabled: PKS.player.rsc[4] > 0 },
    };
    const { thisTurn } = PKS.board;
    const actionSet = thisTurn.actions;
    const flaggedActions = Object.keys(actions).filter((key) => actionSet.includes(+key.replace(/\D/, '')));
    const canEndTurn = (thisTurn.reqActions || []).length === 0 && !thisTurn.actions.includes(201);
    if (actionSet.includes(205)) {
      PKS.initPlaceCanteenPrompt(205);
      return;
    }
    if (flaggedActions.length === 1 && !canEndTurn && !actions[flaggedActions[0]].noAuto) {
      actions[flaggedActions[0]].prompt(flaggedActions[0]);
    } else {
      flaggedActions.forEach((key) => {
        const actionId = +key.replace(/\D/, '');
        const {
          prompt, label = PKS.getEffectDescription(actionId), enabled = true, color = 'blue', error
        } = actions[key];
        const cb = (action) => () => {
          PKS.cleanUp();
          action(actionId);
          PKS.addCancelButton();
        };
        PKS.addResponsiveButton(label, cb(prompt), enabled, color, `Action${key}`, error || _('Insufficient resources'));
      });
    }
    if (thisTurn.waterGained > 0 && PKS.player.rsc[4] > 0
        && PKS.player.canteenWater.some((isFull, i) => !isFull && (PKS.player.canteens[i * 2] || PKS.player.canteens[i * 2 + 1]))) {
      PKS.addButton('[RSC4] [ARROW] ' + _('Fill canteen'), PKS.initFillCanteenPrompt, 'gray', 'FillCanteen');
    }
    if (canEndTurn) {
      const rscLimit = PKS.getResourceLimit();
      const rscDiscard = rscTotal - rscLimit;
      const endCb = rscDiscard > 0
          ? () => PKS.initPayPrompt(rscDiscard, (discardRscList) =>
              PKS.performAction('actionEndTurn', { discardRscList }),
              false,
              _('You must discard [ANY${n}] to reach your backpack capacity of ${m}').replace('${n}', rscDiscard).replace('${m}', rscLimit),
              [_('Discard'), _('Discard ${cost}')])
          : () => PKS.performAction('actionEndTurn', { discardRscList: [] });
      PKS.addButton(_('End turn'), endCb, 'red', 'EndTurn');
    }
  },

  initChoosePrompt: (actionId) => {
    PKS.setTitleBar(_('Choose a resource'));
    if (actionId === 240) {
      PKS.addButton('[RSC1]', () => PKS.performAction('actionGainRsc', { actionId, gainRsc: 1 }), 'blue', 'Rsc1');
      PKS.addButton('[RSC2]', () => PKS.performAction('actionGainRsc', { actionId, gainRsc: 2 }), 'blue', 'Rsc2');
    } else if (actionId === 241) {
      PKS.addButton('[RSC3]', () => PKS.performAction('actionGainRsc', { actionId, gainRsc: 3 }), 'blue', 'Rsc3');
      PKS.addButton('[RSC4]', () => PKS.performAction('actionGainRsc', { actionId, gainRsc: 4 }), 'blue', 'Rsc4');
    }
    PKS.addCancelButton();
  },

  initVisitPrompt: (actionId, payRsc) => {
    if (PKS.board.volunteers.includes(9) && !payRsc) {
      PKS.setTitleBar(_('${card}: ${effect}').replace('${card}', PKS.getVolunteerData(9).name).replace('${effect}',
          _('You must spend [RSC2]/[RSC1] first')));
      [2, 1, 5].forEach((rsc) => {
        if (PKS.player.rsc[rsc] > 0) {
          PKS.addButton(`[RSC${rsc}]`, () => PKS.initVisitPrompt(actionId, rsc), 'blue', `RSC${rsc}`);
        }
      });
      return;
    }
    PKS.setTitleBar(_('Choose a Park to visit'));
    if (payRsc) {
      PKS.addSubtitleMessage(_('${rsc} will be added to the cost of the Park').replace('${rsc}', `[RSC${payRsc}]`));
    }
    PKS.board.parks.concat(PKS.player.reserved).filter((p) => PKS.canVisitPark(p, [9], payRsc)).forEach((cardId) =>
        PKS.selectable(`.pks-card${cardId}`));
    PKS.addConfirmButton(() => {
      const parkId = PKS.getSelectionId();
      if (parkId === 0) {
        return;
      }
      const cost = PKS.rscListToMap(PKS.getParkData(parkId).cost);
      if (payRsc) {
        cost[payRsc]++;
      }
      PKS.initPayPrompt(cost, (rscList = []) => {
        if (payRsc) {
          if (rscList.includes(payRsc)) {
            // Remove an instance of payRsc from rscList
            rscList.splice(rscList.indexOf(payRsc), 1);
          } else {
            // Remove a wild resource from rscList
            rscList.splice(rscList.indexOf(PKS.RSC_WILD), 1);
          }
        }
        PKS.performAction('actionVisit', { actionId, parkId, rscList, payRsc });
      }, true);
    }, _('Visit selected Park'));
    if (payRsc) {
      PKS.addCancelButton();
    }
  },

  initReservePrompt: (actionId) => {
    PKS.setTitleBar(_('Choose a Park to reserve'));
    PKS.selectable('.pks-parkSlot .pks-card');
    PKS.selectable('#pks-parkDeck-parkBack999');
    PKS.addWarningMessage();
    PKS.addResponsiveButton(_('Reserve selected Park'),
        () => PKS.performAction('actionReserve', { actionId, parkId: PKS.getSelectionId() }),
        () => document.querySelector('.pks-selected'),
        'blue', `Select`, _('Select a Park'));
  },

  initPlaceCanteenPrompt: (actionId, buyId = PKS.board.thisTurn.canteenToPlace, rscList = []) => {
    PKS.lockIn();
    PKS.cleanUp();
    PKS.setTitleBar(_('Choose where to place ${canteen}').replace('${canteen}', `[CANTEEN${buyId}]`));
    PKS.player.canteens.forEach((c, slot) => c === 0 && PKS.selectable(`#pks-resources${PKS.playerId} .pks-canteen-slot${slot}`));
    PKS.addConfirmButton(() => PKS.performAction('actionBuy', { actionId, rscList, buyId, canteenIdx: PKS.getSelectionId() }));
    PKS.addCancelButton();
  },

  initCanteenPrompt: (actionId, rscList) => {
    PKS.setTitleBar(_('Choose a Canteen to gain'));
    PKS.addWarningMessage();
    PKS.addResponsiveButton(_('Take a face-down Canteen'), () => PKS.performAction('actionBuy', { actionId, rscList, buyId: 999, canteenIdx: -1 }),
        () => !document.querySelector('.pks-selected'), 'blue', `Top`,
        _('Unselect the Canteen first'));
    PKS.addResponsiveButton(_('Take selected Canteen'), () => PKS.initPlaceCanteenPrompt(actionId, PKS.getSelectionId(), rscList),
        () => document.querySelector('.pks-selected'),
        'blue', `Select`, _('Select a Canteen'));
    PKS.selectable('.pks-board .pks-icon-canteen');
  },

  initGearPrompt: (actionId) => {
    const gearIsFree = PKS.player.persistentEffects.includes(131);
    const cbSelected = () => {
      const buyId = PKS.getSelectionId();
      PKS.lockIn();
      if (gearIsFree) {
        PKS.performAction('actionBuy', { actionId, rscList: [], buyId });
        return;
      }
      PKS.initPayPrompt([0, 0, 0, PKS.getGearData(buyId).cost, 0, 0],
          (rscList) => PKS.performAction('actionBuy', { actionId, rscList, buyId }));
    };
    PKS.setTitleBar(_('Choose a Gear card to buy'));
    PKS.addWarningMessage();
    if (PKS.board.gearRemaining > 0) {
      PKS.selectable('#pks-gearDeck-gearBack999');
      if (!PKS.canBuyGear(999)) {
        document.querySelector('#pks-gearDeck-gearBack999').classList.add('pks-unusable');
      }
    }
    PKS.addResponsiveButton(_('Buy selected Gear'), cbSelected,
        () => document.querySelector('.pks-selected') && !document.querySelector('.pks-selected.pks-unusable'),
        'blue', `Camp`,
        () => document.querySelector('.pks-unusable') ? _('Insufficient resources') : _('Select a card'));
    PKS.board.gear.forEach((cardId) => {
      PKS.selectable(`.pks-gear${cardId}`);
      if (!PKS.canBuyGear(cardId)) {
        document.querySelectorAll(`.pks-gear${cardId}`).forEach((el) => el.classList.add('pks-unusable'));
      }
    });
  },

  initMovePrompt: () => {
    const chooseDest = (fromIdx, toIdx) => {
      const cbMove = () => PKS.performAction('actionMove', { fromIdx, toIdx });
      const cbCampSelect = () => {
        const useCampsiteIdx = PKS.getSelectionId();
        const { cost } = PKS.CAMPSITES[PKS.board.campsites[PKS.board.campsites.length - 1]][useCampsiteIdx] || {};
        PKS.lockIn();
        PKS.cleanUp();
        if (cost) {
          const payRsc = PKS.player.rsc[cost] > 0 ? cost : PKS.RSC_WILD;
          PKS.performAction('actionMove', { fromIdx, toIdx, useCampsiteIdx, payRsc });
          return;
        }
        PKS.performAction('actionMove', { fromIdx, toIdx, useCampsiteIdx });
      };
      const cbCamp = () => {
        PKS.lockIn();
        PKS.cleanUp();
        PKS.setTitleBar(_('Choose a Campsite'));
        PKS.board.campsiteSlots.forEach((occupied, i) => {
          if (!occupied) {
            const { cost } = PKS.CAMPSITES[PKS.board.campsites[PKS.board.campsites.length - 1]][i] || {};
            PKS.selectable(`.pks-camp-slot${i}`);
            if (cost && PKS.player.rsc[cost] < 1 && (cost > PKS.RSC_WILD || PKS.player.rsc[PKS.RSC_WILD] < 1)) {
              document.querySelectorAll(`.pks-camp-slot${i}`).forEach((el) => el.classList.add('pks-unusable'));
            }
          }
        });
        PKS.addResponsiveButton(_('Use selected Campsite'), cbCampSelect,
            () => document.querySelector('.pks-selected') && !document.querySelector('.pks-selected.pks-unusable'),
            'blue', `Camp`,
            () => document.querySelector('.pks-unusable') ? _('Insufficient resources') : _('Select a Campsite'));
        PKS.addCancelButton();
      };
      PKS.lockIn();
      PKS.cleanUp();
      if (!PKS.board.tiles[toIdx].tent) {
        cbMove();
        return;
      }
      PKS.setTitleBar(_('What will you do at this Trail Site?'));
      PKS.addButton(_('Visit Site (${icon})').replace('${icon}', `[SITE${PKS.board.tiles[toIdx].siteId}]`), cbMove, 'blue', `Site`);
      PKS.addButton('[TENT] ' + _('Go camping'), cbCamp, 'blue', `Camp`);
      PKS.addCancelButton();
    };

    const chooseHiker = (fromIdx) => {
      PKS.lockIn();
      PKS.cleanUp();
      PKS.setTitleBar(_('Where will you hike?'));
      const isLastHiker = PKS.board.tiles.every((t, i) => i >= 10 || t.hikers.every((p) => p === PKS.playerId));
      let validDestinations = PKS.board.tiles.map((t, i) => i).filter(
          (i) => i >= 10 || i > fromIdx && (PKS.player.campfire || PKS.board.tiles[i].hikers.length === 0));
      if (isLastHiker) {
        validDestinations = [10, 11, 12];
        PKS.addWarningMessage(_('The season is ending; you must proceed to Trail\'s End.'));
      }
      validDestinations.forEach((toIdx) => PKS.selectable(`.pks-site${toIdx}`));
      PKS.addSelectCallback((targetEl, selected) => {
        if (!selected) {
          return;
        }
        chooseDest(fromIdx, PKS.getSelectionId());
      });
    };

    const hikerLocs = PKS.board.tiles.map((tile, i) => i).filter((i) =>
        PKS.board.tiles[i].hikers.includes(PKS.playerId) && PKS.board.tiles[i].siteId < 10);
    if (hikerLocs.length === 1) {
      chooseHiker(hikerLocs[0]);
      return;
    }
    PKS.setTitleBar(_('${you} must choose a Hiker to move'));
    hikerLocs.forEach((toIdx) => PKS.selectable(`.pks-site${toIdx}`));
    PKS.addSelectCallback((targetEl, selected) => {
      if (!selected) {
        return;
      }
      chooseHiker(PKS.getSelectionId());
      PKS.addCancelButton();
    });
  },

  initFillCanteenPrompt: () => {
    PKS.setTitleBar(_('Choose a Canteen row to fill'));
    PKS.player.canteens.forEach((canteenId, canteenIdx) => {
      if (!canteenId || PKS.player.canteenWater[Math.floor(canteenIdx / 2)]) {
        return;
      }
      PKS.selectable(`#pks-resources${PKS.playerId} .pks-canteen-row${canteenIdx - (canteenIdx % 2)}`);
    });
    PKS.addConfirmButton(() => PKS.performAction('actionFillCanteen', { canteenIdx: PKS.getSelectionId() }));
    PKS.addCancelButton();
  },

  initPassionPrompt: () => {
    PKS.setTitleBar(
        _('${card}: ${effect}').replace('${card}', PKS.getPassionTitle(PKS.player.passion)).replace('${effect}', _('Choose a benefit')));
    PKS.addButton(
        _('${card}: ${effect}').replace('${card}', _('Gear Effect')).replace('${effect}', PKS.getPassionGearEffect(PKS.player.passion)),
        () => PKS.performAction('actionPassion', { immBonus: 1 }),
        'blue',
        'Gear'
    );
    PKS.addButton(
        _('${card}: ${effect}').replace('${card}', _('End Game Bonus')).replace('${effect}', PKS.getPassionEndGameBonus(PKS.player.passion)),
        () => PKS.performAction('actionPassion', { immBonus: 0 }),
        'blue',
        'Bonus'
    );
  },

  isPayOK: (cost, paidResources) => {
    const delta = cost.map((qty, rscType) => -qty + (paidResources[rscType] || 0));
    delta.forEach((d, rscType) => {
      while (rscType > 0 && rscType < PKS.RSC_WILD && delta[rscType] < 0 && delta[PKS.RSC_WILD] > 0) {
        delta[rscType]++;
        delta[PKS.RSC_WILD]--;
      }
    });
    const underpaid = [1, 2, 3, 4, 5].some((n) => delta[n] < 0)
        || PKS.arraySum(delta.map((n) => Math.max(0, n))) + delta[0] < 0;
    const overpaid = PKS.arraySum(delta.slice(1, 6).map((n) => Math.max(0, n))) + delta[0] > 0;
    if (underpaid && overpaid) {
      return false;
    } else if (underpaid) {
      return -1;
    } else if (overpaid) {
      return 1;
    }
    return 0;
  },

  initPayPrompt: (cost, callback, allowDiscount = false, prompt = '', buttonLabels = ['', ''], ignoreRsc = 0, disableWild = 0) => {
    PKS.lockIn();
    PKS.cleanUp();
    if (typeof cost === 'number') {
      PKS.initPayPrompt([cost, 0, 0, 0, 0, 0], callback, allowDiscount, prompt, buttonLabels, ignoreRsc);
      return;
    }
    const playerRsc = ignoreRsc ? [0, cost[0], cost[0], cost[0], cost[0], cost[0]] : PKS.player.rsc;
    playerRsc[0] = 0;
    if (allowDiscount) {
      cost = cost.map((qty, rscType) => Math.max(0, qty - PKS.getResourceDiscount(rscType)));
    }
    const payResources = [0, 1, 2, 3, 4, 5].map((rscId) => Math.min(cost[rscId], playerRsc[rscId]));
    const allRelevantResources = [0, 1, 2, 3, 4, 5].map((rscId) => (rscId === PKS.RSC_WILD || cost[rscId] + cost[0] > 0) ? playerRsc[rscId] : 0);
    if (PKS.isPayOK(cost, allRelevantResources) === 0) {
      callback(PKS.rscMapToList(allRelevantResources));
      return;
    } else if (PKS.isPayOK(cost, payResources) === 0 && payResources[PKS.RSC_WILD] >= playerRsc[PKS.RSC_WILD]) {
      callback(PKS.rscMapToList(payResources));
      return;
    }
    PKS.setTitleBar(prompt || _('Choose how to pay ${cost}').replace('${cost}', PKS.getResourceStr(cost)));
    const emptyLabel = buttonLabels[0] || _('Pay');
    const buttonEl = PKS.addResponsiveButton(emptyLabel,
        () => {
          callback(PKS.rscMapToList(payResources));
        },
        () => PKS.isPayOK(cost, payResources) === 0,
        'blue',
        'Pay'
        // () => {
        //   switch (PKS.isPayOK(cost, payResources)) {
        //     case false: return _('Your payment is invalid.');
        //     case -1: return _('Your payment is insufficient.');
        //     case 1: return _('You have overpaid.');
        //   }
        // }
    );
    PKS.addCancelButton();
    const payPaneEl = PKS.createEl(['whiteblock', 'pks-payPane', 'pks-cleanMe'], 'pks-payPane', 'pks', 1);
    const updatePayButtons = () => {
      PKS.updateResponsiveButtons();
      buttonEl.innerHTML = PKS.translate(PKS.arraySum(payResources)
          ? (buttonLabels[1] || _('Pay ${cost}')).replace('${cost}', PKS.getResourceStr(payResources))
          : emptyLabel
      );
      payResources.forEach((qty, rscType) => {
        if (rscType === 0 || disableWild && rscType === PKS.RSC_WILD) {
          return;
        }
        const increasedPay = [...payResources];
        increasedPay[rscType]++;
        const canIncreasePay = PKS.isPayOK(cost, increasedPay);
        const rowEl = PKS.createEl(['pks-payRow'], `pks-payRow${rscType}`, payPaneEl);
        const zeroEl = PKS.createEl(['pks-payButton', 'pks-payMinus'], `pks-payZero${rscType}`, rowEl);
        zeroEl.innerText = '≪';
        zeroEl.classList.toggle('pks-payButton-disabled', payResources[rscType] <= 0);
        zeroEl.onclick = () => {
          if (payResources[rscType] > 0) {
            payResources[rscType] = 0;
            updatePayButtons();
          }
        };
        const minusEl = PKS.createEl(['pks-payButton', 'pks-payMinus'], `pks-payMinus${rscType}`, rowEl);
        minusEl.innerText = '-';
        minusEl.classList.toggle('pks-payButton-disabled', payResources[rscType] <= 0);
        minusEl.onclick = () => {
          if (payResources[rscType] > 0) {
            payResources[rscType]--;
            updatePayButtons();
          }
        };
        PKS.createEl(['pks-payIcon'], `pks-payIcon${rscType}`, rowEl).innerHTML = PKS.translate(
            `<div class="pks-icon pks-icon-rsc pks-icon-rsc${rscType}"></div>`
            + `<div class="pks-resource-qty">${qty}</div><div class="pks-resource-max">/${playerRsc[rscType]}</div>`);
        const plusEl = PKS.createEl(['pks-payButton', 'pks-payPlus'], `pks-payPlus${rscType}`, rowEl);
        plusEl.innerText = '+';
        plusEl.classList.toggle('pks-payButton-disabled', payResources[rscType] >= playerRsc[rscType]
            || canIncreasePay === false || canIncreasePay > 0);
        plusEl.onclick = () => {
          if (canIncreasePay === false || canIncreasePay > 0 || payResources[rscType] >= playerRsc[rscType]) {
            // PKS.error(_('You cannot pay any more ${rsc}.').replace('${rsc}', `[RSC${rscType}]`));
            return;
          }
          payResources[rscType]++;
          updatePayButtons();
        };
        const maxEl = PKS.createEl(['pks-payButton', 'pks-payPlus'], `pks-payMax${rscType}`, rowEl);
        maxEl.innerText = '≫';
        maxEl.classList.toggle('pks-payButton-disabled', payResources[rscType] >= playerRsc[rscType]
            || canIncreasePay === false || canIncreasePay > 0);
        maxEl.onclick = () => {
          if (canIncreasePay === false || canIncreasePay > 0 || payResources[rscType] >= playerRsc[rscType]) {
            // PKS.error(_('You cannot pay any more ${rsc}.').replace('${rsc}', `[RSC${rscType}]`));
            return;
          }
          let payStatus = PKS.isPayOK(cost, payResources);
          while (payStatus !== false && payStatus <= 0 && payResources[rscType] < playerRsc[rscType]) {
            payResources[rscType] += 2;
            payStatus = PKS.isPayOK(cost, payResources);
            payResources[rscType]--;
          }
          updatePayButtons();
        };
      });
    };
    PKS.addSelectCallback(updatePayButtons);
    updatePayButtons();
  },

  getResourceStr: (rsc) => {
    if (typeof rsc === 'number') {
      return `[ANY${rsc}]`;
    }
    return rsc.map((qty, rscId) => rscId > 0 ? `[RSC${rscId}x${qty}]` : (qty > 0 ? `[ANY${qty}]` : '')).join('');
  },

  getResourceDiscount: (rscType, playerId = PKS.playerId) =>
      PKS.players[playerId].persistentEffects.filter((id) => id === 150 + rscType).length,

  getResourceLimit: (playerId = PKS.playerId) => {
    if (PKS.board.volunteers.includes(4)) {
      return 12 - PKS.players[playerId].gear.length;
    }
    return 12;
  },

  canBuyGear: (cardId) => {
    const gearIsFree = PKS.player.persistentEffects.includes(131);
    if (cardId === 999) {
      if (gearIsFree) {
        return PKS.board.gearRemaining > 0;
      }
      return [0, 1].includes(PKS.isPayOK([0, 0, 0, 2, 0, 0], PKS.player.rsc)) && PKS.board.gearRemaining > 0;
    }
    if (gearIsFree) {
      return true;
    }
    const { cost } = PKS.getGearData(cardId);
    return [0, 1].includes(PKS.isPayOK([0, 0, 0, cost, 0, 0], PKS.player.rsc));
  },

  canVisitPark: (cardId, ignoreVolunteers = [], payRsc = 0) => {
    if (cardId === 0) {
      return false;
    }
    if (PKS.board.volunteers.includes(3) && !ignoreVolunteers.includes(3) && !PKS.player.reserved.includes(cardId)) {
      return false;
    }
    const { cost: rscList } = PKS.getParkData(cardId);
    const cost = PKS.rscListToMap(rscList, true);
    if (payRsc) {
      cost[payRsc]++;
    }
    if (PKS.board.volunteers.includes(9) && !ignoreVolunteers.includes(9)) {
      return [0, 1].includes(PKS.isPayOK(cost,
          [0, PKS.player.rsc[1] + 1, PKS.player.rsc[2], PKS.player.rsc[3], PKS.player.rsc[4], PKS.player.rsc[5]]))
          || [0, 1].includes(PKS.isPayOK(cost,
              [0, PKS.player.rsc[1], PKS.player.rsc[2] + 1, PKS.player.rsc[3], PKS.player.rsc[4], PKS.player.rsc[5]]));
    }
    return [0, 1].includes(PKS.isPayOK(cost, PKS.player.rsc));
  },

  rscListToMap: (rscList, applyDiscounts = false) => {
    const cost = [0, 0, 0, 0, 0, 0];
    rscList.forEach((rscType) => {
      if (rscType === PKS.RSC_ANY) {
        cost[0]++;
      } else {
        cost[rscType]++;
      }
    });
    [1, 2, 3, 4, 5].forEach((r) => applyDiscounts && (cost[r] = Math.max(0, cost[r] - PKS.getResourceDiscount(r))));
    return cost;
  },

  getVisitError: () => {
    const blockedBy3 = PKS.board.parks.some((p) => PKS.canVisitPark(p, [3])) && !PKS.board.parks.some((p) => PKS.canVisitPark(p));
    const blockedBy9 = PKS.board.parks.concat(PKS.player.reserved).some((p) => PKS.canVisitPark(p, [9]));
    if (blockedBy3) {
      return _('You are under the effects of Sustainable Transportation and must Visit Parks from your Reserve');
    }
    if (blockedBy9) {
      _('You are under the effects of Environmental Studies and must pay an additional [RSC2]/[RSC1]');
    }
    return _('Insufficient resources');
  },

  rscMapToList: (rscMap) => {
    const rscList = [];
    Object.entries(rscMap).forEach(([rscType, qty]) => {
      while (rscList.filter((n) => n === +rscType).length < qty) {
        rscList.push(+rscType);
      }
    });
    return rscList;
  },

  addWarningMessage: (text) => PKS.addSubtitleMessage(
      `<b>${_('Heads up!')}</b> ` + (text || _('This action will reveal new information, so you won\'t be able to undo it.'))),
});
