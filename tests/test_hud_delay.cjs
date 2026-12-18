'use strict';

// Drive the real HUD with a monotonic test clock. No robot or browser required.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
let now = 0;
const nodes = new Map();
const ctx = {
  setTransform(){}, clearRect(){this.dots = 0;}, beginPath(){}, arc(){},
  stroke(){}, fill(){this.dots++;},
};
function element(selector) {
  if (!nodes.has(selector)) {
    const classes = new Set();
    nodes.set(selector, {
      dataset:{}, style:{setProperty(){}}, getContext:()=>ctx,
      setAttribute(){}, append(){}, closest:element, querySelector:element,
      classList:{
        toggle(name, on){if (on) classes.add(name); else classes.delete(name);},
        contains:name=>classes.has(name),
      },
    });
  }
  return nodes.get(selector);
}
const hud = vm.runInNewContext(fs.readFileSync(require.resolve('../web/hud.js'), 'utf8')+'\nhud', {
  RiderGeometry:require('../web/geometry.js'), performance:{now:()=>now},
  englishMessage:()=>'', document:{getElementById:name=>element('#'+name),createElement:element},
});
const limits = {left:1, right:1, forward:1, backward:1};
const s = {
  session:'first', phase:'playing', kind:'robot', robot_number:52, elapsed:1,
  profile:{host:'tb3-52'}, control_source:'keyboard', manipulator:{present:true},
  limits, hardware_limits:limits, output:{linear:0,angular:0}, hud:{}, ages:{camera:0, tf:0},
};
const scan = Array(360).fill(null);
scan[0] = 720;
scan[184] = 109;
function frame(time, data, distance, held, delay, dots) {
  now = time;
  s.hud.scan_mm = data;
  s.ages.scan = data ? .1 : 1;
  hud.render(s, true);
  assert.equal(s.hud.scan_mm, data, 'display must not supply a cached frame to the robot');
  assert.equal(element('#lidar-nearest').textContent, distance);
  assert.equal(element('.tr52-proximity').classList.contains('held'), held);
  assert.equal(!element('.tr52-delay').hidden, delay);
  assert.equal(ctx.dots, dots);
}
frame(0, scan, '72 cm', false, false, 2);
assert(element('.tr52-near').hidden);
frame(10, null, '72 cm', true, false, 2);
frame(3009, null, '72 cm', true, false, 2);
frame(3010, null, '—', false, true, 0);
assert.equal(element('.tr52-delay strong').textContent, 'SCAN DELAY');
frame(3100, [230], '23 cm', false, false, 1);
assert(!element('.tr52-near').hidden);
frame(3200, null, '23 cm', true, false, 1);
frame(6100, scan, '72 cm', false, false, 2);
frame(6200, null, '72 cm', true, false, 2);
frame(9100, null, '72 cm', true, false, 2);
s.session = 'second';
frame(9200, null, '—', false, false, 0);
frame(12200, null, '—', false, true, 0);
frame(12500, scan, '72 cm', false, false, 2);
console.log('LiDAR hold, delay, recovery and session isolation passed.');
