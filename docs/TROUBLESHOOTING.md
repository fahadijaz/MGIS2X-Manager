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
