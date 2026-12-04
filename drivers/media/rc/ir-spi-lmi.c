// SPDX-License-Identifier: GPL-2.0
/* Android lmi raw SPI IR ABI; generic ir-spi-led remains in ir-spi.c. */
#include <linux/compat.h>
#include <linux/fs.h>
#include <linux/kref.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/slab.h>
#include <linux/spi/spi.h>
#include <linux/uaccess.h>
#include <uapi/linux/lirc.h>
#include "ir-spi-lmi.h"

struct lmi_ir {
	struct miscdevice misc;
	struct spi_device *spi;
	struct mutex lock;
	struct kref refs;
	u8 *buffer;
	size_t capacity;
	u32 length;
	unsigned int users;
};

static void lmi_ir_free(struct kref *ref)
{
	struct lmi_ir *ir = container_of(ref, struct lmi_ir, refs);

	kfree(ir->buffer);
	kfree(ir);
}

static int lmi_ir_open(struct inode *inode, struct file *file)
{
	struct lmi_ir *ir = container_of(file->private_data, struct lmi_ir, misc);
	int ret = 0;

	mutex_lock(&ir->lock);
	if (!ir->spi) {
		ret = -ENODEV;
	} else {
		kref_get(&ir->refs);
		ir->users++;
		file->private_data = ir;
		nonseekable_open(inode, file);
	}
	mutex_unlock(&ir->lock);
	return ret;
}

static int lmi_ir_release(struct inode *inode, struct file *file)
{
	struct lmi_ir *ir = file->private_data;

	mutex_lock(&ir->lock);
	if (!--ir->users) {
		ir->length = 0;
		kfree(ir->buffer);
		ir->buffer = NULL;
		ir->capacity = 0;
	}
	mutex_unlock(&ir->lock);
	kref_put(&ir->refs, lmi_ir_free);
	return 0;
}

static long lmi_ir_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	struct lmi_ir *ir = file->private_data;
	u32 length;
	int ret;

	/* The stock Android HAL uses this command to select raw byte length. */
	if (cmd != LIRC_SET_SEND_MODE)
		return -ENOTTY;
	if (get_user(length, (u32 __user *)arg))
		return -EFAULT;
	ret = ir_spi_lmi_valid_length(length);
	if (ret)
		return ret;
	mutex_lock(&ir->lock);
	if (!ir->spi)
		ret = -ENODEV;
	else if (ir->users > 1 && ir->length != length)
		ret = -EPERM;
	else
		ir->length = length;
	mutex_unlock(&ir->lock);
	return ret;
}

#ifdef CONFIG_COMPAT
static long lmi_ir_compat_ioctl(struct file *file, unsigned int cmd,
			       unsigned long arg)
{
	return lmi_ir_ioctl(file, cmd, (unsigned long)compat_ptr(arg));
}
#endif

static ssize_t lmi_ir_write(struct file *file, const char __user *buf,
			    size_t count, loff_t *offset)
{
	struct lmi_ir *ir = file->private_data;
	struct spi_transfer xfer = { .speed_hz = 1920000, .bits_per_word = 32 };
	int ret = ir_spi_lmi_valid_length(count);

	if (ret || !count)
		return ret;
	ret = mutex_lock_interruptible(&ir->lock);
	if (ret)
		return ret;
	if (!ir->spi) {
		ret = -ENODEV;
		goto out;
	}
	if (ir->length && count != ir->length) {
		ret = -EINVAL;
		goto out;
	}
	if (count > ir->capacity) {
		u8 *buffer;

		/* SPI needs DMA-capable storage. Each write replaces its contents. */
		buffer = kmalloc(count, GFP_KERNEL);
		if (!buffer) {
			ret = -ENOMEM;
			goto out;
		}
		kfree(ir->buffer);
		ir->buffer = buffer;
		ir->capacity = count;
	}
	if (copy_from_user(ir->buffer, buf, count)) {
		ret = -EFAULT;
		goto out;
	}
	xfer.tx_buf = ir->buffer;
	xfer.len = count;
	ret = spi_sync_transfer(ir->spi, &xfer, 1);
out:
	mutex_unlock(&ir->lock);
	return ret ? ret : count;
}

static const struct file_operations lmi_ir_fops = {
	.owner = THIS_MODULE,
	.open = lmi_ir_open,
	.release = lmi_ir_release,
	.write = lmi_ir_write,
	.unlocked_ioctl = lmi_ir_ioctl,
#ifdef CONFIG_COMPAT
	.compat_ioctl = lmi_ir_compat_ioctl,
#endif
	.llseek = no_llseek,
};

static int lmi_ir_probe(struct spi_device *spi)
{
	struct lmi_ir *ir;
	int ret;

	ir = kzalloc(sizeof(*ir), GFP_KERNEL);
	if (!ir)
		return -ENOMEM;
	mutex_init(&ir->lock);
	kref_init(&ir->refs);
	ir->spi = spi;
	ir->misc.minor = MISC_DYNAMIC_MINOR;
	ir->misc.name = "ir_spi";
	ir->misc.fops = &lmi_ir_fops;
	ir->misc.parent = &spi->dev;
	ret = misc_register(&ir->misc);
	if (ret) {
		kref_put(&ir->refs, lmi_ir_free);
		return ret;
	}
	spi_set_drvdata(spi, ir);
	return 0;
}

static int lmi_ir_remove(struct spi_device *spi)
{
	struct lmi_ir *ir = spi_get_drvdata(spi);

	misc_deregister(&ir->misc);
	mutex_lock(&ir->lock);
	ir->spi = NULL;
	mutex_unlock(&ir->lock);
	kref_put(&ir->refs, lmi_ir_free);
	return 0;
}

static const struct of_device_id lmi_ir_match[] = {
	{ .compatible = "ir-spi" },
	{ }
};
MODULE_DEVICE_TABLE(of, lmi_ir_match);

static struct spi_driver lmi_ir_driver = {
	.probe = lmi_ir_probe,
	.remove = lmi_ir_remove,
	.driver = { .name = "ir-spi-lmi", .of_match_table = lmi_ir_match },
};
module_spi_driver(lmi_ir_driver);
MODULE_DESCRIPTION("Xiaomi lmi Android raw SPI IR transmitter");
MODULE_LICENSE("GPL v2");
