#Requires -Version 7.0

[CmdletBinding(DefaultParameterSetName = 'Tag')]
param(
    [Parameter(Mandatory, ParameterSetName = 'Tag')]
    [ValidateNotNullOrEmpty()]
    [string] $Tag,

    [Parameter(Mandatory, ParameterSetName = 'Key')]
    [ValidatePattern('^[A-Z0-9]{8}$')]
    [string[]] $ItemKey
)

$ErrorActionPreference = 'Stop'
$base = 'http://127.0.0.1:23119/api'
$library = '/users/0'
$headers = @{ 'Zotero-API-Version' = '3' }
$request = @{
    Method = 'Get'
    Headers = $headers
    NoProxy = $true
    MaximumRedirection = 0
    TimeoutSec = 20
}

$root = Invoke-WebRequest @request -Uri "$base/"
$reportedVersion = [string] ($root.Headers['Zotero-API-Version'] | Select-Object -First 1)
if ($reportedVersion -and $reportedVersion -ne '3') {
    throw "Unsupported Zotero API version: $reportedVersion"
}

$serverId = [string] ($root.Headers['Zotero-Server-ID'] | Select-Object -First 1)
if ($serverId) {
    $headers['Zotero-Server-ID'] = $serverId
}

function Get-ZoteroPageItems([string] $Route) {
    $separator = if ($Route.Contains('?')) { '&' } else { '?' }
    $start = 0
    $expectedTotal = $null
    $seen = [System.Collections.Generic.HashSet[string]]::new()
    do {
        $response = Invoke-WebRequest @request -Uri "$base$library$Route${separator}limit=100&start=$start"
        $page = @($response.Content | ConvertFrom-Json)
        $total = [string] ($response.Headers['Total-Results'] | Select-Object -First 1)
        if ($total -notmatch '^\d+$' -or ($null -ne $expectedTotal -and [int] $total -ne $expectedTotal)) {
            throw "Missing or changed Total-Results for $Route"
        }
        $expectedTotal = [int] $total
        if ($start + $page.Count -gt $expectedTotal -or ($page.Count -eq 0 -and $start -lt $expectedTotal)) {
            throw "Inconsistent Zotero page for $Route at offset $start"
        }
        foreach ($item in $page) {
            if (-not $item.key -or -not $seen.Add($item.key)) {
                throw "Missing or repeated Zotero item key for $Route"
            }
            $item
        }
        $start += $page.Count
    } while ($start -lt $expectedTotal)
}

function Get-PdfFileState($Attachment) {
    if ($Attachment.linkMode -eq 'linked_url') { return 'url_only' }
    try {
        $response = Invoke-WebRequest @request -Uri "$base$library/items/$($Attachment.key)/file/view/url" -SkipHttpErrorCheck
        if ($response.StatusCode -ne 200) { return "file_url_http_$($response.StatusCode)" }
        $fileUri = [uri] $response.Content.Trim()
        if (-not $fileUri.IsAbsoluteUri -or -not $fileUri.IsFile -or $fileUri.IsUnc -or
            $fileUri.LocalPath -notmatch '^[a-z]:[\\/]') { return 'not_local_drive_file' }

        $stream = [System.IO.File]::OpenRead($fileUri.LocalPath)
        try {
            $buffer = [byte[]]::new(1024)
            $readLength = $stream.Read($buffer, 0, $buffer.Length)
            if ([System.Text.Encoding]::ASCII.GetString($buffer, 0, $readLength).Contains('%PDF-')) {
                return 'pdf_header_readable'
            }
            return 'invalid_pdf_header'
        } finally {
            $stream.Dispose()
        }
    } catch {
        return 'file_unreadable'
    }
}

$excludedTypes = @('attachment', 'note', 'annotation')
if ($PSCmdlet.ParameterSetName -eq 'Tag' -and $Tag.Contains('||')) {
    throw 'Use -ItemKey for tags containing ||, which Zotero tag search interprets as a Boolean operator.'
}

$parents = @(if ($PSCmdlet.ParameterSetName -eq 'Tag') {
    $filter = if ($Tag.StartsWith('-')) { "\$Tag" } else { $Tag }
    $encodedTag = [uri]::EscapeDataString($filter)
    Get-ZoteroPageItems "/items/top?tag=$encodedTag" | Where-Object {
        $_.data.tags.tag -ccontains $Tag -and $_.data.itemType -notin $excludedTypes
    }
} else {
    foreach ($key in ($ItemKey | Select-Object -Unique)) {
        $parent = (Invoke-WebRequest @request -Uri "$base$library/items/$key").Content | ConvertFrom-Json
        if ($parent.key -ne $key -or $parent.data.parentItem -or $parent.data.deleted -or
            $parent.data.itemType -in $excludedTypes) {
            throw "$key is not a live bibliographic parent item."
        }
        $parent
    }
})

$items = @(foreach ($parent in $parents) {
    $data = $parent.data
    $children = @(Get-ZoteroPageItems "/items/$($parent.key)/children")
    $pdfs = @(foreach ($child in $children) {
        $attachment = $child.data
        if ($attachment.itemType -ne 'attachment') { continue }
        if ($attachment.contentType -ne 'application/pdf' -and $attachment.filename -notmatch '\.pdf$' -and
            $attachment.url -notmatch '\.pdf(?:[?#]|$)') { continue }

        [ordered] @{
            key = $attachment.key
            link_mode = $attachment.linkMode
            file_state = Get-PdfFileState $attachment
        }
    })
    $status = if ($pdfs.file_state -contains 'pdf_header_readable') { 'existing_pdf' }
    elseif ($pdfs.Count -gt 0) { 'existing_unreadable_pdf' }
    else { 'missing_pdf' }

    $extraDoi = [regex]::Match([string] $data.extra, '(?im)^DOI:[ \t]*(\S+)').Groups[1].Value
    $extraPmid = [regex]::Match([string] $data.extra, '(?im)^PMID:[ \t]*(\d+)').Groups[1].Value
    $doi = if ($data.DOI) { $data.DOI } else { $extraDoi }
    $pmid = if ($data.PMID) { $data.PMID } else { $extraPmid }

    [ordered] @{
        key = $parent.key
        title = $data.title
        item_type = $data.itemType
        doi = $doi
        pmid = $pmid
        date = $data.date
        creator = $parent.meta.creatorSummary
        url = $data.url
        status = $status
        pdfs = $pdfs
    }
})

[ordered] @{
    library = "$base$library"
    server_id = $serverId
    tag = $Tag
    total = $items.Count
    items = $items
} | ConvertTo-Json -Depth 8

