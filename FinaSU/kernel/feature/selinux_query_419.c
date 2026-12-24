// SPDX-License-Identifier: GPL-2.0-only
#include <linux/init.h>
#include "klog.h"
#include "security.h"
#include "policy/feature.h"
#include "selinux_hide.h"

bool ksu_selinux_hide_enabled __read_mostly;
bool ksu_selinux_hide_running __read_mostly;

static int selinux_query_get(u64 *value)
{
    return susfs_selinux_hide_get_419(value);
}

static int selinux_query_set(u64 value)
{
    return susfs_selinux_hide_set_419(value);
}

static const struct ksu_feature_handler selinux_query_handler = {
    .feature_id = KSU_FEATURE_SELINUX_HIDE,
    .name = "selinux_hide",
    .get_handler = selinux_query_get,
    .set_handler = selinux_query_set,
};

void __init ksu_selinux_hide_init(void)
{
    int ret = ksu_register_feature_handler(&selinux_query_handler);
    if (ret)
        pr_err("failed to register legacy SELinux feature: %d\n", ret);
}

void ksu_selinux_hide_handle_second_stage(void)
{
    int ret = susfs_prepare_status_419(&selinux_state);
    if (ret)
        pr_warn("legacy SELinux status capture unavailable: %d\n", ret);
}

void ksu_selinux_hide_handle_post_fs_data(void)
{
    susfs_refresh_selinux_hide_419();
}

void ksu_selinux_hide_drop_backup_if_unused(void)
{
    /* Keep one snapshot for the 4.19 provider's late-enable interface. */
    susfs_refresh_selinux_hide_419();
}

void __exit ksu_selinux_hide_exit(void)
{
    (void)susfs_selinux_hide_set_419(0);
    ksu_unregister_feature_handler(KSU_FEATURE_SELINUX_HIDE);
}
