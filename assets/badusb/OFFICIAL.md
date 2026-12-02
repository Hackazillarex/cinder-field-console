# Official DuckyScript examples

These read-only examples are adapted from the official Hak5 payload library:

https://github.com/hak5/usbrubberducky-payloads

Included:

| Category | File | Original |
|---|---|---|
| Windows | `windows/win-monalisa.duck` | `general/Ascii/Win_HID_MonaLisa` |
| Windows | `windows/win-bsod-prank.duck` | `prank/windows_repair` |
| Windows | `windows/win-talking-duck.duck` | `prank/Talking_Duck` |
| Windows | `windows/win-rickroll-ascii.duck` | `prank/RickRoll_ASCII` |
| Windows | `windows/win-physical-rick-roll.duck` | `prank/Physical_Rick_Roll` |
| Windows | `windows/win-hotfix-warning.duck` | `general/Hotfix_Warning` |
| Linux | `linux/linux-kde-wallpaper.duck` | `prank/ChangeDesktopWallpaper_LinuxKDE` |
| macOS | `macos/mac-talk.duck` | `prank/MacTalk` |
| macOS | `macos/mac-open-gmail.duck` | `general/Open4Gmail` |
| macOS | `macos/mac-rickroll.duck` | `prank/macOS_rickroll` |

The originals target DuckyScript 3.0 / the USB Rubber Ducky. CINDER runs
legacy DuckyScript 1.0-style commands, so scripts that used variables,
functions or extensions were adapted. The remaining files are copied with
their original author and description comments.

Credential, exfiltration, persistence, backdoor and destructive payloads from
the upstream library are deliberately not included.
