"""Verify the page read paths from the lmi zram source with host sanitizers."""
import unittest

import test_lmi_audit as host


class ZramTests(unittest.TestCase):
    run_c = host.DriverTests.run_c

    def test_empty_repeated_raw_and_compressed_reads(self):
        driver = 'drivers/block/zram/zram_drv.c'
        source = host.COMMON + r'''
#define unlikely(x) (x)
#define pr_err(...) ((void)0)
#define ZS_MM_RO 1
enum zram_pageflags { ZRAM_WB, ZRAM_SAME };
struct page { unsigned long words[PAGE_SIZE / sizeof(unsigned long)]; };
struct bio {};
struct bio_vec { struct page *bv_page; unsigned int bv_len,bv_offset; };
struct zram_entry { unsigned long handle; };
struct zcomp_strm {};
struct zram {
 void *mem_pool,*comp;
 struct zram_entry *entry;
 unsigned long element,flags;
 unsigned int size;
};
static struct page stored;
static struct zcomp_strm stream;
static unsigned int locked, mappings, streams, fills, clears, decompresses;
static bool replace_slot_on_unlock;
static int decompression_result;
static void zram_slot_lock(struct zram *zram,u32 index) { assert(index==0 && !locked); locked++; }
static void zram_slot_unlock(struct zram *zram,u32 index) {
 assert(index==0 && locked==1 && !mappings && !streams);
 locked--;
 if(replace_slot_on_unlock) { zram->entry=NULL; zram->flags=0; zram->element=0; }
}
static bool zram_test_flag(struct zram *zram,u32 index,enum zram_pageflags flag) {
 assert(locked); return (zram->flags & BIT(flag))!=0;
}
static struct zram_entry *zram_get_entry(struct zram *zram,u32 index) { assert(locked); return zram->entry; }
static unsigned long zram_get_element(struct zram *zram,u32 index) { assert(locked); return zram->element; }
static unsigned int zram_get_obj_size(struct zram *zram,u32 index) { assert(locked); return zram->size; }
static unsigned long zram_entry_handle(struct zram *zram,struct zram_entry *entry) {
 assert(locked); return entry->handle;
}
static void *zs_map_object(void *pool,unsigned long handle,int mode) {
 assert(locked && !mappings && mode==ZS_MM_RO && handle==7);
 mappings++; return stored.words;
}
static void zs_unmap_object(void *pool,unsigned long handle) {
 assert(locked && mappings==1 && handle==7); mappings--;
}
static void *kmap_atomic(struct page *page) { mappings++; return page->words; }
static void kunmap_atomic(void *ptr) { assert(mappings); mappings--; }
static void clear_highpage(struct page *page) {
 assert(!locked && !mappings); clears++; memset(page->words,0,PAGE_SIZE);
}
static void memset_l(unsigned long *words,unsigned long value,size_t count) {
 assert(!locked && mappings==1 && count==PAGE_SIZE/sizeof(*words));
 fills++;
 for(size_t i=0;i<count;i++) words[i]=value;
}
static struct zcomp_strm *zcomp_stream_get(void *comp) {
 assert(locked && !streams); streams++; return &stream;
}
static void zcomp_stream_put(void *comp) { assert(locked && streams==1); streams--; }
static int zcomp_decompress(struct zcomp_strm *strm, const void *src, unsigned int size, void *dst) {
 assert(strm==&stream && streams==1 && mappings==2 && locked && size==64);
 assert(src==stored.words);
 decompresses++;
 if(!decompression_result) memset(dst,0xc8,PAGE_SIZE);
 return decompression_result;
}
static int read_from_bdev(struct zram *zram,struct bio_vec *bvec,unsigned long index,struct bio *bio,bool partial) {
 abort();
}
'''
        for prefix in ('static inline void zram_fill_page(', 'static int __zram_bvec_read('):
            source += host.function(driver, prefix) + '\n'
        source += r'''
int main(void) {
 struct zram zram={0};
 struct page output;
 memset(&output,0xff,sizeof(output));
 assert(__zram_bvec_read(&zram,&output,0,NULL,false)==0 && clears==1 && !fills);
 for(size_t i=0;i<ARRAY_SIZE(output.words);i++) assert(output.words[i]==0);

 struct zram_entry entry={.handle=7};
 const unsigned long pattern=0x63756172UL;
 zram.entry=&entry; zram.flags=BIT(ZRAM_SAME); zram.element=pattern;
 replace_slot_on_unlock=true;
 assert(__zram_bvec_read(&zram,&output,0,NULL,false)==0 && fills==1 && clears==1);
 for(size_t i=0;i<ARRAY_SIZE(output.words);i++) assert(output.words[i]==pattern);
 replace_slot_on_unlock=false;

 zram.entry=&entry; zram.size=PAGE_SIZE;
 for(size_t i=0;i<ARRAY_SIZE(stored.words);i++) stored.words[i]=(i*0x9e37UL)^0xc8UL;
 assert(__zram_bvec_read(&zram,&output,0,NULL,false)==0 && !memcmp(&output,&stored,PAGE_SIZE));
 assert(!decompresses);
 zram.size=64;
 assert(__zram_bvec_read(&zram,&output,0,NULL,false)==0 && decompresses==1);
 for(size_t i=0;i<PAGE_SIZE;i++) assert(((u8 *)&output)[i]==0xc8);
 decompression_result=-EIO;
 assert(__zram_bvec_read(&zram,&output,0,NULL,false)==-EIO && decompresses==2);
 assert(!locked && !mappings && !streams);
 return 0;
}
'''
        self.run_c(source)

    def test_decompression_success_requires_one_complete_page(self):
        source = host.COMMON + r'''
struct zcomp_strm { void *tfm; };
static unsigned int decoded_bytes;
static int backend_error;
static int crypto_comp_decompress(void *tfm,const void *src,unsigned int src_len,void *dst,unsigned int *dst_len) {
 assert(*dst_len==PAGE_SIZE && tfm && src && src_len==64 && dst);
 *dst_len=decoded_bytes;
 return backend_error;
}
'''
        source += host.function('drivers/block/zram/zcomp.c', 'int zcomp_decompress(') + r'''
int main(void) {
 char src[64]={0},dst[PAGE_SIZE];
 struct zcomp_strm stream={.tfm=&stream};
 decoded_bytes=PAGE_SIZE;
 assert(!zcomp_decompress(&stream,src,sizeof(src),dst));
 decoded_bytes=PAGE_SIZE-1;
 assert(zcomp_decompress(&stream,src,sizeof(src),dst)==-EIO);
 decoded_bytes=0;
 assert(zcomp_decompress(&stream,src,sizeof(src),dst)==-EIO);
 backend_error=-EINVAL;
 assert(zcomp_decompress(&stream,src,sizeof(src),dst)==-EINVAL);
 return 0;
}
'''
        self.run_c(source)


if __name__ == '__main__':
    unittest.main()
