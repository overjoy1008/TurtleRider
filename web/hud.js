'use strict';

// Display code only. All controls use the existing handlers in app.js.
const hud = (() => {
  const byId = id => document.getElementById(id);
  const find = selector => byId('game').querySelector(selector);
  const set = (selector, text) => { find(selector).textContent = text; };
  const missing = '—';
  const degrees = radians => radians * 180 / Math.PI;
  const label = (el, value) => {
    el.title = value;
    el.setAttribute('aria-label', value);
  };
  const expand = (id, open) => byId(id).setAttribute('aria-expanded', String(open));

  function panel(which) {
    const arm = which === 'arm', map = which === 'map', pad = which === 'pad';
    byId('tr52-arm-detail').hidden = !arm;
    byId('nav-panel').hidden = arm;
    byId('marker-panel').hidden = !map;
    byId('pad').hidden = !pad;
    expand('manipulator-hud', arm);
    expand('nav-panel', map);
    expand('map-toggle', map);
    expand('control-source', pad);
    byId('map-toggle').setAttribute('aria-label', map ? 'Collapse map' : 'Expand map and markers');
  }

  for (const [id, name] of [['manipulator-hud','arm'],['map-toggle','map'],['control-source','pad']]) {
    byId(id).onclick = () => panel(byId(id).getAttribute('aria-expanded') === 'true' ? null : name);
  }

  function header(s) {
    const rc = s.rc100 || {};
    const source = s.control_source;
    const remote = source === 'controller';
    const controller = remote && rc.supported && rc.valid;
    const stopKey = controller ? 'RC 6' : 'R';
    set('#session-title', s.kind === 'demo' ? 'DEMO' : s.profile.host.toUpperCase());
    set('#timer', [Math.floor(s.elapsed/60), s.elapsed%60].map(v => String(v).padStart(2,'0')).join(':'));
    set('#control-source-name', remote && !rc.valid ? 'RC ?' : {auto:'Auto', keyboard:'Keyboard', controller:'Controller'}[source] || missing);
    byId('control-source').dataset.source = source;
    byId('control-source').title = (rc.supported ? 'RC ' + rc.mode_name + ' · ' : '') + 'Show drive controls';
    find('.profiles').hidden = remote;
    byId('rc-mode').hidden = !remote;
    byId('rc-mode').classList.toggle('warning', !rc.valid || rc.owner === 'stop');
    set('#rc-mode', !rc.valid ? missing : rc.owner === 'stop' ? 'STOP' : rc.mode_name);
    set('#stop-key', stopKey);
    label(byId('stop-control-hint'), 'Emergency stop (' + stopKey + '). Arm torque is held.');
    find('.tr52-offline div').hidden = !rc.supported;
    const zero = s.manipulator?.zero_cw_deg;
    byId('arm-base-label').title = zero ? 'Zero includes ' + zero + '° clockwise calibration in this robot’s firmware' : 'Device default zero';
    set('#arm-control-hint', '↑ ↓ Reach · ← → Rotate' + (s.kind === 'demo' || rc.shift_supported ? ' · RC 5 + arrows' : ''));
    for (const name of ['safe','bold']) {
      const button = byId('profile-' + name);
      button.setAttribute('aria-pressed', String(s.manual_profile === name));
      button.disabled = s.phase !== 'playing';
    }
  }

  function motion(s) {
    const reading = s.hud?.motion;
    const data = Number.isFinite(reading?.linear) && Number.isFinite(reading?.angular) ? reading : null;
    const remote = s.control_source === 'controller';
    const limits = remote ? s.hardware_limits : s.limits;
    const v = data?.linear ?? 0, w = data?.angular ?? 0;
    const spin = Math.abs(v) <= .005 && Math.abs(w) > .03;
    const turn = w >= 0 ? limits.left : limits.right;
    const linear = v >= 0 ? limits.forward : limits.backward;
    const angle = Math.max(-1, Math.min(1, -w / Math.max(turn,.001)));
    const fraction = Math.min(1, spin ? Math.abs(angle) : Math.abs(v) / Math.max(linear,.001));
    const speed = spin ? Math.abs(degrees(w)) : 100*Math.abs(v);
    const limit = spin ? degrees(turn) : 100*linear;
    const gear = !data ? missing : spin ? (w > 0 ? '↶' : '↷') : v > .005 ? 'D' : v < -.005 ? 'R' : 'N';
    const origin = {encoders:'Wheel feedback', odom:'Odometry estimate', demo:'Simulation'}[data?.source];
    byId('game').dataset.unit = spin ? 'deg' : 'cm';
    set('#gear', gear);
    byId('gear').setAttribute('aria-label', {D:'Forward',R:'Reverse',N:'Stopped','↶':'Pivot left','↷':'Pivot right'}[gear] || 'Motion unavailable');
    set('#speed', data ? String(Math.round(speed)) : missing);
    set('.tr52-unit', spin ? '°/s' : 'cm/s');
    set('.tr52-cap b', Math.round(limit));
    byId('limits-button').title = (remote ? 'Hardware limit. ' : '') + 'Set PC speed limits';
    find('.tr52-readings').title = data
      ? origin + ' · ' + v.toFixed(3) + ' m/s · ' + (3.6*v).toFixed(2) + ' km/h · ' + w.toFixed(2) + ' rad/s'
      : 'Motion feedback unavailable';
    find('.tr52-level').setAttribute('width', (396*fraction).toFixed(2));
    const pointer = find('.tr52-pointer');
    pointer.setAttribute('cx', (198+196*angle).toFixed(2));
    pointer.setAttribute('cy', (-11+14*angle*angle).toFixed(2));
    pointer.setAttribute('opacity', Math.abs(w) > .03 ? '1' : '0');
    for (const side of ['left','right']) {
      const wheel = find('.tr52-wheel-' + side[0]);
      const value = data?.[side];
      wheel.classList.toggle('unavailable', !Number.isFinite(value));
      const scale = value < 0 ? s.hardware_limits.backward : s.hardware_limits.forward;
      wheel.dataset.reverse = String(value < 0);
      wheel.style.setProperty('--wheel-fill', (47*Math.min(1,Math.abs(value ?? 0)/scale)) + '%');
      label(wheel, side + ' wheel · ' + (Number.isFinite(value) ? (100*value).toFixed(1) + ' cm/s · ' + origin : 'unavailable'));
    }
    const trip = s.hud?.trip_m;
    set('.tr52-trip b', Number.isFinite(trip) ? trip.toFixed(1) : missing);
    label(find('.tr52-trip'), Number.isFinite(trip) ? 'Session distance · ' + trip.toFixed(2) + ' m · ' + origin : 'Session distance unavailable');
  }

  function battery(reading) {
    const charge = reading?.percent;
    const text = Number.isFinite(charge) ? (reading.estimated ? '≈' : '') + charge + '%' : missing;
    set('#battery', text);
    const meter = find('.tr52-battery');
    meter.classList.toggle('warning', Number.isFinite(charge) && charge <= 20);
    find('.tr52-charge').setAttribute('stroke-dasharray', (charge ?? 0) + ' 100');
    label(meter, reading ? 'Battery ' + text + (reading.volts ? ' · ' + reading.volts.toFixed(2) + ' V' : '') : 'Battery unavailable');
  }

  function lamp(id, number, unit, stale = false) {
    const el = byId(id), lamp = el.closest('.tr52-lamp');
    lamp.classList.toggle('stale', stale);
    lamp.classList.toggle('unavailable', number == null);
    const text = number == null ? missing : String(number).replace('-', '−');
    if (el.dataset.value === text + unit) return;
    el.dataset.value = text + unit;
    el.textContent = text;
    if (number != null && unit) {
      const small = document.createElement('small');
      small.textContent = (unit === '°' ? '' : ' ') + unit;
      el.append(small);
    }
  }

  function axis(name, value) {
    const tile = find('[data-sensor=' + name + ']');
    const angle = Number.isFinite(value) ? Math.round(value) : null;
    const n = Math.abs(angle);
    const [negative, positive, description] = {
      roll: ['L', 'R', 'Roll · Rear view, lower side'],
      pitch: ['↑', '↓', 'Pitch · Side view, nose up or down'],
      yaw: ['↷', '↶', 'Yaw · Top view, relative to IMU zero']
    }[name];
    const arrow = angle ? (angle < 0 ? negative : positive) : '';
    lamp('imu-' + name, angle == null ? null : arrow + n, '°', name !== 'yaw' && Math.abs(value) >= 10);
    tile.querySelector('g').setAttribute('transform','rotate(' + (name === 'yaw' ? -angle : angle || 0) + ' 18 18)');
    label(tile, description + ' · ' + (angle == null ? 'Unavailable' : value.toFixed(1) + '°'));
  }

  // Keep the display stable across short gaps. Never put a cached scan into robot state.
  let lastScan=null, scanSession=null, missingSince=null;
  function lidar(s) {
    const now=performance.now(), live=s.hud?.scan_mm;
    if(scanSession!==s.session || s.phase!=='playing'){
      scanSession=s.session;lastScan=null;missingSince=null;
    }
    if(live){lastScan=live;missingSince=null;}
    else if(s.phase==='playing')missingSince??=now;
    const delay=missingSince!==null && now-missingSince>=3000;
    if(delay)lastScan=null;
    const scan=live || lastScan;
    const held=!live && !!lastScan;
    find('.tr52-proximity').classList.toggle('held',held);
    const canvas = byId('lidar-scan'), ctx = canvas.getContext('2d');
    ctx.setTransform(1,0,0,1,150,150);
    ctx.clearRect(-150,-150,300,300);
    function arc(r, from, to, color, width) {
      ctx.beginPath(); ctx.arc(0,0,r,from,to);
      ctx.strokeStyle=color; ctx.lineWidth=width; ctx.stroke();
    }
    for (const r of [63,100,138]) arc(r,0,Math.PI*2,'#d8eef34d',2);
    for (let i=0;i<360;i+=15) {
      const a=i*Math.PI/180;
      arc(138,a-.009,a+.009,'#e5eef6a6',i%90 ? 7 : 14);
    }
    let nearest=Infinity, bearing=0;
    for (let i=0;i<(scan?.length || 0);i++) {
      const mm=scan[i];
      if (!Number.isFinite(mm) || mm < 0) continue;
      // TB3-52's folded arm reflects near 184°. Keep the raw dot, skip its alarm.
      const armEcho=RiderGeometry.rearArmEcho(s,i,mm);
      if (!armEcho && mm < nearest) { nearest=mm; bearing=i; }
      const close=!armEcho && mm<=350, radius=43+90*Math.sqrt(Math.min(mm/3500,1));
      const [x,y]=RiderGeometry.lidarPoint(i,radius);
      ctx.fillStyle=armEcho ? '#a1afbc80' : close ? '#ff3838' : '#d5f3ff';
      ctx.beginPath(); ctx.arc(x,y,close ? 6 : 2.9,0,Math.PI*2); ctx.fill();
      if (close) {
        const a=Math.atan2(y,x);
        arc(137,a-.055,a+.055,'#ff3838',12);
      }
    }
    const side=RiderGeometry.lidarSide(bearing);
    const cm=Number.isFinite(nearest) ? Math.round(nearest/10)+' cm' : missing;
    set('#lidar-nearest',cm);
    byId('lidar-nearest').classList.toggle('warning',nearest<=350);
    label(find('.tr52-proximity'), (held?'Last LiDAR scan · ':'LiDAR · ') + (cm===missing ? 'No current returns' : side+' · '+cm+' from base center'));
    return {nearest,bearing,side,delay};
  }

  function sensors(s, owned) {
    const demo = s.kind === 'demo', camera = s.camera_connection || {};
    const noVideo = !demo && (camera.busy || !Number.isFinite(s.ages.camera) || s.ages.camera > 2 || byId('camera').dataset.failed === 'true');
    byId('camera').classList.toggle('hidden', demo || noVideo);
    byId('demo-camera').classList.toggle('hidden', !demo);
    byId('camera-retry').disabled = demo || camera.busy || s.phase !== 'playing' || !owned;
    byId('camera-retry').title = demo ? 'Simulated view' : englishMessage(camera.error, 'Camera connection error') || 'Reconnect camera only';
    byId('camera-notice').hidden = !noVideo || s.phase !== 'playing';
    set('#camera-notice', camera.busy ? 'Reconnecting camera…' : 'Camera unavailable · Retrying every 5 s');
    lamp('feed-fps', demo ? 'SIM' : noVideo || !s.camera_fps ? null : Math.round(s.camera_fps), demo ? '' : 'fps', noVideo);
    for (const [key,id] of [['scan','scan-health'],['tf','tf-health']]) {
      const age = s.ages[key], available = Number.isFinite(age) && age >= 0 && age <= 60;
      const seconds = age >= 1;
      lamp(id, !available ? null : seconds ? age.toFixed(1) : Math.round(1000*age), seconds ? 's' : 'ms', !available || age > .3);
    }
    const attitude = s.hud?.attitude;
    for (const name of ['roll','pitch','yaw']) axis(name,attitude?.[name]);
    const tilt = attitude && Math.max(Math.abs(attitude.pitch), Math.abs(attitude.roll)) >= 10;
    const {nearest, bearing, side, delay} = lidar(s);
    // Display only. Collision monitoring uses the original clearance data.
    const near = nearest <= 350;
    find('.tr52-delay').hidden = !delay;
    find('.tr52-near').hidden = !near;
    find('.tr52-tilt').hidden = !tilt || near || delay;
    if (delay) set('.tr52-delay strong', s.ages.scan <= .3 ? 'SCAN FRAME' : 'SCAN DELAY');
    if (near) {
      set('.tr52-near span', side + ' PROXIMITY');
      set('.tr52-near strong', Math.round(nearest/10));
      find('.tr52-near svg').style.transform = 'rotate(' + (90-bearing) + 'deg)';
    }
    if (tilt) {
      const {pitch,roll} = attitude, nose = Math.abs(pitch) >= Math.abs(roll);
      const angle = nose ? pitch : roll;
      set('.tr52-tilt span', nose ? (pitch < 0 ? 'NOSE UP' : 'NOSE DOWN') : (roll > 0 ? 'LEFT UP' : 'RIGHT UP'));
      set('.tr52-tilt strong', Math.round(Math.abs(angle)));
      find('.tr52-tilt g').setAttribute('transform','rotate(' + Math.max(-30,Math.min(30,angle)) + ' 38 32)');
    }
  }

  function status(s) {
    const reason = s.output_reason || s.blocked;
    const rolling = Math.abs(s.output.linear) + Math.abs(s.output.angular) > .001;
    let main = '', detail = '';
    const remoteOwnsDrive = s.control_source === 'controller' && s.rc100?.valid && s.rc100.owner === 'remote';
    const telemetryLost = s.kind === 'robot' && !s.hud?.motion && !s.manipulator?.connected
      && ['scan','camera','tf','odom'].every(key => !(s.ages[key] <= 2));
    if (telemetryLost) {
      main = 'Robot feedback unavailable';
    } else if (s.mode === 'waiting_tf') {
      main = 'Waiting for stable pose'; detail = 'Navigation will retry automatically';
    } else if (s.mode === 'canceling') {
      main = 'Canceling goal';
    } else if (reason && !(remoteOwnsDrive && reason.startsWith('Controller'))) {
      main = s.control_source === 'controller' ? 'RC control' : rolling && s.output_reason ? 'Slowing' : 'Drive inhibited';
      detail = englishMessage(reason,'Check drive feedback');
    } else if (s.mode === 'paused' && !remoteOwnsDrive) {
      main = s.navigation.status === '도착' ? 'Arrived' : 'Paused';
    }
    if (s.phase !== 'playing') main = detail = '';
    set('#drive-state', main);
    set('#drive-detail', detail);
  }

  function offline(lost) {
    byId('game').dataset.view = lost ? 'lost' : 'live';
    find('.tr52-offline').hidden = !lost;
  }
  function render(s, owned) {
    offline(false);
    header(s);
    motion(s);
    battery(s.hud?.battery);
    sensors(s, owned);
    status(s);
  }
  return { render, offline, reset: () => panel(null) };
})();
