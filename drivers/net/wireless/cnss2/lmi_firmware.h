/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _CNSS_LMI_FIRMWARE_H
#define _CNSS_LMI_FIRMWARE_H
#include <linux/types.h>

#define CNSS_LMI_REGDB_FILE "regdb_j11.bin"

static inline const char *cnss_lmi_bdf_name(bool global, bool india, bool b_bom)
{
	if (global)
		return "bd_j11gl.elf";
	if (india)
		return "bd_j11in.elf";
	return b_bom ? "bd_j11_b.elf" : "bd_j11.elf";
}
#endif
