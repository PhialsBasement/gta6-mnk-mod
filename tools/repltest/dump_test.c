/* Prints a 37-byte dump in the REPL's read format, for the client parser test. */
#include <stdio.h>
#include "repl.h"
int main(void) {
  unsigned char bytes[37];
  for (int i = 0; i < 37; i++) bytes[i] = (unsigned char)(i * 7 + 3);
  Resp r; resp_init(&r, 4096);
  rappend(&r, "dumping 37 bytes at 0x1009a37508:\n");
  rappend_dump(&r, 0x1009a37508ULL, bytes, 37);
  fwrite(r.buf, 1, r.len, stdout);
  resp_free(&r);
  return 0;
}
