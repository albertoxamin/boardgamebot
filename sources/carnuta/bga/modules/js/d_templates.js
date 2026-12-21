define([

    ],
    function () {
        return {
            setup: function (main, gamedatas,dgame) {
                this.MAIN = main;
                this.dgame=dgame;
                this.gamedatas = gamedatas;
                this.isSafariIOS = false;
                this.cachedAnimationBlob=[];
                this.preloadGifs=['break_sickle.gif','break_padlock.gif'];
                const gamethemeurl =   dojoConfig.packages.find(entry => entry.name.includes('bgagame')).location;

                this.cachedScoreMoveNbr=0;
                this.cachedScoreHtm="";

                this.colors=[];

                this.colors['6C7274']='grey';
                this.colors['8D5759']='red';
                this.colors['3DA278']='green';
                this.colors['3181A6']='blue';

                this.plorder=[];
                this.reverseplorder=[];
                this.plcolors=[];
                this.nbplayers=0;


                this.cardslib=gamedatas.cardsDef;


                for (let player_id in gamedatas.players) {
                    this.plcolors[player_id]=gamedatas.players[player_id].color;
                    this.nbplayers++;

                }
                for (let idx in gamedatas.players_o) {
                    this.plorder[gamedatas.players_o[idx].id]=gamedatas.players_o[idx].player_no-1;
                }
                if (gamedatas.playerorder && gamedatas.playerorder.length== this.nbplayers) {
                    for (let idx in gamedatas.playerorder) {
                        this.plorder[gamedatas.playerorder[idx]] = idx;
                        //   this.nbplayers++;
                    }
                }
                for (let player_id in gamedatas.players) {
                    this.reverseplorder[this.plorder[player_id]]=player_id;
                }


                //ios specific
                let is_ios = /iP(ad|od|hone)/i.test(window.navigator.userAgent);
                let is_safari = !!navigator.userAgent.match(/Version\/[\d\.]+.*Safari/);

                if (is_ios && is_safari) {
                    this.isSafariIOS = true;
                }

                $('ebd-body').dataset.nbplayers=this.nbplayers;
                //dojo.addClass('ebd-body','desktop_version');

                //preload gif animations
                for (let gif of this.preloadGifs) {
                    fetch(`${gamethemeurl}img/${gif}`)
                        .then(response => response.blob())
                        .then(blob => {
                            // Store blob for later use.
                            this.cachedAnimationBlob[gif] = blob
                        });
                }
            },


            makeMainView:function (gamedatas) {
                return `
                    <div id="carnuta_main" class="carnuta_main">
                          <div id="score_sheet" class="score_sheet">
                                  <div id="score_sheet_inside" class="score_sheet_inside scoresheet_bg"></div>
                            </div>
                            <div id="allmarkets" class="allmarkets">
                                <div class="card_market">
                                    <div id="card_market_day" class="market_row">
                                        <div id="drawpile_day" class="drawpile">
                                            <div class="card back day">
                                            </div>
                                            <div id="pickDay" class="pickcounter">${gamedatas.pickDayAreaNumber}</div>
                                        </div>
                                        <div id="river_day" class="market_river"></div>
                                    </div>
                                    <div id="card_market_night"  class="market_row">
                                         <div id="drawpile_night" class="drawpile">
                                            <div class="card back night">
                                            
                                            </div>
                                            <div id="pickNight" class="pickcounter">${gamedatas.pickNightAreaNumber}</div>
                                        </div>
                                        <div id="river_night" class="market_river"></div>
                                    </div>
                                </div>
                                <div id="ingredient_market" class="ingredient_market"></div>
                                <div id="rune_market" class="rune_market"></div>
                                <div id="player_hand_holder" class="player_hand_holder tableau">
                                        <div class="tableau_title">${_('Your hand')}</div>
                                        <div id="player_hand" class="tableau_content"></div>
                                </div>
                                <div id="show_discard" class="show_discard shrunk">
                                    <div class="round_eye"><i class="fa fa-eye" aria-hidden="true"></i></div><div>${_('Discard')}</div>
                                </div>
                            </div>
                            <div id="player_zone"></div>
                            <div id="opp_zone"></div>
                            <div id="somewhere_else"></div>
                             <div id="hidden_zone">

                        </div>
                    </div>
                `;
            },

            makePlayerContent:function (plid,power) {
                const plboard=this.colors[this.plcolors[plid]];
                const order=this.plorder[plid];

                return `<div id="playercontent_${plid}" class="playercontent ${plboard}" data-counter="${power}" style="order:${order};">
                            <div class="playerboard ${plboard}">
                                <div id="player_runes_${plid}" class="player_runes">
                                    <div id="plrune_slot_${plid}_1" class="plruneslot slot1"></div>
                                    <div id="plrune_slot_${plid}_2" class="plruneslot slot2"></div>
                                    <div id="plrune_slot_${plid}_3" class="plruneslot slot3"></div>
                                    <div id="plrune_slot_${plid}_4" class="plruneslot slot4"></div>
                                    <div id="plrune_slot_${plid}_5" class="plruneslot slot5"></div>
                                    <div id="plrune_slot_${plid}_6" class="plruneslot slot6"></div>
                                </div>
                                <div class="countermarker">
                                    <div class="countermarker_minitext">
                                    
                                    </div>
                                </div>
                                 <div class="player_board_name">${this.gamedatas.players[plid].name}</div>   
                            </div>
                             <div id="player_tokens_${plid}" class="player_tokens">
                             </div>
                               <div id="player_ancestor_${plid}" class="player_ancestor_spot">
                             </div>
                              <div class="player_tableau_holder tableau">
                                <div class="tableau_title">${_('Cards played')}</div>
                                <div id="player_tableau_${plid}" class="tableau_content">
                              </div>
                            
                            </div>

                        </div>
                `

            },

            makeAncestorToken:function (id='') {
                if (id!='') id=`id="${id}" `;
                return `<div ${id} class="token carnicon token_fp"></div>`;
            },

            makeToken: function (token) {
                /*    define('CT_TYPE_CADENAS', 1) ;
                    define('CT_TYPE_SERPES', 2) ;
                    define('CT_TYPE_INGREDIENTS', 3) ;
                    define('CT_TYPE_RUNES', 4 ) ; */
                let cl=''
                let ad='';
                let id='';

                if (token.id) id=`id="token_${token.id}" `;
                switch (parseInt(token.type)) {
                    case 1:cl='token_padlock';
                    break;
                    case 2:cl='token_sickle';
                    break;
                    case 4:
                        cl='token_rune';
                        id=`id="rune_${token.id}" `;
                        if (token.type_arg==1) ad='day'; else ad='night';
                        return `<div ${id} class="token  ${cl} ${ad}"></div>`;
                        break;
                    case 3:
                        const ingredient = this.ingredientIdToText(token.type_arg);
                        return `<div id="bonusingredient_${token.id}" class="token token_ingredient" data-ingredient="${token.type_arg}" data-id="${token.id}">
                                    <div class="carnicon square">
                                         <div class="carnicon ${ingredient}"></div>
                                     </div>
                                </div>`;
                    break;
                }

                return `<div ${id} class="token carnicon ${cl} ${ad}"></div>`;
            },

            makerune:function (dayornight) {
                return `<div class="token token_rune ${dayornight}"></div>`;
            },

            makeInlineIcon:function (classes) {
                return `<div class="inline carnicon ${classes}"></div>`;
            },

            makeCardBack:function (dayornight) {
                return `<div class="card back ${dayornight}"></div>`;
            },

            makeCard:function (card) {
              const cardinfo=this.cardslib[card.type];
              const ingredient = this.ingredientIdToText(cardinfo.ingredient);
              let adcls='';

              let smallingredient=`<div class="carnicon square">
                    <div class="carnicon ${ingredient}"></div>
                </div>`;

              if (cardinfo.value==2) smallingredient=smallingredient.repeat(2);

                let topicons='';

                if (cardinfo.cost!="0") {
                    topicons=this.costToIcons(cardinfo.cost);
                } else {
                    adcls="basic";
                }


                let points=this.pointsToIcons(cardinfo.points);

                return `
                   <div id="card_${card.id}" class="card ${ingredient} ${adcls}" data-type="${card.type}"  data-value="${cardinfo.value}">
                        <div class="topicons">${topicons}</div>
                        <div class="reminder">${smallingredient}</div>
                        <div class="points">${points}</div>
                   </div>
              `
            },

            makeLogCard:function (card) {
              let chtm=this.makeCard(card);
              const tmpid=this.getRandomId();
              chtm=chtm.replaceAll('id="','id="'+tmpid+'_');
              return '<div class="logcenter">'+chtm+'</div>';
            },
            makeLogRuneFlip:function (type) {
                const fromtype = type=="1" ? "night" : "day";
                const totype = type=="2" ? "night" : "day";

              let chtm=this.makerune(fromtype)+'<div class="logarrow">⮕</div>'+this.makerune(totype);
              return '<div class="logcenter">'+chtm+'</div>';
            },
            makeLogRunesTaken:function (type,nb) {
                const fromtype = type=="1" ? "day" : "night";

              let chtm=this.makerune(fromtype).repeat(nb);
              return '<div class="logcenter">'+chtm+'</div>';
            },
            makeLogIngredient:function (type) {
                const ingredient = this.ingredientIdToText(type);
              let chtm=
             `<div class="token token_ingredient"">
                <div class="carnicon square">
                     <div class="carnicon ${ingredient}"></div>
                 </div>
             </div>`;
              return '<div class="logcenter">'+chtm+'</div>';
            },

            makeHolder:function (plid,column) {
                const ingredient=this.ingredientIdToText(column);
                return `<div class="holder_group"><div id="holder_${column}_${plid}" class="card_holder ${ingredient}" data-column="${column}">
                </div><div id="tokenholder_${column}_${plid}" class="token_holder"></div></div> `;
            },

            makeMiniIngredientCounter:function (plid,ingredientId,nb) {
              return `<div class="mini_ingredient_counter">
                            <div id="ingcount_${plid}_${ingredientId}" class="ingredient_value">${nb}</div>
                            <div class="carnicon ${this.ingredientIdToText(ingredientId)}"></div>
                        </div>
                        `;
            },

            ingredientIdToText:function(id) {
              switch (parseInt(id)) {
                  case 1:return 'clover';
                  case 2:return 'flower';
                  case 3:return 'egg';
                  case 4:return 'honey';
                  case 5:return 'skull';
                  case 6:return 'butterfly';
                  case 7:return 'berry';
                  case 8:return 'mushroom';
                  case 9:return 'salt';
              }
            },
            ingredientCarToText:function(car) {
              switch (car) {
                  case 'C':return 'clover';
                  case 'F':return 'flower';
                  case 'E':return 'egg';
                  case 'H':return 'honey';
                  case 'S':return 'skull';
                  case 'U':return 'butterfly';
                  case 'B':return 'berry';
                  case 'M':return 'mushroom';
                  case '?':return 'salt';
              }
            },

            costToIcons:function (cost) {
                //      define('CT_LETTRE_MOON_FLIP'        , 'MF' );
                // define('CT_LETTRE_MOON_TO_RESERVE'   , 'MR' );
                // define('CT_LETTRE_SUN_FLIP'         , 'SF' );
                // define('CT_LETTRE_SUN_TO_RESERVE'    , 'SR' );
              let entries=cost.split(';');
              let icons='';
              for (let entry of entries) {
                  let cl="";
                  switch (entry) {
                      case 'MR':cl='runepower_night_discard';break;
                      case 'MF':cl='runepower_night_flip';break;
                      case 'SR':cl='runepower_day_discard';break;
                      case 'SF':cl='runepower_day_flip';break;
                  }

                  icons=icons+`<div class="carnicon ${cl}"></div>`;
              }
              return icons;
            },
            costToText:function (cost) {
                //      define('CT_LETTRE_MOON_FLIP'        , 'MF' );
                // define('CT_LETTRE_MOON_TO_RESERVE'   , 'MR' );
                // define('CT_LETTRE_SUN_FLIP'         , 'SF' );
                // define('CT_LETTRE_SUN_TO_RESERVE'    , 'SR' );
              let entries=cost.split(';');
              let txt='';
              let nbdiscard=0;
              let nbflip=0;
              for (let entry of entries) {
                  let cl="";
                  switch (entry) {
                      case 'MR':nbdiscard++;break;
                      case 'MF':nbflip++;break;
                      case 'SR':nbdiscard++;break;
                      case 'SF':nbflip++;break;
                  }

              }
              if (nbflip>0) {
                    txt=txt+_('Flip %n rune(s)').replace('%n',nbflip)+'</br>';
              }
              if (nbdiscard>0) {
                    txt=txt+_('Discard %n rune(s)').replace('%n',nbdiscard)+'</br>';
              }

              return txt;
            },

            pointsToIcons:function (points) {
                //      define('CT_LETTRE_MOON_FLIP'        , 'MF' );
                // define('CT_LETTRE_MOON_TO_RESERVE'   , 'MR' );
                // define('CT_LETTRE_SUN_FLIP'         , 'SF' );
                // define('CT_LETTRE_SUN_TO_RESERVE'    , 'SR' );
                let entries=points.split(';');
                let icons='';
                if (points=='') return '';
                for (let entry of entries) {
                    let ad="";

                    if (entry.includes(":")) {
                        const elems= entry.split(':');
                        for (let car of elems[0]) {
                            let cl = this.ingredientCarToText(car);
                            ad = ad + `<div class="carnicon ${cl}"></div>`;
                        }

                        ad = ad + `<div class="carnicon points">${elems[1]}</div>`;
                    } else {
                        //points
                        ad=`<div class="carnicon points">${entry}</div>`;
                    }

                    icons=icons+`<div class=pointsentry>${ad}</div>`

                }
                return icons;
            },
            pointsToText:function (points,cardingredient) {
                //      define('CT_LETTRE_MOON_FLIP'        , 'MF' );
                // define('CT_LETTRE_MOON_TO_RESERVE'   , 'MR' );
                // define('CT_LETTRE_SUN_FLIP'         , 'SF' );
                // define('CT_LETTRE_SUN_TO_RESERVE'    , 'SR' );
                let entries=points.split(';');
                let txt='';
                if (points=='') return '';
                for (let entry of entries) {
                    let ad="";
                    let unique=0;

                    if (entry.includes(":")) {
                        const elems= entry.split(':');
                        let nb=0;
                        for (let car of elems[0]) {
                            unique=car;
                            let cl = this.ingredientCarToText(car);
                            ad = ad + `<div class="carnicon ${cl}"></div>`;
                            nb++;
                        }


                        if (nb==1) {
                            if (this.ingredientCarToText(unique)==this.ingredientIdToText(cardingredient)) {
                                txt=txt+_('Gain %x point(s) for each %e, including this card.').replace('%x',elems[1]).replace('%e',ad)+'</br>';

                            } else {
                                txt=txt+_('Gain %x point(s) for each %e.').replace('%x',elems[1]).replace('%e',ad)+'</br>';

                            }
                        } else {
                            txt=txt+_('Gain %x point(s) for each set of %e').replace('%n',nb).replace('%x',elems[1]).replace('%e',ad)+'</br>';
                        }

                    } else {
                        //points
                        txt=txt+_('Gain %x points').replace('%x',entry)+'</br>';
                    }


                }
                return txt;
            },

            makeEndOfGameBanner: function (lastremain) {
                let txt='';
                if (lastremain=="1") txt=_('THIS IS THE LAST TURN');
                if (lastremain=="2") txt=_('NEXT TURN WILL BE LAST');

                //  return '<div id="end_of_game_banner" class="end_of_game_banner">'+_('This is the last turn !')+'</div>'
                return `<div id="end_of_game_banner">
                        <div class="eog_content">
                            <div class="eog_left"></div>
                            <div class="eog_middle">${_('A PLAYER HAS 11 CARDS - %s').replace('%s',txt)}</div>
                            <div class="eog_right"></div>
                        </div>
                    </div>
                    `
            },

            placeHtml: function (htm, ondiv, relation = "last") {
                dojo.place(htm, ondiv, relation);
            },


            changeParent: function (child_id, newParent_id) {
                //  this.MAIN.log("changeParent : " + child_id + " to " + newParent_id);
                let el = document.getElementById(child_id);
                document.getElementById(newParent_id).appendChild(el);
            },

            nodeParent:function (node_id) {
                return $(node_id).parentNode.id;
            },

            addStyle:function (node_id,style,value) {
                dojo.style(node_id,style,value);
            },

            setCssVariable:function (node_id,variable,value) {
                $(node_id).style.setProperty("--"+variable, value);
            },

            makeButton:function (id,text,color) {
                let htm='<a href="#" class="action-button bgabutton bgabutton_'+color+'" onclick="return false;" id="'+id+'">'+text+'</a>';
                return htm;
            },


            changeHeaderMessage:function (txt) {
                this.MAIN.statusBar.setTitle(txt);
            },

            updateTitle:function (search,replace) {
                $('pagemaintitletext').innerHTML=$('pagemaintitletext').innerHTML.replace(search,replace);
            },


            makeScoreButton:function (id) {
                return '<div id="'+id+'" class="dcs_button dcs_toggle fa fa-table fa-2x"></div>';
            },

            makeVideoCover:function(id,src) {
                return '<video id="'+id+'" class="d_covervideo" autoplay loop muted><source src="'+g_gamethemeurl+'/img/'+src+'" type="video/mp4"></video>';
            },

            makeGifCover:function(id,src) {
                return '<img id="'+id+'" class="d_covergif" src="'+g_gamethemeurl+'/img/'+src+'"></img>';
            },
            makeBurst:function (id,cl,kind) {
                if (this.uniqueAnimationSrc !== undefined) {
                    URL.revokeObjectURL(this.uniqueAnimationSrc)
                }
                this.uniqueAnimationSrc = URL.createObjectURL(this.cachedAnimationBlob[kind+'.gif']);
                return '<div id="burst_'+id+'" class="'+cl+' burst"><img id="img_burst_'+id+'" src="'+this.uniqueAnimationSrc+'"></div>';
                //return '<div id="burst_'+id+'" class="'+cl+' burst"><img id="img_burst_'+id+'" src="'+g_gamethemeurl+'/img/'+kind+'.gif"></div>';
            },
            getRandomId:function () {
              return 'tmp_'+Math.floor(Math.random()*100000000);
            },

            syncMiniBoard:function (plid) {
            //  let htm=$("plcards_"+plid).outerHTML;
             // htm= htm.replaceAll('id="','id="mb_');
           //   this.MAIN.destroyIfExists('mb_plcards_'+plid);
            //  this.placeHtml(htm,'player_panel_content_'+this.plcolors[plid]);
            },

            insertFakeScore:function (plid) {
              this.placeHtml('<span id="player_score_alt_'+plid+'" class="player_score_value">0</span>','player_score_'+plid,'after');
              $('player_score_'+plid).style.setProperty('display','none');

            },

            makeFlyingPoints:function (id,points) {
                return '<div id="' + id + '" class="flyingpoints">+'+points+'<i class="fa fa-star"</i></div>';
            },
            decorateMiniBoard: function (plid) {
                this.setCssVariable('overall_player_board_'+plid,'plcolor','#'+this.plcolors[plid]);
            },
            makeSVGArrow:function (plid) {

                return '<svg width="100%" height="100%" viewBox="0 0 800 505" version="1.1" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" xml:space="preserve" xmlns:serif="http://www.serif.com/" style="fill-rule:evenodd;clip-rule:evenodd;stroke-linejoin:round;stroke-miterlimit:2;">'
                 +'<g id="curved_arrow" transform="matrix(-1,0,0,1,800,-144)">'
                 +'<path fill="#'+this.plcolors[plid]+'" d="M788.394,404.195C772.921,388.719 747.831,388.719 732.352,404.195L639.525,497.02C624.015,339.089 507.035,202.708 343.633,170.205C223.359,146.283 99.316,183.428 11.825,269.571C-3.77,284.928 -3.965,310.018 11.389,325.613C26.746,341.208 51.836,341.403 67.428,326.046C136.194,258.34 233.663,229.145 328.168,247.939C457.262,273.618 549.482,381.821 560.837,506.784L458.24,404.187C442.767,388.714 417.674,388.711 402.198,404.19C386.722,419.666 386.722,444.756 402.198,460.232L567.275,625.309C575.013,633.047 585.155,636.915 595.295,636.915C605.434,636.915 615.579,633.047 623.317,625.309L788.389,460.24C803.87,444.764 803.87,419.671 788.394,404.195Z" style="fill-rule:nonzero;"/>'
                +'</g>'
                 +'</svg>';
            },
            makeMiniBoard:function (plid) {

                let handHtm='<div class="grp_stock">' +
                    ' <div id="counter_hand_'+plid+'" class="counter_hand">2</div>\n' +
                    '<div class="hand_symbol">\n' +
                    '            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 296.664 296.664">\n' +
                    '              <path d="M 58.355,226.748 V 69.414 c 0,-1.709 0.294,-3.391 0.526,-5.039 L 13.778,79.057 C 3.316,82.455 -2.42,93.797 0.979,104.258 l 48.639,149.633 c 2.738,8.428 10.639,13.816 19.075,13.816 2.035,0 4.109,-0.315 6.143,-0.975 l 12.796,-4.211 C 71.066,259.213 58.355,244.242 58.355,226.748 Z"></path>\n' +
                    '              <path d="M 91.098,203.275 139.715,53.673 c 0.491,-1.512 1.078,-3.342 1.746,-4.342 H 94.688 c -11,0 -20.333,9.082 -20.333,20.082 v 157.334 c 0,11 9.333,20.584 20.333,20.584 h 15.969 C 94.061,239.332 85.361,220.932 91.098,203.275 Z"></path>\n' +
                    '              <path d="M 282.848,79.057 180.134,45.684 c -2.034,-0.662 -4.102,-0.975 -6.138,-0.975 -8.436,0 -16.326,5.387 -19.064,13.814 l -48.617,149.633 c -3.399,10.463 2.379,21.803 12.841,25.203 l 102.713,33.373 c 2.034,0.66 4.102,0.975 6.138,0.975 8.436,0 16.326,-5.389 19.064,-13.816 L 295.689,104.258 C 299.088,93.797 293.31,82.455 282.848,79.057 Z"></path>\n' +
                    '            </svg>\n' +

                    '          </div>' +
                    '</div>';

                let tableauhtm='<div class="grp_stock"><div id="counter_stock_'+plid+'" class="counter_hand">2</div><i class="fa fa-level-down" aria-hidden="true"></i><div class="rectangle_card"></div></div>';

                return '<div id="miniboard_'+plid+'" class="miniboard">'+handHtm+tableauhtm+'</div>' +
                    '<div class="minirow"></div>'
                   + '<div id="minirunes_'+plid+'" class="minirow"></div>'
                   + '<div id="miniingredients_'+plid+'" class="minirow miniingredients"></div>';

            },

            makeTooltip:function (token_id,altid="") {
                if (!this.MAIN.nodeExists(token_id)) return;
                this.MAIN.addTooltipHtml(token_id,this.makeTooltipContent(token_id), 500);
               // this.placeHtml(this.makeTooltipContent(token_id),'opp_zone');
            },

            makeTooltipContent:function (token_id,altid="") {
              let originalhtm = $(token_id).outerHTML.replace('id="','id="tt'+altid+'_');
              let tthtm = '<div class="tt_outer">'
                  +'<div class="tt_image">'+originalhtm+'</div>'
                  +'<div class="tt_text">'+this.getTtText(token_id)+'</div>'
                +'</div>';

                return tthtm;
            },

            getTtText:function (token_id) {
                const type=token_id.startsWith('card_') ? 'card' : token_id.startsWith('rune_') ? 'rune' : 'token';


                let title="";
                let rules="";
                let title2="";
                let rules2="";
                let title3="";
                let rules3="";

                switch (type) {
                    case 'token':
                        if (token_id.startsWith('bonusingredient_')) {
                            const ingredientn = $(token_id).dataset.ingredient;
                            title3=_('Bonus Ingredient');
                            rules3=_("At the end of the game, this counts as 1 extra Ingredient of the type shown.");
                        }
                        else if (dojo.hasClass(token_id,'token_fp')) {
                            title=_('Ancestor token');
                            rules=_("The game plays clockwise, starting with the Ancestor.");

                            title2=_('End of the game');
                            rules2=_("The end of the game is triggered as soon as one player plays their 11th card. Finish the current turn (until the person to the right of the Ancestor), then take a final turn..");
                        }
                        else if (dojo.hasClass(token_id,'token_sickle')) {
                            title=_('Sickle');
                            rules=_("At any time on your turn, in addition to your 2 actions, you may discard a Sickle to discard the 4 Day or Night Ingredients in the center of the table and reveal 4 new Ingredients from the corresponding deck.");


                        }
                        else if (dojo.hasClass(token_id,'token_padlock')) {
                            title=_('Padlock');
                            rules=_("Locks this rune slot. When your counter reaches the 4th and 8th level, remove a Padlock from your board.");


                        }
                        break;
                    case 'card':

                        const card_id= parseInt(token_id.replace('card_',''));
                        const card_type=$('card_'+card_id).dataset.type;
                        const cardinfo=this.cardslib[card_type];
                        const ingredient = this.ingredientIdToText(cardinfo.ingredient);

                        let smallingredient=`<div class="carnicon square">
                                <div class="carnicon ${ingredient}"></div>
                            </div>`;

                        if (cardinfo.value==2) smallingredient=smallingredient.repeat(2);

                        let topicons='';
                        let textrunes='';
                        if (cardinfo.cost!="0") {
                            topicons=this.costToIcons(cardinfo.cost);
                            textrunes=this.costToText(cardinfo.cost);
                        }
                        let points=this.pointsToIcons(cardinfo.points);

                        title=_('Cost');
                        rules=`<div class="topicons">${topicons}</div>
                                <div class="info">${textrunes}</div>`;

                        title2=_('');

                        rules2= `
                                <div class="points">${points}</div>
                        `;

                        title3=_('Description of points');
                        rules3=this.pointsToText(cardinfo.points,cardinfo.ingredient)

                        if (cardinfo.ingredient==9) {
                            title3=_('Salt');
                            rules3=_("Salt is a Wild Ingredient. When you play a Salt card, stack it on a card already played in front of you. At the end of the game, the Salt counts as 1 extra Ingredient of this type.");
                        }
                        if (cardinfo.value==2) {
                            title3=_('Double card');
                            rules3=_("At the end of the game, double cards count as 2 Ingredients of the type shown.");
                        }


                        break;
                }

                let htm = '<div class="tt_tile">'+title+'</div>'
                +'<div class="tt_rules">'+rules+'</div>';
                if (title2!="") {
                    htm = htm+ '<div class="tt_tile smaller">'+title2+'</div>'
                        +'<div class="tt_rules">'+rules2+'</div>';
                }
                if (title3!="") {
                    htm = htm+ '<div class="tt_tile smaller">'+title3+'</div>'
                        +'<div class="tt_rules">'+rules3+'</div>';
                }
                return htm;
            },

            makeFlippableCard:function (flip_id,fronthtm,backhtm) {
                let fliphtm='<div id="'+flip_id+'" class="d_cardflipper">'
                    +'<div class="d_flipping_inner">'
                    +'<div class="d_flipping_cardback d_flipping_card">'+backhtm+'</div>'
                    +'<div class="d_flipping_cardfront d_flipping_card">'+fronthtm+'</div>'
                    +'</div></div>';
                return fliphtm;
            },

            makeFlippableRune:function (flip_id,fronthtm,backhtm) {
                let fliphtm='<div id="'+flip_id+'" class="d_cardflipper rune_flipper rune">'
                    +'<div class="d_flipping_inner">'
                    +'<div class="d_flipping_cardback d_flipping_card">'+backhtm+'</div>'
                    +'<div class="d_flipping_cardfront d_flipping_card">'+fronthtm+'</div>'
                    +'</div></div>';
                return fliphtm;
            },

            makeTokenCounter:function (id) {
                return '<div id="'+id+'" class="token_counter" data-value="0"></div>';
            },

            makeInlineSymbol:function (val,adclass="") {
                return '<div class="inline symbol val_'+val+' '+adclass+'"></div>';
            },



            showScoringTable:function(totals,final=false) {
                const mv = $("move_nbr").innerHTML;
                let finalhtm = "";

                const showFunc = (htm) => {
                    this.dlg = new ebg.popindialog();
                    this.dlg.create("score_dlg");
                    this.dlg.setTitle(_("Score Summary"));
                    this.dlg.setContent(htm+'<div class="ack_content"><div id="btn_ack" class="action-button bgabutton bgabutton_blue">'+_('Acknowledge')+'</div></div>');
                    this.dlg.show();


                };


                let mancheNbr=0;
                let roundslines='';
                let plScores=[];
                let plColummHtm=[];
                let plSortScore=[];

                for (let idx in totals) {
                    if (parseInt(totals[idx].nbManche)>mancheNbr) mancheNbr=parseInt(totals[idx].nbManche);
                    plScores[totals[idx].player_id+'_'+totals[idx].nbManche]=totals[idx].scoreManche;
                }

                for (let round=1;round<=mancheNbr;round++) {
                    roundslines= roundslines+'<div class="scorecell lheader">'+_("Round %i").replace('%i',round)+'</div>';
                }

                const tablehtm = `
                     <div id="scoretable">
                        <div class="scoreheader scorecol">
                              <div class="scorecell header player"></div>`
                    +roundslines
                    +`<div class="scorecell header total"><div class='vtext'>`+_('Total')+`</div></div>
                        </div>
                        %lines%
                      </div>`;

                let lines = "";
                for (let plid in this.gamedatas.players) {

                    const plcolor = this.plcolors[parseInt(plid)];
                    let pllines='';
                    let pltotal=0;
                    plColummHtm[parseInt(plid)]='';
                    for (let round=1;round<=mancheNbr;round++) {
                        const roundScore=plScores[plid+'_'+round] ?? 0;
                        pltotal=pltotal+parseInt(roundScore);
                        pllines= pllines+' <div class="scorecell score">'+roundScore+'</div>';
                    }
                    plColummHtm[parseInt(plid)] =
                        plColummHtm[parseInt(plid)] +
                        `
                        <div class="scorecol">
                              <div class="scorecell header name" style="color:#${plcolor};">${this.gamedatas.players[plid].name}</div>`
                        + pllines
                        + `<div   class="scorecell score header total">`+pltotal+`</div>
                        </div>`


                    plSortScore.push({plid:plid,score:pltotal});
                }

                plSortScore.sort((a,b)=>{
                    return a.score>b.score ? -1 : 1;
                });

                for (let idx in plSortScore) {
                    lines=lines+plColummHtm[parseInt(plSortScore[idx].plid)];
                }

                finalhtm = tablehtm.replace("%lines%", lines);
                if(final) return finalhtm;

                this.cachedScoreMoveNbr = mv;
                this.cachedScoreHtm = finalhtm;
                showFunc(finalhtm);


            },
        }

            /*Game specific*/
    });
