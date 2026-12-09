# x1s Boot logs

The graphical **Boot logs** item (index 7) and the text-menu fallback
both start `x1sbootlog`. It displays the current U-Boot instance's console
recording, starting on the newest retained page. Volume Up/Down page back
and forward; Power returns to the menu. Holdover key presses are ignored
until released. Ctrl-C is also an exit when a console supports it.

The source is the existing bootloader console recorder enabled by the x1s
defconfig. The viewer copies only the recorder's read cursor, not its
contents or ownership, and sanitizes up to 0x6000 recorded bytes. It keeps
the latest 192 display lines from that bounded capture. If the recorder
filled up, newer output can be missing. Painting directly through the
video console does not add output to the record or consume it. The normal
heat-guard scheduler still runs.

**Prior iOS boot logs are unavailable in this menu.** The bootloader
record starts fresh with this U-Boot instance. The Jesvi loader's saved
log is a different facility: the live loader's `oem lastlog` stages the
previously saved record (if a save succeeded) for the existing host
`get_staged` workflow. That command is not U-Boot's fastboot service.
A successful stage does not validate that a prior iOS log was saved. Board
and loader builds can differ in whether and where they retain a log; the
menu does not probe a guessed storage slot or panic-memory address. It
does not export, upload, clear, or retain anything on storage, and it
does not change the Samsung TWRP path.

## Validation

In a host harness, the actual command entry point used the pinned U-Boot
v2026.07 membuf implementation and stubbed display/buttons. It exercised
tail ordering and paging, wrapped capture, overflow and empty states,
control-byte filtering, non-consuming reads, Power exit, and video
failure. No on-phone build, flash, or device validation was performed.

On a compatible test image, select **Boot logs**, check the source label
and previous-boot notice, page with Volume Up/Down and press Power to
return. Check that the menu's original selections still occupy 0–6 and
that the existing Samsung recovery path is unchanged.
