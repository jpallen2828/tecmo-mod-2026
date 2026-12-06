#!/usr/bin/env python3
"""Apply checked platform and graphics fixes to the pinned MesenCE source."""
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
if new not in s:
 if s.count(old)!=1: raise SystemExit('Unexpected Mesen controller source; refusing to patch')
 p.write_bytes(s.replace(old,new))

# ScreenTiles has ScreenPixelCount entries, indexed 0 through count - 1.
# Nearby conditions at the bottom edge can otherwise read one past the array.
p=Path(sys.argv[1])/'Core/NES/HdPacks/HdPackConditions.h'
s=p.read_bytes()
old=b'pixelIndex > NesConstants::ScreenPixelCount'
new=b'pixelIndex >= NesConstants::ScreenPixelCount'
if s.count(old)==2:
 p.write_bytes(s.replace(old,new))
elif old in s or s.count(new)!=2:
 raise SystemExit('Unexpected Mesen graphics source; refusing to patch')
