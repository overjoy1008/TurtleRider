#pragma once
#include <array>
#include <cmath>
#include <cstdint>
#include <string>
#include "ArmReach.h"

struct ArmFeedback {
 bool valid=false,ready=false;int torque=-1;uint8_t state=2,progress=0,ack=0,result=0;
 std::array<double,4> position{{0,0,0,0}};
 double gripper=0;
};
struct ArmOutput {int command=-1;bool pose=false,gripper=false;double gripper_position=0;std::array<double,4> position{{0,0,0,0}};};

// Shared robot-side motion engine: OpenCR for RC5 firmware, Pi for older boards.
class ArmMotion {
 public:
  enum Phase{WAITING,OFF,ENGAGING,MOVING_ON,ON,MOVING_OFF,RELEASING,HOLDING,ERROR,MOVING_SLIDER,JOGGING};
  void configure(const std::array<double,4>& neutral,const std::array<double,4>& rest,double rest_gripper=.01){neutral_=neutral;rest_=rest;rest_gripper_=rest_gripper;}
  Phase phase()const{return phase_;}
  bool busy()const{return phase_==ENGAGING||phase_==MOVING_ON||phase_==MOVING_OFF||phase_==RELEASING||phase_==MOVING_SLIDER||phase_==JOGGING;}
  bool gateWheels()const{return busy();}
  int progress()const{return progress_;}
  const std::string &error()const{return error_;}
  bool gripperNextOpen()const{return gripper_next_open_;}
  // A recoverable transport pause keeps the accepted goal and restarts its
  // elapsed-time clock; it is not a new Hold or a new user command.
  void pause(double now){motion_at_=now;phase_start_=now;sent_at_=now;}
  const char* gripperStatus()const{return gripper_status_;}
  const char* name()const {
   switch(phase_){case OFF:return "off";case ENGAGING:return "engaging";case MOVING_ON:return "moving_on";
    case ON:return "on";case MOVING_OFF:return "moving_off";case RELEASING:return "releasing";
    case HOLDING:return "holding";case ERROR:return "error";case MOVING_SLIDER:return "moving_slider";case JOGGING:return "jogging";default:return "waiting";}
  }
  bool request(bool on,bool support,double now,const ArmFeedback& f,bool lease) {
   if(!lease||!f.valid||!f.ready||busy()||(!on&&!support))return false;
   gripper_toggle_=false;gripper_status_="idle";
   desired_on_=on;error_.clear();progress_=0;
   if(!on&&f.torque==0){phase_=OFF;return true;}
   phase_=ENGAGING;queue(0xA6,f);phase_start_=now;return true;
  }
  bool slide(const std::string& axis,double value,double now,const ArmFeedback& f,bool lease) {
   if(!lease||!f.valid||!f.ready||f.torque!=1||f.state!=0||phase_!=ON||busy()||!std::isfinite(value))return false;
   if((axis=="rotation"&&(value < -90||value>90))||(axis=="gripper"&&(value<0||value>100))||(axis!="rotation"&&axis!="gripper"))return false;
   start_=f.position;target_=start_;start_gripper_=f.gripper;target_gripper_=f.gripper;
   if(axis=="rotation")target_[0]=value*3.141592653589793/180.;
   else target_gripper_=-.01+.025*value/100.;
   double delta=0;for(int i=0;i<4;++i)delta=std::fmax(delta,std::fabs(target_[i]-start_[i]));
   duration_=std::fmax(1.,1.875*std::fmax(delta/.2,std::fabs(target_gripper_-start_gripper_)/.0075));
   gripper_toggle_=false;
   if(axis=="gripper"){gripper_next_open_=target_gripper_<start_gripper_;gripper_status_="idle";}
   motion_elapsed_=0;motion_at_=phase_start_=now;progress_=0;error_.clear();phase_=MOVING_SLIDER;return true;
  }
  bool toggleGripper(double now,const ArmFeedback& f,bool lease) {
   const bool opening=gripper_next_open_;
   if(!slide("gripper",opening?100.:0.,now,f,lease))return false;
   gripper_toggle_=true;gripper_closing_=!opening;gripper_next_open_=!opening;
   gripper_status_=opening?"opening":"closing";gripper_sample_=f.gripper;gripper_stall_=0;
   return true;
  }
  bool jog(double yaw,double pitch,double now,const ArmFeedback& f,bool lease) {
   if(!lease||!f.valid||!f.ready||f.torque!=1||f.state!=0||(phase_!=ON&&phase_!=JOGGING)||!std::isfinite(yaw)||!std::isfinite(pitch)||std::fabs(yaw)>1||std::fabs(pitch)>1)return false;
   if(phase_==ON){
    if(yaw==0&&pitch==0)return false;
    held_=f.position;held_gripper_=f.gripper;jog_v_yaw_=jog_v_pitch_=0;motion_at_=now;error_.clear();phase_=JOGGING;
   }
   jog_yaw_=yaw;jog_pitch_=pitch;jog_at_=now;return true;
  }
  void hold(const ArmFeedback& f,const std::string& reason="") {
   if(phase_==OFF&&f.torque==0)return;
   jog_yaw_=jog_pitch_=jog_v_yaw_=jog_v_pitch_=0;
   if(phase_==MOVING_SLIDER&&gripper_toggle_)gripper_status_="interrupted";
   gripper_toggle_=false;
   jog_yaw_=jog_pitch_=jog_v_yaw_=jog_v_pitch_=0;
   if(phase_!=HOLDING&&phase_!=ERROR)queue(0x5A,f);
   phase_=HOLDING;error_=reason;progress_=0;
  }
  ArmOutput tick(double now,const ArmFeedback& f,bool lease) {
   ArmOutput out;
   if(phase_==WAITING&&f.valid){phase_=f.torque==0?OFF:HOLDING;}
   if(!lease&&phase_!=OFF&&phase_!=WAITING)hold(f,"연결 끊김 · 자세 유지");
   if(pending_>=0){out.command=pending_;pending_=-1;awaiting_=true;sent_at_=now;return out;}
   if(awaiting_){
    if(f.ack==ack_){if(now-sent_at_>2){phase_=ERROR;error_="토크 응답 지연 · 자세 유지";queue(0x5A,f);}return out;}
    awaiting_=false;
    if(!f.result){phase_=ERROR;error_="토크 전환 거절 · 자세 유지";queue(0x5A,f);return out;}
   }
   if(!f.valid){if(busy())hold(f,"관절 통신 확인 · 자세 유지");return out;}
   if(f.state==3){phase_=ERROR;error_="모터 응답 확인 · 토크 유지";return out;}
   if(phase_==ENGAGING){
    progress_=f.progress;
    if(f.state==0){start_=f.position;target_=desired_on_?neutral_:rest_;start_gripper_=f.gripper;target_gripper_=desired_on_?f.gripper:rest_gripper_;phase_start_=now;motion_elapsed_=0;motion_at_=now;
     double max_delta=0;for(int i=0;i<4;++i)max_delta=std::fmax(max_delta,std::fabs(target_[i]-start_[i]));
     duration_=std::fmax(std::fmax(6.,std::ceil(max_delta/.24)*3.),1.875*std::fabs(target_gripper_-start_gripper_)/.005)/1.50;phase_=desired_on_?MOVING_ON:MOVING_OFF;}
   }
   if(phase_==JOGGING){
    if(!lease||f.state!=0){hold(f,"팔 수동 조정 중단 · 토크 유지");return out;}
    const double dt=std::fmin(.05,std::fmax(0.,now-motion_at_));motion_at_=now;
    if(now-jog_at_>.25)jog_yaw_=jog_pitch_=0;
    const double vy=.25*jog_yaw_,vp=.18*jog_pitch_;
    jog_v_yaw_=approach(jog_v_yaw_,vy,(vy==0?1.:.6)*dt);
    jog_v_pitch_=approach(jog_v_pitch_,vp,(vp==0?.7:.45)*dt);
    held_[0]=limitedStep(held_[0],jog_v_yaw_*dt,-1.5707963267948966,1.5707963267948966);
    ArmReach::step(held_,f.position,jog_v_pitch_*dt);
    held_[0]=std::fmax(f.position[0]-.06,std::fmin(f.position[0]+.06,held_[0]));
    out.pose=true;out.position=held_;out.gripper=true;out.gripper_position=held_gripper_;
    if(jog_yaw_==0&&jog_pitch_==0&&std::fabs(jog_v_yaw_)<1e-8&&std::fabs(jog_v_pitch_)<1e-8){phase_=ON;progress_=100;}
    return out;
   }
   if(phase_==MOVING_ON||phase_==MOVING_OFF||phase_==MOVING_SLIDER){
    if(!lease||f.state!=0){hold(f,"동작 중단 · 자세 유지");return out;}
    const double dt=std::fmin(.1,std::fmax(0.,now-motion_at_));motion_elapsed_+=dt;motion_at_=now;
    double u=std::fmin(1.,std::fmax(0.,motion_elapsed_/duration_));
    double s=u*u*u*(10.+u*(-15.+6.*u)); // Zero initial/final velocity and acceleration.
    out.pose=true;for(int i=0;i<4;++i)out.position[i]=start_[i]+(target_[i]-start_[i])*s;
    out.gripper=true;out.gripper_position=start_gripper_+(target_gripper_-start_gripper_)*s;
    progress_=static_cast<int>(u*100);
    if(phase_==MOVING_SLIDER&&gripper_toggle_){
     // Limit the tracking error while approaching an object; do not keep
     // commanding a fully closed jaw against a stalled gripper.
     out.gripper_position=std::fmax(f.gripper-.0009,std::fmin(f.gripper+.0009,out.gripper_position));
     if(std::fabs(f.gripper-gripper_sample_)>.0001){gripper_sample_=f.gripper;gripper_stall_=0;}
     else if(std::fabs(out.gripper_position-f.gripper)>.0003)gripper_stall_+=dt;
     else gripper_stall_=0;
     if(gripper_closing_&&f.gripper>-.0096&&gripper_stall_>=.65){
      // Position stall is contact evidence, not an independent object sensor.
      held_=target_;held_gripper_=f.gripper;out.gripper_position=held_gripper_;
      gripper_status_="contact";phase_=ON;progress_=100;return out;
     }
     if(!gripper_closing_&&gripper_stall_>=.8){hold(f,"집게 열림이 막혔습니다 · 현재 자세 유지");return ArmOutput{};}
    }
    if(u>=1){
     double error=0;for(int i=0;i<4;++i)error=std::fmax(error,std::fabs(target_[i]-f.position[i]));
     if(error<(phase_==MOVING_SLIDER?.03:.07)&&std::fabs(target_gripper_-f.gripper)<(gripper_toggle_?.0003:.001)){
      if(phase_==MOVING_ON||phase_==MOVING_SLIDER){
       if(phase_==MOVING_SLIDER&&gripper_toggle_)gripper_status_=gripper_closing_?"closed":"open";
       phase_=ON;held_=target_;held_gripper_=target_gripper_;
      }
      else{phase_=RELEASING;phase_start_=now;queue(0xA5,f);}
     }else if(now-phase_start_>duration_+5){hold(f,"목표 도착 또는 집게 접촉 확인 · 자세 유지");out.pose=false;out.gripper=false;}
    }
   }else if(phase_==ON){
    if(f.state!=0){hold(f,"자세 유지");return out;}
    out.pose=true;out.position=held_;out.gripper=true;out.gripper_position=held_gripper_;
   }else if(phase_==RELEASING){
    progress_=f.progress;
    if(f.state==2&&f.torque==0){phase_=OFF;progress_=100;}
    else if(f.state==5){hold(f,"받침 확인 필요 · 자세 유지");}
   }
   return out;
  }
 private:
  static double approach(double value,double target,double delta){return value+std::fmax(-delta,std::fmin(delta,target-value));}
  static double limitedStep(double value,double delta,double low,double high){
   if(value<low)return delta>0?std::fmin(low,value+delta):value;
   if(value>high)return delta<0?std::fmax(high,value+delta):value;
   return std::fmax(low,std::fmin(high,value+delta));
  }
  void queue(int command,const ArmFeedback& f){pending_=command;ack_=f.ack;awaiting_=false;}
  Phase phase_=WAITING;bool desired_on_=true,awaiting_=false;
  int pending_=-1,progress_=0;uint8_t ack_=0;
  double phase_start_=0,duration_=6,sent_at_=0,motion_elapsed_=0,motion_at_=0;
  double start_gripper_=0,target_gripper_=0,held_gripper_=0,rest_gripper_=.01;
  bool gripper_toggle_=false,gripper_closing_=false,gripper_next_open_=false;
  const char* gripper_status_="idle";
  double gripper_sample_=0,gripper_stall_=0;
  double jog_yaw_=0,jog_pitch_=0,jog_v_yaw_=0,jog_v_pitch_=0,jog_at_=0;
  std::array<double,4> neutral_{{0,-1,.7,.3}},rest_{{0,-2.1015536794,1.5109710761,.6273981422}},start_{{0,0,0,0}},target_{{0,0,0,0}},held_{{0,0,0,0}};
  std::string error_;
};
