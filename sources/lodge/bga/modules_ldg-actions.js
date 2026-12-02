/**
 *------
 * BGA framework: © Gregory Isabelli <gisabelli@boardgamearena.com> & Emmanuel Colin <ecolin@boardgamearena.com>
 * Lodge implementation: © The Brothers Perry arperry@gmail.com
 *
 * This code has been produced on the BGA studio platform for use on http://boardgamearena.com.
 * See http://en.boardgamearena.com/#!doc/Studio for more information.
 * -----
 *
 * ldg-actions.js
 *
 * Action handlers
 */

LDG = Object.assign(LDG, {
  ALL_COLORS: [1, 2, 3, 4, 5],

  initTurnPrompt: () => {
    LDG.initBuildPrompt();
    LDG.initPlaceGuestPrompt();

    if (LDG.player.refreshTokens > 0) {
      LDG.addButton(_('Refresh rooms'),
          () => {
            LDG.cleanUp();
            LDG.setTitleBar(_('Choose a floor to wipe clean'));
            LDG.addSubtitleMessage(_('This action will consume a refresh token and cannot be undone.'));
            LDG.selectable('.ldg-rooms .ldg-floor');
            LDG.addConfirmButton(() => LDG.performAction('actionRefreshRooms', { floor: LDG.getSelectionId() }));
            LDG.addCancelButton();
          },
          'gray',
          'Refresh');
    }

    if (LDG.ALL_COLORS.some((color) => LDG.board.guests.every((guestId) => LDG.guestHasColor(guestId, color)))
        && LDG.board.guestBag > 0 && LDG.board.guests.length > 3) {
      LDG.addButton(_('Draw new guests'), () => LDG.performAction('actionDiscardGuests'), 'gray', 'RefreshGuests');
      LDG.addSubtitleMessage(_('You cannot undo after drawing new guests.'));
    }
  },

  initBuildPrompt: () => {
    if (LDG.board.thisTurn.hasBuilt) {
      return;
    }

    LDG.setTitleBar(_('${you} must build a room or amenity'));
    const validFloors = [1, 2, 3, 4].filter((floor) => document.querySelector(`#ldg-player${LDG.playerId}-lodge .ldg-floor${floor} .ldg-slot-buildable`));
    validFloors.forEach((floor) => LDG.selectable(`.ldg-supply .ldg-floor${floor} .ldg-tile`));
    if (validFloors.some((floor) => floor > 1)) {
      LDG.selectable('.ldg-supply .ldg-tile-amenity');
    } else {
      LDG.selectable('.ldg-supply .ldg-tile-amenity:not(.ldg-tile922)');
    }

    const getValidFloors = (tileId) => {
      let validFloors = [1, 2, 3, 4];
      if (tileId === 922) {
        validFloors = [2, 3, 4];
      } else if (LDG.getTileType(tileId) !== 9) {
        // Rooms can only be placed on the floor from which they were taken
        validFloors = validFloors.filter((floor) => Object.values(LDG.board.rooms[floor]).includes(tileId));
      }
      return validFloors;
    };

    document.querySelectorAll('.ldg-tile.ldg-selectable').forEach((tileEl) => {
      const tileId = +tileEl.id.replace('ldg-tile', '');
      if (!getValidFloors(tileId).some((floor) => document.querySelector(`#ldg-player${LDG.playerId}-lodge .ldg-floor${floor} .ldg-slot-buildable`))) {
        tileEl.classList.remove('ldg-selectable');
        tileEl.classList.add('ldg-unselectable');
      }
    });
    LDG.addSelectCallback(() => {
      const tileId = LDG.getSelectionId();
      LDG.lockIn();
      LDG.selectable(getValidFloors(tileId).map((floor) => `#ldg-player${LDG.playerId}-lodge .ldg-floor${floor} .ldg-slot-buildable`));
      LDG.setTitleBar(_('Choose where to build the selected tile'));
      LDG.addSelectCallback(() => {
        const floor = +document.querySelector('.ldg-selected').dataset.floor;
        const position = +document.querySelector('.ldg-selected').dataset.x;
        LDG.performAction('actionBuild', { roomId: tileId, floor, position });
      });
      LDG.addCancelButton();
    });
  },

  initPlaceGuestPrompt: () => {
    if (!LDG.board.thisTurn.hasBuilt) {
      return;
    }

    const placeCb = () => {
      const guestId = LDG.getSelectionId();
      const guestEl = document.querySelector('.ldg-selected');
      LDG.lockIn();
      const validSlotEls = Array.from(document.querySelectorAll(`#ldg-player${LDG.playerId}-lodge .ldg-slot-occupied`)).filter((slotEl) =>
          LDG.isSlotValidForGuest(slotEl, guestId));
      LDG.selectable(validSlotEls.map((slotEl) => `#${slotEl.id}`));
      LDG.setTitleBar(_('Choose where to place the selected guest'));
      LDG.addSelectCallback(() => {
        const slotEl = document.querySelector('.ldg-selected');
        if (!slotEl) {
          return;
        }
        const floor = +slotEl.dataset.floor;
        const position = +slotEl.dataset.x;
        if (LDG.player.valetGuest !== guestId || LDG.board.guests.length === 0) {
          LDG.performAction('actionPlaceGuest', { guestId, floor, position });
        }
        LDG.slideElementOver(guestEl, slotEl.querySelector('.ldg-tile'), 0);
        LDG.lockIn();
        LDG.selectable('.ldg-guests .ldg-guest');
        LDG.setTitleBar(_('Choose a new guest to place in your valet'));
        LDG.addSelectCallback(() => LDG.getSelectionId()
            && LDG.performAction('actionPlaceGuest', { guestId, floor, position, takeGuestId: LDG.getSelectionId() }));
        LDG.addCancelButton();
      });
      LDG.addCancelButton();
    };

    if (!LDG.board.thisTurn.hasPlacedFromDisplay && !LDG.board.thisTurn.hasPlacedFromValet) {
      LDG.setTitleBar(_('${you} may place a guest from the display or your valet'));
      LDG.selectable('.ldg-guests .ldg-guest');
      LDG.selectable(`#ldg-guest${LDG.player.valetGuest}`);
      LDG.addSelectCallback(placeCb);
    } else if (!LDG.board.thisTurn.hasPlacedFromDisplay) {
      LDG.setTitleBar(_('${you} may place a guest from the display'));
      LDG.selectable('.ldg-guests .ldg-guest');
      LDG.addSelectCallback(placeCb);
    } else if (!LDG.board.thisTurn.hasPlacedFromValet) {
      LDG.setTitleBar(_('${you} may place a guest from your valet'));
      LDG.selectable(`#ldg-guest${LDG.player.valetGuest}`);
      LDG.addSelectCallback(placeCb);
    }
    document.querySelectorAll('.ldg-guest.ldg-selectable').forEach((guestEl) => {
      const guestId = +guestEl.id.replace('ldg-guest', '');
      const validSlotEls = Array.from(document.querySelectorAll(`#ldg-player${LDG.playerId}-lodge .ldg-slot-occupied`)).filter((slotEl) =>
          LDG.isSlotValidForGuest(slotEl, guestId));
      if (validSlotEls.length === 0) {
        guestEl.classList.remove('ldg-selectable');
        guestEl.classList.add('ldg-unselectable');
      }
    });

    LDG.addButton(_('End turn'), () => LDG.performAction('actionEndTurn'), 'blue', 'EndTurn');
  },

  guestHasColor: (guestId, color) => {
    const colorA = Math.floor(guestId / 100);
    const colorB = Math.floor((guestId % 100) / 10);
    return colorA === color || colorB === color;
  },

  /**
   * @param guestId
   * @returns {number[]}
   */
  getGuestColors: (guestId) => LDG.ALL_COLORS.filter((color) => LDG.guestHasColor(guestId, color)),

  isSlotValidForGuest: (slotEl, guestId) => {
    const floor = +slotEl.dataset.floor;
    const position = +slotEl.dataset.x;
    if (LDG.getGuestAt(floor, position)) {
      return false;
    }
    const roomColor = LDG.getTileType(LDG.getRoomAt(floor, position, LDG.playerId));
    const guestColors = LDG.getGuestColors(guestId);
    if (!guestColors.includes(roomColor)) {
      return false;
    }
    const otherColor = guestColors.find((color) => color !== roomColor);
    return [-1, 1].some((d) => {
      return !LDG.getGuestAt(floor + d, position) && LDG.getTileType(LDG.getRoomAt(floor + d, position, LDG.playerId)) === otherColor
          || !LDG.getGuestAt(floor, position + d) && LDG.getTileType(LDG.getRoomAt(floor, position + d, LDG.playerId)) === otherColor;
    });
  },
});
