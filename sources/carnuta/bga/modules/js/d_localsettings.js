/*
interface LocalProp {
  key: string; //internal name and dataset ebd-body and css variable name
  label: string; // label : display label
  value?: string;
  range?: {
    //value can be any integer between values[0] and values[1] (like a slider)
    min: number;
    max: number;
    inc: number;
  };
  choice?: { [key: string]: string | boolean | number }; //value can be one of values[0..X] (like a dropdown)  it must be an object of {value1:label1,value2:label2,...}
  default?: boolean | string | number;
  ui?: "slider" | "checkbox" | undefined | null | false;
}

//sample call
const props=[{
    key:'card_size',
    label:_('card size'),
    range: {min:20,max:200,inc:10),
    default:100,
    ui:"slider",
  },
  {
    key:'map_size',
    label:_('Map size'),
    range: {min:20,max:200,inc:10),
    default:100,
    ui:"slider",
  },
  {
    key: 'smallobjectives',
    label: _('Smaller objective cards'),
    choice: { smaller: true },
    default: false,
    ui: "checkbox",
    },
    {
    key: 'objectivesloc',
    label: _('Objectives location'),
    choice: { 0:_("Top"),1:_("Bottom") },
    default: 0,
    onChange:(val)=>{
        if (val==0) dtemplates.changeParent('objectives','objective_hold_top');
        else dtemplates.changeParent('objectives','objective_hold_bottom');
  },
},];

    dlocalsettings.preparesettings("current_player_board");
    dlocalsettings.renderContents("dcs_settings");

*/

define([],
    function () {
        return {
            setup: function (main, gameName, props = []) {
                this.MAIN = main;
                this.gameName = gameName;
                this.props = props;


                for (let prop of this.props) {
                    let stored = this.readProp(prop.key);

                    this.applyChanges(prop, stored, false);
                }
            },

            getLocalSettingById: function (key) {
                for (let prop of this.props) {
                    if (key == prop.key) return prop;
                }
                return null;
            },

            renderButton: function (parentId) {
                if (!document.getElementById(parentId)) return false;
                if (document.getElementById(this.gameName + "_btn_localsettings")) return false;
                let htm = '<div id="' + this.gameName + '_btn_localsettings"></div>';
                document.getElementById(parentId).insertAdjacentHTML("beforeend", htm);
                return true;
            },

            preparesettingsOnDiv:function (parentid) {
                $(parentid).insertAdjacentHTML("beforeend",`<div id="custom_settings_panel" class="custom_settings_panel ondiv carnutaspecific"></div>`);
                this.preparesettings('custom_settings_panel');
            },
            preparesettingsAsBubble:function () {
                $('ebd-body').insertAdjacentHTML("beforeend",`<div id="custom_settings_panel" class="custom_settings_panel bubble"></div>`);
                this.preparesettings('custom_settings_panel');
            },

            preparesettingsAsNewPanel:function () {
                $('player_boards').insertAdjacentHTML("beforeend",`<div id="custom_settings_panel" class="custom_settings_panel player-board"></div>`);
                this.preparesettings('custom_settings_panel');
            },

            preparesettings:function (parentId) {
                if (!document.getElementById(parentId)) {
                    let elem =document.getElementById('right-side-first-part').querySelector('.player-board.spectator-mode');
                    if (elem) {
                        $(elem).id="tmp_id_setting_attach";
                        parentId="tmp_id_setting_attach";
                    }
                }

                this.MAIN.destroyIfExists('d_custom_settings');

                const htm=`<div id="d_custom_settings">
                    <div id="dcs_buttons" class="dcs_buttons">
                        <div id="dcs_togglesettings" class="dcs_button dcs_toggle fa fa-cog fa-2x" data-value="0"></div>
                    </div>
                    <div id="dcs_settings" class="dcs_settings" data-visible="0"></div>
                </div>
                `;

                document.getElementById(parentId).insertAdjacentHTML("beforeend",htm);

                $("dcs_togglesettings").addEventListener("click", () => {
                    $("dcs_togglesettings").dataset.value= $("dcs_togglesettings").dataset.value=="0"? "1" : "0";
                    $("dcs_settings").dataset.visible=$("dcs_togglesettings").dataset.value;

                    if (dojo.hasClass('ebd-body','mobile_portrait') &&  $("dcs_settings").dataset.visible=="1") {
                        this.myDlg = new ebg.popindialog();
                        this.myDlg.create( '' );
                        this.myDlg.setTitle( _("Local settings") );

                        const html='<div id="settings_popup"></div>';
                        // Show the dialog
                        this.myDlg.setContent( html ); // Must be set before calling show() so that the size of the content is defined before positioning the dialog
                        this.myDlg.show();



                        this.myDlg.replaceCloseCallback((event) => {
                            event.preventDefault();
                            let el = document.getElementById('dcs_settings');
                            document.getElementById('d_custom_settings').appendChild(el);
                            this.myDlg.destroy();
                            $("dcs_togglesettings").dataset.value= $("dcs_togglesettings").dataset.value=="0"? "1" : "0";
                            $("dcs_settings").dataset.visible=$("dcs_togglesettings").dataset.value;
                        });

                        let el = document.getElementById('dcs_settings');
                        document.getElementById('settings_popup').appendChild(el);
                    }

                });

            },

            renderContents: function (parentId) {
                if (!document.getElementById(parentId)) return false;

                $(parentId)
                    .querySelectorAll(".localsettings_window")
                    .forEach((node) => {
                        dojo.destroy(node); // on undo this remains but another one generated
                    });
                let title = _("Local Settings");


                let htmcontents = "";
                for (let prop of this.props) {
                    if (prop.ui !== false) htmcontents = htmcontents + '<div class="localsettings_group">' + this.renderProp(prop) + "</div>";
                }

                const restore_tooltip = _('Click to restore to original values');
                let htm = `
                  <div id="${this.gameName}_localsettings_window" class="localsettings_window carnutaspecific">
                     <div class="localsettings_header">${title}<span id="localsettings_restore" title="${restore_tooltip}" class="fa fa-eraser"></span></div>
                     ${htmcontents}
                  </div>
                  `;
                document.getElementById(parentId).insertAdjacentHTML("beforeend", htm);

                //add interactivity
                for (let prop of this.props) {
                    if (prop.ui !== false) this.actionProp(prop);
                }

                $('localsettings_restore').addEventListener("click", (event) => {
                    const target = event.target;
                    this.clear();
                    this.setup(this.MAIN,this.gameName,this.props);
                    this.renderContents(parentId);
                });
            },

            renderProp: function (prop) {
                if (prop.range) return this.renderPropRange(prop);
                else return this.renderPropChoice(prop);
            },

            renderPropRange: function (prop) {
                if (!prop.range) return;
                const range = prop.range;
                const inputid = `localsettings_prop_${prop.key}`;
                let valuecontrol = "";
                if (prop.ui == "slider") {
                    valuecontrol = `<input type="range" id="${inputid}" name="${inputid}" min="${range.min}" max="${range.max}" step="${range.inc}" value="${prop.value}">`;
                } else {
                    valuecontrol = `<div id="${inputid}" class="localsettings_prop_rangevalue">${prop.value}</div>`;
                }

                return `
                <label for="${inputid}" class="localsettings_prop_label prop_range">${prop.label}</label>
                <div class="localsettings_prop_range">
                    <div id="localsettings_prop_button_minus_${prop.key}" class="localsettings_prop_button"><i class="fa fa-search-minus" aria-hidden="true"></i></div>
                    ${valuecontrol}
                    <div id="localsettings_prop_button_plus_${prop.key}" class="localsettings_prop_button"><i class="fa fa-search-plus" aria-hidden="true"></i></div>
                </div>`;
            },


            renderPropChoice: function (prop) {
                if (prop.ui == "checkbox") {
                    const inputid = `localsettings_prop_${prop.key}`;
                    const checked = prop.value === "false" || !prop.value ? "" : "checked";
                    return `
                <input type="checkbox" id="${inputid}" name="${inputid}" ${checked}>
                <label for="${inputid}" class="localsettings_prop_label">${prop.label}</label>
                `;
                }

                let htm = '<div class="localsettings_prop_control prop_choice">' + prop.label + "</div>";

                htm = htm + '<select id="localsettings_prop_' + prop.key + '" class="">';
                for (let idx in prop.choice) {
                    const selected = idx == prop.value ? 'selected="selected"' : "";
                    htm = htm + '<option value="' + idx + '" ' + selected + ">" + prop.choice[idx] + "</option>";
                }
                htm = htm + " </select>";

                return htm;
            },

            actionProp: function (prop) {
                if (prop.range) this.actionPropRange(prop);
                else this.actionPropChoice(prop);


            },

            actionPropRange: function (prop) {
                if (!prop.range) return;
                if (prop.ui == "slider") {
                    $(`localsettings_prop_${prop.key}`).addEventListener("change", (event) => {
                        this.doAction(prop, "change", (event.target).value);
                    });
                }
                $("localsettings_prop_button_minus_" + prop.key).addEventListener("click", () => {
                    this.doAction(prop, "minus");
                });

                $("localsettings_prop_button_plus_" + prop.key).addEventListener("click", () => {
                    this.doAction(prop, "plus");
                });
            },

            actionPropChoice: function (prop) {
                if (prop.ui == "checkbox") {
                    $(`localsettings_prop_${prop.key}`).addEventListener("click", (event) => {
                        const target = event.target;
                        this.applyChanges(prop,  target.checked);
                    });

                } else {
                    $(`localsettings_prop_${prop.key}`).addEventListener("change", (event) => {
                        const target = event.target;
                        this.applyChanges(prop,  target.value);
                    });
                }


                return;
            },

            doAction: function (prop, action, value = undefined) {
                switch (action) {
                    case "change":
                        this.applyChanges(prop, value);
                        break;
                    case "plus":
                        this.applyChanges(prop, parseFloat(prop.value) + prop.range.inc);
                        break;
                    case "minus":
                        this.applyChanges(prop, parseFloat(prop.value) - prop.range.inc);
                        break;
                }
            },

            setSanitizedValue: function (prop, newvalue) {
                if (prop.range) {
                    let value = parseFloat(newvalue);
                    if (isNaN(value) || !value) value = prop.default;
                    if (value > prop.range.max) value = prop.range.max;
                    if (value < prop.range.min) value = prop.range.min;
                    prop.value = String(value);
                } else if (prop.ui == "checkbox") {
                    if (newvalue) {
                        const key = Object.keys(prop.choice)[0];
                        prop.value = key ?? String(newvalue);
                    } else if (newvalue === undefined) {
                        prop.value = String(prop.default);
                    } else {
                        const key = Object.keys(prop.choice)[1] ?? "";
                        prop.value = key;
                    }
                } else if (prop.choice) {
                    if (newvalue === undefined || !prop.choice[newvalue]) {
                        prop.value = String(prop.default);
                    } else {
                        prop.value = String(newvalue);
                    }
                } else {
                    if (!newvalue) {
                        prop.value = String(prop.default);
                    } else {
                        prop.value = String(newvalue);
                    }
                }
                return prop.value;
            },

            applyChanges: function (prop, newvalue, write = true) {
                // sanitize value so bad value is never stored
                let value = this.setSanitizedValue(prop, newvalue);

                if (prop.range) {
                    const node = $(`localsettings_prop_${prop.key}`);
                    if (node) {
                        node.innerHTML = value;
                        if (node.value != value) node.value = value;
                    }
                }
                $("ebd-body").dataset["localsetting_" + prop.key] = value;
                $("ebd-body").style.setProperty("--localsetting_" + prop.key, value);
                if (write) this.writeProp(prop.key, value);

                if (prop.onChange) {
                    prop.onChange(value);
                }
            },

            clear: function () {
                localStorage.clear();
            },

            getLocalStorageItemId: function (key) {
                return this.gameName + "." + key;
            },

            readProp: function (key, def = '') {
                const value = localStorage.getItem(this.getLocalStorageItemId(key));
                if (value == undefined) return def;
                return value;
            },

            writeProp: function (key, val) {
                try {
                    localStorage.setItem(this.getLocalStorageItemId(key), val);
                    return true;
                } catch (e) {
                    console.error(e);
                    return false;
                }
            },

            manageObsoleteData: function (current_tableId) {

                //find obsolete tables
                //dates are declared as any for simpler comparison
                const now = new Date();

                try {
                    const obs_data = JSON.parse(this.readProp('obsolesence', '{"tables":{"' + current_tableId + '":"' + now.toISOString() + '"},"lastPurge":"' + now.toISOString() + '"}'));
                    let obsTables = [];

                    const lastPurge = new Date(obs_data['lastPurge']);
                    const daysFromPurge = Math.ceil((now - lastPurge) / 8.64e7);

                    //purge only once a month
                    if (daysFromPurge > 30) {
                        for (const table_id in obs_data['tables']) {
                            if (current_tableId.toString() == table_id) {
                                continue;
                            }
                            const entry = obs_data['tables'][table_id];
                            const last_played = new Date(entry);
                            const numberOfDays = Math.ceil((now - last_played) / 8.64e7);

                            if (numberOfDays > 20) {
                                obsTables[table_id] = entry;
                            }
                        }
                        //clean obsolete table data from localstorage && obsolete checklist
                        for (const table_id in obsTables) {
                            //remove entry from obs list
                            delete obs_data['tables'][table_id];
                            for (let stor_key in localStorage) {
                                if (stor_key.startsWith(this.gameName) && (stor_key.includes('-' + table_id + '_') || stor_key.includes('_' + table_id + '.'))) {
                                    localStorage.removeItem(stor_key);
                                }
                            }
                        }
                        obs_data['lastPurge'] = now.toISOString();
                    }
                    //add / update current table usage date
                    obs_data['tables'][current_tableId] = now.toISOString();
                    this.writeProp('obsolesence', JSON.stringify(obs_data));
                } catch (e) {
                    console.error(e);
                }

            }

        }
    });


