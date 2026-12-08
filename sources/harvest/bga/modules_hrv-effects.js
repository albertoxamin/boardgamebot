/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Harvest implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * hrv-effects.js
 *
 * Action effects
 */

HRV = Object.assign(HRV, {

  getTooltipCardTitle: (bldgId, logId) => {
    const id = `hrv-card${bldgId}-log${logId}`;
    const html = `<b id="${id}" class="hrv-cardTitle">${_(HRV.BUILDING[bldgId % 100].name)}</b>`;
    setTimeout(() => HRV.setBldgTooltip(bldgId, id), 100);
    return html;
  },

  setBldgTooltip: (bldgId, el) => {
    const bldgData = HRV.BUILDING[bldgId % 100];
    const baseTooltip = HRV.actionsToText(bldgData.effects);
    let addedTooltip = '';
    const endGame = `<b>${_('End game:')}</b> `;
    switch (bldgId % 100) {
      case 2:
        addedTooltip = endGame + _('Score 2 Points for each Forest Tile left in your Fields.');
        break;
      case 4:
        addedTooltip = endGame + _('Score 2 Points for each of your "end game action" buildings.');
        break;
      case 5:
        addedTooltip = endGame + _('Score 2 Points for each unique Crop type still planted in your Fields.');
        break;
      case 8:
        addedTooltip = endGame + _('This building is worth 5 Points instead of 2.');
        break;
      case 9:
        addedTooltip = endGame + _('Score 2 Points for each unique Seed type in your supply.');
        break;
      case 14:
        addedTooltip = endGame + _('Score 1 Point for each of your leftover Fertilizer.');
        break;
      case 24:
        addedTooltip = endGame + HRV.actionsToText([61]);
        break;
      case 28:
        addedTooltip = endGame + _('Score 3 Points for each unique crop type orthogonally adjacent to this Building.');
        break;
      case 29:
        addedTooltip = endGame + _('Score 1 Point for every 2 Coins in your supply.');
        break;
      case 30:
        addedTooltip = endGame + _('Score 4 Points if your Bucket is full of Water. (It does not need to be fully upgraded.)');
        break;
    }
    HRV.setTooltip(el, _(bldgData.name), (baseTooltip ? `<p>${baseTooltip}</p>` : '') + (addedTooltip ? `<p>${addedTooltip}</p>` : ''));
  },

  getSunriseEl: (tileId, id, parentEl) => {
    const tileEl = HRV.createEl(['hrv-sunrise', `hrv-sunrise${tileId}`], id, parentEl);
    HRV.setTooltip(tileEl,
        _('Sunrise Tile'),
        `<p>${_('Your Sunrise Tile determines player order and provides a bonus action. The smaller the tile number, the higher your turn order.')}</p>`
        + `<p><div class="hrv-sunrise hrv-sunrise${tileId}"></div></p><p>${HRV.actionsToText(HRV.SUNRISE[tileId])}</p>`
    );
    return tileEl;
  },

  // Returns an array of [label, id, ?costOrCb, ?workshopAction]
  actionToButtons: (action) => ({
    50: [[_('Gain a Seed'), 'Gain']],
    51: [[_('Upgrade a Seed'), 'Upgrade']],
    52: [[_('Construct a Building (free)'), 'Build']],
    53: [[_('Construct a Building'), 'Build']],
    54: [[_('Clear Land and roll the Forest Die'), 'Clear']],
    55: [[_('Clear Land'), 'Clear']],
    56: [[_('Reactivate a Building'), 'Bldg']],
    57: [[_('Reactivate an action space'), 'Space']],
    58: [[_('Take a 2-action space'), 'Space2']],
    59: [[_('Tend a Crop (free)'), 'Tend']],
    60: [[_('Plant a Seed (free)'), 'Plant']],
    61: [
        [_('Plant Seeds'), 'Plant'],
        [_('Tend Crops'), 'Tend'],
        [_('Harvest Crops'), 'Harvest'],
    ],
    62: [[_('Fill Bucket'), 'Gain62']],
    80: [
      [_('Gain ${resource}').replace('${resource}', '[FERT]'), 'Gain10'],
      [_('${cost}: ${effect}').replace('${cost}', '[COIN1]').replace('${effect}', _('Fill Bucket')), 'Gain62', 1],
      [_('Gain ${resource}').replace('${resource}', '[SEED1]'), 'Gain1'],
      [_('${cost}: ${effect}').replace('${cost}', '[COIN1]').replace('${effect}', _('Gain ${resource}').replace('${resource}', '[SEED2]')), 'Gain2', 1],
      [_('${cost}: ${effect}').replace('${cost}', '[COIN2]').replace('${effect}', _('Gain ${resource}').replace('${resource}', '[SEED3]')), 'Gain3', 2],
      [_('${cost}: ${effect}').replace('${cost}', '[COIN3]').replace('${effect}', _('Gain ${resource}').replace('${resource}', '[SEED4]')), 'Gain4', 3],
    ],
    81: [
      [_('${cost}: ${effect}').replace('${cost}', '[COIN1]').replace('${effect}', _('Upgrade Bucket')), 'Bucket', 1, 21],
      [_('${cost}: ${effect}').replace('${cost}', '[COIN2]').replace('${effect}', _('Clear Land and roll the Forest Die')), 'Clear', 2, 54],
      [_('Construct a Building'), 'Build', 0, 53],
    ],
    82: [
        [_('Trade ${resource}').replace('${resource}', '[SEED]'), 'Trade', () => HRV.arraySum(HRV.player.seeds)],
        [_('Trade ${resource}').replace('${resource}', '[FERT][FERT]'), 'Trade10', () => HRV.player.fert >= 2],
        [_('Trade ${resource}').replace('${resource}', '[WATER][WATER][WATER]'), 'Trade11', () => HRV.player.water >= 3],
    ],
    100: [
      [_('Gain ${resource}').replace('${resource}', '[FERT]'), 'ChooseOne0'],
      [_('Gain ${resource}').replace('${resource}', '[WATER]'), 'ChooseOne1'],
    ],
    101: [
      [_('Gain ${resource}').replace('${resource}', '[COIN]'), 'ChooseOne1'],
      [_('Construct a Building'), 'Build'],
    ],
    102: [
      [_('Gain ${resource}').replace('${resource}', '[FERT][FERT]'), 'ChooseOne1'],
      [_('${cost}: ${effect}').replace('${cost}', '[COIN1]').replace('${effect}', _('Fill Bucket')), 'ChooseOne0', 1],
    ],
    103: [
      [_('Gain ${resource}').replace('${resource}', '[COIN]'), 'ChooseOne0'],
      [_('Repeat Sunrise action'), 'ChooseOne1'],
    ],
    104: [
      [_('Clear Land'), 'Clear'],
      [_('Upgrade Bucket'), 'Bucket'],
      [_('Construct a Building'), 'Build'],
    ],
  })[action] || [],

  actionsToText: (actions, join = ' ') => actions.filter((a, i) => actions.indexOf(a) === i).map((action) => {
    switch (action) {
      case 1:
      case 2:
      case 4: return _('Gain a ${crop} Seed.').replace('${crop}', HRV.getCropName(action));
      case 3: return _('Gain a Blueberry Bush.');
      case 10: return _('Gain ${n} Fertilizer.').replace('${n}', actions.filter((a) => a === action).length);
      case 11: return _('Gain ${n} Water.').replace('${n}', actions.filter((a) => a === action).length);
      case 12: return _('Fill your Water to its maximum.');
      case 13: return _('Gain ${n} Coin(s).').replace('${n}', actions.filter((a) => a === action).length);
      case 20: return _('Roll the Forest Die.');
      case 21: return _('Increase the value of your Bucket by 1, expanding the maximum water you can hold.');
      case 22: return _('Pay Coins equal to the round number.');
      case 50: return _('Gain any Seed or a Blueberry Bush.');
      case 51: return _('Upgrade a Seed in your supply to the next Seed type: [SEED1] [SEED2] [SEED3] [SEED4].');
      case 52: return _('Construct a Building from the Workshop without paying its [COIN] cost.');
      case 53: return _('Construct a Building from the Workshop.');
      case 54: return _('Clear a Forest Tile from your farm, then roll the Forest Die.');
      case 55: return _('Clear a Forest Tile from your farm (without rolling the Forest Die).');
      case 56: return _('Perform the instant action of one of your Buildings.');
      case 57: return _('Reactivate a space containing one of your [WORKER].');
      case 58: return _('Perform the action of a 2-action space, regardless of whether it is Open or Closed.');
      case 59: return _('Tend any planted Crop once without paying its [WATER] cost.');
      case 60: return _('Plant any Seed or Bush without paying the [FERT] cost.');
      case 61: return _('Perform ${n} Field Action(s): plant, tend, or harvest.').replace('${n}', actions.filter((a) => a === action).length);
      case 62: return _('Fill your Water to its maximum.');
      case 80: return _('Perform ${n} General Store action(s): gain [FERT], spend [COIN1] to fill your Water, or purchase Seeds.')
          .replace('${n}', actions.filter((a) => a === action).length);
      case 81:
        // eslint-disable-next-line max-len
        return _('Perform up to ${n} of the following actions: spend [COIN1] to upgrade your Bucket, spend [COIN2] to clear a Forest and roll the Forest Die, or purchase and construct a Building. You may not repeat an action.').replace('${n}', actions.filter((a) => a === action).length);
      case 82:
        // eslint-disable-next-line max-len
        return _('Perform ${n} Trading Post actions: Pay [SEED]/[FERT2]/[WATER3], then perform a Field Action (plant, tend, or harvest), clear a Forest without rolling the Forest Die, or upgrade a Seed and gain a Coin.').replace('${n}', actions.filter((a) => a === action).length);
      case 100: return _('Gain 1 Fertilizer or 1 Water.');
      case 101: return _('Gain 1 Coin or purchase and construct a Building.');
      case 102: return _('Gain 2 Fertilizer or pay 1 Coin to fill your Water to its maximum.');
      case 103: return _('Gain 1 Coin or repeat your Sunrise Tile action.');
      case 104: return _('Clear a Forest without rolling the Forest Die, upgrade your Bucket, or purchase and construct a Building.');
    }
  }).join(join),

});
