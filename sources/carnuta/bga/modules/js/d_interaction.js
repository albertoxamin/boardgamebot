define([

    ],
    function () {
        return {
            setup: function (main, gamedatas) {
                this.MAIN = main;
                this.gamedatas = gamedatas;

                //handles lifespans
                this.EXPIRES_ENDOFTURN=1;
                this.EXPIRES_NEVER=2;
                this.EXPIRES_ASAP=3;
                this.EXPIRES_ENDOFSTATE=4;

                //click handles
                this.handles_buttons=[];
                this.handles=[];
                this.handles[this.EXPIRES_ENDOFTURN]= [];
                this.handles[this.EXPIRES_NEVER]= [];
                this.handles[this.EXPIRES_ASAP]= [];
                this.handles[this.EXPIRES_ENDOFSTATE]= [];

                this.handleNames= {};

            },

             getRandomInt:function(min,max) {
                  return min+Math.floor(Math.random() * max);
             },
            clearHandles: function(TTL) {
                dojo.forEach(this.handles[TTL],dojo.disconnect);
            },

            //Called to store handle on nodelist calls
            addClickToNodeList: function(nodeList, addedClass, func,TTL) {
                var main = this;
                nodeList.forEach((node) =>{
                    if (addedClass != null)
                        dojo.addClass(node, addedClass);
                    this.addClickToDiv(node.id, func,TTL);
                });
            },
            addPermanentHoverToDiv:function (div,func) {
                let h=dojo.connect($(div), 'mouseover', this, func);
                this.handles[this.EXPIRES_NEVER].push(h);
                this.handleNames['div']={'handle':h,'TTL':this.EXPIRES_NEVER};
            },
            addPermanentClickToDiv:function(div,func) {
                this.addClickToDiv(div, func,this.EXPIRES_NEVER);
            },
            addClickToDiv:function(div,func,TTL) {
                if (!this.MAIN.nodeExists(div)) {
                    console.log('addclicktodiv : div not found : '+div);
                    return;
                }
                let h=dojo.connect($(div), 'onclick', this, func);
                this.handles[TTL].push(h);
                this.handleNames['div']={'handle':h,'TTL':TTL};
            },
            addClickToButton:function(div,func) {
                this.addClickToDiv(div, func,this.EXPIRES_ENDOFSTATE);
            },
            removeHandleFromDiv(div) {
                if (this.handleNames[div] != null) {
                    dojo.disconnect(this.handleNames[div].handle);
                    [this.EXPIRES_ENDOFSTATE,this.EXPIRES_NEVER,this.EXPIRES_ASAP,this.EXPIRES_ENDOFTURN].forEach((TTL)=> {
                        if (this.handles[TTL].indexOf(this.handleNames[div].handle)>-1) {
                            this.handles[TTL].splice(this.handles[TTL].indexOf(this.handleNames[div].handle),1);

                        }
                    });
                    delete this.handleNames[div];

                }
            },

            setAutoConfirmOnButton:function(button,seconds,txt) {
                //auto confirm

                if (this.notimer) return;

                $(button).insertAdjacentHTML('beforebegin','<span id="btn_pause_timer" class="bgabutton"><i class="fa fa-pause" aria-hidden="true"></i>\n</span>');

                this.addClickToDiv('btn_pause_timer', function() {

                    this.removeAutoConfirmOnButton(button,'Pass');
                },this.EXPIRES_ASAP);

                this.buttontimeout=seconds;
                if (this.iv) clearInterval( this.iv);

                this.iv= setInterval  ( ()=>{
                    if (!this.MAIN.nodeExists(button)) {
                        clearInterval( this.iv);
                        return;
                    } else {
                        if (this.buttontimeout<=0) {
                            clearInterval( this.iv);
                            $(button).click();
                        } else {
                            this.buttontimeout--;
                            $(button).innerHTML= txt.replace("%d",this.buttontimeout);
                        }
                    }
                }, 1000 );
            },

            removeAutoConfirmOnButton(button,txt) {
                this.MAIN.destroyIfExists('btn_pause_timer');
                $(button).innerHTML= txt;
                clearInterval( this.iv);
                if (this.iv) this.iv=null;
            }



        }
    });