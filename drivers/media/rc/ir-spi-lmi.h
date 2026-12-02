/* SPDX-License-Identifier: GPL-2.0 */
#ifndef _IR_SPI_LMI_H
#define _IR_SPI_LMI_H

#include <linux/types.h>
#include <linux/errno.h>

#define IR_SPI_LMI_MAX_BYTES 150000U

static inline int ir_spi_lmi_valid_length(size_t count)
{
	return count <= IR_SPI_LMI_MAX_BYTES && !(count % 4) ? 0 : -EINVAL;
}

#endif
