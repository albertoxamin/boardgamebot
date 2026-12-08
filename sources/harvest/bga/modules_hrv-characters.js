/* eslint-disable max-len */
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
  CHAR_MICK: 1,
  CHAR_FLOYD: 2,
  CHAR_LELAND: 3,
  CHAR_REMI: 4,
  CHAR_ROSE: 5,
  CHAR_RIVER: 6,
  CHAR_JAIME: 7,
  CHAR_PENNY: 8,

  getCharacterName: (charId, withThumbnail = false) => (withThumbnail
      ? `<div class="hrv-character hrv-thumbnail hrv-character${charId}"></div> ` : '') + ({
    [HRV.CHAR_PENNY]: _('Penny the Pig'),
    [HRV.CHAR_JAIME]: _('Jaime the Bunny'),
    [HRV.CHAR_RIVER]: _('River the Fox'),
    [HRV.CHAR_ROSE]: _('Rose the Woodpecker'),
    [HRV.CHAR_REMI]: _('Remi the Deer'),
    [HRV.CHAR_LELAND]: _('Leland the Frog'),
    [HRV.CHAR_FLOYD]: _('Floyd the Beaver'),
    [HRV.CHAR_MICK]: _('Mick the Badger'),
  })[charId] || '',

  getCharacterQuote: (charId) => ({
    [HRV.CHAR_PENNY]: _('"The most beautiful things can spring up from all our yuck."'),
    [HRV.CHAR_JAIME]: _('"You don\'t have to choose between quality or quantity if you\'re fast enough."'),
    [HRV.CHAR_RIVER]: _('"Money doesn\'t grow on trees, but it does from well-tended soil."'),
    [HRV.CHAR_ROSE]: _('"The best way to fix something is to build it so it doesn\'t break."'),
    [HRV.CHAR_REMI]: _('"Look a little harder and you\'ll find you have everything you need around you."'),
    [HRV.CHAR_LELAND]: _('"The most important nutrient a plant needs is love. The second is water."'),
    [HRV.CHAR_FLOYD]: _('"Never underestimate a good piece of wood."'),
    [HRV.CHAR_MICK]: _('"Give me good workers and I\'ll give you good crops."'),
  })[charId] || '',

  getCharacterAbilityName: (charId) => ({
    [HRV.CHAR_PENNY]: _('Curious Cultivator'),
    [HRV.CHAR_JAIME]: _('Hasty Herald'),
    [HRV.CHAR_RIVER]: _('Mischievous Merchant'),
    [HRV.CHAR_ROSE]: _('Humble Handybird'),
    [HRV.CHAR_REMI]: _('Gregarious Gatherer'),
    [HRV.CHAR_LELAND]: _('Water Wrangler'),
    [HRV.CHAR_FLOYD]: _('Ace Architect'),
    [HRV.CHAR_MICK]: _('Savvy Supervisor'),
  })[charId] || '',

  getCharacterAbilityText: (charId) => ({
    [HRV.CHAR_PENNY]: _('All Crops require 1 fewer Fertilizer for you to plant than listed (minimum of 0).'),
    [HRV.CHAR_JAIME]: _('During each sunrise phase, gain 1 fewer Coin than listed on your chosen Sunrise Tile. After all Wheelbarrows have been placed in the action phase, but before the sunset phase begins, you may move 1 of your placed Wheelbarrows to another Open action space and take that action as normal. (In this adaptation, you instead gain an extra Wheelbarrow.)'),
    [HRV.CHAR_RIVER]: _('When paying a Coin cost, you may spend Fertilizer, Water, and/or Coins in any combination.'),
    [HRV.CHAR_ROSE]: _('During each sunrise phase, you may choose to do one of the following in addition to your other Sunrise abilities: Clear Land (without rolling the Forest Die), Upgrade your Bucket one space, or Build a Building (paying building costs as usual).'),
    [HRV.CHAR_REMI]: _('During each sunrise phase, choose to gain the non-Coin benefit shown on your chosen Sunrise Tile a second time or gain 1 more Coin than is listed on your chosen Sunrise Tile.'),
    [HRV.CHAR_LELAND]: _('At the start of the game, your Bucket begins on the 6 space of the water track instead of the 3 space.'),
    [HRV.CHAR_FLOYD]: _('Any time you build a Building, you do not pay the Coin cost required for constructing that Building.'),
    [HRV.CHAR_MICK]: _('Any time you take 1 or more Field Actions during the action phase, take an extra Field Action of any type. This may only happen once per turn.'),
  })[charId] || '',

  setCharacterTooltip: (charId, el) => HRV.setTooltip(el,
      HRV.getCharacterName(charId, true),
      `<p><b>${HRV.getCharacterAbilityName(charId)}:</b> ${HRV.getCharacterAbilityText(charId)}</p>`
      + `<p><i>${HRV.getCharacterQuote(charId)}</i></p>`),

  getCharEl: (charId, id, parentEl) => {
    const tileEl = HRV.createEl(['hrv-character', `hrv-character${charId}`], id, parentEl);
    HRV.setCharacterTooltip(charId, tileEl);
    return tileEl;
  }

});
