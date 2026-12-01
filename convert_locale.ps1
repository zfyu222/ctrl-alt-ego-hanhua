param(
    [Parameter(Mandatory)] [ValidateSet('decode', 'encode')] [string] $Mode,
    [Parameter(Mandatory)] [string] $Source,
    [Parameter(Mandatory)] [string] $Destination
)

$ErrorActionPreference = 'Stop'
$sourceRoot = (Get-Item -LiteralPath $Source).FullName
$destinationRoot = [IO.Path]::GetFullPath($Destination)
if (Test-Path -LiteralPath $destinationRoot) {
    throw "The output directory already exists: $destinationRoot"
}
if ($destinationRoot.StartsWith($sourceRoot.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'The output must be outside the source directory.'
}
[void][IO.Directory]::CreateDirectory($destinationRoot)

$aes = [Security.Cryptography.Aes]::Create()
# Fixed format parameters used by the game's LocalizationEncoder, not credentials.
$aes.Key = [Text.Encoding]::UTF8.GetBytes('0AA9EEED-789F-40')
$iv = [Text.Encoding]::UTF8.GetBytes('ACDCDCAC-88A2-47')
$count = 0
try {
    foreach ($file in Get-ChildItem -LiteralPath $sourceRoot -File -Force -Recurse) {
        $relative = [IO.Path]::GetRelativePath($sourceRoot, $file.FullName)
        $target = Join-Path $destinationRoot $relative
        [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target))
        if ($file.Name -eq '.locale.info') {
            [IO.File]::Copy($file.FullName, $target)
        } elseif ($Mode -eq 'decode') {
            $clear = $aes.DecryptCbc([IO.File]::ReadAllBytes($file.FullName), $iv)
            $buffer = [IO.MemoryStream]::new($clear)
            $gzip = [IO.Compression.GZipStream]::new($buffer, [IO.Compression.CompressionMode]::Decompress)
            try {
                $output = [IO.File]::Create($target)
                try { $gzip.CopyTo($output) } finally { $output.Dispose() }
            } finally { $gzip.Dispose() }
        } else {
            $buffer = [IO.MemoryStream]::new()
            try {
                $gzip = [IO.Compression.GZipStream]::new($buffer, [IO.Compression.CompressionLevel]::Optimal, $true)
                try {
                    $gzip.Write([IO.File]::ReadAllBytes($file.FullName))
                } finally { $gzip.Dispose() }
                [IO.File]::WriteAllBytes($target, $aes.EncryptCbc($buffer.ToArray(), $iv))
            } finally { $buffer.Dispose() }
        }
        $count++
    }
    Write-Output "$Mode $count files at $destinationRoot"
} finally { $aes.Dispose() }
