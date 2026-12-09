# x1s USB diagnostics

When **Save Diagnostics to Computer** is open, the menu enables a
physically selected read-only session on the same USB gadget. Plug the
phone into the computer and run:

```sh
fastboot oem console > x1s-boot.log 2>&1
```

This writes a file on the computer only. It exports a sanitized snapshot of
the **current U-Boot console**. Logs from a previous iOS boot are not available
here. If the recorder filled up, the output explicitly reports that later
lines may be missing. Repeating the command reads the same snapshot and does
not clear or move the original console record or input queue.

During this session the dispatcher permits parameterless `oem console` plus
the limited compatibility queries `getvar:version`, `getvar:product`,
`getvar:max-download-size` and `getvar:is-userspace` (an unknown variable
can still return the stock failure). Other commands, including console
input injection, downloads, execution, continue and reboot, are refused.
Use the physical Back action to return to the ordinary menu; the original
U-Boot Fastboot behavior resumes after leaving diagnostics. Nothing is
sent until the attached computer requests the snapshot.

The board adapter and dispatch hooks built with the pinned x1s U-Boot
configuration. A host harness ran the actual changed dispatch routines and
board adapter against U-Boot's membuf code: scoped rejection, repeat pulls,
overflow, original cursor preservation, cancellation and unchanged ordinary
dispatch passed. On-device USB export and recovery have not yet been tested.
