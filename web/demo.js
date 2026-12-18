'use strict';

// Render the same walls and obstacle footprints used by Demo.move and Demo.scan.
// This canvas is only used in demo sessions. Robot sessions display the MJPEG feed.
function drawDemo() {
  const canvas = $('demo-camera'), [w,h] = canvasSize(canvas);
  if (!w || !h || !state?.world || !state.pose) return;
  const ctx = canvas.getContext('2d'), p = state.pose;
  const key = [state.session, w, h, p.x, p.y, p.yaw].join('/');
  if (drawDemo.last === key) return;
  drawDemo.last = key;
  const horizon = h * .46, eye = .38, ceiling = 1.56;
  const focal = w / (2 * Math.tan(RiderGeometry.cameraRay(0, 0)));
  const c = Math.cos(p.yaw), s = Math.sin(p.yaw);
  const [south,north,west,east,...obstacles] = state.world;
  const x0 = west[2], x1 = east[0], y0 = south[3], y1 = north[1];

  // Clip each surface at the near plane before projecting the robot's view.
  function face(points, color) {
    const view = points.map(([x,y,z]) => {
      const dx=x-p.x, dy=y-p.y;
      return [s*dx-c*dy, eye-z, c*dx+s*dy];
    });
    const near = .045;
    let prev = view.at(-1);
    ctx.beginPath();
    for (const curr of view) {
      if ((prev[2] > near) !== (curr[2] > near)) {
        const t = (near-prev[2])/(curr[2]-prev[2]);
        ctx.lineTo(w/2+focal*(prev[0]+(curr[0]-prev[0])*t)/near,
          horizon+focal*(prev[1]+(curr[1]-prev[1])*t)/near);
      }
      if (curr[2] > near) ctx.lineTo(w/2+focal*curr[0]/curr[2],horizon+focal*curr[1]/curr[2]);
      prev = curr;
    }
    ctx.closePath();
    ctx.fillStyle=color;
    ctx.fill();
  }

  function flat(a,b,c,d,z,color) {
    face([[a,b,z],[c,b,z],[c,d,z],[a,d,z]],color);
  }
  function elevation(x,y,dx,dy) {
    return (u0,z0,u1,z1,color) => {
      const left=x+dx*u0, top=y+dy*u0, right=x+dx*u1, bottom=y+dy*u1;
      face([[left,top,z0],[right,bottom,z0],[right,bottom,z1],[left,top,z1]],color);
    };
  }
  function gradient(y0,y1,...stops) {
    const fill=ctx.createLinearGradient(0,y0,0,y1);
    stops.forEach((color,i)=>fill.addColorStop(i/(stops.length-1),color));
    return fill;
  }

  ctx.fillStyle=gradient(0,horizon,'#4a565c','#879392','#c9d7cf');
  ctx.fillRect(0,0,w,horizon);
  ctx.fillStyle=gradient(horizon,h,'#dddcd1','#a5aaa6','#5e696a');
  ctx.fillRect(0,horizon,w,h);
  for(let n=-4;n<=4;n++) {
    flat(x0,n-.005,x1,n+.005,0,'#28353555');
    flat(n-.005,y0,n+.005,y1,0,'#28353555');
    flat(n-.026,y0,n+.026,y1,ceiling,'#37464c');
    flat(x0,n-.026,x1,n+.026,ceiling,'#37464c');
    for(let j=-4;j<4;j+=2) {
      flat(n+.09,j+.44,n+.91,j+.54,ceiling,'#e5f4ef');
      flat(n+.09,j+.45,n+.91,j+.53,0,'#fff8d916');
    }
  }
  for(const sign of [-1,1]) {
    flat(x0,sign*.86,x1,sign*.91,0,'#d2a447');
    flat(x0,sign*.91,x1,sign*.92,0,'#4f544fc9');
  }

  function wall(surface,length) {
    surface(0,0,length,ceiling,gradient(0,horizon+h*.13,'#55636a','#94a49f','#b8beb5'));
    surface(0,.0,length,.055,'#495758');
    surface(0,.52,length,.55,'#c09543');
    surface(0,ceiling-.12,length,ceiling,'#34434b');
    const panel = length/8;
    for(let i=0;i<8;i++){
      const u=i*panel;
      surface(u,.0,u+.045,ceiling,'#4f6167');
      surface(u+.045,.0,u+.07,ceiling,'#d5dbce');
      surface(u+.1,.08,u+panel-.03,1.29,'#415259');
      surface(u+.13,.11,u+panel-.06,1.26,gradient(0,horizon,'#374750','#75878c','#96a9ad'));
      for(let z=.18;z<=1.25;z+=.085)surface(u+.13,z,u+panel-.06,z+.009,'#283e496b');
      surface(u+.13,.52,u+panel-.06,.55,'#c0a05c');
      surface(u+.13,.81,u+panel-.06,1.12,'#32474e');
      surface(u+.15,.83,u+panel-.08,1.1,gradient(0,horizon,'#91a8ad','#d4e4e1','#f6faed'));
      for(let a=1;a<=3;a++)surface(u+.13+a*(panel-.19)/4,.82,u+.145+a*(panel-.19)/4,1.11,'#587075');
      surface(u+.19,.22,u+.4,.245,'#35444a');
    }
  }
  wall(elevation(x0,y0,1,0),x1-x0);
  wall(elevation(x0,y1,1,0),x1-x0);
  wall(elevation(x0,y0,0,1),y1-y0);
  wall(elevation(x1,y0,0,1),y1-y0);

  function cartons(surface,length,lit) {
    const count=Math.max(1,Math.round(length/.56)), width=length/count;
    for(let i=0;i<count;i++)for(let row=0;row<2;row++) {
      const u=i*width, z=.06+row*.38;
      surface(u,z,u+width,z+.38,'#503a29');
      surface(u+.003,z+.004,u+width-.004,z+.376,lit?'#b48b60':'#896546');
      surface(u+.003,z+.35,u+width-.004,z+.375,lit?'#c9a476':'#9b7954');
      surface(u+width*.43,z+.255,u+width*.57,z+.376,lit?'#dfc18e':'#b3966d');
      surface(u+.035,z+.21,u+.169,z+.3,'#e4dcc4');
      for(let j=0;j<3;j++)surface(u+.047,z+.223+j*.024,u+.14-.012*j,z+.232+j*.024,'#65645a');
    }
    surface(0,0,length,.06,'#45372e');
    surface(0,.04,length,.058,'#77604b');
  }
  const distance=([a,b,c,d])=>Math.hypot((a+c)/2-p.x,(b+d)/2-p.y);
  for(const [a,b,c,d] of obstacles.sort((l,r)=>distance(r)-distance(l))) {
    flat(a-.08,b-.06,c+.08,d+.06,0,'#10151b49');
    if(p.x<a || p.x>c)cartons(elevation(p.x<a?a:c,b,0,1),d-b,true);
    if(p.y<b || p.y>d)cartons(elevation(a,p.y<b?b:d,1,0),c-a,false);
  }
  const light=ctx.createRadialGradient(w*.51,h*.42,0,w*.51,h*.42,.62*w);
  light.addColorStop(0,'#ffffeb1c');light.addColorStop(.52,'#fffce900');light.addColorStop(1,'#09131c66');
  ctx.fillStyle=light;ctx.fillRect(0,0,w,h);
}
