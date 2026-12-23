'use strict';
(()=>{
  const dialog=$('doctor'), field=$('doctor-number');
  let robot=false, lastRows='', waiting=false, lastFailure='', pcShown=false;
  const software=()=>state?.connection?.software;
  const number=()=>/^\d{1,3}$/.test(field.value)&&+field.value>=1&&+field.value<=202?+field.value:null;
  const target=()=>number()?'tb3-'+String(number()).padStart(2,'0'):'';
  const connected=()=>state.kind==='robot'&&state.connected;
  const locked=()=>waiting||['installing','inspecting','connecting','powering','closing'].includes(state.phase)||
    state.robot_setup?.status==='installing'||!!state.arm_preparation?.busy;
  function open(onRobot){
    if(!state?.robot_setup||state.session)return;
    field.value=String(connected()?state.robot_number:selectedNumber()||Number(software()?.host?.slice(4))||state.robot_number||'');
    dialog.showModal();
    select(onRobot);
  }
  function select(onRobot){
    robot=onRobot;
    $('doctor-error').textContent='';
    $('doctor-pc').setAttribute('aria-pressed',String(!robot));
    $('doctor-robot').setAttribute('aria-pressed',String(robot));
    show('doctor-target',robot);
    if(!robot&&state.robot_setup?.status==='idle'&&!locked())request();
    render();
    if(robot&&!field.value)field.focus();
  }
  function draw(groups){
    const key=JSON.stringify(groups);
    if(lastRows===key)return;
    lastRows=key;
    const rows=$('doctor-groups');
    rows.replaceChildren();
    for(const g of groups){
      const row=document.createElement('div'),content=document.createElement('div');
      const title=document.createElement('strong'),detail=document.createElement('small'),tag=document.createElement('span');
      title.textContent=g.title;
      const missing=g.missing.length;
      row.className='doctor-row'+(missing?(g.optional?' optional':' missing'):'');
      tag.textContent=missing?(g.optional?'Optional':g.packages.length?missing+' missing':'Review'):'Ready';
      detail.textContent=missing?g.missing.join(' · '):g.detail;
      if(missing>3){
        const more=document.createElement('details'),summary=document.createElement('summary');
        summary.textContent=g.missing.slice(0,2).join(' · ')+'  +'+(missing-2);
        more.append(summary,detail);content.append(title,more);
      }else content.append(title,detail);
      if(missing&&!g.packages.length&&!g.optional)detail.textContent+=' — '+g.detail;
      row.append(content,tag);rows.append(row);
    }
  }
  function render(){
    if(!dialog.open||!state?.robot_setup)return;
    const failure=state.startup_failure;
    show('doctor-recovery',!!failure&&(!robot||target()===failure.host));
    if(failure){
      $('doctor-failure').textContent=failure.title+' · '+failure.host.toUpperCase();
      $('doctor-advice').textContent=failure.advice;
      $('doctor-log').textContent=failure.log?'Logs · '+failure.log:'';
    }
    const r=robot?(target()===software()?.host?software():null):state.robot_setup;
    const stop=locked(),busy=stop||(!robot&&r?.status==='checking');
    const packages=r?.packages||[],extras=r?.optional||[];
    const required=r?.install,optional=r?.install_optional;
    const mode=r?.status||'idle';
    const installing=mode==='installing', checking=['inspecting','checking'].includes(mode);
    const final=mode==='ready',readyForDrive=final&&robot&&!connected()&&state.robot_setup.status==='ready';
    const canCheck=robot?!!number():!connected()&&mode!=='restart';
    const summary=robot?target().toUpperCase():'This PC';
    const title=installing?'Installing software':checking?'Checking '+summary+'…':mode==='restart'?'Restart TurtleRider':
        mode==='error'?'Check interrupted':final?(robot?'Robot software ready':'PC ready'):mode==='missing'?'Setup needed':robot?'Check a robot':'Check this PC';
    $('doctor-headline').textContent=title;
    $('doctor-icon').dataset.mode=mode;
    $('doctor-icon').textContent=final?'✓':installing||checking?'':mode==='idle'?'→':mode==='restart'?'↻':'!';
    const advice=robot?'Use the same Wi-Fi. This check uses SSH and never starts the motors.':'Check installed packages, libraries and configuration files.';
    $('doctor-description').textContent=r?.message||(installing?'Confirm in Terminal. Leave both windows open.':
       checking?'Checking software and settings…':final?(robot?summary+' · Software verified. No motion requested.':'All required PC components are available.'):advice);
    if(!robot&&connected())$('doctor-description').textContent='Disconnect the robot before rechecking or installing on this PC.';
    draw(r?.groups||[]);
    const list=[...packages,...extras];
    show('doctor-plan',list.length>0);
    $('doctor-summary').textContent='Review packages ('+list.length+')';
    $('doctor-items').textContent=[packages.length?'Required\n'+packages.join('\n'):'',
      extras.length?'Optional\n'+extras.join('\n'):''].filter(Boolean).join('\n\n');
    $('doctor-notice').textContent=installing?'Enter Y in Terminal to continue. Use the administrator password for '+summary+'.':
      required||optional?((r.repository?'Includes the official ROS 2 repository. ':'')+
        'Review the list in Terminal before confirming. '+(robot?'No firmware changes or reboot.':'Ubuntu may ask for your password.')):'';
    field.disabled=stop||connected();
    $('doctor-scan').disabled=busy||!canCheck;
    $('doctor-scan').textContent=robot&&!r?'Check robot':'Check again';
    $('doctor-scan').classList.toggle('first-scan',robot&&!r);
    $('doctor-install').textContent=robot?'Install on '+summary:'Install on PC';
    $('doctor-extra').textContent=robot?'Install optional tools':'Install recording tools';
    show('doctor-files',!robot&&!!r?.files?.length);show('doctor-install',!!required);show('doctor-extra',!!optional);
    for(const id of ['doctor-install','doctor-extra','doctor-files'])$(id).disabled=busy||(!robot&&connected());
    $('doctor-done').textContent=readyForDrive?'Use '+summary:'Done';
    show('doctor-done',!!r&&!required&&!installing&&!checking);
    $('doctor-done').disabled=stop;
    $('doctor-close').disabled=installing;
    $('doctor-pc').disabled=$('doctor-robot').disabled=stop;
  }
  async function request(action=''){
    if(locked()||robot&&!number())return;
    $('doctor-error').textContent='';
    const url=robot?'setup/robot'+(action?'/'+action:''):'setup/'+(action||'check');
    const payload=robot?{number:number()}:{};
    if(action)payload.confirmed=true;
    waiting=true;render();
    try{await api(url,payload);}
    catch(error){$('doctor-error').textContent=englishMessage(error.message);}
    finally{waiting=false;render();}
  }
  $('doctor-open').onclick=()=>open(!!software()&&(connected()||software().status==='missing'||software().status==='error'));
  $('doctor-review').onclick=()=>open(true);
  $('doctor-close').onclick=()=>dialog.close();
  $('doctor-pc').onclick=()=>select(false);
  $('doctor-robot').onclick=()=>select(true);
  field.oninput=()=>{$('doctor-error').textContent='';render();};
  field.onkeydown=e=>{if(e.key==='Enter'&&!$('doctor-scan').disabled)request();};
  $('doctor-scan').onclick=()=>request();
  $('doctor-install').onclick=()=>request('install');
  $('doctor-files').onclick=()=>request('files');
  $('doctor-extra').onclick=()=>request(robot?'optional':'recording');
  $('doctor-done').onclick=()=>{
    if(robot&&software()?.host===target()&&software().status==='ready'&&!connected()&&state.robot_setup.status==='ready'){
      selectedMode='robot';$('robot-number').value=String(number());updateLobby();
    }
    dialog.close();
  };
  dialog.addEventListener('cancel',e=>{if($('doctor-close').disabled)e.preventDefault();});
  window.updateSystemCheck=(inGame)=>{
    show('doctor-open',!!state.robot_setup);
    if(inGame||!state.robot_setup){if(dialog.open)dialog.close();return;}
    const busy=locked();
    $('doctor-open').disabled=busy;
    $('doctor-open').classList.toggle('attention',software()?.status==='missing'||state.robot_setup.status==='missing');
    const failure=state.startup_failure;
    if(selectedMode!=='robot'||state.robot_setup.status==='ready')pcShown=false;
    if(failure&&failure.id!==lastFailure&&!busy){
      lastFailure=failure.id;
      if(!dialog.open)dialog.showModal();
      field.value=String(Number(failure.host.slice(4)));
      select(failure.robot);
      $('doctor-body').scrollTop=0;
    }else if(!failure&&!busy&&!pcShown&&selectedMode==='robot'&&state.robot_setup.status==='missing'){
      pcShown=true;
      if(!dialog.open)open(false);
    }
    if(dialog.open)render();
  };
})();
