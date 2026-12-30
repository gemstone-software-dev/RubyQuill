# Assemble a RubyQuill project backup into a single readable HTML file.
# Windows PowerShell 5.1+ / PowerShell 7+. No RubyQuill install required.
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [Alias("o")]
    [string] $OutputPath,

    [string] $ProjectRoot
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ConfigName = "rq.project_config.json"

function Find-ProjectRoot {
    param([string] $Start)
    $candidates = New-Object System.Collections.Generic.List[string]
    if ($Start) { [void]$candidates.Add((Resolve-Path -LiteralPath $Start).Path) }
    [void]$candidates.Add($PSScriptRoot)
    [void]$candidates.Add((Get-Location).Path)

    $seen = @{}
    foreach ($base in $candidates) {
        if (-not $base -or $seen.ContainsKey($base)) { continue }
        $seen[$base] = $true
        $probe = Join-Path $base $ConfigName
        if (Test-Path -LiteralPath $probe) { return $base }

        $parent = Split-Path -Parent $base
        while ($parent -and -not $seen.ContainsKey($parent)) {
            $seen[$parent] = $true
            $probe = Join-Path $parent $ConfigName
            if (Test-Path -LiteralPath $probe) { return $parent }
            $next = Split-Path -Parent $parent
            if ($next -eq $parent) { break }
            $parent = $next
        }
    }
    throw "Could not find $ConfigName near the script or current directory"
}

function Read-JsonFile {
    param([string] $Path)
    $raw = Get-Content -LiteralPath $Path -Raw -Encoding UTF8
    return ($raw | ConvertFrom-Json)
}

function Get-FolderJson {
    param([string] $DirPath)
    $path = Join-Path $DirPath "_folder.json"
    if (-not (Test-Path -LiteralPath $path)) { return $null }
    return Read-JsonFile -Path $path
}

function Escape-Html {
    param([string] $Text)
    if ($null -eq $Text) { return "" }
    return [System.Net.WebUtility]::HtmlEncode($Text)
}

function Get-SceneBody {
    param([string] $HtmlPath)
    $raw = Get-Content -LiteralPath $HtmlPath -Raw -Encoding UTF8
    return [regex]::Replace(
        $raw,
        '(?is)^\s*<!--\s*rq:scene\b[^>]*-->\s*\r?\n?',
        "",
        1
    ).Trim()
}

function Get-SceneTitle {
    param(
        [string] $DirPath,
        [string] $SceneId
    )
    $metaPath = Join-Path $DirPath "$SceneId.json"
    if (Test-Path -LiteralPath $metaPath) {
        $meta = Read-JsonFile -Path $metaPath
        if ($meta.title -and [string]$meta.title.Trim()) {
            return [string]$meta.title.Trim()
        }
    }
    $htmlPath = Join-Path $DirPath "$SceneId.html"
    if (Test-Path -LiteralPath $htmlPath) {
        $first = (Get-Content -LiteralPath $htmlPath -TotalCount 1 -Encoding UTF8)
        $m = [regex]::Match($first, 'title="([^"]*)"')
        if ($m.Success -and $m.Groups[1].Value.Trim()) {
            return $m.Groups[1].Value.Trim()
        }
    }
    return $SceneId
}

function Append-Hr {
    param(
        [System.Collections.Generic.List[string]] $Parts,
        [string] $ClassName,
        [bool] $First
    )
    if (-not $First) {
        [void]$Parts.Add("<hr class=`"$ClassName`">")
    }
    return $false
}

function Append-Matter {
    param(
        [System.Collections.Generic.List[string]] $Parts,
        [string] $Root,
        [string] $MatterKind,
        [bool] $FirstTop
    )
    $matterDir = Join-Path (Join-Path $Root $MatterKind) "default"
    $folder = Get-FolderJson -DirPath $matterDir
    if ($null -eq $folder) { return $FirstTop }
    $order = @($folder.order)
    if ($order.Count -eq 0) { return $FirstTop }

    $FirstTop = Append-Hr -Parts $Parts -ClassName "section-break" -First $FirstTop
    $title = if ($folder.title) { [string]$folder.title } else {
        ($MatterKind -replace "_", " ")
    }
    [void]$Parts.Add("<h1>$(Escape-Html $title)</h1>")

    $firstScene = $true
    foreach ($sceneId in $order) {
        $sid = [string]$sceneId
        $htmlPath = Join-Path $matterDir "$sid.html"
        if (-not (Test-Path -LiteralPath $htmlPath)) {
            Write-Warning "missing scene $htmlPath"
            continue
        }
        $firstScene = Append-Hr -Parts $Parts -ClassName "scene-break" -First $firstScene
        $sceneTitle = Get-SceneTitle -DirPath $matterDir -SceneId $sid
        [void]$Parts.Add("<h2>$(Escape-Html $sceneTitle)</h2>")
        $body = Get-SceneBody -HtmlPath $htmlPath
        if ($body) { [void]$Parts.Add($body) }
    }
    return $FirstTop
}

function Append-Manuscript {
    param(
        [System.Collections.Generic.List[string]] $Parts,
        [string] $Root,
        [bool] $FirstTop
    )
    $manuscript = Join-Path $Root "manuscript"
    $msFolder = Get-FolderJson -DirPath $manuscript
    if ($null -eq $msFolder) { return $FirstTop }
    $sectionIds = @($msFolder.order)

    foreach ($sectionId in $sectionIds) {
        $sectionDir = Join-Path $manuscript ([string]$sectionId)
        $sectionFolder = Get-FolderJson -DirPath $sectionDir
        if ($null -eq $sectionFolder) {
            Write-Warning "missing section $sectionDir"
            continue
        }

        $FirstTop = Append-Hr -Parts $Parts -ClassName "section-break" -First $FirstTop
        $sectionTitle = if ($sectionFolder.title) {
            [string]$sectionFolder.title
        } else {
            [string]$sectionId
        }
        [void]$Parts.Add("<h1>$(Escape-Html $sectionTitle)</h1>")

        $chapterIds = @($sectionFolder.order)
        $firstChapter = $true
        foreach ($chapterId in $chapterIds) {
            $chapterDir = Join-Path $sectionDir ([string]$chapterId)
            $chapterFolder = Get-FolderJson -DirPath $chapterDir
            if ($null -eq $chapterFolder) {
                Write-Warning "missing chapter $chapterDir"
                continue
            }

            $firstChapter = Append-Hr -Parts $Parts -ClassName "chapter-break" -First $firstChapter
            $chapterTitle = if ($chapterFolder.title) {
                [string]$chapterFolder.title
            } else {
                [string]$chapterId
            }
            [void]$Parts.Add("<h2>$(Escape-Html $chapterTitle)</h2>")

            $sceneIds = @($chapterFolder.order)
            $firstScene = $true
            foreach ($sceneId in $sceneIds) {
                $sid = [string]$sceneId
                $htmlPath = Join-Path $chapterDir "$sid.html"
                if (-not (Test-Path -LiteralPath $htmlPath)) {
                    Write-Warning "missing scene $htmlPath"
                    continue
                }
                $firstScene = Append-Hr -Parts $Parts -ClassName "scene-break" -First $firstScene
                $sceneTitle = Get-SceneTitle -DirPath $chapterDir -SceneId $sid
                [void]$Parts.Add("<h3>$(Escape-Html $sceneTitle)</h3>")
                $body = Get-SceneBody -HtmlPath $htmlPath
                if ($body) { [void]$Parts.Add($body) }
            }
        }
    }
    return $FirstTop
}

try {
    if ($ProjectRoot) {
        $root = (Resolve-Path -LiteralPath $ProjectRoot).Path
    } else {
        $root = Find-ProjectRoot
    }

    $configPath = Join-Path $root $ConfigName
    if (-not (Test-Path -LiteralPath $configPath)) {
        throw "Missing $ConfigName in $root"
    }

    $config = Read-JsonFile -Path $configPath
    $docTitle = if ($config.title) { [string]$config.title } else { "Manuscript" }

    $parts = New-Object System.Collections.Generic.List[string]
    $firstTop = $true
    $firstTop = Append-Matter -Parts $parts -Root $root -MatterKind "front_matter" -FirstTop $firstTop
    $firstTop = Append-Manuscript -Parts $parts -Root $root -FirstTop $firstTop
    [void](Append-Matter -Parts $parts -Root $root -MatterKind "back_matter" -FirstTop $firstTop)

    $body = [string]::Join("`n", $parts.ToArray())
    $htmlDoc = @"
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>$(Escape-Html $docTitle)</title>
</head>
<body>
$body
</body>
</html>
"@

    if ($OutputPath) {
        $out = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputPath)
    } else {
        $out = Join-Path $root "Manuscript.html"
    }

    $outDir = Split-Path -Parent $out
    if ($outDir -and -not (Test-Path -LiteralPath $outDir)) {
        New-Item -ItemType Directory -Path $outDir -Force | Out-Null
    }
    # UTF-8 without BOM for broad editor/browser compatibility
    $utf8 = New-Object System.Text.UTF8Encoding $false
    [System.IO.File]::WriteAllText($out, $htmlDoc.TrimStart() + "`n", $utf8)
    Write-Output $out
    exit 0
}
catch {
    Write-Error $_.Exception.Message
    exit 1
}
