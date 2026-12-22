window.Events = {
  CLICK_MILL: "tile:mill",
  CLICK_REQUEST: "tile:request",
  CLICK_EXP_TILE: "tile:exp",
};

window.YourGame = function (game) {
  return {
    name: "game",
    components: {
      Mill: importComponentVue3("mill"),
      Food: importComponentVue3("food"),
      Request: importComponentVue3("request"),
      Finca: importComponentVue3("finca"),
      Donkey: importComponentVue3("donkey"),
      FincaWood: importComponentVue3("fincaWood"),
      PlayerInfo: importComponentVue3("playerInfo"),
      Scalable: importComponentVue3("scalable"),
      Bonus: importComponentVue3("bonus"),
    },
    template: ` 
    <Scalable :class="'flex flex-col justify-center w-full fi_game_container state_' + game.stateName + classZoom" 
              :scale="scale_game" ref="zoom">
         <div class="absolute flex" style="top: 10px; left: 15px; z-index:2">
            <svg @click="zoomOut" class="fi_zoom_icon cursor-pointer mr-2" style="height: 30px" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><path d="M416 208c0 45.9-14.9 88.3-40 122.7L502.6 457.4c12.5 12.5 12.5 32.8 0 45.3s-32.8 12.5-45.3 0L330.7 376c-34.4 25.2-76.8 40-122.7 40C93.1 416 0 322.9 0 208S93.1 0 208 0S416 93.1 416 208zM136 184c-13.3 0-24 10.7-24 24s10.7 24 24 24H280c13.3 0 24-10.7 24-24s-10.7-24-24-24H136z"/></svg>
            <svg @click="zoomIn" class="fi_zoom_icon cursor-pointer" style="height: 30px" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><path d="M416 208c0 45.9-14.9 88.3-40 122.7L502.6 457.4c12.5 12.5 12.5 32.8 0 45.3s-32.8 12.5-45.3 0L330.7 376c-34.4 25.2-76.8 40-122.7 40C93.1 416 0 322.9 0 208S93.1 0 208 0S416 93.1 416 208zM184 296c0 13.3 10.7 24 24 24s24-10.7 24-24V232h64c13.3 0 24-10.7 24-24s-10.7-24-24-24H232V120c0-13.3-10.7-24-24-24s-24 10.7-24 24v64H120c-13.3 0-24 10.7-24 24s10.7 24 24 24h64v64z"/></svg>
         </div>
        <Scalable class="fi_scalable_zoom" :scale="scale_board" :scaleGame="scale_game" ref="zoom1"
                :style="'opacity:'+(resizing ? 0 : 1)">
            <div class="fi_main_board relative">
               <div class="fi_logo"></div>
              <div class="fi_board_img"></div>
              <div class="absolute" style="left: 10px">
  <!--            :wtf="scale_board*scale_game" =>fix strange issue when playing running out of donkeys, undo, zoomOut and play same again => insertbefore error [no more error with another vue3 version]-->
                  <Donkey :donkey="d" v-for="d of board.donkeys.filter(d => d.locationId == null)" :count="board.donkeys.filter(d => d.locationId == null).length"
                      style="position:absolute;top:0;left:0"></Donkey>
              </div>
              <div class="absolute fi_food_storage">
                  <div v-for="type of foodTypes" class="flex justify-end relative">
                      <Food v-for="f of board.foods.filter(x => x.type === type && x.playerNo == null)" :food="f"></Food>
                      <div :class="'food_storage_count type_' + type">{{board.foods.filter(x => x.type === type && x.playerNo == null).length}}</div>
                  </div> 
              </div>
              <div class="absolute flex fi_fincasWood">
                  <FincaWood v-for="f of board.fincasWood.filter(f => f.locationId == null)" :fincaWood="f" class="mr-2 relative">
                  </FincaWood> 
              </div>
              <div class="fi_mills_circle">
                  <div class="fi_wheel sprite sprite-wheel"></div> 
                  <Mill v-for="(m, index) of board.mills" :mill="m" 
                      :farmers="board.farmers?.filter(f => f.millId == m.id)"></Mill>
              </div>
              
              <Request v-for="r of board.requests.filter(r1 => r1.location === 'board' && r1.locationId != null)" :request="r" class="absolute" 
                      :count="board.requests.filter(r1 => r1.locationId === r.locationId && r1.location === 'board').length"></Request>
              <Finca v-for="f of board.fincas.filter(f => f.location === 'board' && f.locationId != null)" 
                      :finca="f" class="absolute"></Finca>
              <FincaWood v-for="f of board.fincasWood?.filter(f => f.locationId != null)" :fincaWood="f" class="mr-2 absolute"></FincaWood>
              
              <Bonus v-for="b of board.bonus?.filter(b => b.locationId == null)" :bonus="b" class="fi_board_bonus"></Bonus>
            </div>
        
          <div :class="'fi_players nb_players_' + players.length">
              <PlayerInfo v-for="p of players" :player="p" :board="board"></PlayerInfo>
          </div>
        </Scalable>
      
    </Scalable>
  `,
    data() {
      return {
        resizing: false,
        boardHelper: $board_helper,
        scale_board: +localStorage["finca_zoom"] || 1,
        scale_game: 1,
        materials: null,
        myPlayerNo: -1,
        myPlayerColor: "",
        game: game,
        players: [],
        currentStep: null,

        board: {
          donkeys: [],
          farmers: [],
          mills: [],
          fincas: [],
          fincasWood: [],
          requests: [],
          foods: [],
          tiles: [],
        },
        foodTypes: ["g", "o", "l", "f", "i", "a"],
        lastWidth: 0,
      };
    },
    computed: {
      classZoom() {
        return " fi_zoom_" + parseInt(+this.scale_board * 10);
      },
      donkeyCount() {
        return {
          count: this.board.donkeys?.filter((d) => d.location == null).length,
        };
      },
    },
    async mounted() {
      console.log(
        "______________GAME MOUNTED_______________",
        this.game.data,
        this.getCurrentPlayerId()
      );
      this.materials = this.game.data.materials;
      window.gameui.globals = {
        _this: this, // debugging
        bga: this.game,
        materials: this.materials,
        format_string_recursive: this.game.format_string_recursive,
        mapColor: {
          800080: "purple",
          f8c8dc: "pink",
          b8d58a: "green",
          f8dd73: "yellow",
          "0000ee": "blue",
        },
      };

      this.initNotifs();
      this.initEvents();
      this.initBoard();
      this.initPlayers();

      console.log("__________________________________");

      window.addEventListener("resize", () => this.resize());
      this.overrideFSR();
      await wait$(1000);
      this.resize();
      // this.updateTooltips();
    },
    methods: {
      /***************************  INIT *******************************************************************************/
      //region Init
      initNotifs() {
        dojo.subscribe("debug", this, "notif_debug");
        dojo.subscribe("_debug", this, "notif__debug");
        dojo.subscribe("newRequest", this, "notif_newRequest");
        dojo.subscribe("moveRequest", this, "notif_moveRequest");
        dojo.subscribe("moveFarmer", this, "notif_moveFarmer");
        dojo.subscribe("moveFinca", this, "notif_moveFinca");
        dojo.subscribe("moveBonus", this, "notif_moveBonus");
        dojo.subscribe("moveFoods", this, "notif_moveFoods");
        dojo.subscribe("useTile", this, "notif_useTile");
        dojo.subscribe("resetFoods", this, "notif_resetFoods");
        dojo.subscribe("moveDonkeys", this, "notif_moveDonkeys");
        dojo.subscribe("resetDonkeys", this, "notif_resetDonkeys");
        dojo.subscribe("updateScores", this, "notif_updateScores");

        dojo.subscribe("wait", this, () => {});
        this.game.notifqueue.setSynchronous("wait", 2000);

        dojo.subscribe("error", this, function (log) {
          this.game.showMessage(log.args, "error");
        });
      },

      sortRequests() {
        this.board.requests.sort((obj1, obj2) => {
          if (!obj1.materialId && obj2.materialId) {
            return -1; // obj1 should come before obj2
          } else if (obj1.materialId && !obj2.materialId) {
            return 1; // obj1 should come after obj2
          } else {
            return 0; // keep the order
          }
        });
      },

      setBoard(board) {
        this.board = board;
        this.sortRequests();
        const nbPlayers = Object.values(this.game.data.players).length;
        this.board.fincasWood = new Array(nbPlayers + 2)
          .fill("0")
          .map((_, index) => ({
            id: index,
            locationId: null,
          }));
        for (let i = 0; i <= 9; i++) {
          if (
            this.board.requests.filter(
              (r1) => +r1.locationId === i && r1.location === "board"
            ).length === 0
          ) {
            const fincaWood = this.board.fincasWood.find(
              (f) => f.locationId == null
            );
            fincaWood.locationId = i;
          }
        }
      },

      async initBoard() {
        console.log("initBoard");
        const datas = this.game.data;
        this.setBoard(datas.board);
      },

      initPlayers() {
        console.log("initPlayers");
        this.players = Object.values(this.game.data.players);
        const player = this.game.isSpectator
          ? this.players[0]
          : this.players.find((p) => +p.id === +this.getCurrentPlayerId());
        this.myPlayerNo = +player?.no || -1;
        this.myPlayerColor = window.gameui.globals.mapColor[player.color];

        this.players.sort((a, b) => +a.no - +b.no);
        const index = this.players.findIndex((x) => +x.no === this.myPlayerNo);
        const a = this.players.slice(0, index);
        const b = this.players.slice(index);
        this.players = [...b, ...a]; // putting mine first and ordering by player no

        this.players.forEach((player) => {
          const node = document.querySelector(
            "#overall_player_board_" + player.id
          );
          appendVueComponent(
            "modules/vue/components/playerInfo.js",
            {
              board: this.board,
              player,
              small: true,
            },
            node
          );
        });
      },

      initEvents() {
        console.log("initEvents");
        EventBus.$on(Events.CLICK_MILL, async (tile) => {
          if (!this.isCurrentPlayerActive()) return;
          this.currentStep?.onClickMill(tile);
        });
        EventBus.$on(Events.CLICK_REQUEST, async (request) => {
          if (!this.isCurrentPlayerActive()) return;
          this.currentStep?.onClickRequest(request);
        });
        EventBus.$on(Events.CLICK_EXP_TILE, async (tile) => {
          if (
            !this.isCurrentPlayerActive() ||
            !this.currentStep?.onClickRequest
          )
            return;
          this.currentStep?.onClickTile(tile);
        });
      },

      overrideFSR() {
        const f_s_r = window.gameui.globals.bga.format_string_recursive;
        window.gameui.globals.bga.format_string_recursive = (log, args) => {
          const replaceFoodToken = (obj) => {
            if (obj && typeof obj === "string" && obj.length === 1) {
              let html = `<div class="relative fi_food sprite sprite-w_mini_${obj}" style="display: inline-block;top:3px;height: 22px;"></div>`;
              return html;
            }
            return obj;
          };

          ["food_type", "food_types"].forEach((key) => {
            if (key === "food_types" && Array.isArray(args[key])) {
              const arr = args[key].map((t) => replaceFoodToken(t));
              args[key] = arr.join("");
            }
            args[key] = replaceFoodToken(args[key]);
          });
          if (args["tileSprite"] && !args["tileSprite"]?.includes("<div")) {
            const color = args["color"]
              ? window.gameui.globals.mapColor[args["color"]]
              : "";
            args["color"] = "";
            args[
              "tileSprite"
            ] = `<div class="fi_tile logs"><div class="sprite sprite-exp${args["tileSprite"]}_${color}"></div></div>`;
          }
          if (
            args["requestSprite"] &&
            !args["requestSprite"]?.includes("<div")
          ) {
            args[
              "requestSprite"
            ] = `<div class="fi_request logs"><div class="fi_request_inner sprite sprite-${args["requestSprite"]}"></div></div>`;
          }
          if (args["fincaSprite"] && !args["fincaSprite"]?.includes("<div")) {
            args[
              "fincaSprite"
            ] = `<div class="fi_finca_logs"><div class="fi_finca sprite sprite-${args["fincaSprite"]}"></div></div>`;
            console.log("args", args);
          }
          return f_s_r.apply(window.gameui.globals.bga, [log, args]);
        };
      },
      //endregion

      /***************************  NOTIF ******************************************************************************/
      //region Notif

      notif__debug(d) {
        const data = d.args;
        console.log("notif__debug", data, new Date());
      },

      notif_debug(data) {},

      async notif_newRequest(d) {
        const data = d.args;
        console.log("notif_newRequest", data, new Date());
        const request = this.getRequest(data.requestId);
        if (request) {
          request.visible = 1;
          request.materialId = data.materialId;
          this.sortRequests();
        }
      },

      async notif_moveRequest(d) {
        const data = d.args;
        console.log("notif_moveRequest", data, new Date());
        const request = this.getRequest(data.requestId);
        await this.moveRequest(request, data.location, data.locationId);
      },

      async notif_moveBonus(d) {
        const data = d.args;
        console.log("notif_moveBonus", data, new Date());
        const bonus = this.board.bonus.find((b) => data.bonus?.id == b.id);
        await this.moveBonus(bonus, data.bonus?.locationId);
      },

      async notif_moveFinca(d) {
        const data = d.args;
        console.log("notif_moveFinca", data, new Date());
        const finca = this.getFinca(data.fincaId);
        await this.moveFinca(finca, data.locationId);
      },

      async notif_moveFarmer(d) {
        const data = d.args;
        console.log("notif_moveFarmers", data, new Date());

        const mill = this.getMill(data.millId);
        const farmer = this.getFarmer(data.farmerId);
        await this.moveFarmer(farmer, mill);
      },

      async notif_resetFoods(d) {
        const data = d.args;
        console.log("notif_resetFoods", data, new Date());
        if (this.isCurrentPlayerActive()) return; // already done when playing!
        await this.runningOutOfFoods(data.food_type2);
      },

      async notif_useTile(d) {
        const data = d.args;
        console.log("notif_useTile", data, new Date());
        this.removeTile(this.getTile(data.tileId));
      },

      async notif_moveFoods(d) {
        const data = d.args;
        console.log("notif_moveFoods", data, new Date());

        for (let i = 0; i < data.length; i++) {
          const param = data[i];
          const food = this.getFood(param.food_id);
          this.moveFood(food, param.player_no);
          await wait$(200);
        }
      },

      async notif_resetDonkeys(d) {
        const data = d.args;
        console.log("notif_resetDonkeys", data, new Date());
        if (this.isCurrentPlayerActive()) return; // already done when playing!
        await this.runningOutOfDonkeys();
      },

      async notif_updateScores(d) {
        const data = d.args;
        console.log("notif_updateScores", data, new Date());
        data.forEach((param) => {
          this.game.scoreCtrl[param.playerId].setValue(param.score);
        });
      },

      async notif_moveDonkeys(d) {
        const data = d.args;
        console.log("notif_moveDonkeys", data, new Date());

        for (let i = 0; i < data.length; i++) {
          const param = data[i];
          const donkey = this.getDonkey(param.donkey_id);
          this.moveDonkey(donkey, param.player_no);
          await wait$(200);
        }
      },
      //endregion Notif

      /***************************  ANIMATION **********************************************/
      //region Animation
      async runningOutOfDonkeys() {
        for (let i = 0; i < this.board.donkeys.length; i++) {
          const donkey = this.board.donkeys[i];
          if (donkey.locationId != null) {
            this.moveDonkey(donkey, null);
            await wait$(50);
          }
        }
        await wait$(1000);
      },

      async runningOutOfFoods(type) {
        for (let i = 0; i < this.board.foods.length; i++) {
          const food = this.board.foods[i];
          if (food.playerNo != null && food.type === type) {
            this.moveFood(food, null);
            await wait$(50);
          }
        }
        await wait$(1000);
      },

      async moveFinca(finca, playerNo) {
        if (
          !finca ||
          finca.locationId == null ||
          (finca.locationId == playerNo && finca.location === "player")
        )
          return;
        const fincaWoodLocation = finca.locationId;
        const domSrc = document.getElementById("fi_finca_" + finca.id);
        const cloneSrc = await cloneNode$(domSrc);
        finca.hiding = true;
        finca.location = "player";
        finca.locationId = playerNo;
        await wait$(10);
        this.resize(false);
        let domDest = document.getElementById("fi_finca_" + finca.id);
        if (!domDest || playerNo == null)
          domDest = {
            top: -100,
            left: -100,
          };
        await moveElement$(cloneSrc, domDest);
        finca.hiding = false;
        cloneSrc.remove();

        this.moveFincaWood(fincaWoodLocation);
      },

      async moveFincaWood(locationId) {
        const fincaWood = this.board.fincasWood.find(
          (f) => f.locationId == null
        );
        const domSrc = document.getElementById("fi_fincaWood_" + fincaWood.id);
        const cloneSrc = await cloneNode$(domSrc);
        fincaWood.hiding = true;
        fincaWood.locationId = locationId;
        await wait$(10);
        const domDest = document.getElementById("fi_fincaWood_" + fincaWood.id);
        await moveElement$(cloneSrc, domDest);
        fincaWood.hiding = false;
        cloneSrc.remove();
      },

      async moveDonkey(donkey, playerNo) {
        if (!donkey || donkey.locationId == playerNo) return;
        const domId = "fi_donkey_" + donkey.id;
        const domSrc = document.getElementById(domId);
        if (!domSrc) return;
        const cloneSrc = await cloneNode$(domSrc);
        donkey.hiding = true;
        //donkey.location = "player";
        donkey.locationId = playerNo;
        await wait$(10);
        this.resize(false);
        const domDest = document.getElementById(domId);
        await moveElement$(cloneSrc, domDest, {
          duration: 500,
          scale: playerNo ? 0.5 : 2,
        });
        donkey.hiding = false;
        cloneSrc.remove();
      },

      async moveBonus(bonus, playerNo) {
        if (!bonus || bonus.locationId) return;
        const domSrc = document.getElementById("fi_bonus_" + bonus.id);
        const cloneSrc = await cloneNode$(domSrc);
        bonus.hiding = true;
        bonus.locationId = playerNo;
        await wait$(10);
        this.resize(false);

        const domDest = document.getElementById("fi_bonus_" + bonus.id);
        await moveElement$(cloneSrc, domDest);
        bonus.hiding = false;
        cloneSrc.remove();
      },

      async removeTile(tile) {
        if (!tile || !tile.locationId) return;
        const domSrc = document.getElementById("fi_tile_" + tile.id);
        const cloneSrc = await cloneNode$(domSrc);
        tile.hiding = true;
        tile.locationId = null;
        await wait$(10);
        const dest = {
          top: -100,
          left: -100,
        };
        await moveElement$(cloneSrc, dest);
        tile.hiding = false;
        cloneSrc.remove();
      },

      async moveFood(food, playerNo) {
        if (!food || food.playerNo == playerNo) return;
        const foodSelector = "fi_food_" + food.id;
        const domSrc = document.getElementById(
          food.playerNo
            ? `fi_food_playerInfo_${food.playerNo}_${food.type}`
            : foodSelector
        );
        if (!domSrc) return;
        const cloneSrc = await cloneNode$(domSrc);
        food.hiding = true;
        food.playerNo = playerNo;
        await wait$(10);
        const domDest = document.getElementById(
          playerNo
            ? `fi_food_playerInfo_${playerNo}_${food.type}`
            : foodSelector
        );
        await moveElement$(cloneSrc, domDest, { duration: 500 });
        food.hiding = false;
        cloneSrc.remove();
      },

      async moveFarmer(farmer, mill) {
        if (!farmer || !mill || farmer.millId == mill.id) return;
        const domSrc = document.getElementById("fi_farmer_" + farmer.id);
        const cloneSrc = await cloneNode$(domSrc);
        farmer.hiding = true;
        farmer.millId = mill.id;
        await wait$(10);
        const domDest = document.getElementById("fi_farmer_" + farmer.id);
        await moveElement$(cloneSrc, domDest);
        farmer.hiding = false;
        cloneSrc.remove();
      },

      async moveRequest(request, location, locationId) {
        if (
          !request ||
          (request.location === location && request.locationId == locationId)
        )
          return;
        const domSrc = document.getElementById("fi_request_" + request.id);
        const cloneSrc = await cloneNode$(domSrc);
        request.hiding = true;
        request.location = location;
        request.locationId = locationId;
        await wait$(10);
        this.resize(false);
        const domDest = document.getElementById("fi_request_" + request.id);
        await moveElement$(cloneSrc, domDest);
        request.hiding = false;
        cloneSrc.remove();
      },
      //endregion Animation

      /***************************  GAME *******************************************************************************/
      //region Game
      getMill(millId) {
        return this.board.mills.find((m) => m.id == millId);
      },

      getFinca(fincaId) {
        return this.board.fincas.find((f) => f.id == fincaId);
      },

      getFarmer(farmerId) {
        return this.board.farmers.find((f) => f.id == farmerId);
      },

      getRequest(requestId) {
        return this.board.requests.find((f) => f.id == requestId);
      },

      getFood(foodId) {
        return this.board.foods.find((f) => f.id == foodId);
      },

      getDonkey(donkeyId) {
        return this.board.donkeys.find((d) => d.id == donkeyId);
      },

      getMyTiles() {
        return this.board.tiles.filter(
          (t) => +t.locationId === this.myPlayerNo
        );
      },

      getMyTile(key) {
        return this.getMyTiles().find((t) => t.materialId == key);
      },

      getTile(tileId) {
        return this.board.tiles.find((t) => t.id == tileId);
      },

      getMaterial(type, obj) {
        return this.materials[type][obj.materialId];
      },

      zoomIn() {
        if (this.scale_board >= 1) return;
        this.scale_board = +(+(+this.scale_board + 0.1)).toFixed(1);
        localStorage["finca_zoom"] = this.scale_board;
        this.resize();
      },

      zoomOut() {
        if (this.scale_board <= 0.5) return;
        this.scale_board = +(+(+this.scale_board - 0.1)).toFixed(1);
        localStorage["finca_zoom"] = this.scale_board;
        this.resize();
      },

      //Responsiveness (global scaling)
      async resize(
        noBlinking = true /* if true, the opacity is set to 0 then we're resizing then opacity set back to 1 */
      ) {
        const currentWidth = window.innerWidth;
        /*if (currentWidth === this.lastWidth && noBlinking && this.isMobile()) {
          // Preventing blinking, we only need to recalculate the layout if the width change,
          // On mobile, the show/hide of status bar when scrolling is triggering onResize (so a blink), the 'hack' here preventing it!!
          noBlinking = false;
          return;
        }*/
        this.lastWidth = currentWidth;
        if (noBlinking) this.resizing = true;
        const ms = noBlinking ? 10 : 0;
        await wait$(ms);
        console.log("resize");
        const rightSideWidth = document
          .querySelector("#right-side")
          .getBoundingClientRect()?.width;
        let remainingPlace = window.innerWidth - rightSideWidth;
        if (remainingPlace < 50) {
          // rightSide panel is on top!!
          remainingPlace = window.innerWidth;
        }
        const minWidthBeforeScale = 1530;
        this.scale_game =
          remainingPlace > minWidthBeforeScale
            ? 1
            : remainingPlace / minWidthBeforeScale;

        const pageTitle = document.getElementById("page-title");
        if (pageTitle) pageTitle.style.maxWidth = "100vw"; // fixing firefox small screen

        // Because we are using getBoundingRect and it will change if global scaling change...
        await wait$(ms);
        this.$refs.zoom1?.updateWidthHeight();
        await wait$(ms);
        this.$refs.zoom?.updateWidthHeight();
        await wait$(ms);
        this.resizing = false;
      },

      isCurrentPlayerActive() {
        return this.game.isCurrentPlayerActive();
      },
      getActivePlayerId() {
        return this.game.getActivePlayerId();
      },
      getCurrentPlayerId() {
        return this.game.getCurrentPlayerId();
      },
      updateStatusBar(text) {
        this.game.removeActionButtons();
        $("pagemaintitletext").innerHTML = text;
      },

      sendAction(action, arg) {
        const args = Object.assign({ lock: true }, arg);
        if (this.game.checkAction(action)) {
          return new Promise((resolve, reject) => {
            this.game.ajaxcall(
              `/finca/finca/${action}.html`,
              args,
              this,
              (_) => resolve(),
              (errorOccured) => {
                if (
                  errorOccured &&
                  !g_archive_mode /* tutorial issue ? why errorOccured in tuto ?? */
                )
                  reject();
              }
            );
          });
        }
      },

      addTileBtn(text, key, cb, options, tileClickable = false) {
        const tile = this.getMyTile(key);
        if (!tile || tile.selected) return;
        this.board.tiles.forEach((t) => (t.clickable = false));
        if (tileClickable) {
          tile.clickable = true;
        }
        this.addActionBtn(
          "<div class='flex ml-2'>" +
            text +
            `<div class="fi_tile btns ml-2 "><div class="sprite sprite-exp${key}_${this.myPlayerColor}"></div></div></div>`,
          cb,
          options
        );
      },

      addActionBtn(label, cb, options) {
        const id = options?.id || "button_" + Math.random();
        this.game.addActionButton(id, label, cb, null, null, options?.color);
        if (options?.disabled) {
          document.getElementById(id)?.classList.add("disabled");
        }

        return {
          show: () => {
            if (document.getElementById(id))
              document.getElementById(id).style.opacity = "";
          },
          hide: () => {
            if (document.getElementById(id))
              document.getElementById(id).style.opacity = 0.2;
          },
          disable: () => {
            const dom = document.getElementById(id);
            dom?.classList.add("disabled");
          },
          enableIf: async (predicate, visibility = false) => {
            const enabled = predicate();
            const dom = document.getElementById(id);
            if (!dom) return;
            if (visibility) {
              if (!enabled) {
                dom.style.opacity = 0.2;
                dom.style.cursor = "initial";
              } else {
                dom.style.opacity = 1;
                dom.style.cursor = "";
              }
            } else {
              if (!enabled) {
                dom?.classList.add("disabled");
              } else {
                dom?.classList.remove("disabled");
              }
            }
            return enabled;
          },
        };
      },

      async onEnteringState(stateName, args) {
        this.game.stateName = stateName;
        console.log(
          "isCurrentPlayerActive",
          this.isCurrentPlayerActive(),
          args
        );
        if (!this.isCurrentPlayerActive()) return;
        switch (stateName) {
          case "STATE_FIRST_HARVEST":
            return (this.currentStep = $steps.step1_FirstHarvest(this));

          case "STATE_TURN":
            return (this.currentStep = $steps.step2_MoveOrRequest(
              this,
              args.args
            ));

          case "gameEnd":
            [
              ...this.board.tiles,
              ...this.board.requests,
              ...this.board.mills,
            ].forEach((x) => {
              x.clickable = false;
              x.selected = false;
            });
            return;
        }
        this.currentStep = {};
      },
      onLeavingState: function (stateName) {
        console.log("Vue onLeavingState state: " + stateName);
      },
      onUpdateActionButtons: function (stateName, args) {
        console.log(
          "Vue onUpdateActionButtons state: " + stateName,
          this.isCurrentPlayerActive(),
          args
        );
      },
      //endregion
    },
  };
};

/*****ANIMATION*******/
const ensureDomUpdated$ = () => Vue.nextTick();

const cloneNode$ = async (dom, rect = null, hiddenByDefault = false) => {
  if (!dom) debugger;
  const cloneNode = dom.cloneNode(true);
  rect = rect || dom.getBoundingClientRect();
  cloneNode.style.position = "absolute";
  cloneNode.style.left = rect.left + window.scrollX + "px";
  cloneNode.style.top = rect.top + window.scrollY + "px";
  cloneNode.style.zIndex = "100";
  cloneNode.classList.add("fi_clone");
  cloneNode.id = "fi_clone" + Math.random();
  if (hiddenByDefault) {
    cloneNode.style.visibility = "hidden";
  }
  const scale =
    window.gameui.globals._this.scale_game *
    window.gameui.globals._this.scale_board;
  if (scale !== 1) {
    cloneNode.style.transform = `scale(${scale})`;
    cloneNode.style.transformOrigin = "top left";
  }
  document.body.appendChild(cloneNode);
  await ensureDomUpdated$();
  return cloneNode;
};

const moveElement$ = async (elem, dest, options = {}) => {
  const duration = options.duration || 400;
  const newRect = dest.getBoundingClientRect
    ? dest.getBoundingClientRect()
    : dest;
  const rect = elem.getBoundingClientRect();
  const x = newRect.left - rect.left + (options?.left || 0);
  const y = newRect.top - rect.top + (options?.top || 0);
  elem.style.zIndex = 899;
  const s = options.doNoApplyScale_game
    ? 1
    : window.gameui.globals._this.scale_game *
      window.gameui.globals._this.scale_board;
  const scale = s * (options.scale || 1);
  if (scale !== 1) {
    elem.style.transformOrigin = "top left";
  }
  return new Promise(async (resolve) => {
    setTimeout(() => resolve(), duration + 200); // be sure that the animation is done even if the tab is inactive
    const animation = elem.animate(
      [
        {}, // The initial position is the current one
        {
          transform: `translate(${x}px, ${y}px) scale(${scale})`,
        },
      ],
      { duration, fill: "forwards" /*keeping the transformation at the end*/ }
    );
    await animation.finished;
    try {
      animation.commitStyles();
      animation.cancel();
      await ensureDomUpdated$();
      resolve();
    } catch (e) {} //error when tab inactive (animation no more rendered and promise already resolved)!
  });
};

/*****TOOLING*******/
//region tooling
window.removeFirst = (array, predicate) => {
  const index = array.findIndex(predicate);
  if (index >= 0) {
    array.splice(index, 1);
    return true;
  }
  return false;
};

const appendVueComponent = async (path, props, domNode) => {
  const fragment = document.createDocumentFragment();
  const imp = await import(g_gamethemeurl + path);
  const div = document.createElement("div");
  (domNode || document.body).appendChild(div);
  const app = Vue.createApp(imp.default, props);
  app.mount(fragment);
  div.parentNode.replaceChild(fragment, div); // appending in body directly (no intermediate div)
};

const wait$ = async (ms) => {
  await ensureDomUpdated$();
  ms += 50; // for firefox!!
  return new Promise((resolve) =>
    setTimeout(() => {
      resolve();
    }, ms)
  );
};

const importComponentVue3 = (filename) =>
  Vue.defineAsyncComponent(() =>
    import(g_gamethemeurl + `modules/vue/components/${filename}.js`)
  );

if (window.location.href.includes("studio.boardgamearena")) {
  const injectCSS = (css) => {
    let el = document.createElement("style");
    el.type = "text/css";
    el.innerText = css;
    document.head.appendChild(el);
    return el;
  };

  injectCSS(".doubletime_infos { display: none }");

  const watchFiles = async (toWatch) => {
    const _url = `https://studio.boardgamearena.com:8084/data/themereleases/current/games/finca/999999-9999/modules/${toWatch}`;
    const getFile = (url) => {
      return new Promise((resolve) => {
        const xhr = new XMLHttpRequest();
        xhr.open("GET", url, true);
        xhr.responseType = "text";
        xhr.onload = () => {
          if (xhr.readyState === xhr.DONE) {
            if (xhr.status === 200) {
              // console.log(xhr.response);
              // console.log(xhr.responseText);
              resolve(xhr.responseText);
            }
          }
        };
        xhr.send(null);
      });
    };

    let file = await getFile(_url);
    console.log("watching.................................", toWatch);
    setInterval(() => {
      getFile(_url).then((newfile) => {
        if (newfile !== file) {
          if (newfile.includes("css")) {
            reloadingCSSonly();
            file = newfile;
          } else {
            window.location.reload();
          }
        }
      });
    }, 5000);
  };
  watchFiles("watcher.txt");

  let autoPlayer = false;
  let autoPlayerInterval = null;
  setTimeout(() => {
    if (document.querySelectorAll(".chatwindowavatar").length > 1)
      document
        .querySelectorAll(".chatwindowavatar")[1]
        .addEventListener("click", (event) => {
          if (!event.ctrlKey) {
            event.preventDefault();
            event.stopPropagation();
          }
          calling_debugging();
        });
    document
      .querySelector("#reflexiontimevalues")
      .addEventListener("click", (event) => {
        if (event.ctrlKey) autoPlayer = !autoPlayer;
        clearInterval(autoPlayerInterval);
        if (autoPlayer) {
          console.log("LAUNCHINGGGGGGGGGGGGGG Autoplayer");
          let pending = false;
          autoPlayerInterval = setInterval(async () => {
            if (
              window.gameui.globals._this.isCurrentPlayerActive() &&
              !pending
            ) {
              pending = true;
              console.log(
                "----------------------------------------------------pending TRUEEEEEEEEEEEEEE",
                pending
              );
              await wait$(500);
              await calling_autoplay();
              pending = false;
              console.log(
                "----------------------------------------------------pending FALSEEEEEEEEEEEEE",
                pending
              );
            } else {
              console.log("WAITINGGGGGGGGGGGGGGG", pending);
            }
          }, 1000);
        } else {
          calling_autoplay();
        }
        // calling_autoplay();
        // calling_debugging();
      });
  }, 3000);

  document.body.addEventListener("keyup", async (event) => {
    if (event.ctrlKey /* && event.shiftKey && event.altKey*/) {
      if (event.key && event.altKey && event.key.toLowerCase() === " ") {
        calling_autoplay();
      }

      if (event.altKey && event.key.toLowerCase() === "w") {
        calling_debugging();
      }
    }
  });

  const calling_autoplay = async () => {
    const clickRequest = async () => {
      const dom = document.querySelector(".fi_request.clickable");
      if (dom) {
        dom.click();
        await wait$(10);
        return true;
      }
      return false;
    };
    const clickMill = async () => {
      const evt = document.createEvent("SVGEvents");
      evt.initEvent("click", true, true);
      const dom = document.querySelector(
        ".fi_mills_circle .fi_mill.clickable svg"
      );
      if (dom) dom.dispatchEvent(evt);
      await wait$(200);
    };
    const clickConfirm = async () => {
      const inter = setInterval(() => {
        const dom = document.querySelector(
          ".action-button.bgabutton.bgabutton_blue"
        );
        if (dom) {
          dom.click();
          clearInterval(inter);
        }
      }, 200);
    };

    const ok = await clickRequest();
    if (!ok) {
      await clickMill();
    }
    await wait$(200);

    // if choice for request ?
    if (
      document
        .getElementById("pagemaintitletext")
        .textContent.includes("how to fullfill")
    ) {
      await wait$(500);
      document
        .querySelector(".action-button.bgabutton.bgabutton_blue")
        ?.click();
      await wait$(2000);
    }

    await wait$(200);
    // if choice from where ?
    if (
      document
        .getElementById("pagemaintitletext")
        .textContent.includes("Choose which")
    ) {
      await clickMill();
      await wait$(200);
      document
        .querySelector(".action-button.bgabutton.bgabutton_blue")
        ?.click();
    }
    await clickConfirm();

    while (window.gameui.globals._this.isCurrentPlayerActive()) {
      await wait$(1000);
    }
  };

  const reloadingCSSonly = () => {
    let links = document.getElementsByTagName("link");
    for (let i = 0; i < links.length; i++) {
      if (links[i].getAttribute("rel") == "stylesheet") {
        let href = links[i].getAttribute("href").split("?")[0];
        let newHref = href + "?version=" + new Date().getMilliseconds();
        console.log(newHref);
        links[i].setAttribute("href", newHref);
      }
    }
  };

  const calling_debugging = () => {
    // call "debugging()" function!
    const postData = async (url = "", data = {}) => {
      const params = new URLSearchParams();
      for (var key in data) {
        params.append(key, data[key]);
      }
      const response = await fetch(url, {
        method: "POST",
        headers: {
          "Content-Type": "application/x-www-form-urlencoded",
          "x-request-token": bgaConfig.requestToken || "XXXX",
          "x-requested-with": "XMLHttpRequest",
        },
        body: params.toString(),
      });
      return response;
    };
    const urlParams = new URLSearchParams(window.location.search);
    const table = urlParams.get("table");
    postData("https://studio.boardgamearena.com/1/finca/finca/say.html", {
      table,
      msg: "a()",
      no_notif: 1,
      noerrortracking: true,
      testuser: 2339482,
      "dojo.preventCache": Date.now(),
    }).then((response) => {
      if (response.status !== 200) console.error("Error CTR+SPACE", response);
    });
  };
  window.calling_debugging = calling_debugging;
}
//endregion
