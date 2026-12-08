// Windows-only read-only counters. No process changes or broker access.
using System;
using System.ComponentModel;
using System.Runtime.InteropServices;

namespace GtxBenchmark {
    public static class NativeResourceReader {
        [StructLayout(LayoutKind.Sequential)]
        private struct MemoryCountersEx2 {
            public uint cb, PageFaultCount;
            public UIntPtr PeakWorkingSetSize, WorkingSetSize, QuotaPeakPagedPoolUsage,
                QuotaPagedPoolUsage, QuotaPeakNonPagedPoolUsage, QuotaNonPagedPoolUsage,
                PagefileUsage, PeakPagefileUsage, PrivateUsage, PrivateWorkingSetSize;
            public ulong SharedCommitUsage;
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        private struct ProcessEntry {
            public uint dwSize, cntUsage, th32ProcessID;
            public UIntPtr th32DefaultHeapID;
            public uint th32ModuleID, cntThreads, th32ParentProcessID;
            public int pcPriClassBase;
            public uint dwFlags;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)]
            public string szExeFile;
        }

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern IntPtr OpenProcess(uint access, bool inherit, int pid);
        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool CloseHandle(IntPtr handle);
        [DllImport("psapi.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool GetProcessMemoryInfo(IntPtr process, ref MemoryCountersEx2 counters, uint size);
        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern IntPtr CreateToolhelp32Snapshot(uint flags, uint pid);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "Process32FirstW", ExactSpelling = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool Process32First(IntPtr snapshot, ref ProcessEntry entry);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true, EntryPoint = "Process32NextW", ExactSpelling = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool Process32Next(IntPtr snapshot, ref ProcessEntry entry);

        public sealed class MemoryReading {
            public double PrivateWorkingSetMb { get; internal set; }
            public double WorkingSetMb { get; internal set; }
            public double PrivateCommitMb { get; internal set; }
        }

        public static MemoryReading ReadMemory(int pid) {
            // PROCESS_QUERY_LIMITED_INFORMATION, read-only.
            IntPtr handle = OpenProcess(0x1000, false, pid);
            if (handle == IntPtr.Zero) throw new Win32Exception(Marshal.GetLastWin32Error());
            try {
                MemoryCountersEx2 m = new MemoryCountersEx2();
                m.cb = (uint)Marshal.SizeOf(typeof(MemoryCountersEx2));
                if (!GetProcessMemoryInfo(handle, ref m, m.cb))
                    throw new Win32Exception(Marshal.GetLastWin32Error(), "EX2 memory counters unavailable");
                ulong resident = m.PrivateWorkingSetSize.ToUInt64();
                ulong total = m.WorkingSetSize.ToUInt64();
                ulong commit = m.PrivateUsage.ToUInt64();
                if (resident == 0 || resident > total || commit == 0)
                    throw new InvalidOperationException("Invalid or unsupported EX2 memory counters");
                return new MemoryReading {
                    PrivateWorkingSetMb = resident / 1000000.0,
                    WorkingSetMb = total / 1000000.0,
                    PrivateCommitMb = commit / 1000000.0
                };
            } finally { CloseHandle(handle); }
        }

        public static bool HasChildren(int pid) {
            IntPtr snapshot = CreateToolhelp32Snapshot(0x00000002, 0);
            if (snapshot == new IntPtr(-1)) throw new Win32Exception(Marshal.GetLastWin32Error());
            try {
                ProcessEntry e = new ProcessEntry();
                e.dwSize = (uint)Marshal.SizeOf(typeof(ProcessEntry));
                if (!Process32First(snapshot, ref e))
                    throw new Win32Exception(Marshal.GetLastWin32Error());
                do {
                    if (e.th32ParentProcessID == (uint)pid) return true;
                    e.dwSize = (uint)Marshal.SizeOf(typeof(ProcessEntry));
                } while (Process32Next(snapshot, ref e));
                int error = Marshal.GetLastWin32Error();
                if (error != 18) throw new Win32Exception(error);
                return false;
            } finally { CloseHandle(snapshot); }
        }
    }
}
