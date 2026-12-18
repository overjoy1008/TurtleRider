/* ROS is x-forward, y-left, positive yaw counterclockwise. Screen x grows right. */
(function(root){const geometry={
 lidarSide(bearing){return ['FRONT','FRONT LEFT','LEFT','REAR LEFT','REAR','REAR RIGHT','RIGHT','FRONT RIGHT'][Math.round(bearing/45)%8];},
 rearArmEcho(state,bearing,mm){
  return state.kind==='robot' && state.robot_number===52 && state.manipulator?.present===true &&
   Number.isFinite(mm) && mm>=0 && mm<=300 && geometry.lidarSide(bearing)==='REAR';
 },
 lidarPoint(bearing,radius){const a=bearing*Math.PI/180;return [-Math.sin(a)*radius,-Math.cos(a)*radius];},
 cameraRay(yaw,u,fov=1.22){return yaw+(.5-u)*fov;},
 screenYaw(yaw,originYaw=0){return originYaw-yaw;},
 gridPoint(x,y,origin,resolution){const dx=x-origin[0],dy=y-origin[1],c=Math.cos(origin[2]),s=Math.sin(origin[2]);return [(c*dx+s*dy)/resolution,(-s*dx+c*dy)/resolution];}
};if(typeof module!=='undefined')module.exports=geometry;else root.RiderGeometry=geometry;})(globalThis);
