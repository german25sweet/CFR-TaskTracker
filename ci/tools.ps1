function Invoke-CheckedProgram([string]$Program, [string[]]$Params) {
    & $Program @Params
    if ($LASTEXITCODE -ne 0) { throw "Exit $LASTEXITCODE from $Program" }
}

function Get-VerifiedArchive([string]$Path, [string]$Sha256, [string[]]$Urls) {
    if (Test-Path -LiteralPath $Path) {
        if ((Get-FileHash -LiteralPath $Path).Hash -ne $Sha256) { throw "SHA256 mismatch for $Path" }
        return
    }
    foreach ($url in $Urls) {
        Write-Host "Downloading $url"
        curl.exe --fail --silent --show-error --location --retry 2 --connect-timeout 30 --max-time 300 --proto '=https' --proto-redir '=https' --output "$Path.part" $url
        if ($LASTEXITCODE -eq 0 -and (Get-FileHash -LiteralPath "$Path.part").Hash -eq $Sha256) {
            Move-Item -LiteralPath "$Path.part" -Destination $Path
            return
        }
    }
    throw "No download passed SHA256 verification for $Path"
}
