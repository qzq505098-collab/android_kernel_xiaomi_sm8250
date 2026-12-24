// SPDX-License-Identifier: GPL-2.0-only
#include <linux/errno.h>
#include <linux/mutex.h>
#include <linux/spinlock.h>
#include <linux/slab.h>
#include <linux/vmalloc.h>

#include "security.h"
#include "ss/policydb.h"
#include "ss/services.h"
#include "policy_transaction_419.h"

extern struct mutex *ksu_selinuxfs_policy_mutex(void);

static int clone_policy(struct selinux_ss *state, struct policydb *replacement)
{
    struct policydb *original = &state->policydb;
    size_t size = max_t(size_t, original->len, PAGE_SIZE);
    unsigned int attempt;

    /*
     * The 4.19 policy writer consumes a caller-supplied buffer. Leave
     * room for type/role bitmaps expanded since the last serialization.
     */
    for (attempt = 0; attempt < 5; ++attempt) {
        struct policy_file file;
        void *buffer = vmalloc(size);
        int ret;

        if (!buffer)
            return -ENOMEM;
        file.data = buffer;
        file.len = size;
        read_lock(&state->policy_rwlock);
        ret = policydb_write(original, &file);
        read_unlock(&state->policy_rwlock);
        if (!ret) {
            size_t serialized = size - file.len;

            file.data = buffer;
            file.len = serialized;
            ret = policydb_read(replacement, &file);
            vfree(buffer);
            if (!ret)
                replacement->len = serialized;
            return ret;
        }
        vfree(buffer);
        if (ret != -EINVAL || size > SIZE_MAX / 2)
            return ret;
        size *= 2;
    }
    return -EOVERFLOW;
}

int ksu_policy_begin_419(struct ksu_policy_edit_419 *edit)
{
    int ret;

    edit->lock = ksu_selinuxfs_policy_mutex();
    if (!edit->lock)
        return -EAGAIN;

    edit->replacement = kzalloc(sizeof(*edit->replacement), GFP_KERNEL);
    if (!edit->replacement)
        return -ENOMEM;

    mutex_lock(edit->lock);
    if (!selinux_initialized(&selinux_state))
        ret = -EAGAIN;
    else {
#ifdef CONFIG_KSU_SUSFS
        int status_ret = susfs_prepare_status_419(&selinux_state);
        if (status_ret)
            pr_warn("legacy SELinux status capture failed: %d\n", status_ret);
#endif
        ret = clone_policy(selinux_state.ss, edit->replacement);
    }
    if (ret) {
        mutex_unlock(edit->lock);
        kfree(edit->replacement);
    }
    return ret;
}

u32 ksu_policy_commit_419(struct ksu_policy_edit_419 *edit)
{
    struct selinux_ss *state = selinux_state.ss;
    u32 generation;

    lockdep_assert_held(edit->lock);
    write_lock_irq(&state->policy_rwlock);
    swap(state->policydb, *edit->replacement);
#ifdef CONFIG_KSU_SUSFS
    if (susfs_save_original_policy_419(edit->replacement))
        edit->replacement = NULL;
#endif
    generation = ++state->latest_granting;
    write_unlock_irq(&state->policy_rwlock);
    return generation;
}

void ksu_policy_finish_419(struct ksu_policy_edit_419 *edit)
{
    if (edit->replacement)
        policydb_destroy(edit->replacement);
    kfree(edit->replacement);
    mutex_unlock(edit->lock);
#ifdef CONFIG_KSU_SUSFS
    susfs_refresh_selinux_hide_419();
#endif
}
