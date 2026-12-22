const EXP_TILES = {
  WIND: "4",
  MOVE: "3",
  DONKEY: "2",
  DISCOUNT: "1",
};

class Steps {
  step1_FirstHarvest(self) {
    let boardStr = "";
    const init = () => {
      self.board.mills.forEach((m) => (m.clickable = true));
      self.updateStatusBar(_("Choose a windmill blade (first harvest)"));
    };
    const undo = () => {
      Object.assign(self.board, JSON.parse(boardStr)); // keeping the board reference for reactivity
      init();
    };
    init();

    return {
      onClickMill: async (mill) => {
        boardStr = JSON.stringify(self.board);
        self.board.mills.forEach((m) => (m.clickable = false));

        const farmer = self.board.farmers.findLast(
          (f) => +f.no === self.myPlayerNo && !f.millId
        );
        await self.moveFarmer(farmer, mill);

        let food = self.board.foods.find(
          (f) => f.playerNo == null && f.type === mill.type
        );
        if (!food) {
          await self.runningOutOfFoods(mill.type);
          food = self.board.foods.find(
            (f) => f.playerNo == null && f.type === mill.type
          );
        }
        await self.moveFood(food, self.myPlayerNo);

        self.updateStatusBar(
          window.gameui.globals.bga.format_string_recursive(
            _("You gain ${food_type}"),
            {
              food_type: food["type"],
            }
          )
        );
        self.addActionBtn(_("Confirm"), () => {
          self
            .sendAction("chooseMill", {
              millId: mill.id,
              foodId: food?.id,
              farmerId: farmer?.id,
            })
            .catch(() => undo());
        });
        self.addActionBtn(_("Undo"), () => undo(), {
          color: "gray",
        });
      },
      onClickRequest: async (request) => {},
    };
  }

  step2_MoveOrRequest(self, args) {
    const shouldMoveOnly = args?.shouldMoveOnly == 1;
    const boardStr = JSON.stringify(self.board);
    const myFarmers = self.board.farmers.filter(
      (f) => +f.no === self.myPlayerNo
    );
    const possibleMoves = myFarmers.map((f) =>
      self.boardHelper.getFarmerPossibleMove(f.id, self.board)
    );
    let possibleRequests = [];
    let requestsParams = {};
    let maxDeliveryCount = 6;
    let currentDeliveryCount = 6;

    const updatePossibleRequests = () => {
      possibleRequests = self.boardHelper.getPossibleRequests(
        self.myPlayerNo,
        self.board,
        self.materials.requests,
        currentDeliveryCount,
        requestsParams.bonus === EXP_TILES.DISCOUNT
      );
      self.board.requests.forEach(
        (r) =>
          (r.clickable = !!possibleRequests.find((x) => r.id === x.request.id))
      );
    };

    const init = () => {
      possibleRequests = [];
      maxDeliveryCount = 6;
      currentDeliveryCount = 6;
      requestsParams = {
        requests: [],
        donkeyId: "",
      };
      updatePossibleRequests();
      const donkey = self.board.donkeys.find(
        (d) => +d.locationId === self.myPlayerNo
      );
      const tileDonkey = self.getMyTile(EXP_TILES.DONKEY);
      if ((!donkey && !tileDonkey) || shouldMoveOnly) {
        possibleRequests = [];
        unselectAll();
      }
      self.board.mills.forEach(
        (m) => (m.clickable = possibleMoves.find((p) => p.millId == m.id))
      );
      self.updateStatusBar(
        possibleRequests.length > 0
          ? _("You must choose a farmer destination or make deliveries")
          : shouldMoveOnly
          ? _("You must choose a farmer destination")
          : _("You must choose a farmer destination (no delivery possible)")
      );
      const tile = self.getMyTile(EXP_TILES.WIND);
      if (tile && !shouldMoveOnly) tile.clickable = true;

      const tile2 = self.getMyTile(EXP_TILES.DISCOUNT);
      if (tile2 && !shouldMoveOnly && donkey) tile2.clickable = true;
    };
    const undo = () => {
      Object.assign(self.board, JSON.parse(boardStr)); // keeping the board reference for reactivity
      init();
    };
    const unselectTiles = () => {
      self.board.tiles.forEach((tile) => {
        tile.clickable = false;
      });
    };
    const unselectAll = () => {
      self.board.mills.forEach((m) => {
        m.clickable = false;
        m.selected = false;
      });
      self.board.requests.forEach((r) => (r.clickable = false));
    };

    const confirmMove = async (move, mill, bonus = null) => {
      const foodType = move.foods[0];

      // Moving farmers
      /*await*/
      self.moveFarmer(self.getFarmer(move.farmerId), self.getMill(mill.id));

      // Moving foods
      if (move.runningOutOfFoods) {
        await self.runningOutOfFoods(foodType);
      }
      move.foodIds = self.boardHelper
        .getAvailableFoods(self.board, foodType)
        .slice(0, move.foods.length)
        .map((x) => x.id);

      for (let i = 0; i < move.foodIds.length; i++) {
        await wait$(200);
        /*await*/
        self.moveFood(self.getFood(move.foodIds[i]), self.myPlayerNo);
      }
      await wait$(500);

      // Moving donkeys
      if (move.runningOutOfDonkeys) {
        await self.runningOutOfDonkeys();
      }
      move.donkeyIds = self.boardHelper
        .getAvailableDonkeys(self.board)
        .slice(0, move.nbDonkey)
        .map((x) => x.id);

      for (let i = 0; i < move.donkeyIds.length; i++) {
        await wait$(200);
        /*await*/
        self.moveDonkey(self.getDonkey(move.donkeyIds[i]), self.myPlayerNo);
      }

      self.updateStatusBar(
        window.gameui.globals.bga.format_string_recursive(
          _("You gain ${food_count}${food_type}"),
          {
            food_type: move.foods[0],
            food_count: move.foods.length,
          }
        ) +
          " " +
          (move.nbDonkey > 0
            ? window.gameui.globals.bga.format_string_recursive(
                _("and ${donkey_count} donkey(s)"),
                {
                  donkey_count: move.nbDonkey,
                }
              )
            : "")
      );
      const sendAction = (pBonus) =>
        self
          .sendAction("moveFarmer", {
            farmerId: move.farmerId,
            millId: move.millId,
            foodIds: move.foodIds.join(";"),
            donkeyIds: move.donkeyIds.join(";"),
            bonus: pBonus,
          })
          .catch(() => undo());

      self.addActionBtn(_("Confirm"), () => sendAction(bonus));
      self.addActionBtn(_("Undo"), () => undo(), {
        color: "gray",
      });
      if (!self.getMyTile(EXP_TILES.WIND)?.selected)
        self.addTileBtn(_("Confirm and move again using"), EXP_TILES.MOVE, () =>
          sendAction(EXP_TILES.MOVE)
        );
    };
    const confirmRequests = async () => {
      self.updateStatusBar(
        window.gameui.globals.bga.format_string_recursive(
          _("You fulfilled ${count} request(s)") +
            `  <span style="color:gray" class="ml-2 mr-2">[${
              maxDeliveryCount - currentDeliveryCount
            }/${maxDeliveryCount}]</span>`,
          {
            count: requestsParams.requests.length,
          }
        )
      );
      self.addActionBtn(_("Confirm"), () => {
        unselectAll();
        self.board.tiles.forEach((tile) => {
          tile.clickable = false;
          tile.selected = false;
        });
        self
          .sendAction("makeDelivery", {
            params: JSON.stringify(requestsParams),
          })
          .catch(() => undo());
      });
      self.addActionBtn(_("Undo"), () => undo(), { color: "gray" });
    };
    const addRequest = async (request, choice) => {
      const locationIdRequest = request.locationId;
      if (
        !requestsParams.donkeyId &&
        requestsParams.bonus !== EXP_TILES.DONKEY
      ) {
        const donkey = self.board.donkeys.find(
          (d) => +d.locationId === self.myPlayerNo
        );
        const tileDonkey = self.getMyTile(EXP_TILES.DONKEY);
        if (!donkey && tileDonkey) {
          maxDeliveryCount = 10;
          currentDeliveryCount += 4;
          requestsParams.bonus = EXP_TILES.DONKEY;
          await self.removeTile(tileDonkey);
        } else {
          requestsParams.donkeyId = donkey.id;
          await self.moveDonkey(donkey, null);
        }
      }

      await self.moveRequest(request, "player", self.myPlayerNo);
      const foodIds = [];
      for (let i = 0; i < choice.length; i++) {
        const type = choice[i];
        const food = self.board.foods.filter(
          (f) =>
            !foodIds.includes(f.id) &&
            f.type === type &&
            +f.playerNo === +self.myPlayerNo
        )[0];
        foodIds.push(food.id);
        /*await*/
        self.moveFood(food, null);
        await wait$(50);
      }
      await wait$(510);
      if (
        self.board.requests.filter(
          (r) =>
            +r.locationId === +locationIdRequest &&
            r.location === "board" &&
            r.visible === "0"
        ).length === 0
      ) {
        const finca = self.board.fincas.find(
          (f) => f.locationId == locationIdRequest && f.location === "board"
        );
        const playerNo = self.boardHelper.getPlayerNoOfFincaTile(
          self.board,
          finca,
          self.players,
          self.materials.fincas,
          self.materials.requests
        );

        await self.moveFinca(finca, playerNo);
      }

      requestsParams.requests.push({
        id: request.id,
        foodIds,
      });
      currentDeliveryCount -= foodIds.length;
      unselectAll();
      updatePossibleRequests();
      if (possibleRequests.length > 0) {
      }

      confirmRequests();
      if (self.board.tiles.filter((t) => t.selected).length === 0)
        self.addTileBtn(
          _("Use"),
          EXP_TILES.DONKEY,
          () => {
            const donkey = self.getDonkey(requestsParams.donkeyId);
            self.moveDonkey(donkey, self.myPlayerNo); // no need for donkey so we give back donkey cart

            maxDeliveryCount = 10;
            currentDeliveryCount += 4;
            requestsParams.donkeyId = null;
            requestsParams.bonus = EXP_TILES.DONKEY;
            confirmRequests();
            updatePossibleRequests();
            const tile = self.getMyTile(EXP_TILES.DONKEY);
            self.removeTile(tile);
          },
          null,
          true
        );
      const bonus = self.boardHelper.getExpBonusForPlayer(
        self.materials.requests,
        self.myPlayerNo,
        self.board
      );
      if (bonus) {
        await self.moveBonus(bonus, self.myPlayerNo);
      }
    };

    init();
    return {
      onClickTile: async (tile) => {
        if (tile.materialId === EXP_TILES.WIND) {
          unselectAll();
          self.board.mills.forEach((m) => (m.clickable = true));
          tile.clickable = false;
          tile.selected = true;
          self.updateStatusBar(
            _("Use your bonus tile and choose where to move")
          );
          self.addActionBtn(_("Undo"), () => undo(), {
            color: "gray",
          });
        } else if (tile.materialId === EXP_TILES.MOVE) {
          // should never be called!!
        } else if (tile.materialId === EXP_TILES.DONKEY) {
          document
            .querySelectorAll("#generalactions .bgabutton_blue")[1]
            .click();
        } else if (tile.materialId === EXP_TILES.DISCOUNT) {
          unselectAll();
          unselectTiles();
          const tileExp = self.getMyTile(EXP_TILES.DISCOUNT);
          requestsParams.bonus = EXP_TILES.DISCOUNT;
          tileExp.selected = true;
          updatePossibleRequests();
          self.updateStatusBar(_("You must fullfill requests with a discount"));
          self.addActionBtn(_("Undo"), () => undo(), {
            color: "gray",
          });
        }
      },
      onClickMill: async (mill) => {
        const millTo = self.board.mills.find((x) => x.selected);
        const tileExp = self.getMyTile(EXP_TILES.WIND);
        unselectAll();

        if (tileExp?.selected) {
          // using WIND tile bonus
          if (millTo) {
            const farmerId = self.board.farmers.find(
              (f) => f.millId == mill.id && f.no == self.myPlayerNo
            )?.id;
            const move2 = self.boardHelper.getFarmerPossibleMove(
              farmerId,
              self.board,
              millTo?.id /*tile bonus specific*/
            );
            await confirmMove(move2, millTo, EXP_TILES.WIND);
            self.board.tiles.forEach((t) => {
              t.clickable = false;
              t.selected = false;
            });
            self.removeTile(tileExp);
          } else {
            mill.selected = true;
            self.updateStatusBar(_("Choose which farmer to move"));
            self.addActionBtn(_("Undo"), () => undo(), {
              color: "gray",
            });
            self.board.mills.forEach(
              (m) =>
                (m.clickable = !!self.board.farmers.find(
                  (f) => f.no == self.myPlayerNo && f.millId == m.id
                ))
            );
          }
        } else if (!millTo) {
          // choosing form where the farmer should come from
          const moves = possibleMoves.filter((p) => p.millId == mill.id);
          if (tileExp) tileExp.clickable = false;
          if (moves.length > 0) {
            if (moves.length === 1) {
              await confirmMove(moves[0], mill);
            } else {
              unselectAll();
              mill.selected = true;
              moves.forEach((move) => {
                const m = self.getMill(move.oldMillId);
                m.clickable = true;
              });
              if (self.board.mills.filter((m) => m.clickable).length === 1) {
                // several move but from the same blade
                unselectAll();
                await confirmMove(moves[0], mill);
              } else {
                self.updateStatusBar(_("Choose which farmer to move"));
                self.addActionBtn(_("Undo"), () => undo(), {
                  color: "gray",
                });
              }
            }
          }
        } else {
          //One mill already selected
          const millFrom = mill;
          const move = possibleMoves.find(
            (m) => m.oldMillId == millFrom.id && m.millId == millTo.id
          );
          if (move) await confirmMove(move, millTo);
        }
      },
      onClickRequest: async (request) => {
        unselectAll();
        unselectTiles();
        await wait$();

        const results = possibleRequests.find(
          (p) => p.request.id === request.id
        );
        self.updateStatusBar("..."); // Should not be able to click 'confirm' before
        //the end of the animation (causing an issue during multi-delivery)
        if (results?.possibilities.length === 1) {
          const choice = results?.possibilities[0];
          await addRequest(request, choice);
        } else {
          self.updateStatusBar(_("You must choose how to fullfill"));
          results?.possibilities.forEach((pos) => {
            const pos2 = pos
              .filter((p, i) => pos.indexOf(p) === i /*removing duplicate*/)
              .map((type) => ({
                type,
                count: pos.filter((x) => x === type).length,
              })); // regrouping food of the same type

            const btn = pos2
              .map(
                (p) =>
                  `${p.count}<div class="fi_food sprite sprite-w_mini_${p.type}" style="margin-top:-13px;display:inline-block;top:7px;height:22px;"></div>`
              )
              .join("&nbsp;");

            self.addActionBtn(btn, async () => {
              await addRequest(request, pos);
            });
          });
          self.addActionBtn(_("Undo"), () => undo(), {
            color: "gray",
          });
        }
      },
    };
  }
}
window.$steps = new Steps();
