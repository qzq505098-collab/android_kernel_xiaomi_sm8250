"""Check the FocalTech code used by lmi with a simulated bus and input sink."""
import unittest

import test_lmi_audit as host

TOUCH = 'drivers/input/touchscreen/focaltech_touch/focaltech_core.c'
I2C = 'drivers/input/touchscreen/focaltech_touch/focaltech_i2c.c'


class FocalTechTests(unittest.TestCase):
    run_c = host.DriverTests.run_c

    def test_i2c_requires_complete_messages_and_preserves_retry_command(self):
        source = host.COMMON + r'''
#define I2C_RETRY_NUMBER 3
#define I2C_M_RD 1
#define U16_MAX UINT16_MAX
struct device { int unused; };
struct i2c_client { unsigned int addr; void *adapter; struct device dev; };
struct i2c_msg { unsigned int addr,flags; uint16_t len; u8 *buf; };
static struct mutex i2c_rw_access;
static unsigned int attempts, errors, expected_count;
static int responses[3];
static u8 expected_command;
static unsigned int expected_write_len, expected_read_len;
static int i2c_transfer(void *adapter,struct i2c_msg *msgs,int count) {
 assert(i2c_rw_access.locked && count==expected_count && attempts<3);
 assert(msgs[0].addr==0x38);
 if(expected_write_len) {
  assert(msgs[0].flags==0 && msgs[0].len==expected_write_len);
  assert(msgs[0].buf[0]==expected_command);
 }
 if(expected_read_len) {
  struct i2c_msg *read=&msgs[count-1];
  assert(read->addr==0x38 && read->flags==I2C_M_RD && read->len==expected_read_len);
  memset(read->buf,0x63,read->len);
 }
 return responses[attempts++];
}
#define dev_err_ratelimited(...) do { assert(!i2c_rw_access.locked); errors++; } while(0)
'''
        for prefix in ('static int fts_i2c_xfer(', 'int fts_i2c_read(', 'int fts_i2c_write('):
            source += host.function(I2C, prefix) + '\n'
        source += r'''
int main(void) {
 struct i2c_client client={.addr=0x38};
 char frame[8]={0x23}, request[2]={0x35,0x56};
 expected_count=2; expected_read_len=8; expected_write_len=1; expected_command=0x23;
 responses[0]=1; responses[1]=-EREMOTEIO; responses[2]=2;
 assert(fts_i2c_read(&client,frame,1,frame,8)==2 && attempts==3 && !errors);
 for(unsigned int i=0;i<sizeof(frame);i++) assert(frame[i]==0x63);
 attempts=0; frame[0]=0x23; responses[1]=1; responses[2]=0;
 assert(fts_i2c_read(&client,frame,1,frame,8)==-EIO && attempts==3 && errors==1);
 expected_count=1; expected_write_len=0; responses[0]=1; attempts=0;
 assert(fts_i2c_read(&client,NULL,0,frame,8)==1 && attempts==1 && errors==1);
 expected_write_len=2; expected_read_len=0; expected_command=0x35;
 responses[0]=0; responses[1]=1; attempts=0;
 assert(fts_i2c_write(&client,request,2)==1 && attempts==2 && errors==1);
 attempts=0; responses[0]=responses[1]=responses[2]=-ENXIO;
 assert(fts_i2c_write(&client,request,2)==-ENXIO && attempts==3 && errors==2);
 attempts=0;
 assert(fts_i2c_read(&client,NULL,0,NULL,0)==0);
 assert(fts_i2c_write(&client,NULL,0)==0);
 assert(fts_i2c_write(&client,NULL,1)==-EINVAL);
 assert(fts_i2c_write(&client,request,U16_MAX+1)==-EINVAL);
 assert(fts_i2c_read(&client,request,-1,frame,8)==-EINVAL);
 assert(fts_i2c_read(&client,NULL,0,frame,U16_MAX+1)==-EINVAL);
 assert(!attempts && !i2c_rw_access.locked);
 return 0;
}
'''
        self.run_c(source)

    def test_interrupt_releases_lpm_vote_after_error_or_one_shot_gesture(self):
        source = host.COMMON + r'''
#define FTS_ESDCHECK_EN 1
#define EVENT_INPUT 1
#define IRQ_HANDLED 1
#define FTS_ERROR(...) ((void)0)
typedef int irqreturn_t;
struct fts_ts_data {
 bool dev_pm_suspend;
 int dev_pm_suspend_completion;
 struct mutex report_mutex;
};
static unsigned int boosted, reports, reads, waits, vote_calls;
static bool esd, vote, normal_fingers_active;
static int result, resume_ready;
static void touch_irq_boost(void) { boosted++; }
static unsigned int msecs_to_jiffies(unsigned int ms) { return ms; }
static int wait_for_completion_timeout(int *completion,unsigned int timeout) {
 assert(!esd && timeout==700); waits++; return resume_ready;
}
static void fts_esdcheck_set_intr(int state) { assert(esd!=!!state); esd=state; }
static void lpm_disable_for_dev(bool on,char event) { assert(event==EVENT_INPUT); vote=on; vote_calls++; }
static int fts_read_touchdata(struct fts_ts_data *data) { assert(esd && vote); reads++; return result; }
static void fts_report_event(struct fts_ts_data *data) {
 assert(esd && vote && data->report_mutex.locked); reports++;
 if(!normal_fingers_active) lpm_disable_for_dev(false,EVENT_INPUT);
}
'''
        source += host.function(TOUCH, 'enum fts_frame_type {') + ';\n'
        source += host.function(TOUCH, 'static irqreturn_t fts_ts_interrupt(') + r'''
int main(void) {
 struct fts_ts_data data={0};
 assert(fts_ts_interrupt(0,NULL)==IRQ_HANDLED && !boosted);
 data.dev_pm_suspend=true;
 assert(fts_ts_interrupt(0,&data)==IRQ_HANDLED);
 assert(boosted==1 && waits==1 && !reads && !vote_calls && !esd);
 resume_ready=1;
 result=FTS_FRAME_GESTURE;
 assert(fts_ts_interrupt(0,&data)==IRQ_HANDLED && !vote && reads==1 && !esd);
 data.dev_pm_suspend=false;
 result=FTS_FRAME_FOD_ACTIVE;
 assert(fts_ts_interrupt(0,&data)==IRQ_HANDLED && vote && !esd);
 result=FTS_FRAME_GESTURE;
 assert(fts_ts_interrupt(0,&data)==IRQ_HANDLED && !vote && !esd);
 result=FTS_FRAME_TOUCH; normal_fingers_active=true;
 assert(fts_ts_interrupt(0,&data)==IRQ_HANDLED && vote && reports==1);
 normal_fingers_active=false;
 assert(fts_ts_interrupt(0,&data)==IRQ_HANDLED && !vote && reports==2);
 result=-EIO;
 assert(fts_ts_interrupt(0,&data)==IRQ_HANDLED && !vote && reports==2);
 assert(waits==2 && reads==6 && boosted==7 && !esd && !data.report_mutex.locked);
 return 0;
}
'''
        self.run_c(source)

    def test_fod_frame_classification_keeps_normal_touch_fallback(self):
        source = host.COMMON + r'''
#define FTS_REG_FOD_OUTPUT_ADDRESS 0xe1
#define FTS_INFO(...) ((void)0)
#define FTS_ERROR(...) ((void)0)
#define XIAOMI_TP_DEBUG(...) ((void)0)
#define pr_info(...) ((void)0)
enum {KEY_WAKEUP,KEY_GOTO,BTN_INFO,BTN_TOUCH,BTN_TOOL_FINGER,MT_TOOL_FINGER,
      ABS_MT_POSITION_X,ABS_MT_POSITION_Y,ABS_MT_WIDTH_MAJOR,ABS_MT_WIDTH_MINOR,ABS_MT_TRACKING_ID};
struct fts_ts_data {
 void *client,*input_dev;
 struct mutex report_mutex;
 int old_point_id,fod_status;
 bool finger_in_fod,point_id_changed,fod_finger_skip,suspended;
};
static int irq_num,fod_overlap_aera;
static unsigned int slots, synced, wake_events;
static u8 frame_type, frame_up;
static int read_result=2;
static int fts_i2c_read(void *client,u8 *cmd,int write_len,u8 *reply,int read_len) {
 assert(*cmd==FTS_REG_FOD_OUTPUT_ADDRESS && write_len==1 && read_len==9);
 memset(reply,0,read_len);
 reply[0]=3; reply[1]=frame_type; reply[8]=frame_up;
 return read_result;
}
static void input_report_key(void *input,int key,int value) { if(key==KEY_WAKEUP) wake_events++; }
static void input_report_abs(void *input,int key,int value) {}
static void input_mt_slot(void *input,int slot) { assert(slot==3); slots++; }
static void input_mt_report_slot_state(void *input,int type,bool enabled) {}
static void input_sync(void *input) { synced++; }
'''
        source += host.function(TOUCH, 'enum fts_frame_type {') + ';\n'
        # Match the definition; the driver also contains a forward declaration.
        source += host.function(TOUCH, 'static int fts_read_and_report_foddata(struct fts_ts_data *data)\n{') + r'''
int main(void) {
 struct fts_ts_data data={.suspended=true,.old_point_id=0xff};
 frame_type=0x24;
 assert(fts_read_and_report_foddata(&data)==FTS_FRAME_GESTURE && wake_events==2 && synced==2);
 frame_type=0x26;
 assert(fts_read_and_report_foddata(&data)==FTS_FRAME_GESTURE && !slots);
 data.fod_status=1;
 assert(fts_read_and_report_foddata(&data)==FTS_FRAME_FOD_ACTIVE && slots==1 && data.finger_in_fod);
 frame_up=1;
 assert(fts_read_and_report_foddata(&data)==FTS_FRAME_GESTURE && slots==2 && !data.finger_in_fod);
 frame_up=0; data.suspended=false;
 assert(fts_read_and_report_foddata(&data)==-EINVAL && slots==2);
 read_result=-EIO;
 assert(fts_read_and_report_foddata(&data)==-EIO && !data.report_mutex.locked);
 return 0;
}
'''
        self.run_c(source)


if __name__ == '__main__':
    unittest.main()
