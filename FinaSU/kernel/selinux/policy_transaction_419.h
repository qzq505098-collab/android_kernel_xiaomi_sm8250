/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef __KSU_POLICY_TRANSACTION_419_H
#define __KSU_POLICY_TRANSACTION_419_H

#include <linux/types.h>

struct mutex;
struct policydb;

struct ksu_policy_edit_419 {
    struct mutex *lock;
    struct policydb *replacement;
};

int ksu_policy_begin_419(struct ksu_policy_edit_419 *edit);
u32 ksu_policy_commit_419(struct ksu_policy_edit_419 *edit);
void ksu_policy_finish_419(struct ksu_policy_edit_419 *edit);

#endif
