// single_c_file.c - Linux C single file clone demo
#include <linux/slab.h>
#include <linux/types.h>

// Original memory allocation function
void *alloc_buffer(size_t size, gfp_t flags)
{
    void *ptr;
    if (!size)
        return NULL;
    ptr = kmalloc(size, flags);
    if (!ptr)
        return NULL;
    memset(ptr, 0, size);
    return ptr;
}

// 1. Type-1 Clone (Exact copy with comments)
void *alloc_buffer_copy(size_t size, gfp_t flags)
{
    void *ptr;
    if (!size)
        return NULL;
    ptr = kmalloc(size, flags);
    if (!ptr)
        return NULL;
    memset(ptr, 0, size);
    return ptr;
}

// 2. Type-2 Clone (Identical structure, renamed parameters sz, fl, p)
void *allocate_mem(size_t sz, gfp_t fl)
{
    void *p;
    if (!sz)
        return NULL;
    p = kmalloc(sz, fl);
    if (!p)
        return NULL;
    memset(p, 0, sz);
    return p;
}

// 3. Type-4 Clone (Semantic clone: kzalloc replaces kmalloc + memset)
void *get_zeroed_memory(size_t size, gfp_t flags)
{
    void *buf;
    if (size == 0)
        return NULL;
    buf = kzalloc(size, flags);
    return buf;
}
