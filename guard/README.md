# SC5Guard

Single-file ASI plugin for Splinter Cell: Conviction. No ini/cfg required.
Deploy next to `SplinterCellConviction.FusionFix.asi`:

```text
<game>\src\system\scripts\SC5Guard.asi
```

Output:

```text
<game>\src\system\dump\SC5Guard.log
<game>\src\system\dump\SC5Guard_crash_<time>_<pid>.dmp
<game>\src\system\dump\SC5Guard_crash_<time>_<pid>.txt
```

Logs: game exe/command line/PID/modules; FusionFix ASI/ini/cfg, UAL
`dinput8.dll`, Xidi `version.dll` (size/version/SHA256);
`update/data/Localization/Maps` state and `*.xml` count; DLL load events.
Unhandled exceptions produce a minidump and text summary.

## Build

```powershell
cmd /c build_sc5guard.bat
```

Win32 / MSVC, static runtime, links `dbghelp`, `bcrypt`, `version`.
Output: `SC5Guard.asi` (~153 KB).
