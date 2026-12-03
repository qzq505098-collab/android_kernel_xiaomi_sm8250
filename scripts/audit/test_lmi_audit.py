"""Exercise actual lmi driver functions with host memory/UB sanitizers."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(os.environ.get('AUDIT_SOURCE_ROOT', Path(__file__).resolve().parents[2]))
CC = shutil.which('clang') or shutil.which('gcc')
if not CC:
    raise RuntimeError('A host C compiler is required; do not silently skip source checks')


def function(path, prefix):
    source = (ROOT / path).read_text()
    start = source.index(prefix)
    brace = source.index('{', start)
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == '{':
            depth += 1
        elif source[index] == '}':
            depth -= 1
            if not depth:
                return source[start:index + 1]
    raise ValueError(prefix)


COMMON = r'''
#define _GNU_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#include <string.h>
#include <limits.h>
#include <errno.h>
#include <ctype.h>
#include <sys/types.h>
typedef uint8_t u8;
typedef uint32_t u32;
#define __user
#define GFP_KERNEL 0
#define PAGE_SIZE 4096
#define U8_MAX UINT8_MAX
#define BIT(n) (1UL << (n))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define container_of(p, type, member) ((type *)((char *)(p) - offsetof(type, member)))
#define clamp(x, lo, hi) ((x) < (lo) ? (lo) : (x) > (hi) ? (hi) : (x))
struct mutex { int locked; };
static void mutex_init(struct mutex *m) { m->locked = 0; }
static void mutex_lock(struct mutex *m) { assert(!m->locked); m->locked = 1; }
static int mutex_lock_interruptible(struct mutex *m) { mutex_lock(m); return 0; }
static void mutex_unlock(struct mutex *m) { assert(m->locked); m->locked = 0; }
static int allocation_fail, allocated, released;
static void *kmalloc(size_t n, int flags) {
    if (allocation_fail) return NULL;
    void *p = malloc(n); assert(p); allocated++; return p;
}
static void *kzalloc(size_t n, int flags) {
    void *p = kmalloc(n, flags); if(p) memset(p, 0, n); return p;
}
static void kfree(void *p) { if(p) { released++; free(p); } }
static char *kstrndup(const char *s, size_t n, int flags) {
    n = strnlen(s, n); char *p = kmalloc(n+1, flags);
    if(p) { memcpy(p,s,n); p[n]=0; } return p;
}
static int kstrtoint(const char *s, unsigned int base, int *v) {
    char *end; errno = 0; long n = strtol(s, &end, base);
    if(errno == ERANGE || n < INT_MIN || n > INT_MAX) return -ERANGE;
    if(s == end || (*end && !(end[0]=='\n' && !end[1]))) return -EINVAL;
    *v = n; return 0;
}
static int scnprintf(char *s, size_t n, const char *fmt, ...) {
    va_list args; va_start(args,fmt); int result=vsnprintf(s,n,fmt,args); va_end(args);
    return result < 0 ? result : n == 0 ? 0 : (size_t)result >= n ? (int)n-1 : result;
}
'''

AW = 'drivers/leds/leds-aw2015.c'
IR = 'drivers/media/rc/ir-spi-lmi.c'
XLOG = 'drivers/char/xlogchar.c'
MSM_PERF = 'drivers/soc/qcom/msm_performance.c'
KGSL = 'drivers/gpu/msm/kgsl_pwrscale.c'
AW_BASE = COMMON + r'''
struct aw2015_led;
struct aw2015_platform_data {
 int imax, currents[4], delay_time_ms, rise_time_ms, hold_time_ms;
 int fall_time_ms, slot_time_ms, off_time_ms;
 struct aw2015_led *led;
 u8 cex, mpulse;
};
struct device { void *data; int kobj; };
struct device_attribute { int unused; };
struct led_classdev {
 const char *name; const void *default_trigger;
 unsigned int max_brightness;
 void *blink_set, *brightness_set;
 struct device *dev;
};
struct i2c_client { struct device dev; };
struct work_struct { int unused; };
struct aw2015_led {
 struct i2c_client *client; struct led_classdev cdev;
 struct aw2015_platform_data *pdata; struct work_struct brightness_work;
 struct mutex lock; int num_leds, id; bool right;
};
static void *dev_get_drvdata(struct device *d) { return d->data; }
#define MAX_DELAY_TIME_MS 15
#define MAX_RISE_TIME_MS 15
#define MAX_HOLD_TIME_MS 15
#define MAX_FALL_TIME_MS 15
#define MAX_SLOT_TIME_MS 7
#define MAX_OFF_TIME_MS 15
'''


class DriverTests(unittest.TestCase):
    def run_c(self, source):
        with tempfile.TemporaryDirectory(prefix='lmi-audit-') as directory:
            folder = Path(directory)
            path = folder / 'test.c'
            path.write_text(source)
            binary = folder / 'test'
            subprocess.run([CC, '-std=gnu11', '-O1', '-g', '-Wall', '-Wextra', '-Werror',
                            '-Wno-unused-function', '-Wno-unused-parameter',
                            '-Wno-unused-variable', '-Wno-unused-but-set-variable',
                            '-Wno-sign-compare', '-fsanitize=address,undefined',
                            '-fno-omit-frame-pointer', str(path), '-o', str(binary)], check=True)
            subprocess.run([str(binary)], check=True, env={**os.environ,
                           'ASAN_OPTIONS': 'detect_leaks=1:halt_on_error=1',
                           'UBSAN_OPTIONS': 'halt_on_error=1'})

    def test_currents_show_handles_legacy_extreme_values(self):
        self.run_c(AW_BASE + function(AW, 'static ssize_t aw2015_currents_show(') + r'''
int main(void) {
 struct aw2015_led led={0}; struct aw2015_platform_data pdata={.led=&led,.cex=15};
 led.pdata=&pdata; struct device d={.data=&led.cdev}; char out[PAGE_SIZE];
 for(int i=0;i<4;i++) pdata.currents[i]=INT_MIN;
 ssize_t n=aw2015_currents_show(&d,NULL,out);
 assert(n>40 && (size_t)n==strlen(out) && n<PAGE_SIZE && !led.lock.locked);
 return 0;
}
''')

    def test_parser_rejects_overflow_partial_extra_and_bad_tokens(self):
        self.run_c(COMMON + function(AW, 'static int aw2015_parse_values(') + r'''
int main(void) {
 int v[4]; const char *bad[]={"", "1 2 3", "1 2 3 4 5", "1 2 nope 4", "1 2 3 2147483648", "1 2 3 4294967296"};
 for(size_t i=0;i<ARRAY_SIZE(bad);i++) assert(aw2015_parse_values(bad[i],strlen(bad[i]),v,4,10)<0);
 const char *s=" \t0 255 +12 34\r\n";
 assert(!aw2015_parse_values(s,strlen(s),v,4,10));
 assert(v[0]==0 && v[1]==255 && v[2]==12 && v[3]==34);
 s="0x10 ff"; assert(!aw2015_parse_values(s,strlen(s),v,2,16) && v[0]==16 && v[1]==255);
 allocation_fail=1; assert(aw2015_parse_values("1",1,v,1,10)==-ENOMEM);
 assert(allocated==released); return 0;
}
''')

    def test_currents_store_is_atomic_and_byte_bounded(self):
        self.run_c(AW_BASE + function(AW, 'static int aw2015_parse_values(') +
                   function(AW, 'static ssize_t aw2015_currents_store(') + r'''
int main(void) {
 struct aw2015_led led={0}; struct aw2015_platform_data p={.led=&led,.currents={1,2,3,4}};
 led.pdata=&p; struct device d={.data=&led.cdev}; int old[4]; memcpy(old,p.currents,sizeof(old));
 const char *bad[]={"255 128", "1 2 3 -1", "1 2 3 256", "1 2 3 4294967296", "1 2 3 4 5"};
 for(size_t i=0;i<ARRAY_SIZE(bad);i++) {
  assert(aw2015_currents_store(&d,NULL,bad[i],strlen(bad[i]))<0);
  assert(!memcmp(old,p.currents,sizeof(old)) && !led.lock.locked);
 }
 const char *s="0 127 128 255\n";
 assert(aw2015_currents_store(&d,NULL,s,strlen(s))==(ssize_t)strlen(s));
 assert(p.currents[0]==0 && p.currents[1]==127 && p.currents[2]==128 && p.currents[3]==255);
 assert(allocated==released); return 0;
}
''')

    def test_timing_and_cex_requests_preserve_state_on_error(self):
        self.run_c(AW_BASE + function(AW, 'static int aw2015_parse_values(') +
                   function(AW, 'static ssize_t aw2015_led_time_store(') +
                   function(AW, 'static ssize_t aw2015_cex_store(') + r'''
int main(void) {
 struct aw2015_led led={0}; struct aw2015_platform_data p={.led=&led,.cex=15,.rise_time_ms=6};
 led.pdata=&p; struct device d={.data=&led.cdev};
 assert(aw2015_led_time_store(&d,NULL,"1 2",3)==-EINVAL && p.rise_time_ms==6);
 assert(aw2015_led_time_store(&d,NULL,"-1 2 3 4 5 6",12)==-EINVAL && p.rise_time_ms==6);
 const char *s="20 2 3 4 20 6";
 assert(aw2015_led_time_store(&d,NULL,s,strlen(s))==(ssize_t)strlen(s));
 assert(p.delay_time_ms==15 && p.rise_time_ms==2 && p.slot_time_ms==7 && p.off_time_ms==6);
 assert(aw2015_cex_store(&d,NULL,"0 0",3)==-EINVAL && p.cex==15);
 assert(aw2015_cex_store(&d,NULL,"0 1 0 1",7)==7 && p.cex==10);
 assert(!led.lock.locked && allocated==released); return 0;
}
''')

    def test_raw_register_validation_and_bus_error_propagation(self):
        self.run_c(AW_BASE + r'''
#define AW2015_REG_MAX 0x7f
#define REG_WR_ACCESS 2
static const u8 aw2015_reg_access[AW2015_REG_MAX]={[0x10]=REG_WR_ACCESS};
static int writes, bus_error;
static int aw2015_write(struct aw2015_led *l,u8 reg,u8 val) {
 assert(l->pdata->led->lock.locked && reg==0x10 && val==0xff); writes++; return bus_error;
}
''' + function(AW, 'static int aw2015_parse_values(') + function(AW, 'static ssize_t aw2015_reg_store(') + r'''
int main(void) {
 struct aw2015_led led={0}; struct aw2015_platform_data p={.led=&led};
 led.pdata=&p; struct device d={.data=&led.cdev};
 const char *bad[]={"10", "80 ff", "10 100", "-1 ff", "02 ff", "10 ff extra"};
 for(size_t i=0;i<ARRAY_SIZE(bad);i++) assert(aw2015_reg_store(&d,NULL,bad[i],strlen(bad[i]))<0);
 assert(!writes); bus_error=-EIO;
 assert(aw2015_reg_store(&d,NULL,"10 ff",5)==-EIO && writes==1);
 bus_error=0; assert(aw2015_reg_store(&d,NULL,"10 ff",5)==5 && writes==2);
 assert(!led.lock.locked && allocated==released); return 0;
}
''')

    def test_single_values_keep_legacy_clamping_but_reject_bad_input(self):
        self.run_c(AW_BASE + function(AW, 'static ssize_t aw2015_imax_store(') +
                   function(AW, 'static ssize_t aw2015_mpulse_store(') + r'''
int main(void) {
 struct aw2015_led led={0}; struct aw2015_platform_data p={.led=&led,.imax=2,.mpulse=2};
 led.pdata=&p; struct device d={.data=&led.cdev};
 assert(aw2015_imax_store(&d,NULL,"bad",3)==-EINVAL && p.imax==2);
 assert(aw2015_mpulse_store(&d,NULL,"bad",3)==-EINVAL && p.mpulse==2);
 assert(aw2015_imax_store(&d,NULL,"100\n",4)==4 && p.imax==3);
 assert(aw2015_imax_store(&d,NULL,"-1",2)==2 && p.imax==0);
 assert(aw2015_mpulse_store(&d,NULL,"99",2)==2 && p.mpulse==3);
 assert(aw2015_mpulse_store(&d,NULL,"0",1)==1 && p.mpulse==0);
 assert(!led.lock.locked); return 0;
}
''')

    def test_allocation_failure_propagates_and_node_reference_released(self):
        self.run_c(AW_BASE + r'''
struct device_node { int unused; };
static int node_puts, cleaned, fail_group, fail_property;
#define for_each_child_of_node(parent, child) for((child)=(parent); (child); (child)=NULL)
#define dev_err(...) ((void)0)
#define INIT_WORK(w, fn) ((void)(w))
static int aw2015_led_attr_group;
static void aw2015_brightness_work(void) {}
static void aw2015_set_brightness(void) {}
static void aw2015_led_set_blink(void) {}
static void *devm_kzalloc(struct device *d,size_t n,int f) { return kzalloc(n,f); }
static void devm_kfree(struct device *d,void *p) { kfree(p); }
static void of_node_put(struct device_node *n) { assert(n); node_puts++; }
static int of_property_read_string(struct device_node *n,const char *k,const char **v) { *v="red"; return fail_property ? -EINVAL : 0; }
static int of_property_read_u32(struct device_node *n,const char *k,void *v) { *(unsigned int *)v=0; return 0; }
static void *of_get_property(struct device_node *n,const char *k,void *v) { return NULL; }
static int led_classdev_register(struct device *d,struct led_classdev *c) { c->dev=d; return 0; }
static void led_classdev_unregister(struct led_classdev *c) {}
static void cancel_work_sync(struct work_struct *w) {}
static int sysfs_create_group(int *k,void *g) { return fail_group ? -EIO : 0; }
static void aw2015_led_unregister(struct aw2015_led *a,int n) { cleaned+=n; }
''' + function(AW, 'static int aw2015_led_parse_child_node(') + r'''
int main(void) {
 struct i2c_client client={0}; struct aw2015_led led={.client=&client}; struct device_node node={0};
 allocation_fail=1;
 assert(aw2015_led_parse_child_node(&led,&node)==-ENOMEM && node_puts==1);
 allocation_fail=0; fail_property=1;
 assert(aw2015_led_parse_child_node(&led,&node)==-EINVAL && node_puts==2);
 fail_property=0; fail_group=1;
 assert(aw2015_led_parse_child_node(&led,&node)==-EIO && node_puts==3);
 assert(allocated==released); return 0;
}
''')

    def test_blink_serializes_register_updates_and_preserves_other_channels(self):
        definitions = '\n'.join(line for line in (ROOT / AW).read_text().splitlines()
                                 if line.startswith('#define AW2015_'))
        self.run_c(AW_BASE + definitions + r'''
static u8 registers[128];
static u8 aw2015_led_find_closest_time_idx(uint32_t time) { return 0; }
static int aw2015_read(struct aw2015_led *l,u8 reg,u8 *v) {
 assert(l->pdata->led->lock.locked); *v=registers[reg]; return 0;
}
static int aw2015_write(struct aw2015_led *l,u8 reg,u8 v) {
 assert(l->pdata->led->lock.locked); registers[reg]=v; return 0;
}
''' + function(AW, 'static int aw2015_led_set_blink(') + r'''
int main(void) {
 struct aw2015_led led={.id=0}; struct aw2015_platform_data p={.led=&led}; led.pdata=&p;
 unsigned long on=100,off=100; registers[AW2015_REG_LEDEN]=BIT(2);
 assert(!aw2015_led_set_blink(&led.cdev,&on,&off));
 assert(registers[AW2015_REG_LEDEN]==(BIT(2)|BIT(0)) && !led.lock.locked);
 on=0; assert(!aw2015_led_set_blink(&led.cdev,&on,&off));
 assert(registers[AW2015_REG_LEDEN]==BIT(2) && !led.lock.locked); return 0;
}
''')

    def test_gpio_switch_is_published_only_after_acquisition(self):
        source = AW_BASE + r'''
#define EPROBE_DEFER 517
#define GPIOF_OUT_INIT_LOW 2
#define WRITE_ONCE(x, value) ((x)=(value))
#define dev_warn(...) ((void)0)
struct device_node { int unused; };
static int right_led_en_gpio=-1;
static bool right_led_en;
static struct i2c_client *right_led_gpio_owner;
static struct mutex right_led_gpio_lock;
static int property_gpio=125, request_error, requests, frees, writes;
static int of_get_named_gpio_flags(struct device_node *node,const char *name,int i,void *flags) {
 assert(node && !strcmp(name,"xiaomi,right-led-en-gpio") && i==0); return property_gpio;
}
static bool gpio_is_valid(int gpio) { return gpio>=0; }
static int gpio_request_one(int gpio,unsigned long flags,const char *name) {
 assert(right_led_gpio_lock.locked && gpio==125 && flags==GPIOF_OUT_INIT_LOW);
 requests++; return request_error;
}
static void gpio_free(int gpio) { assert(right_led_gpio_lock.locked && gpio==125); frees++; }
static void gpio_set_value_cansleep(int gpio,int value) {
 assert(right_led_gpio_lock.locked && gpio==125 && value==1); writes++;
}
'''
        for prefix in ('static int aw2015_request_right_gpio(', 'static void aw2015_release_right_gpio(',
                       'static ssize_t aw2015_right_led_en_store('):
            source += function(AW, prefix) + '\n'
        source += r'''
int main(void) {
 struct i2c_client left={0}, other={0}; struct device_node node={0};
 property_gpio=-EPROBE_DEFER;
 assert(aw2015_request_right_gpio(&left,&node)==-EPROBE_DEFER && !requests);
 property_gpio=125; request_error=-EBUSY;
 assert(!aw2015_request_right_gpio(&left,&node) && requests==1 && right_led_en_gpio==-1);
 assert(aw2015_right_led_en_store(&left.dev,NULL,"1",1)==1 && !writes);
 aw2015_release_right_gpio(&left); assert(!frees);
 request_error=0;
 assert(!aw2015_request_right_gpio(&left,&node) && requests==2 && right_led_gpio_owner==&left);
 assert(right_led_en_gpio==125 && !right_led_en);
 assert(!aw2015_request_right_gpio(&other,&node) && requests==2 && right_led_gpio_owner==&left);
 aw2015_release_right_gpio(&other); assert(!frees && right_led_en_gpio==125);
 assert(aw2015_right_led_en_store(&left.dev,NULL,"1",1)==1 && writes==1 && right_led_en);
 aw2015_release_right_gpio(&left);
 assert(frees==1 && right_led_en_gpio==-1 && !right_led_gpio_owner && !right_led_gpio_lock.locked);
 return 0;
}
'''
        self.run_c(source)

    def test_ir_storage_lifetime_errors_and_disconnect(self):
        source = COMMON + r'''
#define IR_SPI_LMI_MAX_BYTES 150000U
#define MISC_DYNAMIC_MINOR 255
#define THIS_MODULE NULL
struct kref { int count; };
static void kref_init(struct kref *r) { r->count=1; }
static void kref_get(struct kref *r) { assert(r->count>0); r->count++; }
static void kref_put(struct kref *r,void (*destroy)(struct kref *)) { assert(r->count>0); if(!--r->count) destroy(r); }
struct device { int unused; };
struct miscdevice { int minor; const char *name; const void *fops; struct device *parent; };
struct spi_device { struct device dev; void *data; };
struct spi_transfer { unsigned int speed_hz, bits_per_word, len; const void *tx_buf; };
struct inode { int unused; };
struct file { void *private_data; };
static const int lmi_ir_fops;
static int misc_error, copy_error, transfer_error, transfers;
static int misc_register(struct miscdevice *m) { return misc_error; }
static void misc_deregister(struct miscdevice *m) {}
static void spi_set_drvdata(struct spi_device *s,void *p) { s->data=p; }
static void *spi_get_drvdata(struct spi_device *s) { return s->data; }
static int nonseekable_open(struct inode *n,struct file *f) { return 0; }
static int ir_spi_lmi_valid_length(size_t n) { return n<=IR_SPI_LMI_MAX_BYTES && !(n%4) ? 0 : -EINVAL; }
static int copy_from_user(void *to,const void *from,size_t n) { if(copy_error) return 1; memcpy(to,from,n); return 0; }
static int spi_sync_transfer(struct spi_device *s,struct spi_transfer *t,int n) {
 assert(t->speed_hz==1920000 && t->bits_per_word==32 && (t->len==4 || t->len==8));
 transfers++; return transfer_error;
}
'''
        source += function(IR, 'struct lmi_ir {') + ';\n'
        for prefix in ('static void lmi_ir_free(', 'static int lmi_ir_open(',
                       'static int lmi_ir_release(', 'static ssize_t lmi_ir_write(',
                       'static int lmi_ir_probe(', 'static int lmi_ir_remove('):
            source += function(IR, prefix) + '\n'
        source += r'''
int main(void) {
 struct spi_device spi={0};
 allocation_fail=1; assert(lmi_ir_probe(&spi)==-ENOMEM);
 allocation_fail=0; misc_error=-EIO; assert(lmi_ir_probe(&spi)==-EIO && allocated==released);
 misc_error=0; assert(!lmi_ir_probe(&spi));
 struct lmi_ir *ir=spi.data; assert(!ir->buffer && ir->refs.count==1);
 struct file a={.private_data=&ir->misc}, b={.private_data=&ir->misc};
 assert(!lmi_ir_open(NULL,&a) && !lmi_ir_open(NULL,&b) && ir->users==2);
 char data[8]={0}; loff_t off=0;
 assert(lmi_ir_write(&a,data,0,&off)==0 && !ir->buffer);
 assert(lmi_ir_write(&a,data,3,&off)==-EINVAL && !ir->buffer);
 ir->length=8; assert(lmi_ir_write(&a,data,4,&off)==-EINVAL && !ir->buffer); ir->length=0;
 allocation_fail=1; assert(lmi_ir_write(&a,data,4,&off)==-ENOMEM && !ir->buffer && !ir->lock.locked);
 allocation_fail=0; copy_error=1;
 assert(lmi_ir_write(&a,data,4,&off)==-EFAULT && ir->buffer && !transfers);
 copy_error=0; transfer_error=-EIO; assert(lmi_ir_write(&a,data,4,&off)==-EIO);
 transfer_error=0; assert(lmi_ir_write(&b,data,4,&off)==4); void *buffer=ir->buffer;
 assert(ir->capacity==4);
 allocation_fail=1;
 assert(lmi_ir_write(&b,data,8,&off)==-ENOMEM && ir->buffer==buffer && ir->capacity==4);
 assert(lmi_ir_write(&b,data,4,&off)==4 && ir->buffer==buffer);
 allocation_fail=0;
 assert(lmi_ir_write(&b,data,8,&off)==8 && ir->capacity==8);
 buffer=ir->buffer;
 assert(lmi_ir_write(&b,data,4,&off)==4 && ir->buffer==buffer && ir->capacity==8);
 assert(!lmi_ir_release(NULL,&a) && ir->buffer==buffer && ir->users==1);
 assert(!lmi_ir_release(NULL,&b) && !ir->buffer && !ir->capacity && !ir->users && ir->refs.count==1);
 struct file c={.private_data=&ir->misc}; assert(!lmi_ir_open(NULL,&c));
 assert(lmi_ir_write(&c,data,4,&off)==4 && ir->buffer);
 assert(!lmi_ir_remove(&spi) && !ir->spi && ir->refs.count==1);
 assert(lmi_ir_write(&c,data,4,&off)==-ENODEV && !ir->lock.locked);
 assert(!lmi_ir_release(NULL,&c)); assert(allocated==released); return 0;
}
'''
        self.run_c(source)

    def test_xlog_lazy_storage_preserves_ring_and_error_semantics(self):
        source = COMMON + r'''
#include <fcntl.h>
#define XLOGBUF_SIZE (1024 * 1024)
#define XLOGPKG_SIZE 512
#define min_t(type, a, b) ((type)(a)<(type)(b) ? (type)(a) : (type)(b))
#define READ_ONCE(value) (value)
#define wait_event_interruptible(q, cond) (assert(cond), 0)
struct file { unsigned int f_flags; };
struct xlogchar_dev {
 char *buf;
 struct mutex xlog_mutex;
 size_t free_size, readindex, writeindex;
 int wait_q;
};
static struct xlogchar_dev *xlogdriver;
static void *vzalloc(size_t n) {
 assert(xlogdriver->xlog_mutex.locked); return kzalloc(n,0);
}
static void wake_up_interruptible(int *q) {}
static int copy_error;
static int copy_from_user(void *to,const void *from,size_t n) {
 if(copy_error) return 1;
 memcpy(to,from,n); return 0;
}
static int copy_to_user(void *to,const void *from,size_t n) {
 memcpy(to,from,n); return 0;
}
'''
        for prefix in ('static bool xlog_valid_count(', 'static int xlog_prepare_write(',
                       'static ssize_t xlogchar_read(', 'static ssize_t xlogchar_write(',
                       'ssize_t xlogchar_kwrite('):
            source += function(XLOG, prefix) + '\n'
        source += r'''
int main(void) {
 struct xlogchar_dev state={.free_size=XLOGBUF_SIZE};
 struct file file={.f_flags=O_NONBLOCK};
 char input[XLOGPKG_SIZE*2], output[sizeof(input)];
 for(size_t i=0;i<sizeof(input);i++) input[i]=(char)(i*17);
 memset(input+XLOGPKG_SIZE, 0x7c, XLOGPKG_SIZE);
 xlogdriver=&state;
 assert(xlogchar_read(&file,output,XLOGPKG_SIZE,NULL)==-EAGAIN);
 assert(xlogchar_write(&file,input,0,NULL)==0);
 assert(xlogchar_kwrite(input,1)==-EBADMSG && !allocated && !state.buf);
 allocation_fail=1;
 assert(xlogchar_kwrite(input,XLOGPKG_SIZE)==-ENOMEM);
 assert(xlogchar_write(&file,input,XLOGPKG_SIZE,NULL)==-ENOMEM);
 assert(!state.buf && !state.xlog_mutex.locked && state.free_size==XLOGBUF_SIZE);
 allocation_fail=0;
 copy_error=1;
 assert(xlogchar_write(&file,input,XLOGPKG_SIZE,NULL)==-EFAULT);
 assert(allocated==1 && state.free_size==XLOGBUF_SIZE && !state.writeindex);
 assert(xlogchar_read(&file,output,XLOGPKG_SIZE,NULL)==-EAGAIN);
 copy_error=0;
 state.readindex=state.writeindex=XLOGBUF_SIZE-XLOGPKG_SIZE;
 assert(xlogchar_kwrite(input,sizeof(input))==sizeof(input));
 assert(xlogchar_read(&file,output,sizeof(output),NULL)==sizeof(output));
 assert(!memcmp(input,output,sizeof(input)) && state.free_size==XLOGBUF_SIZE);
 assert(xlogchar_write(&file,input,XLOGPKG_SIZE,NULL)==XLOGPKG_SIZE);
 assert(xlogchar_read(&file,output,XLOGPKG_SIZE,NULL)==XLOGPKG_SIZE);
 assert(!memcmp(input,output,XLOGPKG_SIZE) && allocated==1);
 state.free_size=0;
 assert(xlogchar_write(&file,input,XLOGPKG_SIZE,NULL)==-EAGAIN);
 assert(xlogchar_kwrite(input,XLOGPKG_SIZE)==-EIO);
 assert(!state.xlog_mutex.locked);
 kfree(state.buf);
 assert(allocated==released);
 return 0;
}
'''
        self.run_c(source)

    def test_frequency_limit_updates_preserve_cluster_selection(self):
        source = COMMON + r'''
#define NCPU 16
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, value) ((x)=(value))
#define per_cpu(array, cpu) ((array)[cpu])
#define for_each_cpu(cpu, mask) for((cpu)=0;(cpu)<NCPU;(cpu)++) if((mask)->bits & BIT(cpu))
struct cpumask { unsigned int bits; };
typedef struct cpumask cpumask_var_t[1];
struct cpufreq_policy { unsigned int min, max; const struct cpumask *related_cpus; };
struct cpu_status { unsigned int min, max; };
struct kernel_param { int unused; };
static struct cpu_status msm_perf_cpu_stats[NCPU];
static unsigned int nr_cpu_ids = 8;
static struct cpumask clusters[]={{0x0f},{0x70},{0x80}};
static struct cpufreq_policy policies[]={{600,1800,&clusters[0]},
                                         {800,2400,&clusters[1]},
                                         {900,2800,&clusters[2]}};
static unsigned int online, missing, updated, lookups, references, locked;
static void get_online_cpus(void) { assert(!locked); locked=1; }
static void put_online_cpus(void) { assert(locked && !references); locked=0; }
static bool cpu_possible(unsigned int cpu) { return cpu < NCPU; }
static bool cpu_online(unsigned int cpu) { return (online & BIT(cpu)) != 0; }
static void cpumask_clear(struct cpumask *mask) { mask->bits=0; }
static void cpumask_set_cpu(unsigned int cpu,struct cpumask *mask) { mask->bits|=BIT(cpu); }
static bool cpumask_empty(const struct cpumask *mask) { return !mask->bits; }
static bool zalloc_cpumask_var(cpumask_var_t *mask,int flags) { cpumask_clear(*mask); return true; }
static void free_cpumask_var(cpumask_var_t mask) {}
static void *kmalloc_array(size_t n,size_t size,int flags) { return kmalloc(n*size,flags); }
static const char *skip_spaces(const char *s) { while(isspace((unsigned char)*s)) s++; return s; }
typedef uint64_t u64;
static void cpumask_andnot(struct cpumask *dest,const struct cpumask *a,const struct cpumask *b) {
 assert(locked && references==1); dest->bits=a->bits & ~b->bits;
}
static struct cpufreq_policy *cpufreq_cpu_get(unsigned int cpu) {
 assert(locked && !references); lookups++;
 if(!cpu_online(cpu) || (missing & BIT(cpu))) return NULL;
 references++;
 return &policies[cpu<4 ? 0 : cpu<7 ? 1 : 2];
}
static void cpufreq_cpu_put(struct cpufreq_policy *policy) { assert(locked && references==1); references--; }
static void cpufreq_update_policy(unsigned int cpu) {
 assert(locked && !references && !(updated & BIT(cpu))); updated|=BIT(cpu);
}
'''
        for prefix in ('static void update_cpu_limits(', 'static int parse_cpu_limit_number(',
                       'static int parse_cpu_limits(', 'static int set_cpu_freq(',
                       'static int set_cpu_min_freq(', 'static int set_cpu_max_freq('):
            source += function(MSM_PERF, prefix) + '\n'
        source += r'''
int main(void) {
 for(unsigned int selector=0;selector<2;selector++) {
  for(online=0;online<=255;online++) for(unsigned int bits=0;bits<=255;bits++) {
   for(unsigned int cpu=0;cpu<nr_cpu_ids;cpu++) {
    struct cpufreq_policy *policy=&policies[cpu<4 ? 0 : cpu<7 ? 1 : 2];
    msm_perf_cpu_stats[cpu].min=policy->min+((cpu&1) ? 0 : 300);
    msm_perf_cpu_stats[cpu].max=policy->max-((cpu&1) ? 300 : 0);
   }
   updated=0;
   struct cpumask requested={bits};
   update_cpu_limits(&requested,selector==0);
   unsigned int expected=0;
   for(unsigned int i=0;i<ARRAY_SIZE(clusters);i++) {
    unsigned int group=clusters[i].bits & online & bits;
    if(group) {
     unsigned int lowest=group & (0U-group);
     if(lowest & (selector==0 ? 0x55 : 0xaa)) expected|=lowest;
    }
   }
   assert(updated==expected && !locked && !references);
  }
 }
 online=255; missing=BIT(0); updated=lookups=0;
 assert(!set_cpu_min_freq("0:600 1:900 2:900 3:900 4:800 5:800 6:800 7:1200",NULL));
 assert(updated==(BIT(1)|BIT(7)) && lookups==4);
 missing=0; updated=lookups=0;
 assert(!set_cpu_max_freq("0:1800 1:1000 4:2100 5:2100 7:2800\n",NULL));
 assert(updated==BIT(4) && lookups==3 && msm_perf_cpu_stats[1].max==1000);
 updated=lookups=0;
 assert(!set_cpu_min_freq("7:900",NULL) && !updated && lookups==1);
 assert(set_cpu_max_freq("7",NULL)==-EINVAL);
 struct cpu_status snapshot[NCPU];
 memcpy(snapshot,msm_perf_cpu_stats,sizeof(snapshot));
 const char *bad[]={"", "0:850 7:bad", "0:900 8:200", "0:1 7:4294967296", "0:900freq", "0:1 7:"};
 for(unsigned int i=0;i<ARRAY_SIZE(bad);i++) {
  updated=lookups=0;
  assert(set_cpu_max_freq(bad[i],NULL)<0 && !updated && !lookups);
  assert(!memcmp(snapshot,msm_perf_cpu_stats,sizeof(snapshot)));
 }
 assert(!set_cpu_max_freq("\t4:4294967295 5:4294967295 6:4294967295 7:4294967295\n",NULL));
 assert(msm_perf_cpu_stats[4].max==UINT_MAX && msm_perf_cpu_stats[7].max==UINT_MAX);
 updated=lookups=0;
 assert(!set_cpu_max_freq("0:900\t0: 1000  7:1200 \n",NULL));
 assert(msm_perf_cpu_stats[0].max==1000 && msm_perf_cpu_stats[7].max==1200);
 assert(!allocated);
 nr_cpu_ids=12;
 updated=lookups=0;
 allocation_fail=1;
 assert(set_cpu_min_freq("11:1200",NULL)==-ENOMEM);
 allocation_fail=0;
 assert(!set_cpu_min_freq("11:1200",NULL) && msm_perf_cpu_stats[11].min==1200);
 assert(allocated==released && allocated==1);
 return 0;
}
'''
        self.run_c(source)

    def test_gpu_clock_read_and_accounting_per_sample(self):
        source = COMMON + r'''
typedef int64_t ktime_t;
struct counters { unsigned long busy_time, ram_time, ram_wait; };
struct kgsl_pwrscale { ktime_t time; struct counters accum_stats; };
struct kgsl_pwrctrl { int bus_control, bus_mod; };
struct kgsl_device {
 struct kgsl_pwrscale pwrscale; struct kgsl_pwrctrl pwrctrl;
 struct mutex mutex; int active_context_count;
};
struct device { struct kgsl_device *data; };
struct xstats { unsigned long ram_time, ram_wait; int mod; };
struct devfreq_dev_status { unsigned long total_time, busy_time, current_frequency; void *private_data; };
static struct xstats last_b;
static struct devfreq_dev_status last_status = {.private_data = &last_b};
static ktime_t clock_us, read_cost;
static unsigned int clock_reads;
static unsigned long sample_busy, recorded_total, recorded_busy;
static void *dev_get_drvdata(struct device *dev) { return dev->data; }
static ktime_t ktime_get(void) { clock_reads++; return clock_us; }
static unsigned long ktime_us_delta(ktime_t a, ktime_t b) { assert(a>=b); return a-b; }
static void kgsl_pwrscale_update_stats(struct kgsl_device *dev) {
 assert(dev->mutex.locked);
 clock_us+=read_cost;
 dev->pwrscale.accum_stats.busy_time+=sample_busy;
 dev->pwrscale.accum_stats.ram_time+=19;
 dev->pwrscale.accum_stats.ram_wait+=3;
}
static unsigned long kgsl_pwrctrl_active_freq(struct kgsl_pwrctrl *pwr) { return 587000000; }
static void kgsl_pwrctrl_busy_time(struct kgsl_device *dev, unsigned long total, unsigned long busy) {
 recorded_total=total; recorded_busy=busy;
}
#define trace_kgsl_pwrstats(...) ((void)0)
'''
        source += function(KGSL, 'int kgsl_devfreq_get_dev_status(') + '\n'
        source += function(KGSL, 'int kgsl_busmon_get_dev_status(') + r'''
int main(void) {
 struct kgsl_device gpu={.pwrctrl={.bus_control=1,.bus_mod=2}};
 struct device dev={.data=&gpu}, absent={0};
 struct devfreq_dev_status stat;
 assert(kgsl_devfreq_get_dev_status(&absent,&stat)==-ENODEV);
 assert(kgsl_devfreq_get_dev_status(&dev,NULL)==-EINVAL && !clock_reads);
 const ktime_t begin=1000000;
 clock_us=gpu.pwrscale.time=begin;
 unsigned long sum=0;
 for(unsigned int i=0;i<100;i++) {
  ktime_t previous=clock_us;
  clock_us+=(i%2 ? 1000 : 16667);
  read_cost=(i%7)*137+1;
  sample_busy=i%3 ? 700 : 0;
  assert(!kgsl_devfreq_get_dev_status(&dev,&stat));
  assert(clock_reads==i+1 && gpu.pwrscale.time==clock_us);
  assert(stat.total_time==(unsigned long)(clock_us-previous));
  assert(stat.busy_time==sample_busy && stat.current_frequency==587000000);
  assert(stat.private_data==&gpu.active_context_count);
  assert(recorded_total==stat.total_time && recorded_busy==stat.busy_time);
  struct xstats bus={0};
  struct devfreq_dev_status bus_status={.private_data=&bus};
  assert(!kgsl_busmon_get_dev_status(&dev,&bus_status));
  assert(bus_status.total_time==stat.total_time && bus_status.busy_time==stat.busy_time);
  assert(bus_status.current_frequency==stat.current_frequency);
  assert(bus.ram_time==19 && bus.ram_wait==3 && bus.mod==2);
  assert(!gpu.mutex.locked && !gpu.pwrscale.accum_stats.busy_time);
  assert(!gpu.pwrscale.accum_stats.ram_time && !gpu.pwrscale.accum_stats.ram_wait);
  sum+=stat.total_time;
 }
 assert(sum==(unsigned long)(clock_us-begin));
 return 0;
}
'''
        self.run_c(source)


if __name__ == '__main__':
    unittest.main()
