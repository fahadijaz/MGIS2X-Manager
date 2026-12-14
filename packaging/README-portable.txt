MGIS2X Manager - portable build
================================

Nothing to install: no Python, no .NET, no installer.

1. Unzip the whole folder somewhere you can write to (not inside OneDrive).
2. Start MGIS2X-Manager.exe.
   Windows may show "Windows protected your PC" because the program is not
   signed: choose "More info", then "Run anyway".
3. Open a .mgis2x project. Nothing else is needed: the program reads projects
   itself. (Reading through the MiniGIS DLLs is an option under Settings; the
   DLLs are not part of this download.)

Command line: mgis2x-cli.exe (same commands as "mgis2x-manager" in the README),
for example:
    mgis2x-cli.exe doctor
    mgis2x-cli.exe layers --project D:\projects\season.mgis2x

To update: download the new zip and replace the folder. Your settings live in
%APPDATA%\MGIS2X-Manager and are kept.
