/*
 * Harmless Windows test program for the TetraTrace malware worker.
 *
 * It never calls any of the API names below. They are only stored as text,
 * so YARA rules that look for process-injection API names will match. When
 * run, it prints a message and exits.
 */
#include <stdio.h>
#include <windows.h>

static const char *watched_api_names[] = {
    "VirtualAllocEx",
    "WriteProcessMemory",
    "CreateRemoteThread",
    "QueueUserAPC",
};

int main(void) {
    printf("TetraTrace YARA test binary - this program does nothing.\n");
    printf("It contains these API names as plain strings for detection testing:\n");
    for (unsigned i = 0; i < sizeof(watched_api_names) / sizeof(watched_api_names[0]); i++) {
        printf("  %s\n", watched_api_names[i]);
    }
    printf("Tick count: %lu\n", (unsigned long)GetTickCount());
    return 0;
}
