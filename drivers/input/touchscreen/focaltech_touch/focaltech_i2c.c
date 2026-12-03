/*
 *
 * FocalTech TouchScreen driver.
 *
 * Copyright (c) 2010-2017, FocalTech Systems, Ltd., all rights reserved.
 *
 * This software is licensed under the terms of the GNU General Public
 * License version 2, as published by the Free Software Foundation, and
 * may be copied, distributed, and modified under those terms.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 */

/************************************************************************
*
* File Name: focaltech_i2c.c
*
*    Author: fupeipei
*
*   Created: 2016-08-04
*
*  Abstract: i2c communication with TP
*
*   Version: v1.0
*
* Revision History:
*        v1.0:
*            First release. By fupeipei 2016-08-04
************************************************************************/

/*****************************************************************************
* Included header files
*****************************************************************************/
#include "focaltech_core.h"

/*****************************************************************************
* Private constant and macro definitions using #define
*****************************************************************************/
#define I2C_RETRY_NUMBER        3
/*****************************************************************************
* Private enumerations, structures and unions using typedef
*****************************************************************************/

/*****************************************************************************
* Static variables
*****************************************************************************/
static DEFINE_MUTEX(i2c_rw_access);

/*****************************************************************************
* Global variable or extern global variabls/functions
*****************************************************************************/

/*****************************************************************************
* Static function prototypes
*****************************************************************************/

/*****************************************************************************
* functions body
*****************************************************************************/

/* Preserve the message count on success for the existing callers. */
static int fts_i2c_xfer(struct i2c_client *client, struct i2c_msg *msgs,
			int count)
{
	int attempt, ret;

	mutex_lock(&i2c_rw_access);
	for (attempt = 0; attempt < I2C_RETRY_NUMBER; attempt++) {
		ret = i2c_transfer(client->adapter, msgs, count);
		if (ret == count)
			break;
	}
	mutex_unlock(&i2c_rw_access);

	if (ret != count) {
		dev_err_ratelimited(&client->dev,
				    "I2C transfer incomplete: expected %d, got %d\n",
				    count, ret);
		if (ret >= 0)
			ret = -EIO;
	}
	return ret;
}

int fts_i2c_read(struct i2c_client *client, char *writebuf, int writelen,
		 char *readbuf, int readlen)
{
	struct i2c_msg msgs[2];
	int count = 0;
	u8 command;

	if (readlen < 0 || readlen > U16_MAX || writelen < 0 || writelen > U16_MAX)
		return -EINVAL;
	if (!readlen)
		return 0;
	if (!readbuf || (writelen && !writebuf))
		return -EINVAL;

	if (writelen) {
		msgs[count++] = (struct i2c_msg) {
			.addr = client->addr,
			.len = writelen,
			.buf = (u8 *)writebuf,
		};
		/* An in-place read must retry with the original register address. */
		if (writelen == 1 && writebuf == readbuf) {
			command = *writebuf;
			msgs[0].buf = &command;
		}
	}
	msgs[count++] = (struct i2c_msg) {
		.addr = client->addr,
		.flags = I2C_M_RD,
		.len = readlen,
		.buf = (u8 *)readbuf,
	};
	return fts_i2c_xfer(client, msgs, count);
}

int fts_i2c_write(struct i2c_client *client, char *writebuf, int writelen)
{
	struct i2c_msg msg;

	if (writelen < 0 || writelen > U16_MAX || (writelen && !writebuf))
		return -EINVAL;
	if (!writelen)
		return 0;

	msg = (struct i2c_msg) {
		.addr = client->addr,
		.len = writelen,
		.buf = (u8 *)writebuf,
	};
	return fts_i2c_xfer(client, &msg, 1);
}

/************************************************************************
* Name: fts_i2c_write_reg
* Brief: write register
* Input: i2c info, reg address, reg value
* Output: no
* Return: fail <0
***********************************************************************/
int fts_i2c_write_reg(struct i2c_client *client, u8 regaddr, u8 regvalue)
{
	u8 buf[2] = { 0 };

	buf[0] = regaddr;
	buf[1] = regvalue;
	return fts_i2c_write(client, buf, sizeof(buf));
}

/************************************************************************
* Name: fts_i2c_read_reg
* Brief: read register
* Input: i2c info, reg address, reg value
* Output: get reg value
* Return: fail <0
***********************************************************************/
int fts_i2c_read_reg(struct i2c_client *client, u8 regaddr, u8 *regvalue)
{
	return fts_i2c_read(client, &regaddr, 1, regvalue, 1);
}

/************************************************************************
* HID to standard I2C
***********************************************************************/
void fts_i2c_hid2std(struct i2c_client *client)
{
	int ret = 0;
	u8 buf[3] = { 0xeb, 0xaa, 0x09 };

	ret = fts_i2c_write(client, buf, 3);
	if (ret < 0)
		FTS_ERROR("hid2std cmd write fail");
	else {
		msleep(10);
		buf[0] = buf[1] = buf[2] = 0;
		ret = fts_i2c_read(client, NULL, 0, buf, 3);
		if (ret < 0)
			FTS_ERROR("hid2std cmd read fail");
		else if ((0xeb == buf[0]) && (0xaa == buf[1]) && (0x08 == buf[2])) {
			FTS_DEBUG("hidi2c change to stdi2c successful");
		} else {
			FTS_ERROR("hidi2c change to stdi2c fail");
		}
	}
}

/************************************************************************
* Name: fts_i2c_init
* Brief: fts i2c init
* Input:
* Output:
* Return:
***********************************************************************/
int fts_i2c_init(void)
{
	FTS_FUNC_ENTER();

	FTS_FUNC_EXIT();
	return 0;
}

/************************************************************************
* Name: fts_i2c_exit
* Brief: fts i2c exit
* Input:
* Output:
* Return:
***********************************************************************/
int fts_i2c_exit(void)
{
	FTS_FUNC_ENTER();

	FTS_FUNC_EXIT();
	return 0;
}
