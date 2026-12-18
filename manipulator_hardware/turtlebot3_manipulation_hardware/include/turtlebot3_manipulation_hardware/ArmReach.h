#pragma once
#include <array>
#include <cmath>

// OpenManipulator-X joint2/3/4 (IDs 12/13/14), in the calibrated URDF axes.
// Positive reach lowers the shoulder, unfolds the elbow and curls the wrist.
// Scale the whole step together; clamping each joint separately loses the shape.
struct ArmReach {
 static void step(std::array<double,4>& goal,const std::array<double,4>& actual,double delta) {
  const double ratio[3]={1.,-.55,.50};
  const double low[3]={-1.50,-.90,-1.70},high[3]={1.45,1.35,2.00};
  double scale=1.;
  for(int i=0;i<3;++i){
   const double d=ratio[i]*delta,q=goal[i+1];
   if(d==0)continue;
   // A pose outside the jogging envelope may only move back toward it.
   const double lo=std::fmin(low[i],q),hi=std::fmax(high[i],q);
   const double bound=d>0?hi:lo;
   scale=std::fmin(scale,std::fmax(0.,(bound-q)/d));
   const double tracking=d>0?actual[i+1]+.04:actual[i+1]-.04;
   scale=std::fmin(scale,std::fmax(0.,(tracking-q)/d));
  }
  for(int i=0;i<3;++i)goal[i+1]+=ratio[i]*delta*scale;
 }
};
