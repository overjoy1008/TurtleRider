'use strict';

// Recording is opt-in. This guide never creates a drive key, arm command or power request.
(() => {
  const stage=$('stage'), captureHandle=crypto.randomUUID();
  navigator.mediaDevices?.setCaptureHandleConfig?.({handle:captureHandle,permittedOrigins:[location.origin]});
  document.querySelector('.lobby-copy h1').insertAdjacentHTML('afterend',`
    <section id="take-setup">
      <div class="tour-kicker">Guided recording</div>
      <p id="take-instructions">Enter your robot number and select Find IP &amp; connect.</p>
      <div id="take-safety" hidden>
        <label><input id="route-clear" type="checkbox">The robot is on battery power with no trailing cables. The route is clear and the controller is idle.</label>
        <label id="arm-check"><input id="arm-clear" type="checkbox">The arm is securely supported. Hands and objects are clear of the arm and gripper.</label>
      </div>
      <p class="setup-keys">Choose a recording after Drive &nbsp; / &nbsp; F9 to finish</p>
    </section>`);
  stage.insertAdjacentHTML('beforeend',`
    <section id="tour-intro" hidden>
      <div class="tour-kicker">TurtleBot3 &nbsp; / &nbsp; Driver guide</div>
      <h1>TurtleRider</h1>
      <p>Ubuntu 24.04 &nbsp; / &nbsp; Open Terminal and run these commands.</p>
      <pre>git clone https://github.com/overjoy1008/TurtleRider.git
cd TurtleRider
sudo apt update
sudo apt install python3-numpy python3-pil python3-yaml
bash run.sh --demo</pre>
      <p id="intro-robot">Robot &nbsp; / &nbsp; ROS 2 Jazzy · bash run.sh → Find IP &amp; connect → Verified → Drive</p>
    </section>
    <aside id="tour-guide" role="status" hidden>
      <small></small><strong></strong><p></p>
      <button type="button" id="tour-action" hidden></button>
      <button type="button" id="tour-drive" hidden>Drive only</button>
      <div id="tour-foot"></div>
    </aside>`);
  $('save-button').insertAdjacentHTML('beforebegin','<button type="button" class="secondary" id="tour-finish" hidden>Finish recording</button>');
  const card=$('tour-guide'), action=$('tour-action'), driveAction=$('tour-drive');
  let driveOnly=false;
  let phase='lobby', activeSession='', verified='', target=null;
  let stream, recorder, take, sequence=0, pending=Promise.resolve(), uploadError=null;
  let began=0, idleSince=0, stoppedSince=0, armStart=0, saving=false;
  let lastState=null, lastSeen=0, goalSent=0, detail='', closed=false, feedbackGap=null;
  const elapsed=()=>performance.now()-began;
  const active=()=>!!take&&!saving;
  const current=()=>state?.phase==='playing'&&owned&&state.session===activeSession;
  const fresh=()=>current() && performance.now()-lastSeen<650 && state.pose && state.hud?.motion &&
    ['tf','odom','scan'].every(k=>Number.isFinite(state.ages[k])&&state.ages[k]<=.3);
  const stopped=()=>fresh()&&!keys.size&&!armKeys.size&&!state.manipulator.busy &&
    [state.actual,state.command,state.output,state.hud.motion].every(m=>Math.abs(m.linear)<.005 && Math.abs(m.angular)<.03);
  const ready=()=>stopped()&&!state.blocked&&state.control_source==='keyboard'&&
    !state.navigation.active&&!modal&&document.hasFocus()&&!document.hidden;
  function highlight(selector){
    const node=selector?document.querySelector(selector):null;
    if(target===node)return;
    target?.classList.remove('tour-focus');
    target=node;target?.classList.add('tour-focus');
  }
  function cue(section,title,body,selector='',button='',handler=null){
    if(card.querySelector('strong').textContent!==title){
      card.classList.remove('reveal');void card.offsetWidth;card.classList.add('reveal');
      idleSince=0;
    }
    card.hidden=false;
    card.querySelector('small').textContent=section;
    card.querySelector('strong').textContent=title;
    card.querySelector('p').textContent=body;
    action.disabled=driveAction.disabled=false;
    action.hidden=!button;action.textContent=button;action.onclick=handler;
    driveAction.hidden=handler!==begin;
    highlight(selector);
  }
  function safetyReady(){
    return state.kind==='demo'||($('route-clear').checked&&($('arm-check').hidden||$('arm-clear').checked));
  }
  function setup(){
    const demo=state.kind==='demo';
    const match=demo||state.robot_number===selectedNumber();
    const ok=state.connected&&match&&(demo||state.connection.ssh===true);
    const identity=ok?state.profile.host+'/'+state.connection.address+'/'+state.kind:'';
    if(verified!==identity){
      verified=identity;$('route-clear').checked=false;$('arm-clear').checked=false;
    }
    $('take-safety').hidden=!ok||demo;
    $('arm-check').hidden=!state.power.requires_support;
    $('take-instructions').textContent=demo?'Offline rehearsal. Choose Drive to open the simulated controls.':
      !ok?'Enter your robot number. Select Find IP & connect and check the SSH identity.':
      'Verify the robot and clear the area. Select Drive, then choose Guided recording or Drive only.';
    if(ok&&!safetyReady())$('play-button').disabled=true;
  }
  $('lobby').addEventListener('lobbyupdate',setup);
  $('take-safety').addEventListener('change',updateLobby);
  window.recordingChecks=()=>({robot:state.profile.host,route_clear:$('route-clear').checked,
                              arm_supported:$('arm-clear').checked});
  $('play-button').addEventListener('click',e=>{
    if(!safetyReady() || (state.kind==='robot' && (!verified || selectedNumber()!==state.robot_number))){
      e.preventDefault();e.stopImmediatePropagation();setup();
    }
  },true);
  function stopTrack(){stream?.getTracks().forEach(track=>track.stop());stream=null;}
  function queueChunk(blob,index){
    if(!blob.size)return;
    const headers={'X-TurtleRider-Token':token,'X-Take':take.take,'X-Chapter':String(index),'X-Sequence':String(sequence++)};
    pending=pending.then(async()=>{
      if(uploadError)return;
      const result=await fetch('/api/record/chunk',{method:'POST',body:blob,headers,signal:AbortSignal.timeout(12000)});
      if(!result.ok)throw new Error((await result.json()).error);
    }).catch(error=>{uploadError=error;});
  }
  async function closeClip(){
    const old=recorder;recorder=null;
    if(old && old.state!=='inactive'){
      await new Promise(resolve=>{old.onstop=resolve;old.stop();});
    }
    await pending;
  }
  async function clip(index){
    phase='cut';
    await closeClip();
    if((!active()&&index!==5)||uploadError||!stream)return;
    began=performance.now();idleSince=0;
    const video=new MediaRecorder(stream,{mimeType:'video/webm;codecs=vp8',videoBitsPerSecond:6500000});
    video.ondataavailable=e=>queueChunk(e.data,index);
    video.onerror=()=>{uploadError=new Error('Video capture interrupted.');};
    recorder=video;video.start(1000);
    phase=['intro','drive','marker','home','arm','save'][index];
  }
  function wake(){
    idleSince=0;
    if(recorder?.state==='paused')recorder.resume();
  }
  driveAction.onclick=begin;
  $('tour-finish').onclick=()=>finish();
  async function begin(event){
    if(phase!=='ready'||!ready())return;
    driveOnly=event.currentTarget===driveAction;
    phase='permission';detail='';
    try{
      if(!navigator.mediaDevices?.getDisplayMedia || !navigator.mediaDevices.setCaptureHandleConfig ||
         !window.MediaRecorder || !MediaRecorder.isTypeSupported('video/webm;codecs=vp8'))
        throw new Error('Use Chrome or Chromium with tab sharing enabled.');
      stream=await navigator.mediaDevices.getDisplayMedia({video:{displaySurface:'browser',frameRate:{max:30},
        width:{max:1920},height:{max:1080}},audio:false,preferCurrentTab:true,surfaceSwitching:'exclude',
        monitorTypeSurfaces:'exclude',selfBrowserSurface:'include'});
      const track=stream.getVideoTracks()[0];
      const ours=()=>track.getSettings().displaySurface==='browser'&&track.getCaptureHandle?.()?.handle===captureHandle;
      if(!ours())throw new Error('Select only this TurtleRider tab in the Chrome sharing dialog.');
      const until=performance.now()+3000;
      while(current()&&!fresh()&&performance.now()<until)await new Promise(resolve=>setTimeout(resolve,80));
      if(!current()||!stopped()||track.readyState!=='live'||!ours())throw new Error('Wait for current pose and wheel feedback, then try again.');
      track.onended=()=>finish(false);
      track.oncapturehandlechange=()=>{if(!ours()){stopTrack();finish(false);}};
      take=await api('record/start',{client});uploadError=null;pending=Promise.resolve();sequence=0;
      closed=false;card.hidden=true;highlight(null);$('tour-intro').hidden=driveOnly;
      $('tour-finish').hidden=false;
      await clip(driveOnly?1:0);
    }catch(error){
      stopTrack();$('tour-intro').hidden=true;
      if(take){uploadError=error;await finish(false);return;}
      detail=error.name==='NotAllowedError'?'Sharing canceled. Select a recording when ready.':error.message;
      phase='ready';
    }
  }
  async function mark(){
    phase='marking';wake();
    try{
      const pose={...state.pose};
      if(!ready()){phase='drive';return;}
      await api('markers',{name:'Dock A',x:pose.x,y:pose.y,yaw:pose.yaw});
      if(!active()||!current())return;
      await clip(2);
      if($('marker-panel').hidden)$('map-toggle').click();
      detail='';
    }catch(error){detail=englishMessage(error.message);phase='mark-error';}
  }
  async function home(event){
    if(!event.isTrusted||phase!=='marker'||!ready()||!active())return;
    const home=state.markers.find(m=>m.home);
    if(!home)return;
    const approved=Date.now()/1000;
    wake();phase='sending';action.hidden=true;
    try{
      // This only runs on the operator's explicit route confirmation. A stop,
      // focus change or manual input during the profile request cancels dispatch.
      const intent=inputVersion;
      if(state.manual_profile==='bold')await selectProfile('safe');
      if(!active()||!ready()||inputVersion!==intent||state.manual_profile!=='safe'||Date.now()/1000-approved>1.5){
        detail='Check the stopped robot and confirm the route again.';phase='marker';return;
      }
      await api('record/home',{client,take:take.take,confirmed:true,home:home.id,session:activeSession,approved_at:approved});
      if(!active()||!current())return;
      goalSent=performance.now();
      await clip(3);
    }catch(error){detail=englishMessage(error.message);phase='marker';}
  }
  async function nextArm(){
    if(phase==='cut'||!active())return;
    if(!$('marker-panel').hidden)$('map-toggle').click();
    armStart=state.manipulator.rotation;
    if(state.manipulator.present && state.manipulator.available){
      await clip(4);
    }else phase='complete';
  }
  async function finish(normal=true){
    if(!active())return;
    $('tour-finish').hidden=true;
    if(modal==='pause'){modal=null;show('pause-modal',false);}
    saving=true;detail='';$('tour-foot').textContent='';highlight(null);$('tour-intro').hidden=true;wake();
    try{
      if(normal&&current()){
        await stop(true,'R · Finish recording');
        await api('save');
        await closeClip();
        if(!driveOnly&&stream&&stream.active&&!uploadError){
          await clip(5);
          cue('06  /  Save','Map and markers saved','Esc opens the menu. Save and return keeps this session. Exit closes the app.');
          await new Promise(resolve=>setTimeout(resolve,2700));
        }
      }
    }catch(error){detail=englishMessage(error.message);}
    await closeClip();stopTrack();
    const id=take.take;take=null;phase='exporting';
    cue('Export','Combining clips…','Keep TurtleRider open. Original clips stay in the take folder.');
    try{
      let result=await api('record/finish',{take:id});
      while(result.status==='exporting'){
        await new Promise(resolve=>setTimeout(resolve,850));
        result=await api('record/status',{take:id});
      }
      const done=result.status==='ready';
      cue('Recording',done?'MP4 saved':'Check the original clips',
        (uploadError?'Capture interrupted. ':'')+(result.error||detail||'')+' '+result.folder+(done?'/TurtleRider.mp4':''),
        '','New recording',()=>{card.hidden=true;closed=true;phase='ready';detail='';feedbackGap=null;});
    }catch(error){cue('Export','Check recordings/',englishMessage(error.message),'','Close',()=>{card.hidden=true;closed=true;});}
    phase='done';saving=false;
  }
  function showDrive(){
    const distance=Math.hypot(state.pose.x-state.home.x,state.pose.y-state.home.y);
    if(distance<.4){
      stoppedSince=0;
      cue('02  /  Drive','Drive a short, clear stretch',state.manual_profile==='bold'?
        'BOLD has no automatic braking. Only on a clear path, tap W to advance. Stop with R at half a meter.':
        'Hold W only if the path is clear. Use A or D to steer. Move about half a meter, then release.','.tr52-cluster');
    }else{
      cue('02  /  Drive','Release the keys and stop','Use R for an immediate stop. Once stationary, TurtleRider will save this pose as Dock A.','#stop-control-hint');
      if(!ready()){stoppedSince=0;return;}
      stoppedSince ||= performance.now();
      if(performance.now()-stoppedSince>1100)mark();
    }
  }
  function showArm(){
    const m=state.manipulator;
    if(!m.available||!m.feedback_valid){
      cue('05  /  Arm','Check arm feedback','Leave the arm supported. Wait for feedback or press F9 to finish.');return;
    }
    if($('tr52-arm-detail').hidden)cue('05  /  Arm','Open ARM','Keep the base stopped. Check that the support is secure and the arm path is clear.','#manipulator-hud');
    else if(m.busy)cue('05  /  Arm','Watch the arm','Release the controls. Wait for the motion to finish. R stops and holds the current pose.','#manipulator-status');
    else if(m.phase!=='on')cue('05  /  Arm','Select On only when clear','Keep hands and objects clear. Select On yourself, or use F9 to finish without moving the arm.','#manipulator-on');
    else if(Math.abs(m.rotation-armStart)<2)cue('05  /  Arm','Tap ← or →, then release','Check clearance first. A short press rotates the base. The arm holds when you release.','#arm-rotation');
    else if(m.gripper_toggle_ready&&!['closed','open','contact'].includes(m.gripper_state))
      cue('05  /  Arm','Check the empty gripper','If the jaws are clear, select Grip or Open fully. Press F9 to skip this step.','#arm-gripper-toggle');
    else phase='complete';
  }
  function step(){
    if(!state)return;
    if(state!==lastState){lastState=state;lastSeen=performance.now();}
    const inLobby=state.phase==='lobby'||(!state.session && ['connecting','error'].includes(state.phase));
    if(!inLobby)verified='';
    if(active() && (!current()||uploadError)){finish(false);return;}
    if(saving||phase==='exporting'||phase==='permission'||phase==='cut'||phase==='marking'||phase==='sending')return;
    if(phase==='done'&&!closed)return;
    if(!current()){
      if(state.phase==='playing'&&owned&&state.session!==activeSession){
        activeSession=state.session;phase='ready';detail='';stoppedSince=0;feedbackGap=null;
      }else if(state.phase==='playing'&&!owned&&state.mode==='paused'&&!modal&&!state.navigation.active&&
               !state.manipulator.busy&&(state.control_source==='keyboard'||
                 (state.rc100?.valid&&state.rc100.owner==='stop'&&state.rc100.buttons===0))&&
               [state.actual,state.command,state.output].every(m=>Math.abs(m.linear)<.005&&Math.abs(m.angular)<.03)){
        cue('Guided recording','Resume this session','Your current map and Home are still here. Release all controls before resuming.',
          '','Resume',()=>act(resume));return;
      }else{card.hidden=true;highlight(null);return;}
    }
    if(phase==='done')return;
    // A drive-only take records the unmodified driving HUD continuously.
    // Leave all input, safety indications and navigation decisions to the app.
    if(active()&&driveOnly){card.hidden=true;highlight(null);return;}
    if(phase==='intro'){
      if(elapsed()>6000||state.manipulator.busy||Math.abs(state.actual.linear)>.005||Math.abs(state.actual.angular)>.03){$('tour-intro').hidden=true;clip(1);}
      return;
    }
    if(modal){card.hidden=true;highlight(null);return;}
    $('tour-foot').textContent=active()?(recorder?.state==='paused'?'WAITING':'● REC')+'    /    F9 Finish':'';
    if(!fresh()&&!state.blocked&&state.control_source==='keyboard'){
      feedbackGap??=performance.now();
      if(performance.now()-feedbackGap<3000){
        action.disabled=driveAction.disabled=true;stoppedSince=0;
        return;
      }
    }else feedbackGap=null;
    action.disabled=driveAction.disabled=false;
    if(!fresh()||state.blocked||state.control_source==='controller'){
      stoppedSince=0;
      if(phase==='arm'&&state.manipulator.busy){showArm();return;}
      // R and completed arm commands can leave OpenCR in STOP. Only the
      // operator can request the keyboard back, with all controls released.
      if(state.control_source==='controller'&&state.rc100?.valid&&state.rc100.owner==='stop'&&
         state.rc100.buttons===0&&stopped()&&!state.navigation.active){
        cue('Controls','Robot stopped','Release all keys and remote buttons. Resume keyboard control when ready.',
          '','Resume keyboard',()=>act(resume));return;
      }
      cue('Safety check','Wait before moving',state.control_source==='controller'?'Release the remote and restore keyboard control. RC 6 stops the robot.':
        englishMessage(state.blocked)||'Wait for fresh wheel, LiDAR and pose feedback.');
      return;
    }
    if(phase==='ready'){
      cue('Recording','Ready to record',detail||(state.kind==='robot'&&state.ages.camera>2?
        'Camera offline. Wait for video or record the HUD only. Share this tab.':
        'Share only this tab. Choose Drive only for manual driving without prompts or navigation. F9 finishes either recording.'),
        '',ready()?'Guided recording':'',ready()?begin:null);return;
    }
    if(!active())return;
    if(stopped()&&!state.navigation.active){
      idleSince ||= performance.now();
      if(performance.now()-idleSince>7000&&recorder?.state==='recording')recorder.pause();
    }else wake();
    if(phase==='drive'&&state.home)showDrive();
    else if(phase==='mark-error')cue('03  /  Marker','Marker unavailable',detail,'',ready()?'Retry marker':'',mark);
    else if(phase==='marker'){
      if(elapsed()<2500){
        cue('03  /  Marker','Dock A saved','M saves a location and its heading. Open the map to see Home and your saved markers.','#marker-panel');
      }else{
        cue('03  /  Marker','Check the return route',detail||'Check the full route and the space to turn. Confirm only when everyone is clear.','#marker-panel',
          ready()?(state.manual_profile==='bold'?'Route clear · SAFE + Go Home':'Route clear · Go Home'):'',home);
      }
    }else if(phase==='home'){
      if(state.navigation.active)cue('04  /  Navigation','Returning to Home','Monitor the entire route. R cancels and stops. WASD takes back manual control.','#map');
      else if(ready()&&performance.now()-goalSent>1100){
        if(state.navigation.status==='도착')nextArm();
        else cue('04  /  Navigation','Navigation stopped','The guide will not send the goal again. Check the area before continuing.','','Continue to ARM',nextArm);
      }
    }else if(phase==='arm')showArm();
    else if(phase==='complete')cue('06  /  Finish','Press F9 to save and export','Keep the robot stopped. Leave the arm supported. F9 holds torque and combines your clips.','','Finish & export',()=>finish());
  }

  let inputVersion=0;
  window.addEventListener('blur',()=>{inputVersion++;});
  window.addEventListener('pointerdown',()=>{inputVersion++;},true);
  window.addEventListener('keydown',event=>{
    if(!event.isTrusted)return;
    inputVersion++;
    if(['intro','permission'].includes(phase)&&/^(Key[WASDM]|Arrow|Tab)/.test(event.code)){
      event.preventDefault();event.stopImmediatePropagation();return;
    }
    if(event.repeat)return;
    if(event.code==='F9'&&active()){event.preventDefault();finish();}
    if(active()){
      wake();
      if(phase==='intro'&&['KeyR','Escape'].includes(event.code))finish(false);
    }
  },true);
  window.addEventListener('pointerdown',()=>{if(active())wake();},true);
  window.addEventListener('beforeunload',event=>{if(active()||saving){event.preventDefault();event.returnValue='';}});
  setInterval(step,130);
})();
