'use strict';
const $=id=>document.getElementById(id), client=crypto.randomUUID(), keys=new Set(),armKeys=new Set();
let state=null,sequence=0,owned=false,modal=null,toastTimer,first=true,selectedMode=null,mapImage=null,mapMeta=null,mapRevision=-1,mapLoading=-1,markerHash='',trail=[],lastPose=null,postBusy=false,quitting=false,sessionPending=false,powerAction=null;
const token=window.TURTLERIDER_TOKEN;
async function api(path,data={},timeout=5000){const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),timeout);try{const r=await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-TurtleRider-Token':token},body:JSON.stringify(data),signal:controller.signal});const result=await r.json();if(!r.ok)throw new Error(result.error||'Request failed');return result;}finally{clearTimeout(timer);}}
function toast(message,error=false){$('toast').textContent=englishMessage(message);$('toast').classList.toggle('error',error);$('toast').classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.remove('show'),3600);}
function act(fn){Promise.resolve().then(fn).catch(e=>toast(e.message,true));}
function clearKeys(){keys.clear();armKeys.clear();highlight();}
function highlight(){for(const k of ['w','s','a','d'])$('key-'+k).classList.toggle('active',keys.has(k));}
function show(id,yes){$(id).classList.toggle('hidden',!yes);}
function stop(pause=true,reason='Stop'){clearKeys();return api('stop',{pause,reason,hard:reason.startsWith('R')});}
function pause(){if(!(['playing','starting'].includes(state?.phase)||state?.phase==='error'&&state.session)||modal==='marker'||quitting||sessionPending)return;clearKeys();modal='pause';show('pause-modal',true);act(()=>stop(true,'ESC · Pause'));}
function openMarker(){if(!state?.pose||state.phase!=='playing')return toast('Waiting for a valid pose.');$('marker-form').querySelector('h2').textContent=currentPose()?'Save marker':'Last known pose · Check coordinates';modal='marker';clearKeys();act(()=>stop(true,'Save marker'));const p=state.pose;$('marker-x').value=p.x.toFixed(3);$('marker-y').value=p.y.toFixed(3);$('marker-yaw').value=Math.round(p.yaw*180/Math.PI);$('marker-name').value='';show('marker-modal',true);setTimeout(()=>$('marker-name').focus(),30);}
function closeMarker(){show('marker-modal',false);modal=null;}
async function resume(){if(quitting)return;clearKeys();if(state?.phase==='playing'){await api('resume',{client});owned=true;state.mode='manual';}modal=null;show('pause-modal',false);}
async function selectProfile(profile){if(!state||state.manual_profile===profile)return;await api('manual-profile',{profile,client,sequence:++sequence});state.manual_profile=profile;toast((profile==='bold'?'Bold':'Safe')+' profile');}
for(const profile of ['safe','bold'])$('profile-'+profile).onclick=()=>act(()=>selectProfile(profile));
$('manipulator-on').onclick=()=>act(async()=>{clearKeys();await api('manipulator',{client,enabled:true});});
$('manipulator-off').onclick=()=>act(async()=>{if(!state?.manipulator?.available)return;clearKeys();await api('manipulator',{client,enabled:false,supported:true});});
$('camera-retry').onclick=()=>act(async()=>{
 if(state?.kind!=='robot'||state?.camera_connection?.busy)return;
 await api('camera/reconnect',{client});
 reconnectStream();
});
function updateManipulator(){
 const m=state.manipulator||{}, present=m.present||state.kind==='demo';
 show('manipulator-hud',present);
 const ready=state.phase==='playing'&&owned&&m.available&&!m.busy;
 const valid=m.connected&&m.feedback_valid;
 const torque=valid&&m.torque===1?'ON':valid&&m.torque===0?'OFF':'—';
 const phase={
   off:'Torque released', on:'Holding position', engaging:'Increasing torque', moving_on:'Moving to ready pose',
   moving_off:'Moving to supported pose', releasing:'Releasing torque', holding:'Holding position',
   requesting_on:'Requesting On', requesting_off:'Requesting Off', waiting:'Waiting for arm',
   upgrade_required:'Firmware update required', unavailable:'Arm unavailable', error:'Check the arm',
   requesting_move:'Requesting move', moving_slider:'Moving arm', jogging:'Adjusting arm'
 };
 for(const action of ['on','off']){
   const button=$('manipulator-'+action);
   button.disabled=!ready||m.phase===action;
   button.setAttribute('aria-pressed',String(valid&&m.phase===action));
 }
 const status=!valid&&!['upgrade_required','unavailable','waiting'].includes(m.phase)?'Arm feedback unavailable':phase[m.phase]||'Checking arm';
 $('arm-badge').textContent='ARM '+(valid&&m.busy?m.progress+'%':torque);
 document.querySelector('.tr52-torque').textContent=torque;
 const error=m.phase==='off'&&m.error?.startsWith('자세 유지')?'':englishMessage(m.error,'Check the arm controller');
 $('manipulator-status').textContent=(!valid?status:error||status)+(valid&&m.busy?' · '+m.progress+'%':'');
 $('manipulator-hud').classList.toggle('arm-busy',!!m.busy);
 $('manipulator-hud').title=$('manipulator-status').textContent;
 /* Radio disabled
 const armFirmware=present&&state.kind==='robot';
 if(armFirmware)$('radio-install-open').disabled=true;
 document.querySelector('.radio-hud').classList.toggle('hidden',armFirmware);
 if(armFirmware)$('radio-menu-status').textContent='Radio is unavailable with arm firmware.';
 */
 updateArmSliders();
}
let armSending=false,armPendingId=null,armDragging=null;
function armSliderLabel(axis,value=Number($('arm-'+axis).value)){$('arm-'+axis+'-value').textContent=axis==='gripper'?value+'%':Math.abs(value)<1?'0°':(value>0?'L ':'R ')+Math.abs(value)+'°';}
function armBaseMoving(){return state.navigation.active||['navigation','canceling','waiting_tf'].includes(state.mode)||Math.abs(state.actual.linear||0)>.005||Math.abs(state.actual.angular||0)>.03||Math.abs(state.command.linear||0)>.005||Math.abs(state.command.angular||0)>.03||keys.size>0;}
function updateArmSliders(){
 const m=state.manipulator||{},present=!!m.present||state.kind==='demo';show('arm-sliders',present);
 if(armPendingId!==null&&((m.move_id===armPendingId&&!m.busy)||m.error||['holding','off'].includes(m.phase)||state.phase!=='playing'))armPendingId=null;
 const moving=armBaseMoving(),waiting=armSending||armPendingId!==null,busy=m.busy||waiting;
 const enabled=state.phase==='playing'&&owned&&m.slider_ready&&!busy&&!moving&&!modal;
 const grip=$('arm-gripper-toggle');grip.disabled=!enabled||!m.gripper_toggle_ready;
 grip.textContent=m.gripper_state==='closing'?'Closing':m.gripper_state==='opening'?'Opening':m.gripper_next==='open'?'Open fully':'Grip';
 const gripLabels={closing:'Close until contact',opening:'Opening fully',contact:'Contact · Holding',closed:'Closed',open:'Fully open',interrupted:'Stopped · Holding'};
 $('arm-gripper-status').textContent=m.feedback_valid&&m.connected?(gripLabels[m.gripper_state]||'RC 3'):'—';
 grip.title=m.gripper_toggle?'RC 3 · Close until contact / Open fully':'Restart the session with gripper support';
 for(const axis of ['gripper','rotation']){
   const input=$('arm-'+axis), known=m.connected&&m.feedback_valid&&m.axis_feedback?.[axis]&&Number.isFinite(m[axis]);
   input.disabled=!enabled;
   input.classList.toggle('unknown',!known&&!enabled);
   if(armDragging!==axis&&known)input.value=String(Math.round(m[axis]));
   if(armDragging===axis)armSliderLabel(axis);
   else if(known)armSliderLabel(axis,Math.round(m[axis]));
   else $('arm-'+axis+'-value').textContent='—';
 }
 $('arm-slider-status').textContent=!m.feedback_valid?'Waiting for feedback':busy?'Arm moving · Controls locked':moving?'Driving · Controls locked':!m.sliders?(m.available?'Controller restart required':'Preparing arm control'):!m.slider_ready?'Switch on to adjust':'Release slider to move';
 $('arm-slider-status').title=englishMessage(m.error);
}
$('arm-gripper-toggle').onclick=()=>act(async()=>{
 if(armSending||armPendingId!==null)return;armSending=true;clearKeys();updateArmSliders();
 try{const result=await api('manipulator/gripper-toggle',{client});armPendingId=result.move_id;}
 finally{armSending=false;updateArmSliders();}
});
for(const axis of ['gripper','rotation']){
 const input=$('arm-'+axis);input.onpointerdown=()=>{armDragging=axis;};input.onpointerup=input.onpointercancel=input.onblur=()=>{armDragging=null;};
 input.oninput=()=>armSliderLabel(axis);
 input.onchange=()=>act(async()=>{
  const value=Number(input.value);armDragging=null;if(armSending||armPendingId!==null)return;
  armSending=true;clearKeys();updateArmSliders();
  try{const result=await api('manipulator/move',{client,axis,value});armPendingId=result.move_id;}
  finally{armSending=false;updateArmSliders();}
 });
}
/* Radio disabled
function radioInstallDialog(){if(state?.manipulator?.present&&state.kind==='robot')return toast('Radio installation is unavailable with arm firmware.');if(state?.kind==='demo')return toast('The demo has no physical buzzer.');if(!state?.connected)return toast('Connect to a robot first.');clearKeys();act(()=>stop(true,'Buzzer setup · Stopped'));modal='radio-install';show('pause-modal',false);show('radio-install-modal',true);}
$('radio-play').onclick=()=>act(async()=>{if(!state?.radio?.installed){radioInstallDialog();return;}await api('radio/play',{client});});
$('radio-stop').onclick=()=>act(()=>api('radio/stop'));
$('radio-install-open').onclick=radioInstallDialog;
$('radio-install-cancel').onclick=()=>{show('radio-install-modal',false);modal='pause';show('pause-modal',true);};
$('radio-install-confirm').onclick=()=>act(async()=>{const button=$('radio-install-confirm');button.disabled=true;try{await api('radio/install',{confirmed:true});show('radio-install-modal',false);show('pause-modal',false);modal=null;owned=false;clearKeys();toast('Installing radio · The board will restart.');}finally{button.disabled=false;}});
function updateRadio(){const r=state.radio||{};const installing=r.installing||state.phase==='installing';$('radio-play').disabled=installing||state.kind==='robot'&&!state.connected||r.installed&&state.phase!=='playing';$('radio-play').setAttribute('aria-pressed',String(!!r.playing));$('radio-stop').disabled=installing||!r.installed;$('radio-install-open').disabled=installing||state.kind!=='robot'||!state.connected;$('radio-install-open').textContent=r.installed?'Reinstall radio':'Install radio';$('radio-menu-status').textContent=englishMessage(r.error||r.status||'Setup required','Check the radio controller')+' · 125 BPM · 240 ms eighth notes · D4';if(installing)$('connection-message').textContent='Installing radio · Board restarting · Playback off';}
*/
$('demo-tab').onclick=()=>act(async()=>{await api('demo');selectedMode='demo';});
$('robot-tab').onclick=()=>{
 selectedMode='robot';updateLobby();
 if(state?.robot_setup?.status==='idle')act(()=>api('setup/check'));
};
$('setup-check').onclick=()=>act(()=>api('setup/check'));
$('setup-install').onclick=()=>act(()=>api('setup/install',{confirmed:true}));
function selectedNumber(){
 const value=$('robot-number').value.trim();
 return /^\d{1,3}$/.test(value)&&Number(value)>=1&&Number(value)<=202?Number(value):null;
}
async function findNumber(){
 const number=selectedNumber();
 if(!number)return toast('Enter a robot number from 1 to 202.',true);
 selectedMode='robot';
 await api('robot-number',{number});
}
$('connect-button').onclick=()=>act(findNumber);
$('robot-number').oninput=updateLobby;
$('robot-number').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();if(!$('connect-button').disabled)act(findNumber);}};
$('disconnect-button').onclick=()=>act(()=>api('disconnect'));
$('play-button').onclick=()=>act(async()=>{await api('play',{client,...window.recordingChecks?.()});owned=true;sequence=0;trail=[];lastPose=null;mapRevision=-1;mapLoading=-1;mapImage=null;mapMeta=null;hud.reset();clearKeys();});
$('menu-button').onclick=pause;$('continue-button').onclick=()=>act(resume);
$('add-marker').onclick=openMarker;$('marker-cancel').onclick=closeMarker;
$('marker-form').onsubmit=e=>{e.preventDefault();act(async()=>{await api('markers',{name:$('marker-name').value,x:Number($('marker-x').value),y:Number($('marker-y').value),yaw:Number($('marker-yaw').value)*Math.PI/180});closeMarker();toast('Marker saved');});};
function showLimitValues(){for(const key of ['forward','backward','left','right'])$(key+'-value').textContent=Number($('limit-'+key).value).toFixed(2)+(key==='forward'||key==='backward'?' m/s':' rad/s');}
function openLimits(){clearKeys();modal='limits';show('pause-modal',false);show('limits-modal',true);for(const key of ['forward','backward','left','right'])$('limit-'+key).value=(state?.limits||{forward:.26,backward:.26,left:1.82,right:1.82})[key];showLimitValues();act(()=>stop(true,'Speed settings · Paused'));}
function closeLimits(){show('limits-modal',false);modal='pause';show('pause-modal',true);}
$('limits-button').onclick=openLimits;$('limits-cancel').onclick=closeLimits;
for(const key of ['forward','backward','left','right'])$('limit-'+key).oninput=showLimitValues;
$('limits-max').onclick=()=>{for(const key of ['forward','backward','left','right'])$('limit-'+key).value=(state?.hardware_limits||{forward:.26,backward:.26,left:1.82,right:1.82})[key];showLimitValues();};
$('limits-form').onsubmit=e=>{e.preventDefault();act(async()=>{await api('limits',Object.fromEntries(['forward','backward','left','right'].map(k=>[k,Number($('limit-'+k).value)])));closeLimits();toast('Speed limits saved');});};
$('save-button').onclick=()=>act(async()=>{await api('save');toast('Saved');});
async function quitSession(save){
 if(quitting||sessionPending)return;sessionPending=true;clearKeys();
 const button=$(save?'quit-button':'discard-button'),label=button.textContent;
 for(const el of $('pause-modal').querySelectorAll('button'))el.disabled=true;
 button.textContent='Returning…';
 try{await api('quit',{save});owned=false;modal=null;show('pause-modal',false);}
 finally{sessionPending=false;button.textContent=label;for(const el of $('pause-modal').querySelectorAll('button'))el.disabled=false;}
}
$('quit-button').onclick=()=>act(()=>quitSession(true));$('discard-button').onclick=()=>act(()=>quitSession(false));
$('exit-button').onclick=()=>act(async()=>{
 if(quitting)return;quitting=true;clearKeys();$('exit-button').disabled=true;
 try{await api('exit');owned=false;$('exit-button').textContent='Exiting…';}
 catch(e){quitting=false;$('exit-button').disabled=false;setTimeout(poll,170);throw e;}
});
let powerReturn=null;
function closePower(){show('power-modal',false);modal=powerReturn;powerReturn=null;powerAction=null;show('pause-modal',modal==='pause');}
function openPower(action){
 if(state?.kind!=='robot'||!state.connected||state.power?.busy)return;
 powerReturn=modal==='pause'?'pause':null;show('pause-modal',false);powerAction=action;modal='power';const reboot=action==='reboot';
 $('power-title').textContent=reboot?'Reboot robot':'Shut down robot';
 $('power-target').textContent=state.profile.host+' · '+(state.connection.address||state.profile.ip);
 $('power-description').textContent=reboot?'Stop, switch to keyboard control, turn the arm off and stop ROS. Save the map and markers, reboot Ubuntu and reconnect.':'Stop, switch to keyboard control, turn the arm off and stop ROS. Save the map and markers and shut Ubuntu down.';
 $('power-support-text').textContent=state.power?.requires_support?'The arm has firm support. Hands and objects are clear of the arm and gripper.':'I checked the surroundings and the space needed to stop.';
 $('power-supported').checked=false;$('power-confirm').disabled=true;$('power-confirm').textContent=reboot?'Reboot':'Shutdown';show('power-modal',true);
}
$('robot-reboot').onclick=()=>openPower('reboot');$('robot-shutdown').onclick=()=>openPower('shutdown');$('power-cancel').onclick=closePower;
$('power-supported').onchange=()=>{$('power-confirm').disabled=!$('power-supported').checked;};
$('power-confirm').onclick=()=>act(async()=>{
 if(!$('power-supported').checked||!powerAction)return;const action=powerAction;$('power-confirm').disabled=true;
 try{await api('power',{action,confirmed:true,supported:true});closePower();toast('Checking robot IP and SSH…');}
 catch(e){$('power-confirm').disabled=false;throw e;}
});
window.addEventListener('keydown',e=>{
if($('doctor')?.open)return;
if(e.code==='Escape'){e.preventDefault();if(modal==='power')closePower();else if(modal==='marker')closeMarker();else if(modal==='limits')closeLimits();else if(modal==='pause')act(resume);else pause();return;}
if(e.target.closest('textarea,input:not([type=range])')||modal)return;
if(e.code==='Tab'&&!e.ctrlKey&&!e.altKey&&!e.metaKey){e.preventDefault();if(!e.repeat)act(()=>selectProfile(state?.manual_profile==='bold'?'safe':'bold'));return;}
if(state?.phase!=='playing')return;
const armKey={ArrowUp:'up',ArrowDown:'down',ArrowLeft:'left',ArrowRight:'right'}[e.code];
if(armKey){e.preventDefault();if(!e.repeat&&owned){keys.clear();armKeys.add(armKey);highlight();sendInput(true);}return;}
const k={KeyW:'w',KeyS:'s',KeyA:'a',KeyD:'d'}[e.code];
if(k){e.preventDefault();if(!e.repeat&&owned){keys.add(k);highlight();sendInput(true);}else if(!e.repeat)toast('Start driving in this window first.');}
else if(e.code==='KeyR'){e.preventDefault();if(!e.repeat)act(()=>stop(false,'R · Emergency stop'));}
else if(e.code==='KeyM'&&!e.repeat){e.preventDefault();openMarker();}});
window.addEventListener('keyup',e=>{const armKey={ArrowUp:'up',ArrowDown:'down',ArrowLeft:'left',ArrowRight:'right'}[e.code];if(armKey){armKeys.delete(armKey);e.preventDefault();sendInput(true);return;}const k={KeyW:'w',KeyS:'s',KeyA:'a',KeyD:'d'}[e.code];if(k){keys.delete(k);highlight();sendInput(true);}});
for(const k of ['w','s','a','d']){const el=$('key-'+k);el.onpointerdown=e=>{if(!owned||modal||state?.phase!=='playing')return;e.preventDefault();el.setPointerCapture(e.pointerId);keys.add(k);highlight();sendInput(true);};el.onpointerup=el.onpointercancel=()=>{keys.delete(k);highlight();sendInput(true);};}
function lostFocus(){clearKeys();if(owned&&state?.phase==='playing')act(()=>stop(true,'Focus lost · Stopped'));}
window.addEventListener('blur',lostFocus);document.addEventListener('visibilitychange',()=>{if(document.hidden)lostFocus();});
window.addEventListener('beforeunload',()=>{if(owned)fetch('/api/stop',{method:'POST',headers:{'Content-Type':'application/json','X-TurtleRider-Token':token},body:JSON.stringify({pause:true,reason:'화면 닫힘'}),keepalive:true}).catch(()=>{});});
let inputAgain=false;
async function sendInput(immediate=false){if(!owned||state?.phase!=='playing')return;if(postBusy){if(immediate)inputAgain=true;return;}postBusy=true;try{await api('input',{client,keys:[...keys],arm_keys:[...armKeys],sequence:++sequence,sent_at:Date.now()/1000},250);}catch(e){if(state?.manual_profile!=='bold')clearKeys();}finally{postBusy=false;if(inputAgain){inputAgain=false;sendInput();}}}
setInterval(sendInput,80);
function updateRobotSetup(setup){
 const {status,packages,message,install}=setup;
 const busy=status==='checking'||status==='idle'||status==='installing';
 $('setup-title').textContent=({missing:'Robot setup',installing:'Installing packages…',restart:'Restart TurtleRider'})[status]||'Checking this PC…';
 $('setup-message').textContent=(status==='missing'&&setup.repository?'Set up the official ROS 2 repository and install missing packages on this PC.':message)||(status==='installing'?'Confirm the request in Ubuntu. Keep this window open.':'Checking ROS 2, Cartographer, Nav2 and TurtleBot3.');
 $('setup-summary').textContent='Missing packages ('+packages.length+')';
 $('setup-packages').textContent=packages.join('\n');
 show('setup-details',!!packages.length);show('setup-install',install);
 show('setup-check',!busy&&status!=='restart');show('setup-guide',!busy);
 $('connection-badge').textContent=busy?'Checking':'Setup';
 $('connection-badge').classList.remove('ready');
 $('connect-button').disabled=true;
 for(const id of ['number-label','network-checks','connect-button','play-button','disconnect-button','robot-power','arm-prepare-progress'])show(id,false);
 $('connection-message').textContent='';
}
function updateLobby(){if(!state)return;const mode=selectedMode||state.kind;const demo=mode==='demo';
show('demo-info',demo);show('number-label',!demo);show('network-checks',!demo);
$('robot-tab').classList.toggle('selected',!demo);$('demo-tab').classList.toggle('selected',demo);
const needsSetup=!demo&&state.robot_setup&&state.robot_setup.status!=='ready';
show('robot-setup',!!needsSetup);show('doctor-review',false);
if(needsSetup){
 updateRobotSetup(state.robot_setup);
 const lock=['inspecting','installing'].includes(state.phase)||state.robot_setup.status==='installing';
 for(const id of ['demo-tab','robot-tab','exit-button','setup-install','setup-check'])$(id).disabled=lock;
 return;
}
const number=selectedNumber(), target=number?'tb3-'+String(number).padStart(2,'0'):'';
const match=state.kind==='robot'&&number!=null&&number===state.robot_number;
const c=state.connection,w=c.wifi,ssh=match&&state.connected&&c.ssh===true;
const searching=match&&state.phase==='connecting';
$('wifi-info').textContent=demo?'Demo':w?[w.device,w.connection,w.ip].filter(Boolean).join(' · '):'Disconnected';
const ping=c.ping?.ms!=null?c.ping.ms.toFixed(1)+' ms':c.ping?.ok?'Reply':c.ping?.restricted?'Ping restricted':c.ping?'No ping response':'Checking ping…';
$('ping-info').textContent=demo?'—':!target?'Enter your robot number':match&&c.address?target+' · '+c.address+' · '+ping:
 target+(searching?' · Searching Wi-Fi…':match&&c.discovery?.status==='not_found'?' · IP not found':' · Domain '+(30+number));
$('ssh-info').textContent=demo?'—':ssh?state.profile.user+'@'+(c.address||state.profile.ip)+' · Domain '+state.profile.domain+' · Verified':match&&typeof c.ssh==='string'?'Verifying '+target+'…':'Idle';
const busy=['inspecting','installing','returning','powering','closing'].includes(state.phase)||state.robot_setup?.status==='installing';
const ready=state.connected&&state.kind===mode&&!busy&&!state.session&&(demo||ssh);
show('play-button',ready);show('connect-button',!ready);show('disconnect-button',!demo&&state.kind==='robot'&&state.connected);
const prep=state.arm_preparation||{};const armPreparing=match&&!demo&&!!prep.busy;
$('play-button').disabled=armPreparing||!demo&&!!prep.error;$('play-button').innerHTML=armPreparing?'Preparing arm control… <span>◌</span>':!demo&&prep.error?'Check arm setup':'Drive <span>▶</span>';
show('arm-prepare-progress',armPreparing);if(prep.percent==null)$('arm-prepare-progress').removeAttribute('value');else $('arm-prepare-progress').value=prep.percent;

$('connect-button').disabled=busy||searching||!number;$('robot-number').disabled=demo||busy;
$('demo-tab').disabled=busy;$('robot-tab').disabled=busy;
$('connect-button').innerHTML=searching?'Connecting to '+target+'… <span>◌</span>':'Find IP &amp; connect <span>↗</span>';
$('connection-badge').textContent=state.phase==='powering'?'Power operation':state.phase==='installing'?'Installing':ready?'Ready':searching?'Checking':'Idle';$('connection-badge').classList.toggle('ready',ready);
$('connection-message').textContent=state.phase==='error'||state.phase==='connecting'?englishMessage(c.stage,state.phase==='error'?'Connection failed. Check the robot and network.':'Connecting…'):'';
if(state.auto_connect&&!state.connected&&state.phase!=='connecting')$('connection-message').textContent=(state.phase==='error'?englishMessage(c.stage,state.phase==='error'?'Connection failed. Check the robot and network.':'Connecting…')+' · ':'')+state.retry_in+'s until retry';
if(armPreparing){$('connection-message').textContent=englishMessage(prep.status,'Preparing arm control…')+(prep.percent==null?'':' '+prep.percent+'%')+' · '+(prep.elapsed||0)+'s elapsed';$('connection-badge').textContent='Preparing arm';$('connection-badge').classList.remove('ready');}else if(match&&!demo&&prep.error)$('connection-message').textContent=englishMessage(prep.error,'Arm setup failed. Check the controller log.');
if(ssh&&c.camera_notice&&!$('connection-message').textContent)$('connection-message').textContent=c.camera_notice;
if(!match||demo)$('connection-message').textContent='';
if(match&&!demo&&state.phase==='inspecting')$('connection-message').textContent='Checking software and settings…';
const review=!demo&&!busy&&c.software?.host===target&&c.software.status==='missing';
show('doctor-review',review);
if(review)show('connect-button',false);
show('robot-power',!demo);const powerReady=!demo&&ssh&&!state.power?.busy&&['lobby','playing','error'].includes(state.phase);
for(const id of ['robot-reboot','robot-shutdown'])$(id).disabled=!powerReady;
$('power-status').textContent=englishMessage(state.power?.error||state.power?.status,'Checking power status…')||(powerReady?'Manage power over SSH.':'Available after SSH connects.');
$('power-status').classList.toggle('error',!!state.power?.error);$('exit-button').disabled=busy||!!state.session;
if(!state.session)$('lobby').dispatchEvent(new Event('lobbyupdate'));
}
function updateMarkers(){const hash=JSON.stringify([state.markers,state.navigation.active,state.navigation.target,state.navigation.cancel_pending]);if(hash===markerHash)return;markerHash=hash;$('markers').replaceChildren();$('marker-count').textContent=String(state.markers.length).padStart(2,'0');for(const m of state.markers){const row=document.createElement('div');row.className='marker-row';const icon=document.createElement('span');icon.className='marker-icon';icon.textContent=m.home?'⌂':'⚑';const info=document.createElement('div');info.className='marker-info';const name=document.createElement('b');name.textContent=m.home?'Home':m.name;const coords=document.createElement('small');coords.textContent=`${m.x.toFixed(2)}, ${m.y.toFixed(2)} · ${Math.round(m.yaw*180/Math.PI)}°`;info.append(name,coords);const go=document.createElement('button');go.className='marker-go';go.textContent=state.navigation.active&&state.navigation.target===m.id?'◌':'↗';go.title='Navigate to '+name.textContent;go.disabled=state.navigation.active||state.navigation.cancel_pending;go.onclick=()=>act(async()=>{clearKeys();await api('navigate',{id:m.id});});row.append(icon,info,go);if(!m.home){const del=document.createElement('button');del.className='marker-delete';del.textContent='×';del.title='Delete marker';del.disabled=state.navigation.active;del.onclick=()=>act(()=>api('markers/delete',{id:m.id}));row.append(del);}$('markers').append(row);}}

$('pause-limits').onclick=openLimits;
$('stop-control-hint').onclick=()=>act(()=>stop(false,'R · Emergency stop'));
let cameraTimer;
function reconnectStream(){
 clearTimeout(cameraTimer);
 if(state?.kind!=='robot'||state.phase!=='playing')return;
 $('camera').dataset.failed='false';
 $('camera').src='/api/camera.mjpg?retry='+Date.now();
}
$('camera').onerror=()=>{
 $('camera').dataset.failed='true';
 clearTimeout(cameraTimer);
 if($('camera').hasAttribute('src'))cameraTimer=setTimeout(reconnectStream,5000);
};
$('camera').onload=()=>{clearTimeout(cameraTimer);$('camera').dataset.failed='false';};

function currentPose(){
 return state?.pose && Number.isFinite(state.ages.tf) && state.ages.tf <= .75 ? state.pose : null;
}

function updateMap(){
 const pose=currentPose(), nav=state.navigation;
 const target=nav.active ? state.markers.find(m=>m.id===nav.target) : state.home;
 const distance=pose && target ? (nav.active ? nav.distance : Math.hypot(pose.x-target.x,pose.y-target.y)) : null;
 const name=nav.active && !target?.home ? target?.name || 'TARGET' : 'HOME';
 document.querySelector('.tr52-navlabel').textContent=name;
 document.querySelector('.tr52-navfoot svg path').setAttribute('d',nav.active&&!target?.home
   ? 'M4 19V2L16 6L4 11' : 'M1 10L10 2L19 10M4 8V18H8V12H12V18H16V8');
 document.querySelector('.tr52-distance').textContent=Number.isFinite(distance)?distance.toFixed(1)+' m':'—';
 $('map-toggle').title=(nav.active?'Route to ':'Direct distance to ')+name+' · Open map and markers';
 $('position').textContent=pose?`X ${pose.x.toFixed(2)} · Y ${pose.y.toFixed(2)}`:'Pose unavailable';
 $('heading').textContent=pose?String(Math.round((pose.yaw*180/Math.PI+360)%360)%360).padStart(3,'0')+'°':'—';
 if(pose && (!lastPose || Math.hypot(lastPose.x-pose.x,lastPose.y-pose.y)>.04)){
   trail.push([pose.x,pose.y]);
   if(trail.length>650)trail.shift();
   lastPose={...pose};
 }
 $('map-size').textContent=state.map?state.map.explored.toFixed(1)+' m²':'No map';
 $('map-empty').hidden=!!state.map&&!!mapImage;
 $('add-marker').disabled=!state.pose||state.phase!=='playing';
 updateMarkers();
 if(!state.map || state.map.revision===mapLoading)return;
 const meta=state.map, revision=meta.revision, session=state.session, img=new Image();
 mapLoading=revision;
 img.onload=()=>{
   if(state.session===session && revision>=mapRevision){
     mapImage=img;mapMeta=meta;mapRevision=revision;
     $('map-empty').hidden=true;
   }
 };
 img.onerror=()=>{if(state.session===session&&mapLoading===revision)mapLoading=-1;};
 img.src='/api/map.png?r='+revision;
}

function update(){
 if(first){
   first=false;
   $('robot-number').value=String(state.robot_number||'');
   selectedMode=state.kind;
 }
 const inGame=['starting','playing','returning','closing'].includes(state.phase)
   || (['error','powering'].includes(state.phase)&&!!state.session);
 show('lobby',!inGame);show('game',inGame);
 updateLobby();window.updateSystemCheck?.(inGame); /* updateRadio(); */ updateManipulator();
 const event=state.events.at(-1);
 if(event?.level==='error'&&event.time!==update.lastError){
   update.lastError=event.time;toast(event.text,true);
 }
 if(state.phase==='error'&&state.session&&!modal){modal='pause';show('pause-modal',true);}
 if(!inGame){
   owned=false;
   clearTimeout(cameraTimer);
   if($('camera').hasAttribute('src'))$('camera').removeAttribute('src');
   if(modal&&modal!=='power'){
     for(const id of ['pause-modal','marker-modal','limits-modal'])show(id,false);
     modal=null;
   }
   return;
 }
 if(state.kind==='robot'&&!$('camera').getAttribute('src')&&state.phase==='playing'){
   $('camera').dataset.failed='false';
   $('camera').src='/api/camera.mjpg';
 }
 show('camera-wait',['starting','returning','powering','closing'].includes(state.phase));
 $('startup-status').textContent=state.phase==='powering'?englishMessage(state.power.status,'Checking robot power…')
    :state.phase==='returning'?'Returning to lobby…':state.phase==='closing'?'Closing…'
    :englishMessage(event?.text,'Starting robot services…')||'Starting…';
 hud.render(state,owned);
 updateMap();
}

async function poll(){
 try{
   const response=await fetch('/api/state',{signal:AbortSignal.timeout(1000)});
   if(!response.ok)throw new Error('State unavailable');
   state=await response.json();
 }catch(error){
   if(state?.manual_profile!=='bold')clearKeys();
   if(!quitting){
     hud.offline(true);
     $('connection-message').textContent='Waiting for TurtleRider…';
     setTimeout(poll,170);
   }
   return;
 }
 try{update();}finally{if(!quitting)setTimeout(poll,170);}
}

function canvasSize(canvas){const r=canvas.getBoundingClientRect(),scale=window.devicePixelRatio||1;const w=Math.round(r.width*scale),h=Math.round(r.height*scale);if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}return [w,h];}
function drawMap(){
 const canvas=$('map'), [width,height]=canvasSize(canvas);
 if(!width||!height)return;
 const ctx=canvas.getContext('2d');
 ctx.clearRect(0,0,width,height);
 if(!state.map||!mapImage)return;
 const m=mapMeta, scale=Math.min(width/m.width,height/m.height);
 const ox=(width-m.width*scale)/2, oy=(height-m.height*scale)/2;
 const pixel=window.devicePixelRatio||1;
 const point=(x,y)=>{
   const [col,row]=RiderGeometry.gridPoint(x,y,m.origin,m.resolution);
   return [ox+col*scale,oy+(m.height-row)*scale];
 };
 ctx.imageSmoothingEnabled=false;
 ctx.drawImage(mapImage,ox,oy,m.width*scale,m.height*scale);
 ctx.lineJoin='round';
 function line(points,color,w){
   if(points.length<2)return;
   ctx.beginPath();
   points.forEach((p,i)=>i?ctx.lineTo(...point(...p)):ctx.moveTo(...point(...p)));
   ctx.strokeStyle=color;ctx.lineWidth=w*pixel;ctx.stroke();
 }
 const pose=currentPose();
 line(trail,'#eff2ec9c',1.7);
 if(state.navigation.active&&pose){
   line(state.path,'#0f1822',4);
   line(state.path,'#7debe7',2);
 }
 for(const marker of state.markers){
   ctx.save();ctx.translate(...point(marker.x,marker.y));ctx.scale(pixel,pixel);
   ctx.fillStyle='#101923';ctx.strokeStyle=marker.home?'#7debe7':'#efeeec';ctx.lineWidth=1.6;
   ctx.beginPath();ctx.arc(0,0,marker.home?8:4,0,Math.PI*2);ctx.fill();ctx.stroke();
   if(marker.home){
     ctx.fillStyle='#7debe7';ctx.beginPath();ctx.moveTo(-4,4);ctx.lineTo(-4,-1);
     ctx.lineTo(0,-5);ctx.lineTo(4,-1);ctx.lineTo(4,4);ctx.fill();
   }
   ctx.restore();
 }
 if(pose){
   ctx.save();ctx.translate(...point(pose.x,pose.y));
   ctx.rotate(RiderGeometry.screenYaw(pose.yaw,m.origin[2]));ctx.scale(pixel,pixel);
   ctx.strokeStyle='#0c141c';ctx.lineWidth=1.6;ctx.fillStyle='#fafbfa';
   ctx.beginPath();ctx.moveTo(13,0);ctx.lineTo(-8,-7);ctx.lineTo(-4,0);ctx.lineTo(-8,7);
   ctx.closePath();ctx.fill();ctx.stroke();ctx.restore();
 }
}
function frame(){
 if(state&&['playing','starting'].includes(state.phase)){
   drawMap();
   if(state.kind==='demo')drawDemo();
 }
 requestAnimationFrame(frame);
}
poll();
frame();
