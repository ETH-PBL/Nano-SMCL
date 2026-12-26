/* Host stand-in for the file helpers of gap_lib: plain stdio.
 * Written for this replication, no code of the vendor's SDK. GPL-3.0, like this repository. */
#ifndef HOST_FS_SWITCH_H
#define HOST_FS_SWITCH_H
#include <stdio.h>
typedef int switch_fs_t;
#define __FS_INIT(fs) ((void)((fs) = 0))
#define __FS_DEINIT(fs) ((void)(fs))
#define __OPEN_WRITE(fs, name) ((void *)host_open_write(name))
#define __WRITE(file, buf, size) ((int)fwrite((buf), 1, (size), (FILE *)(file)))
#define __CLOSE(file) ((void)fclose((FILE *)(file)))
FILE *host_open_write(const char *name);
#endif
