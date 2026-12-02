param(
    [Parameter(Mandatory)][string]$Core,
    [Parameter(Mandatory)][string]$Source,
    [Parameter(Mandatory)][ValidateSet('build', 'check')][string]$Mode,
    [Parameter(Mandatory)][string]$Assembly,
    [string]$Request
)
$ErrorActionPreference = 'Stop'
try {
    if ([Environment]::Version.Major -lt 10) { throw 'PowerShell on .NET 10 or newer is required.' }
    $engine = [Reflection.Assembly]::LoadFrom($Core)
    if ($Mode -eq 'build') {
        $references = @((Get-ChildItem -LiteralPath (Join-Path $PSHOME 'ref') -Filter '*.dll').FullName) + @($Core)
        Add-Type -LiteralPath $Source -ReferencedAssemblies $references -OutputAssembly $Assembly
        @{ schema_version=1; engine_version=$engine.GetName().Version.ToString(); host_runtime=[Environment]::Version.ToString() } | ConvertTo-Json -Compress
    } else {
        [void][Reflection.Assembly]::LoadFrom($Assembly)
        [KiraPatch.Validation.Runner]::Check($Request)
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.ToString())
    exit 2
}
