/**
 * Copyright (C) 2021 XiaoMi, Inc.
 *
 * This program is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License version 2 and
 * only version 2 as published by the Free Software Foundation.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 */

#include <linux/module.h>
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/err.h>
#include <linux/string.h>
#include <linux/cdev.h>
#include <linux/fs.h>
#include <linux/device.h>
#include <linux/slab.h>
#include <linux/uaccess.h>
#include <linux/poll.h>
#include <linux/vmalloc.h>
#include "xlogchar.h"

static struct xlogchar_dev *xlogdriver;

static bool xlog_valid_count(size_t count)
{
	return count <= XLOGBUF_SIZE && !(count % XLOGPKG_SIZE);
}

/* Call with xlog_mutex held. Readers cannot see data until a write commits. */
static int xlog_prepare_write(size_t count, int full_error)
{
	if (xlogdriver->free_size < count)
		return full_error;
	if (!xlogdriver->buf) {
		xlogdriver->buf = vzalloc(XLOGBUF_SIZE);
		if (!xlogdriver->buf)
			return -ENOMEM;
	}
	return 0;
}

static ssize_t xlogchar_read(struct file *file, char __user *buf, size_t count,
			   loff_t *ppos)
{
	size_t first;
	int ret;

	if (!xlog_valid_count(count))
		return -EBADMSG;
	if (!count)
		return 0;
	for (;;) {
		ret = mutex_lock_interruptible(&xlogdriver->xlog_mutex);
		if (ret)
			return ret;
		if (XLOGBUF_SIZE - xlogdriver->free_size >= count)
			break;
		mutex_unlock(&xlogdriver->xlog_mutex);
		if (file->f_flags & O_NONBLOCK)
			return -EAGAIN;
		ret = wait_event_interruptible(xlogdriver->wait_q,
			XLOGBUF_SIZE - READ_ONCE(xlogdriver->free_size) >= count);
		if (ret)
			return ret;
	}
	first = min_t(size_t, count, XLOGBUF_SIZE - xlogdriver->readindex);
	if (copy_to_user(buf, xlogdriver->buf + xlogdriver->readindex, first) ||
	    (count > first && copy_to_user(buf + first, xlogdriver->buf,
					  count - first))) {
		mutex_unlock(&xlogdriver->xlog_mutex);
		return -EFAULT;
	}
	xlogdriver->readindex = (xlogdriver->readindex + count) % XLOGBUF_SIZE;
	xlogdriver->free_size += count;
	mutex_unlock(&xlogdriver->xlog_mutex);
	wake_up_interruptible(&xlogdriver->wait_q);
	return count;
}

static ssize_t xlogchar_write(struct file *file, const char __user *buf,
			    size_t count, loff_t *ppos)
{
	size_t first;
	int ret;

	if (!xlog_valid_count(count))
		return -EBADMSG;
	if (!count)
		return 0;
	ret = mutex_lock_interruptible(&xlogdriver->xlog_mutex);
	if (ret)
		return ret;
	ret = xlog_prepare_write(count, file->f_flags & O_NONBLOCK ? -EAGAIN : -EIO);
	if (ret) {
		mutex_unlock(&xlogdriver->xlog_mutex);
		return ret;
	}
	first = min_t(size_t, count, XLOGBUF_SIZE - xlogdriver->writeindex);
	if (copy_from_user(xlogdriver->buf + xlogdriver->writeindex, buf, first) ||
	    (count > first && copy_from_user(xlogdriver->buf, buf + first,
					    count - first))) {
		mutex_unlock(&xlogdriver->xlog_mutex);
		return -EFAULT;
	}
	xlogdriver->writeindex = (xlogdriver->writeindex + count) % XLOGBUF_SIZE;
	xlogdriver->free_size -= count;
	mutex_unlock(&xlogdriver->xlog_mutex);
	wake_up_interruptible(&xlogdriver->wait_q);
	return count;
}

ssize_t xlogchar_kwrite(const char *buf, size_t count)
{
	size_t first;
	int ret;

	if (!xlogdriver)
		return -ENODEV;
	if (!xlog_valid_count(count))
		return -EBADMSG;
	if (!count)
		return 0;
	if (!buf)
		return -EINVAL;
	mutex_lock(&xlogdriver->xlog_mutex);
	ret = xlog_prepare_write(count, -EIO);
	if (ret) {
		mutex_unlock(&xlogdriver->xlog_mutex);
		return ret;
	}
	first = min_t(size_t, count, XLOGBUF_SIZE - xlogdriver->writeindex);
	memcpy(xlogdriver->buf + xlogdriver->writeindex, buf, first);
	memcpy(xlogdriver->buf, buf + first, count - first);
	xlogdriver->writeindex = (xlogdriver->writeindex + count) % XLOGBUF_SIZE;
	xlogdriver->free_size -= count;
	mutex_unlock(&xlogdriver->xlog_mutex);
	wake_up_interruptible(&xlogdriver->wait_q);
	return count;
}
EXPORT_SYMBOL(xlogchar_kwrite);

static unsigned int xlogchar_poll(struct file *file, poll_table *wait)
{
	size_t available;
	unsigned int mask = 0;

	poll_wait(file, &xlogdriver->wait_q, wait);
	available = READ_ONCE(xlogdriver->free_size);
	if (XLOGBUF_SIZE - available >= XLOGPKG_SIZE)
		mask |= POLLIN | POLLRDNORM;
	if (available >= XLOGPKG_SIZE)
		mask |= POLLOUT | POLLWRNORM;
	return mask;
}

static const struct file_operations xlogcharfops = {
	.owner = THIS_MODULE,
	.read = xlogchar_read,
	.write = xlogchar_write,
	.poll = xlogchar_poll,
	.llseek = no_llseek,
};

static int __init xlogchar_init(void)
{
	dev_t dev;
	int ret;

	xlogdriver = kzalloc(sizeof(*xlogdriver) + sizeof("xlog"), GFP_KERNEL);
	if (!xlogdriver)
		return -ENOMEM;
	mutex_init(&xlogdriver->xlog_mutex);
	init_waitqueue_head(&xlogdriver->wait_q);
	xlogdriver->name = (char *)(xlogdriver + 1);
	strlcpy(xlogdriver->name, "xlog", sizeof("xlog"));
	xlogdriver->free_size = XLOGBUF_SIZE;
	xlogdriver->num = 1;
	ret = alloc_chrdev_region(&dev, 0, 1, "xlog");
	if (ret)
		goto free_driver;
	xlogdriver->major = MAJOR(dev);
	xlogdriver->minor_start = MINOR(dev);
	xlogdriver->cdev = cdev_alloc();
	if (!xlogdriver->cdev) {
		ret = -ENOMEM;
		goto unregister_region;
	}
	xlogdriver->cdev->ops = &xlogcharfops;
	xlogdriver->cdev->owner = THIS_MODULE;
	ret = cdev_add(xlogdriver->cdev, dev, 1);
	if (ret) {
		kobject_put(&xlogdriver->cdev->kobj);
		goto unregister_region;
	}
	xlogdriver->xlogchar_class = class_create(THIS_MODULE, "xlog");
	if (IS_ERR(xlogdriver->xlogchar_class)) {
		ret = PTR_ERR(xlogdriver->xlogchar_class);
		goto delete_cdev;
	}
	xlogdriver->xlog_dev = device_create(xlogdriver->xlogchar_class, NULL,
					   dev, xlogdriver, "xlog");
	if (IS_ERR(xlogdriver->xlog_dev)) {
		ret = PTR_ERR(xlogdriver->xlog_dev);
		goto destroy_class;
	}
	return 0;

destroy_class:
	class_destroy(xlogdriver->xlogchar_class);
delete_cdev:
	cdev_del(xlogdriver->cdev);
unregister_region:
	unregister_chrdev_region(dev, 1);
free_driver:
	vfree(xlogdriver->buf);
	kfree(xlogdriver);
	xlogdriver = NULL;
	return ret;
}

static void __exit xlogchar_exit(void)
{
	dev_t dev = MKDEV(xlogdriver->major, xlogdriver->minor_start);

	device_destroy(xlogdriver->xlogchar_class, dev);
	class_destroy(xlogdriver->xlogchar_class);
	cdev_del(xlogdriver->cdev);
	unregister_chrdev_region(dev, 1);
	vfree(xlogdriver->buf);
	kfree(xlogdriver);
	xlogdriver = NULL;
}
core_initcall(xlogchar_init);
module_exit(xlogchar_exit);
MODULE_DESCRIPTION("Xiaomi audio event character device");
MODULE_LICENSE("GPL v2");
