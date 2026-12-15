# FusionFix SCC baseline (`dc0127d`)

Upstream: https://github.com/ThirteenAG/WidescreenFixesPack

Release asset: `releases/download/scc/SplinterCellConviction.FusionFix.zip`
SHA256: `ebc392c5f5e1ade0d160dfcf0325c53cc528b8683e1c3c7df115f12e91015e3c`

Commit: `dc0127d8dab36cc7b9f5ee996f2560250106e36a`
ProductVersion: `04.10.2026.2255-dc0127d`

This directory is a source snapshot for backup/reference:

- `source/SplinterCellConviction.FusionFix/` — upstream SCC project source
- `includes/` — shared headers used by the project
- `data/SplinterCellConviction.FusionFix/` — default files
- `premake5.lua`, `makefile.lua`, `premake5.bat`, `premake5.exe`
- `patch/fusionfix_dc0127d_permap_tempmap.patch` — local loose-subtitle patch

The upstream build also needs its git submodules (`external/injector`,
`external/inireader`, `external/hooking`, `external/spdlog`,
`external/modutils`, `external/minidx9`, `external/filewatch`). Clone the
upstream repository at the commit above, apply the patch, and build there;
see `script/README.md` in the project root.
