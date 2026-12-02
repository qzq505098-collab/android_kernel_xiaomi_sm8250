// SPDX-License-Identifier: GPL-2.0-only
// Fixed-work Android CPU/memory and offscreen hardware-GLES measurements.
#define _GNU_SOURCE 1
#include <EGL/egl.h>
#include <GLES2/gl2.h>
#include <algorithm>
#include <cerrno>
#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <sched.h>
#include <string>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <vector>

static volatile uint64_t sink;
static uint64_t ns() {
    timespec t{};
    if (clock_gettime(CLOCK_MONOTONIC_RAW, &t)) std::abort();
    return uint64_t(t.tv_sec) * 1000000000ULL + t.tv_nsec;
}
static void sleep_us(uint64_t us) {
    timespec t{time_t(us / 1000000), long(us % 1000000 * 1000)};
    while (nanosleep(&t, &t) && errno == EINTR) {}
}
static std::string quote(const char *s) {
    std::string o = "\"";
    for (; *s; ++s) {
        if (*s == '\\' || *s == '"') o += '\\';
        if (static_cast<unsigned char>(*s) >= 32) o += *s;
    }
    return o + "\"";
}
static double percentile(std::vector<double> v, double p) {
    if (v.empty()) return 0;
    std::sort(v.begin(), v.end());
    return v[std::min(v.size() - 1, size_t((v.size() - 1) * p))];
}
static uint64_t work(uint64_t count, uint64_t x) {
    for (uint64_t i = 0; i < count; ++i) {
        x ^= x << 13; x ^= x >> 7; x ^= x << 17;
        x *= 0x2545f4914f6cdd1dULL;
    }
    sink = x;
    return x;
}
static void cpu(double seconds, int cpu_id) {
    const uint64_t start = ns(), stop = start + uint64_t(seconds * 1e9);
    uint64_t x = 17, count = 0;
    do { x = work(65536, x); count += 65536; } while (ns() < stop);
    const double elapsed = (ns() - start) / 1e9;
    std::printf("{\"mode\":\"cpu\",\"cpu\":%d,\"seconds\":%.6f,\"iterations\":%" PRIu64 ",\"million_iterations_s\":%.6f,\"checksum\":%" PRIu64 "}\n",
                cpu_id, elapsed, count, count / elapsed / 1e6, x);
}
static void burst(double seconds, uint64_t iterations, uint64_t period_us, int cpu_id) {
    const uint64_t start = ns(), stop = start + uint64_t(seconds * 1e9);
    uint64_t next = start, x = 17, late = 0;
    std::vector<double> duration, wake_delay;
    while (next < stop) {
        uint64_t now = ns();
        if (now < next) sleep_us((next - now) / 1000);
        const uint64_t begin = ns();
        x = work(iterations, x);
        const uint64_t end = ns();
        duration.push_back((end - begin) / 1000.0);
        wake_delay.push_back(begin > next ? (begin - next) / 1000.0 : 0);
        if (end > next + period_us * 1000) ++late;
        next += period_us * 1000;
    }
    std::printf("{\"mode\":\"burst\",\"cpu\":%d,\"iterations_per_job\":%" PRIu64 ",\"period_us\":%" PRIu64 ",\"samples\":%zu,\"work_p50_us\":%.3f,\"work_p95_us\":%.3f,\"work_p99_us\":%.3f,\"wake_p95_us\":%.3f,\"deadline_misses\":%" PRIu64 "}\n",
                cpu_id, iterations, period_us, duration.size(), percentile(duration, .5), percentile(duration, .95), percentile(duration, .99), percentile(wake_delay, .95), late);
}
static void memory(double seconds, size_t mib) {
    const size_t size = mib * 1024 * 1024;
    auto *p = static_cast<unsigned char *>(mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0));
    if (p == MAP_FAILED) { std::perror("mmap"); std::exit(2); }
    std::vector<double> faults;
    const uint64_t start = ns(), stop = start + uint64_t(seconds * 1e9);
    uint64_t checksum = 0;
    do {
        const uint64_t begin = ns();
        for (size_t j = 0; j < size; j += 4096) p[j] = static_cast<unsigned char>(j / 4096);
        for (size_t j = 0; j < size; j += 4096) checksum += p[j];
        faults.push_back((ns() - begin) / 1e6);
        if (madvise(p, size, MADV_DONTNEED)) { std::perror("madvise"); std::exit(2); }
    } while (ns() < stop);
    sink = checksum;
    std::printf("{\"mode\":\"memory\",\"mib\":%zu,\"samples\":%zu,\"fault_p50_ms\":%.3f,\"fault_p95_ms\":%.3f,\"fault_p99_ms\":%.3f,\"checksum\":%" PRIu64 "}\n",
                mib, faults.size(), percentile(faults, .5), percentile(faults, .95), percentile(faults, .99), checksum);
    munmap(p, size);
}
static GLuint shader(GLenum type, const char *src) {
    GLuint s = glCreateShader(type);
    glShaderSource(s, 1, &src, nullptr); glCompileShader(s);
    GLint ok = 0; glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok) { char log[1024]; glGetShaderInfoLog(s, sizeof(log), nullptr, log); std::fprintf(stderr, "%s\n", log); std::exit(2); }
    return s;
}
static void gpu(double seconds, uint64_t period_us) {
    EGLDisplay d = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    EGLint major, minor;
    if (!eglInitialize(d, &major, &minor)) { std::fprintf(stderr, "eglInitialize: 0x%x\n", eglGetError()); std::exit(2); }
    const EGLint attrs[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT, EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_NONE};
    EGLConfig cfg; EGLint n = 0;
    if (!eglChooseConfig(d, attrs, &cfg, 1, &n) || n != 1) std::exit(2);
    const EGLint surface_attrs[] = {EGL_WIDTH, 768, EGL_HEIGHT, 768, EGL_NONE};
    EGLSurface surface = eglCreatePbufferSurface(d, cfg, surface_attrs);
    const EGLint context_attrs[] = {EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE};
    EGLContext context = eglCreateContext(d, cfg, EGL_NO_CONTEXT, context_attrs);
    if (!eglMakeCurrent(d, surface, surface, context)) std::exit(2);
    const char *renderer = reinterpret_cast<const char *>(glGetString(GL_RENDERER));
    if (!renderer || !std::strstr(renderer, "Adreno")) { std::fprintf(stderr, "Expected hardware Adreno renderer\n"); std::exit(2); }
    const char *vs = "attribute vec2 pos;varying vec2 uv;void main(){uv=pos;gl_Position=vec4(pos,0.,1.);}";
    const char *fs = "precision highp float;varying vec2 uv;uniform float seed;void main(){vec3 x=vec3(uv,seed);for(int i=0;i<48;i++){x=fract(x*vec3(1.7123,1.9127,1.5121)+x.yzx*.3791+vec3(.31,.21,.13));}gl_FragColor=vec4(x,1.);}";
    GLuint v = shader(GL_VERTEX_SHADER, vs), f = shader(GL_FRAGMENT_SHADER, fs), program = glCreateProgram();
    glAttachShader(program, v); glAttachShader(program, f); glBindAttribLocation(program, 0, "pos"); glLinkProgram(program);
    GLint linked = 0; glGetProgramiv(program, GL_LINK_STATUS, &linked); if (!linked) std::exit(2);
    glUseProgram(program); glViewport(0, 0, 768, 768);
    const GLfloat quad[] = {-1,-1, 1,-1, -1,1, 1,1};
    glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, quad); glEnableVertexAttribArray(0);
    const GLint seed = glGetUniformLocation(program, "seed");
    for (int i = 0; i < 30; ++i) { glUniform1f(seed, i / 100.0f); glDrawArrays(GL_TRIANGLE_STRIP, 0, 4); glFinish(); }
    std::vector<double> frame;
    const uint64_t start = ns(), stop = start + uint64_t(seconds * 1e9);
    uint64_t next = start;
    do {
        uint64_t now = ns(); if (period_us && now < next) sleep_us((next - now) / 1000);
        const uint64_t begin = ns();
        glUniform1f(seed, (frame.size() % 1000) / 1000.0f); glDrawArrays(GL_TRIANGLE_STRIP, 0, 4); glFinish();
        if (glGetError() != GL_NO_ERROR) std::exit(2);
        frame.push_back((ns() - begin) / 1e6);
        next += period_us * 1000;
    } while (ns() < stop);
    const double elapsed = (ns() - start) / 1e9;
    std::printf("{\"mode\":\"gpu\",\"renderer\":%s,\"offscreen\":true,\"width\":768,\"height\":768,\"period_us\":%" PRIu64 ",\"frames\":%zu,\"seconds\":%.6f,\"render_p50_ms\":%.3f,\"render_p95_ms\":%.3f,\"render_p99_ms\":%.3f,\"frames_s\":%.3f}\n",
                quote(renderer).c_str(), period_us, frame.size(), elapsed, percentile(frame, .5), percentile(frame, .95), percentile(frame, .99), frame.size() / elapsed);
    glDeleteProgram(program); glDeleteShader(v); glDeleteShader(f);
    eglMakeCurrent(d, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
    eglDestroyContext(d, context); eglDestroySurface(d, surface); eglTerminate(d);
}
int main(int argc, char **argv) {
    std::string mode = argc > 1 ? argv[1] : "cpu";
    double seconds = argc > 2 ? std::atof(argv[2]) : 5;
    int cpu_id = argc > 3 ? std::atoi(argv[3]) : -1;
    uint64_t iterations = argc > 4 ? std::strtoull(argv[4], nullptr, 10) : 100000;
    uint64_t period_us = argc > 5 ? std::strtoull(argv[5], nullptr, 10) : 16667;
    if (seconds < .1 || seconds > 60 || cpu_id < -1 || cpu_id > 7 || !iterations || iterations > 10000000 || period_us > 1000000) return 2;
    if (cpu_id >= 0) { cpu_set_t set; CPU_ZERO(&set); CPU_SET(cpu_id, &set); if (sched_setaffinity(0, sizeof(set), &set)) { std::perror("sched_setaffinity"); return 2; } }
    if (mode == "cpu") cpu(seconds, cpu_id);
    else if (mode == "burst" && period_us) burst(seconds, iterations, period_us, cpu_id);
    else if (mode == "memory") memory(seconds, 64);
    else if (mode == "gpu") gpu(seconds, period_us);
    else return 2;
}
