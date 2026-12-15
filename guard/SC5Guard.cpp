// SC5Guard.asi
//
// Single-file ASI: no ini/cfg required.
//   - <game>\src\system\dump\SC5Guard.log     : startup + module + file log
//   - <game>\src\system\dump\SC5Guard_crash_*.dmp   : minidump on unhandled exception
//   - <game>\src\system\dump\SC5Guard_crash_*.txt   : exception summary
//
// It does not patch game code. It installs an unhandled-exception filter,
// logs loaded modules (including FusionFix/UAL/Xidi), and records the state
// of update/data/Localization/Maps so loose-subtitle problems are visible.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <tlhelp32.h>
#include <bcrypt.h>
#include <dbghelp.h>
#include <cstdio>
#include <cstdarg>
#include <cstdint>
#include <cwctype>
#include <iterator>
#include <string>
#include <vector>

#pragma comment(lib, "bcrypt.lib")
#pragma comment(lib, "version.lib")

namespace
{
    HMODULE g_self = nullptr;
    std::wstring g_exeDir;
    std::wstring g_dumpDir;
    HANDLE g_log = INVALID_HANDLE_VALUE;
    SRWLOCK g_logLock = SRWLOCK_INIT;
    PVOID g_dllCookie = nullptr;
    LPTOP_LEVEL_EXCEPTION_FILTER g_oldFilter = nullptr;

    struct UniStr { USHORT Length, MaximumLength; PWSTR Buffer; };
    struct DllLoadData
    {
        ULONG flags;
        const UniStr* fullName;
        const UniStr* baseName;
        PVOID base;
        ULONG size;
    };
    using LdrDllNotification = void(__stdcall*)(ULONG, const DllLoadData*, PVOID);
    using LdrRegisterDllNotificationFn = LONG(__stdcall*)(ULONG, LdrDllNotification, PVOID, PVOID*);
    using MiniDumpWriteDumpFn = BOOL(WINAPI*)(HANDLE, DWORD, HANDLE, MINIDUMP_TYPE,
        const MINIDUMP_EXCEPTION_INFORMATION*, const MINIDUMP_USER_STREAM_INFORMATION*,
        const MINIDUMP_CALLBACK_INFORMATION*);

    HMODULE g_dbghelp = nullptr;
    MiniDumpWriteDumpFn g_writeDump = nullptr;

    std::string Narrow(const std::wstring& w)
    {
        if (w.empty()) return {};
        int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), nullptr, 0, nullptr, nullptr);
        std::string s(n, '\0');
        WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), s.empty() ? nullptr : &s[0], n, nullptr, nullptr);
        return s;
    }

    std::wstring ModulePath(HMODULE module)
    {
        wchar_t buf[MAX_PATH * 4];
        DWORD n = GetModuleFileNameW(module, buf, (DWORD)_countof(buf));
        return n ? std::wstring(buf, n) : std::wstring();
    }

    std::wstring ParentDir(std::wstring path)
    {
        auto p = path.find_last_of(L"\\/");
        if (p == std::wstring::npos) return path;
        return path.substr(0, p);
    }

    bool FileExists(const std::wstring& path)
    {
        DWORD a = GetFileAttributesW(path.c_str());
        return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
    }

    bool DirExists(const std::wstring& path)
    {
        DWORD a = GetFileAttributesW(path.c_str());
        return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY);
    }

    uint64_t FileSize(const std::wstring& path)
    {
        WIN32_FILE_ATTRIBUTE_DATA d{};
        if (!GetFileAttributesExW(path.c_str(), GetFileExInfoStandard, &d)) return 0;
        return ((uint64_t)d.nFileSizeHigh << 32) | d.nFileSizeLow;
    }

    std::string Timestamp()
    {
        SYSTEMTIME t{};
        GetLocalTime(&t);
        char buf[40];
        sprintf_s(buf, "%04u%02u%02u_%02u%02u%02u", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond);
        return buf;
    }

    void LogRaw(const char* line)
    {
        if (g_log == INVALID_HANDLE_VALUE || !line) return;
        AcquireSRWLockExclusive(&g_logLock);
        DWORD written = 0;
        WriteFile(g_log, line, (DWORD)strlen(line), &written, nullptr);
        WriteFile(g_log, "\r\n", 2, &written, nullptr);
        ReleaseSRWLockExclusive(&g_logLock);
    }

    void Log(const char* fmt, ...)
    {
        char body[2048];
        va_list ap;
        va_start(ap, fmt);
        vsnprintf(body, sizeof(body), fmt, ap);
        va_end(ap);

        SYSTEMTIME t{};
        GetLocalTime(&t);
        char line[2200];
        sprintf_s(line, "[%02u:%02u:%02u.%03u tid=%lu] %s",
            t.wHour, t.wMinute, t.wSecond, t.wMilliseconds, GetCurrentThreadId(), body);
        LogRaw(line);
    }

    std::string FileVersion(const std::wstring& path)
    {
        DWORD dummy = 0;
        DWORD size = GetFileVersionInfoSizeW(path.c_str(), &dummy);
        if (!size) return {};
        std::vector<BYTE> buf(size);
        if (!GetFileVersionInfoW(path.c_str(), 0, size, buf.data())) return {};
        VS_FIXEDFILEINFO* info = nullptr;
        UINT len = 0;
        if (!VerQueryValueW(buf.data(), L"\\", (void**)&info, &len) || !info) return {};
        char s[64];
        sprintf_s(s, "%u.%u.%u.%u",
            HIWORD(info->dwFileVersionMS), LOWORD(info->dwFileVersionMS),
            HIWORD(info->dwFileVersionLS), LOWORD(info->dwFileVersionLS));
        return s;
    }

    std::string Sha256(const std::wstring& path)
    {
        HANDLE f = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
            OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (f == INVALID_HANDLE_VALUE) return {};
        BCRYPT_ALG_HANDLE alg = nullptr;
        BCRYPT_HASH_HANDLE hash = nullptr;
        DWORD objLen = 0, cb = 0;
        std::vector<BYTE> obj, digest(32);
        std::string out;
        if (BCryptOpenAlgorithmProvider(&alg, BCRYPT_SHA256_ALGORITHM, nullptr, 0) == 0 &&
            BCryptGetProperty(alg, BCRYPT_OBJECT_LENGTH, (PUCHAR)&objLen, sizeof(objLen), &cb, 0) == 0)
        {
            obj.resize(objLen);
            if (BCryptCreateHash(alg, &hash, obj.data(), objLen, nullptr, 0, 0) == 0)
            {
                std::vector<BYTE> buf(1 << 20);
                DWORD read = 0;
                while (ReadFile(f, buf.data(), (DWORD)buf.size(), &read, nullptr) && read)
                    BCryptHashData(hash, buf.data(), read, 0);
                if (BCryptFinishHash(hash, digest.data(), (ULONG)digest.size(), 0) == 0)
                {
                    char hex[65] = {};
                    for (int i = 0; i < 32; ++i) sprintf_s(hex + i * 2, 3, "%02x", digest[i]);
                    out = hex;
                }
                BCryptDestroyHash(hash);
            }
        }
        if (alg) BCryptCloseAlgorithmProvider(alg, 0);
        CloseHandle(f);
        return out;
    }

    void LogFileInfo(const char* label, const std::wstring& path)
    {
        if (!FileExists(path))
        {
            Log("%s: MISSING %s", label, Narrow(path).c_str());
            return;
        }
        std::string sha = Sha256(path);
        Log("%s: size=%llu version=%s sha256=%s path=%s", label,
            (unsigned long long)FileSize(path), FileVersion(path).c_str(), sha.c_str(),
            Narrow(path).c_str());
    }

    void LogMaps()
    {
        std::wstring maps = g_exeDir + L"\\update\\data\\Localization\\Maps";
        std::wstring oldMaps = g_exeDir + L"\\update\\maps";
        Log("Localization/Maps: %s (%s)", DirExists(maps) ? "present" : "MISSING", Narrow(maps).c_str());
        Log("update/maps (old layout): %s", DirExists(oldMaps) ? "present" : "absent");
        if (!DirExists(maps)) return;

        WIN32_FIND_DATAW fd{};
        HANDLE h = FindFirstFileW((maps + L"\\*.xml").c_str(), &fd);
        int count = 0;
        if (h != INVALID_HANDLE_VALUE)
        {
            do
            {
                if (!(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY))
                {
                    if (count < 40)
                        Log("  subtitle: %s (%llu B)", Narrow(fd.cFileName).c_str(),
                            (unsigned long long)(((uint64_t)fd.nFileSizeHigh << 32) | fd.nFileSizeLow));
                    ++count;
                }
            } while (FindNextFileW(h, &fd));
            FindClose(h);
        }
        Log("  subtitle xml count: %d", count);
    }

    void LogModules()
    {
        HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, GetCurrentProcessId());
        if (snap == INVALID_HANDLE_VALUE)
        {
            Log("module snapshot failed: %lu", GetLastError());
            return;
        }
        MODULEENTRY32W me{};
        me.dwSize = sizeof(me);
        if (Module32FirstW(snap, &me))
        {
            do
            {
                Log("module: base=%p size=%lu %s", me.modBaseAddr, me.modBaseSize, Narrow(me.szExePath).c_str());
            } while (Module32NextW(snap, &me));
        }
        CloseHandle(snap);
    }

    void __stdcall DllNotify(ULONG reason, const DllLoadData* data, PVOID)
    {
        if (!data || !data->fullName || !data->fullName->Buffer) return;
        std::wstring path(data->fullName->Buffer, data->fullName->Length / sizeof(wchar_t));
        std::wstring lower = path;
        for (auto& c : lower) c = (wchar_t)towlower(c);
        if (lower.find(L"fusionfix") != std::wstring::npos ||
            lower.find(L"xidi") != std::wstring::npos ||
            lower.find(L"dinput8") != std::wstring::npos ||
            lower.find(L"version.dll") != std::wstring::npos)
        {
            Log("[dll] %s base=%p size=%lu", reason == 1 ? "load" : "unload",
                data->base, data->size);
            Log("[dll]   %s", Narrow(path).c_str());
        }
    }

    void WriteCrashText(const std::wstring& path, EXCEPTION_POINTERS* ep)
    {
        HANDLE f = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (f == INVALID_HANDLE_VALUE) return;
        char buf[2048];
        DWORD written = 0;
        const EXCEPTION_RECORD* er = ep ? ep->ExceptionRecord : nullptr;
        int n = sprintf_s(buf, "SC5Guard\r\npid=%lu tid=%lu\r\nexception=%08lX address=%p flags=%08lX\r\n",
            GetCurrentProcessId(), GetCurrentThreadId(),
            er ? er->ExceptionCode : 0, er ? er->ExceptionAddress : nullptr,
            er ? er->ExceptionFlags : 0);
        WriteFile(f, buf, (DWORD)n, &written, nullptr);
        if (er && er->NumberParameters)
        {
            n = sprintf_s(buf, "parameters:");
            WriteFile(f, buf, (DWORD)n, &written, nullptr);
            for (DWORD i = 0; i < er->NumberParameters && i < EXCEPTION_MAXIMUM_PARAMETERS; ++i)
            {
                n = sprintf_s(buf, " %p", (void*)er->ExceptionInformation[i]);
                WriteFile(f, buf, (DWORD)n, &written, nullptr);
            }
            WriteFile(f, "\r\n", 2, &written, nullptr);
        }
        CloseHandle(f);
    }

    LONG WINAPI CrashFilter(EXCEPTION_POINTERS* ep)
    {
        std::wstring stamp;
        {
            SYSTEMTIME t{};
            GetLocalTime(&t);
            wchar_t s[40];
            swprintf_s(s, L"%04u%02u%02u_%02u%02u%02u", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond);
            stamp = s;
        }
        std::wstring base = g_dumpDir + L"\\SC5Guard_crash_" + stamp + L"_" + std::to_wstring(GetCurrentProcessId());
        std::wstring dmp = base + L".dmp";
        std::wstring txt = base + L".txt";

        WriteCrashText(txt, ep);

        if (g_writeDump)
        {
            HANDLE f = CreateFileW(dmp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
            if (f != INVALID_HANDLE_VALUE)
            {
                MINIDUMP_EXCEPTION_INFORMATION info{};
                info.ThreadId = GetCurrentThreadId();
                info.ExceptionPointers = ep;
                info.ClientPointers = FALSE;
                MINIDUMP_TYPE type = (MINIDUMP_TYPE)(MiniDumpWithDataSegs | MiniDumpWithHandleData |
                    MiniDumpWithThreadInfo | MiniDumpWithUnloadedModules | MiniDumpWithProcessThreadData);
                g_writeDump(GetCurrentProcess(), GetCurrentProcessId(), f, type, &info, nullptr, nullptr);
                CloseHandle(f);
            }
        }
        // Avoid taking the normal log lock from a crashed thread.
        char line[512];
        sprintf_s(line, "CRASH: dump=%s text=%s\r\n", Narrow(dmp).c_str(), Narrow(txt).c_str());
        if (g_log != INVALID_HANDLE_VALUE)
        {
            DWORD written = 0;
            WriteFile(g_log, line, (DWORD)strlen(line), &written, nullptr);
        }
        return g_oldFilter ? g_oldFilter(ep) : EXCEPTION_EXECUTE_HANDLER;
    }

    void Init()
    {
        if (g_log != INVALID_HANDLE_VALUE) return;
        g_exeDir = ParentDir(ModulePath(nullptr));
        g_dumpDir = g_exeDir + L"\\dump";
        CreateDirectoryW(g_dumpDir.c_str(), nullptr);

        std::wstring logPath = g_dumpDir + L"\\SC5Guard.log";
        g_log = CreateFileW(logPath.c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr,
            CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);

        Log("SC5Guard started");
        Log("exe: %s", Narrow(ModulePath(nullptr)).c_str());
        Log("dump: %s", Narrow(g_dumpDir).c_str());
        Log("pid=%lu exe-dir=%s", GetCurrentProcessId(), Narrow(g_exeDir).c_str());

        Log("command-line: %s", Narrow(GetCommandLineW()).c_str());

        LogFileInfo("game", ModulePath(nullptr));
        std::wstring scripts = g_exeDir + L"\\scripts";
        LogFileInfo("fusionfix", scripts + L"\\SplinterCellConviction.FusionFix.asi");
        LogFileInfo("fusionfix-ini", scripts + L"\\SplinterCellConviction.FusionFix.ini");
        LogFileInfo("fusionfix-cfg", scripts + L"\\SplinterCellConviction.FusionFix.cfg");
        LogFileInfo("ual-dinput8", g_exeDir + L"\\dinput8.dll");
        LogFileInfo("xidi-version", g_exeDir + L"\\version.dll");
        LogFileInfo("xidi32", g_exeDir + L"\\Xidi.32.dll");
        LogMaps();
        LogModules();

        HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
        auto reg = ntdll ? (LdrRegisterDllNotificationFn)GetProcAddress(ntdll, "LdrRegisterDllNotification") : nullptr;
        if (reg) reg(0, DllNotify, nullptr, &g_dllCookie);
        else Log("LdrRegisterDllNotification unavailable");

        g_dbghelp = LoadLibraryW(L"dbghelp.dll");
        g_writeDump = g_dbghelp ? (MiniDumpWriteDumpFn)GetProcAddress(g_dbghelp, "MiniDumpWriteDump") : nullptr;
        Log("dbghelp: %s", g_writeDump ? "ready" : "unavailable (no minidump)");

        g_oldFilter = SetUnhandledExceptionFilter(CrashFilter);
        SetErrorMode(GetErrorMode() | SEM_NOGPFAULTERRORBOX);
        Log("SC5Guard ready");
    }
}

BOOL WINAPI DllMain(HINSTANCE inst, DWORD reason, LPVOID)
{
    if (reason == DLL_PROCESS_ATTACH)
    {
        g_self = inst;
        DisableThreadLibraryCalls(inst);
    }
    return TRUE;
}

extern "C" __declspec(dllexport) void InitializeASI()
{
    Init();
}
