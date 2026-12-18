#include "turtlebot3_manipulation_hardware/turtlebot3_manipulation_system.hpp"
#include <algorithm>
#include <cstdlib>
#include <sstream>
#include <stdexcept>

namespace robotis { namespace turtlebot3_manipulation_hardware {
namespace {
int64_t steady_ns(){return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();}
double steady_s(){return steady_ns()/1e9;}
std::array<double,4> pose_env(const char* name,std::array<double,4> fallback){
 const char* value=std::getenv(name);if(!value)return fallback;
 std::string text(value);std::replace(text.begin(),text.end(),',',' ');std::istringstream in(text);
 for(double &number:fallback)if(!(in>>number)||!std::isfinite(number)||std::fabs(number)>3.142)throw std::runtime_error("Invalid manipulator pose setting");
 return fallback;
}
}

TurtleBot3ManipulationSystemHardware::~TurtleBot3ManipulationSystemHardware(){
 if(arm_executor_)arm_executor_->cancel();
 if(arm_thread_.joinable())arm_thread_.join();
 // OpenCR destructor only stops wheels. Never release the arm on shutdown.
}

bool TurtleBot3ManipulationSystemHardware::arm_lease_alive() const {
 return !arm_managed_ || (arm_lease_ns_.load()>0 && steady_ns()-arm_lease_ns_.load()<600000000);
}

void TurtleBot3ManipulationSystemHardware::init_arm_interface(){
 const char* rest_gripper=std::getenv("TURTLERIDER_ARM_REST_GRIPPER");
 const double rest_percent=rest_gripper?std::stod(rest_gripper):80.;
 if(!std::isfinite(rest_percent)||rest_percent<0||rest_percent>100)throw std::runtime_error("Invalid supported gripper percentage");
 arm_motion_.configure(pose_env("TURTLERIDER_ARM_NEUTRAL",{{0,-1,.7,.3}}),
                      pose_env("TURTLERIDER_ARM_REST",{{0,-2.1015536794,1.5109710761,.6273981422}}),-.01+.025*rest_percent/100.);
 arm_node_=std::make_shared<rclcpp::Node>("turtlerider_arm_hardware",rclcpp::NodeOptions().use_global_arguments(false));
 auto state_qos=rclcpp::QoS(1).reliable().transient_local();
 arm_publisher_=arm_node_->create_publisher<std_msgs::msg::String>("/turtlerider/manipulator/state",state_qos);
 auto lease_qos=rclcpp::QoS(1).reliable();lease_qos.lifespan(std::chrono::milliseconds(300));
 arm_lease_subscription_=arm_node_->create_subscription<std_msgs::msg::UInt64>("/turtlerider/manipulator/lease",lease_qos,
  [this](std_msgs::msg::UInt64::ConstSharedPtr message){
   const auto old=arm_lease_sequence_.exchange(message->data);
   if(old!=message->data)arm_lease_ns_=steady_ns();
  });
 auto jog_qos=rclcpp::QoS(1).best_effort();jog_qos.lifespan(std::chrono::milliseconds(250));
 arm_jog_subscription_=arm_node_->create_subscription<geometry_msgs::msg::TwistStamped>("/turtlerider/manipulator/jog",jog_qos,
  [this](geometry_msgs::msg::TwistStamped::ConstSharedPtr message){
   const double yaw=message->twist.angular.z,pitch=message->twist.angular.y;
   if(!std::isfinite(yaw)||!std::isfinite(pitch)||std::fabs(yaw)>1||std::fabs(pitch)>1)return;
   std::lock_guard<std::recursive_mutex> guard(arm_move_mutex_);
   arm_jog_yaw_=yaw;arm_jog_pitch_=pitch;arm_jog_received_=steady_s();
  });
 auto accept=[this](int request,std::string &message){
  std::lock_guard<std::recursive_mutex> guard(arm_move_mutex_);
  if(!arm_managed_){message="TurtleRider arm mode is not active";return false;}
  if(!arm_available_){message="Gradual torque firmware is not ready";return false;}
  if((rc_protocol_==0x32524354||rc_protocol_==0x33524354)&&(rc_buttons_.load()&512)){message="Release RC 6 emergency stop first";return false;}
  if(arm_busy_){message="Manipulator is transitioning";return false;}
  int empty=0;if(!arm_request_.compare_exchange_strong(empty,request)){message="Another arm request is pending";return false;}
  arm_busy_=true;
  message="Queued; hardware state confirms completion";return true;
 };
 arm_on_service_=arm_node_->create_service<std_srvs::srv::Trigger>("/turtlerider/manipulator/on",
  [accept](std::shared_ptr<std_srvs::srv::Trigger::Request>,std::shared_ptr<std_srvs::srv::Trigger::Response> response){response->success=accept(1,response->message);});
 arm_off_service_=arm_node_->create_service<std_srvs::srv::SetBool>("/turtlerider/manipulator/off",
  [accept](std::shared_ptr<std_srvs::srv::SetBool::Request> request,std::shared_ptr<std_srvs::srv::SetBool::Response> response){
   if(!request->data){response->success=false;response->message="Confirm the fixed physical arm support first";return;}
   response->success=accept(2,response->message);
  });
 arm_hold_service_=arm_node_->create_service<std_srvs::srv::Trigger>("/turtlerider/manipulator/hold",
  [this](std::shared_ptr<std_srvs::srv::Trigger::Request>,std::shared_ptr<std_srvs::srv::Trigger::Response> response){
   std::lock_guard<std::recursive_mutex> guard(arm_move_mutex_);
   arm_request_=3;response->success=true;response->message="Hold requested; no torque OFF";
  });
 arm_move_service_=arm_node_->create_service<rcl_interfaces::srv::SetParametersAtomically>("/turtlerider/manipulator/move",
  [this,accept](std::shared_ptr<rcl_interfaces::srv::SetParametersAtomically::Request> request,
                std::shared_ptr<rcl_interfaces::srv::SetParametersAtomically::Response> response){
   std::string axis;double value=0;int64_t id=-1;bool valid=request->parameters.size()==2;
   for(const auto &p:request->parameters){
    if(p.name=="move_id"&&p.value.type==2)id=p.value.integer_value;
    else if((p.name=="rotation"||p.name=="gripper")&&p.value.type==3){axis=p.name;value=p.value.double_value;}
    else if(p.name=="gripper_toggle"&&p.value.type==1&&p.value.bool_value){axis=p.name;}
    else valid=false;
   }
   if(!valid||id<0||axis.empty()||!std::isfinite(value)||(axis=="rotation"&&(value < -90||value>90))||(axis=="gripper"&&(value<0||value>100))){
    response->result.successful=false;response->result.reason="Invalid slider target";return;
   }
   if(!arm_slider_ready_){response->result.successful=false;response->result.reason="Manipulator On must finish before adjusting the arm";return;}
   std::lock_guard<std::recursive_mutex> guard(arm_move_mutex_);
   response->result.successful=accept(4,response->result.reason);
   if(response->result.successful){arm_move_axis_=axis;arm_move_value_=value;arm_move_id_=static_cast<uint64_t>(id);}
  });
 drive_claim_service_=arm_node_->create_service<rcl_interfaces::srv::SetParametersAtomically>("/turtlerider/drive/claim",
  [this](std::shared_ptr<rcl_interfaces::srv::SetParametersAtomically::Request> request,
         std::shared_ptr<rcl_interfaces::srv::SetParametersAtomically::Response> response){
   auto &result=response->result;
   if(request->parameters.size()!=1||request->parameters[0].name!="epoch"||request->parameters[0].value.type!=2){result.reason="Expected RC takeover epoch";return;}
   int64_t epoch=request->parameters[0].value.integer_value;
   if(!rc_valid_||!rc_supported_||!arm_lease_alive()||arm_busy_||epoch<0||uint64_t(epoch)!=rc_epoch_.load()||(rc_buttons_.load()&(15|16|256|512))){
    result.reason="Release the RC buttons and stop before taking over";return;
   }
   rc_claim_request_=epoch;result.successful=true;result.reason="Queued; wait for ROS ownership telemetry";
  });
 drive_stop_service_=arm_node_->create_service<std_srvs::srv::Trigger>("/turtlerider/drive/stop",
  [this](std::shared_ptr<std_srvs::srv::Trigger::Request>,std::shared_ptr<std_srvs::srv::Trigger::Response> response){
   rc_stop_request_=true;response->success=true;response->message="Wheel stop queued; arm torque unchanged";
  });
 arm_timer_=arm_node_->create_wall_timer(std::chrono::milliseconds(100),[this](){
  std_msgs::msg::String message;{std::lock_guard<std::mutex> guard(arm_json_mutex_);message.data=arm_json_;}
  if(!message.data.empty())arm_publisher_->publish(message);
 });
 arm_executor_=std::make_shared<rclcpp::executors::SingleThreadedExecutor>();arm_executor_->add_node(arm_node_);
 arm_thread_=std::thread([this](){try { arm_executor_->spin(); } catch(const std::exception &e) { RCLCPP_ERROR(arm_node_->get_logger(),"Arm service executor stopped: %s",e.what()); }});
}

void TurtleBot3ManipulationSystemHardware::read_arm_feedback(bool joints_valid){
 const double now=steady_s();
 if(now-arm_poll_at_<.1){if(!joints_valid)arm_feedback_.valid=false;return;}
 arm_poll_at_=now;uint8_t data[16]={0};
 if(!opencr_->arm_status(data)){arm_feedback_.valid=false;arm_available_=false;return;}
 arm_protocol_=uint32_t(data[0])|(uint32_t(data[1])<<8)|(uint32_t(data[2])<<16)|(uint32_t(data[3])<<24);
 arm_feedback_.valid=joints_valid&&arm_protocol_==0x345A314A;
 arm_feedback_.ready=data[8]==1;arm_feedback_.state=data[11];arm_feedback_.progress=data[12];
 arm_feedback_.ack=data[14];arm_feedback_.result=data[15];
 arm_feedback_.torque=arm_feedback_.valid?opencr_->get_data<uint8_t>(199,1):-1;
 arm_feedback_.position=opencr_->get_joint_positions();arm_feedback_at_=now;
 arm_feedback_.gripper=opencr_->get_gripper_position();
 arm_available_=arm_feedback_.valid&&arm_feedback_.ready;
}

void TurtleBot3ManipulationSystemHardware::update_arm_control(){
 const double now=steady_s();
 read_drive_feedback();
 if(rc_protocol_==0x33524354){update_mcu_arm_control();return;}
 const uint16_t buttons=rc_buttons_.load();
 const bool new_rc=rc_valid_&&rc_protocol_==0x32524354;
 const bool emergency=new_rc&&(buttons&512)&&rc_age_.load()<=450;
 int request;std::string move_axis;double move_value=0;uint64_t move_id=0;
 double keyboard_yaw=0,keyboard_pitch=0;
 {
  std::lock_guard<std::recursive_mutex> guard(arm_move_mutex_);
  request=arm_request_.exchange(0);
  if(emergency){request=3;arm_jog_yaw_=arm_jog_pitch_=arm_jog_received_=0;rc_stop_request_=true;}
  if(now-arm_jog_received_<=.25){keyboard_yaw=arm_jog_yaw_;keyboard_pitch=arm_jog_pitch_;}
  if(request==1||request==2||request==4)arm_busy_=true;
  if(request==4){move_axis=arm_move_axis_;move_value=arm_move_value_;move_id=arm_move_id_;}
 }
 // A deliberate accepted command belongs to this Pi controller. Wi-Fi/UI
 // heartbeat loss cannot cancel its trajectory or the MCU torque ramp.
 if(request==1||request==2||request==4){arm_local_authority_=true;++arm_command_sequence_;}
 else if(request==3)arm_local_authority_=false;
 if(request)arm_jog_rearm_=true;
 const bool rc_shift=new_rc&&(buttons&256);
 double yaw=keyboard_yaw,pitch=keyboard_pitch;
 if(rc_shift){
  yaw=rc_age_.load()<=250?double(bool(buttons&4))-double(bool(buttons&8)):0;
  pitch=rc_age_.load()<=250?double(bool(buttons&1))-double(bool(buttons&2)):0;
 }
 const bool jog_phase=arm_motion_.phase()==ArmMotion::ON||arm_motion_.phase()==ArmMotion::JOGGING;
 if(!jog_phase)arm_jog_rearm_=true;
 else if(yaw==0&&pitch==0)arm_jog_rearm_=false;
 if(arm_managed_&&!emergency&&!arm_jog_rearm_&&(arm_motion_.phase()==ArmMotion::ON||arm_motion_.phase()==ArmMotion::JOGGING)){
  if(arm_motion_.jog(yaw,pitch,now,arm_feedback_,true))arm_local_authority_=true;
 }
 const bool lease=arm_lease_alive()||arm_local_authority_;
 if(arm_protocol_==0x345A314A&&lease&&now-arm_lease_sent_at_>=.2){
  arm_lease_sent_at_=now;++arm_lease_byte_;opencr_->arm_write(413,arm_lease_byte_);
 }
 if(now-arm_feedback_at_>.35)arm_feedback_.valid=false;
 if(request==3)arm_motion_.hold(arm_feedback_);
 else if(request==1||request==2){
  if(!arm_motion_.request(request==1,request==2,now,arm_feedback_,lease))arm_motion_.hold(arm_feedback_,"팔 명령을 시작할 수 없습니다 · 모터 상태 확인");
 }
 else if(request==4){
  arm_reported_move_id_=move_id;
  const bool accepted=move_axis=="gripper_toggle"?arm_motion_.toggleGripper(now,arm_feedback_,lease):arm_motion_.slide(move_axis,move_value,now,arm_feedback_,lease);
  if(!accepted)arm_motion_.hold(arm_feedback_,"On 상태에서 정지 후 집게·팔을 조절하세요.");
 }
 if(arm_managed_){
  const auto output=arm_motion_.tick(now,arm_feedback_,lease);
  if(output.command>=0&&!opencr_->arm_write(410,static_cast<uint8_t>(output.command)))arm_motion_.hold(arm_feedback_,"모터 통신 확인 · 자세 유지");
  if(output.pose&&arm_feedback_.valid&&arm_feedback_.state==0){
   if(!opencr_->set_joint_positions(std::vector<double>(output.position.begin(),output.position.end())))arm_motion_.hold(arm_feedback_,"자세 명령 확인 · 토크 유지");
  }
  if(output.gripper&&arm_feedback_.valid&&arm_feedback_.state==0){
   if(!opencr_->set_gripper_position(output.gripper_position))arm_motion_.hold(arm_feedback_,"집게 통신 확인 · 토크 유지");
  }
 }
 if(arm_motion_.phase()==ArmMotion::OFF||arm_motion_.phase()==ArmMotion::HOLDING||arm_motion_.phase()==ArmMotion::ERROR)arm_local_authority_=false;
 {
  std::lock_guard<std::recursive_mutex> guard(arm_move_mutex_);
  arm_busy_=arm_motion_.busy()||arm_request_.load()!=0;
  arm_slider_ready_=!arm_busy_&&arm_managed_&&arm_available_&&arm_feedback_.torque==1&&arm_feedback_.state==0&&arm_motion_.phase()==ArmMotion::ON;
 }
 rc_previous_buttons_=buttons;update_drive_control();publish_arm_state();
}

void TurtleBot3ManipulationSystemHardware::update_mcu_arm_control(){
 const double now=steady_s();
 if(now-arm_mcu_polled_>=.08){
  arm_mcu_polled_=now;uint8_t data[12]={0};
  arm_mcu_valid_=opencr_->local_arm_status(data)&&
    (uint32_t(data[0])|(uint32_t(data[1])<<8)|(uint32_t(data[2])<<16)|(uint32_t(data[3])<<24))==0x31414D54;
  if(arm_mcu_valid_){
   arm_mcu_phase_=data[4];arm_mcu_progress_=data[5];arm_mcu_grip_=data[6];arm_mcu_next_=data[7];arm_mcu_owner_=data[8];
   arm_mcu_ack_=uint16_t(data[10])|(uint16_t(data[11])<<8);
   if(!arm_mcu_nonce_ready_){arm_mcu_nonce_=arm_mcu_ack_;arm_mcu_nonce_ready_=true;}
   if(arm_mcu_pending_&&arm_mcu_ack_==arm_mcu_expected_ack_){
    arm_mcu_pending_=false;
    if(data[9]){++arm_command_sequence_;arm_mcu_error_.clear();}
    else arm_mcu_error_="OpenCR가 팔 명령을 거절했습니다 · 상태와 RC 6 확인";
   }
  }
 }
 if(arm_mcu_pending_&&now-arm_mcu_sent_>2){
  // An accepted command can outlive a slow status poll. Keep matching its
  // original nonce until it arrives; never orphan the UI after two seconds.
  arm_mcu_error_="로봇측 처리 결과 수신 중";
 }
 int request=0;std::string axis;double value=0,yaw=0,pitch=0;uint64_t move_id=0;
 {
  std::lock_guard<std::recursive_mutex> guard(arm_move_mutex_);
  request=arm_request_.exchange(0);axis=arm_move_axis_;value=arm_move_value_;move_id=arm_move_id_;
  if(arm_lease_alive()&&now-arm_jog_received_<=.25){yaw=arm_jog_yaw_;pitch=arm_jog_pitch_;}
 }
 if(arm_managed_&&request){
  uint8_t command=request==4?(axis=="gripper_toggle"?4:axis=="rotation"?5:6):request;
  int16_t target=static_cast<int16_t>(std::lround(value*100.));
  arm_mcu_expected_ack_=++arm_mcu_nonce_;arm_mcu_sent_=now;arm_mcu_error_.clear();
  arm_mcu_pending_=opencr_->local_arm_request(command,target,0,0,arm_mcu_expected_ack_);
  if(!arm_mcu_pending_)arm_mcu_error_="팔 명령 전송 확인 필요 · 자동 재실행 없음";
  if(request==4)arm_reported_move_id_=move_id;
  arm_mcu_jogging_=false;
 }
 const bool rc_arm=rc_valid_&&rc_age_.load()<=450&&(rc_buttons_.load()&(256|512));
 if(rc_arm)arm_mcu_jogging_=false;
 if(arm_managed_&&!request&&!arm_mcu_pending_&&arm_mcu_valid_&&!rc_arm&&
    (yaw!=0||pitch!=0||arm_mcu_jogging_)&&now-arm_mcu_jog_sent_>=.05){
  // RC and keyboard use the exact same onboard coordinated-joint executor.
  if(arm_mcu_phase_==ArmMotion::ON||arm_mcu_phase_==ArmMotion::JOGGING){
   opencr_->local_arm_request(7,0,static_cast<int8_t>(yaw),static_cast<int8_t>(pitch),++arm_mcu_nonce_);
   arm_mcu_jog_sent_=now;
   arm_mcu_jogging_=yaw!=0||pitch!=0||arm_mcu_phase_==ArmMotion::JOGGING;
  }else arm_mcu_jogging_=false;
 }
 const bool busy=arm_mcu_phase_==ArmMotion::ENGAGING||arm_mcu_phase_==ArmMotion::MOVING_ON||
  arm_mcu_phase_==ArmMotion::MOVING_OFF||arm_mcu_phase_==ArmMotion::RELEASING||
  arm_mcu_phase_==ArmMotion::MOVING_SLIDER||arm_mcu_phase_==ArmMotion::JOGGING;
 {
  std::lock_guard<std::recursive_mutex> guard(arm_move_mutex_);
  arm_busy_=busy||arm_mcu_pending_||arm_request_.load()!=0;
  arm_slider_ready_=!arm_busy_&&arm_managed_&&arm_mcu_valid_&&arm_available_&&
   arm_feedback_.torque==1&&arm_feedback_.state==0&&arm_mcu_phase_==ArmMotion::ON;
 }
 arm_local_authority_=arm_mcu_owner_!=0;
 update_drive_control();publish_arm_state();
}

void TurtleBot3ManipulationSystemHardware::read_drive_feedback(){
 const double now=steady_s();
 if(now-rc_poll_at_<.05||(!rc_supported_&&rc_probe_failures_>=3))return;
 rc_poll_at_=now;uint8_t data[20]={0};
 if(!opencr_->drive_status(data)){rc_valid_=false;++rc_probe_failures_;return;}
 uint32_t magic=uint32_t(data[0])|(uint32_t(data[1])<<8)|(uint32_t(data[2])<<16)|(uint32_t(data[3])<<24);
 if(magic!=0x31524354&&magic!=0x32524354&&magic!=0x33524354){rc_valid_=false;++rc_probe_failures_;return;}
 rc_protocol_=magic;
 rc_supported_=true;rc_valid_=true;rc_probe_failures_=0;
 rc_buttons_=uint16_t(data[4])|(uint16_t(data[5])<<8);rc_mode_=data[6];rc_owner_=data[7];
 rc_epoch_=uint32_t(data[8])|(uint32_t(data[9])<<8)|(uint32_t(data[10])<<16)|(uint32_t(data[11])<<24);
 rc_age_=uint16_t(data[18])|(uint16_t(data[19])<<8);
}

void TurtleBot3ManipulationSystemHardware::update_drive_control(){
 if(!rc_supported_)return;
 const int gate=arm_managed_&&(rc_protocol_==0x33524354?arm_busy_.load():arm_motion_.gateWheels())?1:0;
 if(gate!=rc_last_gate_&&opencr_->arm_write(436,gate))rc_last_gate_=gate;
 if(rc_stop_request_.exchange(false)){
  rc_claim_request_=-1;opencr_->arm_write(437,0x5A);return;
 }
 int64_t epoch=rc_claim_request_.exchange(-1);
 if(epoch>=0&&rc_valid_&&uint64_t(epoch)==rc_epoch_.load()&&arm_lease_alive()&&!gate)opencr_->drive_claim(static_cast<uint32_t>(epoch));
}

void TurtleBot3ManipulationSystemHardware::publish_arm_state(){
 std::ostringstream out;
 const bool mcu=rc_protocol_==0x33524354;
 const char *phases[]={"waiting","off","engaging","moving_on","on","moving_off","releasing","holding","error","moving_slider","jogging"};
 const char *grips[]={"idle","opening","closing","contact","closed","open","interrupted"};
 const std::string phase=mcu?(arm_mcu_phase_<11?phases[arm_mcu_phase_]:"error"):
   arm_managed_?arm_motion_.name():(arm_feedback_.torque==0?"off":"holding");
 out<<"{\"protocol\":"<<arm_protocol_<<",\"managed\":"<<(arm_managed_?"true":"false")
    <<",\"valid\":"<<(arm_feedback_.valid?"true":"false")<<",\"ready\":"<<(arm_feedback_.ready?"true":"false")
    <<",\"phase\":\""<<phase<<"\",\"progress\":"<<(mcu?int(arm_mcu_progress_):arm_motion_.progress())<<",\"torque\":";
 if(arm_feedback_.valid)out<<arm_feedback_.torque;else out<<"null";
 out<<",\"lease_alive\":"<<((arm_lease_alive()||arm_local_authority_)?"true":"false")
    <<",\"autonomous_commands\":true,\"local_control\":"<<(arm_local_authority_?"true":"false")
    <<",\"mcu_executor\":"<<(mcu?"true":"false")<<",\"arm_owner\":"<<int(arm_mcu_owner_)
    <<",\"command_sequence\":"<<arm_command_sequence_<<",\"error\":\""<<(mcu?arm_mcu_error_:arm_motion_.error())<<"\"}";
 std::string state=out.str();state.pop_back();
 std::ostringstream sliders;
 sliders<<",\"sliders\":true,\"move_id\":"<<arm_reported_move_id_
        <<",\"jog_supported\":true,\"pitch\":"<<arm_feedback_.position[1]
        <<",\"gripper_toggle\":true,\"gripper_next\":\""<<((mcu?bool(arm_mcu_next_):arm_motion_.gripperNextOpen())?"open":"close")<<"\",\"gripper_state\":\""<<(mcu?(arm_mcu_grip_<7?grips[arm_mcu_grip_]:"idle"):arm_motion_.gripperStatus())<<"\""
        <<",\"rotation\":"<<arm_feedback_.position[0]*180./3.141592653589793
        <<",\"gripper\":"<<std::fmax(0.,std::fmin(100.,(arm_feedback_.gripper+.01)/.025*100.));
 if(rc_supported_)sliders<<",\"drive\":{\"protocol\":"<<rc_protocol_.load()<<",\"valid\":"<<(rc_valid_?"true":"false")
   <<",\"buttons\":"<<rc_buttons_.load()<<",\"mode\":"<<unsigned(rc_mode_.load())
   <<",\"owner\":"<<unsigned(rc_owner_.load())<<",\"epoch\":"<<rc_epoch_.load()<<",\"age_ms\":"<<rc_age_.load()<<"}";
 sliders<<"}";
 std::lock_guard<std::mutex> guard(arm_json_mutex_);arm_json_=state+sliders.str();
}

bool TurtleBot3ManipulationSystemHardware::legacy_arm_enable(){
 const double started=steady_s();
 opencr_->arm_write(413,++arm_lease_byte_);
 if(!opencr_->arm_write(410,0xA6))return false;
 while(steady_s()-started<7){
  opencr_->send_heartbeat(heartbeat_++);opencr_->arm_write(413,++arm_lease_byte_);
  const bool ok=opencr_->read_all();read_arm_feedback(ok);
  if(arm_feedback_.valid&&arm_feedback_.state==0&&arm_feedback_.torque==1)return true;
  std::this_thread::sleep_for(std::chrono::milliseconds(100));
 }
 opencr_->arm_write(410,0x5A);return false;
}
} }
