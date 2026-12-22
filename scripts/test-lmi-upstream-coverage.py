"""Exercise the patched legacy provider functions with host kernel-API mocks."""
from pathlib import Path
import argparse
import json
import os
import re
import subprocess
import tempfile

parser=argparse.ArgumentParser()
parser.add_argument('root',type=Path)
parser.add_argument('header',type=Path)
args=parser.parse_args()
root=args.root.resolve()
def source(name):return (root/name).read_text(encoding='utf8')
def function(text,name):
    m=re.search(r'(?m)^(?:static )?[^\n;{}]*\b'+name+r'\([^;{}]*\)\s*\{',text)
    assert m,name
    end=text.index('{',m.start())+1;depth=1
    while depth:
        depth+=(text[end]=='{')-(text[end]=='}');end+=1
    return text[m.start():end]+'\n'

with tempfile.TemporaryDirectory(prefix='lmi-coverage-') as temp:
    temp=Path(temp)
    def run(name,body):
        c=temp/(name+'.c');exe=temp/name;c.write_text(body,encoding='utf8')
        subprocess.run([os.environ.get('HOST_TEST_CC','cc'),'-std=gnu11','-Wall','-Werror','-Wno-unused-function','-Wno-unused-parameter',str(c),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True)
        print(name+' passed',flush=True)

    services=source('security/selinux/ss/services.c')
    status=source('security/selinux/ss/status.c')
    pre=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
typedef uint32_t u32;typedef uint64_t u64;
#define CONFIG_KSU_SUSFS 1
#define SELINUX_KERNEL_STATUS_VERSION 1
#define GFP_KERNEL 0
#define __GFP_ZERO 0
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#define smp_wmb() do {} while(0)
#define lockdep_assert_held(p) assert(*(p)>0)
struct page {int refs;_Alignas(8) unsigned char data[4096];};
struct selinux_kernel_status {u32 version,sequence,enforcing,policyload,deny_unknown;};
struct selinux_ss {int status_lock,policy_rwlock;struct page *status_page;u32 latest_granting;};
struct selinux_state {struct selinux_ss *ss;bool initialized,enforcing,allow_unknown;};
static struct selinux_ss ss;
struct selinux_state selinux_state={&ss,true,true,false};
struct policydb {int id;};
static struct policydb *susfs_original_policy_419;
static u32 susfs_original_seqno_419;
static bool ksu_selinux_hide_enabled,ksu_selinux_hide_running;
static int fail_page;
static struct page *alloc_page(int flags) {
    if(fail_page){fail_page=0;return NULL;}
    struct page *p=calloc(1,sizeof(*p));p->refs=1;return p;
}
static void *page_address(struct page *p){return p->data;}
static void get_page(struct page *p){++p->refs;}
static void put_page(struct page *p){assert(p->refs>1);--p->refs;}
static void mutex_lock(int *p){assert(*p==0);*p=1;}
static void mutex_unlock(int *p){assert(*p==1);*p=0;}
static void read_lock(int *p){++*p;}
static void read_unlock(int *p){assert(*p>0);--*p;}
static bool selinux_initialized(struct selinux_state *s){return s->initialized;}
static bool enforcing_enabled(struct selinux_state *s){return s->enforcing;}
static bool security_get_allow_unknown(struct selinux_state *s){return s->allow_unknown;}
static unsigned int uid;
struct fake_uid {unsigned int val;};
static struct fake_uid current_uid(void){return (struct fake_uid){uid};}
static void susfs_sync_status_view_locked_419(struct selinux_state *state);
'''
    funcs=''.join(function(services,n) for n in ['susfs_save_original_policy_419','susfs_original_policy_ready_419','susfs_selinux_hide_active_419','susfs_publish_hide_running_419','susfs_reset_policy_snapshot_419'])
    funcs+=''.join(function(status,n) for n in ['selinux_kernel_status_page','selinux_status_update_setenforce','selinux_status_update_policyload'])
    fragment=status[status.index('#ifdef CONFIG_KSU_SUSFS\n/* The built-in provider'):]
    run('selinux-status-reload',pre+funcs+fragment+r'''
int main(void){
    struct policydb original={1},reloaded={2};u64 value=99;
    struct page *app,*privileged;
    struct selinux_kernel_status *view,*real;
    fail_page=1;assert(susfs_prepare_status_419(&selinux_state)==-ENOMEM);
    assert(!susfs_selinux_hide_get_419(&value)&&value==0);
    assert(!susfs_prepare_status_419(&selinux_state));
    selinux_status_update_policyload(&selinux_state,1);
    uid=10001;app=susfs_get_status_page_419(&selinux_state);
    view=page_address(app);assert(view->policyload==1);
    assert(susfs_selinux_hide_set_419(1)==-EAGAIN);
    ss.latest_granting=1;ss.policy_rwlock=1;
    assert(susfs_save_original_policy_419(&original));ss.policy_rwlock=0;
    selinux_status_update_policyload(&selinux_state,2);
    assert(!susfs_selinux_hide_set_419(1));
    assert(!susfs_selinux_hide_get_419(&value)&&value==1);
    assert(page_address(app)==page_address(susfs_status_view_419));
    uid=0;privileged=susfs_get_status_page_419(&selinux_state);
    view=page_address(app);real=page_address(privileged);
    assert(app!=privileged&&view->policyload==1&&real->policyload==2);
    selinux_status_update_setenforce(&selinux_state,0);
    assert(view->enforcing==1&&real->enforcing==0);
    assert(!susfs_selinux_hide_set_419(0));
    assert(view->enforcing==0&&view->policyload==2);
    assert(!susfs_selinux_hide_set_419(1));assert(view->enforcing==1);
    assert(susfs_selinux_hide_set_419(2)==-EINVAL);
    ss.policy_rwlock=1;assert(susfs_reset_policy_snapshot_419()==&original);ss.policy_rwlock=0;
    selinux_status_update_policyload(&selinux_state,3);
    assert(!susfs_selinux_hide_get_419(&value)&&value==0&&!ksu_selinux_hide_running);
    assert(view->policyload==3&&view->enforcing==0);
    assert(susfs_selinux_hide_set_419(1)==-EAGAIN);
    assert(!susfs_prepare_status_419(&selinux_state));
    ss.latest_granting=3;ss.policy_rwlock=1;
    assert(susfs_save_original_policy_419(&reloaded));ss.policy_rwlock=0;
    selinux_status_update_policyload(&selinux_state,4);
    susfs_refresh_selinux_hide_419();
    assert(!susfs_selinux_hide_get_419(&value)&&value==1);
    assert(view->policyload==3&&real->policyload==4);
    assert(!(view->sequence&1)&&app->refs==2&&privileged->refs==2);
    put_page(app);put_page(privileged);
    return 0;
}
''')

    hooks=source('security/selinux/hooks.c')
    run('selinux-lsm-dispatch',r'''
#include <assert.h>
#include <stdbool.h>
#include <string.h>
#include <stddef.h>
struct dentry;
static unsigned int uid;static bool active,last_hide;static int native_calls;
struct fake_uid{unsigned int val;};
static struct fake_uid current_uid(void){return(struct fake_uid){uid};}
static bool susfs_selinux_hide_active_419(void){return active;}
static int selinux_setprocattr(const char*n,void*v,size_t s){++native_calls;return 17;}
static int selinux_setprocattr_419(const char*n,void*v,size_t s,bool hide){last_hide=hide;return 23;}
static int selinux_inode_setxattr(struct dentry*d,const char*n,const void*v,size_t s,int f){++native_calls;return 17;}
static int selinux_inode_setxattr_419(struct dentry*d,const char*n,const void*v,size_t s,int f,bool hide){last_hide=hide;return 23;}
static void selinux_inode_post_setxattr_419(struct dentry*d,const char*n,const void*v,size_t s,int f,bool hide){last_hide=hide;}
''' + ''.join(function(hooks,n) for n in ['handle_selinux_setprocattr','handle_selinux_inode_setxattr','handle_selinux_inode_post_setxattr'])+r'''
int main(void){
    uid=10001;active=true;
    assert(handle_selinux_setprocattr("current",NULL,0)==23&&last_hide);
    assert(handle_selinux_setprocattr("exec",NULL,0)==17);
    assert(handle_selinux_inode_setxattr(NULL,"security.selinux",NULL,0,0)==23&&last_hide);
    handle_selinux_inode_post_setxattr(NULL,"security.selinux",NULL,0,0);assert(last_hide);
    uid=0;assert(handle_selinux_setprocattr("current",NULL,0)==17);
    handle_selinux_inode_post_setxattr(NULL,"security.selinux",NULL,0,0);assert(!last_hide);
    uid=10001;active=false;
    assert(handle_selinux_inode_setxattr(NULL,"security.selinux",NULL,0,0)==17);
    assert(native_calls==3);return 0;
}
''')
    # These native bodies must keep every original permission check.
    for name in ['selinux_inode_setxattr','selinux_inode_post_setxattr','selinux_setprocattr']:
        body=function(hooks,name+'_419')
        assert 'avc_has_perm' in body or name=='selinux_inode_post_setxattr'
        assert 'ksu_context_to_sid' in body
        binding=re.escape('LSM_HOOK_INIT('+name.removeprefix('selinux_')+', handle_'+name+')')
        assert re.search(binding,hooks),name
    print('LSM permissions and bindings retained',flush=True)

    wrapper=source('FinaSU/kernel/infra/file_wrapper.c')
    vfs=source('fs/read_write.c')
    pre=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <sys/types.h>
#include <stddef.h>
#include <sys/stat.h>
#include <errno.h>
typedef uint64_t u64;
typedef int64_t s64;
#define CONFIG_KSU_LEGACY_419 1
#define FMODE_READ 1
#define FMODE_WRITE 2
#define O_APPEND 0x400
#define CAP_SYS_ADMIN 1
struct inode{unsigned int i_mode;void *i_sb;long i_size;};
struct file;
struct file_operations{
 int(*release)(struct inode*,struct file*);
 int(*clone_file_range)(struct file*,loff_t,struct file*,loff_t,u64);
 int(*dedupe_file_range)(struct file*,loff_t,struct file*,loff_t,u64);
 ssize_t(*copy_file_range)(struct file*,loff_t,struct file*,loff_t,size_t,unsigned int);
};
struct file{struct file_operations *f_op;void *private_data;struct inode *inode;unsigned int f_mode,f_flags;struct {void *mnt;} f_path;};
struct fd{struct file *file;};
struct ksu_file_wrapper{struct file *orig;};
static int ksu_wrapper_release(struct inode*i,struct file*f){return 0;}
#define file_inode(f) ((f)->inode)
#define i_size_read(i) ((i)->i_size)
static struct file *expected_src,*expected_dst;static int callback_error,calls,verify_error;
static struct file *selected_fd;static int fdputs;
static struct fd fdget(unsigned long fd){return(struct fd){selected_fd};}
static void fdput(struct fd fd){assert(fd.file==selected_fd);++fdputs;}
static void file_start_write(struct file*f){assert(f==expected_dst);}
static void file_end_write(struct file*f){assert(f==expected_dst);}
static int mnt_want_write_file(struct file*f){assert(f==expected_dst);return 0;}
static void mnt_drop_write_file(struct file*f){assert(f==expected_dst);}
static bool capable(int cap){return false;}
static int clone_verify_area(struct file*f,loff_t pos,u64 len,bool write){return verify_error;}
static void fsnotify_access(struct file*f){}
static void fsnotify_modify(struct file*f){}
static int underlying(struct file*s,loff_t sp,struct file*d,loff_t dp,u64 len){
 assert(s==expected_src&&d==expected_dst&&sp==10&&dp==20&&len==30);++calls;return callback_error;
}
static ssize_t underlying_copy(struct file*s,loff_t sp,struct file*d,loff_t dp,size_t len,unsigned int flags){
 assert(flags==7);return underlying(s,sp,d,dp,len);
}
'''
    funcs=''.join(function(wrapper,n) for n in ['ksu_get_real_file','ksu_wrapper_clone_file_range','ksu_wrapper_dedupe_file_range','ksu_wrapper_copy_file_range'])
    funcs+=''.join(function(vfs,n) for n in ['do_clone_file_range','vfs_clone_file_range','vfs_dedupe_file_range_one'])
    funcs+=function(source('fs/ioctl.c'),'ioctl_file_clone')
    run('fd-wrapper-legacy',pre+funcs+r'''
int main(void){
    int sb,anonymous_sb;
    struct inode original={S_IFREG,&sb,1000},anonymous={S_IFREG,&anonymous_sb,0};
    struct file_operations raw_ops={.clone_file_range=underlying,.dedupe_file_range=underlying,.copy_file_range=underlying_copy};
    struct file_operations wrapped_ops={.release=ksu_wrapper_release};
    struct file src={&raw_ops,NULL,&original,FMODE_READ,0},dst={&raw_ops,NULL,&original,FMODE_WRITE,0};
    struct ksu_file_wrapper sw={&src},dw={&dst};
    struct file ws={&wrapped_ops,&sw,&anonymous,FMODE_READ,0},wd={&wrapped_ops,&dw,&anonymous,FMODE_WRITE,0};
    struct ksu_file_wrapper nested={&ws};
    struct file nested_file={&wrapped_ops,&nested,&anonymous,FMODE_READ,0};
    src.f_path.mnt=dst.f_path.mnt=&sb;
    ws.f_path.mnt=wd.f_path.mnt=nested_file.f_path.mnt=&anonymous_sb;
    expected_src=&src;expected_dst=&dst;
    assert(!ksu_wrapper_clone_file_range(&nested_file,10,&wd,20,30));
    assert(!ksu_wrapper_dedupe_file_range(&ws,10,&wd,20,30));
    assert(!ksu_wrapper_copy_file_range(&ws,10,&wd,20,30,7));
    assert(!do_clone_file_range(&ws,10,&wd,20,30));
    assert(!do_clone_file_range(&src,10,&wd,20,30));
    assert(!do_clone_file_range(&ws,10,&dst,20,30));
    assert(calls==6);
    selected_fd=&ws;assert(!ioctl_file_clone(&wd,1,10,30,20));
    selected_fd=&src;assert(!ioctl_file_clone(&wd,1,10,30,20));
    selected_fd=&ws;assert(!ioctl_file_clone(&dst,1,10,30,20));
    assert(fdputs==3);
    assert(!vfs_dedupe_file_range_one(&ws,10,&wd,20,30));
    assert(calls==10);
    callback_error=-ENOSPC;assert(ksu_wrapper_clone_file_range(&ws,10,&wd,20,30)==-ENOSPC);
    verify_error=-EACCES;assert(do_clone_file_range(&ws,10,&wd,20,30)==-EACCES);
    raw_ops.clone_file_range=NULL;assert(ksu_wrapper_clone_file_range(&ws,10,&wd,20,30)==-EOPNOTSUPP);
    assert(ksu_wrapper_clone_file_range(NULL,10,&wd,20,30)==-EBADF);
    return 0;
}
''')
    assert 'p->ops.clone_file_range' in wrapper and 'p->ops.dedupe_file_range' in wrapper
    for name in ['vfs_copy_file_range','vfs_clone_file_range','do_clone_file_range','vfs_dedupe_file_range_one','vfs_dedupe_file_range']:
        assert 'ksu_get_real_file' in function(vfs,name),name
    assert 'ksu_get_real_file' in function(source('fs/ioctl.c'),'ioctl_file_clone')

    kall=source('kernel/kallsyms.c');defs=source('include/linux/susfs_def.h')
    run('symbol-output-filter',r'''
#include <assert.h>
#include <stdbool.h>
#include <string.h>
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
'''+'#include '+json.dumps(str(args.header.resolve()))+'\n'+function(defs,'susfs_starts_with')+function(kall,'susfs_should_hide_symbol')+r'''
int main(void){
    for(unsigned int i=0;i<ARRAY_SIZE(susfs_hidden_symbol_names);i++){
        if(i)assert(strcmp(susfs_hidden_symbol_names[i-1],susfs_hidden_symbol_names[i])<0);
        assert(susfs_should_hide_symbol(susfs_hidden_symbol_names[i]));
    }
    assert(susfs_should_hide_symbol("selinux_query_set"));
    assert(susfs_should_hide_symbol("ksu_new_runtime_helper"));
    assert(!susfs_should_hide_symbol("sys_call_table"));
    assert(!susfs_should_hide_symbol("schedule"));
    assert(!susfs_should_hide_symbol("selinux_inode_setxattr"));
    return 0;
}
''')

print('All upstream coverage host regressions passed; no device test was run',flush=True)
