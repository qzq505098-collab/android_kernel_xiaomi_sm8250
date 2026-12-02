/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _NQ_NCI_LMI_H
#define _NQ_NCI_LMI_H
#include <linux/types.h>
#include <linux/errno.h>

static inline int nqx_lmi_reset_info_offset(const u8 *data, int len)
{
	if (!data || len < 3 || data[2] < 4 || data[2] + 3 > len)
		return -EPROTO;
	return data[2] + 2;
}
#endif
