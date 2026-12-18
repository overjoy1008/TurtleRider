"""RC takeover state; a released controller never replays an old ROS command."""
import time

PROTOCOL=0x31524354
PROTOCOLS=(PROTOCOL,0x32524354,0x33524354)


class RemoteControl:
    def __init__(self):
        self.supported=False;self.valid=False;self.mode=2;self.owner=1;self.epoch=0;self.buttons=0
        self.received=0.;self.keyboard_keys=frozenset();self.key_intent_epoch=None;self.claim_requested=False
        self.protocol=PROTOCOL

    def update(self,data,now=None):
        if not isinstance(data,dict) or data.get('protocol') not in PROTOCOLS:return False
        if data.get('valid') is not True:self.valid=False;return False
        owner=int(data.get('owner',3));mode=int(data.get('mode',2));epoch=int(data.get('epoch',0));buttons=int(data.get('buttons',0))
        if owner not in (1,2,3) or mode not in (1,2) or not 0<=epoch<=0xffffffff or not 0<=buttons<=1023:return False
        takeover=(not self.supported or epoch!=self.epoch) and owner!=1
        self.supported=True;self.valid=data.get('valid') is True
        self.protocol=data['protocol']
        self.mode,self.owner,self.epoch,self.buttons=mode,owner,epoch,buttons
        self.received=time.monotonic() if now is None else now
        if takeover:self.claim_requested=False;self.key_intent_epoch=None
        if owner==1:self.claim_requested=False
        return takeover and self.valid

    def observe_keys(self,keys):
        current=frozenset(keys)&{'w','a','s','d'}
        pressed=bool(current-self.keyboard_keys);self.keyboard_keys=current
        return pressed

    def request_claim(self,keys,now=None,explicit=False,stopped=True,new_press=None):
        if new_press is None:new_press=self.observe_keys(keys)
        if not self.supported or self.owner==1:return False
        now=time.monotonic() if now is None else now
        if not keys and not explicit:self.key_intent_epoch=None;return False
        if not self.valid or now-self.received>1.5:return False
        if new_press:self.key_intent_epoch=self.epoch
        if not stopped or self.buttons:return False
        if not (explicit or self.key_intent_epoch==self.epoch or self.claim_requested):return False
        self.claim_requested=True;return True

    def snapshot(self,now=None):
        now=time.monotonic() if now is None else now
        return {'supported':self.supported,'valid':self.valid and now-self.received<1.5,
                'shift_supported':self.protocol in (0x32524354,0x33524354),'standalone_arm':self.protocol==0x33524354,
                'stop_button':6 if self.protocol in (0x32524354,0x33524354) else 5,
                'mode':self.mode,'mode_name':'Rider' if self.mode==2 else 'ROS',
                'owner':{1:'ros',2:'remote',3:'stop'}[self.owner],'epoch':self.epoch,'buttons':self.buttons}
