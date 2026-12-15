# CEP-02: legacy entry point retained, now a read-only verification wrapper.
# Configuration changes must be made explicitly by the repository owner.
[CmdletBinding()]
param(
    [string]$Repository = "VladPhil92/Golden-Trade-X",
    [string]$Branch = "main",
    [ValidateRange(0, 6)]
    [int]$RequiredApprovals,
    [string]$PythonExecutable = "python"
)

$ErrorActionPreference = "Stop"

if (-not $PSBoundParameters.ContainsKey("RequiredApprovals")) {
    throw "Select -RequiredApprovals explicitly; this comparison does not change settings."
}

$python = Get-Command $PythonExecutable -CommandType Application -ErrorAction Stop |
    Select-Object -First 1
$verifier = Join-Path $PSScriptRoot "../../scripts/cep02_verify_branch_protection.py"
if (-not (Test-Path -LiteralPath $verifier -PathType Leaf)) {
    throw "CEP-02 verifier not found; protection is unverified."
}

# No API mutation or implicit downgrade; retain the verifier's status and exit code.
Write-Host ("Verifying {0}:{1} (read-only) ..." -f $Repository, $Branch)
& $python.Source $verifier --repository $Repository --branch $Branch --approvals $RequiredApprovals
$verificationExit = $LASTEXITCODE
if ($null -eq $verificationExit) {
    throw "Verifier returned no exit status; protection is unverified."
}
exit $verificationExit
