# FusionFix for Splinter Cell: Conviction

## Baseline

- Upstream: https://github.com/ThirteenAG/WidescreenFixesPack
- Release asset: `releases/download/scc/SplinterCellConviction.FusionFix.zip`
- Asset SHA256: `ebc392c5f5e1ade0d160dfcf0325c53cc528b8683e1c3c7df115f12e91015e3c`
- Internal ASI: 4,985,504 B, SHA256 `41291418…`, ProductVersion
  `04.10.2026.2255-dc0127d`
- Commit: `dc0127d8dab36cc7b9f5ee996f2560250106e36a`

`upstream-dc0127d/` is an unmodified source snapshot of that commit.
`modified-dc0127d/` is the same snapshot with the loose-subtitle patch applied.

## Modification: loose subtitles under Localization/Maps

`FileManager.ixx` now records the current level stem from its `.unr` request and
resolves `TempMap.xml` / `TempMap<lang>.xml` / `.locinfo` from:

```text
update/data/Localization/Maps/<map>/<exact file>
update/data/Localization/Maps/<map>.xml            (flat fallback)
```

It does not fall back to a global `TempMap*.xml`. Other loose-file overrides
are unchanged.

Patch: `patches/fusionfix_dc0127d_permap_tempmap.patch`.

## Build

Clone upstream at `dc0127d`, initialize submodules (`external/injector`,
`external/inireader`, `external/hooking`, `external/spdlog`,
`external/modutils`, `external/minidx9`, `external/filewatch`), apply the
patch, then:

```powershell
.\premake5.exe vs2026
& "D:\Software\Microsoft Visual Studio\MSBuild\Current\Bin\MSBuild.exe" `
    build\SplinterCellConviction.FusionFix.vcxproj `
    /t:Build /p:Configuration=Release /p:Platform=Win32 /m
```

Expected modified ASI: 1,361,408 B, SHA256
`aeffcd0ca31f5d54dbcec2729fe245241874b5f65ebda68b0073758bfabc4fc9`.

FusionFix is MIT-licensed; see `upstream-dc0127d/license`.
