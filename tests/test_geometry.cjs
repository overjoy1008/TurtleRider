const assert=require('node:assert/strict');const g=require('../web/geometry.js');
const robot52={kind:'robot',robot_number:52,manipulator:{present:true}};
assert(g.rearArmEcho(robot52,184,109));
assert(g.rearArmEcho(robot52,180,300));
assert(!g.rearArmEcho(robot52,180,301));
for(const a of [0,90,157,203,270])assert(!g.rearArmEcho(robot52,a,100));
for(const change of [{kind:'demo'},{robot_number:53},{manipulator:{present:false}}])
 assert(!g.rearArmEcho({...robot52,...change},184,109));
assert(g.cameraRay(0,0)>0,'Left screen must sample ROS-positive-y (left), not right');
assert(g.cameraRay(0,1)<0,'Right screen must sample ROS-negative-y (right)');
assert(g.cameraRay(.4,.5)>.39,'A/positive yaw must turn camera left');
assert(g.screenYaw(.4)<0,'Map arrow must rotate counterclockwise on the screen');
const p=g.gridPoint(1,3,[1,2,Math.PI/2],.5);assert(Math.abs(p[0]-2)<1e-8);assert(Math.abs(p[1])<1e-8);
console.log('Camera/ROS/minimap handedness regression checks passed.');

for(const [bearing,x,y] of [[0,0,-1],[90,-1,0],[180,0,1],[270,1,0]]){
 const [px,py]=g.lidarPoint(bearing,1);
 assert(Math.hypot(px-x,py-y)<1e-8,'LiDAR direction '+bearing);
}
