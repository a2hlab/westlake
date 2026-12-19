// Linux host fixture. OH writes the trie and parameter nodes into a heap-backed workspace.
#include <stdlib.h>
#include <string.h>

#include "param_trie.h"

void *GetSharedMem(const char *name, MemHandle *handle, uint32_t size, int readOnly)
{
    (void)name;
    (void)handle;
    return readOnly ? NULL : calloc(1, size);
}

void ParamWorBaseLog(InitLogLevel level, uint32_t domain, const char *tag, const char *fmt, ...)
{
    (void)domain;
    (void)tag;
    if (level >= INIT_WARN) {
        va_list args;
        va_start(args, fmt);
        vfprintf(stderr, fmt, args);
        va_end(args);
        fputc('\n', stderr);
    }
}

int makeParamImage(char *dest, uint32_t size, const char *key, const char *value,
                   uint32_t *leaf, uint32_t *entry)
{
    // The trailing byte terminates the flexible workspace name.
    WorkSpace *ws = calloc(1, sizeof(*ws) + 1);
    if (!ws) return -1;

    int result = -1;
    if (InitWorkSpace(ws, 0, size) != 0) goto done;
    // Populate both sibling directions before inserting the parameter under test.
    if (!AddTrieNode(ws, "longer_than_persist", strlen("longer_than_persist")) ||
        !AddTrieNode(ws, "persist.a", strlen("persist.a"))) goto done;
    ParamTrieNode *node = AddTrieNode(ws, key, strlen(key));
    if (!node) goto done;
    *entry = AddParamNode(ws, PARAM_TYPE_STRING, key, strlen(key), value, strlen(value), LOAD_PARAM_PERSIST);
    if (!*entry) goto done;
    SaveIndex(&node->dataIndex, *entry);
    *leaf = (char *)node - ws->area->data;
    memcpy(dest, ws->area, size);
    result = 0;
done:
    free(ws->area);
    free(ws);
    return result;
}
