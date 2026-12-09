/* SPDX-License-Identifier: GPL-2.0+ */
#ifndef X1S_DIAG_H
#define X1S_DIAG_H

#include <linux/types.h>

/* The menu scopes these to its physically selected diagnostics page. */
void x1s_diag_begin(void);
void x1s_diag_end(void);

/* x1s overrides of the Fastboot board hooks in x1s.patch. */
bool fastboot_board_diag_active(void);
int fastboot_board_diag_open(void);
int fastboot_board_diag_readline(char *str, int maxlen);

#endif
