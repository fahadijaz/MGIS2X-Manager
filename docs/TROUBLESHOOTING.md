# Troubleshooting

## "CLR could not be loaded" or an unsupported-type error on load

- **Cause:** no .NET runtime 7+, or the CLR picked .NET 6.
- **Fix:** `winget install Microsoft.DotNet.Runtime.8`, restart the app. The app sets `DOTNET_ROLL_FORWARD=LatestMajor` so .NET 8 wins over 6.
- **Avoid:** keep .NET 8 installed on every machine that runs the app.

## "Failed DLLs: N" in the log

- **Cause:** some native or unrelated DLLs in the folder are not .NET assemblies.
- **Fix:** nothing, as long as the project then loads.

## Export fails or files are truncated

- **Cause:** the output folder is under OneDrive.
- **Fix:** use a local folder such as `C:\MGIS\exports`. The app warns when it detects OneDrive.

## `WARNING: Ignoring invalid distribution ~ythonnet`

- **Cause:** an interrupted pip install left `~*` folders in `site-packages`.
- **Fix:** delete every `~*` folder there (the package and its `.dist-info`), then retry the install. Do not uninstall pythonnet to fix this.

## Decimal attribute values are 100 times too large (area 825 instead of 8.25)

- **Cause:** the project was read through the MiniGIS DLLs on a PC whose regional settings use a decimal comma; the DLLs then misread decimals stored with a point.
- **Fix:** read with the built-in reader: add `--reader native` on the command line. `mgis2x-manager check-reader --project <file>` shows the affected columns.

## Portable build: "Windows protected your PC"

- **Cause:** the program is not code-signed.
- **Fix:** *More info* → *Run anyway*. If the zip was blocked, right-click it → Properties → Unblock before unzipping.

## Portable build or `run.bat`: "MiniGIS support is not available"

- **Cause:** the .NET runtime could not be loaded (portable: the `dotnet` folder next to the program is missing or incomplete; from source: no .NET 7+ installed).
- **Fix:** run `mgis2x-cli.exe doctor` (or `run.bat doctor`); it names the problem. Portable: unzip the whole folder again. From source: install .NET Runtime 8.

## `run.bat` stops at "Setup failed"

- **Cause:** packages could not be downloaded (no internet, or a proxy), or Python is older than 3.12.
- **Fix:** connect and start it again; it continues where it stopped. To start clean, delete the `.venv` folder.
