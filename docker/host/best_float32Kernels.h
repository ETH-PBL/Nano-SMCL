/* Host stand-in for the header that the Autotiler generates from model.c.
 * The offline mode reads detections from a file, so the network is never called.
 * Written for this replication, no code of the vendor's SDK. GPL-3.0, like this repository. */
#ifndef HOST_BEST_FLOAT32_KERNELS_H
#define HOST_BEST_FLOAT32_KERNELS_H
#include "at_api.h"
extern AT_L2_POINTER best_float32_L2_Memory_Dyn;
int best_float32CNN_Construct(void);
int best_float32CNN(unsigned char *in, signed char *out1, unsigned char *out2);
#endif
