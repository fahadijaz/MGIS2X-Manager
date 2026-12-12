MGIS2X Manager - portable build
================================

Nothing to install: no Python, no .NET, no installer.

1. Unzip the whole folder somewhere you can write to (not inside OneDrive).
2. Start MGIS2X-Manager.exe.
   Windows may show "Windows protected your PC" because the program is not
   signed: choose "More info", then "Run anyway".
3. On first start, choose the folder with the MiniGIS DLLs (Modell.dll and the
   files next to it). Or put them in a folder named _dll next to the program
   and they are found by themselves. The DLLs are not part of this download.

Command line: mgis2x-cli.exe (same commands as "mgis2x-manager" in the README),
for example:
    mgis2x-cli.exe doctor
    mgis2x-cli.exe layers --project D:\projects\season.mgis2x

To update: download the new zip and replace the folder. Your settings live in
%APPDATA%\MGIS2X-Manager and are kept.
