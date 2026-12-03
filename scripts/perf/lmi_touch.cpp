// SPDX-License-Identifier: GPL-2.0-only
// Virtual Linux touchscreen for Settings-only input-path experiments.
#define _GNU_SOURCE 1
#include <linux/input.h>
#include <linux/uinput.h>
#include <sys/ioctl.h>
#include <fcntl.h>
#include <unistd.h>
#include <time.h>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <stdexcept>
#include <string>

static uint64_t now_ns() {
    timespec value{};
    if (clock_gettime(CLOCK_MONOTONIC, &value)) throw std::runtime_error("clock_gettime");
    return uint64_t(value.tv_sec) * 1000000000ULL + value.tv_nsec;
}

static void sleep_until(uint64_t deadline) {
    timespec value{time_t(deadline / 1000000000ULL), long(deadline % 1000000000ULL)};
    int result;
    do { result = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &value, nullptr); }
    while (result == EINTR);
    if (result) throw std::runtime_error("clock_nanosleep");
}

static void write_all(int fd, const void *data, size_t length) {
    const auto *bytes = static_cast<const char *>(data);
    while (length) {
        ssize_t count = write(fd, bytes, length);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) throw std::runtime_error("uinput write failed");
        bytes += count;
        length -= size_t(count);
    }
}

class Touchscreen {
    int fd = -1;
    bool created = false;
public:
    Touchscreen(int width, int height) {
        fd = open("/dev/uinput", O_WRONLY | O_CLOEXEC);
        if (fd < 0) throw std::runtime_error("cannot open /dev/uinput");
        try {
            set(UI_SET_EVBIT, EV_SYN);
            set(UI_SET_EVBIT, EV_KEY);
            set(UI_SET_EVBIT, EV_ABS);
            set(UI_SET_KEYBIT, BTN_TOUCH);
            set(UI_SET_KEYBIT, BTN_TOOL_FINGER);
            set(UI_SET_PROPBIT, INPUT_PROP_DIRECT);
            const int axes[] = {ABS_X, ABS_Y, ABS_MT_SLOT, ABS_MT_TRACKING_ID,
                                ABS_MT_POSITION_X, ABS_MT_POSITION_Y,
                                ABS_MT_TOUCH_MAJOR, ABS_MT_PRESSURE};
            for (int axis : axes) set(UI_SET_ABSBIT, axis);
            uinput_user_dev device{};
            std::snprintf(device.name, sizeof(device.name), "lmi-perf-touch");
            device.id.bustype = BUS_VIRTUAL;
            device.id.vendor = 0xffff;
            device.id.product = 1;
            device.id.version = 1;
            device.absmax[ABS_X] = device.absmax[ABS_MT_POSITION_X] = width - 1;
            device.absmax[ABS_Y] = device.absmax[ABS_MT_POSITION_Y] = height - 1;
            // Android EventHub ignores an absolute axis when min equals max.
            device.absmax[ABS_MT_SLOT] = 9;
            device.absmax[ABS_MT_TRACKING_ID] = 65535;
            device.absmax[ABS_MT_TOUCH_MAJOR] = device.absmax[ABS_MT_PRESSURE] = 255;
            write_all(fd, &device, sizeof(device));
            if (ioctl(fd, UI_DEV_CREATE)) throw std::runtime_error("UI_DEV_CREATE failed");
            created = true;
        } catch (...) {
            close(fd);
            fd = -1;
            throw;
        }
    }
    ~Touchscreen() {
        if (created) ioctl(fd, UI_DEV_DESTROY);
        if (fd >= 0) close(fd);
    }
    Touchscreen(const Touchscreen &) = delete;
    Touchscreen &operator=(const Touchscreen &) = delete;
    void set(unsigned long command, int value) {
        if (ioctl(fd, command, value)) throw std::runtime_error("uinput capability setup failed");
    }
    void event(uint16_t type, uint16_t code, int32_t value) {
        input_event item{};
        item.type = type;
        item.code = code;
        item.value = value;
        write_all(fd, &item, sizeof(item));
    }
    void point(int x, int y) {
        event(EV_ABS, ABS_MT_POSITION_X, x);
        event(EV_ABS, ABS_MT_POSITION_Y, y);
        event(EV_ABS, ABS_X, x);
        event(EV_ABS, ABS_Y, y);
    }
    void sync() { event(EV_SYN, SYN_REPORT, 0); }
    void swipe(int x, int from, int to, int id) {
        event(EV_ABS, ABS_MT_SLOT, 0);
        event(EV_ABS, ABS_MT_TRACKING_ID, id);
        event(EV_KEY, BTN_TOUCH, 1);
        event(EV_KEY, BTN_TOOL_FINGER, 1);
        point(x, from);
        event(EV_ABS, ABS_MT_TOUCH_MAJOR, 12);
        event(EV_ABS, ABS_MT_PRESSURE, 50);
        sync();
        uint64_t begin = now_ns();
        for (int step = 1; step <= 32; ++step) {
            sleep_until(begin + uint64_t(step) * 8000000ULL);
            point(x, from + (to - from) * step / 32);
            sync();
        }
        event(EV_ABS, ABS_MT_TRACKING_ID, -1);
        event(EV_ABS, ABS_MT_PRESSURE, 0);
        event(EV_KEY, BTN_TOUCH, 0);
        event(EV_KEY, BTN_TOOL_FINGER, 0);
        sync();
    }
};

static int number(const char *text, int minimum, int maximum) {
    char *end = nullptr;
    errno = 0;
    long value = std::strtol(text, &end, 10);
    if (errno || !*text || *end || value < minimum || value > maximum)
        throw std::runtime_error("argument outside permitted range");
    return int(value);
}

int main(int argc, char **argv) {
    if (argc != 4 || !std::strcmp(argv[1], "--help")) {
        std::fprintf(stderr, "Usage: lmi_touch WIDTH HEIGHT SWIPES\n"
                     "Run as Root only while Settings is in the foreground and unlocked.\n"
                     "Virtual input covers generic input handlers, not the physical touch IRQ.\n");
        return argc == 2 && !std::strcmp(argv[1], "--help") ? 0 : 2;
    }
    try {
        int width = number(argv[1], 320, 4096);
        int height = number(argv[2], 640, 8192);
        int count = number(argv[3], 1, 60);
        if (getuid()) throw std::runtime_error("Root is required");
        Touchscreen touchscreen(width, height);
        // Let Android discover this temporary device before producing gestures.
        sleep_until(now_ns() + 1000000000ULL);
        uint64_t begin = now_ns();
        for (int index = 0; index < count; index++) {
            int low = height * 3 / 4, high = height / 3;
            touchscreen.swipe(width / 2, index % 2 ? high : low,
                              index % 2 ? low : high, index + 1);
            sleep_until(now_ns() + 450000000ULL);
        }
        uint64_t end = now_ns();
        std::printf("{\"mode\":\"uinput\",\"swipes_sent\":%d,\"width\":%d,\"height\":%d,"
                    "\"begin_monotonic_ns\":%llu,\"end_monotonic_ns\":%llu,"
                    "\"physical_irq_tested\":false,\"visible_gestures_verified\":false}\n",
                    count, width, height, static_cast<unsigned long long>(begin),
                    static_cast<unsigned long long>(end));
    } catch (const std::exception &error) {
        std::fprintf(stderr, "%s\n", error.what());
        return 1;
    }
    return 0;
}
