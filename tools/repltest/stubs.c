/* Empty command tables: only the server loop is under test here. */
#include "repl.h"
static const Command none[1];
const Command *mem_commands(int *c) { *c = 0; return none; }
const Command *scan_commands(int *c) { *c = 0; return none; }
const Command *gta_commands(int *c) { *c = 0; return none; }
