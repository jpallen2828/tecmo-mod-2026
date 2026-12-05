#!/usr/bin/env python3
"""Apply the Monterey GameController initialization fix to the pinned source."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/'MacOS/MacOSKeyManager.mm'
s=p.read_bytes()
old=b'\tif(@available(macOS 11.3, *)) {\r\n\t\tGCController.shouldMonitorBackgroundEvents = YES;\r\n\t}'
new=b'''\t// GameController's HID monitor asserts that this runs on the main queue.\r
\t// OnOpened initializes the emulator on a worker; preserve background input\r
\t// while synchronizing the framework call with the AppKit main queue.\r
\tvoid (^enableBackgroundInput)(void) = ^{\r
\t\tif(@available(macOS 11.3, *)) {\r
\t\t\tGCController.shouldMonitorBackgroundEvents = YES;\r
\t\t}\r
\t};\r
\tif([NSThread isMainThread]) {\r
\t\tenableBackgroundInput();\r
\t} else {\r
\t\tdispatch_sync(dispatch_get_main_queue(), enableBackgroundInput);\r
\t}'''
if new in s: sys.exit(0)
if s.count(old)!=1: raise SystemExit('Unexpected Mesen source; refusing to patch')
p.write_bytes(s.replace(old,new))
