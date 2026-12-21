define([

    ],
    function () {
        return {
            setup: function (main, gamedatas) {
                this.MAIN = main;
                this.gamedatas = gamedatas;

                 this.sounds=[
                ];


                this.setupSounds();
                this.setupUIControls();
            },

            setupSounds:function () {
                const gamename=this.MAIN.game_name;
                const gamethemeurl =   dojoConfig.packages.find(entry => entry.name.includes('bgagame')).location;


                for (let sound of this.sounds) {
                    let htm=`<audio id="audiosrc_${gamename}_${sound}" src="${gamethemeurl}img/${gamename}_${sound}.mp3" preload="none" autobuffer></audio>
                                    <audio id="audiosrc_o_${gamename}_${sound}" src="${gamethemeurl}img/${gamename}_${sound}.ogg" preload="none" autobuffer></audio>`;
                    dojo.place(htm,'audiosources');
                }

            },

            setupUIControls:function () {
                const gamename=this.MAIN.game_name;
                this.MAIN.destroyIfExists('dcs_togglesound');
                let htm='<div id="dcs_togglesound" class="dcs_button dcs_toggle fa fa-volume-up fa-2x" data-value="1"></div>'
                dojo.place(htm,'dcs_buttons');

                $('dcs_togglesound').addEventListener("click", (event) => {
                    const target = event.target;
                    if ($('dcs_togglesound').dataset.value=="1") {
                        $('dcs_togglesound').dataset.value='0';
                        dojo.removeClass('dcs_togglesound',"fa-volume-up");
                        dojo.addClass('dcs_togglesound',"fa-volume-off");
                        localStorage.setItem(gamename+'.sound', '0');
                    } else {
                        $('dcs_togglesound').dataset.value='1';
                        dojo.removeClass('dcs_togglesound',"fa-volume-off");
                        dojo.addClass('dcs_togglesound',"fa-volume-up");
                        localStorage.setItem(gamename+'.sound', '1');
                    }
                });

                let value = localStorage.getItem(gamename+'.sound');
                if (value==undefined) value='1';
                $('dcs_togglesound').dataset.value=value;
                if (value==0) {
                    dojo.removeClass('dcs_togglesound',"fa-volume-up");
                    dojo.addClass('dcs_togglesound',"fa-volume-off");
                }

            },

            playsound:function (sound,delay=0) {
                if ($('dcs_togglesound').dataset.value=="0") return;

                if (this.MAIN.nodeExists('toggleSound_icon')) {
                    if ($('toggleSound_icon').classList.contains('fa-volume-off')) return;
                }
                const gamename=this.MAIN.game_name;

                this.MAIN.disableNextMoveSound();
                if (delay>0) {
                    setTimeout(() => {
                        playSound(gamename+'_'+sound);
                    }, delay);
                } else {
                    playSound(gamename+'_'+sound);
                }


            },
        }
    });