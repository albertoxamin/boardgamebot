/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Parks implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * pks-cards.js
 *
 * Card rendering
 */

PKS = Object.assign(PKS, {
  /**
   * @param {number} cardId
   * @param {string|null} id
   * @param {string|HTMLElement|null} parentEl
   * @param {function} cb
   */
  getParkCardEl: (cardId, id = null, parentEl = null, cb = null) => {
    const cardEl = PKS.createEl(['pks-card', `pks-card${cardId}`], id || `pks-card${cardId}`, id ? undefined : 'pks-parkDeck');
    cardEl.classList.remove('pks-removeMe', 'pks-slideMe');
    cardEl.setAttribute('data-cardId', `${cardId}`);
    PKS.createEl(['pks-reserved-label'], '-reserved', cardEl).innerText = _('Reserved');
    PKS.setTooltip(cardEl, `<h3>${PKS.getParkTitle(cardId)}</h3>`, PKS.getParkTooltip(cardId));
    return PKS.adjustCard(cardEl, id, parentEl, cb);
  },

  getGearCardEl: (cardId, id = null, parentEl = null, cb = null) => {
    const cardEl = PKS.createEl(['pks-gear', `pks-gear${cardId}`], id || `pks-gear${cardId}`, id ? undefined : 'pks-gearDeck');
    cardEl.classList.remove('pks-removeMe', 'pks-slideMe');
    cardEl.setAttribute('data-gearId', `${cardId}`);
    PKS.setTooltip(cardEl, `<h3>${PKS.getGearTitle(cardId)}</h3>`, PKS.getGearTooltip(cardId));
    return PKS.adjustCard(cardEl, id, parentEl, cb);
  },

  getPassionCardEl: (rawCardId, id = null, parentEl = null, effects = []) => {
    const cardId = Math.abs(rawCardId);
    const cardEl = PKS.createEl(['pks-passion', `pks-passion${cardId}`], id || `pks-passion${cardId}`, id ? undefined : 'pks-offscreen');
    cardEl.classList.remove('pks-removeMe', 'pks-slideMe');
    cardEl.classList.toggle('pks-fulfilled', rawCardId < 0);
    cardEl.classList.toggle('pks-endGameBonus', effects.includes(160));
    cardEl.setAttribute('data-passionId', `${cardId}`);
    PKS.setTooltip(cardEl, `<h3>${PKS.getPassionTitle(cardId)}</h3>`, PKS.getPassionTooltip(cardId));
    return PKS.adjustCard(cardEl, id, parentEl);
  },

  adjustCard: (cardEl, id, parentEl, cb) => {
    if (typeof parentEl === 'string') {
      parentEl = document.getElementById(parentEl);
    }
    if (parentEl && cardEl.parentElement !== parentEl) {
      if (id && parentEl.appendChild) {
        cb ? cb(cardEl) : parentEl.appendChild(cardEl);
      } else {
        PKS.slideElementOver(cardEl, parentEl, 10, 600, 0, cb);
      }
    } else {
      cb && cb(cardEl);
    }
    return cardEl;
  },

  getParkData: (cardId) => {
    return PKS.PARKS[cardId] || { name: '???', vp: 0, cost: [] };
  },

  getGearData: (cardId) => {
    return PKS.GEAR[cardId] || { name: '???', cost: 2, enableAction: [] };
  },

  getPassionData: (cardId) => {
    return PKS.PASSIONS[Math.abs(cardId)] || { name: '???', req: 0, reqQty: 0, persistentEffects: [], vpPer: 0, vpBonus: 0 };
  },

  getVolunteerData: (cardId) => ({
    1: { name: _('Water Conservation'), text: _('If you gain any [RSC3] on your turn, lose 1 [RSC4] (if able)') },
    2: { name: _('Wildlife Conservation'), text: _('You can never have more than 1 [RSC5] in your Backpack') },
    3: { name: _('Sustainable Transportation'), text: _('You may only Visit Parks from your Reserve') },
    4: { name: _('Responsible Consumption'), text: _('Your Backpack holds 1 less [ANY] for each Gear you\'ve purchased') },
    5: { name: _('Environmental Studies'), text: _('You must have [BUG] to take [RSC6]') },
    6: { name: _('Climate Action'), text: _('[RSC3] is removed from the Weather Pattern; [RSC4] is placed as usual') },
    7: { name: _('Reduce Emissions'), text: _('[VP2] and [VP3] Parks are removed from the game') },
    8: { name: _('Leave No Trace'), text: _('Leave your [CAMPFIRE] unlit at the start of each Season') },
    9: { name: _('Carbon Offsetting'), text: _('You must spend [RSC2]/[RSC1] before Visiting every Park') },
  })[cardId] || { name: '???', text: '???' },

  getParkTitle: (cardId) => {
    const { name } = PKS.getParkData(cardId);
    return PKS.preferences[101] === 2 ? name : _(name);
  },

  getGearTitle: (cardId) => {
    const { name } = PKS.getGearData(cardId);
    return PKS.preferences[101] === 2 ? name : _(name);
  },

  getPassionTitle: (cardId) => {
    const { name } = PKS.getPassionData(cardId);
    return PKS.preferences[101] === 2 ? name : _(name);
  },

  getParkTooltip: (cardId) => {
    const cardData = PKS.getParkData(cardId);
    const cost = cardData.cost.map((rsc) => `[RSC${rsc}]`).join('');
    const effect = cardData.instant ? `<p>${PKS.getEffectDescription(cardData.instant)}</p>` : '';
    return `<h4>${_('Park')}</h4><p><b>${_('Cost')}:</b> ${cost}</p><p><b>${_('VP')}:</b> ${cardData.vp}</p>${effect}`
        + ((cardData.instant || []).includes(110)
            ? `<p class="pks-ps"><b>${_('Heads up!')}</b> ${_('You can\'t undo a roll of the die.')}</p>` : '');
  },

  getGearTooltip: (cardId) => {
    const cardData = PKS.getGearData(cardId);
    const cost = PKS.repeatStr('[RSC3]', cardData.cost);
    const effect = PKS.getEffectDescription(cardData.enableAction || [], ` ${_('and')} `);
    const effectAt = cardData.enableAt ? _('at ${site}').replace('${site}', `[SITE${cardData.enableAt}]`) : '';
    const effectWhen = PKS.getEffectWhen(cardData.enableWhen);
    return `<h4>${_('Gear')}</h4><p><b>${_('Cost')}:</b> ${cost}</p><p>${effect} ${effectAt}${effectWhen}.</p>`
        + `<p class="pks-ps">${_('Gear cards may activate at most once per turn.')}</p>`
        + (cardData.enableAction.includes(110)
            ? `<p class="pks-ps"><b>${_('Heads up!')}</b> ${_('You can\'t undo a roll of the die.')}</p>` : '');
  },

  getPassionGearEffect: (cardId) => {
    const { persistentEffects: [effect] } = PKS.getPassionData(cardId);
    switch (effect) {
      case 121:
      case 122:
      case 123:
      case 124:
        return _('When you gain ${rsc}, you may gain [RSC5] instead').replace('${rsc}', `[RSC${effect - 120}]`);
    }
    return PKS.getEffectDescription(effect);
  },

  getPassionEndGameBonus: (cardId) => {
    const cardData = PKS.getPassionData(cardId);
    const { vpBonus } = cardData;
    switch (vpBonus) {
      case 503:
        return _('${vp} per Gear card owned').replace('${vp}', `[VP1]`);
      case 505:
        return _('${vp} per visited Park with an instant effect').replace('${vp}', `[VP1]`);
      case 531:
      case 532:
      case 533:
      case 534:
        return _('${vp} per visited Park with ${rsc} in its cost').replace('${vp}', `[VP1]`).replace('${rsc}', `[RSC${vpBonus - 530}]`);
    }
    return _('${vp} per ${req}').replace('${vp}', `[VP1]`).replace('${req}',
        PKS.getEffectDescription(PKS.repeatArr(cardData.vpBonus, cardData.vpPer)));
  },

  getPassionTooltip: (cardId) => {
    const cardData = PKS.getPassionData(cardId);
    const require = PKS.getEffectDescription(PKS.repeatArr(cardData.req, cardData.reqQty));
    return `<h4>${_('Passion')}</h4><p><b>${_('Requirement')}:</b> ${require}.</p>`
        + `<p><b>${_('Gear Effect')}:</b> ${PKS.getPassionGearEffect(cardId)}.</p>`
        + ([134, 135].some((n) => cardData.persistentEffects.includes(n))
            ? `<p class="pks-ps"><b>${_('Heads up!')}</b> ${_('You can\'t undo a roll of the die.')}</p>` : '')
        + `<p><b>${_('End Game Bonus')}:</b> ${PKS.getPassionEndGameBonus(cardId)}.</p>`
        + `<p class="pks-ps">${_('You may choose the Gear Effect or End Game Bonus when you complete your Passion\'s requirement.')}</p>`;
  },

  getTeddyTooltip: (cardId) => {
    const { move = 1, trailEnd = 10 } = (PKS.AUTOMA_CARDS[cardId] || {});
    const endText = _('If the Hiker reaches Trail\'s End, place it at ${site}.').replace('${site}', `[SITE${trailEnd}]`);
    if (move === 1) {
      return `${_('Move Teddy\'s Hiker forward to the next available spot.')} ${endText}`;
    }
    return `${_('Move Teddy\'s Hiker forward exactly ${n} spaces, sharing the spot if necessary.').replace('${n}', move)} ${endText}`;
  },

  getTooltipParkTitle: (cardId, logId) => {
    const id = `pks-park${cardId}-log${logId}`;
    const html = `<b id="${id}" class="pks-cardTitle">${PKS.getParkTitle(cardId)}</b>`;
    setTimeout(() => {
      const cardEl = PKS.getParkCardEl(cardId, id + '-tooltip');
      const html = cardEl.outerHTML;
      PKS.addTooltip(id, html, '');
      cardEl.remove();
    }, 100);
    return html;
  },

  getTooltipGearTitle: (cardId, logId) => {
    const id = `pks-gear${cardId}-log${logId}`;
    const html = `<b id="${id}" class="pks-cardTitle">${PKS.getGearTitle(cardId)}</b>`;
    setTimeout(() => {
      const cardEl = PKS.getGearCardEl(cardId, id + '-tooltip');
      const html = cardEl.outerHTML;
      PKS.addTooltip(id, html, '');
      cardEl.remove();
    }, 100);
    return html;
  },
});
