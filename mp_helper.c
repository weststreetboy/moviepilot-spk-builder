/*
 * mp_helper - minimal privileged helper for the MoviePilot DSM 7 package.
 *
 * The SPK declares "run-as": "package" (DSM 7 refuses root packages), so the
 * control scripts run as the unprivileged package account. This helper is
 * installed with DSM-declared file capabilities:
 *
 *   cap_sys_admin  -> mount --bind / umount
 *   cap_sys_chroot -> chroot(2)
 *
 * It intentionally accepts only three fixed operations and never executes an
 * arbitrary shell command as root.
 */
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <unistd.h>

static int fail(const char *what)
{
    fprintf(stderr, "mp-helper: %s: %s\n", what, strerror(errno));
    return 1;
}

int main(int argc, char **argv)
{
    if (argc < 3) {
        fprintf(stderr,
                "usage: mp-helper {mount SRC DST | umount PATH | chroot ROOT EXEC [ARGS...]}\n");
        return 2;
    }

    if (strcmp(argv[1], "mount") == 0) {
        if (argc != 4)
            return 2;
        if (mount(argv[2], argv[3], NULL, MS_BIND, NULL) != 0)
            return fail("mount");
        return 0;
    }

    if (strcmp(argv[1], "umount") == 0) {
        if (argc != 3)
            return 2;
        if (umount(argv[2]) != 0)
            return fail("umount");
        return 0;
    }

    if (strcmp(argv[1], "chroot") == 0) {
        if (argc < 4)
            return 2;
        if (chroot(argv[2]) != 0)
            return fail("chroot");
        if (chdir("/") != 0)
            return fail("chdir");
        execv(argv[3], &argv[3]);
        return fail("execv");
    }

    fprintf(stderr, "mp-helper: unknown operation: %s\n", argv[1]);
    return 2;
}
