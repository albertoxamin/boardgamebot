/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Parks implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * pks-effects.js
 */

PKS = Object.assign(PKS, {
  getMostEffectDescription: (effect) => {
    switch (effect) {
      case 503: return _('Gear cards owned');
      case 505:
        return _('visited Parks with an instant effect');
      case 531:
      case 532:
      case 533:
      case 534:
        return _('visited Parks with ${rsc} in their cost').replace('${rsc}', `[RSC${effect - 530}]`);
    }
    return PKS.getEffectDescription(effect);
  },

  getEffectDescription: (effects, join = '. ') => {
    if (!Array.isArray(effects)) {
      effects = [effects];
    }
    const uniqueEffects = effects.filter((effect, index) => effects.indexOf(effect) === index);
    return uniqueEffects.map((effect) => {
      const qty = effects.filter((e) => e === effect).length;
      const effectRsc = effect % 10;
      switch (effect - effectRsc) {
        case 0:
        case 510:
          return `[RSC${effectRsc}x${qty}]`;
        case 100: return _('Gain ${rsc}').replace('${rsc}', `[RSC${effectRsc}x${qty}]`);
        case 150: return _('Parks cost ${n} less ${rsc} to visit').replace('${n}', qty).replace('${rsc}', `[RSC${effectRsc}]`);
        case 250: return `[RSC${effectRsc}] [ARROW] [RSC5]`;
        case 520: return _('${rsc} in the combined cost of your visited Parks').replace('${rsc}', `[RSC${effectRsc}x${qty}]`);
        case 530: return _('${n} visited Parks with ${rsc} in their cost').replace('${n}', qty).replace('${rsc}', `[RSC${effectRsc}]`);
      }
      switch (effect) {
        case 201: return _('Move');
        case 202: return _('Buy Gear');
        case 203: return _('Gain a Canteen');
        case 211: return _('Pay ${x} [ARROW] Gain ${y}').replace('${x}', '[ANY1]').replace('${y}', '[RSC5]');
        case 212: return _('Pay ${x} [ARROW] Gain ${y}').replace('${x}', '[ANY1]').replace('${y}', '[RSC6]');
        case 214: return _('Pay ${x} [ARROW] Gain ${y}').replace('${x}', '[ANY2]').replace('${y}', '[RSC5x2]');
        case 215: return _('Gain a Canteen OR Pay ${x} [ARROW] Gain ${y}').replace('${x}', '[ANY1]').replace('${y}', '[RSC6]');
        case 220: return _('Visit a Park');
        case 221: return _('Visit or Reserve a Park');
        case 222: return _('Reserve a Park');
        case 230: return _('Choose Passion bonus');
        case 240: return _('Gain ${rsc}').replace('${rsc}', `[RSC1]/[RSC2]`);
        case 241: return _('Gain ${rsc}').replace('${rsc}', `[RSC3]/[RSC4]`);
        case 242: return _('Gain ${rsc}').replace('${rsc}', `[ANY2]`);
        case 110: return _('Roll ${die}').replace('${die}', PKS.repeatStr('[DIE]', qty));
        case 111: return _('Take the Shutterbug Badge');
        case 112: return _('Take the First Hiker token');
        case 113: return _('Refresh your Campfire');
        case 114: return _('Take the top card of the Gear deck');
        case 131: return _('Gear is free');
        case 132: return _('When you pay [RSC5] for a Photo, gain an extra Photo');
        case 134: return _('When you visit a Park with an instant effect, roll [DIE]');
        case 135: return _('When you fill a Canteen, roll [DIE]');
        case 501: return _('Gear cards with a combined cost of ${rsc}').replace('${rsc}', PKS.repeatStr('[RSC3]', qty));
        case 502: return _('${qty} Canteens').replace('${qty}', qty);
        case 503: return _('${qty} Gear cards owned').replace('${qty}', qty);
        case 504: return PKS.repeatStr('[RSC6]', qty);
        case 505: return _('${n} visited Parks with instant effects').replace('${n}', qty);
        case 600: return _('Spend [RSC5] to take a Photo');
      }
    }).filter(Boolean).map(PKS.translate).join(join);
  },

  getEffectWhen: (effect) => {
    switch (effect) {
      case 110: return _('when you roll the die');
      case 211: return _('when you pay for [RSC5]');
      case 212: return _('when you pay for [RSC6]');
      case 222: return _('when you reserve a Park');
    }
    return '';
  },

  setCanteenTooltip: (el, canteenId) => {
    PKS.setTooltip(el, `[CANTEEN${canteenId}] ${_('Canteen')}`,
        `<b>${_('When filled:')}</b> ${PKS.getEffectDescription(PKS.CANTEENS[canteenId])}.`);
  },
});
