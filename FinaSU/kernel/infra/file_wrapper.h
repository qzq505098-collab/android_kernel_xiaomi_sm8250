#ifndef KSU_FILE_WRAPPER_H
#define KSU_FILE_WRAPPER_H

#include <linux/file.h>
#include <linux/fs.h>

int ksu_install_file_wrapper(int fd);
#ifdef CONFIG_KSU_LEGACY_419
struct file;
struct file *ksu_get_real_file(struct file *file);
#endif
void ksu_file_wrapper_init(void);

#endif // KSU_FILE_WRAPPER_H
