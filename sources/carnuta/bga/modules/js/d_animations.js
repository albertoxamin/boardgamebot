define([

    ],
    function () {
        return {
            setup: function (main, gamedatas,templates,game,sound) {
                this.MAIN = main;
                this.gamedatas = gamedatas;
                this.templates = templates;
                this.game = game;
                this.sound=sound;
                this.slide_duration=800;


                this.animations = {};
                this.animations['moveup']=
                    {name:'moveup',duration:300,easing:'ease-in',
                        keyframes:`   
                     0% {
                            transform:translateY(0) scale(1);

                        }
                     100% {
                             transform:translateY(-35%) scale(1.3);
                        }
                    
                    `};
                this.animations['moveupselected']=
                    {name:'moveupselected',duration:300,easing:'ease-in',
                        keyframes:`   
                     0% {
                            transform:translateY(-10%);
                        }
                     100% {
                             transform:translateY(-35%);
                        }
                    
                    `};
                this.animations['movedown']=
                    {name:'movedown',duration:300,easing:'ease-in',
                        keyframes:`   
                     0% {
                            transform:translateY(-35%);
                        }
                     100% {
                             transform:translateY(0);
                        }
                    
                    `};
                this.animations['fadein']=
                    {name:'fadein',duration:600,easing:'ease-in',
                        keyframes:`   
                     0% {
                            opacity: 0;
                        }
                     100% {
                            opacity: 1;
                        }
                    
                    `};
                this.animations['fadeout']=
                    {name:'fadeout',duration:600,easing:'ease-in',
                        keyframes:`   
                         0% {
                                opacity: 1;
                            }
                         100% {
                                opacity: 0;
                            }
                    `};
                this.animations['fadeout_movedown']=
                    {name:'fadeout_movedown',duration:800,easing:'ease-in',
                        keyframes:`   
                         0% {
                               opacity: 1;
                               transform:translateY(0%);
                            }
                         100% {
                                opacity: 0;
                                transform:translateY(100%);
                            }
                    `};
                this.animations['fadein_moveup']=
                    {name:'fadein_moveup',duration:800,easing:'ease-in',
                        keyframes:`   
                         0% {
                                opacity: 0;
                                transform:translateY(100%);
                            }
                         100% {
                               opacity: 1;
                               transform:translateY(0%);

                            }
                    `};
                this.animations['flipout']=
                    {name:'flipout',duration:500,easing:'ease-in',
                        keyframes:`   
                         0% {
                               transform:rotateY(0deg);
                              
                            }
                         100% {
                              transform:rotateY(90deg);
                            }
                    `};
                this.animations['flipin']=
                    {name:'flipin',duration:500,easing:'ease-out',
                        keyframes:`   
                         0% {
                               transform:rotateY(90deg);
                            }
                         100% {
                              transform:rotateY(0deg);
                            }
                    `};
                this.animations['small_tingle'] =
                    {
                        name: 'small_tingle', duration: 800, easing: 'ease-in',
                        keyframes: `   
                         0% {
                               color:white;            
                               transform:scale(1);
                            }
                         80% {
                               color:red;
                               transform:scale(1.1);
                            }
                         100% {
                               color:white;
                               transform:scale(1);

                            }
                    `
                    };
                this.animations['big_tingle'] =
                    {
                        name: 'big_tingle', duration: 800, easing: 'ease-in',
                        keyframes: `   
                         0% {     
                               transform:scale(1);
                            }
                         80% {
                               transform:scale(1.8) translateY(-25%);
                            }
                         100% {
                               transform:scale(1);

                            }
                    `
                    };
                this.animations['grow_disappear']=
                    {name:'grow_disappear',duration:600,easing:'ease-in',
                        keyframes:`   
                         0% {
                               transform:scale(1);
                            }
                         20% {
                               transform:scale(1.1);
                            }
                         100% {
                               transform:scale(0);

                            }
                    `};
                this.animations['grow_appear']=
                    {name:'grow_appear',duration:600,easing:'ease-in',
                        keyframes:`   
                         0% {
                               transform:scale(0);
                            }
                         80% {
                               transform:scale(1.1);
                            }
                         100% {
                               transform:scale(1);

                            }
                    `};
                this.animations['shadow_out']=
                    {name:'shadow_out',duration:400,easing:'ease-in',
                        keyframes:`   
                         0% {
                               background-color: rgba(103, 103, 103, 0.6);
                            }
                         100% {
                              background-color: rgba(103, 103, 103, 0);
                            }
                    `};
                this.animations['shadow_in']=
                    {name:'shadow_in',duration:400,easing:'ease-in',
                        keyframes:`   
                         0% {
                               background-color: rgba(103, 103, 103, 0);
                            }
                         100% {
                              background-color: rgba(103, 103, 103, 0.6);
                            }
                    `};
                this.animations['white_splash']=
                    {name:'white_splash',duration:700,easing:'ease-in',
                        keyframes:`   
                         0% {
                                  background-color: rgba(255, 255, 255, 0);

                            }
                         70% {
                                  background-color: rgba(255, 255, 255, 100);

                            }
                         100% {
                                  background-color: rgba(255, 255, 255, 0);

                            }
                    `};
                this.animations['stretchup']=
                    {name:'stretchup',duration:600,easing:'ease-in',
                        keyframes:`   
                         0% {
                                  transform:scaleY(0);
                            }
                         100% {
                                 transform:scaleY(1);

                            }
                    `};
                this.animations['stretchup_faster']=
                    {name:'stretchup_faster',duration:300,easing:'ease-in',
                        keyframes:`   
                         0% {
                                  transform:scaleY(0);
                            }
                         100% {
                                 transform:scaleY(1);

                            }
                    `};
                this.animations['compressvertical']=
                    {name:'compressvertical',duration:400,easing:'ease-in',
                        keyframes:`   
                         0% {
                                  transform:scaleX(1);
                            }
                         100% {
                                 transform:scaleX(0);

                            }
                    `};
                this.animations['stretchvertical']=
                    {name:'stretchvertical',duration:400,easing:'ease-in',
                        keyframes:`   
                         0% {
                                  transform:scaleX(0);
                            }
                         100% {
                                 transform:scaleX(1);

                            }
                    `};
                this.animations['qmoveright']=
                    {name:'qmoveright',duration:400,easing:'ease-in',
                        keyframes:`   
                         0% {
                                  transform:translateX(0);
                            }
                         100% {
                                  transform:translateX(167%);

                            }
                    `};
                this.animations['qmoveleft']=
                    {name:'qmoveleft',duration:400,easing:'ease-in',
                        keyframes:`   
                         0% {
                                  transform:translateX(0);
                            }
                         100% {
                                  transform:translateX(-167%);

                            }
                    `};
                this.animations['goaway']=
                    {name:'goaway',duration:500,easing:'ease-in',
                        keyframes:`   
                         0% {
                                  transform:scaleX(1) scaleY(1);
                            }
                         60% {
                                   transform:scaleX(0.9) scaleY(0.2);

                            }
                          80% {
                                   transform:scaleX(0.2) scaleY(0.2);
                                   border-radius:50%;
                        
                            }
                            100% {
                                transform:scaleX(0) scaleY(0);
                                border-radius:50%;
                            }
                    `};
                this.animations['zoom_shake']=
                    {name:'zoom_shake',duration:1000,easing:'ease-out',
                        keyframes:`   
                         0% {
                                transform:scale(1);
                            }
                            100% {
                                transform:scale(1.4);

                            }
                    `};
                this.animations['unzoom_shake']=
                    {name:'unzoom_shake',duration:300,easing:'ease-out',
                        keyframes:`   
                         0% {
                                transform:scale(1.4);
                            }
                            100% {
                                transform:scale(1);

                            }
                    `};
                this.animations['shakewhite']=
                    {name:'shakewhite',duration:1000,easing:'ease-out',
                        keyframes:`   
                         0% {
                                   transform:scale(1);
                                  background-color:white;
                                  opacity:0;
                            }

                        100% {
                        
                                   transform:scale(1.4);
                                  background-color:white;
                                  opacity:1;
                            }
                    `};
                this.animations['unshakewhite']=
                    {name:'unshakewhite',duration:300,easing:'ease-out',
                        keyframes:`   
                         0% {
                                  transform:scale(1.4);
                                  background-color:white;
                                  opacity:1;

                            }

                        100% {
                                   transform:scale(1);
                                  background-color:white;
                                  opacity:0;

                            }
                    `};
                this.animations['popout'] =
                    {
                        name: 'popout', duration: 1000, easing: 'ease-in-out',
                        keyframes: `   
                         0% {     
                               transform:translateY(0);
                               z-index:3;
                            }
                         30% {
                               transform:translateY(-350%);
                                z-index:3;
                                opacity:1;
                            }
                         100% {
                              transform:translateY(3000%);
                               z-index:3;
                               opacity:0;
                            }
                    `
                    };
                this.animations['cantplay'] =
                    {
                        name: 'cantplay', duration: 600, easing: 'ease-in',
                        keyframes: `   
                         0% {     
                               transform:translateX(0);
                               z-index:3;
                            }
                         10% {
                               transform:translateX(-15%);
                                z-index:3;
                            }
                         20% {
                               transform:translateX(15%);
                                z-index:3;
                            }
                         30% {
                               transform:translateX(-12%);
                                z-index:3;
                            }
                         40% {
                               transform:translateX(12%);
                                z-index:3;
                            }
                         50% {
                               transform:translateX(-8%);
                                z-index:3;
                            }
                         60% {
                               transform:translateX(8%);
                                z-index:3;
                            }
                         70% {
                               transform:translateX(-8%);
                                z-index:3;
                            }
                         80% {
                               transform:translateX(8%);
                                z-index:3;
                            } 
                         90% {
                               transform:translateX(-5%);
                                z-index:3;
                            }
                         100% {
                               transform:translateX(0%);
                                z-index:3;
                            }                                                       
                    `
                    };
                this.animations['grow_appear_rot']=
                    {name:'grow_appear_rot',duration:1000,easing:'ease-in',
                        keyframes:`   
                         0% {
                               transform:scale(0) rotate(-720deg);
                            }
                         80% {
                               transform:scale(1.1) rotate(0deg);
                            }
                         100% {
                               transform:scale(1);
                            }
                    `};
                this.animations['squeezefast'] =
                    {
                        name: 'squeezefast', duration: 300, easing: 'ease-in-out',
                        keyframes: `   
                         0% {     
                               transform:scaleX(1) scaleY(1);
                            }
                         20% {
                                transform:scaleX(1.2) scaleY(0.8);
                            }
                         80% {
                                transform:scaleX(0.8) scaleY(1.2);
                            }
                         100% {
                                transform:scaleX(1) scaleY(1);
                            }

                    `
                    };
                this.animations['killping'] =
                    {
                        name: 'killping', duration: 1000, easing: 'ease-in',
                        keyframes: `   
                         0% {     
                               transform:rotate(0);
                            
                            }
                         60% {
                                transform:rotate(90deg) scaleY(0.7);
                            }
                         100% {
                                transform:rotate(90deg) scaleY(1);
                            }
                    `
                    };
                this.addAnimationsToDocument(this.animations);

            },

            destroyToken:function (token_id) {
                return this.moveToken(token_id,'somewhere_else').then(()=>{
                    this.MAIN.destroyIfExists(token_id);
                });
            },

            flipRune:function(rune_div) {
                let original_htm = $(rune_div).outerHTML;

                let final_cl=dojo.hasClass(rune_div,'day') ? 'night' : 'day';
                let backhtm=  this.templates.makerune(final_cl);

                const flip_id='flipper_'+this.templates.getRandomId();
                let fliphtm= this.templates.makeFlippableRune(flip_id,backhtm,original_htm);
                dojo.place(fliphtm,rune_div,'replace');


                let p=this.wait(50);
                p=p.then(()=>{
                    dojo.addClass(flip_id,'moved_up');
                    return this.wait(200);
                });
                p=p.then(()=>{
                    dojo.addClass(flip_id,'d_flipped');
                    return this.wait(450);
                });
                p=p.then(()=>{
                    dojo.removeClass(flip_id,'moved_up');
                    return this.wait(450);
                });
                p=p.then(()=>{
                    dojo.place(original_htm,flip_id,'replace');
                    dojo.removeClass(rune_div,'day');
                    dojo.removeClass(rune_div,'night');
                    dojo.addClass(rune_div,final_cl);
                });
                return p;
            },

            moveCard:function (card_id,dest,duration) {

                dojo.removeClass(card_id,'selected');
                dojo.removeClass(card_id,'canselect');
                dojo.addClass(card_id,'topmost');

                let original_htm = $(card_id).outerHTML;
                let ghostitemhtm=original_htm.replace('id="','id="ghost_');

                this.templates.placeHtml(ghostitemhtm,dest);
                this.templates.placeHtml('<div id="ghost_from_'+card_id+'" class="ghost_from">'+original_htm+'</div>',card_id,'replace');

                dojo.addClass('ghost_'+card_id,'ghostcontainer');

                if (dest==="somewhere_else") {
                    dojo.addClass(card_id,'anim_movefadeout');
                }
                let p= this.moveItem(card_id,'ghost_'+card_id,600);
                return p.then(()=>{

                    dojo.place(original_htm,'ghost_'+card_id,'replace');
                    this.MAIN.destroyIfExists('ghost_from_'+card_id);
                    if (dest==="somewhere_else") {
                        this.MAIN.destroyIfExists(card_id);
                    } else {

                        dojo.removeClass(card_id,'topmost');
                        this.templates.makeTooltip(card_id);
                    }

                });
            },



            moveToken(token_id,dest) {
                dojo.removeClass(token_id,'selected');
                dojo.removeClass(token_id,'canselect');
                dojo.addClass(token_id,'topmost');

                let original_htm = $(token_id).outerHTML;
                let ghostitemhtm=original_htm.replace('id="','id="ghost_');
                this.templates.placeHtml(ghostitemhtm,dest);
                this.templates.placeHtml('<div id="ghost_from_'+token_id+'" class="ghost_from">'+original_htm+'</div>',token_id,'replace');


                dojo.addClass('ghost_'+token_id,'ghostcontainer');
                if (dest==="somewhere_else") {
                    dojo.addClass(token_id,'anim_movefadeout');
                }
                 let p= this.moveItem(token_id,'ghost_'+token_id);
                return p.then(()=>{
                    dojo.place(original_htm,'ghost_'+token_id,'replace');
                    this.MAIN.destroyIfExists('ghost_from_'+token_id);
                    dojo.removeClass(token_id,'topmost');
                });
            },
            removePadlock:function (padlock_id) {
                const htm=this.templates.makeBurst('padlock','burst_padlock',"break_padlock");
                return  this.burst('padlock',htm,padlock_id);
            },
          removeSickle:function (sickle_id) {
                const htm=this.templates.makeBurst('sickle','burst_sickle',"break_sickle");
                return  this.burst('sickle',htm,sickle_id);
            },

            burst:function (burst_id,gif,dest) {
                    dojo.place(gif,dest);
                    dojo.addClass(dest,'bursting');
                    var imageUrl = $('img_burst_'+burst_id).src;
                     $('img_burst_'+burst_id).src = "";
                     $('img_burst_'+burst_id).src= imageUrl;
                    return this.wait(1500).then(()=>{
                        this.MAIN.destroyIfExists('burst_'+burst_id);
                    });
            },

            attachToParent: function (child_id, newParent_id) {
                //  this.MAIN.log("changeParent : " + child_id + " to " + newParent_id);
                let el = document.getElementById(child_id);
                document.getElementById(newParent_id).appendChild(el);
            },


            flipAndMoveCardTo:function(originaldiv,back_htm,dest){
                let original_htm = $(originaldiv).outerHTML;
               // let backhtm= '<div class="card card_back"></div>';
                let ghostcardhtm=original_htm.replace('id="','id="ghost_');


                const flip_id='flipper_'+this.templates.getRandomId();
                let fliphtm= this.templates.makeFlippableCard(flip_id,original_htm,back_htm);
                dojo.place(fliphtm,originaldiv,'replace');



                let p=this.wait(50);
                p=p.then(()=>{
                    this.templates.placeHtml(ghostcardhtm,dest);
                    dojo.addClass('ghost_'+originaldiv,'ghostcontainer');
                    return this.wait(50);
                });
                p=p.then(()=>{
                    dojo.addClass(flip_id,'d_flipped');
                    return this.wait(450);
                });
                p=p.then(()=>{
                    // dojo.addClass(flip_id,'d_flipped');
                    return  this.moveItem(flip_id,'ghost_'+originaldiv,600);

                });


                return p.then(()=>{
                    dojo.place(original_htm,'ghost_'+originaldiv,'replace');
                    this.templates.makeTooltip(originaldiv);

                });

            },

            flipAndMoveCardToDraw:function(originaldiv,fliphtm,finalfunc) {
                let original_htm = $(originaldiv).outerHTML;
                let anim='moveup';
                if (dojo.hasClass(originaldiv,'selected')) {
                    anim='moveupselected';
                }
                dojo.place(fliphtm,originaldiv,'replace');
                let p = this.playCssAnimation('cid_tmp_flippable',anim,()=>{
                    dojo.addClass('cid_tmp_flippable',"moved_up");
                },()=>{
                    //  dojo.addClass('cid_tmp_flippable',"moved_up");
                    dojo.addClass('cid_tmp_flippable','d_flipped');
                });


                let pa = p.then(()=>{
                    return this.wait(600);
                });
                let pb= pa.then(()=>{
                   return this.moveItem('cid_tmp_flippable','cfl_center_draw');
                });

                let pc = pb.then(()=>{
              //      dojo.place(original_htm,'cid_tmp_flippable','replace');
                    finalfunc();
                });

                return pc;
            },



            moveItemGroup:function (mv_lst,dest_id,from_div,duration=0) {


                if (mv_lst.length==0) return  this.getImmediatePromise();

                this.templates.placeHtml('<div id="grpmv" class="grp"></div>',from_div);

                for (let id of mv_lst) {

                    this.templates.changeParent(id,'grpmv');
                }


                let a= this.wait(5).then(()=>{
                    this.templates.placeHtml('<div id="target_grpmv" class="card transp"></div>',dest_id);
                })

                let p= a.then(()=>{ return this.slideToObjectAndAttach('grpmv','target_grpmv',undefined,undefined,undefined,false,duration);});
                return p.then(()=>{
                      this.templates.placeHtml($('grpmv').innerHTML,'target_grpmv','replace');
                });

            },

            moveItem:function (mv_id,dest_id,duration=0) {
                let p= this.getImmediatePromise();
                if (dest_id.startsWith('ghost_')) {
                    //   let p= this.phantomslide(mv_id,dest_id);
                    p = this.slideToObjectAndAttach(mv_id,dest_id,undefined,undefined,undefined,true);
                } else {
                    if (duration!=0) {
                        p= this.slideToObjectAndAttach(mv_id,dest_id,undefined,undefined,undefined,false,duration);
                    } else {
                        p= this.slideToObjectAndAttach(mv_id,dest_id);
                    }

                }

                return p;
            },

            popOutItem:function (mv_id) {
               return this.playCssAnimation(mv_id,'popout');

            },

            moveItemCenteredInFlex:function (mv_id,mv_htm,from_id,dest_id,attach,optional_animation="") {
                let htm='<div id="%a" style="display: flex;justify-content: center;align-items: center;position: absolute;width:100%;height:100%"><div id="%b"></div></div>';
                dojo.place(htm.replace("%a","danim_from").replace("%b","danim_from_inside"),from_id,"last");
                dojo.place(htm.replace("%a","danim_to").replace("%b","danim_to_inside"),dest_id,"last");

                dojo.place(mv_htm,'danim_from_inside');

                let geom = $(mv_id).getBoundingClientRect();
                dojo.style('danim_from_inside','width',geom.width+'px');
                dojo.style('danim_from_inside','height',geom.height+'px');
                dojo.style('danim_to_inside','width',geom.width+'px');
                dojo.style('danim_to_inside','height',geom.height+'px');



                let pa = this.getImmediatePromise();
                if (optional_animation!="") {
                     pa = this.playCssAnimation('danim_from',optional_animation);
                }
                let p= pa.then(()=> {
                   return this.slideToObjectAndAttach(mv_id, 'danim_to_inside');
                });

                let pb = p.then(() => {
                    this.MAIN.destroyIfExists(mv_id);
                   this.MAIN.destroyIfExists("danim_from");
                    this.MAIN.destroyIfExists('danim_to');
                    if (attach) {
                        dojo.place(mv_htm,dest_id);
                    }
                });
                return pb;
            },



            addAnimationsToDocument:function(animations) {
                if ($('css_animations')) return;
                let head = document.getElementsByTagName('head')[0];
                let s = document.createElement('style');
                s.setAttribute('type', 'text/css');
                s.setAttribute('id','css_animations')
                let css = "";
                for (let idx of Object.keys(animations)) {

                    let anim=animations[idx];
                    css=css+'.anim_'+anim.name+' {\n';
                 //   css=css+' animation: key_anim_'+anim.name+' '+anim.duration+'ms '+anim.easing+';\n'
                    css = css + ' animation: key_anim_' + anim.name + ' calc(var(--localsetting_animationspeed) * ' + anim.duration/100 + 'ms) ' + anim.easing + ';\n'

                    css=css+'}\n';

                    css=css+'@keyframes key_anim_'+anim.name+' {\n';
                    css=css+anim.keyframes;
                    css=css+'}\n';
                }
                s.innerHTML=css;
                head.appendChild(s)
            },
            areAnimationsPlayed:function() {
               // if(this.MAIN.animated) return true;
                //    if(this.MAIN.instantaneousMode) return false;

                if (this.MAIN.bgaAnimationsActive()===false) {
                    return false;
                }
                if (document.hidden || document.visibilityState === 'hidden' ) return false;

                return true;
            },
            //"fake" promise, made to use as functional empty default
            getImmediatePromise:function(){
                return new Promise((resolve, reject) => {resolve();});
            },
            //return a timed promise
            wait:function(ms) {
                let factor =  $("ebd-body").dataset.localsetting_animationspeed ? parseFloat($("ebd-body").dataset.localsetting_animationspeed) : 100;
             //   let factor =
                ms =ms *(factor/ 100);
                return new Promise((resolve, reject) => {
                    setTimeout(() => resolve(), ms);
                });
            },
            purewait:function(ms) {
                return new Promise((resolve, reject) => {
                    setTimeout(() => resolve(), ms);
                });
            },
            /* Darhf's css animations as promise */
            //Adds css class on element, plays it, executes onEnd and removes css class
            //a promise is returned for easy chaining
            playCssAnimation:function(targetId,animationname,onStart,onEnd) {

                const animation =this.animations[animationname];
                return new Promise((resolve, reject) => {

                    let cssClass='anim_'+animation.name;
                    let timeoutId = null;
                    let resolvedOK=false;
                    let localCssAnimationCallback = (e) => {

                        if (e.animationName!='key_'+cssClass) {
                            //  console.log("+anim",animationname,"animation name intercepted ",e.animationName);
                            return;
                        }
                        resolvedOK=true;
                        $(targetId).removeEventListener('animationend', localCssAnimationCallback);
                        $(targetId).classList.remove(cssClass);
                        if (onEnd) onEnd();
                        this.MAIN.log('+anim',animationname,'resolved with callback');
                        resolve();
                    }

                    if (onStart) onStart();
                    $(targetId).addEventListener('animationend', localCssAnimationCallback);
                    dojo.addClass(targetId,cssClass);

                    this.MAIN.log('+anim',animationname,'starting playing');

                    //timeout security

                    timeoutId = setTimeout(() => {
                        if (resolvedOK) return;
                        if (this.MAIN.nodeExists(targetId)) {
                            $(targetId).removeEventListener('animationend', localCssAnimationCallback);
                            $(targetId).classList.remove(cssClass);
                        }

                        if (onEnd) onEnd();
                        this.MAIN.log('+anim',animationname,'resolved with timeout');
                        resolve();
                    } , animation.duration*1.5);


                });

            },


            //creates anchor in flex container
            moveToFlex:function (mv_id,dest_id) {
                let tmpId="d_temp_"+Math.random()*2500000;
                dojo.place('<div id="'+tmpId+'"><div>',dest_id);
                let p= this.slideToObjectAndAttach(mv_id,tmpId);
                //return p;

                return  p.then(()=>{
                    this.templates.changeParent(mv_id,dest_id);
                    this.MAIN.destroyIfExists(tmpId);
                });

            },


            //thoun's slide
            slideToObjectAndAttach:function(movingId, destinationId,  rotation = 0,posX=undefined, posY=undefined,phantom=false,duration=this.slide_duration) {
                const object =document.getElementById(movingId);
                const destination = document.getElementById(destinationId);
                const zoom = 1;

                if (destination.contains(object)) {
                   // this.MAIN.log('+slide : resolved because destination contains node');
                    return Promise.resolve(true);
                }

                return new Promise(resolve => {
                    if (phantom) {
                        this.changeParent(movingId,'game_play_area');
                    }
                    const originalZIndex = Number(object.style.zIndex);
                    object.style.zIndex = '25';

                    const objectCR = object.getBoundingClientRect();
                    const destinationCR = destination.getBoundingClientRect();

                    const deltaX = destinationCR.left - objectCR.left + (posX ?? 0) * zoom;
                    const deltaY = destinationCR.top - objectCR.top + (posY ?? 0) * zoom;

                    //When move ends
                    const attachToNewParent = () => {
                        object.style.top = posY !== undefined ? `${posY}px` : null;
                        object.style.left = posX !== undefined ? `${posX}px` : null;
                        object.style.position = (posX !== undefined || posY !== undefined) ? 'absolute' : null;
                        object.style.zIndex = originalZIndex ? ''+originalZIndex : null;
                        object.style.transform = rotation ? `rotate(${rotation}deg)` : null;
                        object.style.transition = null;
                        destination.appendChild(object);
                    }

                 //   if (false) {
                    if (!this.areAnimationsPlayed()) {
                        // if tab is not visible, we skip animation (else they could be delayed or cancelled by browser)
                        attachToNewParent();
                        resolve(true);
                    } else {
                        object.style.transition = 'transform '+duration+'ms ease-in';
                        object.style.transform = `translate(${deltaX / zoom}px, ${deltaY / zoom}px) rotate(${rotation}deg)`;
                        if (object.style.position!="absolute") object.style.position='relative';

                        let securityTimeoutId = null;

                        const transitionend = () => {
                            attachToNewParent();
                            object.removeEventListener('transitionend', transitionend);
                            object.removeEventListener('transitioncancel', transitionend);
                            this.MAIN.log('+slide : resolved with callback');
                            resolve(true);

                            if (securityTimeoutId) {
                                clearTimeout(securityTimeoutId);
                            }
                        };

                        object.addEventListener('transitionend', transitionend);
                        object.addEventListener('transitioncancel', transitionend);

                        // security check : if transition fails, we force tile to destination
                        securityTimeoutId = setTimeout(() => {

                            if (!destination.contains(object)) {
                                this.MAIN.log('+slide : resolved because of timeout');

                                attachToNewParent();
                                object.removeEventListener('transitionend', transitionend);
                                object.removeEventListener('transitioncancel', transitionend);
                                resolve(true);
                            }
                        }, duration*1.2);
                    }
                });
            },

            changeParent:function(mobile, new_parent, relation) {
                if (mobile === null) {
                    console.error('attachToNewParent: mobile obj is null');
                    return;
                }
                if (new_parent === null) {
                    console.error('attachToNewParent: new_parent is null');
                    return;
                }
                if (typeof mobile == 'string') {
                    mobile = $(mobile);
                }
                if (typeof new_parent == 'string') {
                    new_parent = $(new_parent);
                }
                if (typeof relation == 'undefined') {
                    relation = 'last';
                }
                var src = dojo.position(mobile);
                dojo.style(mobile, 'position', 'absolute');
                dojo.place(mobile, new_parent, relation);
                var tgt = dojo.position(mobile);
                var box = dojo.marginBox(mobile);
                var cbox = dojo.contentBox(mobile);
                var left = box.l + src.x - tgt.x;
                var top = box.t + src.y - tgt.y;
                this.positionObjectDirectly(mobile, left, top);
                box.l += box.w - cbox.w;
                box.t += box.h - cbox.h;
                return box;
            },

            positionObjectDirectly:function(mobileObj, x, y) {
                // do not remove this "dead" code some-how it makes difference
                dojo.style(mobileObj, 'left'); // bug? re-compute style
                // console.log("place " + x + "," + y);
                dojo.style(mobileObj, {
                    left: x + 'px',
                    top: y + 'px',
                });
                dojo.style(mobileObj, 'left'); // bug? re-compute style
            },


        }
    });