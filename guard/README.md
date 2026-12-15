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

## What it logs

- game exe path, command line, PID, loaded modules;
- FusionFix ASI / ini / cfg, UAL `dinput8.dll`, Xidi `version.dll`
  (size, version, SHA256);
- `update/data/Localization/Maps` presence, `*.xml` count, first 40 names;
- old `update/maps` leftovers;
- DLL load notifications for FusionFix / Xidi / UAL.

Unhandled exceptions produce a minidump and a short text summary.

## Build

```powershell
cmd /c build_sc5guard.bat
```

Win32 / MSVC, static runtime, links `dbghelp`, `bcrypt`, `version`.
Output: `SC5Guard.asi` (~153 KB).
