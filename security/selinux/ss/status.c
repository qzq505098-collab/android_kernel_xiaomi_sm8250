/*
 * mmap based event notifications for SELinux
 *
 * Author: KaiGai Kohei <kaigai@ak.jp.nec.com>
 *
 * Copyright (C) 2010 NEC corporation
 *
 * This program is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License version 2,
 * as published by the Free Software Foundation.
 */
#include <linux/kernel.h>
#include <linux/gfp.h>
#include <linux/mm.h>
#include <linux/mutex.h>
#include "avc.h"
#include "services.h"
#include <linux/lockdep.h>
#include <linux/string.h>

#ifdef CONFIG_KSU_SUSFS
static void susfs_sync_status_view_locked_419(struct selinux_state *state);
#endif

/*
 * The selinux_status_page shall be exposed to userspace applications
 * using mmap interface on /selinux/status.
 * It enables to notify applications a few events that will cause reset
 * of userspace access vector without context switching.
 *
 * The selinux_kernel_status structure on the head of status page is
 * protected from concurrent accesses using seqlock logic, so userspace
 * application should reference the status page according to the seqlock
 * logic.
 *
 * Typically, application checks status->sequence at the head of access
 * control routine. If it is odd-number, kernel is updating the status,
 * so please wait for a moment. If it is changed from the last sequence
 * number, it means something happen, so application will reset userspace
 * avc, if needed.
 * In most cases, application shall confirm the kernel status is not
 * changed without any system call invocations.
 */

/*
 * selinux_kernel_status_page
 *
 * It returns a reference to selinux_status_page. If the status page is
 * not allocated yet, it also tries to allocate it at the first time.
 */
struct page *selinux_kernel_status_page(struct selinux_state *state)
{
	struct selinux_kernel_status   *status;
	struct page		       *result = NULL;

	mutex_lock(&state->ss->status_lock);
	if (!state->ss->status_page) {
		state->ss->status_page = alloc_page(GFP_KERNEL|__GFP_ZERO);

		if (state->ss->status_page) {
			status = page_address(state->ss->status_page);

			status->version = SELINUX_KERNEL_STATUS_VERSION;
			status->sequence = 0;
			status->enforcing = enforcing_enabled(state);
			/*
			 * NOTE: the next policyload event shall set
			 * a positive value on the status->policyload,
			 * although it may not be 1, but never zero.
			 * So, application can know it was updated.
			 */
			status->policyload = 0;
			status->deny_unknown =
				!security_get_allow_unknown(state);
		}
	}
	result = state->ss->status_page;
	mutex_unlock(&state->ss->status_lock);

	return result;
}

/*
 * selinux_status_update_setenforce
 *
 * It updates status of the current enforcing/permissive mode.
 */
void selinux_status_update_setenforce(struct selinux_state *state,
				      int enforcing)
{
	struct selinux_kernel_status   *status;

	mutex_lock(&state->ss->status_lock);
	if (state->ss->status_page) {
		status = page_address(state->ss->status_page);

		status->sequence++;
		smp_wmb();

		status->enforcing = enforcing;

		smp_wmb();
		status->sequence++;
	}
#ifdef CONFIG_KSU_SUSFS
	susfs_sync_status_view_locked_419(state);
#endif
	mutex_unlock(&state->ss->status_lock);
}

/*
 * selinux_status_update_policyload
 *
 * It updates status of the times of policy reloaded, and current
 * setting of deny_unknown.
 */
void selinux_status_update_policyload(struct selinux_state *state,
				      int seqno)
{
	struct selinux_kernel_status   *status;

	mutex_lock(&state->ss->status_lock);
	if (state->ss->status_page) {
		status = page_address(state->ss->status_page);

		status->sequence++;
		smp_wmb();

		status->policyload = seqno;
		status->deny_unknown = !security_get_allow_unknown(state);

		smp_wmb();
		status->sequence++;
	}
#ifdef CONFIG_KSU_SUSFS
	susfs_sync_status_view_locked_419(state);
#endif
	mutex_unlock(&state->ss->status_lock);
}

#ifdef CONFIG_KSU_SUSFS
/* The built-in provider owns this page for the lifetime of the kernel.
 * Open files pin it too, so old read/mmap users remain valid across toggles.
 */
static struct page *susfs_status_view_419;
static struct selinux_kernel_status susfs_status_baseline_419;
static bool susfs_status_captured_419;

static void susfs_write_status_view_419(struct selinux_kernel_status *dst,
				      const struct selinux_kernel_status *src)
{
	if (dst->version == src->version && dst->enforcing == src->enforcing &&
	    dst->policyload == src->policyload && dst->deny_unknown == src->deny_unknown)
		return;
	WRITE_ONCE(dst->sequence, dst->sequence + 1);
	smp_wmb();
	dst->version = src->version;
	dst->enforcing = src->enforcing;
	dst->policyload = src->policyload;
	dst->deny_unknown = src->deny_unknown;
	smp_wmb();
	WRITE_ONCE(dst->sequence, dst->sequence + 1);
}

static void susfs_sync_status_view_locked_419(struct selinux_state *state)
{
	struct selinux_kernel_status *real;
	const struct selinux_kernel_status *selected;

	lockdep_assert_held(&state->ss->status_lock);
	if (!state->ss->status_page)
		return;
	real = page_address(state->ss->status_page);
	/* Native policy/enforcing changes before the next KSU transaction
	 * become the baseline for that policy generation.
	 */
	if (!susfs_original_policy_ready_419() && susfs_status_captured_419)
		susfs_status_baseline_419 = *real;
	if (!susfs_status_view_419)
		return;
	selected = susfs_selinux_hide_active_419() && susfs_status_captured_419 ?
		&susfs_status_baseline_419 : real;
	susfs_write_status_view_419(page_address(susfs_status_view_419), selected);
}

int susfs_prepare_status_419(struct selinux_state *state)
{
	struct page *real;
	int ret = 0;

	if (!selinux_initialized(state))
		return -EAGAIN;
	real = selinux_kernel_status_page(state);
	if (!real)
		return -ENOMEM;
	mutex_lock(&state->ss->status_lock);
	if (!susfs_status_captured_419) {
		/* A late allocation cannot reconstruct the pre-KSU status. */
		if (susfs_original_policy_ready_419()) {
			ret = -EAGAIN;
			goto out;
		}
		susfs_status_baseline_419 = *(struct selinux_kernel_status *)page_address(real);
		susfs_status_captured_419 = true;
	}
	if (!susfs_status_view_419) {
		susfs_status_view_419 = alloc_page(GFP_KERNEL | __GFP_ZERO);
		if (!susfs_status_view_419) {
			ret = -ENOMEM;
			goto out;
		}
		memcpy(page_address(susfs_status_view_419), page_address(real),
		       sizeof(struct selinux_kernel_status));
	}
out:
	mutex_unlock(&state->ss->status_lock);
	return ret;
}

static int susfs_apply_hide_locked_419(struct selinux_state *state, bool enabled)
{
	int ret = 0;

	lockdep_assert_held(&state->ss->status_lock);
	if (enabled) {
		if (!susfs_status_view_419 || !susfs_status_captured_419 ||
		    !susfs_original_policy_ready_419()) {
			ret = -EAGAIN;
			goto out;
		}
		/* Populate before publishing running, while open is excluded. */
		susfs_write_status_view_419(page_address(susfs_status_view_419),
					    &susfs_status_baseline_419);
		if (!susfs_publish_hide_running_419(true)) {
			ret = -EAGAIN;
			susfs_sync_status_view_locked_419(state);
			goto out;
		}
	} else {
		susfs_publish_hide_running_419(false);
		susfs_sync_status_view_locked_419(state);
	}
out:
	return ret;
}

int susfs_selinux_hide_set_419(u64 value)
{
	struct selinux_state *state = &selinux_state;
	int ret = 0;

	if (value > 1)
		return -EINVAL;
	if (value) {
		ret = susfs_prepare_status_419(state);
		if (ret)
			return ret;
	}
	mutex_lock(&state->ss->status_lock);
	ret = susfs_apply_hide_locked_419(state, value != 0);
	if (!ret)
		WRITE_ONCE(ksu_selinux_hide_enabled, value != 0);
	mutex_unlock(&state->ss->status_lock);
	return ret;
}

int susfs_selinux_hide_get_419(u64 *value)
{
	struct selinux_state *state = &selinux_state;
	bool active;

	mutex_lock(&state->ss->status_lock);
	active = susfs_selinux_hide_active_419() && susfs_status_captured_419 &&
		 susfs_status_view_419;
	if (!active)
		susfs_publish_hide_running_419(false);
	susfs_sync_status_view_locked_419(state);
	*value = active;
	mutex_unlock(&state->ss->status_lock);
	return 0;
}

void susfs_refresh_selinux_hide_419(void)
{
	struct selinux_state *state = &selinux_state;

	/* Preserve the requested setting, but report inactive while a native
	 * reload has removed the old policy snapshot.
	 */
	if (READ_ONCE(ksu_selinux_hide_enabled))
		(void)susfs_prepare_status_419(state);
	mutex_lock(&state->ss->status_lock);
	(void)susfs_apply_hide_locked_419(state, READ_ONCE(ksu_selinux_hide_enabled));
	mutex_unlock(&state->ss->status_lock);
}

struct page *susfs_get_status_page_419(struct selinux_state *state)
{
	struct page *page;
	bool app = current_uid().val >= 10000;

	/* Always give applications the stable view, including before enable.
	 * Existing descriptors and VMAs must follow later manager toggles.
	 */
	if (app && susfs_prepare_status_419(state))
		return NULL;
	page = selinux_kernel_status_page(state);
	if (!page)
		return NULL;
	mutex_lock(&state->ss->status_lock);
	susfs_sync_status_view_locked_419(state);
	if (app)
		page = susfs_status_view_419;
	get_page(page);
	mutex_unlock(&state->ss->status_lock);
	return page;
}
#endif
