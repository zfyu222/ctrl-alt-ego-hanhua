# Developer-side Microsoft Delta Compression API driver for Unity containers.
param(
    [Parameter(Mandatory)][ValidateSet('create','apply')][string] $Action,
    [Parameter(Mandatory)][string] $Original,
    [Parameter(Mandatory)][string] $InputPath,
    [Parameter(Mandatory)][string] $OutputPath
)
$ErrorActionPreference = 'Stop'
if (-not ('CtrlAltEgoAssetDelta' -as [type])) {
Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;

public static class CtrlAltEgoAssetDelta {
    [StructLayout(LayoutKind.Sequential)]
    private struct Input {
        public IntPtr Data;
        public UIntPtr Size;
        public int Editable;
    }
    [StructLayout(LayoutKind.Sequential)]
    private struct Output {
        public IntPtr Data;
        public UIntPtr Size;
    }
    [DllImport("msdelta.dll", SetLastError = true)]
    private static extern bool CreateDeltaB(long fileTypes, long flags, long reset,
        Input original, Input edited, Input sourceOptions, Input targetOptions, Input globalOptions,
        IntPtr targetTime, uint hash, out Output delta);
    [DllImport("msdelta.dll", SetLastError = true)]
    private static extern bool ApplyDeltaB(long flags, Input original, Input delta, out Output target);
    [DllImport("msdelta.dll")]
    private static extern bool DeltaFree(IntPtr value);

    private static byte[] Transform(bool create, byte[] source, byte[] data) {
        var sourceHandle = GCHandle.Alloc(source, GCHandleType.Pinned);
        var dataHandle = GCHandle.Alloc(data, GCHandleType.Pinned);
        var result = new Output();
        try {
            var a = new Input { Data = sourceHandle.AddrOfPinnedObject(), Size = (UIntPtr)source.Length };
            var b = new Input { Data = dataHandle.AddrOfPinnedObject(), Size = (UIntPtr)data.Length };
            var none = new Input();
            bool success = create
                ? CreateDeltaB(1, 0, 0, a, b, none, none, none, IntPtr.Zero, 32, out result)
                : ApplyDeltaB(0, a, b, out result);
            if (!success) throw new Win32Exception(Marshal.GetLastWin32Error());
            var bytes = new byte[checked((int)result.Size.ToUInt64())];
            Marshal.Copy(result.Data, bytes, 0, bytes.Length);
            return bytes;
        } finally {
            if (result.Data != IntPtr.Zero) DeltaFree(result.Data);
            sourceHandle.Free();
            dataHandle.Free();
        }
    }

    public static void Write(bool create, string original, string input, string output) {
        const int chunkSize = 16 * 1024 * 1024;
        const int magic = 0x31444143;
        using (var stock = new BinaryReader(File.OpenRead(original)))
        using (var update = new BinaryReader(File.OpenRead(input)))
        using (var destination = new BinaryWriter(new FileStream(output, FileMode.CreateNew))) {
            if (create) {
                destination.Write(magic);
                while (update.BaseStream.Position < update.BaseStream.Length) {
                    var part = Transform(true, stock.ReadBytes(chunkSize), update.ReadBytes(chunkSize));
                    destination.Write(part.Length);
                    destination.Write(part);
                }
            } else {
                if (update.ReadInt32() != magic) throw new InvalidDataException("Invalid asset delta format.");
                while (update.BaseStream.Position < update.BaseStream.Length) {
                    int size = update.ReadInt32();
                    if (size <= 0 || size > update.BaseStream.Length - update.BaseStream.Position)
                        throw new InvalidDataException("Invalid asset delta block.");
                    destination.Write(Transform(false, stock.ReadBytes(chunkSize), update.ReadBytes(size)));
                }
            }
        }
    }
}
'@
}
[CtrlAltEgoAssetDelta]::Write($Action -eq 'create',
    $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Original),
    $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($InputPath),
    $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputPath))
