/* Read existing credentials only; never approve/store or reject/erase them. */
#include <mach-o/dyld.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc != 2 || strcmp(argv[1], "get") != 0) return 0;
    char path[PATH_MAX];
    uint32_t size = sizeof(path);
    if (_NSGetExecutablePath(path, &size) != 0) return 1;
    char *slash = strrchr(path, '/');
    if (!slash) return 1;
    *slash = '\0';
    char helper[PATH_MAX];
    int count = snprintf(helper, sizeof(helper), "%s/git-credential-osxkeychain", path);
    if (count < 0 || count >= (int)sizeof(helper)) return 1;
    char *const args[] = {helper, "get", NULL};
    execv(helper, args);
    return 1;
}
